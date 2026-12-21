#!/usr/bin/env python3
"""How much of an export is entity-resolution material against what we already hold.

Emma, 2026-12-21, on why the Adam descendants export is worth running at all: *"the main benefit
in my eyes of getting this particular family search lineage from Adam is that it basically gives
us pretty much the widest amount of possible descendants in a thing like this for us to do our
entity resolution on."*

So overlap with what we hold is the YIELD, not a warning. A person in the export who already has
a Wikidata item is a resolved pair; one whose item also carries a Geni id joins the FamilySearch
side to the synoptic tree, which is the join the whole campaign is built on.

    python scripts/rootsmagic-monitor/resolution-surface.py GEDCOM [--tsv OUT]

Reads `out/wikidata/p2889-all.tsv` (FamilySearch id -> QID) and `p2600-all.tsv` (QID -> Geni id),
the same rosters `tree.yml` refreshes and `bridge-familysearch-qids.py` joins through. Reports
four bands and writes the resolved pairs. Reads only; changes nothing.
"""

from __future__ import annotations

import argparse
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gedcom_diff import parse, year  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def roster(path: str, key_second: bool) -> dict[str, str]:
    out: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2:
                continue
            a, b = parts[0], parts[1]
            out[b if key_second else a] = a if key_second else b
    return out


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("gedcom")
    ap.add_argument("--tsv")
    args = ap.parse_args()

    # fs id -> QID, and QID -> geni id. Namespaces stay on (CLAUDE.md: every Q carries its own).
    fs_to_qid = roster(os.path.join(ROOT, "out", "wikidata", "p2889-all.tsv"), key_second=True)
    qid_to_geni = roster(os.path.join(ROOT, "out", "wikidata", "p2600-all.tsv"), key_second=False)

    people, _ = parse(args.gedcom)
    rows = []
    no_fs = resolved = joined = 0
    for p in people.values():
        fs = p["fs"]
        if not fs:
            no_fs += 1
            continue
        qid = fs_to_qid.get(fs)
        if not qid:
            continue
        resolved += 1
        geni = qid_to_geni.get(qid)
        if geni:
            joined += 1
        rows.append((fs, qid, geni or "", p["name"], p["birth"]))

    total = len(people)
    with_fs = total - no_fs
    print("# The export as entity-resolution material\n")
    print(f"- People in the export: **{total:,}**")
    print(f"- Carrying a FamilySearch id: **{with_fs:,}** ({100 * with_fs / total:.1f}%)")
    print(f"- Already identified with a Wikidata item (`P2889` roster): **{resolved:,}** "
          f"({100 * resolved / with_fs:.1f}% of those)")
    print(f"- And that item carries a Geni id, so it joins the synoptic tree: **{joined:,}** "
          f"({100 * joined / with_fs:.1f}% of those)")
    print(f"- Not yet identified anywhere: **{with_fs - resolved:,}** — the resolution surface "
          f"this export exists to create\n")

    if args.tsv:
        with open(args.tsv, "w", encoding="utf-8", newline="\n") as f:
            f.write("fs_id\tqid\tgeni_id\tname\tbirth\n")
            for r in sorted(rows, key=lambda r: (r[2] == "", r[1])):
                f.write("\t".join(r) + "\n")
        print(f"Resolved pairs written to `{args.tsv}`.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
