"""Build QuickStatements batches: Gothic-script `got` labels and missing `mul`
labels for people, family names and given names.

Input: data_lake/downloads/got_targets_people_names_*.csv (from gothic/qlever.sh).
Output: output/quickstatements/*.txt (5,000 lines each), output/batch_summary.csv,
output/skipped.csv. Nothing is sent to Wikidata.

    python -m gothic.build_batches
"""
import csv
import sys
from collections import Counter
from pathlib import Path

from gothic.transliterate import pick_language, to_gothic

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
CHUNK = 5000


def is_gothic(s):
    return any(0x10330 <= ord(c) <= 0x1034F for c in s)


def qs_string(s):
    return '"' + s.replace('"', '\\"') + '"'


def plan(rows, languages=None):
    """Yield (qid, got_label, mul_label_or_None, lang) or ('skip', qid, reason, got).

    languages maps qid -> set of ISO 639-1 codes (citizenship official
    languages, name language, native language); it picks the spelling rules.
    """
    languages = languages or {}
    seen = set()
    for r in rows:
        qid = r["i"].rsplit("/", 1)[1]
        if qid in seen:  # items with two qualifying P31 values appear twice
            continue
        seen.add(qid)
        got, mul, en = r["got"], r["mul"], r["en"]
        if is_gothic(got):
            yield ("skip", qid, "already Gothic script", got)
            continue
        if got != mul and got != en:
            yield ("skip", qid, "got label differs from mul and en; review by hand", got)
            continue
        lang = pick_language(languages.get(qid, ()))
        try:
            gothic = to_gothic(got, lang)
        except ValueError:
            yield ("skip", qid, "not a Latin-script name", got)
            continue
        if not is_gothic(gothic):
            yield ("skip", qid, "no letters to transliterate", got)
            continue
        yield (qid, gothic, None if mul else got, lang)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    src = sorted((ROOT / "data_lake/downloads").glob("got_targets_people_names_*.csv"))[-1]
    rows = list(csv.DictReader(open(src, encoding="utf-8")))
    lang_src = sorted((ROOT / "data_lake/downloads").glob("got_targets_languages_*.csv"))
    languages = {}
    if lang_src:
        for r in csv.DictReader(open(lang_src[-1], encoding="utf-8")):
            languages[r["i"].rsplit("/", 1)[1]] = set(r["langs"].split())
    qs_dir = OUT / "quickstatements"
    qs_dir.mkdir(parents=True, exist_ok=True)
    for old in qs_dir.glob("*.txt"):
        old.unlink()
    lines, summary, skipped, reasons = [], [], [], Counter()
    for p in plan(rows, languages):
        if p[0] == "skip":
            _, qid, reason, got = p
            skipped.append((qid, got, reason))
            reasons[reason] += 1
            continue
        qid, gothic, add_mul, lang = p
        lines.append(f"{qid}\tLgot\t{qs_string(gothic)}")
        if add_mul:
            lines.append(f"{qid}\tLmul\t{qs_string(add_mul)}")
        summary.append((qid, gothic, add_mul or "", lang))
    for n in range(0, len(lines), CHUNK):
        (qs_dir / f"got_names_{n // CHUNK + 1:02d}.txt").write_text("\n".join(lines[n:n + CHUNK]) + "\n", encoding="utf-8")
    with open(OUT / "batch_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["qid", "new_got_label", "mul_label_added", "rules_language"])
        w.writerows(summary)
    with open(OUT / "skipped.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["qid", "current_got_label", "reason"])
        w.writerows(skipped)
    mul_adds = sum(1 for s in summary if s[2])
    print(f"source {src.name}: {len(summary)} got labels, {mul_adds} mul additions, "
          f"{len(lines)} QuickStatements lines in {len(list(qs_dir.glob('*.txt')))} files")
    for reason, n in reasons.most_common():
        print(f"  skipped {n}: {reason}")


if __name__ == "__main__":
    main()
