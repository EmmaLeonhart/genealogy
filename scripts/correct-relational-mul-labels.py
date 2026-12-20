#!/usr/bin/env python3
"""The mul labels that name a relative instead of the person, as a worklist.

Quesotiotyo undid one of our edits on 2026-12-20 with the summary "those are her husband's
given names", and Emma read his run of label fixes as good will: "a lot of the issues here are
really old pipeline things that I think were fixed, but imo looks like good will to make our
pipeline actively correct these things" (2026-12-19).

mul is the person's name. A relationship phrase belongs in en/ja/zh/ko on an NN person, which
is deliberate here (Emma, 2026-10-03), so those are left alone; 923 en and 391 en-us rows are
the intended labels and not defects. What is categorically wrong is a relationship phrase
sitting in mul, which is 21 live rows.

It does NOT propose the replacement. A first version of this script derived one from the
wording and was wrong in both directions: "Per father of Kerstin" would have lost the name Per,
while "ANDERS, wife of Anders Vang" would have KEPT a label that is the husband's name on the
wife, which is the very defect being corrected. This project already rules that each identity
case is the session's own reading of the evidence and that such a principle is never turned
into code, so the column is left for a person to fill. There are 43 of them.
Nothing here touches a Sinosphere item: the 95 non-Latin mul labels are Chinese empresses,
and a kanji signal means no label edit in any language.

    python scripts/correct-relational-mul-labels.py > reports/relational-mul-labels.tsv
"""
from __future__ import annotations
import csv, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
LIVE = ROOT / "reports" / "garborg-live-labels.tsv"
FIX = ROOT / "reports" / "wikidata-corrections.txt"
REL = re.compile(r"^(wife|husband|daughter|son|mother|father|child|sister|brother|spouse)\b[,: ]"
                 r"|\b(wife|husband|daughter|son|mother|father|child|sister|brother|spouse) of\b", re.I)
KIND = re.compile(r"\b(wife|husband|daughter|son|mother|father|child|sister|brother|spouse)\b", re.I)

def main():
    csv.field_size_limit(10 ** 7)
    w = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    w.writerow(["qid", "live_mul_label", "relation_word", "decided_mul", "note"])
    n = 0
    for r in csv.DictReader(open(LIVE, encoding="utf-8"), delimiter="\t"):
        if r["lang"] != "mul" or not r["label"] or not REL.search(r["label"]): continue
        k = KIND.search(r["label"])
        w.writerow([r["qid"], r["label"], (k.group(1).lower() if k else ""), "", ""])
        n += 1
    print(f"# {n} live mul labels carry a relationship phrase. Fill decided_mul per case: the",
          file=sys.stderr)
    print("# person's own name where the label gives one, NN where the name shown belongs to the relative.",
          file=sys.stderr)

if __name__ == "__main__":
    main()
