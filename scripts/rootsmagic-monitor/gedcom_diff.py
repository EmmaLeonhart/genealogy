"""Compare two GEDCOM snapshots of the tree by FamilySearch ID and report who was added.

Usage:
    python scripts/rootsmagic-monitor/gedcom_diff.py OLD.ged NEW.ged LABEL > REPORT.md

Copied from tomiko-tree (2026-12-18), unchanged apart from this line.

People are matched on _FSFTID (never on the file's own @I@ counter, which can shift).
For each added person the report says how they attach to people already present:
as a parent of someone old (the crawl going up), a child of someone old (going down),
or a spouse; otherwise "detached" (attached only through other new people).
"""

import re
import sys
from collections import Counter


def parse(path):
    people, fams = {}, []
    cur = None
    sub = None
    raw = open(path, "rb").read()
    # The converter writes UTF-8 (1 CHAR UTF-8). A stray bad byte must only spoil its own
    # character, so decode leniently rather than falling back to another codec.
    text = raw.decode("utf-8", errors="replace")
    if True:
        for line in text.splitlines():
            line = line.rstrip("\r\n")
            m = re.match(r"0 @(\w+)@ (INDI|FAM)", line)
            if m:
                xref, kind = m.groups()
                if kind == "INDI":
                    cur = {"x": xref, "name": "", "fs": None, "birth": "", "place": ""}
                    people[xref] = cur
                else:
                    cur = {"x": xref, "HUSB": None, "WIFE": None, "CHIL": []}
                    fams.append(cur)
                sub = None
                continue
            if line.startswith("0 "):
                cur = None
                continue
            if cur is None:
                continue
            if "fs" in cur:
                if line.startswith("1 NAME ") and not cur["name"]:
                    cur["name"] = line[7:].replace("/", "").strip()
                elif line.startswith("1 _FSFTID "):
                    cur["fs"] = line[10:].strip()
                elif line.startswith("1 EXID "):
                    cur["_exid"] = line[7:].strip()
                    sub = "EXID"
                elif (sub == "EXID" and line.startswith("2 TYPE ") and "familysearch" in line
                      and not cur["fs"]):
                    # GEDCOM 7 (e.g. order.life gaiad.ged): FamilySearch ID as an EXID
                    cur["fs"] = cur.get("_exid")
                elif line.startswith("1 "):
                    sub = line[2:6]
                elif sub in ("BIRT", "CHR ") and line.startswith("2 DATE ") and not cur["birth"]:
                    cur["birth"] = line[7:]
                elif sub in ("BIRT", "CHR ") and line.startswith("2 PLAC ") and not cur["place"]:
                    cur["place"] = line[7:]
            else:
                m = re.match(r"1 (HUSB|WIFE|CHIL) @(\w+)@", line)
                if m:
                    tag, ref = m.groups()
                    if tag == "CHIL":
                        cur["CHIL"].append(ref)
                    else:
                        cur[tag] = ref
    return people, fams


def key(p):
    return p["fs"] or "xref:" + p["x"]


def year(date):
    m = re.search(r"(\d{3,4})(?!.*\d{3,4})", date or "")
    if not m:
        return None
    y = int(m.group(1))
    return -y if "B.C." in date or "BC" in date else y


def surname(name):
    parts = name.split()
    return parts[-1] if parts else "(none)"


def country(place):
    return place.split(",")[-1].strip() if place else "(no place)"


def main(old_path, new_path, label):
    old_people, _ = parse(old_path)
    new_people, new_fams = parse(new_path)
    old_keys = {key(p) for p in old_people.values()}
    added = {x: p for x, p in new_people.items() if key(p) not in old_keys}
    removed = len(old_keys - {key(p) for p in new_people.values()})

    def is_old(x):
        return x in new_people and x not in added

    up, down, spouse = Counter(), Counter(), Counter()
    anchors_up = []
    for fam in new_fams:
        parents = [fam["HUSB"], fam["WIFE"]]
        old_kids = [c for c in fam["CHIL"] if is_old(c)]
        for par in parents:
            if par in added:
                if old_kids:
                    up[par] += 1
                    anchors_up.append((par, old_kids[0]))
                elif any(is_old(q) for q in parents if q and q != par):
                    spouse[par] += 1
        for c in fam["CHIL"]:
            if c in added and any(is_old(q) for q in parents if q):
                down[c] += 1
    attached = set(up) | set(down) | set(spouse)
    detached = len(added) - len(attached)

    print(f"# Snapshot diff: {label}\n")
    print(f"- People: {len(old_people):,} -> {len(new_people):,} "
          f"(+{len(added):,} new by FamilySearch ID, {removed:,} gone)")
    print(f"- New people attached as **parents** of existing people (crawl going up): {len(up):,}")
    print(f"- As **children** of existing people (going down/across): {len(down):,}")
    print(f"- As **spouses** of existing people: {len(spouse):,}")
    print(f"- Attached only through other new people: {detached:,}\n")

    years = [y for y in (year(p["birth"]) for p in added.values()) if y is not None]
    if years:
        cent = Counter((y // 100) * 100 for y in years)
        print(f"## Birth years of new people ({len(years):,} dated)\n")
        print(f"Range {min(years)} to {max(years)}.\n")
        for c, n in sorted(cent.items()):
            print(f"- {c}s: {n:,}")
        print()

    print("## Top surnames among new people\n")
    for s, n in Counter(surname(p["name"]) for p in added.values()).most_common(15):
        print(f"- {s}: {n:,}")
    print("\n## Top birth countries/regions among new people\n")
    for c, n in Counter(country(p["place"]) for p in added.values()).most_common(10):
        print(f"- {c}: {n:,}")

    print("\n## Sample of the frontier (new parent -> existing child)\n")
    for par, kid in anchors_up[:15]:
        P, K = new_people[par], new_people[kid]
        print(f"- {P['name']} ({P['birth'] or '?'}; {P['fs']}) -> "
              f"{K['name']} ({K['birth'] or '?'}; {K['fs']})")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(*sys.argv[1:4])
