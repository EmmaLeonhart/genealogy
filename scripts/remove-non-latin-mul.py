#!/usr/bin/env python3
"""Replace the non-Latin mul labels with proper Latin ones, and remove the rest.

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

Emma, 2026-12-19, on seeing the first version clear them: "we just replace them with the
proper multi-language labels. Add proper multi-language labels and such for these items."
So a CJK mul label whose item already carries a Latin name in another slot takes that name;
only an item with no Latin form anywhere has its mul cleared. 38 of the 90 have one.

A relational en label ("Daughter of Fujiwara no Mototsugu, wife of ...") is not a name and is
never promoted into mul; those items are left for the per-case worklist instead.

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

REL = re.compile(r"^(wife|husband|daughter|son|mother|father|child|sister|brother|spouse)\b[,: ]"
                 r"|\b(wife|husband|daughter|son|mother|father|child|sister|brother|spouse) of\b", re.I)
PREFER = ("en", "en-us", "nl", "de", "fr", "sv", "es")

def main():
    replaced, cleared, aliases, mixed, skipped = [], [], [], [], []
    for f in sorted(glob.glob(str(ROOT / "reports" / "garborg-live-items-*.json"))):
        try: d = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        for it in (d.values() if isinstance(d, dict) else d):
            if not isinstance(it, dict): continue
            q = it.get("id") or it.get("qid") or ""
            L = it.get("labels", {}) or {}
            m = L.get("mul"); v = m.get("value") if isinstance(m, dict) else m
            if v and NON.search(v):
                if CYR.search(v) and LAT.search(v):
                    mixed.append((q, v))
                else:
                    cand = None
                    for lg in PREFER:
                        x = L.get(lg); xv = x.get("value") if isinstance(x, dict) else x
                        if xv and not NON.search(xv):
                            if REL.search(xv): continue
                            cand = xv; break
                    if cand: replaced.append((q, v, cand))
                    elif any((L.get(lg) or {}).get("value") for lg in PREFER): skipped.append((q, v))
                    else: cleared.append((q, v))
            for a in (it.get("aliases", {}) or {}).get("mul", []) or []:
                av = a.get("value") if isinstance(a, dict) else a
                if av and NON.search(av):
                    (mixed if (CYR.search(av) and LAT.search(av)) else aliases).append((q, av))
    lines  = [f'wd:{q}\tLmul\t"{new}"' for q, old, new in replaced]
    # ⛔ NEVER BLANK A mul LABEL. Emma, 2026-12-20: "these people need you know their actual fucking
    # mul labels in latin and not mass removal", and 2026-12-21, finding 49 Lmul "" lines still in
    # the published batch from THIS script. An item with a kanji mul is better off than one with
    # none: where no Latin reading can be had the label STAYS and the person is reported so a name
    # can be supplied. CLAUDE.md recorded this defect as fixed in build-label-repairs.py on
    # 2026-12-20; this generator kept it, which is why the composition now guards it too.
    CLEARED = ROOT / "reports" / "mul-labels-needing-a-latin-name.tsv"
    with open(CLEARED, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("qid\tcurrent_mul\n")
        for q, old in cleared:
            fh.write(f"wd:{q}\t{old}\n")
    lines += [f'-wd:{q}\tAmul\t"{v}"' for q, v in aliases]
    import sys as _s
    print(f"# {len(replaced)} mul labels replaced with the Latin name the item already carries", file=_s.stderr)
    print(f"# {len(cleared)} have no Latin form anywhere: label KEPT, listed in "
          f"reports/mul-labels-needing-a-latin-name.tsv for a name to be supplied", file=_s.stderr)
    print(f"# {len(skipped)} left for the worklist: their only Latin label is a relationship phrase", file=_s.stderr)
    print(f"# {len(aliases)} non-Latin mul aliases removed", file=_s.stderr)
    print(f"# {len(mixed)} mixed Latin-and-Cyrillic left alone, not a campaign", file=_s.stderr)
    if "--emit" in _s.argv:
        with open(FIX, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        print(f"{len(lines)} lines appended to {FIX}")
    else:
        for q, old, new in replaced[:8]: print(f'wd:{q}\tLmul\t"{new}"      (was "{old}")')
        print(f"... {len(lines)} lines in all; run with --emit")

if __name__ == "__main__":
    main()
