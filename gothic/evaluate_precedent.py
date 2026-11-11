"""Score the transliterator against Gothic Wikipedia's own titles for people.

Run after changing the rules: python -m gothic.evaluate_precedent
Writes output/precedent_eval.csv and prints a summary.
"""
import csv
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from gothic.transliterate import to_gothic

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data_lake/downloads/gotwiki_people_and_names_titles.csv"
OUT = ROOT / "output/precedent_eval.csv"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    rows = list(csv.DictReader(open(SRC, encoding="utf-8")))
    OUT.parent.mkdir(exist_ok=True)
    scored = []
    for r in rows:
        en = r["en"]
        # Only plain modern names: Latin letters, no epithets like "the Great"/"of Essex"/numerals.
        if not en or re.search(r"\b(the|of|I|II|III|IV|V)\b", en) or not re.fullmatch(r"[A-Za-zÀ-ɏ'.\- ]+", en):
            continue
        try:
            ours = to_gothic(en)
        except ValueError:
            continue
        theirs = r["title"]
        strip_s = lambda s: " ".join(w[:-1] if w.endswith("𐍃") and len(w) > 2 else w for w in s.split())
        ratio = SequenceMatcher(None, ours, theirs).ratio()
        scored.append((en, theirs, ours, ours == theirs, strip_s(ours) == strip_s(theirs), round(ratio, 3)))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["english", "gothic_wikipedia", "ours", "exact", "exact_ignoring_final_s", "similarity"])
        w.writerows(scored)
    n = len(scored)
    exact = sum(s[3] for s in scored)
    exact_s = sum(s[4] for s in scored)
    mean = sum(s[5] for s in scored) / n
    print(f"{n} names compared; exact {exact} ({exact/n:.0%}); "
          f"exact ignoring -s {exact_s} ({exact_s/n:.0%}); mean character similarity {mean:.2f}")


if __name__ == "__main__":
    main()
