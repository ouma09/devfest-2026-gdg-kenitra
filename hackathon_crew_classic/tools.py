"""Mock tools. They read local JSON with fictional data, so the demo needs
no external services and gives the same results on every machine."""

import json
from pathlib import Path

_DATA = Path(__file__).parent / "data"


def _load(name: str) -> list[dict]:
    return json.loads((_DATA / name).read_text(encoding="utf-8"))


def search_venues(city: str, min_capacity: int) -> dict:
    """Returns venues in a city that hold at least `min_capacity` people.

    Each venue has name, city, capacity, price_mad (price for one day in
    Moroccan dirhams), has_wifi and rating. If nothing matches, `venues` is
    empty and `cities_with_venues` says where to search instead.
    """
    all_venues = _load("venues.json")
    venues = [
        v for v in all_venues
        if v["city"].lower() == city.lower() and v["capacity"] >= min_capacity
    ]
    if venues:
        return {"venues": venues}
    return {
        "venues": [],
        "cities_with_venues": sorted({v["city"] for v in all_venues}),
        "note": "No match. Search one of these cities once, then pick the best venue found.",
    }


def find_speakers(theme: str, city: str) -> list[dict]:
    """Returns speaker candidates, local ones first.

    Use the theme to pick the most relevant people from the list.
    """
    people = _load("speakers.json")
    return sorted(people, key=lambda p: p["city"].lower() != city.lower())


def list_sponsors() -> list[dict]:
    """Returns potential sponsors with their interests and tier amounts in MAD."""
    return _load("sponsors.json")
