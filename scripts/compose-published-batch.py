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


def no_names(lines):
    """⛔ NO NAME ITEMS AND NO NAME LINKS (Emma, 2026-12-04): "I don't believe we should be creating any new names or
    surnames"; "don't link the names, because linking names gets attention I don't want." Drops every CREATE block
    that is not a person (P31 Q5): the family-name and given-name items. Drops every P734 (family name) and P735
    (given name) statement. The comments above a dropped CREATE go with it."""
    blocks, cur = [], []
    for l in lines:
        if l == "CREATE":
            blocks.append(cur)
            cur = [l]
        else:
            cur.append(l)
    blocks.append(cur)
    out, dropped = [], 0
    for b in blocks:
        if b and b[0] == "CREATE" and not any(l.split("\t")[1:3] == ["P31", "Q5"] for l in b if l.startswith("LAST\t")):
            dropped += 1
            continue
        out.extend(l for l in b if l.split("\t")[1:2] not in (["P734"], ["P735"]))
    return out, dropped


day, n_names = no_names(day)
print(f"name items dropped: {n_names}")
OUT.write_text("\n".join(fix + day) + "\n", encoding="utf-8", newline="\n")
print(f"{OUT.name}: {len(fix)} correction lines ({fix_done} done, removed) + {len(day)} day-batch lines "
      f"({day_done} already done, dropped); {sum(1 for l in day if l == 'CREATE')} creations")
