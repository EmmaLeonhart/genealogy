"""The Find a Grave worklist for EVERY ancestor, not just the ones with a Wikidata item.

Emma, 2026-12-30 11:10 BCDT: *"INOCHI WAS SUPPOSED TO WORK FIRST AND FOREMOST ON A LOCAL
TREE ... FIX IT"*.

`reports/owner-ancestors.tsv` holds 9,991 of her ancestors and only 982 carry a Wikidata
item. The earlier worklist was built from those 982 alone, so the other **9,009 were never
searched** — they were parked as a question about creating 9,009 items. A memorial id needs
no item, so they are searchable now.

**Why they looked unreachable, measured 2026-12-30 11:25 BCDT.** It was never Wikidata: the
committed derived CSVs cover only the Moon corpus (`GENIMERGE_CORPUS_ONLY` keeps
`exports/cometan/` and `exports/familysearch/`), about 42,000 people, so of the 9,009 only
**15 have a name in `reports/derived-labels.csv`** and **59 appear in
`reports/derived-facts.csv` at all**. Her ancestors live in the full corpus.

So this reads the synoptic tree, `out/merged.ged`, in ONE streaming pass — 2,073,996 people
keyed on the Geni profile id. It is not a corpus grep: one named file, read once, never
`exports/` recursively.

Writes `reports/findagrave-ancestor-worklist.tsv`.
"""
from __future__ import annotations

import csv
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANCESTORS = ROOT / "reports" / "owner-ancestors.tsv"
TREE = ROOT / "out" / "merged.ged"
FOUND = ROOT / "reports" / "findagrave-local-tree.tsv"
OUT = ROOT / "reports" / "findagrave-ancestor-worklist.tsv"

INDI = re.compile(r"^0 @I(\d+)@ INDI\s*$")
LEVEL0 = re.compile(r"^0 ")


def wanted() -> tuple[set[str], dict[str, str]]:
    rows = list(csv.DictReader(open(ANCESTORS, encoding="utf-8", newline=""), delimiter="\t"))
    gen = {r["geni_id"]: (r.get("generation") or "") for r in rows}
    no_item = {r["geni_id"] for r in rows if not (r.get("qid") or "").strip()}
    return no_item, gen


def already_done() -> set[str]:
    if not FOUND.exists():
        return set()
    return {(r.get("geni_id") or "").strip()
            for r in csv.DictReader(open(FOUND, encoding="utf-8", newline=""), delimiter="\t")
            if (r.get("geni_id") or "").strip()}


def main() -> int:
    if not TREE.exists():
        print(f"missing {TREE} - the synoptic tree has to be built first", file=sys.stderr)
        return 1
    want, gen = wanted()
    done = already_done()
    want -= done
    print(f"ancestors with no Wikidata item to look for: {len(want):,}", file=sys.stderr)

    facts: dict[str, dict[str, str]] = {}
    cur: str | None = None
    mode: str | None = None
    seen = 0
    with open(TREE, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if LEVEL0.match(line):
                m = INDI.match(line)
                cur = m.group(1) if m and m.group(1) in want else None
                mode = None
                if cur:
                    seen += 1
                    facts.setdefault(cur, {})
                continue
            if cur is None:
                continue
            s = line.rstrip("\n")
            if s.startswith("1 "):
                tag = s.split(" ", 2)[1] if len(s.split(" ", 2)) > 1 else ""
                mode = tag
                if tag == "NAME":
                    val = s[7:].strip() if len(s) > 7 else ""
                    if val and not facts[cur].get("name"):
                        facts[cur]["name"] = val.replace("/", " ").strip()
            elif s.startswith("2 DATE ") and mode in ("BIRT", "DEAT", "BURI"):
                key = {"BIRT": "birth", "DEAT": "death", "BURI": "burial"}[mode]
                if not facts[cur].get(key):
                    facts[cur][key] = s[7:].strip()
            elif s.startswith("2 GIVN ") and not facts[cur].get("given"):
                facts[cur]["given"] = s[7:].strip()
            elif s.startswith("2 SURN ") and not facts[cur].get("surname"):
                facts[cur]["surname"] = s[7:].strip()

    print(f"found in the tree: {seen:,} of {len(want):,}", file=sys.stderr)

    out = []
    for g, f in facts.items():
        name = f.get("name") or " ".join(x for x in (f.get("given"), f.get("surname")) if x)
        out.append({
            "geni_id": g,
            "generation": gen.get(g, ""),
            "name": name,
            "given": f.get("given", ""),
            "surname": f.get("surname", ""),
            "birth": f.get("birth", ""),
            "death": f.get("death", ""),
            "burial": f.get("burial", ""),
        })
    out.sort(key=lambda r: (r["death"] == "", r["death"]), reverse=False)
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()) if out else
                           ["geni_id", "generation", "name", "given", "surname",
                            "birth", "death", "burial"],
                           delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)

    named = sum(1 for r in out if r["name"])
    dated = sum(1 for r in out if r["death"])
    print(f"{len(out):,} written to {OUT.relative_to(ROOT)}")
    print(f"  with a name:       {named:,}")
    print(f"  with a death date: {dated:,}")
    print(f"  NOT in the tree:   {len(want) - seen:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
