"""Smart Match Engine: pair available bundles with shelters using priority, fit, and proximity."""

from __future__ import annotations

import math
from typing import Any


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def score_match(bundle: dict[str, Any], shelter: dict[str, Any]) -> dict[str, Any]:
    qty = max(1, int(bundle.get("quantity_remaining", 0)))
    remaining = max(0, int(shelter.get("remaining_needed", 0)))
    if remaining == 0:
        return {
            "shelter_id": shelter["shelter_id"],
            "shelter_name": shelter["name"],
            "city": shelter.get("city", ""),
            "match_score": 0.0,
            "fit": 0.0,
            "proximity": 0.0,
            "distance_km": 0.0,
            "priority_score": float(shelter.get("priority_score", 0.0)),
            "explanation": "Shelter need is already fulfilled.",
        }

    priority_score = float(shelter.get("priority_score", 0.0))
    fit = min(qty, remaining) / float(qty)
    same_city = str(bundle.get("city", "")).strip().lower() == str(shelter.get("city", "")).strip().lower()
    proximity = 1.0 if same_city else 0.6
    dist_km = haversine_km(
        float(bundle.get("lat", 0.0)),
        float(bundle.get("lon", 0.0)),
        float(shelter.get("lat", 0.0)),
        float(shelter.get("lon", 0.0)),
    )

    match_score = round(priority_score * fit * proximity, 2)
    # Small distance tiebreak (does not dominate the formula)
    sort_key = (match_score, -dist_km)

    loc_note = f"same city ({shelter.get('city', '')})" if same_city else f"{int(round(dist_km))} km away"
    deliverable = min(qty, remaining)
    leftover = max(0, qty - deliverable)
    fit_note = (
        f"full fit ({deliverable}/{qty})"
        if leftover == 0
        else f"delivers {deliverable} (returns {leftover})"
    )
    explanation = (
        f"Priority {priority_score:.1f} × fit {fit:.2f} × proximity {proximity:.1f} "
        f"({loc_note}; {fit_note})."
    )
    return {
        "shelter_id": shelter["shelter_id"],
        "shelter_name": shelter["name"],
        "city": shelter.get("city", ""),
        "match_score": match_score,
        "fit": round(fit, 3),
        "proximity": proximity,
        "distance_km": round(dist_km, 1),
        "priority_score": priority_score,
        "deliverable_qty": deliverable,
        "leftover_qty": leftover,
        "explanation": explanation,
        "_sort_key": sort_key,
    }


def suggest_matches(
    bundles: list[dict[str, Any]],
    shelters: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    open_shelters = [s for s in shelters if int(s.get("remaining_needed", 0)) > 0]
    suggestions: list[dict[str, Any]] = []
    for bundle in bundles:
        if bundle.get("status") != "AVAILABLE" or int(bundle.get("quantity_remaining", 0)) <= 0:
            continue
        if not open_shelters:
            continue
        scored = [score_match(bundle, s) for s in open_shelters]
        scored.sort(key=lambda item: item["_sort_key"], reverse=True)
        best = dict(scored[0])
        best.pop("_sort_key", None)
        suggestions.append(
            {
                "bundle_id": bundle["bundle_id"],
                "collection_point_name": bundle["collection_point_name"],
                "city": bundle.get("city", ""),
                "item_type": bundle.get("item_type", ""),
                "quantity_remaining": int(bundle.get("quantity_remaining", 0)),
                "recommended_shelter": best,
            }
        )
    suggestions.sort(key=lambda s: s["recommended_shelter"]["match_score"], reverse=True)
    return suggestions


def build_plan(
    bundles: list[dict[str, Any]],
    shelters: list[dict[str, Any]],
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Propose top N non-overlapping recommended claims (ordered by match score)."""
    suggestions = suggest_matches(bundles, shelters)
    plan: list[dict[str, Any]] = []
    remaining_by_shelter: dict[str, int] = {
        s["shelter_id"]: int(s.get("remaining_needed", 0)) for s in shelters
    }
    used_bundles: set[str] = set()

    for _ in range(limit):
        best_candidate: dict[str, Any] | None = None
        best_sort: tuple[float, float] = (-1.0, -1e9)
        for bundle in bundles:
            bid = bundle["bundle_id"]
            if bid in used_bundles or bundle.get("status") != "AVAILABLE":
                continue
            for s in shelters:
                sid = s["shelter_id"]
                rem = remaining_by_shelter.get(sid, 0)
                if rem <= 0:
                    continue
                virtual_shelter = dict(s)
                virtual_shelter["remaining_needed"] = rem
                cand = score_match(bundle, virtual_shelter)
                sk = cand.pop("_sort_key")
                if sk > best_sort:
                    best_sort = sk
                    best_candidate = {
                        "order": len(plan) + 1,
                        "bundle_id": bid,
                        "collection_point_name": bundle["collection_point_name"],
                        "bundle_city": bundle.get("city", ""),
                        "item_type": bundle.get("item_type", ""),
                        "quantity_remaining": int(bundle.get("quantity_remaining", 0)),
                        "shelter_id": sid,
                        "shelter_name": s["name"],
                        "shelter_city": s.get("city", ""),
                        "shelter_urgency": s.get("urgency", "MEDIUM"),
                        "match_score": cand["match_score"],
                        "deliverable_qty": cand["deliverable_qty"],
                        "leftover_qty": cand["leftover_qty"],
                        "explanation": cand["explanation"],
                    }
        if not best_candidate:
            break
        used_bundles.add(best_candidate["bundle_id"])
        sid = best_candidate["shelter_id"]
        remaining_by_shelter[sid] = max(
            0, remaining_by_shelter[sid] - int(best_candidate["deliverable_qty"])
        )
        plan.append(best_candidate)

    # Fallback if suggestions had items but remaining_by_shelter exhausted
    if not plan and suggestions:
        for idx, item in enumerate(suggestions[:limit], start=1):
            rec = item["recommended_shelter"]
            plan.append(
                {
                    "order": idx,
                    "bundle_id": item["bundle_id"],
                    "collection_point_name": item["collection_point_name"],
                    "bundle_city": item["city"],
                    "item_type": item["item_type"],
                    "quantity_remaining": item["quantity_remaining"],
                    "shelter_id": rec["shelter_id"],
                    "shelter_name": rec["shelter_name"],
                    "shelter_city": rec["city"],
                    "shelter_urgency": "HIGH",
                    "match_score": rec["match_score"],
                    "deliverable_qty": rec.get("deliverable_qty", 0),
                    "leftover_qty": rec.get("leftover_qty", 0),
                    "explanation": rec["explanation"],
                }
            )
    return plan
