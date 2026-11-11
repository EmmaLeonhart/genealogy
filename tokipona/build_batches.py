"""Build QuickStatements batches adding Toki Pona `tok` labels to people.

Target set (assumption recorded in INTENT.md until the user decides): the
people (Q5) in the Gothic target set that have no `tok` label yet. Family- and
given-name items are left out (their existing tok labels are plain copies;
NEEDS-DECISION). Nothing is sent to Wikidata.

    python -m tokipona.build_batches
"""
import csv
import sys
from pathlib import Path

from gothic.transliterate import pick_language
from tokipona.transliterate import to_toki_pona

ROOT = Path(__file__).resolve().parent.parent
DL = ROOT / "data_lake/downloads"
OUT = ROOT / "output"
CHUNK = 5000


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    targets = list(csv.DictReader(open(sorted(DL.glob("got_targets_people_names_*.csv"))[-1], encoding="utf-8")))
    has_tok = {r["i"] for r in csv.DictReader(open(sorted(DL.glob("tok_people_names_precedent_*.csv"))[-1], encoding="utf-8"))}
    languages = {r["i"]: set(r["langs"].split())
                 for r in csv.DictReader(open(sorted(DL.glob("got_targets_languages_*.csv"))[-1], encoding="utf-8"))}
    lines, summary, seen, skipped = [], [], set(), 0
    for r in targets:
        uri = r["i"]
        if not r["type"].endswith("/Q5") or uri in has_tok or uri in seen:
            continue
        seen.add(uri)
        name = r["mul"] or r["en"]
        if not name:
            skipped += 1
            continue
        lang = pick_language(languages.get(uri, ()))
        try:
            tok = to_toki_pona(name, person=True, lang=lang)
        except ValueError:
            skipped += 1
            continue
        if tok == "jan ":
            skipped += 1
            continue
        qid = uri.rsplit("/", 1)[1]
        lines.append(f'{qid}\tLtok\t"{tok}"')
        summary.append((qid, name, tok, lang))
    qs_dir = OUT / "quickstatements"
    qs_dir.mkdir(parents=True, exist_ok=True)
    for old in qs_dir.glob("tok_*.txt"):
        old.unlink()
    for n in range(0, len(lines), CHUNK):
        (qs_dir / f"tok_people_{n // CHUNK + 1:02d}.txt").write_text("\n".join(lines[n:n + CHUNK]) + "\n", encoding="utf-8")
    with open(OUT / "tok_batch_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["qid", "name", "new_tok_label", "rules_language"])
        w.writerows(summary)
    print(f"{len(lines)} tok labels in {-(-len(lines) // CHUNK)} files; {skipped} skipped (no name or non-Latin)")


if __name__ == "__main__":
    main()
