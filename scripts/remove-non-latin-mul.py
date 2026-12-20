#!/usr/bin/env python3
"""Remove the mul labels and aliases that are not in Latin script.

Emma, 2026-12-19: "mul labels in cjk are not allowed lol. Only in latin. Should be removed.
This is probably a serious issue. of the mul labels being made in cjk and the 'rule' refusing
to remove them or change them. The concept of the two worlds is being treated wrong."

She was correcting this session, which had refused to touch them by citing the kanji-signal
rule. That rule says a kanji ja label marks a Sinosphere name and that its ja/zh/ko labels are
not ours to edit. It says nothing about mul, and mul is categorically Latin: "any letter from
any script should stop it from going through" (2026-09-21). The two are different worlds and
this session ran them together.

is_latin in build-mul-labels.py stops new ones and the last non-Latin mul we emitted was
2026-10-20, but nothing ever repaired what was already live: 90 labels and 191 aliases.

Mixed Latin-and-Cyrillic labels are left out. There are 622 of them, they are a known
population, and the rule is that they are not a campaign and the label-agreement machinery
resolves them.

    python scripts/remove-non-latin-mul.py           # preview
    python scripts/remove-non-latin-mul.py --emit    # append to reports/wikidata-corrections.txt
"""
from __future__ import annotations
import glob, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIX = ROOT / "reports" / "wikidata-corrections.txt"
LATIN = r"\x00-\x7F\u00C0-\u024F\u1E00-\u1EFF\u2000-\u206F"
NON = re.compile(f"[^{LATIN}]")
CYR = re.compile(r"[\u0400-\u04FF]")
LAT = re.compile(r"[A-Za-z]")

def main():
    labels, aliases, mixed = [], [], []
    for f in sorted(glob.glob(str(ROOT / "reports" / "garborg-live-items-*.json"))):
        try: d = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        for it in (d.values() if isinstance(d, dict) else d):
            if not isinstance(it, dict): continue
            q = it.get("id") or it.get("qid") or ""
            m = (it.get("labels", {}) or {}).get("mul")
            v = m.get("value") if isinstance(m, dict) else m
            if v and NON.search(v):
                (mixed if (CYR.search(v) and LAT.search(v)) else labels).append((q, v))
            for a in (it.get("aliases", {}) or {}).get("mul", []) or []:
                av = a.get("value") if isinstance(a, dict) else a
                if av and NON.search(av):
                    (mixed if (CYR.search(av) and LAT.search(av)) else aliases).append((q, av, "A"))
    lines = [f'wd:{q}\tLmul\t""' for q, v in labels]
    lines += [f'-wd:{q}\tAmul\t"{v}"' for q, v, _ in aliases]
    print(f"# {len(labels)} non-Latin mul labels cleared, {len(aliases)} non-Latin mul aliases removed",
          file=sys.stderr)
    print(f"# {len(mixed)} mixed Latin-and-Cyrillic left alone, by the rule that they are not a campaign",
          file=sys.stderr)
    if "--emit" in sys.argv:
        with open(FIX, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        print(f"{len(lines)} lines appended to {FIX}")
    else:
        for l in lines[:10]: print(l)
        print(f"... {len(lines)} lines in all; run with --emit to append them")

if __name__ == "__main__":
    main()
