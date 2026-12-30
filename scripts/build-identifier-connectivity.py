#!/usr/bin/env python3
"""Who carries a genealogy identifier and is NOT in the World Tree.

    python scripts/build-identifier-connectivity.py

Emma, 2026-12-21, as part of the Wikidata refresh item: *"Add a report of people with genealogy
identifiers who are not World Tree connected."*

**"World Tree" is the big connected component**, Geni's own term for it: the single component
that almost everybody in the corpus sits in. A person is *not* World Tree connected when they
carry one of our genealogy identifiers and either sit in some smaller component of the synoptic
tree, or are not in the synoptic tree at all.

Those two cases are reported separately and they mean different things:

    isolated   in our tree, but in a component that is not the big one. A real gap in the
               relationships -- somebody whose family links we hold are not enough to reach
               everyone else.
    absent     carries the identifier on Wikidata and has no record in our tree at all. Not a
               connectivity defect: nothing has exported them.

Membership is computed from `out/merged.ged` with union-find over family records, in one
streaming pass, because the file runs to ~30 million lines and will not fit in memory as a
structure. A FAM's husband, wife and children are all unioned: connectivity here is undirected
and marriage counts, exactly as "connected to the World Tree" means on Geni.

The identifier rosters are the QID-to-id correspondences the pipeline already maintains,
`out/wikidata/p2600-all.tsv` (Geni) and `out/wikidata/p2889-all.tsv` (FamilySearch). Geni ids
join the tree directly, since the Geni profile id IS the GEDCOM xref here. FamilySearch ids do
not: they reach the tree only through a QID that also carries a Geni id, which is the bridge
`bridge-familysearch-qids.py` builds, and the shortfall is reported rather than hidden.

Writes `reports/identifier-connectivity.md` and `reports/identifier-not-world-tree.tsv`.
Stdlib only.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Union:
    """Union-find over interned integer ids, with path halving."""

    def __init__(self) -> None:
        self.parent: dict[int, int] = {}
        self.size: dict[int, int] = {}

    def add(self, x: int) -> None:
        if x not in self.parent:
            self.parent[x] = x
            self.size[x] = 1

    def find(self, x: int) -> int:
        p = self.parent
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]


def xref_id(token: str) -> int | None:
    """`@I6000000001846508982@` -> 6000000001846508982. Four prefixes only, per CLAUDE.md."""
    if len(token) < 4 or token[0] != "@" or token[-1] != "@":
        return None
    body = token[1:-1]
    if not body or body[0] not in "IFNS":
        return None
    digits = body[1:]
    return int(digits) if digits.isdigit() else None


def build_components(ged: pathlib.Path) -> tuple[Union, set[int]]:
    """One streaming pass: every INDI is a node, every FAM unions its members."""
    uf = Union()
    people: set[int] = set()
    members: list[int] = []
    in_fam = False
    lines = 0

    with ged.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            lines += 1
            if lines % 5_000_000 == 0:
                print(f"  {lines:,} lines, {len(people):,} people", file=sys.stderr, flush=True)
            if not line.startswith(("0 ", "1 ")):
                continue
            parts = line.split()
            if line[0] == "0":
                if in_fam and len(members) > 1:
                    first = members[0]
                    for other in members[1:]:
                        uf.union(first, other)
                members = []
                in_fam = len(parts) > 2 and parts[2] == "FAM"
                if len(parts) > 2 and parts[2] == "INDI":
                    ident = xref_id(parts[1])
                    if ident is not None:
                        uf.add(ident)
                        people.add(ident)
            elif in_fam and len(parts) > 2 and parts[1] in ("HUSB", "WIFE", "CHIL"):
                ident = xref_id(parts[2])
                if ident is not None:
                    uf.add(ident)
                    members.append(ident)

    if in_fam and len(members) > 1:
        first = members[0]
        for other in members[1:]:
            uf.union(first, other)

    print(f"  {lines:,} lines, {len(people):,} people", file=sys.stderr, flush=True)
    return uf, people


def read_roster(path: pathlib.Path) -> list[tuple[str, str]]:
    """(qid, identifier) pairs. The files keep the `wd:` namespace; it is left on."""
    rows: list[tuple[str, str]] = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            cols = line.rstrip("\n").split("\t")
            if len(cols) >= 2 and cols[0].startswith("wd:"):
                rows.append((cols[0], cols[1]))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ged", default=str(ROOT / "out" / "merged.ged"))
    ap.add_argument("--out", default=str(ROOT / "reports"))
    args = ap.parse_args()

    ged = pathlib.Path(args.ged)
    out = pathlib.Path(args.out)
    if not ged.exists():
        sys.exit(f"no synoptic tree at {ged}")

    print(f"reading {ged}", file=sys.stderr, flush=True)
    uf, people = build_components(ged)

    roots: dict[int, int] = {}
    for person in people:
        root = uf.find(person)
        roots[root] = roots.get(root, 0) + 1
    if not roots:
        sys.exit("no people in the tree")
    big_root, big_size = max(roots.items(), key=lambda kv: kv[1])
    print(f"  big component {big_size:,} of {len(people):,}", file=sys.stderr, flush=True)

    geni = read_roster(ROOT / "out" / "wikidata" / "p2600-all.tsv")
    fs = read_roster(ROOT / "out" / "wikidata" / "p2889-all.tsv")

    gid_by_qid: dict[str, str] = {}
    for qid, gid in geni:
        gid_by_qid.setdefault(qid, gid)

    rows: list[tuple[str, str, str, str]] = []
    counts = {"geni_isolated": 0, "geni_absent": 0, "geni_connected": 0}
    for qid, gid in geni:
        ident = int(gid) if gid.isdigit() else None
        if ident is None or ident not in people:
            counts["geni_absent"] += 1
            rows.append((qid, "P2600", gid, "absent"))
        elif uf.find(ident) != big_root:
            counts["geni_isolated"] += 1
            rows.append((qid, "P2600", gid, "isolated"))
        else:
            counts["geni_connected"] += 1

    fs_counts = {"connected": 0, "isolated": 0, "absent": 0, "unbridged": 0}
    for qid, fsid in fs:
        gid = gid_by_qid.get(qid)
        if gid is None:
            fs_counts["unbridged"] += 1
            rows.append((qid, "P2889", fsid, "no-geni-id"))
            continue
        ident = int(gid) if gid.isdigit() else None
        if ident is None or ident not in people:
            fs_counts["absent"] += 1
            rows.append((qid, "P2889", fsid, "absent"))
        elif uf.find(ident) != big_root:
            fs_counts["isolated"] += 1
            rows.append((qid, "P2889", fsid, "isolated"))
        else:
            fs_counts["connected"] += 1

    out.mkdir(parents=True, exist_ok=True)
    tsv = out / "identifier-not-world-tree.tsv"
    with tsv.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("qid\tproperty\tidentifier\tverdict\n")
        for row in sorted(rows):
            fh.write("\t".join(row) + "\n")

    md = out / "identifier-connectivity.md"
    with md.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("# Identifier holders not connected to the World Tree\n\n")
        fh.write(f"Built by `scripts/{pathlib.Path(__file__).name}` from `{ged.name}`.\n\n")
        fh.write("## The synoptic tree\n\n")
        fh.write(f"- people in the tree: **{len(people):,}**\n")
        fh.write(f"- the big connected component (the World Tree): **{big_size:,}** "
                 f"({big_size / len(people):.1%})\n")
        fh.write(f"- components in all: **{len(roots):,}**\n")
        fh.write(f"- people outside the big component: **{len(people) - big_size:,}**\n\n")
        fh.write("## Geni identifiers (`P2600`)\n\n")
        fh.write(f"- holders on the roster: **{len(geni):,}**\n")
        fh.write(f"- in the World Tree: **{counts['geni_connected']:,}**\n")
        fh.write(f"- **isolated** - in our tree, outside the big component: "
                 f"**{counts['geni_isolated']:,}**\n")
        fh.write(f"- **absent** - no record in our tree at all: **{counts['geni_absent']:,}**\n\n")
        fh.write("The Geni profile id is the GEDCOM xref here, so this join is exact and never a "
                 "name match.\n\n")
        fh.write("## FamilySearch identifiers (`P2889`)\n\n")
        fh.write(f"- holders on the roster: **{len(fs):,}**\n")
        fh.write(f"- in the World Tree, through a Geni id on the same item: "
                 f"**{fs_counts['connected']:,}**\n")
        fh.write(f"- **isolated** - bridged to our tree but outside the big component: "
                 f"**{fs_counts['isolated']:,}**\n")
        fh.write(f"- **absent** - bridged by a Geni id we hold no record for: "
                 f"**{fs_counts['absent']:,}**\n")
        fh.write(f"- **no-geni-id** - the item carries no Geni id, so it cannot be joined at all: "
                 f"**{fs_counts['unbridged']:,}**\n\n")
        fh.write("A FamilySearch id cannot be joined to the tree directly: the tree is keyed on "
                 "the Geni profile id. Those holders are reported as `no-geni-id` rather than as "
                 "disconnected, because their connectivity is unknown from here, not absent.\n\n")
        fh.write(f"Per-person verdicts: `{tsv.name}`.\n")

    print(f"wrote {md} and {tsv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
