"""FamilySearch people matched to profiles in the saved Geni tree by their own dates, name and relatives.

    python scripts/familysearch-geni-by-dates.py INDEX_DIR NAME...

For people the parent and child steps (familysearch-parent-step.py) cannot reach because none of their
relatives is matched yet. INDEX_DIR holds geni.tsv and NAME.tsv, made from the GEDCOMs by
scripts/gedcom-people-index.py. A pair is kept only when it is the one candidate on both sides and:

  A  the full birth date and the full death date are the same, and the given name matches; or
  B  the full birth date (or the full death date) is the same, the given name matches, and so does the
     given name of at least one parent or partner that both sides name, with no named parent contradicting;
     and a second relative agrees, or another part of the name, or both sides give birth and death years
     (2026-12-27: without this, Hedvig Helena Hastfer went onto Hedvig Vilhelmina Oxenstierna, who died the same day).

  C  no full date is shared: the same birth year, given name, father's and mother's given names, and either both
     death years within one or another part of the name that is not a patronymic.

A death or birth date that disagrees by more than a year refuses the pair. Nothing is edited anywhere.
Writes reports/familysearch-geni-by-dates.tsv, and -two-profiles.tsv for a person already joined to another Geni
profile (read 2026-12-27: nearly always the same person twice on Geni); those are left out of the first file. Pairs already known through Wikidata (P2889 with P2600)
or the parent step are used to measure how often the rule is right.
"""
from __future__ import annotations

import collections
import csv
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "familysearch-geni-by-dates.tsv"
TWICE = ROOT / "reports" / "familysearch-geni-by-dates-two-profiles.tsv"
FULL = re.compile(r"^(\d{1,2}) ([A-Z]{3}) (\d{4})$")
PATRONYMIC = re.compile(r"(dotter|datter|dottir|dtr|son|sson|sen)$")
STOP = set("de of the von van af av la le y and i ii iii iv v nn unknown fru herr".split())


@lru_cache(maxsize=None)
def words(s: str) -> tuple[str, ...]:
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()
    s = s.replace("ø", "o").replace("æ", "ae").replace("ß", "ss").replace("ð", "d").replace("þ", "th")
    return tuple(w for w in re.findall(r"[a-z]+", s) if len(w) > 1 and w not in STOP)


@lru_cache(maxsize=None)
def alike(x: str, y: str) -> bool:
    """Two spellings of one given name: Christina/Kristina/Stina, Per/Pehr/Peder, Carl/Karl."""
    f = lambda w: re.sub(r"(.)\1+", r"\1", w.replace("ch", "k").replace("c", "k").replace("ph", "f").replace("th", "t")
                         .replace("w", "v").replace("z", "s").replace("hr", "r").replace("hn", "n"))
    a, b = f(x), f(y)
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.8


def given(a: str, b: str) -> bool:
    """The first given name of one side is among the first three name words of the other."""
    wa, wb = words(a), words(b)
    return bool(wa and wb) and (any(alike(wa[0], w) for w in wb[:3]) or any(alike(wb[0], w) for w in wa[:3]))


def full(d: str) -> str:
    return d.upper() if FULL.match(d.upper()) else ""


def year(d: str) -> int | None:
    m = re.search(r"\b(\d{4})\b", d)
    return int(m.group(1)) if m else None


def load(path: Path):
    P = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            c = line.rstrip("\n").split("\t")
            P[c[0]] = (c[1], c[2], c[3], c[4], c[5], *[tuple(x for x in v.split(";") if x) for v in c[6:10]])
    return P


def relatives(P, p):
    """(role, agreeing?) helper: names of father, mother and partners."""
    return ([P[x][0] for x in p[5] if x in P], [P[x][0] for x in p[6] if x in P], [P[x][0] for x in p[7] if x in P])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    d = Path(sys.argv[1])
    G = {k: v for k, v in load(d / "geni.tsv").items() if k.isdigit()}
    F = {}
    for n in sys.argv[2:]:
        for k, v in load(d / f"{n}.tsv").items():
            F.setdefault(k, v)
    by_b, by_d = collections.defaultdict(list), collections.defaultdict(list)
    for g, p in G.items():
        if full(p[2]): by_b[full(p[2])].append(g)
        if full(p[3]): by_d[full(p[3])].append(g)

    def verdict(p, q):
        """A, B or '' for FamilySearch person p and Geni profile q, which share a full date."""
        if p[1] and q[1] and p[1] != q[1] or not given(p[0], q[0]):
            return "", ()
        b, e = full(p[2]) and full(p[2]) == full(q[2]), full(p[3]) and full(p[3]) == full(q[3])
        for i in (2, 3):
            x, y = year(p[i]), year(q[i])
            if x and y and abs(x - y) > 1:
                return "", ()
        ra, rb = relatives(F, p), relatives(G, q)
        yes = [r for r, x, y in zip(("father", "mother", "partner"), ra, rb) if any(given(m, n) for m in x for n in y)]
        no = [r for r, x, y in zip(("father", "mother"), ra, rb) if any(map(words, x)) and any(map(words, y)) and r not in yes]
        if b and e and len(no) < 2:
            return "A", tuple(yes)
        both_years = all(year(p[i]) and year(q[i]) for i in (2, 3))
        other = any(alike(x, y) for x in words(p[0])[1:] for y in words(q[0])[1:])
        if (b or e) and yes and not no and (len(yes) > 1 or other or both_years):
            return "B", tuple(yes)
        return "", ()

    cand, back = {}, collections.defaultdict(set)
    for k, p in F.items():
        gs = set(by_b.get(full(p[2]), ()) if full(p[2]) else ()) | set(by_d.get(full(p[3]), ()) if full(p[3]) else ())
        hits = [(g, *verdict(p, G[g])) for g in gs]
        hits = [h for h in hits if h[1]]
        if hits:
            cand[k] = hits
            for h in hits:
                back[h[0]].add(k)
    kept = {k: h[0] for k, h in cand.items() if len(h) == 1 and len(back[h[0][0]]) == 1}
    # C: no shared full date. Same given name, birth year and both parents' given names (each spelled alike after
    # folding), death years within one where both sides give them, and one candidate on both sides.
    def fold(w):
        return re.sub(r"(.)\1+", r"\1", w.replace("ch", "k").replace("c", "k").replace("ph", "f").replace("th", "t")
                      .replace("w", "v").replace("z", "s").replace("hr", "r").replace("hn", "n").replace("x", "ks"))

    def key(P, p):
        y, fa, mo = year(p[2]), [P[x][0] for x in p[5] if x in P], [P[x][0] for x in p[6] if x in P]
        if not y or len(fa) != 1 or len(mo) != 1 or not (words(p[0]) and words(fa[0]) and words(mo[0])):
            return None
        return y, p[1], fold(words(p[0])[0]), fold(words(fa[0])[0]), fold(words(mo[0])[0])
    by_key = collections.defaultdict(list)
    for g, p in G.items():
        if key(G, p): by_key[key(G, p)].append(g)
    ck, cg = {}, collections.defaultdict(set)
    taken = {h[0] for h in kept.values()}
    for k, p in F.items():
        if k in cand or not key(F, p):
            continue
        hits = []
        for g in by_key.get(key(F, p), ()):
            q = G[g]
            if any(full(p[i]) and full(q[i]) and full(p[i]) != full(q[i]) for i in (2, 3)):
                continue
            dp, dq = year(p[3]), year(q[3])
            if dp and dq and abs(dp - dq) > 1:
                continue
            own = lambda s: [w for w in words(s)[1:] if not PATRONYMIC.search(w)]      # the father's name is counted already
            strong = bool(dp and dq) or any(alike(x, y) for x in own(p[0]) for y in own(q[0]))
            if strong:
                hits.append((g, "C", ("father", "mother")))
        if hits:
            ck[k] = hits
            for h in hits: cg[h[0]].add(k)
    kept.update({k: h[0] for k, h in ck.items() if len(h) == 1 and len(cg[h[0][0]]) == 1 and h[0][0] not in taken})
    # how right is it: pairs known another way
    W = ROOT / "out" / "wikidata"
    gq, fq = collections.defaultdict(set), collections.defaultdict(set)
    for name, dd in (("p2600-all.tsv", gq), ("p2889-all.tsv", fq)):
        with open(W / name, encoding="utf-8") as f:
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) > 1: dd[c[0]].add(c[1])
    known = collections.defaultdict(set)
    for q in fq:
        for x in fq[q]: known[x] |= gq.get(q, set())
    step = {}
    with open(ROOT / "reports" / "familysearch-parent-step-geni.tsv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"): step[r["fs_id"]] = r["geni_id"]
    T = collections.Counter(); bad = []
    for k, (g, v, yes) in kept.items():
        src = "Wikidata" if known.get(k) else "parent step" if k in step else ""
        if src:
            ok = g in known[k] if src == "Wikidata" else g == step[k]
            T[(src, v, ok)] += 1
            if not ok: bad.append((src, v, k, F[k][0], F[k][2], F[k][3], g, G[g][0], G[g][2], G[g][3], ";".join(sorted(known[k])) or step.get(k)))
        else:
            T[("new", v, "")] += 1
    with open(TWICE, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow("joined_by rule fs_id fs_name fs_birth fs_death geni_id geni_name geni_birth geni_death other_geni_id".split())
        w.writerows(sorted(bad, key=lambda b: b[2]))
    for b in bad: kept.pop(b[2])
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow("fs_id fs_name fs_birth fs_death geni_id geni_name geni_birth geni_death rule relatives_agreeing known".split())
        for k, (g, v, yes) in sorted(kept.items()):
            w.writerow([k, F[k][0], F[k][2], F[k][3], g, G[g][0], G[g][2], G[g][3], v, ";".join(yes),
                        "wikidata" if known.get(k) else "parent step" if k in step else ""])
    print(f"{len(F):,} FamilySearch people, {len(cand):,} with a candidate, {len(kept):,} kept, "
          f"{sum(len(h) > 1 for h in cand.values()):,} with several candidates")
    for t, n in sorted(T.items(), key=str): print(n, *t)
    print("disagreements", len(bad))
    for b in bad[:5]: print(" | ".join(map(str, b)))


if __name__ == "__main__":
    main()
