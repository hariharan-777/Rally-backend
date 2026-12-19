"""
Scrape Playo Chennai badminton venue names and URLs into a CSV for seed_booking_links.py.

Setup (once):
    py -3 -m pip install playwright
    py -3 -m playwright install chromium

Usage:
    py -3 scripts/scrape_playo_links.py --out scripts/playo_links.csv
"""

import argparse
import csv
import re
import sys

from playwright.sync_api import sync_playwright

DEFAULT_URL = "https://playo.co/venues/chennai/sports/badminton"


def slugify(text: str) -> str:
    """Convert venue name/area/city into Playo's URL slug format."""
    text = text.lower().strip()
    text = re.sub(r"['’]", "", text)
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def extract_all_venues(url: str = DEFAULT_URL, city: str = "chennai", headed: bool = False) -> list[tuple[str, str]]:
    venues: list[tuple[str, str]] = []
    seen: set[str] = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        page = browser.new_page()
        page.goto(url, wait_until="networkidle", timeout=30000)

        # Click "Show More" until all venues are loaded
        while True:
            show_more = page.locator("button:has-text('Show More'), div:has-text('Show More')").last
            if show_more.is_visible():
                try:
                    show_more.click()
                    page.wait_for_timeout(1500)
                except Exception:
                    break
            else:
                break

        # Each venue card title uses the `title_large` class
        cards = page.locator(".title_large").all()
        for card in cards:
            name = card.inner_text().strip()
            if not name or name in seen:
                continue
            seen.add(name)

            parent = card.locator("xpath=ancestor::div[contains(@class, 'card_shadow')]").first
            card_text = parent.inner_text().splitlines() if parent.count() > 0 else []

            area = ""
            for i, line in enumerate(card_text):
                if "(~" in line and i > 0:
                    area = card_text[i - 1].strip()
                    break

            slug_parts = [slugify(name)]
            if area:
                slug_parts.append(slugify(area))
            slug_parts.append(city)

            venue_url = f"https://playo.co/venues/{city}/{'-'.join(slug_parts)}"
            venues.append((name, venue_url))

        browser.close()

    return venues


def main() -> int:
    ap = argparse.ArgumentParser(description="Scrape Playo venue URLs")
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--city", default="chennai")
    ap.add_argument("--out", default="scripts/playo_links.csv")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    rows = extract_all_venues(args.url, city=args.city, headed=args.headed)
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["venue_name", "playo_url"])
        writer.writerows(rows)

    print(f"Wrote {len(rows)} venues to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
