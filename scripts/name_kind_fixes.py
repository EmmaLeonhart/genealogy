# A given-name statement (P735) that points at a family-name item, corrected by the pipeline wherever it is on
# Wikidata. Emma, 2026-12-15: "corrects every single wrong joseph statement like that across all of wikidata of putting
# the surname into the given name thing", "maintaining the sourcing and everything"; 2026-12-16: "I wanted it to be a
# part of the pipeline" (the 2026-12-15 fix of 8 items was run by hand instead; it stays). Run by pipeline.yml before
# compose-published-batch.py:
#   reports/name-kind-fixes.tsv (wrong item -> right item)  ->  swaps appended to reports/wikidata-corrections.txt
# Each live P735 = wrong becomes two lines: add P735 = right with the same qualifiers and the first reference, and
# remove P735 = wrong. compose's still_to_do drops them once Wikidata shows them done. A statement with a qualifier or
# reference value this cannot write is left alone and printed, so nothing is removed without its sourcing.
# The table holds only what she asked for (Joseph); the other wrong-kind names found on 2026-12-15
# (reports/joseph-fix/plan-wrong-kind-2026-12-15.csv) are hers to add.
#   python scripts/name_kind_fixes.py
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / "reports" / "name-kind-fixes.tsv"
FIX = ROOT / "reports" / "wikidata-corrections.txt"
API = "https://www.wikidata.org/w/api.php"
UA = {"User-Agent": "genealogy-name-kind-fixes/1.0 (github.com/EmmaLeonhart/genealogy; read-only lookups)"}


def _get(params):
    url = f"{API}?{urllib.parse.urlencode(params)}"
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60))


def table():
    """[(wrong, right)] as bare Qn, from the tab-separated table (wd:Qn stored, # comments)."""
    out = []
    for line in TABLE.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#") or line.startswith("wrong\t"):
            continue
        f = line.split("\t")
        out.append((f[0].replace("wd:", ""), f[1].replace("wd:", "")))
    return out


def holders(wrong):
    """Every item with a P735 statement whose value is `wrong`, across Wikidata (search index, all pages)."""
    found, offset = [], 0
    while True:
        r = _get({"action": "query", "list": "search", "srsearch": f"haswbstatement:P735={wrong}", "srlimit": "500",
                  "sroffset": str(offset), "srnamespace": "0", "format": "json"})
        found += [h["title"] for h in r.get("query", {}).get("search", [])]
        if "continue" not in r:
            return found
        offset = r["continue"]["sroffset"]
        time.sleep(1)


def value(snak):
    """A snak's value in QuickStatements v1 form, or None if this cannot write it."""
    if snak.get("snaktype") != "value":
        return None
    dv = snak["datavalue"]
    t, v = dv["type"], dv["value"]
    if t == "wikibase-entityid" and v.get("entity-type") == "item":
        return f"Q{v['numeric-id']}"
    if t == "string":
        return '"' + v.replace('"', '\\"') + '"'
    if t == "time":
        return f"{v['time']}/{v['precision']}"
    if t == "monolingualtext":
        return f'{v["language"]}:"{v["text"]}"'
    return None


def swap(qid, claim, wrong, right):
    """The two lines for one statement, or None when a qualifier or reference cannot be carried over."""
    parts = [qid, "P735", right]
    for p in claim.get("qualifiers-order", []):
        for s in claim["qualifiers"][p]:
            v = value(s)
            if v is None:
                return None
            parts += [p, v]
    refs = claim.get("references", [])
    if refs:
        ref = refs[0]
        for p in ref.get("snaks-order", []):
            for s in ref["snaks"][p]:
                v = value(s)
                if v is None:
                    return None
                parts += ["S" + p[1:], v]
    return ["\t".join(parts), f"-{qid}\tP735\t{wrong}"]


def lines_for(entities, wrong, right):
    out, skipped = [], []
    for qid, e in sorted(entities.items()):
        for c in e.get("claims", {}).get("P735", []):
            dv = c["mainsnak"].get("datavalue", {}).get("value", {})
            if dv.get("id") != wrong:
                continue
            got = swap(qid, c, wrong, right)
            if got is None:
                skipped.append(qid)
            else:
                out += got
    return out, skipped


def fetch(qids):
    out = {}
    for k in range(0, len(qids), 50):
        r = _get({"action": "wbgetentities", "ids": "|".join(qids[k:k + 50]), "props": "claims", "format": "json"})
        out.update({q: e for q, e in r.get("entities", {}).items() if "missing" not in e})
        time.sleep(1)
    return out


def main():
    try:
        new = []
        for wrong, right in table():
            qids = holders(wrong)
            got, skipped = lines_for(fetch(qids), wrong, right) if qids else ([], [])
            print(f"{wrong} -> {right}: {len(qids)} holders, {len(got) // 2} swaps"
                  + (f", left alone (a value it cannot write): {' '.join(skipped)}" if skipped else ""))
            new += got
    except Exception as e:   # a failed read writes nothing; the next run tries again
        print(f"name_kind_fixes: no change ({e})")
        return
    wd = lambda l: "\t".join(f.replace("Q", "wd:Q", 1) if f.lstrip("-").startswith("Q") and f.lstrip("-")[1:].isdigit()
                             else f for f in l.split("\t"))
    have = FIX.read_text(encoding="utf-8").splitlines() if FIX.exists() else []
    add = [wd(l) for l in new if wd(l) not in have]
    if add:
        FIX.write_text("".join(l + "\n" for l in have + add), encoding="utf-8", newline="\n")
    print(f"{FIX.name}: {len(add)} lines added")


if __name__ == "__main__":
    main()
