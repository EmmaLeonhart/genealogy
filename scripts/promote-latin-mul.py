#!/usr/bin/env python3
"""Fill an empty mul slot with the Latin name the item already carries.

Emma, 2026-12-19: "the Latin names are always promoted." Said while asking that the pipeline
correct the items Quesotiotyo has been editing, "and put them in place relatively quickly."

mul is the person's name in Latin script, and an item that has a perfectly good Latin label in
en or another Latin-script language while mul sits empty is carrying that name in one language
instead of all of them. Of the 111 items in our area he touched, 64 had no mul at all.

A Sinosphere person is NOT skipped. An earlier version of this script skipped 910 of them by
reading the kanji signal as covering mul, and Emma corrected it (2026-12-19): the two worlds are
about ja, zh, ko and the internal pan-CJK label, which is applied literally to Japanese and
Chinese and transliterated into Korean. The problem the rule was written for is the opposite
direction, "the multi-language label derived from English in Latin characters was being
katakanized or transliterated into Chinese". mul itself is Latin for everybody: "Kanji in
multi-language labels is strictly wrong, and every multi-language label that exists in kanji
needs to go into Latin."

Never overwrites: an existing mul belongs to whoever wrote it, by the rule that Wikidata's label
beats ours. Never promotes a relationship phrase, which is not a name. Never promotes a
non-Latin string, mul being categorically Latin.

    python scripts/promote-latin-mul.py           # preview
    python scripts/promote-latin-mul.py --emit    # append to reports/wikidata-corrections.txt
"""
from __future__ import annotations
import glob, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIX = ROOT / "reports" / "wikidata-corrections.txt"
LATIN = r"\x00-\x7F\u00C0-\u024F\u1E00-\u1EFF\u2000-\u206F"
NON = re.compile(f"[^{LATIN}]")
REL = re.compile(r"^(wife|husband|daughter|son|mother|father|child|sister|brother|spouse)\b[,: ]"
                 r"|\b(wife|husband|daughter|son|mother|father|child|sister|brother|spouse) of\b", re.I)
TITLE = re.compile(r"\b(Lord|Lady|Sir|King|Queen|Earl|Duke|Duchess|Count|Countess|Baron|Markgraf"
                   r"|Prince|Princess|Bishop|Abbot) of\b", re.I)
HAN = re.compile(r"[\u3400-\u4DBF\u4E00-\u9FFF\uF900-\uFAFF]")
PREFER = ("en", "en-us", "nl", "de", "fr", "sv", "es", "da", "no", "fi")

def main():
    lines, no_latin, already, sino = [], 0, 0, 0
    for f in sorted(glob.glob(str(ROOT / "reports" / "garborg-live-items-*.json"))):
        try: d = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        for it in (d.values() if isinstance(d, dict) else d):
            if not isinstance(it, dict): continue
            q = it.get("id") or it.get("qid") or ""
            L = it.get("labels", {}) or {}
            m = L.get("mul"); mv = m.get("value") if isinstance(m, dict) else m
            if mv: already += 1; continue
            cand = None
            for lg in PREFER:
                x = L.get(lg); xv = x.get("value") if isinstance(x, dict) else x
                if xv and not NON.search(xv) and not REL.search(xv) and not TITLE.search(xv):
                    cand = xv; break
            if cand: lines.append(f'wd:{q}\tLmul\t"{cand}"')
            else: no_latin += 1
    print(f"# {already} items already have a mul label, left alone", file=sys.stderr)
    print(f"# {len(lines)} empty mul slots filled from a Latin name on the item", file=sys.stderr)
    print(f"# {no_latin} empty with no Latin name to promote", file=sys.stderr)
    print(f"# {sino} skipped as Sinosphere: a kanji ja label means no label edit at all", file=sys.stderr)
    if "--emit" in sys.argv:
        with open(FIX, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        print(f"{len(lines)} lines appended to {FIX}")
    else:
        for l in lines[:6]: print(l)
        print(f"... run with --emit to append all {len(lines)}")

if __name__ == "__main__":
    main()
