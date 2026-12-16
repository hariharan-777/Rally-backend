"""Made-up availability, for testing the job end to end without calling District or Playo.

Same venue + provider + day always gives the same slots, so runs are repeatable.
"""

import random
from datetime import date, datetime, timedelta

from .base import IST, Link, Slot


def fetch(link: Link, days: list[date]) -> list[Slot]:
    slots = []
    for day in days:
        rnd = random.Random(f"{link.venue_id}|{link.provider}|{day}")
        for hour in range(6, 23):                       # 6 am to 11 pm, hourly
            start = datetime(day.year, day.month, day.day, hour, tzinfo=IST)
            slots.append(Slot(start, start + timedelta(hours=1), rnd.choice([0, 0, 1, 2, 3])))
    return slots


def outage(link: Link, days: list[date]) -> list[Slot]:
    """Pretend the platform is down, to see the job refuse to swap."""
    raise ConnectionError("simulated outage")
