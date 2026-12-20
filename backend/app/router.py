"""Shared framework-free router used by BOTH AWS Lambda and local FastAPI adapter."""

from __future__ import annotations

import json
import re
import traceback
import uuid
from typing import Any, Callable

from app.errors import AppError, BadRequestError, NotFoundError
from app.service import BlanketService

HandlerFn = Callable[[BlanketService, dict[str, str], dict[str, str], dict[str, Any], dict[str, str], str], tuple[int, dict[str, Any]]]


def _parse_json_body(raw_body: str | None) -> dict[str, Any]:
    if not raw_body:
        return {}
    try:
        parsed = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise BadRequestError(f"Invalid JSON body: {exc.msg}") from exc
    if not isinstance(parsed, dict):
        raise BadRequestError("JSON body must be an object.")
    return parsed


def _header(headers: dict[str, str], name: str) -> str | None:
    target = name.lower()
    for k, v in headers.items():
        if k.lower() == target:
            return v
    return None


def _compile_routes() -> list[tuple[str, re.Pattern[str], HandlerFn]]:
    def h_health(svc, params, query, body, headers, req_id):
        return 200, svc.health()

    def h_list_bundles(svc, params, query, body, headers, req_id):
        return 200, svc.list_bundles(status=query.get("status"), item_type=query.get("item_type"))

    def h_list_shelters(svc, params, query, body, headers, req_id):
        return 200, svc.list_shelters()

    def h_stats(svc, params, query, body, headers, req_id):
        return 200, svc.stats()

    def h_claim(svc, params, query, body, headers, req_id):
        return svc.claim_bundle(
            bundle_id=params["id"],
            body=body,
            volunteer_id=_header(headers, "x-volunteer-id"),
            request_id=req_id,
            idempotency_key=_header(headers, "idempotency-key"),
        )

    def h_release(svc, params, query, body, headers, req_id):
        return 200, svc.release_bundle(
            bundle_id=params["id"],
            volunteer_id=_header(headers, "x-volunteer-id"),
            request_id=req_id,
        )

    def h_deliver(svc, params, query, body, headers, req_id):
        return svc.deliver_bundle(
            bundle_id=params["id"],
            volunteer_id=_header(headers, "x-volunteer-id"),
            request_id=req_id,
            idempotency_key=_header(headers, "idempotency-key"),
        )

    def h_redirect(svc, params, query, body, headers, req_id):
        return 200, svc.redirect_bundle(
            bundle_id=params["id"],
            body=body,
            volunteer_id=_header(headers, "x-volunteer-id"),
            request_id=req_id,
        )

    def h_active(svc, params, query, body, headers, req_id):
        return 200, svc.active_deliveries(volunteer_id=_header(headers, "x-volunteer-id"))

    def h_patch_shelter(svc, params, query, body, headers, req_id):
        return 200, svc.patch_shelter(
            shelter_id=params["id"],
            body=body,
            volunteer_id=_header(headers, "x-volunteer-id"),
            request_id=req_id,
        )

    def h_match_suggest(svc, params, query, body, headers, req_id):
        return 200, svc.suggest_matches()

    def h_plan(svc, params, query, body, headers, req_id):
        return 200, svc.plan_run(body=body)

    def h_sim_race(svc, params, query, body, headers, req_id):
        return 200, svc.simulate_race(body=body, request_id=req_id)

    def h_sim_storm(svc, params, query, body, headers, req_id):
        return 200, svc.simulate_storm(body=body, request_id=req_id)

    def h_activity(svc, params, query, body, headers, req_id):
        limit_raw = query.get("limit", "50")
        try:
            limit = int(limit_raw)
        except ValueError:
            raise BadRequestError("Query parameter 'limit' must be an integer.")
        return 200, svc.list_activity(limit=limit)

    def h_impact(svc, params, query, body, headers, req_id):
        return 200, svc.impact()

    def h_reset(svc, params, query, body, headers, req_id):
        return 200, svc.reset_demo(body=body)

    table: list[tuple[str, str, HandlerFn]] = [
        ("GET", r"^/health$", h_health),
        ("GET", r"^/bundles$", h_list_bundles),
        ("GET", r"^/shelters$", h_list_shelters),
        ("GET", r"^/stats$", h_stats),
        ("POST", r"^/bundles/(?P<id>[^/]+)/claim$", h_claim),
        ("POST", r"^/bundles/(?P<id>[^/]+)/release$", h_release),
        ("POST", r"^/bundles/(?P<id>[^/]+)/deliver$", h_deliver),
        ("POST", r"^/bundles/(?P<id>[^/]+)/redirect$", h_redirect),
        ("GET", r"^/volunteers/me/active$", h_active),
        ("PATCH", r"^/shelters/(?P<id>[^/]+)$", h_patch_shelter),
        ("GET", r"^/match/suggest$", h_match_suggest),
        ("POST", r"^/plan$", h_plan),
        ("POST", r"^/simulate/race$", h_sim_race),
        ("POST", r"^/simulate/storm$", h_sim_storm),
        ("GET", r"^/activity$", h_activity),
        ("GET", r"^/impact$", h_impact),
        ("POST", r"^/admin/reset$", h_reset),
    ]
    return [(m, re.compile(p), fn) for m, p, fn in table]


ROUTES = _compile_routes()


def dispatch(
    service: BlanketService,
    method: str,
    path: str,
    query: dict[str, str] | None = None,
    raw_body: str | None = None,
    headers: dict[str, str] | None = None,
    request_id: str | None = None,
) -> tuple[int, dict[str, Any]]:
    norm_method = method.upper()
    norm_path = path.rstrip("/") or "/"
    req_id = request_id or uuid.uuid4().hex[:12]
    hdrs = headers or {}
    qry = query or {}

    if norm_method == "OPTIONS":
        return 204, {}

    try:
        for route_method, pattern, handler in ROUTES:
            if route_method != norm_method:
                continue
            match = pattern.match(norm_path)
            if match:
                body = _parse_json_body(raw_body) if norm_method in ("POST", "PATCH", "PUT") else {}
                return handler(service, match.groupdict(), qry, body, hdrs, req_id)
        raise NotFoundError(f"Route {norm_method} {norm_path} not found.", code="ROUTE_NOT_FOUND")
    except AppError as exc:
        return exc.status_code, exc.to_body()
    except Exception:
        print(traceback.format_exc())
        return 500, {
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred.",
                "details": {"request_id": req_id},
            }
        }
