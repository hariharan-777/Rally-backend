"""
Populate booking.venue_booking_links for Playo venues.

Reads a CSV with columns (venue_name, playo_url) or accepts --venue-name and --url
pairs, looks up the matching venue_id in public.venues, resolves Playo's
external_id (oldPlayoId) from the Playo venue page, and upserts into
booking.venue_booking_links.

Usage (from booking-service/jobs):
    py -3 seed_booking_links.py --env-file ../../.env.local --venue-name "1 Cube Sports & Gamez Hub" --url "https://playo.co/venues/chennai/..."
    py -3 seed_booking_links.py --env-file ../../.env.local --csv ../../scripts/playo_links.csv
"""

import argparse
import csv
import logging
import os
import sys

import psycopg

from providers import playo

log = logging.getLogger("seed_links")


def load_env_file(path: str) -> None:
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def database_url() -> str:
    url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    if not url:
        log.error("DATABASE_URL is not set (use --env-file or set the variable)")
        sys.exit(2)
    return url.strip().strip('"').strip("'")


def parse_args():
    ap = argparse.ArgumentParser(description="Seed booking.venue_booking_links for Playo")
    ap.add_argument("--env-file", help="read DATABASE_URL from this KEY=value file")
    ap.add_argument("--csv", help="CSV file with columns: venue_name,playo_url")
    ap.add_argument("--venue-name", help="exact venue name in public.venues")
    ap.add_argument("--url", help="Playo venue URL (e.g. https://playo.co/venues/chennai/...)")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.env_file:
        load_env_file(args.env_file)

    entries: list[tuple[str, str]] = []
    if args.csv:
        with open(args.csv, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                name = (row.get("venue_name") or row.get("name") or "").strip()
                url = (row.get("playo_url") or row.get("url") or "").strip()
                if name and url:
                    entries.append((name, url))
    elif args.venue_name and args.url:
        entries.append((args.venue_name.strip(), args.url.strip()))
    else:
        log.error("Provide either --csv or both --venue-name and --url")
        return 2

    with psycopg.connect(database_url(), autocommit=True) as conn:
        inserted = 0
        for name, url in entries:
            row = conn.execute(
                "SELECT id::text FROM public.venues WHERE lower(name) = lower(%s) LIMIT 1",
                (name,),
            ).fetchone()
            if not row:
                log.warning("Venue not found in public.venues: %r", name)
                continue
            venue_id = row[0]
            try:
                external_id = playo.resolve_venue_id(url)
            except Exception as e:
                log.warning("Failed to resolve Playo ID for %r (%s): %s", name, url, e)
                continue

            conn.execute(
                """
                INSERT INTO booking.venue_booking_links (venue_id, provider, url, external_id)
                VALUES (%s, 'PLAYO', %s, %s)
                ON CONFLICT (venue_id, provider) DO UPDATE
                SET url = EXCLUDED.url,
                    external_id = EXCLUDED.external_id
                """,
                (venue_id, url, external_id),
            )
            inserted += 1
            log.info("Upserted %s (%s) -> external_id=%s", name, venue_id, external_id)

    log.info("Done: %d/%d links upserted", inserted, len(entries))
    return 0


if __name__ == "__main__":
    sys.exit(main())
