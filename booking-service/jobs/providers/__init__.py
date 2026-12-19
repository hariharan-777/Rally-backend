"""Which fetcher refreshes availability for which provider.

To add a platform: write its module (fetch(link, days) -> list[Slot]), register it here,
and allow its name in the CHECK constraints of V1__create_booking_tables.sql.

DISTRICT is deliberately absent: its slot pages are under /sgw/, which district.in's
robots.txt disallows, and the slots come from an internal app API. District links are
kept as "Book on District" buttons only; the job doesn't refresh them.
"""

from . import playo

FETCHERS = {
    "PLAYO": playo.fetch,
}
