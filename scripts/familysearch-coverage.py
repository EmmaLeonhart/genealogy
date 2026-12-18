"""What we have: each FamilySearch export against Wikidata and the synoptic tree, by exact joins only.

    python scripts/familysearch-coverage.py

Asked 2026-12-17 (Emma): "the assignment isn't to fix it immediately. It's to figure out what we
even have", and "most of it is just a couple graph traversals". This measures, per export in
gedcom/familysearch/ (test files skipped):

    people        INDI records
    fs_ids        distinct _FSFTID
    on_wikidata   FS ids carried by a Wikidata item (P2889, out/wikidata/p2889-all.tsv)
    with_geni     of those, items that also carry a Geni id (P2600, out/wikidata/p2600-all.tsv)
    in_synoptic   of those Geni ids, ones present in out/merged.ged
    walk_paired   FS ids the last positional walk paired to a Geni id
                  (reports/familysearch-positional-walk-pairs.tsv), not counting the above

No name is compared anywhere. Writes reports/familysearch-coverage.tsv.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FS_DIR = ROOT / "gedcom" / "familysearch"
OUT = ROOT / "reports" / "familysearch-coverage.tsv"


def roster(path: Path) -> dict[str, set[str]]:
    d: dict[str, set[str]] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            x = line.rstrip("\n").split("\t")
            if len(x) >= 2 and x[0].startswith("wd:Q"):
                d.setdefault(x[0], set()).add(x[1])
    return d


def main() -> None:
    p2889 = roster(ROOT / "out" / "wikidata" / "p2889-all.tsv")
    p2600 = roster(ROOT / "out" / "wikidata" / "p2600-all.tsv")
    fs_to_q: dict[str, set[str]] = {}
    for q, ids in p2889.items():
        for fs in ids:
            fs_to_q.setdefault(fs, set()).add(q)
    synoptic = set()
    with open(ROOT / "out" / "merged.ged", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("0 @I"):
                m = re.match(r"0 @I(\d+)@ INDI", line)
                if m:
                    synoptic.add(m.group(1))
    walk = set()
    wp = ROOT / "reports" / "familysearch-positional-walk-pairs.tsv"
    if wp.exists():
        with open(wp, encoding="utf-8", newline="") as f:
            walk = {r["fs_id"] for r in csv.DictReader(f, delimiter="\t") if r.get("fs_id")}

    rows = []
    all_fs, all_people = set(), 0
    for path in sorted(FS_DIR.glob("*.ged")):
        if "-test" in path.stem:
            continue
        people, fs, indi = 0, set(), False
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                if line.startswith("0 "):
                    # FAM records carry FamilySearch relationship ids under _FSFTID too
                    indi = line.rstrip().endswith("INDI")
                    people += indi
                elif indi and line.startswith("1 _FSFTID"):
                    fs.add(line.split()[-1])
        all_fs |= fs
        all_people += people
        on_wd = {x for x in fs if x in fs_to_q}
        geni = {x: {g for q in fs_to_q[x] for g in p2600.get(q, ())} for x in on_wd}
        with_geni = {x for x, g in geni.items() if g}
        in_syn = {x for x, g in geni.items() if g & synoptic}
        walk_only = (fs & walk) - with_geni
        rows.append([path.name, people, len(fs), len(on_wd), len(with_geni), len(in_syn), len(walk_only)])
    on_wd = {x for x in all_fs if x in fs_to_q}
    geni = {x: {g for q in fs_to_q[x] for g in p2600.get(q, ())} for x in on_wd}
    with_geni = {x for x, g in geni.items() if g}
    rows.append(["ALL (distinct FS ids)", all_people, len(all_fs), len(on_wd), len(with_geni),
                 len({x for x, g in geni.items() if g & synoptic}), len((all_fs & walk) - with_geni)])

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["export", "people", "fs_ids", "on_wikidata", "with_geni", "in_synoptic", "walk_paired"])
        w.writerows(rows)
    for r in rows:
        print("\t".join(map(str, r)))


if __name__ == "__main__":
    main()
