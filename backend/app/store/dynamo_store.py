"""Amazon DynamoDB store implementation using pure boto3 (Lambda-runtime compatible)."""

from __future__ import annotations

from decimal import Decimal
import time
import uuid
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from app.config import ACTIVITY_TTL_SECONDS, IDEMPOTENCY_TTL_SECONDS, Settings
from app.errors import ConflictError, NotFoundError
from app.models import sanitize_value, utc_now_epoch, utc_now_iso
from app.store.base import (
    CLAIM_CONDITION_EXPR,
    DELIVER_BUNDLE_CONDITION_EXPR,
    DELIVER_SHELTER_CONDITION_EXPR,
    REDIRECT_CONDITION_EXPR,
    RELEASE_CONDITION_EXPR,
    SHELTER_PATCH_CONDITION_EXPR,
    SWEEP_CONDITION_EXPR,
    BlanketStore,
)

_SERIALIZER = TypeSerializer()
_DESERIALIZER = TypeDeserializer()


def _to_dynamo_value(val: Any) -> Any:
    """Convert Python floats to Decimal recursively for boto3 DynamoDB resource."""
    if isinstance(val, bool):
        return val
    if isinstance(val, float):
        return Decimal(str(val))
    if isinstance(val, dict):
        return {k: _to_dynamo_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_to_dynamo_value(v) for v in val]
    return val


def _serialize_map(data: dict[str, Any]) -> dict[str, Any]:
    return {k: _SERIALIZER.serialize(_to_dynamo_value(v)) for k, v in data.items()}


def _deserialize_item(item: dict[str, Any]) -> dict[str, Any]:
    return sanitize_value({k: _DESERIALIZER.deserialize(v) for k, v in item.items()})


class DynamoStore(BlanketStore):
    mode: str = "aws"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.dynamodb = boto3.resource("dynamodb", region_name=settings.aws_region)
        self.client = boto3.client("dynamodb", region_name=settings.aws_region)
        self.donations = self.dynamodb.Table(settings.donations_table)
        self.shelters = self.dynamodb.Table(settings.shelters_table)
        self.activity = self.dynamodb.Table(settings.activity_log_table)

    def _clear_table(self, table: Any, key_names: list[str]) -> None:
        scan_kwargs: dict[str, Any] = {
            "ProjectionExpression": ", ".join(f"#k{i}" for i in range(len(key_names))),
            "ExpressionAttributeNames": {f"#k{i}": name for i, name in enumerate(key_names)},
        }
        with table.batch_writer() as batch:
            while True:
                resp = table.scan(**scan_kwargs)
                for item in resp.get("Items", []):
                    batch.delete_item(Key={k: item[k] for k in key_names})
                last_key = resp.get("LastEvaluatedKey")
                if not last_key:
                    break
                scan_kwargs["ExclusiveStartKey"] = last_key

    def seed(self, bundles: list[dict[str, Any]], shelters: list[dict[str, Any]], reset: bool = True) -> None:
        if reset:
            self._clear_table(self.donations, ["bundle_id"])
            self._clear_table(self.shelters, ["shelter_id"])
            self._clear_table(self.activity, ["pk", "sk"])

        with self.donations.batch_writer() as batch:
            for b in bundles:
                if not reset:
                    existing = self.donations.get_item(Key={"bundle_id": b["bundle_id"]}).get("Item")
                    if existing:
                        continue
                batch.put_item(Item=_to_dynamo_value(b))

        with self.shelters.batch_writer() as batch:
            for s in shelters:
                if not reset:
                    existing = self.shelters.get_item(Key={"shelter_id": s["shelter_id"]}).get("Item")
                    if existing:
                        continue
                batch.put_item(Item=_to_dynamo_value(s))

        if reset:
            self.log_activity(
                {
                    "kind": "SEED",
                    "message": f"Seeded {len(bundles)} donation bundles and {len(shelters)} shelters in DynamoDB",
                    "actor": "system",
                    "http_status": 200,
                    "db_result": "ConditionalCheckPassed",
                }
            )

    def list_bundles(self, status: str | None = None, item_type: str | None = None) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if status:
            resp = self.donations.query(
                IndexName="status-index",
                KeyConditionExpression=Key("status").eq(status),
            )
            items.extend(resp.get("Items", []))
            while "LastEvaluatedKey" in resp:
                resp = self.donations.query(
                    IndexName="status-index",
                    KeyConditionExpression=Key("status").eq(status),
                    ExclusiveStartKey=resp["LastEvaluatedKey"],
                )
                items.extend(resp.get("Items", []))
        else:
            resp = self.donations.scan(ConsistentRead=True)
            items.extend(resp.get("Items", []))
            while "LastEvaluatedKey" in resp:
                resp = self.donations.scan(
                    ConsistentRead=True,
                    ExclusiveStartKey=resp["LastEvaluatedKey"],
                )
                items.extend(resp.get("Items", []))

        cleaned = [sanitize_value(i) for i in items]
        if item_type:
            cleaned = [b for b in cleaned if b.get("item_type") == item_type]
        cleaned.sort(key=lambda b: b["bundle_id"])
        return cleaned

    def get_bundle(self, bundle_id: str, consistent: bool = True) -> dict[str, Any] | None:
        resp = self.donations.get_item(Key={"bundle_id": bundle_id}, ConsistentRead=consistent)
        item = resp.get("Item")
        return sanitize_value(item) if item else None

    def list_shelters(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        resp = self.shelters.scan(ConsistentRead=True)
        items.extend(resp.get("Items", []))
        while "LastEvaluatedKey" in resp:
            resp = self.shelters.scan(
                ConsistentRead=True,
                ExclusiveStartKey=resp["LastEvaluatedKey"],
            )
            items.extend(resp.get("Items", []))
        cleaned = [sanitize_value(i) for i in items]
        cleaned.sort(key=lambda s: s["shelter_id"])
        return cleaned

    def get_shelter(self, shelter_id: str, consistent: bool = True) -> dict[str, Any] | None:
        resp = self.shelters.get_item(Key={"shelter_id": shelter_id}, ConsistentRead=consistent)
        item = resp.get("Item")
        return sanitize_value(item) if item else None

    def claim_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        shelter_id: str,
        urgency_at_claim: str,
        claim_ttl_seconds: int,
        request_id: str,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        now_iso = utc_now_iso()
        now_epoch = utc_now_epoch()
        exp = now_epoch + claim_ttl_seconds

        # Pre-check existence only if condition fails later, avoiding extra RCU on hot claim path
        try:
            resp = self.donations.update_item(
                Key={"bundle_id": bundle_id},
                UpdateExpression=(
                    "SET #status = :claimed, claimed_by = :vid, claimed_by_name = :vname, "
                    "claimed_at = :now, claim_expires_at = :exp, target_shelter_id = :sid, "
                    "urgency_at_claim = :urg, #version = if_not_exists(#version, :zero) + :one, "
                    "updated_at = :now"
                ),
                ConditionExpression=CLAIM_CONDITION_EXPR,
                ExpressionAttributeNames={"#status": "status", "#version": "version"},
                ExpressionAttributeValues={
                    ":available": "AVAILABLE",
                    ":claimed": "CLAIMED",
                    ":vid": volunteer_id,
                    ":vname": volunteer_name,
                    ":now": now_iso,
                    ":exp": exp,
                    ":sid": shelter_id,
                    ":urg": urgency_at_claim,
                    ":one": 1,
                    ":zero": 0,
                },
                ReturnValues="ALL_NEW",
            )
            updated = sanitize_value(resp["Attributes"])
            ver_after = int(updated.get("version", 1))
            latency_ms = (time.perf_counter() - start) * 1000.0
            self.log_activity(
                {
                    "kind": "CLAIM",
                    "message": f"claim {bundle_id} by {volunteer_name} -> {shelter_id}",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "http_status": 200,
                    "db_result": "ConditionalCheckPassed",
                    "condition_expression": CLAIM_CONDITION_EXPR,
                    "version_before": ver_after - 1,
                    "version_after": ver_after,
                    "winner_name": volunteer_name,
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                }
            )
            return updated
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code != "ConditionalCheckFailedException":
                raise
            latency_ms = (time.perf_counter() - start) * 1000.0
            # Strongly consistent re-read to report the true winner
            current = self.get_bundle(bundle_id, consistent=True)
            if current is None:
                raise NotFoundError(f"Bundle '{bundle_id}' not found.") from exc
            winner_name = current.get("claimed_by_name") or "another volunteer"
            ver = int(current.get("version", 1))
            self.log_activity(
                {
                    "kind": "CLAIM",
                    "message": f"claim {bundle_id} by {volunteer_name} blocked (already claimed by {winner_name})",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "http_status": 409,
                    "db_result": "ConditionalCheckFailedException",
                    "condition_expression": CLAIM_CONDITION_EXPR,
                    "version_before": ver,
                    "version_after": ver,
                    "winner_name": winner_name,
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                }
            )
            raise ConflictError(
                code="ALREADY_CLAIMED",
                message=f"Just claimed by {winner_name} a moment ago — list refreshed.",
                details={
                    "bundle_id": bundle_id,
                    "claimed_by_name": winner_name,
                    "claimed_at": current.get("claimed_at"),
                    "current_status": current.get("status"),
                    "condition_expression": CLAIM_CONDITION_EXPR,
                    "version_before": ver,
                    "version_after": ver,
                    "db_result": "ConditionalCheckFailedException",
                },
            ) from exc

    def release_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        request_id: str,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        now_iso = utc_now_iso()
        try:
            resp = self.donations.update_item(
                Key={"bundle_id": bundle_id},
                UpdateExpression=(
                    "SET #status = :available, #version = #version + :one, updated_at = :now "
                    "REMOVE claimed_by, claimed_by_name, claimed_at, claim_expires_at, "
                    "target_shelter_id, urgency_at_claim"
                ),
                ConditionExpression=RELEASE_CONDITION_EXPR,
                ExpressionAttributeNames={"#status": "status", "#version": "version"},
                ExpressionAttributeValues={
                    ":claimed": "CLAIMED",
                    ":available": "AVAILABLE",
                    ":vid": volunteer_id,
                    ":one": 1,
                    ":now": now_iso,
                },
                ReturnValues="ALL_NEW",
            )
            updated = sanitize_value(resp["Attributes"])
            ver_after = int(updated.get("version", 1))
            self.log_activity(
                {
                    "kind": "RELEASE",
                    "message": f"release {bundle_id} by {volunteer_name} -> AVAILABLE",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "http_status": 200,
                    "db_result": "ConditionalCheckPassed",
                    "condition_expression": RELEASE_CONDITION_EXPR,
                    "version_before": ver_after - 1,
                    "version_after": ver_after,
                    "latency_ms": (time.perf_counter() - start) * 1000.0,
                    "request_id": request_id,
                }
            )
            return updated
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise
            current = self.get_bundle(bundle_id, consistent=True)
            if current is None:
                raise NotFoundError(f"Bundle '{bundle_id}' not found.") from exc
            owner = current.get("claimed_by_name")
            ver = int(current.get("version", 1))
            self.log_activity(
                {
                    "kind": "RELEASE",
                    "message": f"release {bundle_id} by {volunteer_name} rejected (not claim owner)",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "http_status": 409,
                    "db_result": "ConditionalCheckFailedException",
                    "condition_expression": RELEASE_CONDITION_EXPR,
                    "version_before": ver,
                    "version_after": ver,
                    "winner_name": owner,
                    "latency_ms": (time.perf_counter() - start) * 1000.0,
                    "request_id": request_id,
                }
            )
            raise ConflictError(
                code="NOT_YOUR_CLAIM",
                message=f"Only {owner or 'the claim owner'} can release this bundle.",
                details={
                    "bundle_id": bundle_id,
                    "claimed_by_name": owner,
                    "condition_expression": RELEASE_CONDITION_EXPR,
                    "version_before": ver,
                    "version_after": ver,
                    "db_result": "ConditionalCheckFailedException",
                },
            ) from exc

    def redirect_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        new_shelter_id: str,
        new_urgency: str,
        request_id: str,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        now_iso = utc_now_iso()
        try:
            resp = self.donations.update_item(
                Key={"bundle_id": bundle_id},
                UpdateExpression=(
                    "SET target_shelter_id = :sid, urgency_at_claim = :urg, "
                    "#version = #version + :one, updated_at = :now"
                ),
                ConditionExpression=REDIRECT_CONDITION_EXPR,
                ExpressionAttributeNames={"#status": "status", "#version": "version"},
                ExpressionAttributeValues={
                    ":claimed": "CLAIMED",
                    ":vid": volunteer_id,
                    ":sid": new_shelter_id,
                    ":urg": new_urgency,
                    ":one": 1,
                    ":now": now_iso,
                },
                ReturnValues="ALL_NEW",
            )
            updated = sanitize_value(resp["Attributes"])
            ver_after = int(updated.get("version", 1))
            self.log_activity(
                {
                    "kind": "REDIRECT",
                    "message": f"redirect {bundle_id} by {volunteer_name} -> {new_shelter_id}",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": new_shelter_id,
                    "http_status": 200,
                    "db_result": "ConditionalCheckPassed",
                    "condition_expression": REDIRECT_CONDITION_EXPR,
                    "version_before": ver_after - 1,
                    "version_after": ver_after,
                    "latency_ms": (time.perf_counter() - start) * 1000.0,
                    "request_id": request_id,
                }
            )
            return updated
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise
            current = self.get_bundle(bundle_id, consistent=True)
            if current is None:
                raise NotFoundError(f"Bundle '{bundle_id}' not found.") from exc
            owner = current.get("claimed_by_name")
            ver = int(current.get("version", 1))
            self.log_activity(
                {
                    "kind": "REDIRECT",
                    "message": f"redirect {bundle_id} by {volunteer_name} rejected (not claim owner)",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": new_shelter_id,
                    "http_status": 409,
                    "db_result": "ConditionalCheckFailedException",
                    "condition_expression": REDIRECT_CONDITION_EXPR,
                    "version_before": ver,
                    "version_after": ver,
                    "winner_name": owner,
                    "latency_ms": (time.perf_counter() - start) * 1000.0,
                    "request_id": request_id,
                }
            )
            raise ConflictError(
                code="NOT_YOUR_CLAIM",
                message=f"Only {owner or 'the claim owner'} can redirect this bundle.",
                details={
                    "bundle_id": bundle_id,
                    "condition_expression": REDIRECT_CONDITION_EXPR,
                    "version_before": ver,
                    "version_after": ver,
                    "db_result": "ConditionalCheckFailedException",
                },
            ) from exc

    def deliver_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        request_id: str,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        bundle = self.get_bundle(bundle_id, consistent=True)
        if bundle is None:
            raise NotFoundError(f"Bundle '{bundle_id}' not found.")
        version_before = int(bundle.get("version", 1))
        shelter_id = bundle.get("target_shelter_id")
        if not shelter_id:
            raise ConflictError(
                code="NOT_YOUR_CLAIM",
                message="This bundle does not have an active claim and target shelter.",
                details={"bundle_id": bundle_id, "db_result": "TransactionCanceled"},
            )
        shelter = self.get_shelter(shelter_id, consistent=True)
        if shelter is None:
            raise NotFoundError(f"Target shelter '{shelter_id}' not found.")

        now_epoch = utc_now_epoch()
        now_iso = utc_now_iso()

        if bundle.get("status") != "CLAIMED" or bundle.get("claimed_by") != volunteer_id:
            self.log_activity(
                {
                    "kind": "DELIVER",
                    "message": f"deliver {bundle_id} by {volunteer_name} canceled (not claim owner)",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "http_status": 409,
                    "db_result": "TransactionCanceled",
                    "condition_expression": DELIVER_BUNDLE_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": version_before,
                    "latency_ms": (time.perf_counter() - start) * 1000.0,
                    "request_id": request_id,
                }
            )
            raise ConflictError(
                code="NOT_YOUR_CLAIM",
                message="You do not hold an active claim on this bundle.",
                details={
                    "bundle_id": bundle_id,
                    "condition_expression": DELIVER_BUNDLE_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": version_before,
                    "db_result": "TransactionCanceled",
                },
            )

        exp = bundle.get("claim_expires_at")
        if exp is not None and int(exp) < now_epoch:
            self.log_activity(
                {
                    "kind": "DELIVER",
                    "message": f"deliver {bundle_id} by {volunteer_name} canceled (claim expired)",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "http_status": 409,
                    "db_result": "TransactionCanceled",
                    "condition_expression": DELIVER_BUNDLE_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": version_before,
                    "latency_ms": (time.perf_counter() - start) * 1000.0,
                    "request_id": request_id,
                }
            )
            raise ConflictError(
                code="CLAIM_EXPIRED",
                message="Your claim expired before delivery could complete.",
                details={
                    "bundle_id": bundle_id,
                    "condition_expression": DELIVER_BUNDLE_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": version_before,
                    "db_result": "TransactionCanceled",
                },
            )

        expected_qty = int(bundle.get("quantity_remaining", 0))
        needed_qty = int(shelter.get("remaining_needed", 0))
        q = min(expected_qty, needed_qty)
        if q <= 0:
            self.log_activity(
                {
                    "kind": "DELIVER",
                    "message": f"deliver {bundle_id} to {shelter_id} canceled (shelter need already 0)",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "http_status": 409,
                    "db_result": "TransactionCanceled",
                    "condition_expression": DELIVER_SHELTER_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": version_before,
                    "latency_ms": (time.perf_counter() - start) * 1000.0,
                    "request_id": request_id,
                }
            )
            raise ConflictError(
                code="SHELTER_NEED_CHANGED",
                message=f"{shelter['name']} no longer needs items. Redirect to another shelter.",
                details={
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "remaining_needed": needed_qty,
                    "condition_expression": DELIVER_SHELTER_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": version_before,
                    "db_result": "TransactionCanceled",
                },
            )

        leftover = expected_qty - q
        new_status = "DELIVERED" if leftover == 0 else "AVAILABLE"
        bundle_update_expr = (
            "SET quantity_remaining = quantity_remaining - :q, #status = :newstatus, "
            "#version = #version + :one, updated_at = :now_str"
        )
        if leftover > 0:
            bundle_update_expr += (
                " REMOVE claimed_by, claimed_by_name, claimed_at, claim_expires_at, "
                "target_shelter_id, urgency_at_claim"
            )

        try:
            self.client.transact_write_items(
                TransactItems=[
                    {
                        "Update": {
                            "TableName": self.settings.shelters_table,
                            "Key": _serialize_map({"shelter_id": shelter_id}),
                            "UpdateExpression": (
                                "SET remaining_needed = remaining_needed - :q, "
                                "fulfilled = fulfilled + :q, #version = #version + :one, updated_at = :now"
                            ),
                            "ConditionExpression": DELIVER_SHELTER_CONDITION_EXPR,
                            "ExpressionAttributeNames": {"#version": "version"},
                            "ExpressionAttributeValues": _serialize_map(
                                {":q": q, ":one": 1, ":now": now_iso}
                            ),
                        }
                    },
                    {
                        "Update": {
                            "TableName": self.settings.donations_table,
                            "Key": _serialize_map({"bundle_id": bundle_id}),
                            "UpdateExpression": bundle_update_expr,
                            "ConditionExpression": DELIVER_BUNDLE_CONDITION_EXPR,
                            "ExpressionAttributeNames": {"#status": "status", "#version": "version"},
                            "ExpressionAttributeValues": _serialize_map(
                                {
                                    ":q": q,
                                    ":newstatus": new_status,
                                    ":one": 1,
                                    ":now_str": now_iso,
                                    ":claimed": "CLAIMED",
                                    ":vid": volunteer_id,
                                    ":expected": expected_qty,
                                    ":now": now_epoch,
                                }
                            ),
                        }
                    },
                ]
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "TransactionCanceledException":
                raise
            reasons = exc.response.get("CancellationReasons", [])
            shelter_failed = len(reasons) > 0 and reasons[0].get("Code") == "ConditionalCheckFailed"
            conflict_code = "SHELTER_NEED_CHANGED" if shelter_failed else "STALE_BUNDLE"
            msg = (
                f"{shelter['name']} need changed mid-delivery. Please redirect."
                if shelter_failed
                else "Bundle state changed before delivery could commit."
            )
            self.log_activity(
                {
                    "kind": "DELIVER",
                    "message": f"deliver {bundle_id} to {shelter_id} TransactionCanceled ({conflict_code})",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "http_status": 409,
                    "db_result": "TransactionCanceled",
                    "condition_expression": (
                        DELIVER_SHELTER_CONDITION_EXPR if shelter_failed else DELIVER_BUNDLE_CONDITION_EXPR
                    ),
                    "version_before": version_before,
                    "version_after": version_before,
                    "latency_ms": (time.perf_counter() - start) * 1000.0,
                    "request_id": request_id,
                }
            )
            raise ConflictError(
                code=conflict_code,
                message=msg,
                details={
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "db_result": "TransactionCanceled",
                },
            ) from exc

        updated_bundle = self.get_bundle(bundle_id, consistent=True) or bundle
        updated_shelter = self.get_shelter(shelter_id, consistent=True) or shelter
        self.log_activity(
            {
                "kind": "DELIVER",
                "message": (
                    f"delivered {q} from {bundle_id} to {shelter_id} by {volunteer_name} "
                    f"(leftover {leftover} -> {new_status})"
                ),
                "actor": volunteer_name,
                "bundle_id": bundle_id,
                "shelter_id": shelter_id,
                "http_status": 200,
                "db_result": "TransactionCommitted",
                "condition_expression": f"{DELIVER_SHELTER_CONDITION_EXPR} && {DELIVER_BUNDLE_CONDITION_EXPR}",
                "version_before": version_before,
                "version_after": updated_bundle.get("version", version_before + 1),
                "latency_ms": (time.perf_counter() - start) * 1000.0,
                "request_id": request_id,
            }
        )
        return {
            "delivered_qty": q,
            "leftover_qty": leftover,
            "bundle": updated_bundle,
            "shelter": updated_shelter,
        }

    def sweep_expired_claims(self, request_id: str = "sweep") -> list[dict[str, Any]]:
        now_epoch = utc_now_epoch()
        now_iso = utc_now_iso()
        claimed = self.list_bundles(status="CLAIMED")
        released: list[dict[str, Any]] = []
        for b in claimed:
            exp = b.get("claim_expires_at")
            if exp is None or int(exp) >= now_epoch:
                continue
            bid = b["bundle_id"]
            prev_owner = b.get("claimed_by_name") or "volunteer"
            try:
                resp = self.donations.update_item(
                    Key={"bundle_id": bid},
                    UpdateExpression=(
                        "SET #status = :available, #version = #version + :one, updated_at = :now_str "
                        "REMOVE claimed_by, claimed_by_name, claimed_at, claim_expires_at, "
                        "target_shelter_id, urgency_at_claim"
                    ),
                    ConditionExpression=SWEEP_CONDITION_EXPR,
                    ExpressionAttributeNames={"#status": "status", "#version": "version"},
                    ExpressionAttributeValues={
                        ":claimed": "CLAIMED",
                        ":available": "AVAILABLE",
                        ":one": 1,
                        ":now": now_epoch,
                        ":now_str": now_iso,
                    },
                    ReturnValues="ALL_NEW",
                )
                # Ensure updated_at is ISO string cleanly
                updated = sanitize_value(resp["Attributes"])
                self.log_activity(
                    {
                        "kind": "SWEEP",
                        "message": f"auto-released expired claim on {bid} (was {prev_owner})",
                        "actor": "eventbridge-sweep",
                        "bundle_id": bid,
                        "http_status": 200,
                        "db_result": "AutoReleased",
                        "condition_expression": SWEEP_CONDITION_EXPR,
                        "version_before": int(updated.get("version", 2)) - 1,
                        "version_after": int(updated.get("version", 2)),
                        "request_id": request_id,
                    }
                )
                released.append(updated)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                    raise
        return released

    def patch_shelter(
        self,
        shelter_id: str,
        updates: dict[str, Any],
        actor: str,
        request_id: str,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        existing = self.get_shelter(shelter_id, consistent=True)
        if existing is None:
            raise NotFoundError(f"Shelter '{shelter_id}' not found.")
        version_before = int(existing.get("version", 1))
        now_iso = utc_now_iso()

        set_parts = ["#version = #version + :one", "updated_at = :now"]
        expr_names: dict[str, str] = {"#version": "version"}
        expr_vals: dict[str, Any] = {":one": 1, ":now": now_iso, ":zero": 0}
        changed_parts: list[str] = []

        if "remaining_needed" in updates:
            new_rem = int(updates["remaining_needed"])
            old_rem = int(existing.get("remaining_needed", 0))
            set_parts.append("remaining_needed = :rem")
            expr_vals[":rem"] = new_rem
            if new_rem != old_rem:
                set_parts.append("last_need_change_at = :now")
            new_total = max(int(existing.get("needed_total", 0)), new_rem + int(existing.get("fulfilled", 0)))
            set_parts.append("needed_total = :nt")
            expr_vals[":nt"] = new_total
            changed_parts.append(f"remaining {old_rem}->{new_rem}")

        if "temp_c" in updates:
            old_temp = existing.get("temp_c")
            set_parts.append("temp_c = :temp")
            expr_vals[":temp"] = _to_dynamo_value(float(updates["temp_c"]))
            changed_parts.append(f"temp {old_temp}C->{updates['temp_c']}C")

        if "urgency" in updates:
            old_urg = existing.get("urgency")
            set_parts.append("urgency = :urg")
            expr_vals[":urg"] = updates["urgency"]
            changed_parts.append(f"urgency {old_urg}->{updates['urgency']}")

        cold_note = updates.get("_cold_wave_note")
        if cold_note:
            changed_parts.append(str(cold_note))

        try:
            resp = self.shelters.update_item(
                Key={"shelter_id": shelter_id},
                UpdateExpression="SET " + ", ".join(set_parts),
                ConditionExpression=SHELTER_PATCH_CONDITION_EXPR,
                ExpressionAttributeNames=expr_names,
                ExpressionAttributeValues=expr_vals,
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                raise ConflictError(
                    code="INVALID_NEED",
                    message="Shelter remaining_needed cannot be negative.",
                    details={"condition_expression": SHELTER_PATCH_CONDITION_EXPR},
                ) from exc
            raise

        updated = sanitize_value(resp["Attributes"])
        self.log_activity(
            {
                "kind": "SHELTER_NEED_CHANGED",
                "message": f"shelter {shelter_id} updated: {', '.join(changed_parts) or 'no-op'}",
                "actor": actor,
                "shelter_id": shelter_id,
                "http_status": 200,
                "db_result": "ConditionalCheckPassed",
                "condition_expression": SHELTER_PATCH_CONDITION_EXPR,
                "version_before": version_before,
                "version_after": updated.get("version", version_before + 1),
                "latency_ms": (time.perf_counter() - start) * 1000.0,
                "request_id": request_id,
            }
        )
        return updated

    def log_activity(self, entry: dict[str, Any]) -> dict[str, Any]:
        ts = entry.get("timestamp") or utc_now_iso()
        sk = f"{ts}#{uuid.uuid4().hex[:8]}"
        record = {
            "pk": "LOG",
            "sk": sk,
            "timestamp": ts,
            "kind": entry.get("kind", "EVENT"),
            "message": entry.get("message", ""),
            "actor": entry.get("actor", "system"),
            "bundle_id": entry.get("bundle_id"),
            "shelter_id": entry.get("shelter_id"),
            "http_status": int(entry.get("http_status", 200)),
            "db_result": entry.get("db_result", "ConditionalCheckPassed"),
            "condition_expression": entry.get("condition_expression"),
            "version_before": entry.get("version_before"),
            "version_after": entry.get("version_after"),
            "winner_name": entry.get("winner_name"),
            "latency_ms": Decimal(str(round(float(entry.get("latency_ms", 0.0)), 2))),
            "request_id": entry.get("request_id", ""),
            "expires_at": utc_now_epoch() + ACTIVITY_TTL_SECONDS,
        }
        self.activity.put_item(Item=record)
        return sanitize_value(record)

    def list_activity(self, limit: int = 50) -> list[dict[str, Any]]:
        resp = self.activity.query(
            KeyConditionExpression=Key("pk").eq("LOG"),
            ScanIndexForward=False,
            Limit=limit,
        )
        return [sanitize_value(item) for item in resp.get("Items", [])]

    def get_idempotency(self, key: str) -> dict[str, Any] | None:
        resp = self.activity.get_item(
            Key={"pk": f"IDEM#{key}", "sk": "v1"},
            ConsistentRead=True,
        )
        item = resp.get("Item")
        if not item:
            return None
        if int(item.get("expires_at", 0)) < utc_now_epoch():
            return None
        if "body" not in item:
            return None
        return sanitize_value(item)

    def reserve_idempotency(self, key: str) -> bool:
        try:
            self.activity.put_item(
                Item={
                    "pk": f"IDEM#{key}",
                    "sk": "v1",
                    "status": "PENDING",
                    "expires_at": utc_now_epoch() + IDEMPOTENCY_TTL_SECONDS,
                },
                ConditionExpression="attribute_not_exists(pk)",
            )
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise

    def save_idempotency(self, key: str, status_code: int, body: dict[str, Any]) -> None:
        self.activity.put_item(
            Item=_to_dynamo_value(
                {
                    "pk": f"IDEM#{key}",
                    "sk": "v1",
                    "status": "DONE",
                    "status_code": int(status_code),
                    "body": body,
                    "expires_at": utc_now_epoch() + IDEMPOTENCY_TTL_SECONDS,
                }
            )
        )
