"""
Merge venue-name lists from several sources (e.g. Playo + District).

Usage:
    py -3 scripts/merge_venue_lists.py playo=scripts/playo_badminton_chennai.txt \
        district=scripts/district_badminton_chennai.txt --out scripts/badminton_chennai_merged \
        --aliases scripts/badminton_chennai_aliases.csv

Writes:
    <out>.txt                   merged unique names, one per line
    <out>.csv                   name, sources (playo;district)
    <out>_possible_dupes.csv    near-identical names kept separate, for manual review

Two names count as the same venue when they match after lower-casing and
dropping punctuation/spaces ("Scor'd" == "SCOR'D", "Cross Courts - Nolambur"
== "Cross Courts Nolambur"). Anything only *similar* (different branch
suffixes, typos) is NOT merged automatically, just listed for review.
"""

import argparse
import csv
import re
from difflib import SequenceMatcher


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


GENERIC = {"badminton", "badmiton", "academy", "acdemy", "sports", "sport", "sportz", "arena",
           "court", "courts", "club", "centre", "center", "hub", "the", "multi", "multisport",
           "and", "of", "for", "chennai", "indoor", "stadium", "ac", "a", "c"}


def core(name):
    """Distinctive part of a name: lower-case words minus generic venue words."""
    words = re.findall(r"[a-z0-9]+", name.lower().replace(" 2.o", " 2.0"))
    return " ".join(w for w in words if w not in GENERIC)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sources", nargs="+", help="label=path pairs")
    ap.add_argument("--out", required=True, help="output path prefix")
    ap.add_argument("--similarity", type=float, default=0.85,
                    help="threshold for the possible-duplicates report (0-1)")
    ap.add_argument("--aliases", default=None,
                    help="CSV with keep_name,also_known_as rows: names to treat as the same venue")
    args = ap.parse_args()

    alias = {}  # norm(also_known_as) -> keep_name
    if args.aliases:
        with open(args.aliases, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                alias[norm(row["also_known_as"])] = row["keep_name"].strip()

    merged = {}  # norm -> {"name": display name, "sources": [labels]}
    for spec in args.sources:
        label, path = spec.split("=", 1)
        with open(path, encoding="utf-8") as f:
            for line in f:
                name = line.strip()
                if not name:
                    continue
                name = alias.get(norm(name), name)
                key = norm(name)
                entry = merged.setdefault(key, {"name": name, "sources": []})
                entry["name"] = name if name in alias.values() else entry["name"]
                if label not in entry["sources"]:
                    entry["sources"].append(label)

    rows = sorted(merged.values(), key=lambda e: e["name"].lower())

    with open(args.out + ".txt", "w", encoding="utf-8") as f:
        f.write("\n".join(r["name"] for r in rows) + "\n")

    with open(args.out + ".csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "sources"])
        for r in rows:
            w.writerow([r["name"], ";".join(r["sources"])])

    # near-duplicates: only between entries seen on a single, different source each
    # (an entry already on both sites has been matched already)
    singles = [e for e in merged.values() if len(e["sources"]) == 1]
    dupes = []
    for i in range(len(singles)):
        for j in range(i + 1, len(singles)):
            a, b = singles[i], singles[j]
            if a["sources"] == b["sources"]:
                continue
            ca, cb = core(a["name"]), core(b["name"])
            if not ca or not cb:
                continue
            score = SequenceMatcher(None, ca, cb).ratio()
            wa, wb = set(ca.split()), set(cb.split())
            contained = (wa <= wb or wb <= wa) and len(min(ca, cb, key=len)) >= 4
            if score >= args.similarity or contained:
                dupes.append((round(score, 2), a["name"], a["sources"][0],
                              b["name"], b["sources"][0]))
    dupes.sort(reverse=True)
    with open(args.out + "_possible_dupes.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["similarity", "name_a", "sources_a", "name_b", "sources_b"])
        w.writerows(dupes)

    counts = {}
    for r in rows:
        k = " + ".join(sorted(r["sources"]))
        counts[k] = counts.get(k, 0) + 1
    print(f"{len(rows)} unique venues")
    for k, v in sorted(counts.items()):
        print(f"  {k}: {v}")
    print(f"{len(dupes)} possible duplicates to review")


if __name__ == "__main__":
    main()
