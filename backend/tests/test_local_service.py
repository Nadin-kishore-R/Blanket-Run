"""Tests covering concurrency, atomic delivery, alerts, idempotency, and scoring on LocalStore."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
import sys

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.config import load_settings
from app.errors import ConflictError
from app.models import utc_now_epoch
from app.router import dispatch
from app.scoring import compute_priority_score
from app.service import BlanketService
from app.store.local_store import LocalStore
from seed_data import get_seed_bundles, get_seed_shelters


@pytest.fixture()
def svc() -> BlanketService:
    os.environ["USE_LOCAL_STORE"] = "true"
    settings = load_settings()
    store = LocalStore()
    store.seed(get_seed_bundles(), get_seed_shelters(), reset=True)
    return BlanketService(store=store, settings=settings)


def test_50_threads_claim_one_bundle_single_winner(svc: BlanketService) -> None:
    def worker(i: int) -> str:
        try:
            svc.claim_bundle(
                bundle_id="B-101",
                body={"shelter_id": "S-201"},
                volunteer_id="vol_a" if i % 2 == 0 else "vol_b",
                request_id=f"req-{i}",
            )
            return "OK"
        except ConflictError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=50) as pool:
        outcomes = list(pool.map(worker, range(50)))

    assert outcomes.count("OK") == 1
    assert outcomes.count("ALREADY_CLAIMED") == 49
    bundle = svc.store.get_bundle("B-101")
    assert bundle is not None
    assert bundle["status"] == "CLAIMED"
    assert bundle["version"] == 2


def test_release_only_allowed_by_owner(svc: BlanketService) -> None:
    status, _ = svc.claim_bundle("B-102", {"shelter_id": "S-201"}, "vol_a", "r1")
    assert status == 200

    with pytest.raises(ConflictError) as exc_info:
        svc.release_bundle("B-102", "vol_b", "r2")
    assert exc_info.value.code == "NOT_YOUR_CLAIM"

    released = svc.release_bundle("B-102", "vol_a", "r3")
    assert released["bundle"]["status"] == "AVAILABLE"
    assert released["bundle"]["claimed_by"] is None


def test_partial_fulfilment_25_to_10_returns_15_available(svc: BlanketService) -> None:
    # B-101 has 25 blankets; S-203 (Chennai Egmore) has remaining_needed == 10
    status, _ = svc.claim_bundle("B-101", {"shelter_id": "S-203"}, "vol_a", "r1")
    assert status == 200

    status, result = svc.deliver_bundle("B-101", "vol_a", "r2")
    assert status == 200
    assert result["delivered_qty"] == 10
    assert result["leftover_qty"] == 15
    assert result["shelter"]["remaining_needed"] == 0
    assert result["shelter"]["fulfilled"] == 18
    assert result["bundle"]["status"] == "AVAILABLE"
    assert result["bundle"]["quantity_remaining"] == 15
    assert result["bundle"]["claimed_by"] is None


def test_two_concurrent_delivers_never_go_negative(svc: BlanketService) -> None:
    # Two bundles (25 and 40) both heading to S-203 (remaining_needed == 10)
    svc.claim_bundle("B-101", {"shelter_id": "S-203"}, "vol_a", "c1")
    svc.claim_bundle("B-102", {"shelter_id": "S-203"}, "vol_b", "c2")

    def deliver(args: tuple[str, str]) -> tuple[str, int]:
        bid, vid = args
        try:
            _, res = svc.deliver_bundle(bid, vid, f"d-{bid}")
            return ("OK", res["delivered_qty"])
        except ConflictError as exc:
            return (exc.code, 0)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(deliver, [("B-101", "vol_a"), ("B-102", "vol_b")]))

    codes = [o[0] for o in outcomes]
    delivered_total = sum(o[1] for o in outcomes)
    assert codes.count("OK") == 1
    assert codes.count("SHELTER_NEED_CHANGED") == 1
    assert delivered_total == 10
    shelter = svc.store.get_shelter("S-203")
    assert shelter is not None
    assert shelter["remaining_needed"] == 0


def test_shelter_need_zero_triggers_alert_and_redirect(svc: BlanketService) -> None:
    svc.claim_bundle("B-103", {"shelter_id": "S-202"}, "vol_a", "c1")
    svc.patch_shelter("S-202", {"remaining_needed": 0}, "vol_b", "p1")

    active = svc.active_deliveries("vol_a")
    assert active["count"] == 1
    item = active["active"][0]
    assert item["alert"] is not None
    assert item["alert"]["type"] == "NEED_FULFILLED"
    suggested = item["suggested_shelter"]
    assert suggested is not None
    assert suggested["shelter_id"] != "S-202"
    assert suggested["remaining_needed"] > 0

    redirected = svc.redirect_bundle("B-103", {"new_shelter_id": suggested["shelter_id"]}, "vol_a", "rd1")
    assert redirected["bundle"]["target_shelter_id"] == suggested["shelter_id"]


def test_simulate_race_and_storm_via_router(svc: BlanketService) -> None:
    code, race = dispatch(
        svc,
        "POST",
        "/simulate/race",
        raw_body='{"bundle_id": "B-105", "shelter_id": "S-204"}',
    )
    assert code == 200
    statuses = sorted(r["http_status"] for r in race["results"])
    assert statuses == [200, 409]
    assert race["winner"] is not None
    assert race["loser"] is not None

    code, storm = dispatch(
        svc,
        "POST",
        "/simulate/storm",
        raw_body='{"bundle_id": "B-106", "shelter_id": "S-205", "contenders": 20}',
    )
    assert code == 200
    assert storm["wins"] == 1
    assert storm["conflicts"] == 19
    assert len(storm["results"]) == 20

    _, activity = dispatch(svc, "GET", "/activity", query={"limit": "50"})
    assert any(e["db_result"] == "ConditionalCheckFailedException" for e in activity["events"])


def test_expired_claim_auto_releases_and_blocks_deliver(svc: BlanketService) -> None:
    svc.claim_bundle("B-107", {"shelter_id": "S-207"}, "vol_a", "c1")
    # Force expiry into the past directly on store state
    with svc.store._lock:  # type: ignore[attr-defined]
        svc.store._bundles["B-107"]["claim_expires_at"] = utc_now_epoch() - 5  # type: ignore[attr-defined]

    # Deliver before sweep must fail with CLAIM_EXPIRED
    with pytest.raises(ConflictError) as exc_info:
        svc.deliver_bundle("B-107", "vol_a", "d1")
    assert exc_info.value.code == "CLAIM_EXPIRED"

    # Sweep (triggered via list_bundles) auto-releases it back to AVAILABLE
    listed = svc.list_bundles()
    b107 = next(b for b in listed["bundles"] if b["bundle_id"] == "B-107")
    assert b107["status"] == "AVAILABLE"
    assert b107["claimed_by"] is None

    activity = svc.list_activity(limit=20)
    assert any(e["db_result"] == "AutoReleased" for e in activity["events"])


def test_idempotency_key_returns_identical_response_and_mutates_once(svc: BlanketService) -> None:
    key = "idem-claim-test-123"
    s1, r1 = svc.claim_bundle("B-108", {"shelter_id": "S-206"}, "vol_a", "req-1", idempotency_key=key)
    s2, r2 = svc.claim_bundle("B-108", {"shelter_id": "S-206"}, "vol_a", "req-2", idempotency_key=key)
    assert s1 == 200 and s2 == 200
    assert r1["bundle"]["version"] == r2["bundle"]["version"] == 2
    assert r2.get("idempotency_replayed") is True

    bundle = svc.store.get_bundle("B-108")
    assert bundle is not None and bundle["version"] == 2

    dkey = "idem-deliver-test-456"
    ds1, dr1 = svc.deliver_bundle("B-108", "vol_a", "dreq-1", idempotency_key=dkey)
    ds2, dr2 = svc.deliver_bundle("B-108", "vol_a", "dreq-2", idempotency_key=dkey)
    assert ds1 == 200 and ds2 == 200
    assert dr1["delivered_qty"] == dr2["delivered_qty"] == 22
    assert dr2.get("idempotency_replayed") is True


def test_cold_wave_rule_and_scoring_determinism() -> None:
    os.environ["USE_LOCAL_STORE"] = "true"
    store = LocalStore()
    store.seed(get_seed_bundles(), get_seed_shelters(), reset=True)
    svc = BlanketService(store=store, settings=load_settings())

    # S-203 starts MEDIUM at 22C; dropping to 3C escalates to HIGH
    res = svc.patch_shelter("S-203", {"temp_c": 3.0}, "vol_a", "cw1")
    assert res["shelter"]["urgency"] == "HIGH"

    # Dropping again to 2C escalates HIGH -> CRITICAL
    res2 = svc.patch_shelter("S-203", {"temp_c": 2.0}, "vol_a", "cw2")
    assert res2["shelter"]["urgency"] == "CRITICAL"

    ref = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
    sample_shelter = {
        "temp_c": -5.0,
        "needed_total": 100,
        "remaining_needed": 100,
        "last_need_change_at": "2026-12-19T00:00:00Z",
    }
    s1, b1 = compute_priority_score(sample_shelter, now=ref)
    s2, b2 = compute_priority_score(sample_shelter, now=ref)
    assert s1 == s2 == 100.0
    assert b1 == b2

    warm_shelter = {
        "temp_c": 28.0,
        "needed_total": 10,
        "remaining_needed": 0,
        "last_need_change_at": "2026-12-20T12:00:00Z",
    }
    s_low, _ = compute_priority_score(warm_shelter, now=ref)
    assert 0.0 <= s_low <= 100.0
    assert s_low < 10.0


def test_health_match_plan_and_impact_endpoints(svc: BlanketService) -> None:
    code, health = dispatch(svc, "GET", "/health")
    assert code == 200 and health["mode"] == "local"

    code, matches = dispatch(svc, "GET", "/match/suggest")
    assert code == 200 and matches["count"] > 0

    code, plan = dispatch(svc, "POST", "/plan", raw_body='{}')
    assert code == 200 and 1 <= plan["count"] <= 3

    code, impact = dispatch(svc, "GET", "/impact")
    assert code == 200 and impact["total_delivered"] > 0
