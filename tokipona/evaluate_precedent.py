"""Score the Toki Pona name converter against existing `jan ...` labels on Wikidata.

Run after changing the rules: python -m tokipona.evaluate_precedent
Writes output/tok_precedent_eval.csv and prints a summary.
"""
import csv
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from tokipona.transliterate import to_toki_pona

ROOT = Path(__file__).resolve().parent.parent
SRC = sorted((ROOT / "data_lake/downloads").glob("tok_people_names_precedent_*.csv"))[-1]
OUT = ROOT / "output/tok_precedent_eval.csv"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    scored = []
    for r in csv.DictReader(open(SRC, encoding="utf-8")):
        name = r["mul"] or r["en"]
        if not r["type"].endswith("/Q5") or not r["tok"].startswith("jan ") or not name:
            continue
        try:
            ours = to_toki_pona(name, person=True)
        except ValueError:
            continue
        theirs = r["tok"]
        # Precedent often keeps only one part of the name (jan Loka for Lorca).
        word_hits = sum(1 for w in ours.split()[1:] if w in theirs.split()[1:])
        scored.append((name, theirs, ours, ours == theirs, word_hits,
                       round(SequenceMatcher(None, ours, theirs).ratio(), 3)))
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["name", "existing_tok", "ours", "exact", "matching_words", "similarity"])
        w.writerows(scored)
    n = len(scored)
    exact = sum(s[3] for s in scored)
    some = sum(1 for s in scored if s[4])
    print(f"{n} people compared; exact {exact} ({exact/n:.0%}); at least one name word "
          f"identical {some} ({some/n:.0%}); mean similarity {sum(s[5] for s in scored)/n:.2f}")


if __name__ == "__main__":
    main()
