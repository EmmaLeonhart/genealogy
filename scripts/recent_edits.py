"""
What her accounts have touched since December 2026 -- the pipeline's ledger, bounded.

Her requirements 7 to 10 of `research/pipeline-reform.md` are one piece of work:

  7. It cannot depend on reading her whole edit history. "a lot of the pipeline stuff, it was dependent on
     the idea of there being a relatively low edit history that it could just sift through easily ... and
     now we can't."
  8. Both accounts are read. "the thing should simply check both of my Wikidata accounts." Immanuelle is
     the original (801,541 edits), 日巫女 the one the pipeline has been using (344,871).
  9. Only December 2026 on is counted. "it should only count things that have been edited in December of
     2026 or later", because otherwise it is "the amount of items that my account has touched, which I
     could easily imagine is over 100,000."
 10. It spreads through her edits. "I want it to spread through my edits."

So this reads `list=usercontribs` for both accounts back to 2026-12-01 and writes the distinct items. That
is a live read of a bounded window, not a reconstruction of 1.1 million edits -- which is the whole of
requirement 7: the old ledger asked "what is the universe of this account's edits", a question that no
longer has a cheap answer, where this one asks "what has she touched lately", which does.

    python scripts/recent_edits.py                    write reports/recent-edited-items.tsv
    python scripts/recent_edits.py --since 2026-12-01 another window

Reading Wikidata is allowed under the editing block; nothing here writes anything.
Stdlib only.
"""
import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "recent-edited-items.tsv"
API = "https://www.wikidata.org/w/api.php"
#: Her own words on which is which: "on Cometon's Wikidata item, it was created by my original account,
#: and ... every single edit since then was created by my other account". The original is first, because
#: new work goes back to it (requirement 8).
ACCOUNTS = ("Immanuelle", "日巫女")
SINCE = "2026-12-01T00:00:00Z"
#: A generic client name: her own details never go in a request to an outside service.
UA = {"User-Agent": "inochi-genealogy-ledger/1.0"}
PACE = 1.0


def contributions(user: str, since: str) -> dict[str, str]:
    """`{QID: the newest edit's timestamp}` for this account's main-namespace edits since `since`."""
    out: dict[str, str] = {}
    params = {
        "action": "query", "list": "usercontribs", "ucuser": user, "uclimit": "500",
        "ucnamespace": "0", "ucprop": "title|timestamp", "ucend": since, "format": "json",
    }
    calls = 0
    while True:
        url = API + "?" + urllib.parse.urlencode(params)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as fh:
                    data = json.load(fh)
                break
            except Exception as exc:          # 429 and the like: back off rather than hammer
                if attempt == 2:
                    raise
                print(f"    {type(exc).__name__}: {exc}; waiting {20 * (attempt + 1)}s", flush=True)
                time.sleep(20 * (attempt + 1))
        calls += 1
        for c in data.get("query", {}).get("usercontribs", []):
            t = c.get("title", "")
            if t.startswith("Q"):
                out.setdefault(t, c.get("timestamp", ""))
        if "continue" not in data:
            break
        params.update(data["continue"])
        if calls % 20 == 0:
            print(f"    {user}: {calls} calls, {len(out):,} items so far", flush=True)
        time.sleep(PACE)
    print(f"  {user}: {len(out):,} distinct items in {calls} calls")
    return out


def main() -> int:
    since = SINCE
    args = sys.argv[1:]
    if "--since" in args:
        since = args[args.index("--since") + 1]
        if len(since) == 10:
            since += "T00:00:00Z"
    print(f"reading both accounts back to {since}")
    seen: dict[str, dict[str, str]] = {}
    for user in ACCOUNTS:
        for qid, ts in contributions(user, since).items():
            seen.setdefault(qid, {})[user] = ts
    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["qid", "accounts", "last_edit"])
        for qid in sorted(seen, key=lambda q: int(q[1:])):
            by = seen[qid]
            w.writerow(["wd:" + qid, "|".join(sorted(by)), max(by.values())])
    print(f"\n{len(seen):,} distinct items -> {OUT.relative_to(ROOT)}")
    both = sum(1 for v in seen.values() if len(v) > 1)
    print(f"  touched by both accounts: {both:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
