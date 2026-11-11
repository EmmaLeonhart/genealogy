"""QuickStatements batch adding `mul` labels to people in the mass copy.

Input: data_lake/downloads/masscopy_targets_*.csv (people whose label in a
non-Latin-script language is a verbatim copy of the English label).
Skips people that already have `mul`, and people the Gothic batches already
give a `mul` label (output/batch_summary.csv), so nothing is added twice.
Output: output/quickstatements/mul_masscopy_*.txt. Nothing is sent to Wikidata.

    python -m masscopy.build_mul
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHUNK = 5000


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    src = sorted((ROOT / "data_lake/downloads").glob("masscopy_targets_*.csv"))[-1]
    gothic_mul = set()
    summary = ROOT / "output/batch_summary.csv"
    if summary.exists():
        gothic_mul = {r["qid"] for r in csv.DictReader(open(summary, encoding="utf-8")) if r["mul_label_added"]}
    lines = []
    for r in csv.DictReader(open(src, encoding="utf-8")):
        if r["mul"] or r["qid"] in gothic_mul or not r["en"]:
            continue
        lines.append(f'{r["qid"]}\tLmul\t"{r["en"].replace(chr(34), chr(92) + chr(34))}"')
    out = ROOT / "output/quickstatements"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("mul_masscopy_*.txt"):
        old.unlink()
    for n in range(0, len(lines), CHUNK):
        (out / f"mul_masscopy_{n // CHUNK + 1:02d}.txt").write_text("\n".join(lines[n:n + CHUNK]) + "\n", encoding="utf-8")
    print(f"{len(lines)} mul labels ({len(gothic_mul)} already in the Gothic batches)")


if __name__ == "__main__":
    main()
