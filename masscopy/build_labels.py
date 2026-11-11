"""QuickStatements batches replacing mass-copied Latin names with labels in each
language's own script, for every language that has a writer in names/writers.py.

Input: data_lake/downloads/masscopy_targets_*.csv and masscopy_languages_*.csv.
Gothic is not built here (the Gothic batches in output/quickstatements/got_*
already cover it). Output: output/quickstatements/<lang>_masscopy_NN.txt and
output/masscopy_<lang>_summary.csv. Nothing is sent to Wikidata.

    python -m masscopy.build_labels            # all languages with a writer
    python -m masscopy.build_labels tt cu      # just these
"""
import csv
import sys
from pathlib import Path

from gothic.transliterate import pick_language
from names.writers import WRITERS

ROOT = Path(__file__).resolve().parent.parent
DL = ROOT / "data_lake/downloads"
CHUNK = 5000


def build(code, targets, languages):
    lines, summary, skipped = [], [], 0
    for r in targets:
        if code not in r["copied_languages"].split():
            continue
        name = r["mul"] or r["en"]
        lang = pick_language(languages.get(r["qid"], ()))
        try:
            label = WRITERS[code](name, lang)
        except ValueError:
            skipped += 1
            continue
        if not label.strip():
            skipped += 1
            continue
        lines.append(f'{r["qid"]}\tL{code}\t"{label}"')
        summary.append((r["qid"], name, label, lang))
    out = ROOT / "output/quickstatements"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob(f"{code}_masscopy_*.txt"):
        old.unlink()
    for n in range(0, len(lines), CHUNK):
        (out / f"{code}_masscopy_{n // CHUNK + 1:02d}.txt").write_text("\n".join(lines[n:n + CHUNK]) + "\n", encoding="utf-8")
    with open(ROOT / f"output/masscopy_{code}_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["qid", "name", f"new_{code}_label", "rules_language"])
        w.writerows(summary)
    return len(lines), skipped


def main(codes):
    sys.stdout.reconfigure(encoding="utf-8")
    targets = list(csv.DictReader(open(sorted(DL.glob("masscopy_targets_*.csv"))[-1], encoding="utf-8")))
    languages = {r["qid"]: set(r["langs"].split())
                 for r in csv.DictReader(open(sorted(DL.glob("masscopy_languages_*.csv"))[-1], encoding="utf-8"))}
    for code in codes or sorted(WRITERS):
        n, skipped = build(code, targets, languages)
        print(f"{code}: {n} labels, {skipped} skipped")


if __name__ == "__main__":
    main(sys.argv[1:])
