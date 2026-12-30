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
        body = resp.read().decode("utf-8", errors="replace")
    # `strict=False` because the service really does serve a raw control character sometimes.
    # The 22:45 run died on `JSONDecodeError: Invalid control character at: line 28153 column 137`
    # - an HTTP 200 whose body Python's strict parser refuses. Tolerating it costs nothing here:
    # the only field read is ?s, a QID IRI, which cannot legitimately contain one, so a stray
    # character can corrupt no value this script keeps.
    return json.loads(body, strict=False)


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
    ap.add_argument("--resume-from", type=int, default=0,
                    help="offset to start at; the .partial file says which, after a failure")
    args = ap.parse_args()

    props = [p.strip() for p in args.props.split(",") if p.strip()]
    if not all(p.startswith("P") and p[1:].isdigit() for p in props):
        sys.exit(f"not property ids: {props}")

    total = count(props)
    print(f"{total:,} items carry {' or '.join(props)}", file=sys.stderr, flush=True)

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(out.suffix + ".partial")
    tag = "+".join(props)

    # **Written as it goes, not at the end.** The 22:19 run died at offset 1,525,000 on an
    # HTTP 500 - 72% of the way through 2,109,368 items - and wrote nothing at all, because the
    # whole file was buffered in memory until the last line. The guard against a silently gapped
    # file is right; throwing away an hour of correct pages to honour it is not. So pages land in
    # `.partial` immediately, a failure leaves them there with the offset to resume from, and only
    # a completed run promotes `.partial` to the real name. A gapped file still cannot appear
    # under the real name, which is the property that mattered.
    seen: set[str] = set()
    if args.resume_from and partial.exists():
        with partial.open("r", encoding="utf-8") as fh:
            for line in fh:
                q = line.split("\t", 1)[0].removeprefix("wd:").strip()
                if q:
                    seen.add(q)
        print(f"resuming at offset {args.resume_from:,} with {len(seen):,} QIDs already written",
              file=sys.stderr, flush=True)

    offset = args.resume_from
    mode = "a" if (args.resume_from and partial.exists()) else "w"
    failed_at: int | None = None
    with partial.open(mode, encoding="utf-8", newline="\n") as fh:
        while offset < total:
            qids = None
            for attempt in (1, 2):
                try:
                    qids = page(props, args.limit, offset)
                    break
                except Exception as exc:  # noqa: BLE001 - the error is reported, not swallowed
                    if attempt == 2:
                        print(f"page at offset {offset:,} failed twice: "
                              f"{type(exc).__name__} {exc}", file=sys.stderr, flush=True)
                        failed_at = offset
                        break
                    print(f"  offset {offset:,} failed ({type(exc).__name__}), retrying once",
                          file=sys.stderr, flush=True)
                    time.sleep(15)
            if failed_at is not None:
                break
            if not qids:
                print(f"  offset {offset:,} returned nothing; stopping",
                      file=sys.stderr, flush=True)
                break
            for qid in qids:
                if qid not in seen:
                    seen.add(qid)
                    fh.write(f"wd:{qid}\t{tag}\n")
            fh.flush()
            offset += args.limit
            print(f"  {len(seen):,} distinct of {total:,} (offset {offset:,})",
                  file=sys.stderr, flush=True)
            time.sleep(args.delay)

    if failed_at is not None:
        sys.exit(
            f"stopped at offset {failed_at:,}. {len(seen):,} QIDs are in {partial}, which is NOT "
            f"promoted to {out.name} because it has a hole in it from here on. Resume with "
            f"--resume-from {failed_at}, and the already-written QIDs are kept."
        )

    partial.replace(out)
    print(f"wrote {out} with {len(seen):,} QIDs")
    if len(seen) < total:
        print(f"NOTE: {total - len(seen):,} fewer than the count query said. Paging a changing "
              f"service does not give a stable snapshot; re-run to pick up the remainder.",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
