"""
dummy_data.py
=============
In-memory "database" for the Airbnb booking POC.

There is NO real database and NO external API here. Everything lives in plain
Python dicts/lists. The four functions at the bottom are the actual business
logic that the voice agent calls as *function tools* (see agent.py).

Each function returns plain Python data (dicts/lists/strings). agent.py wraps
them as LiveKit `@function_tool`s so the LLM can call them mid-conversation.
"""

from __future__ import annotations

import random
import string
from datetime import date

# ---------------------------------------------------------------------------
# 1. The fake listings catalogue (~8 listings)
# ---------------------------------------------------------------------------
# `available_dates` is a list of [start, end] inclusive date ranges (ISO strings).
# A booking is "available" only if the requested check-in/check-out fits fully
# inside ONE of these ranges.
LISTINGS: list[dict] = [
    {
        "id": "lst_001",
        "title": "Sunny Loft near Sagrada Familia",
        "city": "Barcelona",
        "price_per_night": 95,
        "bedrooms": 1,
        "rating": 4.7,
        "available_dates": [["2026-07-01", "2026-07-20"], ["2026-08-05", "2026-08-25"]],
    },
    {
        "id": "lst_002",
        "title": "Gothic Quarter Designer Flat",
        "city": "Barcelona",
        "price_per_night": 140,
        "bedrooms": 2,
        "rating": 4.9,
        "available_dates": [["2026-07-10", "2026-07-31"]],
    },
    {
        "id": "lst_003",
        "title": "Cozy Montmartre Studio",
        "city": "Paris",
        "price_per_night": 110,
        "bedrooms": 1,
        "rating": 4.5,
        "available_dates": [["2026-07-01", "2026-07-15"], ["2026-09-01", "2026-09-30"]],
    },
    {
        "id": "lst_004",
        "title": "Eiffel View Apartment",
        "city": "Paris",
        "price_per_night": 220,
        "bedrooms": 3,
        "rating": 4.8,
        "available_dates": [["2026-08-01", "2026-08-31"]],
    },
    {
        "id": "lst_005",
        "title": "Trastevere Rooftop Hideaway",
        "city": "Rome",
        "price_per_night": 130,
        "bedrooms": 2,
        "rating": 4.6,
        "available_dates": [["2026-07-05", "2026-07-25"]],
    },
    {
        "id": "lst_006",
        "title": "Colosseum Corner Suite",
        "city": "Rome",
        "price_per_night": 175,
        "bedrooms": 2,
        "rating": 4.4,
        "available_dates": [["2026-07-15", "2026-08-15"]],
    },
    {
        "id": "lst_007",
        "title": "Canal-side Jordaan Houseboat",
        "city": "Amsterdam",
        "price_per_night": 160,
        "bedrooms": 1,
        "rating": 4.9,
        "available_dates": [["2026-07-01", "2026-07-31"]],
    },
    {
        "id": "lst_008",
        "title": "Modern Berlin Mitte Apartment",
        "city": "Berlin",
        "price_per_night": 85,
        "bedrooms": 1,
        "rating": 4.3,
        "available_dates": [["2026-07-01", "2026-09-30"]],
    },
]

# ---------------------------------------------------------------------------
# 2. The booking store (also in-memory; resets when the agent restarts)
# ---------------------------------------------------------------------------
BOOKINGS: list[dict] = []


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _get_listing(listing_id: str) -> dict | None:
    for lst in LISTINGS:
        if lst["id"] == listing_id:
            return lst
    return None


def _parse(d: str) -> date:
    """ISO 'YYYY-MM-DD' -> date. Raises ValueError on bad input."""
    return date.fromisoformat(d)


def _range_fits(check_in: date, check_out: date, ranges: list[list[str]]) -> bool:
    """True if [check_in, check_out] sits fully inside any one available range."""
    for start_s, end_s in ranges:
        if _parse(start_s) <= check_in and check_out <= _parse(end_s):
            return True
    return False


# ---------------------------------------------------------------------------
# 3. The four tool functions the agent exposes to the LLM
# ---------------------------------------------------------------------------
def search_listings(
    city: str,
    max_price: int | None = None,
    bedrooms: int | None = None,
) -> list[dict]:
    """Return listings in `city` optionally filtered by max price and #bedrooms."""
    city_norm = (city or "").strip().lower()
    results = []
    for lst in LISTINGS:
        if lst["city"].lower() != city_norm:
            continue
        if max_price is not None and lst["price_per_night"] > max_price:
            continue
        if bedrooms is not None and lst["bedrooms"] < bedrooms:
            continue
        # Return a trimmed view (no need to read raw date arrays aloud).
        results.append(
            {
                "id": lst["id"],
                "title": lst["title"],
                "city": lst["city"],
                "price_per_night": lst["price_per_night"],
                "bedrooms": lst["bedrooms"],
                "rating": lst["rating"],
            }
        )
    return results


def check_availability(listing_id: str, check_in: str, check_out: str) -> dict:
    """True/False whether the listing is free for the requested dates."""
    lst = _get_listing(listing_id)
    if lst is None:
        return {"available": False, "reason": f"No listing with id {listing_id}."}
    try:
        ci, co = _parse(check_in), _parse(check_out)
    except ValueError:
        return {"available": False, "reason": "Dates must be YYYY-MM-DD."}
    if co <= ci:
        return {"available": False, "reason": "Check-out must be after check-in."}

    available = _range_fits(ci, co, lst["available_dates"])
    return {
        "available": available,
        "listing_id": listing_id,
        "title": lst["title"],
        "check_in": check_in,
        "check_out": check_out,
    }


def create_booking(
    listing_id: str,
    check_in: str,
    check_out: str,
    guest_name: str,
) -> dict:
    """Create a booking IF available; return a fake confirmation code."""
    avail = check_availability(listing_id, check_in, check_out)
    if not avail.get("available"):
        return {
            "success": False,
            "reason": avail.get("reason", "Those dates are not available."),
        }

    lst = _get_listing(listing_id)
    nights = (_parse(check_out) - _parse(check_in)).days
    total = nights * lst["price_per_night"]
    code = "ABNB-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=6))

    booking = {
        "confirmation_code": code,
        "listing_id": listing_id,
        "title": lst["title"],
        "city": lst["city"],
        "guest_name": guest_name,
        "check_in": check_in,
        "check_out": check_out,
        "nights": nights,
        "total_price": total,
    }
    BOOKINGS.append(booking)
    return {"success": True, **booking}


def list_my_bookings(guest_name: str) -> list[dict]:
    """Return all bookings made under `guest_name` (case-insensitive)."""
    name = (guest_name or "").strip().lower()
    return [b for b in BOOKINGS if b["guest_name"].strip().lower() == name]
