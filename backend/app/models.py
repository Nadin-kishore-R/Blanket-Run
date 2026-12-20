"""Lightweight JSON-safe helpers, Decimal encoding, and validation."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import json
from typing import Any

from app.config import VALID_BUNDLE_STATUSES, VALID_ITEM_TYPES, VALID_URGENCIES
from app.errors import BadRequestError


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def utc_now_epoch() -> int:
    return int(datetime.now(timezone.utc).timestamp())


class DynamoJSONEncoder(json.JSONEncoder):
    """Safely encode DynamoDB Decimal values (preserving ints as ints)."""

    def default(self, obj: Any) -> Any:
        if isinstance(obj, Decimal):
            if obj == int(obj):
                return int(obj)
            return float(obj)
        return super().default(obj)


def sanitize_value(value: Any) -> Any:
    """Recursively convert Decimal values to int or float for API responses."""
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    if isinstance(value, dict):
        return {k: sanitize_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize_value(v) for v in value]
    return value


def json_dumps(data: Any) -> str:
    return json.dumps(data, cls=DynamoJSONEncoder, separators=(",", ":"))


def require_non_empty_str(body: dict[str, Any], field: str) -> str:
    val = body.get(field)
    if not isinstance(val, str) or not val.strip():
        raise BadRequestError(f"Field '{field}' must be a non-empty string.")
    return val.strip()


def validate_item_type(item_type: str | None) -> str | None:
    if item_type is None or item_type == "":
        return None
    norm = item_type.strip().upper()
    if norm not in VALID_ITEM_TYPES:
        raise BadRequestError(
            f"Invalid item_type '{item_type}'. Expected one of: {', '.join(VALID_ITEM_TYPES)}."
        )
    return norm


def validate_bundle_status(status: str | None) -> str | None:
    if status is None or status == "":
        return None
    norm = status.strip().upper()
    if norm not in VALID_BUNDLE_STATUSES:
        raise BadRequestError(
            f"Invalid status '{status}'. Expected one of: {', '.join(VALID_BUNDLE_STATUSES)}."
        )
    return norm


def validate_urgency(urgency: str) -> str:
    norm = urgency.strip().upper()
    if norm not in VALID_URGENCIES:
        raise BadRequestError(
            f"Invalid urgency '{urgency}'. Expected one of: {', '.join(VALID_URGENCIES)}."
        )
    return norm


def validate_int(value: Any, field: str, minimum: int = 0, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BadRequestError(f"Field '{field}' must be a number.")
    ival = int(value)
    if ival < minimum:
        raise BadRequestError(f"Field '{field}' must be >= {minimum}.")
    if maximum is not None and ival > maximum:
        raise BadRequestError(f"Field '{field}' must be <= {maximum}.")
    return ival


def validate_float(value: Any, field: str, minimum: float | None = None, maximum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BadRequestError(f"Field '{field}' must be a number.")
    fval = float(value)
    if minimum is not None and fval < minimum:
        raise BadRequestError(f"Field '{field}' must be >= {minimum}.")
    if maximum is not None and fval > maximum:
        raise BadRequestError(f"Field '{field}' must be <= {maximum}.")
    return fval
