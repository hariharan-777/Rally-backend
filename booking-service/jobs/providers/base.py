"""Shared types for availability fetchers. Every fetcher has the same shape:

    fetch(link: Link, days: list[date]) -> list[Slot]

It returns every slot it can see on those days, including full ones (courts_free = 0), and
raises on any problem (page changed, timeout, blocked); the job logs it and moves on.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

# India has no daylight saving, so a fixed +05:30 offset is exact and needs no tz database
# (Python on Windows has none built in).
IST = timezone(timedelta(hours=5, minutes=30), "IST")


@dataclass(frozen=True)
class Link:
    """A row of booking.venue_booking_links."""
    venue_id: str
    provider: str            # "DISTRICT" | "PLAYO"
    url: str
    external_id: str | None  # the platform's own venue id (Playo: venue UUID)


@dataclass(frozen=True)
class Slot:
    """One bookable time slot as the platform showed it. Datetimes must be timezone-aware."""
    start: datetime
    end: datetime
    courts_free: int
