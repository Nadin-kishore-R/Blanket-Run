"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

APP_VERSION = "1.0.0"

VOLUNTEERS: dict[str, dict[str, str]] = {
    "vol_a": {"id": "vol_a", "name": "Aarav", "city": "Chennai"},
    "vol_b": {"id": "vol_b", "name": "Priya", "city": "Delhi"},
    "vol_c": {"id": "vol_c", "name": "Karthik", "city": "Lucknow"},
}

DEFAULT_VOLUNTEER_ID = "vol_a"

VALID_ITEM_TYPES = ("BLANKET", "JACKET", "THERMAL_KIT")
VALID_BUNDLE_STATUSES = ("AVAILABLE", "CLAIMED", "DELIVERED")
VALID_URGENCIES = ("MEDIUM", "HIGH", "CRITICAL")
URGENCY_RANK = {"MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}

ACTIVITY_TTL_SECONDS = 24 * 60 * 60  # 24 hours
IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    use_local_store: bool
    aws_region: str
    donations_table: str
    shelters_table: str
    activity_log_table: str
    claim_ttl_seconds: int
    allowed_origins: str
    log_level: str
    git_sha: str | None


def load_settings() -> Settings:
    return Settings(
        use_local_store=_parse_bool(os.getenv("USE_LOCAL_STORE"), default=True),
        aws_region=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1")),
        donations_table=os.getenv("DONATIONS_TABLE", "blanket-run-donations"),
        shelters_table=os.getenv("SHELTERS_TABLE", "blanket-run-shelters"),
        activity_log_table=os.getenv("ACTIVITY_LOG_TABLE", "blanket-run-activity-log"),
        claim_ttl_seconds=int(os.getenv("CLAIM_TTL_SECONDS", "600")),
        allowed_origins=os.getenv("ALLOWED_ORIGINS", "*"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        git_sha=os.getenv("GIT_SHA") or None,
    )
