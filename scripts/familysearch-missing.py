"""Every person we touched on Wikidata who has no FamilySearch id, and why.

    python scripts/familysearch-missing.py      ->  reports/familysearch-missing.tsv

Reads only local files: the relations table, P2889 (live and in our batches), the exports in
gedcom/familysearch, and what was read and held in familysearch-family-match.tsv.
"""
import collections, csv, glob, gzip, json, os, pickle, re, sys

sys.stdout.reconfigure(encoding="utf-8")
BATCHES = ("reports/wikidata-corrections.txt", "reports/p2889-identifications.qs", "reports/p2889-one-parent.qs")
MERGED = "reports/familysearch-merged-items.tsv"  # written by familysearch-merged-items.py
merged = dict(l.rstrip("\n").split("\t") for l in open(MERGED, encoding="utf-8").readlines()[1:]) if os.path.exists(MERGED) else {}


def bare(x):
    """The number without its wd:, and a merged item as the item it was merged into."""
    x = x[3:] if x.startswith("wd:") else x
    while "wd:" + x in merged:
        x = merged["wd:" + x][3:]
    return x



touched = {bare(q) for q in json.load(open(sys.argv[1], encoding="utf-8"))["touched"]}
# Pages already read, when a list of them is given: a relative whose page is still unread is named first.
read = set(open(sys.argv[2]).read().split()) if len(sys.argv) > 2 else set()
near = collections.defaultdict(set)
role = collections.defaultdict(set)  # (somebody, relative) -> what the relative is to them
KIND = {1: "parent", 2: "parent", 3: "child", 4: "partner", 5: "sibling"}
BACK = {"parent": "child", "child": "parent", "partner": "partner", "sibling": "sibling"}
live = {x: bare(x) for x in merged}
for line in open("out/wikidata/relations.tsv", encoding="utf-8"):
    row = line.rstrip("\n").split("\t")
    if row[0].startswith("wd:Q"):
        me = live.get(row[0]) or row[0][3:]
        for n, cell in enumerate(row[1:6], 1):
            for x in filter(None, cell.split(";")):
                x = live.get(x) or x.removeprefix("wd:")
                if x in touched:  # roles are only asked about people we edited
                    role[me, x].add(KIND[n])
                if me in touched:
                    role[x, me].add(BACK[KIND[n]])
                near[me].add(x); near[x].add(me)
fsid = {}
for line in open("out/wikidata/p2889-all.tsv", encoding="utf-8"):
    row = line.rstrip("\n").split("\t")
    if row[0].startswith("wd:Q"):
        fsid.setdefault(bare(row[0]), row[1])
for path in BATCHES:
    for line in open(path, encoding="utf-8"):
        m = re.match(r'(?:wd:)?(Q\d+)\tP2889\t"([^"]+)"', line)
        if m:
            fsid[bare(m[1])] = m[2]
exported, shown = set(), collections.defaultdict(set)  # shown: which kinds of relative the exports give somebody


def read_export(path):
    """One export: its FamilySearch ids, and which kinds of relative it gives each."""
    ids, families, found = {}, [], collections.defaultdict(set)
    for block in re.split(r"\r?\n(?=0 @)", open(path, encoding="utf-8-sig", errors="replace").read()):
        m = re.match(r"0 @([^@]+)@ (INDI|FAM)", block)
        if m and m[2] == "INDI":
            x = re.search(r"_FSFTID (\S+)", block)
            if x:
                ids[m[1]] = x[1]
        elif m:
            families.append(block)
    for block in families:
        pair = [ids[x] for x in re.findall(r"1 (?:HUSB|WIFE) @([^@]+)", block) if x in ids]
        kids = [ids[x] for x in re.findall(r"1 CHIL @([^@]+)", block) if x in ids]
        for x in pair:
            found[x] |= {"child"} if kids else set()
            found[x] |= {"partner"} if len(pair) > 1 else set()
        for x in kids:
            found[x] |= ({"parent"} if pair else set()) | ({"sibling"} if len(kids) > 1 else set())
    return set(ids.values()), dict(found)


# Reading the exports takes minutes and they rarely change: each is read again only when its size or date does.
CACHE = "out/familysearch-exports-cache.pickle"
try:
    old = pickle.load(open(CACHE, "rb"))
except (OSError, EOFError, pickle.UnpicklingError):
    old = {}
cache = {}
for path in glob.glob("gedcom/familysearch/*.ged"):
    stat = os.stat(path)
    key = (path, stat.st_size, stat.st_mtime_ns)
    cache[key] = old.get(key) or read_export(path)
    exported |= cache[key][0]
    for x, kinds in cache[key][1].items():
        shown[x] |= kinds
if cache.keys() != old.keys():
    pickle.dump(cache, open(CACHE, "wb"))
held, name = collections.defaultdict(list), {}
for line in open("reports/familysearch-family-match.tsv", encoding="utf-8"):
    row = line.rstrip("\n").split("\t")
    if len(row) > 8:
        name[bare(row[3])] = row[4]
        if row[0] == "accept":
            fsid.setdefault(bare(row[3]), row[8])  # people we never edited are not in a batch, but are stepping stones
        if row[0] == "hold":
            held[bare(row[3])].append(f"{row[8]}: {row[1]}")

steps, source, queue = {q: 0 for q in fsid}, {q: q for q in fsid}, collections.deque(fsid)
while queue:
    q = queue.popleft()
    for x in sorted(near.get(q, ())):
        if x not in steps:
            steps[x], source[x] = steps[q] + 1, source[q]
            queue.append(x)

rows = []
for q in sorted(touched - set(fsid), key=lambda q: int(q[1:])):
    s = source.get(q)
    if q in held:
        why = "a FamilySearch person was read and held"
    elif not near.get(q):
        why = "no parent, partner or child on Wikidata"
    elif s is None:
        why = "nobody in the whole family has a FamilySearch id"
    elif steps[q] == 1:
        doors = sorted((x for x in near[q] if x in fsid), key=lambda x: (fsid[x] in read, x))
        s = next((x for x in doors if role[x, q] & shown[fsid[x]]), None)
        why = "FamilySearch gives that relative a family, and nobody in it fits"
        if s is None:
            s = next((x for x in doors if fsid[x] in exported), doors[0])
            kind = "/".join(sorted(role[s, q]))
            why = (f"our exports show no {kind} for the relative with an id" if fsid[s] in exported
                   else "a relative has an id, but is not in our exports")
    else:
        why = "two or more steps from the nearest person with an id"
    rows.append(["wd:" + q, name.get(q, ""), why, steps.get(q, ""), "wd:" + s if s else "", fsid.get(s, "") if s else "",
                 ("yes" if fsid[s] in exported else "no") if s else "", " | ".join(held.get(q, []))])
with open("reports/familysearch-missing.tsv", "w", encoding="utf-8", newline="\n") as out:
    out.write("item\tname\twhy\tsteps\tnearest with an id\tits FamilySearch id\tin our exports\theld\n")
    out.writelines("\t".join(map(str, r)) + "\n" for r in rows)
print("touched", len(touched), "with an id", len(touched & set(fsid)), "without", len(rows))
for why, n in collections.Counter(r[2] for r in rows).most_common():
    print(n, why, "| e.g.", next(r[0] for r in rows if r[2] == why))
far = [r for r in rows if r[2].startswith("two")]
print("far: nearest in our exports", sum(r[6] == "yes" for r in far), "not", sum(r[6] == "no" for r in far))
# Whose FamilySearch page would open up the most: missing people whose nearest person with an id this is.
behind, first = collections.Counter(), collections.Counter()
for r in rows:
    if r[4]:
        behind[bare(r[4])] += 1
        first[bare(r[4])] += "exports show no" in r[2] or "not in our exports" in r[2]
print("relatives whose page is worth reading:", sum(1 for s in first if first[s]))
for s, n in sorted(((s, n) for s, n in behind.items() if first[s]), key=lambda t: -t[1])[:25]:
    print(n, "behind", first[s], "next to", "wd:" + s, name.get(s, ""), fsid[s], sorted(shown[fsid[s]]))
