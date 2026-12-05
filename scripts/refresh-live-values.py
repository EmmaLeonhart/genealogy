"""What each ledger item ALREADY states, by value, so the batch stops re-emitting it.

    BOT_CONTACT=you@example.com python scripts/refresh-live-values.py

**The relationship section never shrinks, which is suspicious in itself.** Measured 2026-08-27:
**229 of 306** statements on existing items in that day's batch were **already on Wikidata**.
Only 77 were new. The section is three-quarters noise.

## Two defects, and the stale file is only one

* **`P40` *child*, `P26` *spouse* and `P3373` *sibling* were emitted with no check at all.**
  The additions loop tests `absent()` for `P22` *father* and `P25` *mother* and for nothing
  else, so every child link the ledger implies went out every single run.
* **`absent()` is property-level and stale.** `reports/garborg-live-state.tsv` records which
  *properties* an item carries, not which values, and was frozen at **2026-08-24**. Property
  level cannot tell a second father from an existing one; a frozen file cannot tell that
  yesterday's batch has already run.

This writes the missing half: `qid`, `property`, `value`, one row per statement actually on
the item, read through `genimerge.wikidata.full_entities` — whole items, never a summary, per
`CLAUDE.md` § *A SUMMARY of a Wikidata item is not the item*.

**QuickStatements merges a duplicate rather than failing on it**, which is exactly why this went
unnoticed: nothing broke, the batches were simply three-quarters things already done.

Writes `reports/garborg-live-values.tsv`.
"""
from __future__ import annotations

import csv
import json
import os
import zlib
import pathlib
import sys
from pathlib import Path

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bot_identity import agent as _bot_agent  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
LEDGER = ROOT / "reports" / "garborg-qids.tsv"
OUT = ROOT / "reports" / "garborg-live-values.tsv"

#: **The live LABEL of each ledger item, in the languages we write.**
#:
#: **Every single label gets redone, and where they disagree the disagreement goes onto the
#: generated QuickStatements.** A disagreement can only be seen against the
#: value, and until now nothing recorded it: `garborg-existing-gaps.existing_state` reads the
#: offline store and yields the label *languages* an item has, not what they say, and the store
#: predates almost every item in the ledger. So the batch could only ever ask "is `ja` missing", never
#: "is `ja` right".
#:
#: Same fetch, same items, no extra requests -- `full_entities` already returns labels and they
#: were being thrown away.
LABELS_OUT = ROOT / "reports" / "garborg-live-labels.tsv"

#: **Every ledger item's WHOLE entity: ONE json file, overwritten, sorted, plain.**
#:
#: **The specified shape:** current revisions of all of them as ONE json file that gets
#: overwritten, and so has clear diffs, with everything inside it sorted to avoid garbage diffs
#: from order changes.
#:
#: So: not gzipped, not sharded, not line-oriented. **Gzip was the first attempt here and it is
#: exactly wrong for what the file is for** — a compressed file has no diff at all, and clear
#: diffs are the whole point: the file is how anyone sees what changed on the ledger between one
#: run and the next.
#:
#: Sorted twice over, because either order alone would still churn: the top-level keys by qid,
#: and every nested object's keys by `sort_keys`. Wikidata returns claims in an order that is not
#: stable across requests, so without both the file would differ on every run and the diff would
#: be noise — `CLAUDE.md` § *SORTING MUST BE DETERMINISTIC*, whose worked example is 36,901
#: changed lines over zero content change.
#: ⛔ **AND IT IS SHARDED NOW, BECAUSE ONE FILE CROSSED GITHUB'S HARD LIMIT.** The paragraph
#: above says *not sharded*, and that stood until the file reached **100.32 MB** on 2026-09-19.
#: GitHub refuses a push containing a file over 100 MB at the pre-receive hook, so `pipeline.yml`
#: did 68 minutes of work and then had **every push rejected, five attempts, every run** — and
#: because the job's `timeout-minutes` was killing it mid-retry, the failure had been showing up
#: as `cancelled` and being read as push contention for days.
#:
#: **Nothing here can be trimmed to fix it.** Measured: `claims` are **91.8%** of the content, so
#: dropping every other field saves 8%. Of the 99 MB on disk only 66.8 MB is values; the rest is
#: `indent=1`, already the smallest indent that still gives a line-oriented diff. And the ledger
#: grows daily, so the limit is not a plateau to sit under.
#:
#: **Gzip stays refused for the reason above** — a compressed file has no diff, and the diff is
#: the point. Sharding keeps every property the specified shape was chosen for: plain, sorted,
#: overwritten, diffable. Ruled 2026-09-19, the same answer given for `path-chains-1.tsv` hours
#: earlier.
#:
#: ⛔ **THE SHARD RULE IS PER-QID AND MUST STAY THAT WAY.** `int(qid[1:]) % SHARDS` depends on
#: the qid alone, never on how many items exist or what order they arrive in, so **one new item
#: dirties exactly one shard**. A size-based split — the obvious one, and the one used for
#: `path-chains-*.tsv`, where rows are append-only and grouped by chain — would reshuffle every
#: item after the insertion point and produce sixteen garbage diffs on every run, which is the
#: same failure § *SORTING MUST BE DETERMINISTIC* is written against.
SHARDS = 16


def item_shard(qid):
    """Which shard `qid` belongs in. A pure function of the qid, by construction."""
    text = str(qid)
    try:
        n = int(text[1:])
    except (TypeError, ValueError):
        # Never a real qid. `hash()` is NOT usable -- it is salted per process, so the same key
        # would land in different shards on different runs and churn the diff forever.
        n = zlib.crc32(text.encode("utf-8"))
    return n % SHARDS


def shard_path(n):
    return ROOT / "reports" / ("garborg-live-items-%02d.json" % n)


def shard_paths():
    return [shard_path(n) for n in range(SHARDS)]


def read_live_items(qids=None):
    """`{qid: entity}` from every shard, or `{}` when none are on disk.

    `qids` limits what is returned. A missing file returns empty rather than raising, so a
    fresh clone that has not run the refresh degrades instead of crashing — but callers must
    treat empty as *we have not looked*, never as *the items hold nothing*, which is the trap
    `CLAUDE.md` § *Our side could never have two children* is written against, and the one that
    made `garborg-live-values.tsv` read on 2026-09-04 as though 161 items carried no `P2600`
    when it simply does not cover them.
    """
    items = {}
    for path in shard_paths():
        if not path.exists():
            continue
        with open(path, encoding="utf-8") as fh:
            items.update(json.load(fh))
    if qids is None:
        return items
    return {q: items[q] for q in qids if q in items}

#: **EVERY language, not the ones we write.** `mul` is chosen as the consistent Latin label
#: across two or more languages, whichever one is the most common.
#: That is a count over all the item's labels, so restricting the capture to
#: the fifteen languages this project emits would make the consensus a measure of our own
#: output. `None` means no filter.
LABEL_LANGS = None

#: `full_entities` returns `{}` above this many ids rather than erroring, which reads as
#: "these items hold nothing" -- the absence-versus-broken-join trap. Chunked well under it.
CHUNK = 40


def _every_item_the_batch_reasons_about():
    """Every QID `build-garborg-day.ledger()` returns, not just the rows of the ledger TSV.

    **⛔ These are two different sets and the difference is 172 items.** `reports/garborg-qids.tsv`
    is one source; `ledger()` folds in the `SAME` verdicts from `reports/emma-judgments.tsv`, the
    entry-point roster and the correspondences. This script fetched the TSV, so **172 items the
    batch labels, links and reasons about were never read live at all**, and every check that
    consults the live files silently answered *not held* for them when it meant *not asked*.

    **Measured 2026-09-05: all 161 items that received a `P735`/`P734`/`P5056` while carrying no
    `P2600` were in that gap, and so was `Q136376387`** — so every question this session had to
    answer by dispatching a workflow to Wikidata was about an item the refresh skips. That is the
    trap `CLAUDE.md` § *Our side could never have two children* names, in the one file the batch
    trusts most.

    It costs about four more requests. Falls back to the TSV if the builder cannot be imported,
    so this degrades to the old behaviour rather than fetching nothing.
    """
    try:
        import importlib.util
        path = ROOT / "scripts" / "build-garborg-day.py"
        spec = importlib.util.spec_from_file_location("build_garborg_day", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        qids = {q for q in module.ledger().values() if str(q).startswith("Q")}
        if qids:
            return qids
        print("WARNING: ledger() returned nothing; falling back to the TSV", file=sys.stderr)
    except Exception as exc:                                        # noqa: BLE001
        print(f"WARNING: could not read ledger() ({exc}); falling back to the TSV",
              file=sys.stderr)
    return {r["qid"] for r in csv.DictReader((ln.replace("\twd:Q", "\tQ") for ln in open(LEDGER, encoding="utf-8")), delimiter="\t")
            if (r.get("qid") or "").startswith("Q")}


def main():
    if not _bot_agent():
        sys.exit("BOT_CONTACT is not set; Wikimedia answers an empty User-Agent with a 403")
    from genimerge.wikidata import WikidataClient

    qids = sorted(_every_item_the_batch_reasons_about())
    qids = sorted(set(qids))
    print(f"{len(qids)} items to read")

    client = WikidataClient(ROOT / "out" / "wikidata" / "livecache")
    items = {}
    for i in range(0, len(qids), CHUNK):
        items.update(client.full_entities(qids[i:i + CHUNK]))
        print(f"  {min(i + CHUNK, len(qids))}/{len(qids)}", flush=True)
    if not items:
        sys.exit("no items came back at all -- that is a broken fetch, not empty items")
    print(f"{len(items)} of {len(qids)} fetched")

    # ⛔ **A QID THAT DID NOT COME BACK IS NAMED, NOT COUNTED.** This printed the shortfall
    # as a number and dropped the rest silently, and that silence is what let six of the 26
    # entry points sit as stale REDIRECTS for however long -- every run re-sent statements onto
    # them, QuickStatements answered *"The given entity ID refers to a redirect, which is not
    # supported in this context"*, and nothing here said which ids were involved. Found
    # 2026-09-21 from Emma's own screenshot rather than from any check.
    #
    # An item merged away is the ORDINARY case, not an error: it is what happens when our own
    # creation is folded into a long-standing item, which is the campaign working. So this
    # reports rather than exits -- but it reports the ids, because
    # `Q141502958 -> Q141498680 -> Q3754184` is a DOUBLE redirect and `wbgetentities` follows
    # neither hop, so the only visible symptom was an absence.
    absent = sorted(set(qids) - set(items))
    if absent:
        print("")
        print(f"WARNING: {len(absent)} requested items did not come back. A merged-away "
              f"item is ordinary, but it must be RESOLVED in whichever roster names it -- "
              f"most often reports/entry-points-now.tsv -- or it is edited again every run:")
        for q in absent:
            print(f"  {q}")
        print("  Resolve with: action=query&titles=<ids>&redirects=1, which follows the "
              "whole chain where wbgetentities follows none of it.")
        print("")

    rows = []
    for qid, item in sorted(items.items()):
        for prop, statements in sorted(item.get("claims", {}).items()):
            for st in statements:
                if st.get("rank") == "deprecated":
                    continue
                v = st.get("mainsnak", {}).get("datavalue", {}).get("value")
                if isinstance(v, dict):
                    value = v.get("id") or v.get("text") or (
                        v["time"].split("T")[0] if v.get("time") else "")
                elif isinstance(v, str):
                    value = v
                else:
                    value = ""
                if value:
                    rows.append({"qid": qid, "property": prop, "value": value})

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["qid", "property", "value"], delimiter="\t")
        w.writeheader()
        # wd:Qn for the item and for an item value: every stored Q carries its namespace (2026-11-29); readers
        # strip it at the start of a field, so a string value is never touched
        w.writerows({"qid": "wd:" + r["qid"], "property": r["property"],
                     "value": ("wd:" + r["value"]) if r["value"][:1] == "Q" and r["value"][1:].isdigit()
                     else r["value"]} for r in rows)
    print(f"\n{len(rows):,} statements over {len(items)} items "
          f"-> {OUT.resolve().relative_to(ROOT)}")

    # The labels, from the same fetch. See `LABELS_OUT`.
    label_rows = []
    for qid, item in sorted(items.items()):
        labels = item.get("labels", {})
        for lang in (LABEL_LANGS or sorted(labels)):
            value = (labels.get(lang) or {}).get("value")
            if value:
                label_rows.append({"qid": qid, "lang": lang, "label": value})
    with open(LABELS_OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["qid", "lang", "label"], delimiter="\t")
        w.writeheader()
        w.writerows({**r, "qid": "wd:" + r["qid"]} for r in label_rows)   # every stored Q carries its namespace (2026-11-29)
    print(f"{len(label_rows):,} labels over {len(items)} items "
          f"-> {LABELS_OUT.resolve().relative_to(ROOT)}")

    # **⛔ THE WHOLE ITEMS, COMMITTED.** GitHub Actions is supposed to download JSONs of the
    # current revisions of the entire ledger all at once and commit them, so the information is
    # always present in the repository. That functionality had never been added.
    #
    # **The download was already happening and the JSON was being thrown away.** `full_entities`
    # above fetches whole items for every ledger qid, on every pipeline run, and the two TSVs
    # above are flattened summaries of them — `qid/property/value` and `qid/lang/label`. Neither
    # carries qualifiers, references, ranks or sitelinks, and `CLAUDE.md` § *A SUMMARY of a
    # Wikidata item is not the item* records three false findings published from exactly that
    # gap, plus § *Reading a Wikidata statement: the value is not the statement*, where a
    # marriage date and place lived in qualifiers a mainsnak-only reader reported as absent.
    #
    # **What it cost, the same evening this was written.** A session whose egress proxy denies
    # `www.wikidata.org` had to dispatch a workflow to answer *"do these 161 items carry a
    # `P2600`?"*, *"what does `Q136376387` hold in `mul`?"* and *"what do these four items
    # read?"* — every one of which is a question about the ledger, whose answer had been fetched
    # and discarded minutes earlier. With this file present those are a `zcat` and a grep.
    #
    # **Sixteen files, each overwritten, sorted, plain.** See `SHARDS` for why it is no
    # and for why gzip, which this wrote first, is the wrong answer to "clear diffs" -- and
    # `SHARDS` for why it is nonetheless spread over sixteen files.
    by_shard = {n: {} for n in range(SHARDS)}
    for qid, entity in items.items():
        by_shard[item_shard(qid)][qid] = entity
    size = 0
    for n in range(SHARDS):
        out = shard_path(n)
        tmp = out.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(dict(sorted(by_shard[n].items())), fh, ensure_ascii=False,
                      sort_keys=True, indent=1)
            fh.write("\n")
        os.replace(tmp, out)
        size += out.stat().st_size
    print(f"{len(items):,} whole items -> reports/garborg-live-items-NN.json "
          f"({SHARDS} shards, {size / 1024 / 1024:.1f} MB)")

    # Every name item our people's name statements point at, not only the plan's (2026-09-28: 69%
    # of people carried a name item the plan never listed, so no label of theirs could compose).
    used = set()
    for entity in items.values():
        for prop in ("P735", "P5056", "P734"):
            for st in ((entity or {}).get("claims") or {}).get(prop) or []:
                v = ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
                if isinstance(v, dict) and v.get("id"):
                    used.add(v["id"])
    name_item_cjk_labels(used)


#: **The name items' own CJK readings, the source of each word's reading.** Ruled 2026-09-14:
#: the name items carry our CJK-isations and *"should even be the source of it in the logic"*.
#: `build-garborg-day.label_in` reads this file per word. Labels only, ja/zh/ko, for the name
#: items the plan knows (~8,000), 50 a request, 3 s apart, `Retry-After` honoured: at 0.5 s
#: Wikidata answered 429 on 74 of 161 requests (2026-09-25).
#: `mul` and `en` ride on the same requests since 2026-09-27: `namemodel.compose_label` checks
#: that a person's name items account for their whole name, which needs each item's Latin form.
NAME_ITEM_CJK_OUT = ROOT / "reports" / "name-item-cjk-labels.tsv"


def name_item_cjk_labels(extra=()):
    import time
    import urllib.error
    import urllib.parse
    import urllib.request
    plan = ROOT / "reports" / "name-item-plan.csv"
    if not plan.exists():
        print("no name-item-plan.csv; name item CJK labels not refreshed")
        return
    with open(plan, encoding="utf-8", newline="") as fh:
        fh = (ln.replace(",wd:Q", ",Q") for ln in fh)  # name-item-plan.csv stores wd:Qn in existing_qid (2026-11-29)
        qids = sorted(({(r.get("existing_qid") or "").strip() for r in csv.DictReader(fh)}
                       | set(extra)) - {""})
    rows, i, waits = [], 0, 0
    while i < len(qids) and waits < 60:
        url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({
            "action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "props": "labels",
            "languages": "mul|en|ja|zh|ko", "format": "json", "maxlag": 5})
        req = urllib.request.Request(url, headers={"User-Agent": _bot_agent()})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = json.load(r)
        except urllib.error.HTTPError as e:
            waits += 1
            time.sleep(int(e.headers.get("Retry-After") or 60))
            continue
        # ⛔ **AN ERROR ANSWER IS A RETRY, NOT AN EMPTY CHUNK. 2026-09-28:** with `maxlag` set, a
        # lagging Wikidata answers 200 with `{"error": {"code": "maxlag"}}` and no entities; that
        # was read as "no labels" and the chunk was skipped, so the 2026-09-28 full run kept 2,167
        # labels of 10,256 items. The same chunk is asked again after the wait it names.
        if "error" in body:
            waits += 1
            time.sleep(int((body["error"].get("lag") or 5)) + 5)
            continue
        got = body.get("entities", {})
        for qid, ent in sorted(got.items()):
            for lang in ("mul", "en", "ja", "zh", "ko"):
                v = (ent.get("labels", {}).get(lang) or {}).get("value")
                if v:
                    rows.append({"qid": qid, "lang": lang, "label": v})
        i += 50
        time.sleep(3)
    if i < len(qids):
        print(f"name item CJK labels: stopped at {i} of {len(qids)} after repeated 429s; "
              "the last good file is kept")
        return
    with open(NAME_ITEM_CJK_OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["qid", "lang", "label"], delimiter="	")
        w.writeheader()
        # wd:Qn: every stored Q carries its namespace (2026-11-29)
        w.writerows({**r, "qid": "wd:" + r["qid"]} for r in rows)
    print(f"{len(rows):,} name item CJK labels over {len(qids)} items -> "
          f"{NAME_ITEM_CJK_OUT.resolve().relative_to(ROOT)}")


if __name__ == "__main__":
    main()
