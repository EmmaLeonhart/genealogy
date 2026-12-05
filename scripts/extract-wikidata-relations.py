"""Pull every family relationship out of the downloaded store, once, into one file.

    python scripts/extract-wikidata-relations.py

**This is the thing whose absence made the positional walk half-exist.** The positional walk half
existed and was opaque, because the feature had never actually been implemented.

Everything built so far read Wikidata's relationships **one item at a time**, opening a shard per
question — `resolve-multi-geni-by-parents.py` for a pair's parents,
`corroborate-pairs-by-lineage.py` for a pair's parents again, `build-add-p2600-batch.py` for a
proposal's parents. That is affordable for a few hundred items and impossible for a join, which
has to walk outward from half a million anchors and ask about children and spouses as well as
parents. So the join was never written; only its parent-shaped fragments were.

This reads all 2,248 shards **once** and writes a compact table of the four properties a
genealogical join needs:

| property | meaning |
| --- | --- |
| `P22` | father |
| `P25` | mother |
| `P40` | child |
| `P26` | spouse |
| `P3373` | sibling |

`P2600` *Geni.com profile ID* comes along too, so the positional walk does not need a second file to know
which items are already anchored.

**`P3373` was added 2026-09-09, for the sibling half of the manual positional walk deck.** Geni records
no sibling edge -- two siblings are joined only through a shared parent -- so a Wikidata item that
names a sibling directly is evidence our tree cannot produce from its own structure, and it
reaches families whose parents have no item at all. It is the one relationship in
`CLAUDE.md` § *Link reliability order* that had no column here, which is why nothing could use it.

**Deprecated statements are dropped.** A deprecated `P22` is Wikidata saying "not this one", and
carrying it into a join would let a retracted parent link propose a merge.

Output is one row per item that has at least one of these, values semicolon-separated:

    qid  p22  p25  p40  p26  p3373  p2600

Writes `out/wikidata/relations.tsv`. Reads nothing but the store; makes no request.
"""
from __future__ import annotations

import gzip
import json
import os
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "wikidata" / "items"
DEST = ROOT / "out" / "wikidata" / "relations.tsv"

WANTED = ("P22", "P25", "P40", "P26", "P3373", "P2600")


def values(claims, prop):
    out = []
    for st in claims.get(prop, []):
        if st.get("rank") == "deprecated":
            continue
        dv = st["mainsnak"].get("datavalue", {}).get("value")
        if isinstance(dv, dict):
            dv = dv.get("id")
        if dv:
            out.append(str(dv))
    return out


def main():
    shards = sorted(STORE.glob("items-*.jsonl.gz"))
    print(f"{len(shards)} shards")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    rows = items = 0
    tmp = DEST.with_suffix(DEST.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as out:
        out.write("qid\tp22\tp25\tp40\tp26\tp3373\tp2600\n")
        for n, shard in enumerate(shards, 1):
            with gzip.open(shard, "rt", encoding="utf-8") as f:
                for line in f:
                    if not line.startswith("{"):
                        continue
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    qid = item.get("id")
                    if not qid:
                        continue
                    items += 1
                    claims = item.get("claims", {})
                    got = [values(claims, p) for p in WANTED]
                    if not any(got):
                        continue
                    # wd:Qn for every item (every stored Q carries its namespace, 2026-11-29); p2600 is a Geni id
                    out.write("wd:" + qid + "\t" + "\t".join(";".join(("wd:" + x) if x.startswith("Q") else x for x in v)
                                                           for v in got) + "\n")
                    rows += 1
            if n % 200 == 0:
                rate = items / max(time.time() - started, 1)
                print(f"  {n}/{len(shards)} shards, {items:,} items, {rows:,} with "
                      f"relations, {rate:,.0f}/s", flush=True)
    os.replace(tmp, DEST)
    print(f"\n{items:,} items read, {rows:,} carry at least one of {', '.join(WANTED)}")
    print(f"wrote {DEST} in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main()
