#!/usr/bin/env python3
"""Stdlib-only smoke test suite for Blanket Run (works against local or deployed AWS stack)."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any


def _request(url: str, method: str = "GET", body: dict[str, Any] | None = None) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description="Blanket Run smoke tests.")
    parser.add_argument("--api-url", required=True, help="API base URL (e.g. https://...execute-api...)")
    parser.add_argument("--web-url", default="", help="Hosted frontend URL (optional)")
    parser.add_argument("--expect-mode", default="aws", choices=("aws", "local"))
    args = parser.parse_args()

    api = args.api_url.rstrip("/")
    passed = 0
    total = 7

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal passed
        if ok:
            passed += 1
            print(f"PASS [{passed}/{total}]: {name}{(' — ' + detail) if detail else ''}")
        else:
            print(f"FAIL: {name}{(' — ' + detail) if detail else ''}")
            raise SystemExit(1)

    # 1. GET /health
    code, raw = _request(f"{api}/health")
    health = json.loads(raw) if code == 200 else {}
    check(
        "GET /health",
        code == 200 and health.get("mode") == args.expect_mode,
        f"status={code}, mode={health.get('mode')}",
    )

    # 2. Reset cleanly so smoke tests are idempotent
    code, _ = _request(f"{api}/admin/reset", method="POST", body={})
    check("POST /admin/reset", code == 200, f"status={code}")

    # 3. GET /bundles returns seeded data
    code, raw = _request(f"{api}/bundles")
    bundles = json.loads(raw).get("bundles", []) if code == 200 else []
    check("GET /bundles seeded", code == 200 and len(bundles) >= 10, f"count={len(bundles)}")

    # 4. GET /shelters returns seeded data with priority_score
    code, raw = _request(f"{api}/shelters")
    shelters = json.loads(raw).get("shelters", []) if code == 200 else []
    check(
        "GET /shelters seeded",
        code == 200 and len(shelters) >= 8 and "priority_score" in shelters[0],
        f"count={len(shelters)}",
    )

    # 5. POST /simulate/race asserts exactly one 200 and one 409
    code, raw = _request(
        f"{api}/simulate/race",
        method="POST",
        body={"bundle_id": bundles[0]["bundle_id"], "shelter_id": shelters[0]["shelter_id"]},
    )
    race = json.loads(raw) if code == 200 else {}
    statuses = sorted(r.get("http_status") for r in race.get("results", []))
    check("POST /simulate/race (1x200, 1x409)", code == 200 and statuses == [200, 409], f"statuses={statuses}")

    # 6. GET /activity contains ConditionalCheckFailedException
    code, raw = _request(f"{api}/activity?limit=30")
    events = json.loads(raw).get("events", []) if code == 200 else []
    has_conflict = any(e.get("db_result") == "ConditionalCheckFailedException" for e in events)
    check(
        "GET /activity contains ConditionalCheckFailedException",
        code == 200 and has_conflict,
        f"events={len(events)}",
    )

    # 7. GET CloudFront frontend URL (if supplied)
    if args.web_url:
        code, html = _request(args.web_url)
        check(
            "GET hosted frontend HTML",
            code == 200 and "<html" in html.lower() and "blanket run" in html.lower(),
            f"status={code}",
        )
    else:
        check("Hosted frontend check skipped (no --web-url)", True)

    print(f"SMOKE TESTS: PASS ({passed}/{total})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
