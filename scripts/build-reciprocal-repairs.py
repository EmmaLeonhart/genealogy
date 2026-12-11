"""Write the missing other half of every one-way relationship between items we may edit.

Emma, 2026-12-10: *"Fix that one thing with the pipeline to make it so that the cross links are
actually being properly done."*

## WHY THERE ARE ONE-WAY LINKS AT ALL

Since 2026-11-28 `qs_v1.one_back_link_per_create` keeps ONE reciprocal `Q… P… LAST` per `CREATE`
block, because QuickStatements' new server sends every later `LAST` to the wrong item. Its
docstring says the dropped ones are *"written next build, as a statement whose two ends both have
a QID always is"*. Nothing wrote them: a created person with two siblings got one sibling back, and
the rest stayed one-way on Wikidata. Measured 2026-12-10: seven people created from FamilySearch
name `Q142308835` as their sibling, and `Q142308835` names none of them.

## WHAT THIS DOES

Reads the items of `out/wikidata/edit-universe.json` (the universe and one step beyond it: the only
items an edit may land on) LIVE from Wikidata, and for every `a P b` among them whose inverse is
not on `b`, writes `b P' a` with the same reference the forward statement carries:

    P22 / P25 (a's father / mother is b)  ->  b P40 a
    P40 (a's child is b)                  ->  b P22 a or b P25 a, by a's sex (unknown: nothing)
    P26, P3373                            ->  the same property back

A parent goes on a child that has no parent of that kind yet only (`P22`/`P25` are single-valued).
A live check, unlike the removed `build-missing-reciprocals.py`, which re-asserted the whole tree.
Siblings are held to `SIBLING_CAP` a run, like every other sibling emitter.

Writes `reports/wikidata-reciprocal-repairs.qs`; the pipeline appends it to the manual half and the
day file, before the locality gate and the order pass.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNIVERSE = ROOT / "out" / "wikidata" / "edit-universe.json"
OUT = ROOT / "reports" / "wikidata-reciprocal-repairs.qs"
API = "https://www.wikidata.org/w/api.php"
MALE, FEMALE = "Q6581097", "Q6581072"
SIBLING_CAP = 60
#: The reference properties a reciprocal copies from its forward statement.
REF_PROPS = ("P2600", "P2889")


def _values(entity, prop):
    out = []
    for c in ((entity or {}).get("claims") or {}).get(prop, []):
        if c.get("rank") == "deprecated":
            continue
        v = (((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {})
        if isinstance(v, dict) and v.get("id"):
            out.append((v["id"], c))
    return out


def _ref(claim):
    """The forward statement's first Geni or FamilySearch reference, as QuickStatements text."""
    for r in claim.get("references") or []:
        for p in REF_PROPS:
            for s in (r.get("snaks") or {}).get(p, []):
                v = (s.get("datavalue") or {}).get("value")
                if isinstance(v, str):
                    return f'\tS{p[1:]}\t"{v}"'
    return ""


def repairs(entities):
    """`[(subject, prop, value, ref)]`: the missing halves among `entities` (qid -> entity)."""
    out, seen, sibs = [], set(), 0
    for a in sorted(entities):
        ea = entities[a]
        sex = next((v for v, _c in _values(ea, "P21")), None)
        for prop in ("P22", "P25", "P40", "P26", "P3373"):
            for b, claim in _values(ea, prop):
                eb = entities.get(b)
                if eb is None:
                    continue                      # outside what an edit may touch
                if prop in ("P22", "P25"):
                    back = "P40"
                elif prop == "P40":
                    back = {MALE: "P22", FEMALE: "P25"}.get(sex)
                    if not back:
                        continue                  # unknown sex is no father or mother
                    if _values(eb, back):
                        continue                  # single-valued and already set
                else:
                    back = prop
                if any(v == a for v, _c in _values(eb, back)):
                    continue                      # already two-way
                key = (b, back, a)
                if key in seen:
                    continue
                if back == "P3373":
                    if sibs >= SIBLING_CAP:
                        continue
                    sibs += 1
                seen.add(key)
                out.append((b, back, a, _ref(claim)))
    return out


def fetch(qids):
    ua = f"order.life genealogy reciprocal repairs ({os.environ.get('BOT_CONTACT', 'bot')})"
    out = {}
    qids = sorted(qids)
    for i in range(0, len(qids), 50):
        q = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]),
                                    "props": "claims", "format": "json"})  # a read: maxlag is for edits
        req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": ua})
        # A maxlag answer is "come back later", never an empty result: wait it out (as the API
        # asks), and stop on any other error rather than writing a file that silently says nothing.
        for _attempt in range(10):
            data = json.load(urllib.request.urlopen(req, timeout=120))
            if (data.get("error") or {}).get("code") != "maxlag":
                break
            time.sleep(max(5, float(data["error"].get("lag") or 5)))
        if "error" in data:
            raise SystemExit(f"Wikidata API error: {data['error'].get('code')} {data['error'].get('info')}")
        for k, e in (data.get("entities") or {}).items():
            if "missing" not in e and "redirects" not in e:
                out[k] = e
        time.sleep(1)
    return out


def main():
    if not UNIVERSE.exists():
        print("no edit universe; nothing to repair")
        OUT.write_text("", encoding="utf-8")
        return 0
    u = json.loads(UNIVERSE.read_text(encoding="utf-8"))
    qids = {x.removeprefix("wd:") for k in ("universe", "one_step") for x in (u.get(k) or [])}
    entities = fetch(qids)
    rows = repairs(entities)
    # Bare, like every batch file at this point of the pipeline: the namespacing step adds `wd:`
    # later, and the order pass (qs_v1.parse) refuses a prefixed subject (run 48737853032).
    lines = [f"{s}\t{p}\t{v}{ref}" for s, p, v, ref in rows]
    OUT.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8", newline="\n")
    by = {}
    for _s, p, _v, _r in rows:
        by[p] = by.get(p, 0) + 1
    print(f"reciprocal repairs: {len(rows)} missing halves among {len(entities)} items {by}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
