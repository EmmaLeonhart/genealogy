"""Build the FamilySearch-against-Wikidata half of the conflicting-parents list.

Emma, 2026-12-21: "figure out how to deal with when there's completely conflicting parents,
and we'll have like a list or something that tracks these completely conflicting parents."
Her worked example is Erik Turesson Bielke (KZCR-M22) against Erik Stensson (Bielke)
(wd:Q132083397) -- a FamilySearch id against a Wikidata item. The existing
reports/conflicting-parents.tsv covers only the Geni-against-Wikidata axis, where the
patronymic rule decides 4 of 224 cases because that population is not Scandinavian.
This script covers the axis her example is actually on.

    python scripts/build-conflicting-parents-fs.py

Reads, all local:
    gedcom/familysearch/*.ged      the exports: who each person's parents are, by FS id
    out/wikidata/p2889-all.tsv     wd:Q <-> FamilySearch id
    out/wikidata/relations.tsv     each item's P22 (father) and P25 (mother) on Wikidata

Writes reports/conflicting-parents-fs.tsv and prints the taxonomy.

A conflict here means: the same person is reachable on both sides, both sides name a
parent, both parents resolve to Wikidata items, and those items differ. Where the
FamilySearch parent has no Wikidata item at all there is nothing to disagree with, so it
is counted separately rather than called a conflict.
"""
import csv, os, re, sys, unicodedata
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GED_DIR = os.path.join(HERE, "gedcom", "familysearch")
OUT = os.path.join(HERE, "reports", "conflicting-parents-fs.tsv")

# Scandinavian patronymic endings only. A bare English "-son" (Nelson, Hodgson) is a fixed
# surname and makes no claim about the father's given name, so it is deliberately absent.
PAT = re.compile(r"^(.+?)(sson|sen|zoon|dotter|datter|dottir|dóttir|poika)$", re.I)


def norm(s):
    return unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()


def name_parts(name):
    toks = [t for t in re.split(r"[\s,/]+", name or "") if t]
    given = toks[0] if toks else ""
    pat = ""
    for t in toks[1:]:
        m = PAT.match(t)
        if m and len(m.group(1)) >= 2:
            pat = t
            break
    return given, pat


def parse_gedcom(path):
    """-> (people, families). people[xref] = {fsid, name, famc}; families[xref] = {husb, wife}."""
    people, families = {}, {}
    cur = cur_kind = None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            if not line:
                continue
            if line.startswith("0 "):
                parts = line.split(" ", 2)
                cur = cur_kind = None
                if len(parts) == 3 and parts[1].startswith("@"):
                    if parts[2] == "INDI":
                        cur, cur_kind = parts[1], "I"
                        people[cur] = {"fsid": "", "name": "", "famc": ""}
                    elif parts[2] == "FAM":
                        cur, cur_kind = parts[1], "F"
                        families[cur] = {"husb": "", "wife": ""}
                continue
            if cur is None:
                continue
            if cur_kind == "I":
                if line.startswith("1 _FSFTID "):
                    people[cur]["fsid"] = line[10:].strip()
                elif line.startswith("1 NAME ") and not people[cur]["name"]:
                    people[cur]["name"] = line[7:].replace("/", " ").strip()
                elif line.startswith("1 FAMC "):
                    people[cur]["famc"] = line[7:].strip()
            elif cur_kind == "F":
                if line.startswith("1 HUSB "):
                    families[cur]["husb"] = line[7:].strip()
                elif line.startswith("1 WIFE "):
                    families[cur]["wife"] = line[7:].strip()
    return people, families


def main():
    # --- the FamilySearch side: fsid -> (name, father fsid, mother fsid) -------------
    fs = {}
    names = {}
    files = sorted(f for f in os.listdir(GED_DIR) if f.endswith(".ged"))
    for fn in files:
        path = os.path.join(GED_DIR, fn)
        if os.path.getsize(path) == 0:
            continue
        people, families = parse_gedcom(path)
        for xref, p in people.items():
            if not p["fsid"]:
                continue
            names.setdefault(p["fsid"], p["name"])
            fam = families.get(p["famc"] or "", None)
            if not fam:
                continue
            fa = people.get(fam["husb"], {}).get("fsid", "")
            mo = people.get(fam["wife"], {}).get("fsid", "")
            rec = fs.setdefault(p["fsid"], {"father": "", "mother": ""})
            if fa and not rec["father"]:
                rec["father"] = fa
            if mo and not rec["mother"]:
                rec["mother"] = mo
    print(f"FamilySearch exports read: {len(files)}; people with an FS id: {len(fs):,}")

    # --- the joins -------------------------------------------------------------------
    q2fs, fs2q = {}, {}
    with open(os.path.join(HERE, "out", "wikidata", "p2889-all.tsv"), encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2:
                continue
            q, f = parts[0], parts[1]
            q2fs.setdefault(q, f)
            fs2q.setdefault(f, q)
    print(f"Wikidata<->FamilySearch pairs: {len(fs2q):,}")

    rel = {}
    with open(os.path.join(HERE, "out", "wikidata", "relations.tsv"), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r.get("p22") or r.get("p25"):
                rel[r["qid"]] = (r.get("p22", ""), r.get("p25", ""))
    print(f"Wikidata items stating a parent: {len(rel):,}")

    # --- compare ---------------------------------------------------------------------
    rows = []
    tally = Counter()
    for q, fsid in q2fs.items():
        rec = fs.get(fsid)
        if not rec:
            continue
        tally["person on both sides"] += 1
        wd_fa, wd_mo = rel.get(q, ("", ""))
        for prop, fs_parent, wd_parent in (("P22", rec["father"], wd_fa), ("P25", rec["mother"], wd_mo)):
            if not fs_parent and not wd_parent:
                continue
            if not fs_parent:
                tally["only Wikidata names this parent"] += 1
                continue
            if not wd_parent:
                tally["only FamilySearch names this parent"] += 1
                continue
            fs_parent_q = fs2q.get(fs_parent, "")
            if not fs_parent_q:
                tally["FamilySearch parent has no Wikidata item: nothing to disagree with"] += 1
                continue
            # relations.tsv may hold several values separated by commas
            wd_vals = [v.strip() for v in re.split(r"[,;|]", wd_parent) if v.strip()]
            if fs_parent_q in wd_vals:
                tally["agree"] += 1
                continue
            tally["CONFLICT"] += 1
            a = names.get(fs_parent, "")
            b_fs = q2fs.get(wd_vals[0], "")
            b = names.get(b_fs, "")
            ga, pa = name_parts(a)
            gb, pb = name_parts(b)
            if pa and pb:
                if norm(pa) == norm(pb):
                    verdict = ("same patronymic AND same given name: likely the SAME person recorded twice"
                               if norm(ga) == norm(gb) else
                               "same patronymic, DIFFERENT given name: different people")
                elif norm(ga) == norm(gb):
                    verdict = "SAME given name, DIFFERENT patronymic: DIFFERENT PEOPLE - her Erik case"
                else:
                    verdict = "different given name and different patronymic: different people"
            elif pa or pb:
                verdict = "only one side carries a patronymic: the rule cannot decide"
            else:
                verdict = "no patronymic on either side: the rule does not apply"
            rows.append(dict(child_qid=q, child_fsid=fsid, child_name=names.get(fsid, ""),
                             property=prop,
                             familysearch_parent_fsid=fs_parent, familysearch_parent_name=a,
                             familysearch_parent_qid=fs_parent_q,
                             wikidata_parent_qid=wd_vals[0], wikidata_parent_name=b,
                             patronymic_verdict=verdict))

    rows.sort(key=lambda r: (r["patronymic_verdict"], r["child_qid"]))
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else
                           ["child_qid", "child_fsid", "child_name", "property",
                            "familysearch_parent_fsid", "familysearch_parent_name",
                            "familysearch_parent_qid", "wikidata_parent_qid",
                            "wikidata_parent_name", "patronymic_verdict"],
                           delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    print(f"\n{len(rows):,} conflicts written to reports/conflicting-parents-fs.tsv\n")
    for k, n in tally.most_common():
        print(f"  {n:>8,}  {k}")
    print("\nby the patronymic rule:")
    for v, n in Counter(r["patronymic_verdict"] for r in rows).most_common():
        print(f"  {n:>6,}  {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
