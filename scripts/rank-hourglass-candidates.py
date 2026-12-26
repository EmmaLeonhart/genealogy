"""Rank everyone in the Geni + Wikidata tree as the root of an hourglass export.

Emma, 2026-12-25: rank people by their ancestors and descendants in the synoptic tree, "which goes between across
Wikidata and [Geni]"; "for ones that have known family search IDs, we just subtract them from the numbers"; "something
like the geometric average of their descendants and ancestors".

    score = sqrt(A * D)

A and D are the person's ancestors and descendants with no FamilySearch id known to us, each counted once however many
lines lead to them. After each pick, everyone the pick would cover stops counting, so the list is not one family.

This finds people whose export would capture the Wikidata and Geni ids we lack on FamilySearch. It is not a judgment of
the exports Emma chooses herself, which are qualitative (Emma, 2026-12-25; INTENT.md, "Two kinds of export choice").

Counting is by sketch (Cohen's size estimator, about 13% error) to find each round's leaders, then exactly for those.
Links inside a loop (someone their own ancestor) are dropped, and their number is printed.

Run from the repo root: python scripts/rank-hourglass-candidates.py [picks]
Reads out/merged.ged, out/wikidata/{relations,p2889-all}.tsv, reports/familysearch-{qid-bridge,family-match,positional-walk-pairs}.tsv
(a familysearch_id ending in ? is from the positional walk: a likely match, not a checked one).
Writes reports/hourglass-candidates.tsv (the picks) and reports/hourglass-candidates-plain.tsv (top 200, no removal).
"""
import csv
import re
import sys
import time

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

T0 = time.time()
PICKS = int(sys.argv[1]) if len(sys.argv) > 1 else 25
K = 64
LAST_BIRTH = 1900  # nobody possibly living is ever listed
YEAR = re.compile(r"\b(\d{3,4})\b")


def say(*a):
    print(f"[{time.time() - T0:5.0f}s]", *a, flush=True)


names, born, died, index = [], [], [], {}


def node(key, name="", b="", d=""):
    i = index.get(key)
    if i is None:
        i = index[key] = len(names)
        names.append(name)
        born.append(b)
        died.append(d)
    return i


child, parent = [], []
cur = None
event = None
partners, children = [], []


def flush():
    for c in children:
        for p in partners:
            child.append(c)
            parent.append(p)


kind = None
for line in open("out/merged.ged", encoding="utf-8", errors="replace"):
    c = line[0]
    if c == "0":
        if kind == "FAM":
            flush()
        kind = None
        if line.endswith(" INDI\n"):
            kind, event = "INDI", None
            cur = node("g:" + line[4:line.index("@", 3)])
        elif line.endswith(" FAM\n"):
            kind, partners, children = "FAM", [], []
    elif c == "1":
        if kind == "INDI":
            tag = line[2:6]
            event = tag if tag in ("BIRT", "DEAT") else None
            if tag == "NAME" and not names[cur]:
                names[cur] = line[7:].replace("/", "").strip()
        elif kind == "FAM":
            tag = line[2:6]
            if tag in ("HUSB", "WIFE"):
                partners.append(node("g:" + line[9:line.index("@", 8)]))
            elif tag == "CHIL":
                children.append(node("g:" + line[9:line.index("@", 8)]))
    elif c == "2" and kind == "INDI" and event and line.startswith("2 DATE"):
        m = YEAR.search(line)
        if m:
            y = m.group(1) + (" BC" if re.search(r"\bB\.?C", line) else "")
            if event == "BIRT":
                born[cur] = born[cur] or y
            else:
                died[cur] = died[cur] or y
if kind == "FAM":
    flush()
geni_people = len(names)
say("Geni tree:", geni_people, "people,", len(child), "parent links")

# Wikidata: an item with a Geni id in the tree is that person; any other item with a family link is its own.
rows = list(csv.DictReader(open("out/wikidata/relations.tsv", encoding="utf-8"), delimiter="\t"))
same = []  # one item, several Geni profiles
of = {}
for r in rows:
    hits = [index["g:" + g] for g in re.findall(r"\d+", r["p2600"] or "") if "g:" + g in index]
    if hits:
        of[r["qid"]] = hits[0]
        same += [(hits[0], h) for h in hits[1:]]


def item(q):
    q = "wd:" + q.removeprefix("wd:")
    if q not in of:
        of[q] = node(q)
    return of[q]


QID = re.compile(r"(?:wd:)?Q\d+")
before = len(child)
for r in rows:
    if not (r["p22"] or r["p25"] or r["p40"]):
        continue
    me = item(r["qid"])
    for p in QID.findall((r["p22"] or "") + " " + (r["p25"] or "")):
        child.append(me)
        parent.append(item(p))
    for k in QID.findall(r["p40"] or ""):
        child.append(item(k))
        parent.append(me)
N = len(names)
say("with Wikidata:", N, "people;", len(child) - before, "Wikidata parent links;", len(same), "extra Geni profiles joined")

if same:
    a = np.array(same)
    _, comp = connected_components(coo_matrix((np.ones(len(a)), (a[:, 0], a[:, 1])), shape=(N, N)), directed=False)
    first = np.full(comp.max() + 1, N)
    np.minimum.at(first, comp, np.arange(N))
    canon = first[comp]
else:
    canon = np.arange(N)
child, parent = canon[np.array(child)], canon[np.array(parent)]
e = np.unique(np.stack([child, parent], 1), axis=0)
_, scc = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(N, N)), connection="strong")
loop = scc[e[:, 0]] == scc[e[:, 1]]
say("links inside loops, dropped:", int(loop.sum()))
e = e[~loop]
child, parent = e[:, 0], e[:, 1]

# who already has a FamilySearch id
fs = {}


def known(i, f):
    fs.setdefault(int(canon[i]), f)


for r in csv.DictReader(open("reports/familysearch-qid-bridge.tsv", encoding="utf-8"), delimiter="\t"):
    if r["qid"] and r["qid"] in of:
        known(of[r["qid"]], r["fs_id"])
    if r["geni_id"] and "g:" + r["geni_id"] in index:
        known(index["g:" + r["geni_id"]], r["fs_id"])
for line in open("out/wikidata/p2889-all.tsv", encoding="utf-8"):
    q, f = line.rstrip("\n").split("\t")[:2]
    if q in of:
        known(of[q], f)
for r in csv.DictReader(open("reports/familysearch-family-match.tsv", encoding="utf-8"), delimiter="\t"):
    if r["verdict"] == "accept" and r["qid"] in of:
        known(of[r["qid"]], r["fs_id"])
# The positional walk is too weak to assert an identity on Wikidata, but good enough to say "probably had already".
for r in csv.DictReader(open("reports/familysearch-positional-walk-pairs.tsv", encoding="utf-8"), delimiter="\t"):
    if "g:" + r["geni_id"] in index:
        known(index["g:" + r["geni_id"]], r["fs_id"] + "?")
qid_of = {}
for q, i in of.items():
    qid_of.setdefault(int(canon[i]), q)
key_of = {i: k for k, i in reversed(index.items())}
say("people with a FamilySearch id:", len(fs), "of", len(np.unique(canon)))


def plan(src, dst):
    """Order the links so that everything a person draws on is finished before they are: [(targets, starts, sources)]."""
    level = np.zeros(N, np.int32)
    indeg = np.bincount(dst, minlength=N)
    order = np.argsort(src, kind="stable")
    s, d = src[order], dst[order]
    ptr = np.searchsorted(s, np.arange(N + 1))
    front = np.flatnonzero(indeg == 0)
    lev = 0
    while len(front):
        level[front] = lev
        n = ptr[front + 1] - ptr[front]
        idx = np.repeat(ptr[front] - np.concatenate(([0], np.cumsum(n)[:-1])), n) + np.arange(n.sum())
        t = d[idx]
        np.subtract.at(indeg, t, 1)
        t = np.unique(t)
        front = t[indeg[t] == 0]
        lev += 1
    o = np.lexsort((dst, level[dst]))
    s, d = src[o], dst[o]
    cuts = np.flatnonzero(np.diff(level[d])) + 1
    steps = []
    for ss, dd in zip(np.split(s, cuts), np.split(d, cuts)):
        st = np.concatenate(([0], np.flatnonzero(np.diff(dd)) + 1))
        steps.append((dd[st], st, ss))
    return steps


UP = plan(parent, child)  # a child draws on its parents: ancestors
DOWN = plan(child, parent)  # a parent draws on its children: descendants
say("generations deep:", len(UP))
rng = np.random.default_rng(20261225)


def sketch(steps, counts):
    """Estimated number of `counts` people reached, for everyone (not counting themselves)."""
    total = np.zeros(N)
    for _ in range(K // 16):
        own = rng.exponential(size=(N, 16)).astype(np.float32)
        own[~counts] = np.inf
        reach = np.full((N, 16), np.inf, np.float32)
        for t, st, s in steps:
            reach[t] = np.minimum.reduceat(np.minimum(own[s], reach[s]), st, axis=0)
        total += reach.sum(1)
    return np.where(np.isfinite(total), (K - 1) / np.maximum(total, 1e-12), 0)


def reached(steps, back, roots):
    """Exactly who each root reaches: a bool array (roots, N). `back` are the steps in the other direction."""
    out = np.zeros((len(roots), N), bool)
    for lo in range(0, len(roots), 64):
        part = roots[lo:lo + 64]
        mask = np.zeros(N, np.uint64)
        mask[part] = np.uint64(1) << np.arange(len(part), dtype=np.uint64)
        for t, st, s in back:
            mask[t] |= np.bitwise_or.reduceat(mask[s], st)
        for j, r in enumerate(part):
            out[lo + j] = (mask >> np.uint64(j)) & np.uint64(1)
            out[lo + j, r] = False
    return out


def year(s):
    return None if not s else -int(s[:-3]) if s.endswith("BC") else int(s)


missing = np.ones(N, bool)
missing[canon != np.arange(N)] = False
missing[list(fs)] = False
allowed = canon == np.arange(N)
for i in range(N):
    if allowed[i]:
        y, d = year(born[i]), year(died[i])
        if (y is not None and y > LAST_BIRTH) or (y is None and d is not None and d > LAST_BIRTH + 40):
            allowed[i] = False
everyone = canon == np.arange(N)


def row(i, anc, desc, total_a, total_d):
    a, d = int(anc), int(desc)
    k = key_of[i]
    return [round((a * d) ** 0.5), a, d, int(total_a), int(total_d), names[i], born[i], died[i],
            qid_of.get(i, ""), k[2:] if k.startswith("g:") else "", fs.get(i, "")]


HEAD = ["score", "ancestors_new", "descendants_new", "ancestors_all", "descendants_all", "name", "born", "died", "qid",
        "geni_id", "familysearch_id"]


def leaders(left, n):
    score = np.sqrt(sketch(UP, left) * sketch(DOWN, left))
    score[~allowed] = 0
    return np.argsort(-score)[:n]


top = leaders(missing, 320)
rows_out = []
for lo in range(0, len(top), 64):
    part = top[lo:lo + 64]
    up, down = reached(UP, DOWN, part), reached(DOWN, UP, part)
    for j, i in enumerate(part):
        rows_out.append(row(int(i), (up[j] & missing).sum(), (down[j] & missing).sum(), up[j].sum(), down[j].sum()))
rows_out.sort(key=lambda r: -r[0])
with open("reports/hourglass-candidates-plain.tsv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(HEAD)
    w.writerows(rows_out[:200])
say("plain ranking written; top:", rows_out[0][:6])

left = missing.copy()
picks = []
for n in range(PICKS):
    part = leaders(left, 64)
    up, down = reached(UP, DOWN, part), reached(DOWN, UP, part)
    a, d = (up & left).sum(1), (down & left).sum(1)
    j = int(np.argmax(np.sqrt(a.astype(float) * d)))
    i = int(part[j])
    r = row(i, a[j], d[j], up[j].sum(), down[j].sum())
    picks.append([n + 1] + r)
    left &= ~(up[j] | down[j])
    left[i] = False
    say(n + 1, r[:9], r[10])
    with open("reports/hourglass-candidates.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["pick"] + HEAD)
        w.writerows(picks)
say("done")
