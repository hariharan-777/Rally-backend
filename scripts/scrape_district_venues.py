"""
Scrape sports venue names from District by Zomato (district.in/play).

Setup (once):
    py -3 -m pip install playwright
    py -3 -m playwright install chromium

Usage:
    py -3 scripts/scrape_district_venues.py --sport badminton-courts      # one sport, Chennai
    py -3 scripts/scrape_district_venues.py                               # all sports, merged
    py -3 scripts/scrape_district_venues.py --city bengaluru --sport box-cricket-turfs --headed

How it works:
    Each sport page (/play/<sport>-in-<city>) shows 12 venues, lazy-loads
    12 more on scroll, then has a "Load More" button. The script clicks it
    until it disappears, which lists every venue for that sport
    (e.g. 146 for badminton-courts-in-chennai). Without --sport it does
    this for every sport page and merges the names (venues offering
    several sports are listed once).
"""

import argparse
import re
import sys
import time

from playwright.sync_api import sync_playwright

BASE = "https://www.district.in"
VENUE_NAME = "a[href*='-slots-booking'] h5"   # venue name on each card


def collect_names(page):
    names = page.eval_on_selector_all(
        VENUE_NAME, "els => els.map(e => e.textContent.trim())"
    )
    return [n for n in names if n]


LOAD_MORE = "button:has-text('Load More')"


def load_all(page, pause=0.8, max_clicks=500):
    """Scroll to trigger the first lazy batch, then click 'Load More' until it disappears."""
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    time.sleep(1.5)
    for _ in range(max_clicks):
        btn = page.locator(LOAD_MORE).first
        if btn.count() == 0 or not btn.is_visible():
            break
        before = len(set(collect_names(page)))
        btn.scroll_into_view_if_needed()
        btn.click()
        try:
            page.wait_for_function(
                "([sel, n]) => new Set([...document.querySelectorAll(sel)]"
                ".map(e => e.textContent.trim())).size > n",
                arg=[VENUE_NAME, before],
                timeout=15_000,
            )
        except Exception:
            break  # nothing new loaded
        time.sleep(pause)


def category_urls(page, city):
    hrefs = page.eval_on_selector_all(
        "a[href]", "els => els.map(e => e.href)"
    )
    pattern = re.compile(rf"^{re.escape(BASE)}/play/[a-z0-9-]+-in-{re.escape(city)}/?$")
    return list(dict.fromkeys(h for h in hrefs if pattern.match(h)))


def scrape(city, sport=None, headed=False):
    all_names = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        page = browser.new_page(viewport={"width": 1366, "height": 900})

        if sport:
            # Just one sport page, e.g. badminton-courts -> /play/badminton-courts-in-chennai
            url = f"{BASE}/play/{sport}-in-{city}"
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            page.wait_for_selector(VENUE_NAME, timeout=30_000)
            load_all(page)
            names = list(dict.fromkeys(collect_names(page)))
            print(f"{url} -> {len(names)} venues", file=sys.stderr)
            browser.close()
            return names

        # Otherwise: every sport category page, linked from the main Play page
        page.goto(f"{BASE}/play/", wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_selector(VENUE_NAME, timeout=30_000)
        cats = category_urls(page, city)
        if not cats:
            # fall back to the common slugs if the links weren't found
            slugs = ["badminton-courts", "box-cricket-turfs", "pickleball-courts",
                     "football-turf-grounds", "swimming-pools", "table-tennis-courts",
                     "padel-courts", "cricket-nets", "tennis-courts", "basketball-courts",
                     "snooker", "pool", "volleyball-courts", "football-grounds",
                     "squash-courts", "cricket-grounds"]
            cats = [f"{BASE}/play/{s}-in-{city}" for s in slugs]

        urls = [f"{BASE}/play/"] + cats
        for i, url in enumerate(urls, 1):
            try:
                if i > 1:
                    page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                    page.wait_for_selector(VENUE_NAME, timeout=15_000)
                load_all(page)
                found = collect_names(page)
            except Exception as e:  # page with no venues, timeout, etc.
                print(f"[{i}/{len(urls)}] {url} -> skipped ({type(e).__name__})", file=sys.stderr)
                continue
            new = 0
            for n in found:
                if n not in all_names:
                    all_names[n] = True
                    new += 1
            print(f"[{i}/{len(urls)}] {url} -> {len(set(found))} venues, {new} new "
                  f"(total {len(all_names)})", file=sys.stderr)
            time.sleep(1)  # be polite

        browser.close()
    return sorted(all_names, key=str.lower)


def main():
    ap = argparse.ArgumentParser(description="Scrape District (district.in) venue names")
    ap.add_argument("--city", default="chennai", help="city slug as in the URL, e.g. chennai, bengaluru, mumbai")
    ap.add_argument("--sport", default=None,
                    help="only this sport page slug, e.g. badminton-courts, box-cricket-turfs "
                         "(default: all sports merged)")
    ap.add_argument("--out", default=None, help="output file (default: district_venues_<city>[_<sport>].txt)")
    ap.add_argument("--headed", action="store_true", help="show the browser window")
    args = ap.parse_args()

    city = args.city.lower()
    names = scrape(city, sport=args.sport, headed=args.headed)
    out = args.out or f"district_venues_{city}{'_' + args.sport if args.sport else ''}.txt"
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(names) + "\n")
    print(f"Saved {len(names)} venue names to {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
