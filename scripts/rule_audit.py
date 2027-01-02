"""
The inventory of this repo's rules, for the audit Emma asked for as the reform's first step.

Her words, in the queue item: "genealogy's CLAUDE.md and docs/rules, rule by rule, each marked enforced,
only written down or out of date, with counts and an example of each." This script does the mechanical
half -- finding every rule and where it lives -- so that the judgement half is a list to work through
rather than 6,915 lines to re-read. The verdicts are written by hand into the same file, one row at a time,
with the evidence that decided each.

A rule is a paragraph or bullet carrying ⛔, which is how this repo marks one, plus the bold-led bullets of
the rule pages. The first sentence is the rule's name; the rest stays in the file it came from.

    python scripts/rule_audit.py            refresh reports/rule-audit.tsv, keeping every verdict
Stdlib only.
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "rule-audit.tsv"
SOURCES = ["CLAUDE.md"] + [f"docs/rules/{n}" for n in (
    "ci-and-pipeline.md", "collector-and-browser.md", "corpus-and-tree.md",
    "names.md", "wikidata-editing.md", "working-here.md")]
COLUMNS = ["id", "file", "line", "rule", "verdict", "count", "example", "evidence"]
#: The three verdicts she asked for, plus the empty one meaning nobody has looked yet.
VERDICTS = ("", "enforced", "written down only", "out of date")


def rules(path: Path):
    """Every ⛔ rule in the file: its line number and its first sentence."""
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if "⛔" not in line:
            continue
        text = line.split("⛔", 1)[1].strip()
        text = re.sub(r"[*_`]+", "", text).strip()
        if not text:
            continue
        first = re.split(r"(?<=[.!?])\s", text)[0].strip()
        yield i, (first[:300] or text[:300])


def main() -> int:
    kept: dict[str, dict[str, str]] = {}
    if OUT.exists():
        with OUT.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                kept[row["id"]] = row
    rows = []
    for name in SOURCES:
        p = ROOT / name
        if not p.exists():
            continue
        for line_no, text in rules(p):
            rid = f"{Path(name).stem}:{line_no}"
            old = kept.get(rid, {})
            rows.append({
                "id": rid, "file": name, "line": str(line_no), "rule": text,
                "verdict": old.get("verdict", ""), "count": old.get("count", ""),
                "example": old.get("example", ""), "evidence": old.get("evidence", ""),
            })
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    judged = sum(1 for r in rows if r["verdict"])
    print(f"{len(rows)} rules -> {OUT.relative_to(ROOT)}")
    print(f"  judged so far: {judged}  ({len(rows) - judged} to go)")
    for v in VERDICTS[1:]:
        n = sum(1 for r in rows if r["verdict"] == v)
        if n:
            print(f"    {v}: {n}")
    by_file = {}
    for r in rows:
        by_file[r["file"]] = by_file.get(r["file"], 0) + 1
    for f, n in sorted(by_file.items(), key=lambda kv: -kv[1]):
        print(f"  {n:4} {f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
