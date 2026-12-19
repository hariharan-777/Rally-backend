"""
Combine Playo + District venue lists *with locations* into one CSV.

Usage:
    py -3 scripts/combine_venue_locations.py \
        --playo scripts/playo_badminton_chennai_locations.tsv \
        --district scripts/district_badminton_chennai_locations.tsv \
        --aliases scripts/badminton_chennai_aliases.csv \
        --dupes scripts/badminton_chennai_merged_possible_dupes.csv \
        --out scripts/badminton_chennai_venues.csv

Matching: same name after normalising (case/punctuation), or listed in the
aliases file. If several Playo venues share a name, the District one is
paired with the nearest. Each matched pair's distance (gap_m) is reported so
bad matches stand out. Pairs in the --dupes file are checked by distance
and printed, but not merged automatically.
"""

import argparse
import csv
import math
import re


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def dist_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6371000 * math.asin(math.sqrt(h))


def read_tsv(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for r in rows:
        r["lat"], r["lng"] = float(r["lat"]), float(r["lng"])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--playo", required=True)
    ap.add_argument("--district", required=True)
    ap.add_argument("--aliases")
    ap.add_argument("--dupes")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    alias = {}
    if args.aliases:
        with open(args.aliases, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                alias[norm(row["also_known_as"])] = norm(row["keep_name"])
    key = lambda name: alias.get(norm(name), norm(name))

    playo = read_tsv(args.playo)
    district = read_tsv(args.district)

    by_key = {}
    for p in playo:
        p["matched"] = None
        by_key.setdefault(key(p["name"]), []).append(p)

    out = []
    for d in district:
        cands = [p for p in by_key.get(key(d["name"]), []) if p["matched"] is None]
        if cands:
            p = min(cands, key=lambda p: dist_m((p["lat"], p["lng"]), (d["lat"], d["lng"])))
            p["matched"] = d
        else:
            out.append({"name": d["name"], "sources": "district", "area": d["area"],
                        "address": "", "lat": d["lat"], "lng": d["lng"],
                        "district_name": d["name"], "gap_m": ""})

    for p in playo:
        d = p["matched"]
        out.append({
            "name": p["name"],
            "sources": "playo;district" if d else "playo",
            "area": p["area"],
            "address": p["address"],
            "lat": p["lat"], "lng": p["lng"],          # Playo coords are more precise
            "district_name": d["name"] if d else "",
            "gap_m": round(dist_m((p["lat"], p["lng"]), (d["lat"], d["lng"]))) if d else "",
        })

    out.sort(key=lambda r: r["name"].lower())
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["name", "sources", "area", "address", "lat", "lng",
                                          "district_name", "gap_m"])
        w.writeheader()
        w.writerows(out)

    matched = [r for r in out if r["gap_m"] != ""]
    far = sorted((r for r in matched if r["gap_m"] > 300), key=lambda r: -r["gap_m"])
    print(f"{len(out)} venues  (both: {len(matched)}, "
          f"playo only: {sum(r['sources'] == 'playo' for r in out)}, "
          f"district only: {sum(r['sources'] == 'district' for r in out)})")
    print(f"matched pairs more than 300 m apart ({len(far)}):")
    for r in far:
        print(f"  {r['gap_m']:>6} m  {r['name']}  <->  {r['district_name']}")

    if args.dupes:
        print("\nuncertain pairs, by distance:")
        pl = {norm(p["name"]): p for p in playo}
        di = {norm(d["name"]): d for d in district}
        with open(args.dupes, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                a = pl.get(norm(row["name_a"])) or di.get(norm(row["name_a"]))
                b = di.get(norm(row["name_b"])) or pl.get(norm(row["name_b"]))
                if a and b:
                    m = round(dist_m((a["lat"], a["lng"]), (b["lat"], b["lng"])))
                    print(f"  {m:>6} m  {row['name_a']}  <->  {row['name_b']}")


if __name__ == "__main__":
    main()
