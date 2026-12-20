"""Framework-free business logic for Blanket Run."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import time
import uuid
from typing import Any

from app.config import (
    APP_VERSION,
    DEFAULT_VOLUNTEER_ID,
    URGENCY_RANK,
    VOLUNTEERS,
    Settings,
)
from app.errors import AppError, BadRequestError, ConflictError, NotFoundError
from app.matching import build_plan, suggest_matches
from app.models import (
    require_non_empty_str,
    sanitize_value,
    utc_now_epoch,
    validate_bundle_status,
    validate_float,
    validate_int,
    validate_item_type,
    validate_urgency,
)
from app.scoring import compute_priority_score
from app.store.base import BlanketStore
from seed_data import get_seed_bundles, get_seed_shelters


def _escalate_urgency(current: str) -> str:
    if current == "MEDIUM":
        return "HIGH"
    if current == "HIGH":
        return "CRITICAL"
    return current


class BlanketService:
    def __init__(self, store: BlanketStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings
        self._claim_ttl_override: int | None = None

    @property
    def claim_ttl_seconds(self) -> int:
        return self._claim_ttl_override or self.settings.claim_ttl_seconds

    def resolve_volunteer(self, volunteer_id: str | None) -> dict[str, str]:
        vid = (volunteer_id or DEFAULT_VOLUNTEER_ID).strip()
        if vid in VOLUNTEERS:
            return VOLUNTEERS[vid]
        return VOLUNTEERS[DEFAULT_VOLUNTEER_ID]

    def _enrich_shelters(self, shelters: list[dict[str, Any]]) -> list[dict[str, Any]]:
        enriched: list[dict[str, Any]] = []
        for s in shelters:
            item = sanitize_value(s)
            score, breakdown = compute_priority_score(item)
            item["priority_score"] = score
            item["score_breakdown"] = breakdown
            enriched.append(item)
        enriched.sort(
            key=lambda x: (
                1 if int(x.get("remaining_needed", 0)) > 0 else 0,
                float(x.get("priority_score", 0.0)),
                URGENCY_RANK.get(str(x.get("urgency", "MEDIUM")), 0),
            ),
            reverse=True,
        )
        return enriched

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok",
            "mode": self.store.mode,
            "region": self.settings.aws_region,
            "tables": {
                "donations": self.settings.donations_table,
                "shelters": self.settings.shelters_table,
                "activity_log": self.settings.activity_log_table,
            },
            "version": APP_VERSION,
            "git_sha": self.settings.git_sha,
            "claim_ttl_seconds": self.claim_ttl_seconds,
        }

    def list_bundles(self, status: str | None = None, item_type: str | None = None) -> dict[str, Any]:
        # Lazy sweep of expired claims on every list read
        self.store.sweep_expired_claims(request_id="lazy-sweep")
        norm_status = validate_bundle_status(status)
        norm_type = validate_item_type(item_type)
        items = [sanitize_value(b) for b in self.store.list_bundles(status=norm_status, item_type=norm_type)]
        now_epoch = utc_now_epoch()
        for b in items:
            exp = b.get("claim_expires_at")
            if b.get("status") == "CLAIMED" and exp is not None:
                b["seconds_left"] = max(0, int(exp) - now_epoch)
            else:
                b["seconds_left"] = None
        return {"bundles": items, "count": len(items)}

    def list_shelters(self) -> dict[str, Any]:
        shelters = self._enrich_shelters(self.store.list_shelters())
        return {"shelters": shelters, "count": len(shelters)}

    def stats(self) -> dict[str, Any]:
        self.store.sweep_expired_claims(request_id="lazy-sweep")
        bundles = [sanitize_value(b) for b in self.store.list_bundles()]
        shelters = [sanitize_value(s) for s in self.store.list_shelters()]
        available_bundles = sum(1 for b in bundles if b.get("status") == "AVAILABLE")
        active_deliveries = sum(1 for b in bundles if b.get("status") == "CLAIMED")
        urgent_shelters = sum(
            1
            for s in shelters
            if s.get("urgency") in ("CRITICAL", "HIGH") and int(s.get("remaining_needed", 0)) > 0
        )
        people_covered = sum(int(s.get("fulfilled", 0)) for s in shelters)
        return {
            "available_bundles": available_bundles,
            "active_deliveries": active_deliveries,
            "urgent_shelters": urgent_shelters,
            "people_covered": people_covered,
            "warmth_nights": people_covered,
            "total_bundles": len(bundles),
            "total_shelters": len(shelters),
        }

    def impact(self) -> dict[str, Any]:
        shelters = [sanitize_value(s) for s in self.store.list_shelters()]
        bundles = [sanitize_value(b) for b in self.store.list_bundles()]
        total_delivered = sum(int(s.get("fulfilled", 0)) for s in shelters)
        total_remaining = sum(int(s.get("remaining_needed", 0)) for s in shelters)
        shelters_helped = sum(1 for s in shelters if int(s.get("fulfilled", 0)) > 0)
        cities = sorted({str(s.get("city", "")) for s in shelters if s.get("city")})
        return {
            "total_delivered": total_delivered,
            "people_covered": total_delivered,
            "warmth_nights": total_delivered,
            "total_remaining_needed": total_remaining,
            "shelters_helped": shelters_helped,
            "total_shelters": len(shelters),
            "cities_count": len(cities),
            "cities": cities,
            "delivered_bundles": sum(1 for b in bundles if b.get("status") == "DELIVERED"),
            "available_items": sum(
                int(b.get("quantity_remaining", 0)) for b in bundles if b.get("status") == "AVAILABLE"
            ),
        }

    def _run_idempotent(
        self,
        idempotency_key: str | None,
        action: Any,
    ) -> tuple[int, dict[str, Any], bool]:
        if not idempotency_key:
            body = action()
            return 200, body, False

        key = idempotency_key.strip()[:128]
        existing = self.store.get_idempotency(key)
        if existing is not None:
            return int(existing["status_code"]), sanitize_value(existing["body"]), True

        reserved = self.store.reserve_idempotency(key)
        if not reserved:
            # Brief spin in case concurrent duplicate just reserved it
            for _ in range(10):
                time.sleep(0.03)
                existing = self.store.get_idempotency(key)
                if existing is not None:
                    return int(existing["status_code"]), sanitize_value(existing["body"]), True
            raise ConflictError(
                code="IDEMPOTENCY_IN_PROGRESS",
                message="Request with this Idempotency-Key is currently processing.",
            )

        try:
            body = action()
            sanitized = sanitize_value(body)
            self.store.save_idempotency(key, 200, sanitized)
            return 200, sanitized, False
        except AppError as exc:
            err_body = exc.to_body()
            self.store.save_idempotency(key, exc.status_code, err_body)
            return exc.status_code, err_body, False

    def claim_bundle(
        self,
        bundle_id: str,
        body: dict[str, Any],
        volunteer_id: str | None,
        request_id: str,
        idempotency_key: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        vol = self.resolve_volunteer(volunteer_id)
        shelter_id = require_non_empty_str(body, "shelter_id")

        def _do_claim() -> dict[str, Any]:
            shelter = self.store.get_shelter(shelter_id, consistent=True)
            if shelter is None:
                raise NotFoundError(f"Shelter '{shelter_id}' not found.")
            urgency = str(shelter.get("urgency", "MEDIUM"))
            bundle = self.store.claim_bundle(
                bundle_id=bundle_id,
                volunteer_id=vol["id"],
                volunteer_name=vol["name"],
                shelter_id=shelter_id,
                urgency_at_claim=urgency,
                claim_ttl_seconds=self.claim_ttl_seconds,
                request_id=request_id,
            )
            return {
                "bundle": sanitize_value(bundle),
                "shelter": sanitize_value(shelter),
                "request_id": request_id,
            }

        status_code, payload, replayed = self._run_idempotent(idempotency_key, _do_claim)
        if replayed and isinstance(payload, dict) and "error" not in payload:
            payload["idempotency_replayed"] = True
        return status_code, payload

    def release_bundle(
        self,
        bundle_id: str,
        volunteer_id: str | None,
        request_id: str,
    ) -> dict[str, Any]:
        vol = self.resolve_volunteer(volunteer_id)
        bundle = self.store.release_bundle(
            bundle_id=bundle_id,
            volunteer_id=vol["id"],
            volunteer_name=vol["name"],
            request_id=request_id,
        )
        return {"bundle": sanitize_value(bundle), "request_id": request_id}

    def redirect_bundle(
        self,
        bundle_id: str,
        body: dict[str, Any],
        volunteer_id: str | None,
        request_id: str,
    ) -> dict[str, Any]:
        vol = self.resolve_volunteer(volunteer_id)
        new_shelter_id = require_non_empty_str(body, "new_shelter_id")
        shelter = self.store.get_shelter(new_shelter_id, consistent=True)
        if shelter is None:
            raise NotFoundError(f"Shelter '{new_shelter_id}' not found.")
        if int(shelter.get("remaining_needed", 0)) <= 0:
            raise BadRequestError(
                f"Shelter '{shelter['name']}' already has 0 remaining need. Pick a shelter that still needs items."
            )
        bundle = self.store.redirect_bundle(
            bundle_id=bundle_id,
            volunteer_id=vol["id"],
            volunteer_name=vol["name"],
            new_shelter_id=new_shelter_id,
            new_urgency=str(shelter.get("urgency", "MEDIUM")),
            request_id=request_id,
        )
        return {
            "bundle": sanitize_value(bundle),
            "shelter": sanitize_value(shelter),
            "request_id": request_id,
        }

    def deliver_bundle(
        self,
        bundle_id: str,
        volunteer_id: str | None,
        request_id: str,
        idempotency_key: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        vol = self.resolve_volunteer(volunteer_id)

        def _do_deliver() -> dict[str, Any]:
            result = self.store.deliver_bundle(
                bundle_id=bundle_id,
                volunteer_id=vol["id"],
                volunteer_name=vol["name"],
                request_id=request_id,
            )
            return {
                "delivered_qty": result["delivered_qty"],
                "leftover_qty": result["leftover_qty"],
                "bundle": sanitize_value(result["bundle"]),
                "shelter": sanitize_value(result["shelter"]),
                "request_id": request_id,
            }

        status_code, payload, replayed = self._run_idempotent(idempotency_key, _do_deliver)
        if replayed and isinstance(payload, dict) and "error" not in payload:
            payload["idempotency_replayed"] = True
        return status_code, payload

    def active_deliveries(self, volunteer_id: str | None) -> dict[str, Any]:
        self.store.sweep_expired_claims(request_id="lazy-sweep")
        vol = self.resolve_volunteer(volunteer_id)
        bundles = [sanitize_value(b) for b in self.store.list_bundles(status="CLAIMED")]
        shelters = self._enrich_shelters(self.store.list_shelters())
        shelter_map = {s["shelter_id"]: s for s in shelters}
        open_shelters = [s for s in shelters if int(s.get("remaining_needed", 0)) > 0]
        now_epoch = utc_now_epoch()

        mine: list[dict[str, Any]] = []
        for b in bundles:
            if b.get("claimed_by") != vol["id"]:
                continue
            sid = b.get("target_shelter_id")
            shelter = shelter_map.get(sid) if sid else None
            alert: dict[str, Any] | None = None
            suggested: dict[str, Any] | None = None

            if shelter is not None:
                rem = int(shelter.get("remaining_needed", 0))
                urg_now = str(shelter.get("urgency", "MEDIUM"))
                urg_claim = str(b.get("urgency_at_claim") or "MEDIUM")

                if rem == 0:
                    candidates = [s for s in open_shelters if s["shelter_id"] != sid]
                    suggested = candidates[0] if candidates else None
                    alert = {
                        "type": "NEED_FULFILLED",
                        "message": f"{shelter['name']} no longer needs items (remaining: 0).",
                    }
                elif URGENCY_RANK.get(urg_now, 0) > URGENCY_RANK.get(urg_claim, 0):
                    candidates = [s for s in open_shelters if s["shelter_id"] != sid]
                    suggested = candidates[0] if candidates else shelter
                    alert = {
                        "type": "URGENCY_SPIKE",
                        "message": (
                            f"Urgency spiked at {shelter['name']} ({urg_claim} → {urg_now}) "
                            f"due to cold wave ({shelter.get('temp_c')}°C)."
                        ),
                    }
                # Even if current shelter didn't drop to 0, check if another shelter spiked to CRITICAL
                # while this route is heading to a lower-priority shelter.
                elif urg_now != "CRITICAL":
                    crit = next(
                        (s for s in open_shelters if s["urgency"] == "CRITICAL" and s["shelter_id"] != sid),
                        None,
                    )
                    if crit is not None and float(crit.get("priority_score", 0)) >= float(shelter.get("priority_score", 0)) + 20:
                        # Surface informational suggestion only if significant gap
                        pass

            exp = b.get("claim_expires_at")
            seconds_left = max(0, int(exp) - now_epoch) if exp is not None else None
            mine.append(
                {
                    "bundle": b,
                    "shelter": shelter,
                    "alert": alert,
                    "suggested_shelter": suggested,
                    "seconds_left": seconds_left,
                }
            )
        return {"volunteer": vol, "active": mine, "count": len(mine)}

    def patch_shelter(
        self,
        shelter_id: str,
        body: dict[str, Any],
        volunteer_id: str | None,
        request_id: str,
    ) -> dict[str, Any]:
        vol = self.resolve_volunteer(volunteer_id)
        existing = self.store.get_shelter(shelter_id, consistent=True)
        if existing is None:
            raise NotFoundError(f"Shelter '{shelter_id}' not found.")

        updates: dict[str, Any] = {}
        if "remaining_needed" in body and body["remaining_needed"] is not None:
            updates["remaining_needed"] = validate_int(body["remaining_needed"], "remaining_needed", minimum=0, maximum=10000)

        if "urgency" in body and body["urgency"] is not None:
            updates["urgency"] = validate_urgency(str(body["urgency"]))

        if "temp_c" in body and body["temp_c"] is not None:
            temp_c = validate_float(body["temp_c"], "temp_c", minimum=-30.0, maximum=50.0)
            updates["temp_c"] = round(temp_c, 1)
            # Cold-wave rule: if temp_c <= 5 and urgency is below CRITICAL, auto-escalate one level
            current_urg = str(updates.get("urgency") or existing.get("urgency") or "MEDIUM")
            if temp_c <= 5.0 and current_urg != "CRITICAL":
                escalated = _escalate_urgency(current_urg)
                updates["urgency"] = escalated
                updates["_cold_wave_note"] = f"cold-wave auto-escalation {current_urg}->{escalated}"

        if not updates:
            raise BadRequestError("Provide at least one of: remaining_needed, urgency, temp_c.")

        updated = self.store.patch_shelter(shelter_id, updates, actor=vol["name"], request_id=request_id)
        enriched = self._enrich_shelters([updated])[0]
        return {"shelter": enriched, "request_id": request_id}

    def suggest_matches(self) -> dict[str, Any]:
        bundles = [sanitize_value(b) for b in self.store.list_bundles(status="AVAILABLE")]
        shelters = self._enrich_shelters(self.store.list_shelters())
        suggestions = suggest_matches(bundles, shelters)
        return {"suggestions": suggestions, "count": len(suggestions)}

    def plan_run(self, body: dict[str, Any] | None = None) -> dict[str, Any]:
        bundles = [sanitize_value(b) for b in self.store.list_bundles(status="AVAILABLE")]
        shelters = self._enrich_shelters(self.store.list_shelters())
        limit = 3
        if body and body.get("limit") is not None:
            limit = validate_int(body["limit"], "limit", minimum=1, maximum=5)
        steps = build_plan(bundles, shelters, limit=limit)
        return {"plan": steps, "count": len(steps)}

    def simulate_race(self, body: dict[str, Any], request_id: str) -> dict[str, Any]:
        self.store.sweep_expired_claims(request_id="race-sweep")
        bundle_id = body.get("bundle_id")
        shelter_id = body.get("shelter_id")

        if not bundle_id:
            avail = self.store.list_bundles(status="AVAILABLE")
            if not avail:
                raise ConflictError("NO_AVAILABLE_BUNDLE", "No available bundle to race on. Click Reset first.")
            bundle_id = avail[0]["bundle_id"]
        if not shelter_id:
            open_shelters = [s for s in self.store.list_shelters() if int(s.get("remaining_needed", 0)) > 0]
            if not open_shelters:
                raise ConflictError("NO_OPEN_SHELTER", "No shelter with remaining need. Click Reset first.")
            shelter_id = open_shelters[0]["shelter_id"]

        shelter = self.store.get_shelter(shelter_id, consistent=True)
        if shelter is None:
            raise NotFoundError(f"Shelter '{shelter_id}' not found.")

        # If target bundle isn't currently AVAILABLE, make the race deterministic by reporting conflict cleanly
        target = self.store.get_bundle(bundle_id, consistent=True)
        if target is None:
            raise NotFoundError(f"Bundle '{bundle_id}' not found.")

        contenders = [VOLUNTEERS["vol_a"], VOLUNTEERS["vol_b"]]

        def _attempt(vol: dict[str, str]) -> dict[str, Any]:
            t0 = time.perf_counter()
            req_id = f"{request_id}-{vol['id']}"
            try:
                bundle = self.store.claim_bundle(
                    bundle_id=bundle_id,
                    volunteer_id=vol["id"],
                    volunteer_name=vol["name"],
                    shelter_id=shelter_id,
                    urgency_at_claim=str(shelter.get("urgency", "MEDIUM")),
                    claim_ttl_seconds=self.claim_ttl_seconds,
                    request_id=req_id,
                )
                return {
                    "volunteer_id": vol["id"],
                    "volunteer_name": vol["name"],
                    "http_status": 200,
                    "outcome": "WINNER",
                    "db_result": "ConditionalCheckPassed",
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "version": int(bundle.get("version", 1)),
                    "message": f"Claimed {bundle_id} for {shelter['name']}.",
                }
            except ConflictError as exc:
                return {
                    "volunteer_id": vol["id"],
                    "volunteer_name": vol["name"],
                    "http_status": 409,
                    "outcome": "CONFLICT",
                    "db_result": "ConditionalCheckFailedException",
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "error": exc.to_body()["error"],
                    "message": exc.message,
                }

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(_attempt, vol) for vol in contenders]
            results = [f.result() for f in futures]

        winner = next((r for r in results if r["http_status"] == 200), None)
        loser = next((r for r in results if r["http_status"] == 409), None)
        return {
            "bundle_id": bundle_id,
            "shelter_id": shelter_id,
            "winner": winner,
            "loser": loser,
            "results": results,
            "wins": sum(1 for r in results if r["http_status"] == 200),
            "conflicts": sum(1 for r in results if r["http_status"] == 409),
        }

    def simulate_storm(self, body: dict[str, Any], request_id: str) -> dict[str, Any]:
        self.store.sweep_expired_claims(request_id="storm-sweep")
        bundle_id = body.get("bundle_id")
        shelter_id = body.get("shelter_id")
        contenders_count = validate_int(body.get("contenders", 20), "contenders", minimum=2, maximum=50)

        if not bundle_id:
            avail = self.store.list_bundles(status="AVAILABLE")
            if not avail:
                raise ConflictError("NO_AVAILABLE_BUNDLE", "No available bundle for Race Storm. Click Reset first.")
            bundle_id = avail[0]["bundle_id"]
        if not shelter_id:
            open_shelters = [s for s in self.store.list_shelters() if int(s.get("remaining_needed", 0)) > 0]
            if not open_shelters:
                raise ConflictError("NO_OPEN_SHELTER", "No shelter with remaining need. Click Reset first.")
            shelter_id = open_shelters[0]["shelter_id"]

        shelter = self.store.get_shelter(shelter_id, consistent=True)
        if shelter is None:
            raise NotFoundError(f"Shelter '{shelter_id}' not found.")

        names = [
            "Aarav", "Priya", "Karthik", "Ananya", "Rohan", "Meera", "Vikram", "Neha",
            "Arjun", "Divya", "Siddharth", "Kavya", "Aditya", "Pooja", "Rahul", "Ishita",
            "Nikhil", "Sneha", "Manish", "Tanvi",
        ]
        contenders = [
            {"id": f"storm_{i+1}", "name": f"{names[i % len(names)]} #{i+1}"}
            for i in range(contenders_count)
        ]

        def _attempt(idx: int, vol: dict[str, str]) -> dict[str, Any]:
            t0 = time.perf_counter()
            req_id = f"{request_id}-s{idx+1}"
            try:
                bundle = self.store.claim_bundle(
                    bundle_id=bundle_id,
                    volunteer_id=vol["id"],
                    volunteer_name=vol["name"],
                    shelter_id=shelter_id,
                    urgency_at_claim=str(shelter.get("urgency", "MEDIUM")),
                    claim_ttl_seconds=self.claim_ttl_seconds,
                    request_id=req_id,
                )
                return {
                    "lane": idx + 1,
                    "volunteer_id": vol["id"],
                    "volunteer_name": vol["name"],
                    "http_status": 200,
                    "outcome": "WINNER",
                    "db_result": "ConditionalCheckPassed",
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "version": int(bundle.get("version", 1)),
                }
            except ConflictError as exc:
                return {
                    "lane": idx + 1,
                    "volunteer_id": vol["id"],
                    "volunteer_name": vol["name"],
                    "http_status": 409,
                    "outcome": "CONFLICT",
                    "db_result": "ConditionalCheckFailedException",
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "error": exc.to_body()["error"],
                }

        with ThreadPoolExecutor(max_workers=min(20, contenders_count)) as pool:
            futures = [pool.submit(_attempt, i, vol) for i, vol in enumerate(contenders)]
            results = [f.result() for f in futures]

        winner = next((r for r in results if r["http_status"] == 200), None)
        wins = sum(1 for r in results if r["http_status"] == 200)
        conflicts = sum(1 for r in results if r["http_status"] == 409)
        return {
            "bundle_id": bundle_id,
            "shelter_id": shelter_id,
            "contenders": contenders_count,
            "winner": winner,
            "wins": wins,
            "conflicts": conflicts,
            "results": results,
        }

    def list_activity(self, limit: int = 50) -> dict[str, Any]:
        safe_limit = max(1, min(200, int(limit)))
        events = [sanitize_value(e) for e in self.store.list_activity(limit=safe_limit)]
        return {"events": events, "count": len(events)}

    def reset_demo(self, body: dict[str, Any] | None = None) -> dict[str, Any]:
        ttl = None
        if body and body.get("claim_ttl_seconds") is not None:
            ttl = validate_int(body["claim_ttl_seconds"], "claim_ttl_seconds", minimum=10, maximum=3600)
            self._claim_ttl_override = ttl
        else:
            self._claim_ttl_override = None

        bundles = get_seed_bundles()
        shelters = get_seed_shelters()
        self.store.seed(bundles, shelters, reset=True)
        return {
            "status": "reset",
            "bundles": len(bundles),
            "shelters": len(shelters),
            "claim_ttl_seconds": self.claim_ttl_seconds,
            "request_id": f"reset-{uuid.uuid4().hex[:8]}",
        }
