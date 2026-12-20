"""Explainable Cold-Wave Priority Score calculation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def clamp(val: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, val))


def _hours_since(iso_ts: str | None, now: datetime | None = None) -> float:
    if not iso_ts:
        return 0.0
    try:
        parsed = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        ref = now or datetime.now(timezone.utc)
        delta_hours = (ref - parsed).total_seconds() / 3600.0
        return max(0.0, delta_hours)
    except ValueError:
        return 0.0


def compute_priority_score(
    shelter: dict[str, Any],
    now: datetime | None = None,
) -> tuple[float, dict[str, float]]:
    """
    priority_score = 100 * (0.40*cold + 0.30*unmet + 0.20*wait + 0.10*scale)

    Bounded deterministically to [0.0, 100.0].
    """
    temp_c = float(shelter.get("temp_c", 15.0))
    needed_total = max(1.0, float(shelter.get("needed_total", 1)))
    remaining_needed = max(0.0, float(shelter.get("remaining_needed", 0)))
    hours_waiting = _hours_since(shelter.get("last_need_change_at"), now=now)

    cold = clamp((15.0 - temp_c) / 15.0, 0.0, 1.0)
    unmet = clamp(remaining_needed / needed_total, 0.0, 1.0)
    wait = clamp(hours_waiting / 12.0, 0.0, 1.0)
    scale = clamp(needed_total / 60.0, 0.0, 1.0)

    raw_score = 100.0 * (0.40 * cold + 0.30 * unmet + 0.20 * wait + 0.10 * scale)
    score = round(clamp(raw_score, 0.0, 100.0), 1)

    breakdown = {
        "cold": round(cold, 3),
        "cold_pts": round(40.0 * cold, 1),
        "unmet": round(unmet, 3),
        "unmet_pts": round(30.0 * unmet, 1),
        "wait": round(wait, 3),
        "wait_pts": round(20.0 * wait, 1),
        "scale": round(scale, 3),
        "scale_pts": round(10.0 * scale, 1),
        "hours_waiting": round(hours_waiting, 2),
        "temp_c": round(temp_c, 1),
    }
    return score, breakdown
