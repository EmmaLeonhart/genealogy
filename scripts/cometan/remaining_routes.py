#!/usr/bin/env python3
"""For each unjoined Cometan relative, the cheapest route to settle them.

Emma's queue item 1 is the last of the FamilySearch ids. The method that has worked is
to READ a joined relative's page rather than run the Add Child form (INTENT.md,
2026-12-19), so this groups the people still outstanding by the family whose page would
settle them, and prints the sharpest fact we hold about each: an exact day, a
distinctive name, a death place. One page read can then decide several people.

    python scripts/cometan/remaining_routes.py > reports/cometan/synoptic/remaining-routes.md
"""
from __future__ import annotations
import collections, csv, re, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
GED = ROOT / "targets/brandon-reese-taylor/Cometan's Family Tree.ged"
WORK = ROOT / "reports/cometan/synoptic/geni-only-dead.tsv"

def records(path):
    cur, buf = None, []
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.rstrip("\n")
        if line.startswith("0 "):
            if cur: yield cur, buf
            parts = line.split()
            cur, buf = (parts[1] if len(parts) > 2 else None), []
        else:
            buf.append(line)
    if cur: yield cur, buf

def main():
    indi, fam = {}, {}
    for x, b in records(GED):
        if x is None: continue
        (fam if x.startswith("@F") else indi)[x] = b

    # child -> family
    childof = {}
    for f, b in fam.items():
        for l in b:
            if l.startswith("1 CHIL "): childof[l.split()[2]] = f

    rows = list(csv.DictReader(open(WORK, encoding="utf-8"), delimiter="\t"))
    bygroup = collections.defaultdict(list)
    for r in rows:
        bygroup[childof.get(r["ancestry"], "(no family)")].append(r)

    print("# The people still outstanding, grouped by the page that would settle them\n")
    print("Reading a joined relative's page costs one call and returns a whole family; the")
    print("Add Child form costs a dozen. So these are grouped by family, with the sharpest")
    print("fact we hold about each person, and the relatives already joined.\n")
    print(f"**{len(rows)} people in {len(bygroup)} families.**\n")

    for f, people in sorted(bygroup.items(), key=lambda kv: -len(kv[1])):
        rel = people[0].get("joined_relatives_on_familysearch", "") or "(none joined)"
        print(f"## {len(people)} in family {f}\n")
        print(f"- already joined: {rel}")
        for l in fam.get(f, []):
            if l.startswith("1 MARR"): pass
        marr = []
        blk = fam.get(f, []); seen = False
        for l in blk:
            if l.startswith("1 MARR"): seen = True
            elif seen and l.startswith("2 DATE"): marr.append(l[7:])
            elif seen and l.startswith("2 PLAC"): marr.append("at " + l[7:]); seen = False
        if marr: print(f"- marriage: {' '.join(marr)}")
        print()
        for r in sorted(people, key=lambda r: r["birth"]):
            sharp = []
            if re.search(r"\d{1,2} \w+ \d{4}|\d{1,2} \w{3} \d{4}", r["birth"]): sharp.append("exact birth day")
            if r["death"] and re.search(r"\d{1,2} ", r["death"]): sharp.append("exact death day")
            elif r["death"]: sharp.append("death month")
            nm = r["name"]
            if len(nm.split()) > 2: sharp.append("distinctive middle name")
            print(f"- **{nm}** b. {r['birth'] or '?'}, d. {r['death'] or '?'}, {r['birth_place'] or 'no place'}"
                  + (f" — {', '.join(sharp)}" if sharp else " — nothing sharp"))
        print()

if __name__ == "__main__":
    main()
