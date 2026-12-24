"""Bring out/wikidata/relations.tsv up to date for the items we have touched.

The file comes from the dump store (scripts/extract-wikidata-relations.py) and was last filled on 2026-09-09, before most of
the people we created. On 2026-12-24, 16,933 of 26,359 touched items without a FamilySearch id had no family in it while 193
of 200 sampled had one on Wikidata, so every matcher that reads it was blind to them. This asks the Wikidata Query Service
(read-only, 400 items a query, spaced) for the family links and Geni ids of the touched items, and replaces or adds their rows.
"""
import json
import re
import runpy
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "out" / "wikidata" / "relations.tsv"
PROPS = ["P22", "P25", "P40", "P26", "P3373", "P2600"]
QUERY = ("SELECT ?i ?p ?v WHERE { VALUES ?i { %s } VALUES ?p { " + " ".join("wdt:" + p for p in PROPS) + " } ?i ?p ?v }")


def ask(ids):
    body = urllib.parse.urlencode({"query": QUERY % " ".join("wd:" + q for q in ids)}).encode()
    req = urllib.request.Request("https://query.wikidata.org/sparql", data=body, headers={
        "User-Agent": "genealogy-reader/1.0", "Accept": "application/sparql-results+json"})
    for _ in range(4):
        try:
            return json.load(urllib.request.urlopen(req, timeout=90))["results"]["bindings"]
        except urllib.error.HTTPError as e:
            if e.code not in (429, 502, 503, 504):
                raise
            wait = int(e.headers.get("Retry-After") or 30) + 10
            print(e.code, "waiting", wait, flush=True)
            time.sleep(wait)
    sys.exit("the query service kept refusing; nothing written")


def main():
    touched = sorted(q for q in runpy.run_path(str(ROOT / "scripts" / "familysearch-family-match.py"), run_name="lib")["touched"]
                     if re.fullmatch(r"Q\d+", q))
    rows = {}
    for i in range(0, len(touched), 400):
        for b in ask(touched[i:i + 400]):
            q, p, v = (b[k]["value"].rsplit("/", 1)[-1] for k in "ipv")
            if p == "P2600" or re.fullmatch(r"Q\d+", v):
                rows.setdefault(q, {}).setdefault(p, set()).add(v if p == "P2600" else "wd:" + v)
        time.sleep(2)
    line = {q: "\t".join(["wd:" + q] + [";".join(sorted(r.get(p, ()))) for p in PROPS]) for q, r in rows.items()}
    old = DEST.read_text(encoding="utf-8").rstrip("\n").split("\n")
    changed, out = 0, []
    for text in old:
        new = line.pop(text.split("\t", 1)[0][3:], None)
        changed += new is not None and new != text
        out.append(text if new is None else new)
    DEST.write_text("\n".join(out + sorted(line.values())) + "\n", encoding="utf-8", newline="\n")
    print(f"touched {len(touched):,}; rows changed {changed:,}, added {len(line):,}")


if __name__ == "__main__":
    main()
