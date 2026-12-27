"""Parent and child steps from FamilySearch people already matched to Wikidata / Geni, to relatives who are not.

    python scripts/familysearch-parent-step.py [--rounds N]      default 8 rounds

Entity resolution, easy cases only (the queue's identification item, rewritten 2026-12-17:
"basic entity resolution between FamilySearch and Geni and Wikidata"; hard cases are skipped,
never held or asked about). Graph traversal over our own data:

    child C in a FamilySearch export, C matched to a Wikidata item q_C (P2889 roster, or an earlier round)
    C's FamilySearch father F (or mother M) has no Wikidata item yet
    q_C has exactly one P22 (or P25) in out/wikidata/relations.tsv  ->  F = that item

The same on the Geni side: C's Geni id (through q_C's P2600, or an earlier round) is in the synoptic
tree, out/merged.ged; the Geni child's one father (or mother) there is F's Geni profile.

A proposal is kept only when every matched child of F points at the same item/profile, it carries
no other FamilySearch id, it is not claimed by two FamilySearch people (in the down step both are
kept, marked "FamilySearch duplicate": same parent and same given name), birth years are within 30,
the Wikidata and Geni sides agree where both exist (the item carries the proposed Geni id), and the
names at least vaguely match (Emma, 2026-12-18: "They need to have names that at least vaguely match
each other"); an unnamed side passes ("an nn on one with a name on another is not two different
people", Emma, 2026-10-07). Vague match: a name word on each side ~80% alike after accents and filler
words (de, of, ibn, titles) are dropped; translations it misses (Heinrich/Henry) are skipped as hard.

Down a generation too (2026-12-18, for descendants exports, whose matched people are at the top, such
as Eve in the Adam export): a FamilySearch child of a matched parent is matched to the one child of the
parent's item (P22/P25 pointing at it, or its P40) or Geni profile whose name vaguely matches; an
unnamed child is skipped, since only the name tells siblings apart.

Rounds (Emma, 2026-12-18: "continue running it"): each round's kept pairs are anchors for the next.
The positional walk's error grew 3.9% -> 27.1% over 8 rounds that way, so every round's counts and
name-mismatch rate are printed and written, and the run stops when a round adds nothing.

It edits nothing. Writes reports/familysearch-parent-step.tsv and -geni.tsv (kept, with the round)
and their -skipped files. Wikidata labels for the name check come from the query service, one
request per 1,000 items, cached in reports/familysearch-parent-step-wd-labels.tsv.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FS_DIR = ROOT / "gedcom" / "familysearch"
WD = ROOT / "out" / "wikidata"
REP = ROOT / "reports"
OUT = REP / "familysearch-parent-step.tsv"
OUT_G = REP / "familysearch-parent-step-geni.tsv"
LABELS = REP / "familysearch-parent-step-wd-labels.tsv"
TREE = ROOT / "out" / "merged.ged"
BY_DATES = REP / "familysearch-geni-by-dates.tsv"
YEAR = re.compile(r"(\d{3,4})")

# ---------------------------------------------------------------- names
STOP = set("""de of the von van af av ibn ben bin bat bar ap la le les del della da di du y and i ii iii iv v vi vii
viii ix x mac mc o al el ha nn n unknown unk wife husband daughter son mrs mr sir king queen princess prince count
countess duke duchess earl lord lady saint st jarl konge dronning graf grafin herzog younger elder great pharaoh
emperor empress""".split())
EMPTY_MARK = {"nn", "n", "unknown", "unk", "wife", "husband", "mrs", "mr"}


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return s.replace("ø", "o").replace("æ", "ae").replace("ð", "d").replace("þ", "th").replace("ß", "ss")


def name_words(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z]+", _fold(s)) if len(t) >= 2 and t not in STOP]


def unnamed(s: str) -> bool:
    raw = re.findall(r"[a-z]+", _fold(s))
    return not name_words(s) or (bool(raw) and raw[0] in EMPTY_MARK)


def names_verdict(a: str, others: list[str]) -> str:
    """'match', 'unnamed' or 'mismatch' between a FamilySearch name and the other side's names."""
    if unnamed(a) or not others or all(unnamed(b) for b in others):
        return "unnamed"
    wa = name_words(a)
    for b in others:
        for x in wa:
            for y in name_words(b):
                if SequenceMatcher(None, x, y).ratio() >= 0.8:
                    return "match"
    return "mismatch"


def wd_labels(qids: set[str]) -> dict[str, list[str]]:
    """Labels and aliases of the items, from the cache, the rest from the query service."""
    have = collections.defaultdict(list)
    if LABELS.exists():
        with open(LABELS, encoding="utf-8", newline="") as f:
            for r in csv.reader(f, delimiter="\t"):
                if r and r[0].startswith("wd:Q"):
                    have[r[0]].extend(x for x in r[1:] if x)
    miss = sorted(q for q in qids if q not in have)
    for i in range(0, len(miss), 1000):
        chunk = miss[i:i + 1000]
        query = "SELECT ?i ?l WHERE { VALUES ?i { %s } ?i rdfs:label|skos:altLabel ?l }" % " ".join(chunk)
        req = urllib.request.Request(
            "https://query.wikidata.org/sparql",
            data=urllib.parse.urlencode({"query": query, "format": "json"}).encode(),
            headers={"User-Agent": "genealogy-check/1.0 (research script)",
                     "Accept": "application/sparql-results+json"})
        d = json.load(urllib.request.urlopen(req, timeout=180))
        got = collections.defaultdict(list)
        for b in d["results"]["bindings"]:
            got["wd:" + b["i"]["value"].rsplit("/", 1)[1]].append(b["l"]["value"])
        for q in chunk:
            have[q] = sorted(set(got.get(q, []))) or [""]
        time.sleep(2)
    if miss:
        with open(LABELS, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            for q in sorted(have):
                w.writerow([q] + have[q])
    return have


# ---------------------------------------------------------------- FamilySearch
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


# ---------------------------------------------------------------- one round, each side
def decide(props, why_extra):
    """Shared refusals. props: (child, child_anchor, slot, candidate or None, n_candidates)."""
    cands = {c[3] for c in props}
    if None in cands:
        if props[0][2] == "child":
            return None, cands, "no single child of the matched parent whose name matches"
        return None, cands, "a child has " + ("no" if any(c[4] == 0 for c in props) else "several") + " parents in that slot"
    if len(cands) > 1:
        return None, cands, "children point at different parents"
    (x,) = cands
    return x, cands, why_extra(x)


def wikidata_round(name, year, parents, fs_to_q, q_to_fs, rel, wd_year, done):
    proposals = collections.defaultdict(list)
    for child, ps in parents.items():
        qs = fs_to_q.get(child, set())
        if len(qs) != 1:
            continue
        (qc,) = qs
        for role, slot, col in (("HUSB", "father", 0), ("WIFE", "mother", 1)):
            for p in ps[role]:
                if p in fs_to_q or p in done:
                    continue
                vals = [v for v in rel.get(qc, ("", ""))[col].split(";") if v]
                proposals[p].append((child, qc, slot, vals[0] if len(vals) == 1 else None, len(vals)))

    def extra(q):
        if q_to_fs.get(q):
            return "the item already carries FamilySearch id " + ",".join(sorted(q_to_fs[q]))
        return ""
    return proposals, extra


def geni_round(parents, fs_geni, geni_fs, done):
    child_g = {c: next(iter(fs_geni[c])) for c in parents if len(fs_geni.get(c, ())) == 1}
    want = {"@I" + g + "@" for g in child_g.values()}
    famc, cur = {}, None
    with open(TREE, encoding="utf-8", errors="replace") as f:     # pass 1: the children's FAMC
        for line in f:
            if line[0] == "0":
                cur = line.split()[1] if line.split()[1] in want else None
            elif cur and line.startswith("1 FAMC") and cur not in famc:
                famc[cur] = line.split()[2]
    fams = set(famc.values())
    fam_par, cur = collections.defaultdict(dict), None
    with open(TREE, encoding="utf-8", errors="replace") as f:     # pass 2: those families' parents
        for line in f:
            if line[0] == "0":
                cur = line.split()[1] if line.split()[1] in fams else None
            elif cur and line[:6] in ("1 HUSB", "1 WIFE"):
                fam_par[cur].setdefault(line[2:6], []).append(line.split()[2])
    proposals = collections.defaultdict(list)
    for child, g in child_g.items():
        fc = famc.get("@I" + g + "@")
        for role, slot in (("HUSB", "father"), ("WIFE", "mother")):
            for p in parents[child][role]:
                if fs_geni.get(p) or p in done:
                    continue
                vals = fam_par.get(fc, {}).get(role, []) if fc else []
                proposals[p].append((child, g, slot, vals[0][2:-1] if len(vals) == 1 else None, len(vals)))

    def extra(gid):
        if gid.startswith("FS"):
            return "the parent in our tree is a FamilySearch render, not a Geni profile"
        if geni_fs.get(gid):
            return "the Geni profile is already joined to FamilySearch id " + ",".join(sorted(geni_fs[gid]))
        return ""
    return proposals, extra


def given_match(a: str, others: list[str]) -> bool:
    """The first name word of a vaguely matches the first name word of one of the others. Siblings
    share a patronymic or surname, so for a child only the given name tells them apart (2026-12-18:
    any-word matching paired Jorundur Atlason with his brother Mar Atlason)."""
    wa = name_words(a)
    if not wa:
        return False
    for b in others:
        wb = name_words(b)
        if wb and SequenceMatcher(None, wa[0], wb[0]).ratio() >= 0.8:
            return True
    return False


def same_names(a: str, b: str) -> bool:
    """For two FamilySearch records taken as one person's duplicates: the given name matches, and when both
    have more than one name word, each side's second word is found among the other's words (2026-12-18: first name alone let Mael
    Sechnaill go onto his father Mael Ruanaid, Carl Gustaf onto Carl August)."""
    if not given_match(a, [b]):
        return False
    wa, wb = name_words(a), name_words(b)

    def found(x, ws):
        return any(SequenceMatcher(None, x, y).ratio() >= 0.8 for y in ws)
    if len(wa) < 2 or len(wb) < 2:          # a bare given name ("Enos") against a fuller one
        return True
    return found(wa[1], wb) and found(wb[1], wa)


def years_apart(a, b) -> bool:
    """Two birth years that cannot be one child's. From about 1690 parish books give the year, and a family gave
    a dead child's name to the next one: more than two years apart is a brother or sister (2026-12-27: Anders
    Pehrsson, born 1790, had gone onto Anders Persson, born 1798). Earlier years are estimates (Knut Helgesen Eik, 1565 and
    1570): ten years there, 30 before 1550."""
    if a is None or b is None:
        return False
    first = min(a, b)
    return abs(a - b) > (2 if first >= 1690 else 10 if first >= 1550 else 30)


def pick_child(c, cand_names, name, year, cand_year):
    """The one candidate child whose names match FamilySearch child c (same_names against one of its
    labels: the given name, and the second name word when both have one), or None. 2026-12-18: the
    given name alone took Carl Gustaf von Engestrom to his brother Carl August."""
    if unnamed(name.get(c, "")):
        return None
    hits = [x for x, ns in cand_names.items() if not all(unnamed(n) for n in ns)
            and not years_apart(year.get(c), cand_year.get(x))
            and any(same_names(name.get(c, ""), n) for n in ns if not unnamed(n))]
    return hits[0] if len(hits) == 1 else None


def wikidata_child_round(name, year, fs_children, fs_to_q, q_to_fs, kids_wd, wd_year, done):
    """Down a generation (2026-12-18, for descendants exports such as the Adam one, whose matched
    people are at the top): FamilySearch child c of a matched parent -> the one Wikidata child of
    the parent's item whose name vaguely matches."""
    want = collections.defaultdict(list)          # c -> [(parent_fs, parent_q)]
    for p, cs in fs_children.items():
        qs = fs_to_q.get(p, set())
        if len(qs) != 1:
            continue
        (qp,) = qs
        for c in cs:
            if c not in fs_to_q and c not in done:
                want[c].append((p, qp))
    labels = wd_labels({k for lst in want.values() for _, qp in lst for k in kids_wd.get(qp, ())})
    props = collections.defaultdict(list)
    for c, lst in want.items():
        for p, qp in lst:
            cands = kids_wd.get(qp, set())
            x = pick_child(c, {k: labels.get(k, [""]) for k in cands}, name, year, wd_year)
            props[c].append((p, qp, "child", x, len(cands)))

    def extra(q):
        if q_to_fs.get(q):
            return "the item already carries FamilySearch id " + ",".join(sorted(q_to_fs[q]))
        return ""
    return props, extra


def geni_child_round(name, year, fs_children, fs_geni, geni_fs, done):
    """The same down step on the Geni side, through the synoptic tree's FAMS and CHIL."""
    want = collections.defaultdict(list)
    for p, cs in fs_children.items():
        if len(fs_geni.get(p, ())) != 1:
            continue
        g = next(iter(fs_geni[p]))
        for c in cs:
            if not fs_geni.get(c) and c not in done:
                want[c].append((p, g))
    par = {"@I" + g + "@" for lst in want.values() for _, g in lst}
    fams_of, cur = collections.defaultdict(list), None
    with open(TREE, encoding="utf-8", errors="replace") as f:     # the parents' FAMS
        for line in f:
            if line[0] == "0":
                cur = line.split()[1] if line.split()[1] in par else None
            elif cur and line.startswith("1 FAMS"):
                fams_of[cur].append(line.split()[2])
    fams = {x for v in fams_of.values() for x in v}
    chil, cur = collections.defaultdict(list), None
    with open(TREE, encoding="utf-8", errors="replace") as f:     # those families' children
        for line in f:
            if line[0] == "0":
                cur = line.split()[1] if line.split()[1] in fams else None
            elif cur and line.startswith("1 CHIL"):
                chil[cur].append(line.split()[2][2:-1])
    kids = {g: {k for fm in fams_of.get("@I" + g + "@", []) for k in chil.get(fm, [])}
            for g in {g for lst in want.values() for _, g in lst}}
    g_name, g_year = geni_names_years({k for v in kids.values() for k in v})
    props = collections.defaultdict(list)
    for c, lst in want.items():
        for p, g in lst:
            x = pick_child(c, {k: [g_name.get(k, "")] for k in kids.get(g, set())}, name, year, g_year)
            props[c].append((p, g, "child", x, len(kids.get(g, ()))))

    def extra(gid):
        if gid.startswith("FS"):
            return "the child in our tree is a FamilySearch render, not a Geni profile"
        if geni_fs.get(gid):
            return "the Geni profile is already joined to FamilySearch id " + ",".join(sorted(geni_fs[gid]))
        return ""
    return props, extra


def geni_names_years(gids: set[str]):
    want = {"@I" + g + "@" for g in gids}
    g_year, g_name, cur, inb = {}, {}, None, False
    with open(TREE, encoding="utf-8", errors="replace") as f:     # pass 3: the parents' name and birth year
        for line in f:
            if line[0] == "0":
                x = line.split()[1]
                cur = x[2:-1] if x in want else None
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
    return g_name, g_year


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=8)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    name, sex, year, parents = load_familysearch()
    fs_to_q, q_to_fs = collections.defaultdict(set), collections.defaultdict(set)
    with open(WD / "p2889-all.tsv", encoding="utf-8") as f:
        for line in f:
            x = line.rstrip("\n").split("\t")
            if len(x) >= 2 and x[0].startswith("wd:Q"):
                fs_to_q[x[1]].add(x[0])
                q_to_fs[x[0]].add(x[1])
    geni_of_q = collections.defaultdict(set)
    with open(WD / "p2600-all.tsv", encoding="utf-8") as f:
        for line in f:
            x = line.rstrip("\n").split("\t")
            if len(x) >= 2 and x[0].startswith("wd:Q"):
                geni_of_q[x[0]].add(x[1])
    rel, kids_wd = {}, collections.defaultdict(set)
    with open(WD / "relations.tsv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            rel[r["qid"]] = (r["p22"], r["p25"])
            for par in (r["p22"] + ";" + r["p25"]).split(";"):
                if par:
                    kids_wd[par].add(r["qid"])
            for ch in (r["p40"] or "").split(";"):
                if ch:
                    kids_wd[r["qid"]].add(ch)
    fs_children = collections.defaultdict(set)
    for ch, ps in parents.items():
        for role in ("HUSB", "WIFE"):
            for par in ps[role]:
                fs_children[par].add(ch)
    wd_year = {}
    with open(WD / "dates.tsv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r["birth_year"].lstrip("-").isdigit():
                wd_year[r["qid"]] = int(r["birth_year"])
    fs_geni = collections.defaultdict(set)
    for fs, qs in fs_to_q.items():
        for q in qs:
            fs_geni[fs] |= geni_of_q.get(q, set())
    geni_fs = collections.defaultdict(set)
    for fs, gs in fs_geni.items():
        for g in gs:
            geni_fs[g].add(fs)

    # Pairs found by their own dates, name and relatives (familysearch-geni-by-dates.py) are anchors too, where
    # neither side is joined already; a Geni profile that carries a Wikidata item gives the item as well.
    q_of_geni = collections.defaultdict(set)
    for q, gs in geni_of_q.items():
        for g in gs:
            q_of_geni[g].add(q)
    seeded = 0
    if BY_DATES.exists():
        with open(BY_DATES, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                fs, g = r["fs_id"], r["geni_id"]
                if fs_geni.get(fs) or geni_fs.get(g) or fs in fs_to_q:
                    continue
                fs_geni[fs].add(g); geni_fs[g].add(fs); seeded += 1
                if len(q_of_geni.get(g, ())) == 1:
                    (q,) = q_of_geni[g]
                    if not q_to_fs.get(q):
                        fs_to_q[fs].add(q); q_to_fs[q].add(fs)
    print(f"{seeded:,} pairs taken from {BY_DATES.name} as anchors")

    kept_wd, kept_g, skip_wd, skip_g = [], [], [], []
    done_wd, done_g = set(), set()          # FS parents already decided on that side (kept or skipped)
    head = ["round", "fs_id", "fs_name", "fs_birth", "slot", "via_fs"]
    for rnd in range(1, args.rounds + 1):
        pw, extra_w = wikidata_round(name, year, parents, fs_to_q, q_to_fs, rel, wd_year, done_wd)
        pg, extra_g = geni_round(parents, fs_geni, geni_fs, done_g)
        cw, _ = wikidata_child_round(name, year, fs_children, fs_to_q, q_to_fs, kids_wd, wd_year, done_wd | set(pw))
        cg, _ = geni_child_round(name, year, fs_children, fs_geni, geni_fs, done_g | set(pg))
        up_w, up_g = set(pw), set(pg)
        pw.update(cw); pg.update(cg)
        # In the down step an item (profile) that already carries another FamilySearch id, or that two
        # FamilySearch children take, is FamilySearch's own duplicate record of the person (same parent,
        # same given name): kept and marked, so the descent can go on below it (2026-12-18: the Adam
        # export's Seth, Abel and Azura were refused this way, and nothing below them was reached).
        # A duplicate is believed only on our own FamilySearch data: the record already on the item is in
        # it and has the same names (same_names) (2026-12-18: without this, Arpad, son of Geza II, went onto his
        # sister Elena's item through a Hungarian label written family name first).
        def dup_ok(p, others):
            return bool(others) and all(o in name and same_names(name.get(p, ""), name[o])
                                        and not years_apart(year.get(p), year.get(o)) for o in others)

        dup_w, dup_g = set(), set()
        for props, up, held, dup in ((pw, up_w, q_to_fs, dup_w), (pg, up_g, geni_fs, dup_g)):
            for p in props:
                if p in up:
                    continue
                x = decide(props[p], lambda x: "")[0]
                if x and held.get(x) and dup_ok(p, held[x]):
                    dup.add(p)
        dec_w = {p: decide(v, extra_w if p in up_w else (lambda x, p=p: "" if p in dup_w else extra_w(x)))
                 for p, v in pw.items()}
        dec_g = {p: decide(v, extra_g if p in up_g else (lambda x, p=p: "" if p in dup_g else extra_g(x)))
                 for p, v in pg.items()}
        # A down step that found no single child is not a decision: the person stays open for the up
        # step in a later round, and is not written to the skipped file (it would repeat every round).
        for dec, up in ((dec_w, up_w), (dec_g, up_g)):
            for p in [p for p, (x, _, why) in dec.items() if p not in up and x is None]:
                del dec[p]
        pw = {p: v for p, v in pw.items() if p in dec_w}
        pg = {p: v for p, v in pg.items() if p in dec_g}
        labels = wd_labels({x for x, _, why in dec_w.values() if x and not why})
        g_name, g_year = geni_names_years({x for x, _, why in dec_g.values() if x and not why})

        def finish(dec, props, side, up):
            kept, skipped, claimed = {}, [], collections.Counter()
            for p, (x, cands, why) in dec.items():
                base = [rnd, p, name.get(p, ""), year.get(p, ""), props[p][0][2],
                        ";".join(sorted({c[0] for c in props[p]}))]
                if not why and x:
                    oy = wd_year.get(x) if side == "wd" else g_year.get(x)
                    if p in year and oy is not None and abs(year[p] - oy) > 30:
                        why = f"birth years far apart ({year[p]} vs {oy})"
                if not why and x:
                    others = labels.get(x, [""]) if side == "wd" else [g_name.get(x, "")]
                    v = names_verdict(name.get(p, ""), others)
                    if v == "mismatch":
                        why = "names do not match (" + "; ".join(others[:3]) + ")"
                if why:
                    skipped.append(base + [";".join(sorted(c for c in cands if c)), why])
                    continue
                claimed[x] += 1
                if p not in up and (p in (dup_w if side == "wd" else dup_g)):
                    v = "match, FamilySearch duplicate"
                if side == "wd":
                    kept[p] = base + [x, wd_year.get(x, ""), (labels.get(x) or [""])[0], v]
                else:
                    kept[p] = base + [x, g_name.get(x, ""), g_year.get(x, ""), v]
            by_item = collections.defaultdict(list)
            for p, r in kept.items():
                by_item[r[6]].append(p)
            for p in [p for p, r in kept.items() if claimed[r[6]] > 1]:
                sibs = [o for o in by_item[kept[p][6]] if o != p]
                if p not in up and all(o not in up for o in sibs) and dup_ok(p, sibs):
                    kept[p][-1] = "match, FamilySearch duplicate"   # same parent, same given name
                    continue
                r = kept.pop(p)
                skipped.append(r[:6] + [r[6], "two FamilySearch people proposed for one " + ("item" if side == "wd" else "Geni profile")])
            return kept, skipped

        kw, sw = finish(dec_w, pw, "wd", up_w)
        kg, sg = finish(dec_g, pg, "geni", up_g)
        bad = {p for p in set(kw) & set(kg) if geni_of_q.get(kw[p][6]) and kg[p][6] not in geni_of_q[kw[p][6]]}
        for p in bad:
            for kept, skipped in ((kw, sw), (kg, sg)):
                r = kept.pop(p)
                skipped.append(r[:6] + [r[6], "the Wikidata item and the Geni profile disagree"])
        mism = sum("names do not match" in r[-1] for r in sw + sg)
        print(f"round {rnd}: Wikidata {len(pw):,} proposed, {len(kw):,} kept; Geni {len(pg):,} proposed, {len(kg):,} kept; "
              f"{len(bad)} disagree; names do not match {mism:,} "
              f"({100 * mism / max(1, mism + len(kw) + len(kg)):.1f}% of name-checked)")
        kept_wd += kw.values(); kept_g += kg.values(); skip_wd += sw; skip_g += sg
        done_wd |= set(pw); done_g |= set(pg)
        for p, r in kw.items():                 # anchors for the next round
            fs_to_q[p].add(r[6]); q_to_fs[r[6]].add(p)
            if not fs_geni.get(p):              # every Geni id of the item, so a run is the same every time
                for g in sorted(geni_of_q.get(r[6], ())):
                    fs_geni[p].add(g); geni_fs[g].add(p)
        for p, r in kg.items():
            fs_geni[p].add(r[6]); geni_fs[r[6]].add(p)
        if not kw and not kg:
            print("nothing new: stopped")
            break

    for path, rows, tail in ((OUT, kept_wd, ["wd_item", "wd_birth", "wd_label", "names"]),
                             (OUT.with_name(OUT.stem + "-skipped.tsv"), skip_wd, ["candidates", "why"]),
                             (OUT_G, kept_g, ["geni_id", "geni_name", "geni_birth", "names"]),
                             (OUT_G.with_name(OUT_G.stem + "-skipped.tsv"), skip_g, ["candidates", "why"])):
        rows.sort(key=lambda r: (r[0], r[1]))
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(head + tail)
            w.writerows(rows)
    print(f"total kept: Wikidata {len(kept_wd):,}, Geni {len(kept_g):,}")


if __name__ == "__main__":
    main()
