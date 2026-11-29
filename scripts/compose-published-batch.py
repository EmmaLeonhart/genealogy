# The one batch genealogy.order.life publishes (Emma, 2026-11-26: "there should be only one batch at all that's ever
# published"; 2026-11-28: Cometan brought into the pipeline as its one entry point, "the pipeline's otherwise
# identical"). Run by pipeline.yml after split-daily-batch.py --order:
#   reports/wikidata-corrections.txt (on top) + reports/wikidata-garborg-day-manual.txt (the day batch a person runs,
#   its FamilySearch people included by --order)  ->  reports/wikidata-published-batch.txt
# Every line is checked against Wikidata as it is now and dropped if already done (scripts/still_to_do.py; Emma,
# 2026-11-28: "any done tasks removed"); a correction found done leaves the corrections file for good.
#   PYTHONPATH= python scripts/compose-published-batch.py
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "reports" / "wikidata-corrections.txt"
DAY = ROOT / "reports" / "wikidata-garborg-day-manual.txt"
OUT = ROOT / "reports" / "wikidata-published-batch.txt"

still_to_do = runpy.run_path(str(ROOT / "scripts" / "still_to_do.py"))["still_to_do"]


def read(p):
    return [l for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith("#")] \
        if p.exists() else []


fix, fix_done = still_to_do(read(FIX))
FIX.write_text("".join(l + "\n" for l in fix), encoding="utf-8", newline="\n")
day, day_done = still_to_do(read(DAY))
OUT.write_text("\n".join(fix + day) + "\n", encoding="utf-8", newline="\n")
print(f"{OUT.name}: {len(fix)} correction lines ({fix_done} done, removed) + {len(day)} day-batch lines "
      f"({day_done} already done, dropped); {sum(1 for l in day if l == 'CREATE')} creations")
