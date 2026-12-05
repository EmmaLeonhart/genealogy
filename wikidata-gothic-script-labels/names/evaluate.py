"""Score a script writer against existing native-script labels of English speakers.

    python -m names.evaluate tt

Reads data_lake/downloads/precedent_<lang>_english_speakers_*.csv (people from
US/UK/CA/AU/NZ whose <lang> label differs from English), writes
output/precedent_eval_<lang>.csv and prints a summary.
"""
import csv
import sys
from difflib import SequenceMatcher
from pathlib import Path

from names.writers import WRITERS

ROOT = Path(__file__).resolve().parent.parent


def main(lang):
    sys.stdout.reconfigure(encoding="utf-8")
    src = sorted((ROOT / "data_lake/downloads").glob(f"precedent_{lang}_english_speakers_*.csv"))[-1]
    write = WRITERS[lang]
    rows, scored = list(csv.DictReader(open(src, encoding="utf-8"))), []
    for r in rows:
        try:
            ours = write(r["en"], "en")
        except ValueError:
            continue
        theirs = r["l"]
        words = sum(1 for w in ours.split() if w in theirs.split())
        scored.append((r["en"], theirs, ours, ours == theirs, words,
                       round(SequenceMatcher(None, ours.lower(), theirs.lower()).ratio(), 3)))
    out = ROOT / f"output/precedent_eval_{lang}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["english", "existing", "ours", "exact", "matching_words", "similarity"])
        w.writerows(scored)
    n = len(scored)
    print(f"{lang}: {n} compared; exact {sum(s[3] for s in scored)} ({sum(s[3] for s in scored)/n:.0%}); "
          f"a word identical {sum(1 for s in scored if s[4])} ({sum(1 for s in scored if s[4])/n:.0%}); "
          f"mean similarity {sum(s[5] for s in scored)/n:.2f}")


if __name__ == "__main__":
    main(sys.argv[1])
