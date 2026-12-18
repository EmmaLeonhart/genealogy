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

The same step on the Geni side (2026-12-18): the child's Wikidata item carries a Geni id (P2600)
present in the synoptic tree, out/merged.ged; the Geni child's one father (or mother) there is
the FamilySearch parent's Geni profile. Same refusals; a parent who is our own FS<id> render of a
FamilySearch person is not a Geni profile and is skipped. Writes
reports/familysearch-parent-step-geni.tsv and its -skipped file.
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
    main_wikidata(name, year, parents)
    cross_check()


def cross_check() -> None:
    """Where both steps paired one FamilySearch parent, the Wikidata item must carry that Geni id.

    Measured 2026-12-18: 505 parents paired on both sides, 95 agree, 389 items carry no Geni id,
    21 disagree (mostly a second Geni profile for one person; a few different people, such as
    Saher de Quincy against Ranulph de Bostock). A disagreement is a hard case: both pairs go to
    the skipped files.
    """
    geni_of_q = collections.defaultdict(set)
    with open(WD / "p2600-all.tsv", encoding="utf-8") as f:
        for line in f:
            x = line.rstrip("\n").split("\t")
            if len(x) >= 2:
                geni_of_q[x[0]].add(x[1])
    files = {"wd": OUT, "geni": ROOT / "reports" / "familysearch-parent-step-geni.tsv"}
    tables = {}
    for k, path in files.items():
        with open(path, encoding="utf-8", newline="") as f:
            r = csv.reader(f, delimiter="\t")
            tables[k] = (next(r), list(r))
    wd = {row[0]: row for row in tables["wd"][1]}
    ge = {row[0]: row for row in tables["geni"][1]}
    bad = {fs for fs in set(wd) & set(ge)
           if geni_of_q.get(wd[fs][6]) and ge[fs][6] not in geni_of_q[wd[fs][6]]}
    for k, path in files.items():
        head, rows = tables[k]
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(head)
            w.writerows(r for r in rows if r[0] not in bad)
        skip = path.with_name(path.stem + "-skipped.tsv")
        with open(skip, encoding="utf-8", newline="") as f:
            r = csv.reader(f, delimiter="\t")
            shead, srows = next(r), list(r)
        srows += [row[:6] + [row[6], "the Wikidata item and the Geni profile disagree"]
                  for row in rows if row[0] in bad]
        srows.sort(key=lambda r: r[0])
        with open(skip, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(shead)
            w.writerows(srows)
    print(f"cross-check: {len(set(wd) & set(ge)):,} paired on both sides, {len(bad)} disagree and are skipped")


def main_wikidata(name, year, parents) -> None:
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
    geni_step(name, year, parents, fs_to_q)


def geni_step(name, year, parents, fs_to_q) -> None:
    geni_of_q = collections.defaultdict(set)
    with open(WD / "p2600-all.tsv", encoding="utf-8") as f:
        for line in f:
            x = line.rstrip("\n").split("\t")
            if len(x) >= 2 and x[0].startswith("wd:Q"):
                geni_of_q[x[0]].add(x[1])
    fs_geni = {fs: {g for q in qs for g in geni_of_q.get(q, ())} for fs, qs in fs_to_q.items()}
    geni_fs = collections.defaultdict(set)
    for fs, gs in fs_geni.items():
        for g in gs:
            geni_fs[g].add(fs)
    # children on both sides: FS child -> its one Geni id
    child_g = {c: next(iter(fs_geni[c])) for c in parents if len(fs_geni.get(c, ())) == 1}
    want = {"@I" + g + "@" for g in child_g.values()}
    tree = ROOT / "out" / "merged.ged"
    famc, cur = {}, None
    with open(tree, encoding="utf-8", errors="replace") as f:     # pass 1: the children's FAMC
        for line in f:
            if line[0] == "0":
                cur = line.split()[1] if line.split()[1] in want else None
            elif cur and line.startswith("1 FAMC") and cur not in famc:
                famc[cur] = line.split()[2]
    fams = set(famc.values())
    fam_par, cur = collections.defaultdict(dict), None
    with open(tree, encoding="utf-8", errors="replace") as f:     # pass 2: those families' parents
        for line in f:
            if line[0] == "0":
                cur = line.split()[1] if line.split()[1] in fams else None
            elif cur and line[:6] in ("1 HUSB", "1 WIFE"):
                fam_par[cur].setdefault(line[2:6], []).append(line.split()[2])
    par_ids = {x for d in fam_par.values() for v in d.values() for x in v}
    g_year, g_name, cur, inb = {}, {}, None, False
    with open(tree, encoding="utf-8", errors="replace") as f:     # pass 3: the parents' name and birth year
        for line in f:
            if line[0] == "0":
                cur = line.split()[1] if line.split()[1] in par_ids else None
                inb = False
            elif cur:
                if line.startswith("1 NAME") and cur not in g_name:
                    g_name[cur] = line[7:].strip().replace("/", "")
                elif line.startswith("1 BIRT"):
                    inb = True
                elif line.startswith("1 "):
                    inb = False
                elif inb and line.startswith("2 DATE") and cur not in g_year:
                    y = YEAR.search(line[7:])
                    if y:
                        g_year[cur] = int(y.group(1))

    proposals = collections.defaultdict(list)
    for child, g in child_g.items():
        fc = famc.get("@I" + g + "@")
        for role, slot in (("HUSB", "father"), ("WIFE", "mother")):
            for p in parents[child][role]:
                if fs_geni.get(p):
                    continue
                vals = fam_par.get(fc, {}).get(role, []) if fc else []
                proposals[p].append((child, g, slot, vals[0] if len(vals) == 1 else None, len(vals)))
    kept, skipped, claimed = [], [], collections.Counter()
    for p, props in proposals.items():
        cands = {c[3] for c in props}
        why = ""
        if None in cands:
            why = "the Geni child has " + ("no" if any(c[4] == 0 for c in props) else "several") + " parents in that slot"
        elif len(cands) > 1:
            why = "children point at different Geni parents"
        else:
            (x,) = cands
            gid = x[2:-1]
            if gid.startswith("FS"):
                why = "the parent in our tree is a FamilySearch render, not a Geni profile"
            elif geni_fs.get(gid):
                why = "the Geni profile is already joined to FamilySearch id " + ",".join(sorted(geni_fs[gid]))
            elif p in year and x in g_year and abs(year[p] - g_year[x]) > 30:
                why = f"birth years far apart ({year[p]} vs {g_year[x]})"
        row = [p, name.get(p, ""), year.get(p, ""), props[0][2],
               ";".join(sorted({c[0] for c in props})), ";".join(sorted({c[1] for c in props}))]
        if why:
            skipped.append(row + [";".join(sorted(c[2:-1] for c in cands if c)), why])
        else:
            (x,) = cands
            claimed[x] += 1
            kept.append(row + [x[2:-1], g_name.get(x, ""), g_year.get(x, "")])
    dup = {"@I" + r[6] + "@" for r in kept if claimed["@I" + r[6] + "@"] > 1}
    for row in [r for r in kept if "@I" + r[6] + "@" in dup]:
        kept.remove(row)
        skipped.append(row[:6] + [row[6], "two FamilySearch people proposed for one Geni profile"])
    head = ["fs_id", "fs_name", "fs_birth", "slot", "via_child_fs", "via_child_geni"]
    out = ROOT / "reports" / "familysearch-parent-step-geni.tsv"
    for path, rows, tail in ((out, kept, ["geni_id", "geni_name", "geni_birth"]),
                             (out.with_name(out.stem + "-skipped.tsv"), skipped, ["candidates", "why"])):
        rows.sort(key=lambda r: r[0])
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(head + tail)
            w.writerows(rows)
    print(f"Geni side: {len(proposals):,} FamilySearch parents with no Geni id, of a child in the synoptic tree")
    print(f"{len(kept):,} resolved to one Geni profile, {len(skipped):,} skipped")
    for why, n in collections.Counter(r[-1].split(" (")[0].split(" FamilySearch id")[0] for r in skipped).most_common():
        print(f"  {n:>6}  {why}")


if __name__ == "__main__":
    main()
