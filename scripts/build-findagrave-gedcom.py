"""THE FIND A GRAVE GEDCOM: the local tree's record of Find a Grave memorials.

Emma, 2026-12-30 11:10 BCDT: *"INOCHI WAS SUPPOSED TO WORK FIRST AND FOREMOST ON A LOCAL
TREE ... FIX IT"*. The Find a Grave work had been scoped as "put P535 on a Wikidata item",
which is why 9,009 of her ancestors who have no item were never even searched. A memorial id
is a fact about a person and needs no Wikidata item: it belongs in the local tree.

This writes `exports/post-merge/findagrave-ids.ged`, the sibling of
`wikidata-qid-links.ged` and built on the same pattern: each `INDI` is a **Geni profile id**,
the repo's primary key, carrying the memorial as a `REFN` plus a readable `NOTE`. It holds no
relationship data, so it merges into the synoptic tree without asserting anything about
anybody's family.

A person with no Geni id is keyed on their FamilySearch id instead, as
`render-familysearch-gedcom.py` does: xref `@IFS<id>@` with `1 REFN fs:<id>`.

Input: `reports/findagrave-local-tree.tsv`. Nothing here talks to Wikidata or to
findagrave.com; it only writes what has already been confirmed and recorded.
"""
from __future__ import annotations

import csv
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "reports" / "findagrave-local-tree.tsv"
OUT = ROOT / "exports" / "post-merge" / "findagrave-ids.ged"

# The corpus accepts exactly four xref prefixes and `GENI_ID_RE` accepts nothing else, so a
# Geni id must be bare digits before it becomes `@I<digits>@`.
DIGITS = re.compile(r"^\d+$")
FS_ID = re.compile(r"^[A-Z0-9]{4}-[A-Z0-9]{3}$")

HEAD = """0 HEAD
1 SOUR genimerge
2 NAME scripts/build-findagrave-gedcom.py
1 NOTE THE FIND A GRAVE GEDCOM: the local tree's record of Find a Grave memorials.
2 CONT Each INDI is a Geni profile id, or a FamilySearch id where there is no Geni id, carrying one memorial. It holds no relationship data.
2 CONT A memorial id is a fact about a person and needs no Wikidata item: this file is why the ids do not depend on one.
2 CONT Built from reports/findagrave-local-tree.tsv. Nothing here was sent to Wikidata.
1 GEDC
2 VERS 5.5.1
2 FORM LINEAGE-LINKED
1 CHAR UTF-8
"""


def main() -> int:
    if not SRC.exists():
        print(f"missing {SRC}", file=sys.stderr)
        return 1
    rows = list(csv.DictReader(open(SRC, encoding="utf-8", newline=""), delimiter="\t"))

    by_person: dict[tuple[str, str], list[dict]] = {}
    skipped = []
    for r in rows:
        geni, fs = (r.get("geni_id") or "").strip(), (r.get("familysearch_id") or "").strip()
        if geni and DIGITS.match(geni):
            key = ("geni", geni)
        elif fs and FS_ID.match(fs):
            key = ("fs", fs)
        else:
            skipped.append(r)
            continue
        by_person.setdefault(key, []).append(r)

    lines = [HEAD.rstrip("\n")]
    for (kind, ident) in sorted(by_person, key=lambda k: (k[0], k[1])):
        group = by_person[(kind, ident)]
        xref = f"@I{ident}@" if kind == "geni" else f"@IFS{ident}@"
        lines.append(f"0 {xref} INDI")
        if kind == "fs":
            lines.append(f"1 REFN fs:{ident}")
        for r in sorted(group, key=lambda x: x["memorial_id"]):
            mid = r["memorial_id"].strip()
            lines.append(f"1 REFN findagrave:{mid}")
            lines.append(f"1 NOTE https://www.findagrave.com/memorial/{mid}")
            name = (r.get("name") or "").strip()
            if name:
                lines.append(f"2 CONT {name}")
            how = " ".join((r.get("how_established") or "").split())
            if how:
                # One line per CONT; GEDCOM 5.5.1 wants no very long lines.
                for chunk in (how[i:i + 200] for i in range(0, len(how), 200)):
                    lines.append(f"2 CONT {chunk}")
            status = (r.get("status") or "").strip()
            if status:
                lines.append(f"2 CONT status: {status}")
    lines.append("0 TRLR")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")

    geni_n = sum(1 for k in by_person if k[0] == "geni")
    fs_n = sum(1 for k in by_person if k[0] == "fs")
    print(f"{len(rows)} rows -> {len(by_person)} individuals "
          f"({geni_n} on a Geni id, {fs_n} on a FamilySearch id)")
    if skipped:
        print(f"⛔ {len(skipped)} rows had no usable local identifier and were left out:")
        for r in skipped:
            print(f"   {r.get('name','?')} memorial {r.get('memorial_id','?')}")
    print(f"written: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
