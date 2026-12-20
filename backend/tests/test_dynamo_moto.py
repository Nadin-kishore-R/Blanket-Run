"""Tests for DynamoStore and Lambda handler using moto DynamoDB emulation."""

from __future__ import annotations

import json
import os
import sys

import boto3
import pytest
from moto import mock_aws

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.config import load_settings
from app.errors import ConflictError
from app.handlers import lambda_handler
from app.models import utc_now_epoch
from app.service import BlanketService
from app.store.dynamo_store import DynamoStore
from seed_data import get_seed_bundles, get_seed_shelters

REGION = "ap-south-1"
DONATIONS_TBL = "test-donations"
SHELTERS_TBL = "test-shelters"
ACTIVITY_TBL = "test-activity"


def _create_tables() -> None:
    ddb = boto3.client("dynamodb", region_name=REGION)
    ddb.create_table(
        TableName=DONATIONS_TBL,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "bundle_id", "AttributeType": "S"},
            {"AttributeName": "status", "AttributeType": "S"},
        ],
        KeySchema=[{"AttributeName": "bundle_id", "KeyType": "HASH"}],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "status-index",
                "KeySchema": [{"AttributeName": "status", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
    )
    ddb.create_table(
        TableName=SHELTERS_TBL,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": "shelter_id", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "shelter_id", "KeyType": "HASH"}],
    )
    ddb.create_table(
        TableName=ACTIVITY_TBL,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "pk", "AttributeType": "S"},
            {"AttributeName": "sk", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "pk", "KeyType": "HASH"},
            {"AttributeName": "sk", "KeyType": "RANGE"},
        ],
    )


@pytest.fixture()
def moto_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SECURITY_TOKEN", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_REGION", REGION)
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)
    monkeypatch.setenv("USE_LOCAL_STORE", "false")
    monkeypatch.setenv("DONATIONS_TABLE", DONATIONS_TBL)
    monkeypatch.setenv("SHELTERS_TABLE", SHELTERS_TBL)
    monkeypatch.setenv("ACTIVITY_LOG_TABLE", ACTIVITY_TBL)

    with mock_aws():
        _create_tables()
        settings = load_settings()
        store = DynamoStore(settings)
        store.seed(get_seed_bundles(), get_seed_shelters(), reset=True)
        # Reset cached Lambda singleton so it picks up the mocked tables
        import app.handlers as handlers_mod

        handlers_mod._SERVICE = BlanketService(store=store, settings=settings)
        yield store, settings
        handlers_mod._SERVICE = None


def test_dynamo_claim_conflict_and_partial_deliver(moto_env) -> None:
    store, settings = moto_env
    svc = BlanketService(store=store, settings=settings)

    # First claim succeeds
    status, claimed = svc.claim_bundle("B-101", {"shelter_id": "S-203"}, "vol_a", "req-1")
    assert status == 200
    assert claimed["bundle"]["status"] == "CLAIMED"

    # Second claim fails with ConditionalCheckFailedException -> 409 ALREADY_CLAIMED
    with pytest.raises(ConflictError) as exc_info:
        svc.claim_bundle("B-101", {"shelter_id": "S-203"}, "vol_b", "req-2")
    assert exc_info.value.code == "ALREADY_CLAIMED"
    assert exc_info.value.details["db_result"] == "ConditionalCheckFailedException"

    # Non-owner release fails
    with pytest.raises(ConflictError) as exc_rel:
        svc.release_bundle("B-101", "vol_b", "req-3")
    assert exc_rel.value.code == "NOT_YOUR_CLAIM"

    # Atomic TransactWriteItems partial delivery: 25 -> need 10 => leftover 15 AVAILABLE
    d_status, delivered = svc.deliver_bundle("B-101", "vol_a", "req-4")
    assert d_status == 200
    assert delivered["delivered_qty"] == 10
    assert delivered["leftover_qty"] == 15
    assert delivered["bundle"]["status"] == "AVAILABLE"
    assert delivered["bundle"]["quantity_remaining"] == 15
    assert isinstance(delivered["bundle"]["updated_at"], str)
    assert delivered["shelter"]["remaining_needed"] == 0

    activity = svc.list_activity(limit=20)
    db_results = {e["db_result"] for e in activity["events"]}
    assert "ConditionalCheckFailedException" in db_results
    assert "TransactionCommitted" in db_results


def test_dynamo_lambda_handler_http_and_eventbridge_sweep(moto_env) -> None:
    store, _ = moto_env

    # HTTP GET /health
    resp = lambda_handler(
        {"requestContext": {"http": {"method": "GET"}}, "rawPath": "/health"},
        None,
    )
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["mode"] == "aws"

    # HTTP POST /simulate/race
    race_resp = lambda_handler(
        {
            "requestContext": {"http": {"method": "POST"}},
            "rawPath": "/simulate/race",
            "body": json.dumps({"bundle_id": "B-102", "shelter_id": "S-201"}),
        },
        None,
    )
    assert race_resp["statusCode"] == 200
    race = json.loads(race_resp["body"])
    assert sorted(r["http_status"] for r in race["results"]) == [200, 409]

    # Force B-102 claim expiry and trigger EventBridge sweep
    store.donations.update_item(
        Key={"bundle_id": "B-102"},
        UpdateExpression="SET claim_expires_at = :exp",
        ExpressionAttributeValues={":exp": utc_now_epoch() - 60},
    )
    sweep = lambda_handler({"source": "aws.events", "detail-type": "Scheduled Event"}, None)
    assert sweep["released_count"] == 1
    assert "B-102" in sweep["released_bundle_ids"]
    b102 = store.get_bundle("B-102")
    assert b102 is not None and b102["status"] == "AVAILABLE"
    assert isinstance(b102["updated_at"], str)


def test_dynamo_idempotency_and_cold_wave(moto_env) -> None:
    store, settings = moto_env
    svc = BlanketService(store=store, settings=settings)

    s1, r1 = svc.claim_bundle("B-104", {"shelter_id": "S-206"}, "vol_a", "i1", idempotency_key="k-1")
    s2, r2 = svc.claim_bundle("B-104", {"shelter_id": "S-206"}, "vol_a", "i2", idempotency_key="k-1")
    assert s1 == 200 and s2 == 200
    assert r1["bundle"]["version"] == r2["bundle"]["version"] == 2
    assert r2.get("idempotency_replayed") is True

    patched = svc.patch_shelter("S-203", {"temp_c": 3.0}, "vol_b", "cw-1")
    assert patched["shelter"]["urgency"] == "HIGH"
    assert patched["shelter"]["temp_c"] == 3.0
