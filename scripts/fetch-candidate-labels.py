"""Labels for items that are matcher candidates but that this account has never edited.

    python scripts/fetch-candidate-labels.py [--limit N]

⛔ WHY. Measured 2026-12-21: `match-on-family-agreement.py --by-name` compares a sibling's name with
the candidate item's label, and it read those labels from `reports/garborg-live-labels.tsv`, which
holds only the 26,689 items THIS ACCOUNT HAS EDITED. For every other item the right-hand side of the
comparison was an empty string, so the test silently declined. Of 14 two-candidate families judged by
hand that day, 12 were invisible to the matcher for that reason alone -- wd:Q716129, wd:Q4446110,
wd:Q16726134 and wd:Q545657 each had zero label rows locally. That is a data gap, not a rule, and it
is the one thing standing between the matcher and the pairs a session finds by reading.

A candidate is any item whose stated father and mother are both anchored (carry a FamilySearch id we
hold). 6,482 of them had no local label. The fetch is `wbgetentities`, 50 ids a call, mul and en,
one call a second: CLAUDE.md allows querying Wikidata and asks for politeness about the rate.
"""
import json, os, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://www.wikidata.org/w/api.php"
UA = "inochi-no-michikyo/1.0 (genealogy candidate labels; one call a second)"
OUT = ROOT / "reports/candidate-labels.tsv"
#: ⛔ NOT mul|en ALONE. Measured 2026-12-21: asking for mul and en only made every item labelled in
#: another language read as NAMELESS on the worksheet, and a nameless candidate gets refused.
#: wd:Q21106446 was refused that way and is Mechthild von Kiew, labelled in German, with exactly the
#: parents the GEDCOM states. These are the languages the European records in this tree are written
#: in; they are for READING a candidate, never for writing a label anywhere.
LANGS = "mul|en|de|fr|sv|no|nb|da|is|nl|it|es|pl|cs|ru|uk|la"


def main() -> int:
    global OUT
    if "--out" in sys.argv:
        OUT = ROOT / sys.argv[sys.argv.index("--out") + 1]
    ids = [q.strip() for q in open(ROOT.parent / "scratch/need-labels.txt",
                                   encoding="utf-8") if q.strip()]
    if "--limit" in sys.argv:
        ids = ids[:int(sys.argv[sys.argv.index("--limit") + 1])]
    done = set()
    if OUT.exists():
        done = {l.split("\t", 1)[0] for l in open(OUT, encoding="utf-8")}
    todo = [q for q in ids if q not in done]
    print(f"{len(ids):,} candidates, {len(done):,} already fetched, {len(todo):,} to go")
    # ⛔ ONE CALL A SECOND WAS TOO FAST. The first run (2026-12-21 10:0x) took HTTP 429 on 14 printed
    # chunks and came back with 3,600 of 6,482 items, so the throttling reached further than the
    # printed lines. A probe of one missing item (wd:Q111678431, Benjamin Grymes) returned its
    # labels immediately, which rules out the items themselves. Default is 2 seconds now.
    delay = float(sys.argv[sys.argv.index("--delay") + 1]) if "--delay" in sys.argv else 2.0
    f = open(OUT, "a", encoding="utf-8", newline="\n")
    if not done:
        f.write("qid\tlang\tvalue\n")
    got = 0
    for i in range(0, len(todo), 50):
        chunk = todo[i:i + 50]
        url = API + "?" + urllib.parse.urlencode({
            "action": "wbgetentities", "ids": "|".join(q[3:] for q in chunk),
            "props": "labels", "languages": LANGS, "format": "json", "formatversion": "2"})
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}),
                                        timeout=60) as r:
                ents = json.load(r).get("entities", {})
        except Exception as e:                      # a bad chunk is skipped, never retried blind
            print(f"  chunk {i // 50}: {e}", flush=True)
            time.sleep(5)
            continue
        for q, e in ents.items():
            for lang, v in (e.get("labels") or {}).items():
                f.write(f"wd:{q}\t{lang}\t{v['value']}\n")
                got += 1
            # An item with no label at all still gets a row, so it is never re-fetched.
            if not (e.get("labels") or {}):
                f.write(f"wd:{q}\t-\t\n")
        f.flush()
        if i % 500 == 0:
            print(f"  {i + len(chunk):,}/{len(todo):,}, {got:,} labels", flush=True)
        time.sleep(delay)
    f.close()
    print(f"wrote {got:,} label rows to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
