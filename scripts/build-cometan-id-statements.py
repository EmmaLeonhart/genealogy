#!/usr/bin/env python3
"""Turn the two unwired Cometan id files into QuickStatements lines.

Queue item, Emma 2026-12-19: *"make sure that you've built stuff to actually integrate all these
like new IDs into the pipeline, because I'm not sure."* She was right about two files: they were
produced by a session, committed, and read by nothing.

    reports/one-way-relations-cometan-creations-2026-12-18.tsv   51 rows
    reports/cometan-wikidata-familysearch.csv                   122 rows

Writes `reports/wikidata-cometan-id-statements.txt`, which `compose-published-batch.py` lays with
the corrections above the day batch, the same way it takes the label repairs. `still_to_do` there
drops anything Wikidata already holds, so emitting a statement that is live costs nothing.

    PYTHONPATH= python scripts/build-cometan-id-statements.py

**The reciprocal is only emitted where it is unambiguous.** A `P22`/`P25` row gives the parent a
`P40`; `P26` and `P3373` are symmetric. A `P40` row would need the subject's sex to pick `P22` or
`P25` and this file does not carry it, so those rows are held and reported rather than guessed.

Nothing here reaches Wikidata without Emma's explicit go-ahead, and only through QuickStatements.
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ONEWAY = ROOT / "reports" / "one-way-relations-cometan-creations-2026-12-18.tsv"
IDS = ROOT / "reports" / "cometan-wikidata-familysearch.csv"
OUT = ROOT / "reports" / "wikidata-cometan-id-statements.txt"

#: Items no session may edit before the date beside them. The list lives in the inochi-no-michikyo
#: repo (Emma, 2026-12-20, the mul blanking); read it if it is there, and carry on if it is not --
#: this repo is public and is cloned without its parent.
BLOCK = ROOT.parent / "research" / "data" / "wikidata-do-not-edit.tsv"

#: The owner's and her family's items. She writes and runs their QuickStatements herself.
import runpy  # noqa: E402

_lockout = runpy.run_path(str(ROOT / "scripts" / "wikidata_lockout.py"))
PROTECTED = _lockout["PROTECTED_ITEMS"]

#: A statement's reciprocal, where it does not depend on the subject's sex.
RECIPROCAL = {"P22": "P40", "P25": "P40", "P26": "P26", "P3373": "P3373"}


def blocked() -> set[str]:
    out: set[str] = set()
    if not BLOCK.exists():
        return out
    for line in BLOCK.read_text(encoding="utf-8").splitlines():
        if line.startswith("wd:Q"):
            out.add(line.split("\t")[0].removeprefix("wd:"))
    return out


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    hold_off = blocked()
    lines: list[str] = []
    held: list[str] = []
    dropped: list[str] = []

    def guard(*qids: str) -> bool:
        """True when every item named is ours to edit."""
        for q in qids:
            bare = q.removeprefix("wd:")
            if bare in PROTECTED:
                dropped.append(f"{q} protected (the owner's or her family's)")
                return False
            if bare in hold_off:
                dropped.append(f"{q} on the do-not-edit list until its date")
                return False
        return True

    # 1. The missing reciprocals.
    if ONEWAY.exists():
        with ONEWAY.open(encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                subj, prop, val = row["qid"], row["property"], row["value"]
                if not subj.startswith("wd:Q"):
                    continue
                back = RECIPROCAL.get(prop)
                if not back:
                    held.append(f"{val}\t{prop} from {subj}\tneeds the subject's sex to pick "
                                f"P22 or P25")
                    continue
                if guard(subj, val):
                    lines.append(f"{val}\t{back}\t{subj}")

    # 2. The FamilySearch ids that are not already on the item. A source that says the id is live
    #    or was added by hand needs nothing; still_to_do would drop it anyway, but saying so here
    #    keeps the batch honest about what it is actually proposing.
    if IDS.exists():
        with IDS.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                qid, fs, src = row["qid"], row["familysearch_id"], row.get("source", "")
                if not qid.startswith("wd:Q") or not fs:
                    continue
                if "live on Wikidata" in src or "added by hand" in src:
                    continue
                if guard(qid):
                    lines.append(f'{qid}\tP2889\t"{fs}"')

    OUT.write_text("".join(l + "\n" for l in lines), encoding="utf-8", newline="\n")
    print(f"{len(lines)} statements -> {OUT.relative_to(ROOT)}")
    if held:
        print(f"\n{len(held)} held, reciprocal needs the subject's sex:")
        for h in held:
            print(f"  {h}")
    if dropped:
        print(f"\n{len(dropped)} dropped by the guards:")
        for d in dropped:
            print(f"  {d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
