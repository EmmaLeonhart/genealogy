#!/usr/bin/env python3
"""Find birth years whose B.C. sign was lost, by checking them against the parents'.

Emma's hypothesis, 2026-12-21: *"some BC years are being incorrectly put as being 80 years ...
if you did absolute value of years as a proxy for this, and you averaged out the absolute value
of years and treated that as being a negative number, then you would see something much more
consistent."* Measured the same night: the median of |year| per window has sd 598 against the
signed median's 947, so the proxy does steady the series.

`gedcom_diff.year()` reads a sign only from a literal "B.C." or "BC" in the date string, so a
FamilySearch record that lost the marker reads as A.D. The check here needs no marker: a person
born centuries AFTER a parent who is B.C. has either a lost sign or an impossible family.

    python scripts/rootsmagic-monitor/sign-check.py GEDCOM [--gap 500] [--tsv OUT]

Prints the count and the cases. With --tsv it writes them for a batch to act on. It changes
nothing: these are FamilySearch's dates, and what to do about them is Emma's call.
"""

from __future__ import annotations

import argparse
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gedcom_diff import parse, year  # noqa: E402


def suspects(path: str, gap: int):
    people, fams = parse(path)
    byx = {p["x"]: p for p in people.values()}
    parents: dict[str, list[str]] = {}
    for f in fams:
        for c in f.get("CHIL", []):
            parents.setdefault(c, []).extend(
                x for x in (f.get("HUSB"), f.get("WIFE")) if x)

    out = []
    for x, p in byx.items():
        y = year(p["birth"])
        if y is None or y <= 0:
            continue
        ys = [year(byx[q]["birth"]) for q in parents.get(x, []) if q in byx]
        ys = [v for v in ys if v is not None]
        if not ys:
            continue
        nearest = max(ys)          # the latest-born parent is the generous case
        if nearest < 0 and (y - nearest) > gap:
            out.append({"fs": p["fs"], "name": p["name"], "birth": p["birth"],
                        "year": y, "parent_year": nearest, "place": p["place"]})
    positive = sum(1 for p in byx.values() if (year(p["birth"]) or 0) > 0)
    return sorted(out, key=lambda r: r["year"]), positive


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("gedcom")
    ap.add_argument("--gap", type=int, default=500,
                    help="years a child may postdate a B.C. parent before it is suspect")
    ap.add_argument("--tsv")
    args = ap.parse_args()

    rows, positive = suspects(args.gedcom, args.gap)
    print(f"# Lost B.C. signs\n")
    print(f"{len(rows)} people have a positive birth year whose nearest parent is B.C. by more "
          f"than {args.gap} years, out of {positive:,} positive-dated people "
          f"({100 * len(rows) / positive:.1f}%).\n")
    print("| birth as written | reads as | nearest parent | name | place |")
    print("|---|---:|---:|---|---|")
    for r in rows:
        print(f"| {r['birth']} | {r['year']} | {r['parent_year']} | {r['name']} | {r['place']} |")

    if args.tsv:
        with open(args.tsv, "w", encoding="utf-8", newline="\n") as f:
            f.write("fs_id\tbirth_as_written\treads_as\tnearest_parent\tname\tplace\n")
            for r in rows:
                f.write(f"{r['fs']}\t{r['birth']}\t{r['year']}\t{r['parent_year']}"
                        f"\t{r['name']}\t{r['place']}\n")
        print(f"\nWrote {args.tsv}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
