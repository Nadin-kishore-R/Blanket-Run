"""Idempotent seed data for Blanket Run (supports --target local|aws and --reset)."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import os
import sys
from typing import Any

# Ensure backend/ is importable when run as a script
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)


def _hours_ago_iso(hours: float) -> str:
    dt = datetime.now(timezone.utc) - timedelta(hours=hours)
    return dt.isoformat().replace("+00:00", "Z")


def get_seed_bundles() -> list[dict[str, Any]]:
    now = _hours_ago_iso(0)
    raw = [
        ("B-101", "Chennai Egmore Railway Station Donation Desk", "Egmore", "Chennai", 13.0732, 80.2609, "BLANKET", 25),
        ("B-102", "Delhi Kashmere Gate Community Hall", "Kashmere Gate", "Delhi", 28.6675, 77.2285, "JACKET", 40),
        ("B-103", "Lucknow Charbagh Station Help Desk", "Charbagh", "Lucknow", 26.8318, 80.9191, "BLANKET", 30),
        ("B-104", "Pune Shivajinagar NGO Hub", "Shivajinagar", "Pune", 18.5308, 73.8475, "THERMAL_KIT", 20),
        ("B-105", "Jaipur Sindhi Camp Collection Point", "Sindhi Camp", "Jaipur", 26.9221, 75.8004, "BLANKET", 35),
        ("B-106", "Kolkata Howrah Station Volunteer Desk", "Howrah", "Kolkata", 22.5839, 88.3426, "JACKET", 18),
        ("B-107", "Amritsar Gurudwara Seva Kendra", "Hall Bazaar", "Amritsar", 31.6200, 74.8765, "BLANKET", 50),
        ("B-108", "Patna Junction Relief Booth", "Station Road", "Patna", 25.6030, 85.1376, "BLANKET", 22),
        ("B-109", "Dehradun ISBT Helpdesk", "Turner Road", "Dehradun", 30.2898, 77.9977, "JACKET", 15),
        ("B-110", "Varanasi Cantt Station Hub", "Cantonment", "Varanasi", 25.3270, 82.9870, "BLANKET", 28),
    ]
    return [
        {
            "bundle_id": bid,
            "collection_point_name": name,
            "area": area,
            "city": city,
            "lat": lat,
            "lon": lon,
            "item_type": item_type,
            "quantity_total": qty,
            "quantity_remaining": qty,
            "status": "AVAILABLE",
            "claimed_by": None,
            "claimed_by_name": None,
            "claimed_at": None,
            "claim_expires_at": None,
            "target_shelter_id": None,
            "urgency_at_claim": None,
            "version": 1,
            "updated_at": now,
        }
        for bid, name, area, city, lat, lon, item_type, qty in raw
    ]


def get_seed_shelters() -> list[dict[str, Any]]:
    now = _hours_ago_iso(0)
    # Vary fulfilled & hours_ago so progress bars and Cold-Wave Priority Scores are visually rich.
    # Chennai Egmore Platform Shelter has remaining_needed EXACTLY 10 (for the 25 vs 10 partial fulfilment demo).
    raw = [
        ("S-201", "Delhi Sarai Kale Khan Night Shelter", "Sarai Kale Khan", "Delhi", 28.5892, 77.2569, "NIGHT_SHELTER", 60, 14, "CRITICAL", 4.0, 9.5),
        ("S-202", "Lucknow Charbagh Rain Basera", "Charbagh", "Lucknow", 26.8310, 80.9210, "RAILWAY_STATION", 25, 7, "HIGH", 7.0, 6.0),
        ("S-203", "Chennai Egmore Platform Shelter", "Egmore", "Chennai", 13.0736, 80.2618, "RAILWAY_STATION", 18, 8, "MEDIUM", 22.0, 3.0),
        ("S-204", "Jaipur Sindhi Camp Rain Basera", "Sindhi Camp", "Jaipur", 26.9214, 75.7988, "NIGHT_SHELTER", 30, 12, "HIGH", 6.5, 5.5),
        ("S-205", "Kolkata Howrah Night Shelter", "Howrah", "Kolkata", 22.5850, 88.3440, "NIGHT_SHELTER", 20, 9, "MEDIUM", 14.0, 4.0),
        ("S-206", "Patna Gandhi Maidan Shelter", "Gandhi Maidan", "Patna", 25.6180, 85.1415, "NGO_HUB", 45, 5, "CRITICAL", 5.0, 11.0),
        ("S-207", "Amritsar Hall Bazaar Seva Hub", "Hall Bazaar", "Amritsar", 31.6245, 74.8790, "NGO_HUB", 15, 6, "MEDIUM", 8.0, 2.5),
        ("S-208", "Varanasi Ghat Basera", "Dashashwamedh", "Varanasi", 25.3068, 83.0104, "NIGHT_SHELTER", 35, 11, "HIGH", 7.5, 7.0),
    ]
    return [
        {
            "shelter_id": sid,
            "name": name,
            "area": area,
            "city": city,
            "lat": lat,
            "lon": lon,
            "type": stype,
            "needed_total": needed,
            "fulfilled": fulfilled,
            "remaining_needed": needed - fulfilled,
            "urgency": urgency,
            "temp_c": temp_c,
            "last_need_change_at": _hours_ago_iso(hours_ago),
            "version": 1,
            "updated_at": now,
        }
        for sid, name, area, city, lat, lon, stype, needed, fulfilled, urgency, temp_c, hours_ago in raw
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Blanket Run data.")
    parser.add_argument("--target", choices=("local", "aws"), default="local")
    parser.add_argument("--reset", action="store_true", help="Clear and re-seed all tables")
    args = parser.parse_args()

    bundles = get_seed_bundles()
    shelters = get_seed_shelters()

    if args.target == "local":
        from app.store.local_store import LocalStore

        store = LocalStore()
        store.seed(bundles, shelters, reset=args.reset)
        print(f"PASS: Seeded local store ({len(bundles)} bundles, {len(shelters)} shelters)")
    else:
        from app.config import load_settings
        from app.store.dynamo_store import DynamoStore

        settings = load_settings()
        store = DynamoStore(settings)
        store.seed(bundles, shelters, reset=args.reset)
        print(
            f"PASS: Seeded AWS DynamoDB in {settings.aws_region} "
            f"({settings.donations_table}, {settings.shelters_table})"
        )


if __name__ == "__main__":
    main()
