#!/usr/bin/env python3
"""The seed list of every Wikidata item carrying a family-relationship property.

    python scripts/build-relationship-seed.py            # P22|P25, the default
    python scripts/build-relationship-seed.py --props P22,P25,P40,P26

Emma, 2026-12-21: *"Fetch every item that has a family-relationship property or a genealogy
identifier, or that one of them links to"*, and *"grabbing every single item that either is
linked to by a certain property or has that certain property"* -- with the item adding *"If the
tooling can't do that, update it."*

`genimerge wikidata-download` seeds from a roster file, and the rosters on disk only cover
identifiers: `out/wikidata/p2600-all.tsv` (Geni), `p2889-all.tsv` (FamilySearch),
`p497-all.tsv` (CBDB). **Nothing on disk covers "has a family-relationship property"**, which is
the other half of her sentence, so this builds it and the downloader consumes it with `--seeds`.

**All four properties, not just the parents, and that was measured rather than assumed.** Counted
2026-12-29: `P22|P25` alone is 1,352,469 items, while `P22|P25|P40|P26` is **2,109,368** - so child
and spouse links add **756,899 people who have no parent link at all**. The guess that P40 would be
redundant, because Wikidata usually states both directions, is wrong by three quarters of a million
people. Her sentence says "every item that has a family-relationship property", and P40 and P26 are
family-relationship properties, so they are in.

**Why it pages rather than asking once.** 2,109,368 items match the default set (1,352,469 for the
parents alone, measured 2026-12-29). WDQS will not return that in one response, but it pages: measured the same day,
`LIMIT 50000 OFFSET 0` came back in 1.6s and `OFFSET 600000` in 19.6s. Deep offsets get slower,
so the page is kept at 25,000 rather than 50,000 to stay clear of the service's timeout, and a
page that fails is retried once after a pause before the run stops -- stopping is correct, since
a seed file missing a silent middle chunk is worse than no seed file.

**The paged query says `DISTINCT` and that is load-bearing.** Without it a page returns one row
per subject-object pair, so a person with two parents fills two rows: paging against a count of
distinct subjects then walks off the end early. Measured on `P1038` on 2026-12-29, the
non-distinct form collected 71,040 of 94,880 subjects and stopped, believing it was finished.

Writes a roster in the same shape as the identifier rosters, `wd:Qn<TAB>Pnn`, so `--seeds` reads
it with no special case. The second column is which property the item carried, not an identifier.

Stdlib only, and polite: one request at a time with a pause between.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENDPOINT = "https://query.wikidata.org/sparql"
UA = "genealogy-pipeline/1.0 (order.life)"


def ask(query: str, timeout: int = 240) -> dict:
    url = f"{ENDPOINT}?format=json&query={urllib.parse.quote(query)}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def count(props: list[str]) -> int:
    pattern = "|".join(f"wdt:{p}" for p in props)
    data = ask(f"SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s {pattern} ?o }}")
    return int(data["results"]["bindings"][0]["n"]["value"])


def page(props: list[str], limit: int, offset: int) -> list[str]:
    pattern = "|".join(f"wdt:{p}" for p in props)
    data = ask(f"SELECT DISTINCT ?s WHERE {{ ?s {pattern} ?o }} LIMIT {limit} OFFSET {offset}")
    out = []
    for row in data["results"]["bindings"]:
        uri = row["s"]["value"]
        qid = uri.rsplit("/", 1)[-1]
        if qid.startswith("Q"):
            out.append(qid)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--props", default="P22,P25,P40,P26",
                    help="comma-separated relationship properties (default: P22,P25,P40,P26)")
    ap.add_argument("--limit", type=int, default=25_000, help="page size (default: 25000)")
    ap.add_argument("--delay", type=float, default=1.5, help="seconds between requests")
    ap.add_argument("--out", default=str(ROOT / "out" / "wikidata" / "relationship-seed.tsv"))
    args = ap.parse_args()

    props = [p.strip() for p in args.props.split(",") if p.strip()]
    if not all(p.startswith("P") and p[1:].isdigit() for p in props):
        sys.exit(f"not property ids: {props}")

    total = count(props)
    print(f"{total:,} items carry {' or '.join(props)}", file=sys.stderr, flush=True)

    seen: set[str] = set()
    ordered: list[str] = []
    offset = 0
    while offset < total:
        for attempt in (1, 2):
            try:
                qids = page(props, args.limit, offset)
                break
            except Exception as exc:  # noqa: BLE001 - the error is reported, not swallowed
                if attempt == 2:
                    sys.exit(f"page at offset {offset:,} failed twice: "
                             f"{type(exc).__name__} {exc}. Stopping rather than writing a seed "
                             f"file with a silent gap in it.")
                print(f"  offset {offset:,} failed ({type(exc).__name__}), retrying once",
                      file=sys.stderr, flush=True)
                time.sleep(15)
        if not qids:
            print(f"  offset {offset:,} returned nothing; stopping", file=sys.stderr, flush=True)
            break
        for qid in qids:
            if qid not in seen:
                seen.add(qid)
                ordered.append(qid)
        offset += args.limit
        print(f"  {len(seen):,} distinct of {total:,} (offset {offset:,})",
              file=sys.stderr, flush=True)
        time.sleep(args.delay)

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tag = "+".join(props)
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        for qid in ordered:
            fh.write(f"wd:{qid}\t{tag}\n")
    print(f"wrote {out} with {len(ordered):,} QIDs")
    if len(seen) < total:
        print(f"NOTE: {total - len(seen):,} fewer than the count query said. Paging a changing "
              f"service does not give a stable snapshot; re-run to pick up the remainder.",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
