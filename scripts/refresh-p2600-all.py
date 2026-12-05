"""Refresh `out/wikidata/p2600-all.tsv` from live Wikidata, without merging the tree.

    BOT_CONTACT=you@example.com python scripts/refresh-p2600-all.py
    BOT_CONTACT=you@example.com python scripts/refresh-p2600-all.py --p2889

**`--p2889` refreshes `out/wikidata/p2889-all.tsv` the same way** -- `qid<TAB>fs_id`, every item
carrying `P2889` *FamilySearch person ID*. Ruled 2026-09-24: *"We need to update our rosters of
these since they change a lot and it can lead to outdated stuff."* It is the FamilySearch
positional walk's anchor roster, and it replaces the bridge's own live queries: those asked one question
per 250 people at build time, and on 2026-09-24 the query service answered them 403 and 429
(*"1 req / min ... during active wdqs outage"*), so the bridge reached 12 people. A roster
refreshed here fails loudly and leaves the last good copy in place.

**The file is the master QID-to-Geni correspondence** — every Wikidata item carrying `P2600`
*Geni.com profile ID*, as `qid<TAB>geni_id` with no header. **Forty scripts and three modules
read it**, including `build-garborg-day.py`, `refresh-garborg-ledger.py`, `derive-family.py` and
`positional-walk.py`.

**Why this exists rather than `genimerge overlap`.** That command does the same fetch and then
merges the whole corpus to produce `reports/wikidata-overlap.md` — 837 seconds and 16.8 GB for a
report nobody asked for here. This does the fetch, checks it, and writes the file.

**The staleness it fixes was invisible, which is the point.** The committed copy was a
**2026-08-09** rebuild — done offline from the local store because querying Wikidata was banned
at the time, a ban lifted on 2026-08-29. A join through a stale copy does not fail; it
silently returns fewer rows.

**Measured on the first refresh, 2026-08-30: `reports/garborg-qids.tsv` went from 258 of 849
items resolving to 849 of 849.** Five hundred and ninety-one hand-made items were invisible to
the forty scripts that read this file. The row count moved only +1,124 (517,851 → 518,975),
which is why the staleness never announced itself — the file looked the same size and was
missing most of the work of three weeks.

**What it did NOT fix, and the difference matters.** The Izumo roster's 204 QIDs resolve to
**2** Geni ids both before and after. That is not staleness: only 2 of those 204 items carry a
`P2600` on live Wikidata at all. This docstring asserted the opposite before the refresh was
run — a cause assumed rather than tested, which is exactly what `CLAUDE.md` § *CHECK before raising an alarm* forbids.

**Sixteen partitioned queries, by MD5 prefix**, which is `overlap.PARTITIONS`. That is the whole
politeness story: a handful of large queries rather than one that times out or half a million
small ones. `CLAUDE.md` § *Querying Wikidata is ALLOWED* — batch where the API offers batching,
and do not hammer to finish faster.

**A short fetch is reported and does not silently overwrite.** The endpoint is asked how many
`P2600` statements it holds before the partitions run, and a fetch that lands far under that
means a partition failed rather than that Wikidata shrank. Wikidata is live, so small drift is
ordinary; the threshold below is deliberately loose about drift and strict about collapse.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.stdout.reconfigure(encoding="utf-8")

from genimerge import overlap as overlap_mod  # noqa: E402
from genimerge.wikidata import WikidataClient, require_agent  # noqa: E402

OUT = ROOT / "out" / "wikidata" / "p2600-all.tsv"
#: ⛔ A FRESH, EMPTY CACHE EVERY RUN (2026-10-08). This was `out/wikidata/cache`, which is committed,
#: and the queries are the same every day, so every "refresh" since the cache files were committed read
#: its answer back from disk: CI wrote `p2600-all.tsv: 518,975 -> 518,975 rows (+0)` while Wikidata held
#: 542,043 `P2600` and 40,372 `P2889` statements (34,919 in the roster). A roster is a live read or nothing.
CACHE = Path(__import__("tempfile").mkdtemp(prefix="roster-refresh-"))

#: A fetch below this share of what the endpoint reports is a failed partition, not drift.
#: Loose enough that ordinary churn between the count query and the partitions passes.
MIN_SHARE = 0.90


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="fetch and report, but do not write the file")
    ap.add_argument("--p2889", action="store_true",
                    help="refresh the FamilySearch roster, out/wikidata/p2889-all.tsv")
    ap.add_argument("--p497", action="store_true",
                    help="refresh the CBDB roster, out/wikidata/p497-all.tsv (Emma, 2026-10-03)")
    args = ap.parse_args()
    prop, out = (("P2889", OUT.with_name("p2889-all.tsv")) if args.p2889 else
                 ("P497", OUT.with_name("p497-all.tsv")) if args.p497 else ("P2600", OUT))

    # `require_agent` fails loudly when BOT_CONTACT is unset: an empty User-Agent gets a bare
    # 403 from Wikimedia, and six call sites once shared that mystery.
    require_agent()
    CACHE.mkdir(parents=True, exist_ok=True)
    client = WikidataClient(cache_dir=CACHE, delay=1.0)

    before = 0
    if out.exists():
        before = sum(1 for _ in out.open(encoding="utf-8"))
        print(f"current file: {before:,} rows, "
              f"modified {__import__('datetime').date.fromtimestamp(out.stat().st_mtime)}")

    counts = overlap_mod.COUNT_QUERIES if prop == "P2600" else {
        "statements": f"SELECT (COUNT(*) AS ?n) WHERE {{ ?item wdt:{prop} ?g }}"}
    reported = {}
    for name, query in counts.items():
        reported[name] = int(client.sparql(query)[0]["n"])
        print(f"  wikidata {name}: {reported[name]:,}", flush=True)

    def progress(done, total):
        print(f"  partition {done}/{total}", flush=True)

    pairs = overlap_mod.fetch_all_p2600(client, progress=progress, prop=prop)
    print(f"\nfetched {len(pairs):,} statements")

    expected = reported["statements"]
    if len(pairs) < expected * MIN_SHARE:
        sys.exit(f"REFUSING to write: fetched {len(pairs):,} against {expected:,} reported "
                 f"({len(pairs) / expected:.1%}). A partition failed; the old file is intact.")
    if len(pairs) != expected:
        print(f"note: {len(pairs):,} fetched against {expected:,} reported — Wikidata is live, "
              "so drift between the count query and the partitions is ordinary")

    if args.dry_run:
        print("--dry-run: not writing")
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    # Every stored Q carries its namespace (Emma, 2026-11-29, the inochi-no-michikyo rework item). The P497 and
    # P2889 rosters are written wd:Qn; the P2600 roster stays bare until its readers (about sixty) strip it too.
    ns = "" if prop == "P2600" else "wd:"
    text = "\n".join(f"{ns}{qid}\t{gid}" for qid, gid in sorted(pairs)) + "\n"
    out.write_text(text, encoding="utf-8")
    after = len(pairs)
    print(f"\nwrote {out.relative_to(ROOT)}: {before:,} -> {after:,} rows "
          f"({after - before:+,})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
