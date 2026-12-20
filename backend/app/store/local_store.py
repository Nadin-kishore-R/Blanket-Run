"""Thread-safe in-memory store mirroring DynamoStore semantics exactly."""

from __future__ import annotations

import copy
import threading
import time
import uuid
from typing import Any

from app.config import ACTIVITY_TTL_SECONDS, IDEMPOTENCY_TTL_SECONDS
from app.errors import ConflictError, NotFoundError
from app.models import utc_now_epoch, utc_now_iso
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


class LocalStore(BlanketStore):
    mode: str = "local"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._bundles: dict[str, dict[str, Any]] = {}
        self._shelters: dict[str, dict[str, Any]] = {}
        self._activity: list[dict[str, Any]] = []
        self._idempotency: dict[str, dict[str, Any]] = {}

    def _append_log_unlocked(self, entry: dict[str, Any]) -> dict[str, Any]:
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
            "latency_ms": round(float(entry.get("latency_ms", 0.0)), 2),
            "request_id": entry.get("request_id", ""),
            "expires_at": utc_now_epoch() + ACTIVITY_TTL_SECONDS,
        }
        self._activity.append(record)
        if len(self._activity) > 500:
            self._activity = self._activity[-500:]
        return copy.deepcopy(record)

    def seed(self, bundles: list[dict[str, Any]], shelters: list[dict[str, Any]], reset: bool = True) -> None:
        with self._lock:
            if reset:
                self._bundles = {}
                self._shelters = {}
                self._activity = []
                self._idempotency = {}
            for b in bundles:
                bid = b["bundle_id"]
                if reset or bid not in self._bundles:
                    self._bundles[bid] = copy.deepcopy(b)
            for s in shelters:
                sid = s["shelter_id"]
                if reset or sid not in self._shelters:
                    self._shelters[sid] = copy.deepcopy(s)
            if reset:
                self._append_log_unlocked(
                    {
                        "kind": "SEED",
                        "message": f"Seeded {len(self._bundles)} donation bundles and {len(self._shelters)} shelters",
                        "actor": "system",
                        "http_status": 200,
                        "db_result": "ConditionalCheckPassed",
                    }
                )

    def list_bundles(self, status: str | None = None, item_type: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._bundles.values())
            if status:
                items = [b for b in items if b.get("status") == status]
            if item_type:
                items = [b for b in items if b.get("item_type") == item_type]
            items.sort(key=lambda b: b["bundle_id"])
            return copy.deepcopy(items)

    def get_bundle(self, bundle_id: str, consistent: bool = True) -> dict[str, Any] | None:
        with self._lock:
            b = self._bundles.get(bundle_id)
            return copy.deepcopy(b) if b is not None else None

    def list_shelters(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._shelters.values())
            items.sort(key=lambda s: s["shelter_id"])
            return copy.deepcopy(items)

    def get_shelter(self, shelter_id: str, consistent: bool = True) -> dict[str, Any] | None:
        with self._lock:
            s = self._shelters.get(shelter_id)
            return copy.deepcopy(s) if s is not None else None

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
        with self._lock:
            bundle = self._bundles.get(bundle_id)
            if bundle is None:
                raise NotFoundError(f"Bundle '{bundle_id}' not found.")
            version_before = int(bundle.get("version", 1))
            latency_ms = (time.perf_counter() - start) * 1000.0
            if bundle.get("status") != "AVAILABLE":
                winner_name = bundle.get("claimed_by_name") or "another volunteer"
                claimed_at = bundle.get("claimed_at")
                self._append_log_unlocked(
                    {
                        "kind": "CLAIM",
                        "message": f"claim {bundle_id} by {volunteer_name} blocked (already claimed by {winner_name})",
                        "actor": volunteer_name,
                        "bundle_id": bundle_id,
                        "shelter_id": shelter_id,
                        "http_status": 409,
                        "db_result": "ConditionalCheckFailedException",
                        "condition_expression": CLAIM_CONDITION_EXPR,
                        "version_before": version_before,
                        "version_after": version_before,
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
                        "claimed_at": claimed_at,
                        "current_status": bundle.get("status"),
                        "condition_expression": CLAIM_CONDITION_EXPR,
                        "version_before": version_before,
                        "version_after": version_before,
                        "db_result": "ConditionalCheckFailedException",
                    },
                )

            now_iso = utc_now_iso()
            now_epoch = utc_now_epoch()
            bundle["status"] = "CLAIMED"
            bundle["claimed_by"] = volunteer_id
            bundle["claimed_by_name"] = volunteer_name
            bundle["claimed_at"] = now_iso
            bundle["claim_expires_at"] = now_epoch + claim_ttl_seconds
            bundle["target_shelter_id"] = shelter_id
            bundle["urgency_at_claim"] = urgency_at_claim
            bundle["version"] = version_before + 1
            bundle["updated_at"] = now_iso

            latency_ms = (time.perf_counter() - start) * 1000.0
            self._append_log_unlocked(
                {
                    "kind": "CLAIM",
                    "message": f"claim {bundle_id} by {volunteer_name} -> {shelter_id}",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "http_status": 200,
                    "db_result": "ConditionalCheckPassed",
                    "condition_expression": CLAIM_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": bundle["version"],
                    "winner_name": volunteer_name,
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                }
            )
            return copy.deepcopy(bundle)

    def release_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        request_id: str,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        with self._lock:
            bundle = self._bundles.get(bundle_id)
            if bundle is None:
                raise NotFoundError(f"Bundle '{bundle_id}' not found.")
            version_before = int(bundle.get("version", 1))
            if bundle.get("status") != "CLAIMED" or bundle.get("claimed_by") != volunteer_id:
                owner = bundle.get("claimed_by_name")
                latency_ms = (time.perf_counter() - start) * 1000.0
                self._append_log_unlocked(
                    {
                        "kind": "RELEASE",
                        "message": f"release {bundle_id} by {volunteer_name} rejected (not claim owner)",
                        "actor": volunteer_name,
                        "bundle_id": bundle_id,
                        "http_status": 409,
                        "db_result": "ConditionalCheckFailedException",
                        "condition_expression": RELEASE_CONDITION_EXPR,
                        "version_before": version_before,
                        "version_after": version_before,
                        "winner_name": owner,
                        "latency_ms": latency_ms,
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
                        "version_before": version_before,
                        "version_after": version_before,
                        "db_result": "ConditionalCheckFailedException",
                    },
                )

            now_iso = utc_now_iso()
            bundle["status"] = "AVAILABLE"
            bundle["claimed_by"] = None
            bundle["claimed_by_name"] = None
            bundle["claimed_at"] = None
            bundle["claim_expires_at"] = None
            bundle["target_shelter_id"] = None
            bundle["urgency_at_claim"] = None
            bundle["version"] = version_before + 1
            bundle["updated_at"] = now_iso

            latency_ms = (time.perf_counter() - start) * 1000.0
            self._append_log_unlocked(
                {
                    "kind": "RELEASE",
                    "message": f"release {bundle_id} by {volunteer_name} -> AVAILABLE",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "http_status": 200,
                    "db_result": "ConditionalCheckPassed",
                    "condition_expression": RELEASE_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": bundle["version"],
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                }
            )
            return copy.deepcopy(bundle)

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
        with self._lock:
            bundle = self._bundles.get(bundle_id)
            if bundle is None:
                raise NotFoundError(f"Bundle '{bundle_id}' not found.")
            version_before = int(bundle.get("version", 1))
            if bundle.get("status") != "CLAIMED" or bundle.get("claimed_by") != volunteer_id:
                owner = bundle.get("claimed_by_name")
                latency_ms = (time.perf_counter() - start) * 1000.0
                self._append_log_unlocked(
                    {
                        "kind": "REDIRECT",
                        "message": f"redirect {bundle_id} by {volunteer_name} rejected (not claim owner)",
                        "actor": volunteer_name,
                        "bundle_id": bundle_id,
                        "shelter_id": new_shelter_id,
                        "http_status": 409,
                        "db_result": "ConditionalCheckFailedException",
                        "condition_expression": REDIRECT_CONDITION_EXPR,
                        "version_before": version_before,
                        "version_after": version_before,
                        "winner_name": owner,
                        "latency_ms": latency_ms,
                        "request_id": request_id,
                    }
                )
                raise ConflictError(
                    code="NOT_YOUR_CLAIM",
                    message=f"Only {owner or 'the claim owner'} can redirect this bundle.",
                    details={
                        "bundle_id": bundle_id,
                        "condition_expression": REDIRECT_CONDITION_EXPR,
                        "version_before": version_before,
                        "version_after": version_before,
                        "db_result": "ConditionalCheckFailedException",
                    },
                )

            old_shelter = bundle.get("target_shelter_id")
            now_iso = utc_now_iso()
            bundle["target_shelter_id"] = new_shelter_id
            bundle["urgency_at_claim"] = new_urgency
            bundle["version"] = version_before + 1
            bundle["updated_at"] = now_iso

            latency_ms = (time.perf_counter() - start) * 1000.0
            self._append_log_unlocked(
                {
                    "kind": "REDIRECT",
                    "message": f"redirect {bundle_id} by {volunteer_name}: {old_shelter} -> {new_shelter_id}",
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": new_shelter_id,
                    "http_status": 200,
                    "db_result": "ConditionalCheckPassed",
                    "condition_expression": REDIRECT_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": bundle["version"],
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                }
            )
            return copy.deepcopy(bundle)

    def deliver_bundle(
        self,
        bundle_id: str,
        volunteer_id: str,
        volunteer_name: str,
        request_id: str,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        with self._lock:
            bundle = self._bundles.get(bundle_id)
            if bundle is None:
                raise NotFoundError(f"Bundle '{bundle_id}' not found.")
            version_before = int(bundle.get("version", 1))
            shelter_id = bundle.get("target_shelter_id")
            shelter = self._shelters.get(shelter_id) if shelter_id else None
            if shelter is None:
                raise NotFoundError(f"Target shelter '{shelter_id}' not found.")

            now_epoch = utc_now_epoch()
            now_iso = utc_now_iso()

            # Check bundle condition first (mirrors TransactWriteItems cancellation order)
            if bundle.get("status") != "CLAIMED" or bundle.get("claimed_by") != volunteer_id:
                latency_ms = (time.perf_counter() - start) * 1000.0
                self._append_log_unlocked(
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
                        "winner_name": bundle.get("claimed_by_name"),
                        "latency_ms": latency_ms,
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
                latency_ms = (time.perf_counter() - start) * 1000.0
                self._append_log_unlocked(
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
                        "latency_ms": latency_ms,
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

            qty_bundle = int(bundle.get("quantity_remaining", 0))
            qty_needed = int(shelter.get("remaining_needed", 0))
            q = min(qty_bundle, qty_needed)
            if q <= 0:
                latency_ms = (time.perf_counter() - start) * 1000.0
                self._append_log_unlocked(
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
                        "latency_ms": latency_ms,
                        "request_id": request_id,
                    }
                )
                raise ConflictError(
                    code="SHELTER_NEED_CHANGED",
                    message=f"{shelter['name']} no longer needs items. Redirect to another shelter.",
                    details={
                        "bundle_id": bundle_id,
                        "shelter_id": shelter_id,
                        "remaining_needed": qty_needed,
                        "condition_expression": DELIVER_SHELTER_CONDITION_EXPR,
                        "version_before": version_before,
                        "version_after": version_before,
                        "db_result": "TransactionCanceled",
                    },
                )

            # Atomic commit of both items
            leftover = qty_bundle - q
            shelter["remaining_needed"] = qty_needed - q
            shelter["fulfilled"] = int(shelter.get("fulfilled", 0)) + q
            shelter["version"] = int(shelter.get("version", 1)) + 1
            shelter["updated_at"] = now_iso

            bundle["quantity_remaining"] = leftover
            bundle["version"] = version_before + 1
            bundle["updated_at"] = now_iso
            if leftover == 0:
                bundle["status"] = "DELIVERED"
            else:
                bundle["status"] = "AVAILABLE"
                bundle["claimed_by"] = None
                bundle["claimed_by_name"] = None
                bundle["claimed_at"] = None
                bundle["claim_expires_at"] = None
                bundle["target_shelter_id"] = None
                bundle["urgency_at_claim"] = None

            latency_ms = (time.perf_counter() - start) * 1000.0
            self._append_log_unlocked(
                {
                    "kind": "DELIVER",
                    "message": (
                        f"delivered {q} from {bundle_id} to {shelter_id} by {volunteer_name} "
                        f"(leftover {leftover} -> {bundle['status']})"
                    ),
                    "actor": volunteer_name,
                    "bundle_id": bundle_id,
                    "shelter_id": shelter_id,
                    "http_status": 200,
                    "db_result": "TransactionCommitted",
                    "condition_expression": f"{DELIVER_SHELTER_CONDITION_EXPR} && {DELIVER_BUNDLE_CONDITION_EXPR}",
                    "version_before": version_before,
                    "version_after": bundle["version"],
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                }
            )
            return {
                "delivered_qty": q,
                "leftover_qty": leftover,
                "bundle": copy.deepcopy(bundle),
                "shelter": copy.deepcopy(shelter),
            }

    def sweep_expired_claims(self, request_id: str = "sweep") -> list[dict[str, Any]]:
        now_epoch = utc_now_epoch()
        now_iso = utc_now_iso()
        released: list[dict[str, Any]] = []
        with self._lock:
            for bundle in self._bundles.values():
                exp = bundle.get("claim_expires_at")
                if bundle.get("status") == "CLAIMED" and exp is not None and int(exp) < now_epoch:
                    version_before = int(bundle.get("version", 1))
                    prev_owner = bundle.get("claimed_by_name") or "volunteer"
                    bundle["status"] = "AVAILABLE"
                    bundle["claimed_by"] = None
                    bundle["claimed_by_name"] = None
                    bundle["claimed_at"] = None
                    bundle["claim_expires_at"] = None
                    bundle["target_shelter_id"] = None
                    bundle["urgency_at_claim"] = None
                    bundle["version"] = version_before + 1
                    bundle["updated_at"] = now_iso
                    self._append_log_unlocked(
                        {
                            "kind": "SWEEP",
                            "message": f"auto-released expired claim on {bundle['bundle_id']} (was {prev_owner})",
                            "actor": "eventbridge-sweep",
                            "bundle_id": bundle["bundle_id"],
                            "http_status": 200,
                            "db_result": "AutoReleased",
                            "condition_expression": SWEEP_CONDITION_EXPR,
                            "version_before": version_before,
                            "version_after": bundle["version"],
                            "request_id": request_id,
                        }
                    )
                    released.append(copy.deepcopy(bundle))
        return released

    def patch_shelter(
        self,
        shelter_id: str,
        updates: dict[str, Any],
        actor: str,
        request_id: str,
    ) -> dict[str, Any]:
        start = time.perf_counter()
        with self._lock:
            shelter = self._shelters.get(shelter_id)
            if shelter is None:
                raise NotFoundError(f"Shelter '{shelter_id}' not found.")
            version_before = int(shelter.get("version", 1))
            now_iso = utc_now_iso()

            changed_parts: list[str] = []
            if "remaining_needed" in updates:
                new_rem = int(updates["remaining_needed"])
                if new_rem < 0:
                    raise ConflictError(
                        code="INVALID_NEED",
                        message="remaining_needed cannot be negative.",
                        details={"condition_expression": SHELTER_PATCH_CONDITION_EXPR},
                    )
                old_rem = int(shelter.get("remaining_needed", 0))
                shelter["remaining_needed"] = new_rem
                if new_rem != old_rem:
                    shelter["last_need_change_at"] = now_iso
                # Keep needed_total consistent if remaining exceeds it
                if new_rem + int(shelter.get("fulfilled", 0)) > int(shelter.get("needed_total", 0)):
                    shelter["needed_total"] = new_rem + int(shelter.get("fulfilled", 0))
                changed_parts.append(f"remaining {old_rem}->{new_rem}")

            if "temp_c" in updates:
                old_temp = shelter.get("temp_c")
                shelter["temp_c"] = float(updates["temp_c"])
                changed_parts.append(f"temp {old_temp}C->{shelter['temp_c']}C")

            if "urgency" in updates:
                old_urg = shelter.get("urgency")
                shelter["urgency"] = updates["urgency"]
                changed_parts.append(f"urgency {old_urg}->{shelter['urgency']}")

            cold_wave_msg = updates.get("_cold_wave_note")
            if cold_wave_msg:
                changed_parts.append(str(cold_wave_msg))

            shelter["version"] = version_before + 1
            shelter["updated_at"] = now_iso

            latency_ms = (time.perf_counter() - start) * 1000.0
            self._append_log_unlocked(
                {
                    "kind": "SHELTER_NEED_CHANGED",
                    "message": f"shelter {shelter_id} updated: {', '.join(changed_parts) or 'no-op'}",
                    "actor": actor,
                    "shelter_id": shelter_id,
                    "http_status": 200,
                    "db_result": "ConditionalCheckPassed",
                    "condition_expression": SHELTER_PATCH_CONDITION_EXPR,
                    "version_before": version_before,
                    "version_after": shelter["version"],
                    "latency_ms": latency_ms,
                    "request_id": request_id,
                }
            )
            return copy.deepcopy(shelter)

    def log_activity(self, entry: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            return self._append_log_unlocked(entry)

    def list_activity(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            sliced = self._activity[-limit:] if limit > 0 else []
            return copy.deepcopy(list(reversed(sliced)))

    def get_idempotency(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._idempotency.get(key)
            if item is None:
                return None
            if item.get("expires_at", 0) < utc_now_epoch():
                self._idempotency.pop(key, None)
                return None
            if "body" not in item:
                return None
            return copy.deepcopy(item)

    def reserve_idempotency(self, key: str) -> bool:
        with self._lock:
            existing = self._idempotency.get(key)
            if existing is not None and existing.get("expires_at", 0) >= utc_now_epoch():
                return False
            self._idempotency[key] = {
                "pk": f"IDEM#{key}",
                "sk": "v1",
                "status": "PENDING",
                "expires_at": utc_now_epoch() + IDEMPOTENCY_TTL_SECONDS,
            }
            return True

    def save_idempotency(self, key: str, status_code: int, body: dict[str, Any]) -> None:
        with self._lock:
            self._idempotency[key] = {
                "pk": f"IDEM#{key}",
                "sk": "v1",
                "status": "DONE",
                "status_code": int(status_code),
                "body": copy.deepcopy(body),
                "expires_at": utc_now_epoch() + IDEMPOTENCY_TTL_SECONDS,
            }
