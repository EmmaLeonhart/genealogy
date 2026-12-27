"""FamilySearch people matched straight to Wikidata items by name, years and named relatives.

    python scripts/familysearch-wikidata-by-relatives.py PEOPLE_DIR WDPEOPLE.tsv NAME...

For exports whose people have no matched relative to walk from (the Adam descendants: ancient kings and houses).
PEOPLE_DIR/NAME.tsv come from scripts/gedcom-people-index.py; WDPEOPLE.tsv is a table of the saved Wikidata items
(id, names, birth years, death years, P22, P25, P26, P40, has P2600, has P2889). A pair is kept only when it is the
one candidate on both sides and:

  years   the names agree, a birth or death year agrees (within 2 years; 10 before the year 1000), no year disagrees
          by more than that twice over, and a parent, partner or child that both sides name agrees; or
  kin     no year can be compared, the names agree, and two relatives agree, a parent among them; and the years of the
          two families come within 40 of each other (2026-12-27: without this Kai Arsh, undated, went onto the sultan
          Kaykhusraw II), or neither family has any year.

A named father or mother that contradicts refuses the pair. Edits nothing. Prints how often the rule is right on
people whose item is already known. Writes reports/familysearch-wikidata-by-relatives.tsv, which the pipeline and the
parent step read: years with two relatives (431 of 436 known pairs right, 2026-12-27) or three relatives alone (22 of
22), and only onto an item with no FamilySearch id. The weaker ones (one relative with years 101 of 106; two relatives
without years 23 of 26) go to familysearch-wikidata-by-relatives-weak.tsv, which nothing reads.
"""
import collections
import csv
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STOP = set("de of the von van af av la le y and i ii iii iv v vi vii viii ix x xi xii nn unknown du des da di do dos das "
           "king queen prince princess duke count countess emperor empress pharaoh saint st sir lord lady ibn ben bin bat "
           "bint al el ad abu abi abd umm mac nic verch ferch ap ab fitz general dr rev".split())


@lru_cache(maxsize=None)
def words(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()
    for a, b in (("ø", "o"), ("æ", "ae"), ("ß", "ss"), ("ð", "d"), ("þ", "th"), ("ł", "l"), ("ʿ", ""), ("ʾ", ""), ("'", ""), ("’", "")):
        s = s.replace(a, b)
    return tuple(w for w in re.findall(r"[^\W\d_]+", s) if len(w) > 1 and w not in STOP)


@lru_cache(maxsize=None)
def alike(x, y):
    f = lambda w: re.sub(r"(.)\1+", r"\1", w.replace("ch", "k").replace("c", "k").replace("ph", "f").replace("th", "t")
                         .replace("w", "v").replace("z", "s").replace("j", "i").replace("y", "i"))
    a, b = f(x), f(y)
    return a == b or (min(len(a), len(b)) >= 4 and SequenceMatcher(None, a, b).ratio() >= 0.82)


def same(a, b, strict=False):
    """The first name words agree; strict: every word of the shorter name is in the longer, or two words agree."""
    wa, wb = words(a), words(b)
    if not wa or not wb or not (alike(wa[0], wb[0])):
        return False
    if not strict:
        return True
    hit = sum(any(alike(x, y) for y in wb) for x in wa)
    return hit >= 2 or hit == min(len(wa), len(wb))


def years(s):
    """'ABT 994 B.C.' -> -994; '1186' -> 1186."""
    m = re.search(r"(\d{1,4})(?:/\d\d)?\s*(B\.?\s?C\.?)?\s*$", s.strip())
    if not m or not int(m[1]):
        return None
    return -int(m[1]) if m[2] else int(m[1])


def main():
    where, wdfile, names = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
    F = {}
    for n in names:
        for line in open(where / f"{n}.tsv", encoding="utf-8"):
            c = line.rstrip("\n").split("\t")
            F[c[0]] = c
    W, by = {}, collections.defaultdict(set)
    for line in open(wdfile, encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        c[1] = [x for x in c[1].split("|") if x]
        c[2], c[3] = ([int(y) for y in c[k].split(";") if y] for k in (2, 3))
        W[c[0]] = c
        if any(c[4:8]):
            for x in c[1]:
                w = words(x)
                if w:
                    by[w[0]].add(c[0])
    firsts = collections.defaultdict(list)
    for w in by:
        firsts[w[:3]].append(w)
    known = collections.defaultdict(set)
    for line in open(ROOT / "out/wikidata/p2889-all.tsv", encoding="utf-8"):
        q, i = line.rstrip("\n").split("\t")[:2]
        known[i].add(q.replace("wd:", ""))

    def near(y, ys):
        if y is None or not ys:
            return None
        return min(abs(y - z) for z in ys) <= (2 if y >= 1000 else 10)

    split = lambda s: [x for x in s.split(";") if x]

    def kin(fids, qs):
        """True agree, False both named and none agree, None one side silent."""
        a = [F[i][1] for i in fids if i in F and words(F[i][1])]
        b = [W[q][1] for q in qs if q in W and W[q][1]]
        if not a or not b:
            return None
        return any(same(x, z) for x in a for ns in b for z in ns)

    @lru_cache(maxsize=None)
    def called(w):
        qs = list(dict.fromkeys(q for x in firsts[w[:3]] if alike(w, x) for q in by[x]))
        span = lambda k: (np.array([min(W[q][k], default=np.nan) for q in qs]), np.array([max(W[q][k], default=np.nan) for q in qs]))
        return np.array(qs, dtype=object), span(2), span(3)

    def possible(w, b, d, fam):
        """The items of that first name whose years could fit: a quick cut before any name is compared."""
        qs, (b0, b1), (d0, d1) = called(w)
        if not len(qs):
            return []
        away = lambda y, lo, hi: np.maximum(lo - y, y - hi)          # nan where the item has no year
        ok = np.ones(len(qs), bool)
        if b is None and d is None:
            own = np.fmin(b0, d0), np.fmax(b1, d1)
            ok = np.isnan(own[0]) if not fam else ~(np.fmin.reduce([away(y, *own) for y in fam]) > 100)
        else:
            far = [away(y, lo, hi) > (2 if y >= 1000 else 10) if y is not None else None for y, lo, hi in ((b, b0, b1), (d, d0, d1))]
            hit = [away(y, lo, hi) <= (2 if y >= 1000 else 10) if y is not None else np.zeros(len(qs), bool)
                   for y, lo, hi in ((b, b0, b1), (d, d0, d1))]
            if far[0] is not None:
                ok &= ~(far[0] & ~hit[1])
            if far[1] is not None:
                ok &= ~(far[1] & ~hit[0])
        return qs[ok]

    def family_years(own, rels):
        return [y for y in own + rels if y is not None]

    cand = collections.defaultdict(list)
    for i, f in F.items():
        w = words(f[1])
        if not w:
            continue
        b, d = years(f[3]), years(f[4])
        fam = family_years([b, d], [years(F[x][k]) for n in (6, 7, 8, 9) for x in split(f[n]) if x in F for k in (3, 4)])
        for q in possible(w[0], b, d, fam):
            c = W[q]
            yb, yd = near(b, c[2]), near(d, c[3])
            if yb is False and yd is not True or yd is False and yb is not True:
                continue
            rel = [kin(split(f[6]), split(c[4])), kin(split(f[7]), split(c[5])),
                   kin(split(f[8]), split(c[6])), kin(split(f[9]), split(c[7]))]
            if rel[0] is False or rel[1] is False:
                continue
            yes = [n for n, r in zip(("father", "mother", "partner", "child"), rel) if r]
            if not yes or not any(same(f[1], n, strict=True) for n in c[1]):
                continue
            if (yb or yd) and yes:
                cand[i].append((q, "years", yes))
            elif yb is None and yd is None and len(yes) >= 2 and (rel[0] or rel[1]):
                theirs = family_years(c[2] + c[3], [y for n in (4, 5, 6, 7) for x in split(c[n]) if x in W
                                                    for y in W[x][2] + W[x][3]])
                if bool(fam) == bool(theirs) and (not fam or min(abs(x - y) for x in fam for y in theirs) <= 40):
                    cand[i].append((q, "kin", yes))
    back = collections.Counter(q for v in cand.values() for q, _, _ in v)
    keep, score, wrong = [], collections.Counter(), []
    for i, v in cand.items():
        if len(v) != 1 or back[v[0][0]] != 1:
            score["more than one candidate"] += 1
            continue
        q, rule, yes = v[0]
        state = "new" if i not in known else "right" if q in known[i] else "wrong"
        score[f"{rule}, {len(yes)} relatives: {state}"] += 1
        if state == "wrong":
            wrong.append((i, F[i][1], F[i][3], q, W[q][1][:1], W[q][2], sorted(known[i])))
        if W[q][9] == "1" and state == "new":
            score["new, but the item has another FamilySearch id"] += 1
            state = "item has another id"
        keep.append([i, F[i][1], F[i][3], F[i][4], "wd:" + q, W[q][1][0] if W[q][1] else "",
                     ";".join(map(str, W[q][2])), ";".join(map(str, W[q][3])), rule, ";".join(yes), state])
    strong = [r for r in keep if r[10] == "new" and len(r[9].split(";")) >= (2 if r[8] == "years" else 3)]
    weak = [r for r in keep if r not in strong and r[10] != "right"]
    for rows, end in ((strong, ""), (weak, "-weak")):
        with open(ROOT / f"reports/familysearch-wikidata-by-relatives{end}.tsv", "w", encoding="utf-8", newline="") as f:
            o = csv.writer(f, delimiter="\t", lineterminator="\n")
            o.writerow("fs_id fs_name fs_birth fs_death wd_item wd_name wd_birth wd_death rule relatives_agreeing state".split())
            o.writerows(sorted(rows))
    print(f"{len(strong):,} strong, {len(weak):,} weak")
    for k, n in score.most_common():
        print(f"{n:>6}  {k}")
    for w in wrong[:15]:
        print("wrong:", *w)


if __name__ == "__main__":
    main()
