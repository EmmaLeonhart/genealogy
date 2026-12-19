"""Neighborhoods of a descendants export, and how they connect.

    python scripts/rootsmagic-monitor/neighborhoods.py GED [LABEL] > reports/adam-export/neighborhoods/<LABEL>.md

Emma, 2026-12-18, of the Adam export: "I want to know the different neighborhoods and where they go
... through different individuals", every 4 hours while the export runs.

A gateway is a person with at least MIN of the export's people below them whose descendants do not
mostly run through one child (no child holds more than SPLIT of them), so a long single line is not
counted again at every generation. Each descendant belongs to the most specific gateway above them
(the one with the fewest descendants). A person whose two parents sit in different neighborhoods,
or a marriage between two neighborhoods, is a link between them. People who married in (no parents
in the export) are counted with their spouse's neighborhood.
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict, deque

GED = sys.argv[1]
LABEL = sys.argv[2] if len(sys.argv) > 2 else ""
SPLIT = 0.8

name, born, famc, fams = {}, {}, defaultdict(list), defaultdict(list)
husb, wife, chil = {}, {}, defaultdict(list)
cur, kind, ev = None, None, None
for line in open(GED, encoding="utf-8", errors="replace"):
    line = line.rstrip("\n")
    m = re.match(r"0 (@[^@]+@) (INDI|FAM)", line)
    if m:
        cur, kind, ev = m.group(1), m.group(2), None
        if kind == "INDI":
            name.setdefault(cur, "?")
        continue
    if line.startswith("0 "):
        cur = kind = None
        continue
    if kind == "INDI":
        if line.startswith("1 "):
            ev = line[2:6]
        if line.startswith("1 NAME ") and name.get(cur) == "?":
            name[cur] = re.sub(r"\s+", " ", line[7:].replace("/", " ")).strip() or "?"
        elif line.startswith("1 FAMC "):
            famc[cur].append(line[7:].strip())
        elif line.startswith("1 FAMS "):
            fams[cur].append(line[7:].strip())
        elif ev == "BIRT" and line.startswith("2 DATE ") and cur not in born:
            y = re.search(r"(-?\d{1,4})(?!.*\d)", line[7:])
            if y:
                born[cur] = int(y.group(1)) * (-1 if re.search(r"B\.?\s?C", line.upper()) else 1)
    elif kind == "FAM":
        if line.startswith("1 HUSB "):
            husb[cur] = line[7:].strip()
        elif line.startswith("1 WIFE "):
            wife[cur] = line[7:].strip()
        elif line.startswith("1 CHIL "):
            chil[cur].append(line[7:].strip())

people = set(name)
parents = {p: [x for f in famc[p] for x in (husb.get(f), wife.get(f)) if x in people] for p in people}
kids = {p: [c for f in fams[p] for c in chil[f] if c in people] for p in people}
spouses = {p: [x for f in fams[p] for x in (husb.get(f), wife.get(f)) if x in people and x != p] for p in people}

# descendant sets, children before parents
order, seen = [], set()
for p in people:
    stack = [(p, False)]
    while stack:
        x, done = stack.pop()
        if done:
            order.append(x)
            continue
        if x in seen:
            continue
        seen.add(x)
        stack.append((x, True))
        stack.extend((c, False) for c in kids[x] if c not in seen)
desc, loops = {}, []
for x in order:
    s = set()
    for c in kids[x]:
        s.add(c)
        if c in desc:
            s |= desc[c]
        else:
            loops.append((x, c))
    desc[x] = s

root = max((p for p in people if not parents[p]), key=lambda p: len(desc[p]))
total = len(desc[root]) + 1
MIN = max(30, total // 120)

# Emma, 2026-12-18: the neighborhoods that matter start below Noah ("the ones that actually
# correspond to sort of more real tree stuff"), not at Noah's sons' wives. Depth from the root;
# a gateway must sit below the deepest Noah in the file.
depth, q = {root: 0}, deque([root])
while q:
    x = q.popleft()
    for c in kids[x]:
        if c not in depth:
            depth[c] = depth[x] + 1
            q.append(c)
noahs = [p for p in people if re.match(r"noah\b", name[p].strip().lower()) and p in depth]
FLOOR = min((depth[p] for p in noahs), default=0)  # the patriarch, not a later namesake
gateways = [p for p in people if len(desc[p]) >= MIN
            and depth.get(p, 0) > FLOOR
            and all(len(desc[c]) <= SPLIT * len(desc[p]) for c in kids[p])]
gw_desc = {g: desc[g] | {g} for g in gateways}

# shortest line from the root to each gateway
prev, q = {root: None}, deque([root])
while q:
    x = q.popleft()
    for c in kids[x]:
        if c not in prev:
            prev[c] = x
            q.append(c)
rank = {g: (len(desc[g]), g not in prev, name[g]) for g in gateways}

home = {}
for p in people:
    best = None
    for g in gateways:
        if p in gw_desc[g] and (best is None or rank[g] < rank[best]):
            best = g
    home[p] = best
married_in = [p for p in people if not parents[p] and p != root]
for p in married_in:
    hs = [home[s] for s in spouses[p] if home.get(s)]
    home[p] = Counter(hs).most_common(1)[0][0] if hs else None

def line_to(g):
    path, x = [], g
    while x is not None:
        path.append(x)
        x = prev.get(x)
    return path[::-1]

def nm(p):
    y = born.get(p)
    return f"{name[p]}" + (f" (b. {y})" if y is not None else "")

members = defaultdict(list)
for p in people:
    members[home[p]].append(p)

links = Counter()
for p in people:
    hs = {home[x] for x in parents[p] if home.get(x)}
    if len(hs) == 2:
        links[tuple(sorted(hs, key=lambda g: name[g]))] += 1
for f in husb:
    h, w = husb.get(f), wife.get(f)
    if h and w and home.get(h) and home.get(w) and home[h] != home[w] and parents[h] and parents[w]:
        links[tuple(sorted((home[h], home[w]), key=lambda g: name[g]))] += 1

gws = sorted(gateways, key=lambda g: -len(members[g]))
print(f"# Neighborhoods of the Adam export{(' — ' + LABEL) if LABEL else ''}\n")
print(f"{len(people):,} people; root {nm(root)}; {len(married_in):,} married in. "
      f"A gateway has at least {MIN} descendants here, not mostly through one child; "
      f"{len(gateways)} gateways, all below Noah (depth {FLOOR}), since the lines above him are the biblical trunk. Years are as FamilySearch wrote them: a year without B.C. is read as A.D., "
      f"so a biblical person shown born in 1999 is a date written without its era. "
      f"Generated by `scripts/rootsmagic-monitor/neighborhoods.py`.\n")
print("## The neighborhoods\n")
print("| neighborhood (gateway) | people | births | line from the root |")
print("|---|---:|---|---|")
small = [g for g in gws if len(members[g]) < 20]
for g in [g for g in gws if len(members[g]) >= 20]:
    ys = sorted(born[p] for p in members[g] if p in born)
    span = f"{ys[0]} to {ys[-1]}, median {ys[len(ys)//2]}" if ys else "-"
    path = line_to(g)
    marks = [p for p in path[1:-1] if p in gw_desc]
    via = " > ".join(name[p] for p in marks[-3:])
    gen = len(path) - 1
    where = (f"{gen} generations" + (f", via {via}" if via else "")) if g in prev else "no parents in the export (married in, or a second record)"
    print(f"| {nm(g)} | {len(members[g]):,} | {span} | {where} |")
if small:
    print(f"| {len(small)} smaller ones (under 20 people each) | {sum(len(members[g]) for g in small):,} | | |")
if members[None]:
    print(f"| (outside every gateway) | {len(members[None]):,} | | |")
print("\n## How they connect\n")
print("Children with parents in two neighborhoods, plus marriages between two neighborhoods (spouses who both "
      "descend from the root).\n")
if links:
    print("| neighborhood | neighborhood | links |")
    print("|---|---|---:|")
    for (a, b), n in links.most_common(25):
        print(f"| {name[a]} | {name[b]} | {n} |")
else:
    print("No links between neighborhoods: every branch so far stands apart.")
if loops:
    print("\n## Loops in the data\n")
    print("Someone recorded as their own ancestor (FamilySearch's data, as exported):\n")
    for a, b in loops:
        print(f"- {nm(a)} has as a child {nm(b)}, who is already above them")
print("\n## The newest edge\n")
for g in gws[:8]:
    ys = [p for p in members[g] if p in born]
    if ys:
        late = max(ys, key=lambda p: born[p])
        print(f"- {name[g]}: latest birth {nm(late)}")
