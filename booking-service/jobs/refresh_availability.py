"""
Hourly availability refresh for booking-service (runs from GitHub Actions, see
.github/workflows/refresh-availability.yml).

Instead of updating booking.slot_availability row by row, every run builds a complete new
copy and swaps it in:

    1. lock      only one run at a time (Postgres advisory lock)
    2. staging   empty booking.slot_availability_staging, same columns/indexes as the live table
    3. fill      for each booking link: fetch slots -> insert into staging (users don't see it)
    4. check     enough venues worked and enough slots came back, or stop with the old data live
    5. swap      one transaction renames live -> old and staging -> live; then drop old
    6. bitmaps   summarise the new snapshot as 24 bits per venue per day (1 = hour booked)
                 into public.venue_availability (venue-service), with the same staging + swap

Users always see one complete snapshot, and a failed or broken run changes nothing.

Usage (from booking-service/jobs):
    py -3 -m pip install -r requirements.txt
    py -3 refresh_availability.py --env-file ../../.env.booking-dev.local --fake
    py -3 refresh_availability.py --env-file ../../.env.booking-dev.local --fake --dry-run
    py -3 refresh_availability.py --env-file ../../.env.booking-dev.local --fake-outage

Exit codes: 0 swapped (or nothing to do), 1 checks failed (old snapshot kept), 2 setup error.
"""

import argparse
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone

import psycopg
from psycopg import sql

from providers import FETCHERS, fake
from providers.base import IST, Link

SCHEMA = "booking"
LIVE = "slot_availability"
STAGING = "slot_availability_staging"
OLD = "slot_availability_old"
LOCK_KEY = 4007_0001   # any number, as long as nothing else uses it as an advisory lock

log = logging.getLogger("refresh")


def table(name: str, schema: str = SCHEMA) -> sql.Identifier:
    return sql.Identifier(schema, name)


# ---------------------------------------------------------------- setup

def load_env_file(path: str) -> None:
    """KEY=value lines (like .env.local) into os.environ, without overriding real env vars."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def database_url() -> str:
    # Neon's direct (unpooled) URL when there is one: the advisory lock in step 1 belongs to
    # one session, which a transaction-pooling connection (PgBouncer) doesn't guarantee.
    url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    if not url:
        log.error("DATABASE_URL is not set (use --env-file or set the variable)")
        sys.exit(2)
    return url.strip().strip('"').strip("'")


# ---------------------------------------------------------------- steps

def take_lock(conn) -> bool:
    """Step 1. Held until the connection closes; a second run gets False and exits."""
    return conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]


def load_links(conn, providers: list[str]) -> list[Link]:
    rows = conn.execute(
        sql.SQL("SELECT venue_id::text, provider, url, external_id FROM {} WHERE provider = ANY(%s) "
                "ORDER BY venue_id, provider").format(table("venue_booking_links")),
        (providers,)).fetchall()
    return [Link(*row) for row in rows]


def prepare_staging(conn) -> None:
    """Step 2. A fresh, empty copy of the live table's structure (columns, checks, indexes)."""
    conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table(STAGING)))
    conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table(OLD)))  # leftover if a run died right after a swap
    conn.execute(sql.SQL("CREATE TABLE {} (LIKE {} INCLUDING ALL)").format(table(STAGING), table(LIVE)))


def fill_staging(conn, links, fetchers, days, fetched_at, delay) -> tuple[int, int, int]:
    """Step 3. One transaction per venue, so a bad venue doesn't undo the others."""
    insert = sql.SQL(
        "INSERT INTO {} (venue_id, provider, start_time, end_time, courts_free, fetched_at) "
        "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING").format(table(STAGING))
    ok = failed = rows = 0
    for i, link in enumerate(links, 1):
        if i > 1 and delay:
            time.sleep(delay)   # be polite to the platform
        try:
            slots = [s for s in fetchers[link.provider](link, days) if s.end > fetched_at]
            with conn.transaction(), conn.cursor() as cur:
                cur.executemany(insert, [
                    (link.venue_id, link.provider, s.start, s.end, s.courts_free, fetched_at)
                    for s in slots])
        except Exception as e:   # page changed, timeout, blocked, bad data (CHECK violation)...
            failed += 1
            log.warning("[%d/%d] %s %s: FAILED %s: %s",
                        i, len(links), link.provider, link.venue_id, type(e).__name__, e)
            continue
        ok += 1
        rows += len(slots)
        log.info("[%d/%d] %s %s: %d slots", i, len(links), link.provider, link.venue_id, len(slots))
    return ok, failed, rows


def count(conn, name: str, schema: str = SCHEMA) -> int:
    return conn.execute(sql.SQL("SELECT count(*) FROM {}").format(table(name, schema))).fetchone()[0]


def comparable_live_count(conn, providers: list[str], since: datetime) -> int:
    """Live slots this run should have replaced: for links that still exist, and not over yet.
    Comparing against the whole live table would cry wolf whenever a link is removed or
    yesterday's slots drop out of the window."""
    return conn.execute(sql.SQL(
        "SELECT count(*) FROM {} l JOIN {} b USING (venue_id, provider) "
        "WHERE b.provider = ANY(%s) AND l.end_time > %s").format(table(LIVE), table("venue_booking_links")),
        (providers, since)).fetchone()[0]


def check(total_links, ok, failed, new_count, live_count, min_ratio) -> str | None:
    """Step 4. A reason not to swap, or None if the new snapshot looks sane."""
    if total_links and ok == 0:
        return "every venue failed"
    if total_links and failed / total_links > 0.5:
        return f"{failed} of {total_links} venues failed"
    if live_count and new_count < min_ratio * live_count:
        return f"only {new_count} slots vs {live_count} live (below {min_ratio:.0%})"
    return None


def rename_indexes(conn, schema: str, on_table: str, old_prefix: str, new_prefix: str) -> None:
    """Index names are unique per schema, and LIKE names them after the table
    (slot_availability_staging_pkey). Rename them with their table so the next run's
    CREATE TABLE ... LIKE doesn't collide."""
    names = conn.execute("SELECT indexname FROM pg_indexes WHERE schemaname = %s AND tablename = %s",
                         (schema, on_table)).fetchall()
    for (name,) in names:
        if name.startswith(old_prefix + "_"):
            conn.execute(sql.SQL("ALTER INDEX {} RENAME TO {}").format(
                sql.Identifier(schema, name), sql.Identifier(new_prefix + name[len(old_prefix):])))


def swap(conn, schema: str = SCHEMA, live: str = LIVE, attempts: int = 3) -> None:
    """Step 5. Swap <live>_staging in for <live>. Postgres runs DDL inside transactions:
    other sessions see both renames or neither, never a moment without the live table."""
    staging, old = f"{live}_staging", f"{live}_old"
    for attempt in range(1, attempts + 1):
        try:
            with conn.transaction():
                # Renaming needs a brief exclusive lock; don't queue users behind a slow query.
                conn.execute("SET LOCAL lock_timeout = '5s'")
                conn.execute(sql.SQL("ALTER TABLE {} RENAME TO {}").format(table(live, schema), sql.Identifier(old)))
                rename_indexes(conn, schema, old, live, old)
                conn.execute(sql.SQL("ALTER TABLE {} RENAME TO {}").format(table(staging, schema), sql.Identifier(live)))
                rename_indexes(conn, schema, live, staging, live)
            break
        except psycopg.errors.LockNotAvailable:
            log.warning("swap attempt %d/%d: %s.%s busy, retrying in 10 s", attempt, attempts, schema, live)
            time.sleep(10)
    else:
        raise RuntimeError(f"could not lock {schema}.{live} to swap it")
    conn.execute(sql.SQL("DROP TABLE {}").format(table(old, schema)))


# ---------------------------------------------------------------- venue bitmaps (venue-service)

BITMAP_SCHEMA = "public"            # venue-service's schema
BITMAP = "venue_availability"       # created by venue-service's V3 migration


def rebuild_venue_bitmaps(conn, refreshed_at: datetime) -> int | None:
    """Step 6. Summarise the slot snapshot that was just swapped in as 24 bits per venue per
    day (bit = 1: hour booked) into public.venue_availability, with the same staging + swap.
    Returns the row count, or None when venue-service hasn't created the table yet."""
    if conn.execute("SELECT to_regclass(%s)", (f"{BITMAP_SCHEMA}.{BITMAP}",)).fetchone()[0] is None:
        log.warning("%s.%s doesn't exist yet (venue-service migration V3); skipping bitmaps",
                    BITMAP_SCHEMA, BITMAP)
        return None

    staging = f"{BITMAP}_staging"
    conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table(staging, BITMAP_SCHEMA)))
    conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table(f"{BITMAP}_old", BITMAP_SCHEMA)))
    conn.execute(sql.SQL("CREATE TABLE {} (LIKE {} INCLUDING ALL)").format(
        table(staging, BITMAP_SCHEMA), table(BITMAP, BITMAP_SCHEMA)))

    # hourly:     per venue, Indian date and hour: is any court free in any slot starting then?
    #             (across all platforms, so a venue on two platforms is free if either has a court)
    # venue_days: every (venue, date) that has slots
    # Then 24 characters per venue-day, hour 0 first: '0' = free, '1' = booked. An hour with
    # no slot at all (closed, already over, not listed) has no row in hourly, so it gets '1'.
    conn.execute(sql.SQL("""
        INSERT INTO {staging} (venue_id, for_date, booked_hours, refreshed_at)
        WITH hourly AS (
            SELECT venue_id,
                   (start_time AT TIME ZONE 'Asia/Kolkata')::date             AS for_date,
                   extract(hour FROM start_time AT TIME ZONE 'Asia/Kolkata')::int AS hour,
                   bool_or(courts_free > 0)                                   AS any_free
            FROM {slots}
            GROUP BY 1, 2, 3
        ),
        venue_days AS (SELECT DISTINCT venue_id, for_date FROM hourly)
        SELECT d.venue_id, d.for_date,
               string_agg(CASE WHEN h.any_free THEN '0' ELSE '1' END, '' ORDER BY g.hour)::bit(24),
               %s
        FROM venue_days d
        CROSS JOIN generate_series(0, 23) AS g(hour)
        LEFT JOIN hourly h ON h.venue_id = d.venue_id AND h.for_date = d.for_date AND h.hour = g.hour
        GROUP BY d.venue_id, d.for_date
        """).format(staging=table(staging, BITMAP_SCHEMA), slots=table(LIVE)), (refreshed_at,))

    rows = count(conn, staging, BITMAP_SCHEMA)
    swap(conn, BITMAP_SCHEMA, BITMAP)
    return rows


# ---------------------------------------------------------------- main

def parse_args():
    ap = argparse.ArgumentParser(description="Rebuild booking.slot_availability and swap it in")
    ap.add_argument("--env-file", help="read DATABASE_URL etc. from this KEY=value file")
    ap.add_argument("--providers", default=",".join(FETCHERS),
                    help=f"comma-separated, default: every provider with a fetcher ({', '.join(FETCHERS)})")
    ap.add_argument("--days", type=int, default=2, help="today plus how many days in total (default 2)")
    ap.add_argument("--delay", type=float, default=1.5, help="seconds between venues (default 1.5)")
    ap.add_argument("--min-ratio", type=float, default=0.7,
                    help="refuse to swap if the new snapshot has fewer slots than this share of the live one")
    ap.add_argument("--dry-run", action="store_true", help="fill and check staging, but don't swap")
    ap.add_argument("--fake", action="store_true", help="made-up slots instead of calling the platforms")
    ap.add_argument("--fake-outage", action="store_true", help="every fetch fails, to see the swap refused")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.env_file:
        load_env_file(args.env_file)

    fetchers = dict(FETCHERS)
    if args.fake or args.fake_outage:
        fetchers = {p: fake.outage if args.fake_outage else fake.fetch for p in FETCHERS}
    providers = [p.strip().upper() for p in args.providers.split(",") if p.strip()]
    unknown = set(providers) - set(FETCHERS)
    if unknown:
        log.error("unknown provider(s): %s", ", ".join(sorted(unknown)))
        return 2

    today = datetime.now(IST).date()
    days = [today + timedelta(days=n) for n in range(args.days)]
    delay = 0 if (args.fake or args.fake_outage) else args.delay

    with psycopg.connect(database_url(), autocommit=True) as conn:
        if not take_lock(conn):
            log.warning("another refresh is still running; exiting")
            return 0

        links = load_links(conn, providers)
        log.info("refreshing %d booking links for %s to %s", len(links), days[0], days[-1])
        if not links:
            log.info("no booking links yet; nothing to do")
            return 0

        prepare_staging(conn)
        fetched_at = datetime.now(timezone.utc)
        ok, failed, rows = fill_staging(conn, links, fetchers, days, fetched_at, delay)

        new_count = count(conn, STAGING)
        live_count = comparable_live_count(conn, providers, fetched_at)
        log.info("venues ok %d, failed %d; staging %d slots, comparable live %d slots",
                 ok, failed, new_count, live_count)

        problem = check(len(links), ok, failed, new_count, live_count, args.min_ratio)
        if problem:
            log.error("NOT swapping, the live snapshot stays as it was: %s", problem)
            return 1
        if args.dry_run:
            log.info("dry run: staging is ready, not swapping")
            return 0

        swap(conn)
        log.info("swapped: %d slots live, as of %s", new_count, fetched_at.astimezone(IST).strftime("%Y-%m-%d %H:%M IST"))

        bitmaps = rebuild_venue_bitmaps(conn, fetched_at)
        if bitmaps is not None:
            log.info("swapped: %d venue-day bitmaps live in %s.%s", bitmaps, BITMAP_SCHEMA, BITMAP)
    return 0


if __name__ == "__main__":
    sys.exit(main())
