"""Playo (playo.co) availability fetcher.

Playo's booking page loads its slots from a public JSON endpoint (no login):

    GET https://api.playo.io/booking-lab-public/availability/v1/{venueId}/{sportCode}/{YYYY-MM-DD}

    {"requestStatus": 1, "message": "success",
     "data": {"timezone": "Asia/Kolkata", "minSlotDuration": 60,
              "courtInfo": [{"courtName": "Court 1",
                             "slotInfo": [{"time": "18:00:00", "status": 1, "price": 200}, ...]},
                            ...]}}

status 1 = free, 0 = booked or not bookable (checked against the court list Playo's own page
offers). We count free courts per start time, which is what slot_availability stores.

venueId is the venue's UUID ("oldPlayoId" on the venue page), kept in
venue_booking_links.external_id. Find one with:

    py -3 -m providers.playo https://playo.co/venues/chennai/<venue-slug>
"""

import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta

from .base import IST, Link, Slot

API = "https://api.playo.io/booking-lab-public/availability/v1/{venue}/{sport}/{day}"
SPORT_CODE = "SP5"         # badminton (the venue page lists a venue's codes as "bookSports")
FREE = 1
USER_AGENT = "RallyBot/1.0 (hourly availability refresh)"
TIMEOUT = 20               # seconds per request
PAUSE_BETWEEN_DAYS = 0.5   # seconds; the job also waits between venues


def fetch(link: Link, days: list[date]) -> list[Slot]:
    if not link.external_id:
        raise ValueError("no Playo venue id (external_id) for this link")
    slots = []
    for i, day in enumerate(days):
        if i:
            time.sleep(PAUSE_BETWEEN_DAYS)
        body = _get_json(API.format(venue=link.external_id, sport=SPORT_CODE, day=day.isoformat()))
        slots += parse(body, day)
    return slots


def parse(body: dict, day: date) -> list[Slot]:
    """One day's response -> one Slot per start time, with how many courts are free then."""
    if body.get("requestStatus") != 1:
        raise RuntimeError(f"Playo answered: {body.get('message')!r}")
    data = body["data"]
    if data.get("timezone") not in (None, "Asia/Kolkata"):
        raise ValueError(f"unexpected timezone {data['timezone']!r}")   # times below are read as IST

    free = Counter()
    times = set()
    for court in data.get("courtInfo") or []:
        for slot in court.get("slotInfo") or []:
            times.add(slot["time"])
            if slot.get("status") == FREE:
                free[slot["time"]] += 1

    starts = sorted(_at(day, t) for t in times)
    # Slot length = gap between start times (hourly -> 60 min, half-hourly -> 30),
    # falling back to the venue's minimum booking length when there's only one time.
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    length = min(gaps) if gaps else timedelta(minutes=int(data.get("minSlotDuration") or 60))
    return [Slot(s, s + length, free[s.strftime("%H:%M:%S")]) for s in starts]


def _at(day: date, hhmmss: str) -> datetime:
    h, m, s = (int(x) for x in hhmmss.split(":"))
    return datetime(day.year, day.month, day.day, h, m, s, tzinfo=IST)


def _get_json(url: str, attempts: int = 3) -> dict:
    """GET with an honest User-Agent; on 429 (too many requests) or a 5xx, wait and retry."""
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if attempt == attempts or not (e.code == 429 or e.code >= 500):
                raise
            retry_after = e.headers.get("Retry-After", "")
            wait = int(retry_after) if retry_after.isdigit() else 5 * attempt
            time.sleep(min(wait, 60))
    raise AssertionError("unreachable")


def resolve_venue_id(venue_url: str) -> str:
    """The venue UUID from a playo.co/venues/... page (for filling in external_id)."""
    req = urllib.request.Request(venue_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        html = resp.read().decode("utf-8", "replace")
    # The page embeds its data as escaped JSON: \"oldPlayoId\":\"81da173c-...\"
    match = re.search(r'oldPlayoId\\?"\s*:\s*\\?"([0-9a-f-]{36})', html)
    if not match:
        raise ValueError(f"no venue id found on {venue_url}")
    return match.group(1)


if __name__ == "__main__":
    for url in sys.argv[1:]:
        print(resolve_venue_id(url), url)
