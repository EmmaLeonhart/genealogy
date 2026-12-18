"""One parent step from FamilySearch people already on Wikidata to their parents who are not.

    python scripts/familysearch-parent-step.py

Entity resolution, easy cases only (the queue's identification item, rewritten 2026-12-17:
"basic entity resolution between FamilySearch and Geni and Wikidata"; hard cases are skipped,
never held or asked about). Graph traversal over our own data, no names compared:

    child C in a FamilySearch export, C's _FSFTID on a Wikidata item q_C (P2889 roster)
    C's FamilySearch father F (or mother M) has no Wikidata item by P2889
    q_C has exactly one P22 (or P25) in out/wikidata/relations.tsv  ->  F = that item

A proposal is kept only when every child of F that is on Wikidata points at the same item, the
item carries no other FamilySearch id, and the item is not already claimed by another FS person.
Birth years are reported beside it (FamilySearch vs out/wikidata/dates.tsv); a gap of more than
30 years is skipped as a hard case. One step only: no proposal is fed back as an anchor.

It edits nothing. Writes reports/familysearch-parent-step.tsv (kept) and
reports/familysearch-parent-step-skipped.tsv (why each other one was left).
"""
from __future__ import annotations

import collections
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FS_DIR = ROOT / "gedcom" / "familysearch"
WD = ROOT / "out" / "wikidata"
OUT = ROOT / "reports" / "familysearch-parent-step.tsv"
SKIP = ROOT / "reports" / "familysearch-parent-step-skipped.tsv"
YEAR = re.compile(r"(\d{3,4})")


def load_familysearch():
    """FS id -> name, sex, birth year, parents {'HUSB': set, 'WIFE': set}, union over exports."""
    name, sex, year = {}, {}, {}
    parents = collections.defaultdict(lambda: {"HUSB": set(), "WIFE": set()})
    for path in sorted(FS_DIR.glob("*.ged")):
        if "-test" in path.stem:
            continue
        fs_of, famc, fams = {}, {}, {}
        cur, kind, inb, rec = None, None, False, {}
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                line = line.rstrip("\r\n")
                if line.startswith("0 "):
                    m = re.match(r"0 (@[^@]+@) (INDI|FAM)", line)
                    cur, kind = (m.group(1), m.group(2)) if m else (None, None)
                    inb = False
                    if kind == "INDI":
                        rec = {"famc": []}
                        famc[cur] = rec["famc"]
                    elif kind == "FAM":
                        fams[cur] = {"HUSB": [], "WIFE": []}
                    continue
                if not cur:
                    continue
                if kind == "INDI":
                    if line.startswith("1 _FSFTID"):
                        fs_of[cur] = line.split()[-1]
                        rec["fs"] = fs_of[cur]
                    elif line.startswith("1 NAME") and "name" not in rec:
                        rec["name"] = line[7:].replace("/", "").strip()
                    elif line.startswith("1 SEX"):
                        rec["sex"] = line[6:].strip()
                    elif line.startswith("1 FAMC"):
                        rec["famc"].append(line.split()[2])
                    elif line.startswith("1 BIRT"):
                        inb = True
                    elif line.startswith("1 "):
                        inb = False
                    elif inb and line.startswith("2 DATE") and "year" not in rec:
                        y = YEAR.search(line[7:])
                        if y:
                            # RootsMagic B.C. years are written without a sign; the converter marks them
                            rec["year"] = -int(y.group(1)) if "B.C." in line or "BC" in line else int(y.group(1))
                    if "fs" in rec:
                        fs = rec["fs"]
                        name.setdefault(fs, rec.get("name", ""))
                        if rec.get("sex") in ("M", "F"):
                            sex.setdefault(fs, rec["sex"])
                        if "year" in rec:
                            year.setdefault(fs, rec["year"])
                elif kind == "FAM" and line[:6] in ("1 HUSB", "1 WIFE"):
                    fams[cur][line[2:6]].append(line.split()[2])
        for x, fcs in famc.items():
            if x not in fs_of:
                continue
            for fc in fcs:
                for role in ("HUSB", "WIFE"):
                    for p in fams.get(fc, {}).get(role, []):
                        if p in fs_of:
                            parents[fs_of[x]][role].add(fs_of[p])
    return name, sex, year, parents


def main() -> None:
    name, sex, year, parents = load_familysearch()
    fs_to_q, q_to_fs = collections.defaultdict(set), collections.defaultdict(set)
    with open(WD / "p2889-all.tsv", encoding="utf-8") as f:
        for line in f:
            x = line.rstrip("\n").split("\t")
            if len(x) >= 2 and x[0].startswith("wd:Q"):
                fs_to_q[x[1]].add(x[0])
                q_to_fs[x[0]].add(x[1])
    rel = {}
    with open(WD / "relations.tsv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            rel[r["qid"]] = (r["p22"], r["p25"])
    wd_year = {}
    with open(WD / "dates.tsv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["birth_year"].lstrip("-").isdigit():
                wd_year[r["qid"]] = int(r["birth_year"])

    # proposals[parent_fs] = list of (child_fs, child_q, slot, candidate_q or None)
    proposals = collections.defaultdict(list)
    for child, ps in parents.items():
        qs = fs_to_q.get(child, set())
        if len(qs) != 1:
            continue
        (qc,) = qs
        for role, slot, col in (("HUSB", "father", 0), ("WIFE", "mother", 1)):
            for p in ps[role]:
                if p in fs_to_q:
                    continue
                vals = [v for v in rel.get(qc, ("", ""))[col].split(";") if v]
                proposals[p].append((child, qc, slot, vals[0] if len(vals) == 1 else None, len(vals)))

    kept, skipped = [], []
    claimed = collections.Counter()
    for p, props in proposals.items():
        cands = {c[3] for c in props}
        why = ""
        if None in cands:
            why = "a child's item has " + ("no" if any(c[4] == 0 for c in props) else "several") + " parents in that slot"
        elif len(cands) > 1:
            why = "children's items point at different parents"
        else:
            (q,) = cands
            if q_to_fs.get(q):
                why = "the item already carries FamilySearch id " + ",".join(sorted(q_to_fs[q]))
            elif p in year and q in wd_year and abs(year[p] - wd_year[q]) > 30:
                why = f"birth years far apart ({year[p]} vs {wd_year[q]})"
        row = [p, name.get(p, ""), year.get(p, ""), props[0][2],
               ";".join(sorted({c[0] for c in props})), ";".join(sorted({c[1] for c in props}))]
        if why:
            skipped.append(row + [";".join(sorted(c for c in cands if c)), why])
        else:
            (q,) = cands
            claimed[q] += 1
            kept.append(row + [q, wd_year.get(q, "")])
    dup = {q for q, n in claimed.items() if n > 1}
    for row in [r for r in kept if r[6] in dup]:
        kept.remove(row)
        skipped.append(row[:6] + [row[6], "two FamilySearch people proposed for one item"])

    head = ["fs_id", "fs_name", "fs_birth", "slot", "via_child_fs", "via_child_wd"]
    for path, rows, tail in ((OUT, kept, ["wd_item", "wd_birth"]), (SKIP, skipped, ["candidates", "why"])):
        rows.sort(key=lambda r: r[0])
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(head + tail)
            w.writerows(rows)
    print(f"{len(proposals):,} FamilySearch parents without an item, of a child on Wikidata")
    print(f"{len(kept):,} resolved to one Wikidata item, {len(skipped):,} skipped")
    for why, n in collections.Counter(r[-1].split(" (")[0].split(" FamilySearch id")[0] for r in skipped).most_common():
        print(f"  {n:>6}  {why}")


if __name__ == "__main__":
    main()
