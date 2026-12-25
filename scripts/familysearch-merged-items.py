"""Which people in familysearch-missing.tsv have been merged into another item on Wikidata since we last looked.

    python scripts/familysearch-merged-items.py      ->  reports/familysearch-merged-items.tsv  (dead, live)

Read-only: asks Wikidata 50 items at a time, ten seconds apart; about an hour for 20,000.
A first argument Q... starts again from that item. familysearch-missing.py reads the result, so that a
merged item counts as the person it was merged into, not as somebody without a FamilySearch id.
"""
import json, os, sys, time, urllib.request

sys.stdout.reconfigure(encoding="utf-8")
OUT = "reports/familysearch-merged-items.tsv"
found = {}
if os.path.exists(OUT):
    found = dict(l.rstrip("\n").split("\t") for l in open(OUT, encoding="utf-8").readlines()[1:])
ask = [l.split("\t")[0][3:] for l in open("reports/familysearch-missing.tsv", encoding="utf-8")][1:]
if len(sys.argv) > 1:
    ask = ask[ask.index(sys.argv[1]):]
ask, failed, i = [q for q in ask if "wd:" + q not in found], 0, 0
while i < len(ask):
    url = "https://www.wikidata.org/w/api.php?action=wbgetentities&props=info&format=json&ids=" + "|".join(ask[i:i + 50])
    try:
        got = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "genealogy-reader/1.0"}), timeout=60))
        items = got["entities"]
    except Exception as e:  # said out loud, and asked again: an item not looked up is not "not merged"
        failed += 1
        print("failed at", ask[i], repr(e), flush=True)
        if failed == 3:
            sys.exit("three failures in a row: stopped; start again with " + ask[i])
        time.sleep(180)
        continue
    failed = 0
    for q in ask[i:i + 50]:
        e = items.get(q, {})
        if e.get("id", q) != q:
            found["wd:" + q] = "wd:" + e["id"]
    i += 50
    time.sleep(10)
    with open(OUT, "w", encoding="utf-8", newline="\n") as out:
        out.write("dead\tlive\n")
        out.writelines(f"{a}\t{b}\n" for a, b in sorted(found.items(), key=lambda t: int(t[0][4:])))
print("asked", len(ask), "merged", len(found))
