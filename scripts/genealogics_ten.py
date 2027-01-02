"""
Ten Genealogics people a run, each person's edits kept whole.

Emma, 2026-12-22: "It'll do 10 of its one independently ... 10 individuals a day as its own independent
thing is the best way to do it. And then there will be 10 regular ones, because the genealogics ones are
they're not really countable in the same way ... because each one involves a relatively large amount of
edits to each individual."

Why it is rationed rather than run: she likes the batch and stopped it for its size. "it's like a quick
statements thing that has like 30,000 edits in it that is currently running. I'm currently running it, but
like I don't want to keep on running it because it's too large ... I like the batch, it's just that way too
much of it is running." QuickStatements 301862 was stopped at 01:52 on 2026-12-22. This is not the banned
mass label pass (⛔ NO MASS LABEL EDITS, 2026-12-21): that ban is on a sweep that derives label edits from
the whole ledger, and ten people a day out of a batch she approved is the bound she chose for this one.

A person is one block of lines in her batch files -- the Genealogics id with its `named as` qualifier, then
the labels and the alias -- and the block is taken whole or not at all, which is the "all of each person's
edits together" half of the instruction.

    python scripts/genealogics_ten.py                    reports/genealogics-ten-<date>.txt
    python scripts/genealogics_ten.py --count 10         how many people
    python scripts/genealogics_ten.py --batches <dir>    where her batch files are

Nothing is sent: Wikidata editing is blocked to 2027-01-06, and every edit goes through QuickStatements in
the browser with Run anyway.
Stdlib only.
"""
import collections
import csv
import datetime
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch_bans import Bans                                    # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
#: Her own repo. This one is a submodule of inochi-no-michikyo, so it sits a level further up than
#: `ROOT.parent`; both are tried, and `GENEALOGICS_BATCHES` overrides for CI, which checks out elsewhere.
def _batches() -> Path:
    if os.environ.get("GENEALOGICS_BATCHES"):
        return Path(os.environ["GENEALOGICS_BATCHES"])
    for up in (ROOT.parent, ROOT.parent.parent):
        cand = up / "genealogics-titles-on-wikidata" / "batches"
        if cand.exists():
            return cand
    return ROOT.parent.parent / "genealogics-titles-on-wikidata" / "batches"


BATCHES = _batches()
LEDGER = REPORTS / "genealogics-done.tsv"
COUNT = 10
API = "https://www.wikidata.org/w/api.php"
UA = {"User-Agent": "inochi-genealogy-genealogics/1.0"}


def blocks(paths: list[Path]) -> dict[str, list[str]]:
    """`{QID: its lines, in the order she wrote them}`, across every batch file."""
    out: dict[str, list[str]] = collections.OrderedDict()
    for p in sorted(paths):
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            qid = line.split("\t", 1)[0].strip()
            if qid.startswith("Q"):
                out.setdefault(qid, []).append(line)
    return out


def already_done(qids: list[str], wanted: dict[str, str] | None = None) -> set[str]:
    """Which of these items her batch has already been applied to, read live.

    ⛔ **THE GENEALOGICS ID IS NOT THE TEST, AND READING IT AS ONE FINDS NOTHING.** These items mostly
    carried `P1819` before her batch ever ran: `Q100152983` holds `I00669707` with **no qualifiers**, and
    its labels are still `John 'the Elder' Billing, of Heigham Ferrers` rather than the `John Billing` the
    batch writes. Testing for the id said 6,490 of 6,491 people were finished when almost none were.

    What the batch actually changes is the label, so the label is the test: a person is done when their
    `mul` label is already the short form the batch would write. "the pipeline drops finished lines by
    itself", and the item is the only honest record of what landed -- a local file cannot know.
    """
    done: set[str] = set()
    for i in range(0, len(qids), 45):
        chunk = qids[i:i + 45]
        url = API + "?" + urllib.parse.urlencode({
            "action": "wbgetentities", "ids": "|".join(chunk), "props": "labels",
            "languages": "mul|en", "format": "json"})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as fh:
                    data = json.load(fh)
                break
            except Exception as exc:
                if attempt == 2:
                    raise
                print(f"    {type(exc).__name__}: {exc}; waiting {20 * (attempt + 1)}s", flush=True)
                time.sleep(20 * (attempt + 1))
        for qid, ent in (data.get("entities") or {}).items():
            live = ((ent.get("labels") or {}).get("mul") or {}).get("value", "")
            want = (wanted or {}).get(qid)
            if want and live == want:
                done.add(qid)
        time.sleep(1.5)
    return done


def wanted_labels(by_qid: dict[str, list[str]]) -> dict[str, str]:
    """`{QID: the `Lmul` value her batch writes for them}`."""
    out: dict[str, str] = {}
    for qid, lines in by_qid.items():
        for line in lines:
            parts = line.split("\t")
            if len(parts) >= 3 and parts[1] == "Lmul":
                out[qid] = parts[2].strip().strip('"')
                break
    return out


def main() -> int:
    args = sys.argv[1:]
    count = int(args[args.index("--count") + 1]) if "--count" in args else COUNT
    batch_dir = Path(args[args.index("--batches") + 1]) if "--batches" in args else BATCHES
    files = sorted(batch_dir.glob("batch-*.qs.txt"))
    if not files:
        sys.exit(f"no batch files in {batch_dir}")
    by_qid = blocks(files)
    print(f"{len(by_qid):,} people across {len(files)} batch files "
          f"({sum(len(v) for v in by_qid.values()):,} lines)")

    bans = Bans()
    if not bans.available:
        sys.exit("the dated do-not-edit list is not readable: refusing to write a batch")
    allowed, blocked = bans.split(list(by_qid))
    if blocked:
        print(f"  banned, dropped: {len(blocked)} ({', '.join(sorted(blocked)[:4])})")

    # Anyone this script has already handed over is remembered, so runs do not repeat each other.
    handed: set[str] = set()
    if LEDGER.exists():
        with LEDGER.open(encoding="utf-8") as fh:
            handed = {r["qid"] for r in csv.DictReader(fh, delimiter="\t")}
    fresh = [q for q in allowed if q not in handed]
    print(f"  handed over in earlier runs: {len(handed):,}; left: {len(fresh):,}")

    # ⛔ THE STOPPED BATCH PROCESSED A CONTIGUOUS PREFIX, so the first people in her files are all done
    # and reading the first forty finds nothing. QuickStatements 301862 ran in file order from
    # 2026-12-21 21:45 until she had it stopped at 01:52, which is why 40 of the first 40 checked already
    # carried P1819. The frontier is found by doubling and then bisecting -- about a dozen single-item
    # reads instead of a sweep of 6,491 -- and the ten are taken from there.
    want = wanted_labels(by_qid)
    lo, step = 0, 64
    while lo + step < len(fresh) and already_done([fresh[lo + step]], want):
        lo += step
        step *= 2
    hi = min(lo + step, len(fresh) - 1)
    while lo < hi:
        mid = (lo + hi) // 2
        if already_done([fresh[mid]], want):
            lo = mid + 1
        else:
            hi = mid
    print(f"  the stopped batch reached about person {lo:,} of {len(fresh):,}")
    look = fresh[lo:lo + count * 3]
    done = already_done(look, want) if look else set()
    print(f"  of the {len(look)} checked live from there, {len(done)} already have the label her batch writes")
    take = [q for q in look if q not in done][:count]

    lines: list[str] = []
    for q in take:
        lines.extend(by_qid[q])
    out = REPORTS / f"genealogics-ten-{datetime.date.today().isoformat()}.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    new = LEDGER.exists()
    with LEDGER.open("a" if new else "w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        if not new:
            w.writerow(["qid", "handed_over"])
        for q in take:
            w.writerow([q, datetime.date.today().isoformat()])
    print(f"\n  {len(take)} people, {len(lines)} lines -> {out.relative_to(ROOT)}")
    print("  ⛔ NOTHING IS SENT. Editing is blocked until 2027-01-06; this is a file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
