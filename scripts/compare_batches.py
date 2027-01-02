"""
The new daily batch against the old composer's, which is Emma's condition for deleting the old code.

Her words, in the queue item: "the old one keeps running until the new one's batch has been compared with it,
then its code is deleted." So this is not a diff of two files -- the two pick different people on different
days and always will -- it is a comparison of what each batch SAYS about a person it creates: which labels,
which descriptions, which identifiers, which relationships. A line the old one wrote and the new one does not
is either something she no longer wants or something the new one is missing, and the difference has to be
read person by person before either conclusion is safe.

    python scripts/compare_batches.py                      today's new batch against the last old one
    python scripts/compare_batches.py --old A --new B      two named files
Stdlib only. Reads files; writes reports/batch-comparison.md.
"""
import argparse
import collections
import datetime
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OLD_DEFAULT = REPORTS / "wikidata-garborg-day.txt"
OUT = REPORTS / "batch-comparison.md"
#: A QuickStatements v1 line is tab-separated: subject, property, value.
LINE = re.compile(r"^(LAST|Q\d+)\t([A-Za-z0-9]+)\t(.*)$")


def creations(path: Path) -> list[dict[str, list[str]]]:
    """Every CREATE in the file, as a mapping of property to its values, in order."""
    people, current = [], None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip("\n")
        if line.strip() == "CREATE":
            current = collections.defaultdict(list)
            people.append(current)
            continue
        m = LINE.match(line)
        if not m or current is None:
            continue
        subject, prop, value = m.groups()
        if subject == "LAST":
            current[prop].append(value)
    return [dict(p) for p in people]


def edits_on_existing(path: Path) -> collections.Counter:
    """Properties written onto items that already exist (a `Q123` subject, not `LAST`)."""
    c = collections.Counter()
    for raw in path.read_text(encoding="utf-8").splitlines():
        m = LINE.match(raw.rstrip("\n"))
        if m and m.group(1) != "LAST":
            c[m.group(2)] += 1
    return c


def coverage(people: list[dict[str, list[str]]]) -> collections.Counter:
    c = collections.Counter()
    for p in people:
        for prop in p:
            c[prop] += 1
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", default=str(OLD_DEFAULT))
    ap.add_argument("--new", default=str(REPORTS / f"daily-batch-{datetime.date.today():%Y-%m-%d}.txt"))
    args = ap.parse_args()
    old_p, new_p = Path(args.old), Path(args.new)
    for p in (old_p, new_p):
        if not p.exists():
            print(f"no {p}")
            return 1
    old, new = creations(old_p), creations(new_p)
    co, cn = coverage(old), coverage(new)
    props = sorted(set(co) | set(cn), key=lambda k: -(co[k] + cn[k]))
    rows = ["| property | old: people with it | % | new: people with it | % |",
            "| --- | ---: | ---: | ---: | ---: |"]
    for k in props:
        rows.append(f"| `{k}` | {co[k]} | {co[k] * 100 // max(len(old), 1)}% | "
                    f"{cn[k]} | {cn[k] * 100 // max(len(new), 1)}% |")
    only_old = [k for k in props if co[k] and not cn[k]]
    only_new = [k for k in props if cn[k] and not co[k]]
    eo, en = edits_on_existing(old_p), edits_on_existing(new_p)
    text = f"""# The new daily batch against the old composer's batch

Emma's condition for deleting the old code: "the old one keeps running until the new one's batch has been
compared with it, then its code is deleted." Written by `scripts/compare_batches.py`.

    old   {old_p.name}   {len(old)} people created, {sum(eo.values())} edits on existing items
    new   {new_p.name}   {len(new)} people created, {sum(en.values())} edits on existing items

The two pick different people on different days, so this compares what each batch SAYS about a person it
creates, not which people it chose.

{chr(10).join(rows)}

**Only the old batch writes: {', '.join('`' + k + '`' for k in only_old) or 'nothing'}.**

**Only the new batch writes: {', '.join('`' + k + '`' for k in only_new) or 'nothing'}.**
"""
    OUT.write_text(text, encoding="utf-8")
    print(f"old {old_p.name}: {len(old)} created, {sum(eo.values())} edits on existing")
    print(f"new {new_p.name}: {len(new)} created, {sum(en.values())} edits on existing")
    print("only old:", ", ".join(only_old) or "nothing")
    print("only new:", ", ".join(only_new) or "nothing")
    print(f"-> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
