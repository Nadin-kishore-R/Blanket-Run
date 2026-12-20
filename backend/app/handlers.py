"""AWS Lambda entry point handling API Gateway HTTP API v2 and EventBridge sweep events."""

from __future__ import annotations

import base64
import uuid
from typing import Any

from app.config import load_settings
from app.models import json_dumps
from app.router import dispatch
from app.service import BlanketService
from app.store.dynamo_store import DynamoStore
from app.store.local_store import LocalStore
from seed_data import get_seed_bundles, get_seed_shelters

_SERVICE: BlanketService | None = None


def _get_service() -> BlanketService:
    global _SERVICE
    if _SERVICE is None:
        settings = load_settings()
        if settings.use_local_store:
            store = LocalStore()
            store.seed(get_seed_bundles(), get_seed_shelters(), reset=True)
        else:
            store = DynamoStore(settings)
        _SERVICE = BlanketService(store=store, settings=settings)
    return _SERVICE


def _cors_headers(origin: str) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Headers": "Content-Type,X-Volunteer-Id,Idempotency-Key,X-Request-Id",
        "Access-Control-Allow-Methods": "GET,POST,PATCH,PUT,DELETE,OPTIONS",
        "Access-Control-Expose-Headers": "X-Request-Id",
    }


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    service = _get_service()
    req_id = getattr(context, "aws_request_id", None) or uuid.uuid4().hex[:12]

    # EventBridge scheduled sweep event
    if event.get("source") == "aws.events" or event.get("detail-type") == "Scheduled Event" or event.get("action") == "sweep":
        released = service.store.sweep_expired_claims(request_id=f"eb-{req_id[:8]}")
        return {
            "status": "sweep_complete",
            "released_count": len(released),
            "released_bundle_ids": [b["bundle_id"] for b in released],
        }

    # API Gateway HTTP API (payload format 2.0)
    http_ctx = event.get("requestContext", {}).get("http", {})
    method = http_ctx.get("method") or event.get("httpMethod") or "GET"
    raw_path = event.get("rawPath") or event.get("path") or "/"
    query = event.get("queryStringParameters") or {}
    headers = event.get("headers") or {}

    raw_body = event.get("body")
    if raw_body and event.get("isBase64Encoded"):
        raw_body = base64.b64decode(raw_body).decode("utf-8")

    allowed = service.settings.allowed_origins or "*"
    if method.upper() == "OPTIONS":
        return {"statusCode": 204, "headers": _cors_headers(allowed), "body": ""}

    status_code, payload = dispatch(
        service=service,
        method=method,
        path=raw_path,
        query=query,
        raw_body=raw_body,
        headers=headers,
        request_id=req_id,
    )
    resp_headers = _cors_headers(allowed)
    resp_headers["X-Request-Id"] = req_id
    return {
        "statusCode": status_code,
        "headers": resp_headers,
        "body": json_dumps(payload),
    }
