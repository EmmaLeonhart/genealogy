"""Drip-feed 30 Gothic-script labels per pipeline run (Emma, 2026-12-05, via inochi-no-michikyo's queue: "Find the
Gothic labels wikidata project thing on my github and set up the genealogy repo to drip feed in 30 gothic labels every
run from it").

Source: `data/gothic-labels/got_names.tsv`, the nine `output/quickstatements/got_names_*.txt` batches of
EmmaLeonhart/wikidata-gothic-script-labels (commit c006a35; that repo is private, so CI cannot check it out). Each
batch line gives a person, family name or given name a Gothic-script label in place of the English name copied into
`got` by a 2020s bulk copy, plus a `mul` label where one is missing. None of those batches had been submitted.

Each run:
- reads the cursor `reports/gothic-labels-cursor.txt` (items already handled), takes the next items in file order;
- reads their live labels with ONE wbgetentities request (no retries: on any HTTP error, a 429 above all, nothing is
  written and the cursor stays, so the next run tries the same items);
- emits an item's `Lgot` only when its live `got` label is absent or still Latin script (the copied English). A
  label already in Gothic script, someone's own, is never replaced; `Lmul` only when the item has no `mul` label;
- stops at 30 `Lgot` lines, writes them to `reports/wikidata-gothic-labels.txt` (this run's batch, for Emma to paste;
  QuickStatements, never sent from here), appends them to `reports/gothic-labels-emitted.tsv` with the date, and
  advances the cursor past every item it looked at.

Every Q is stored wd:Qn (the namespace rule, 2026-11-29): the source, this batch and the log; strip it when pasting
(still_to_do.bare, or inochi-no-michikyo's scripts/qs_paste.py). This batch is its own file: genealogy.order.life's published batch stays the corrections and Cometan's chains only.
"""
import datetime
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SOURCE = REPO / "data" / "gothic-labels" / "got_names.tsv"
CURSOR = REPO / "reports" / "gothic-labels-cursor.txt"
OUT = REPO / "reports" / "wikidata-gothic-labels.txt"
LOG = REPO / "reports" / "gothic-labels-emitted.tsv"
PER_RUN = 30
LOOK_AT = 50  # one wbgetentities request; enough items that a few skips still leave 30
API = "https://www.wikidata.org/w/api.php"
AGENT = "genealogy-pipeline/1.0 (Gothic label drip; one request per run)"
GOTHIC = re.compile(r"[\U00010330-\U0001034F]")


def items(path=SOURCE):
    """[(qid, {"got": label, "mul": label})] in file order, one entry per item."""
    order, by = [], {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) != 3 or parts[1] not in ("Lgot", "Lmul"):
            continue
        qid, lang, val = parts[0], parts[1][1:], parts[2].strip().strip('"')
        if qid not in by:
            by[qid] = {}
            order.append(qid)
        by[qid][lang] = val
    return [(q, by[q]) for q in order]


def choose(batch, live, per_run=PER_RUN):
    """(lines, looked_at): the QuickStatements lines for this run and how many items were looked at.

    `live` is {qid: {lang: label}} for the items in `batch`; an item missing from `live` (deleted, merged) is
    skipped. Pure, so the tests can check it without the network."""
    lines, got_lines, looked = [], 0, 0
    for qid, want in batch:
        if got_lines >= per_run:
            break
        looked += 1
        have = live.get(qid)
        if have is None or "got" not in want:
            continue
        cur = have.get("got", "")
        if cur and GOTHIC.search(cur):
            continue  # already Gothic script: someone's own label, never replaced
        lines.append(f'{qid}\tLgot\t"{want["got"]}"')
        got_lines += 1
        if want.get("mul") and not have.get("mul"):
            lines.append(f'{qid}\tLmul\t"{want["mul"]}"')
    return lines, looked


def fetch(qids):
    """Live labels, keyed wd:Qn like everything stored here; the namespace is stripped only for the request."""
    bare = [q.split(":", 1)[1] if q.startswith("wd:") else q for q in qids]
    url = API + "?" + urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(bare), "props": "labels",
                                               "languages": "got|mul", "format": "json", "maxlag": "5"})
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=60) as fh:
        data = json.loads(fh.read().decode("utf-8"))
    if "error" in data:
        raise RuntimeError(data["error"].get("code", "api error"))
    out = {}
    for q, e in (data.get("entities") or {}).items():
        if "missing" in e or e.get("redirects"):
            continue
        out["wd:" + q] = {k: v.get("value", "") for k, v in (e.get("labels") or {}).items()}
    return out


def main() -> int:
    all_items = items()
    done = int(CURSOR.read_text().strip()) if CURSOR.exists() else 0
    batch = all_items[done:done + LOOK_AT]
    if not batch:
        print(f"Gothic labels: all {len(all_items)} items handled; nothing left to drip.")
        OUT.write_text("# Gothic labels: the source is used up.\n", encoding="utf-8", newline="\n")
        return 0
    try:
        live = fetch([q for q, _ in batch])
    except Exception as exc:  # noqa: BLE001 -- any failure, a 429 above all, stops this run's drip
        print(f"Gothic labels: Wikidata read failed ({exc}); nothing written, cursor stays at {done}.")
        return 0
    lines, looked = choose(batch, live)
    today = datetime.date.today().isoformat()
    head = [f"# Gothic-script labels, {today}: items {done + 1}-{done + looked} of {len(all_items)}",
            "# from data/gothic-labels/got_names.tsv (EmmaLeonhart/wikidata-gothic-script-labels). Paste into",
            "# QuickStatements. A live label already in Gothic script was left alone.", ""]
    OUT.write_text("\n".join(head + lines) + "\n", encoding="utf-8", newline="\n")
    with LOG.open("a", encoding="utf-8", newline="\n") as fh:
        for ln in lines:
            fh.write(f"{today}\t{ln}\n")
    CURSOR.write_text(f"{done + looked}\n", encoding="utf-8", newline="\n")
    got = sum(1 for ln in lines if "\tLgot\t" in ln)
    print(f"Gothic labels: {got} Lgot and {len(lines) - got} Lmul lines from {looked} items; cursor {done + looked}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
