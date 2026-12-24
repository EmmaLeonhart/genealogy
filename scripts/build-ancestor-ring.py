"""One of Emma's ancestors per run (Emma, 2026-12: "One of my ancestors gets created every single run, with a rule being
basically that we create them to fill out fully, each generation as it goes up").

`reports/ancestor-ring.tsv` lists her ancestors who have no Wikidata item, lowest generation first, father before mother,
each read by hand first ("We're also doing a review first"). `hold` says why a row must not be created yet. This writes the
first person who has no item, is not held, and whose child has one, to `reports/ancestor-ring-today.txt`, with a link to the
child and to the spouse where they have an item. A held person stops the ring from going up a generation only for their own
parents (their child has no item). compose-published-batch.py puts the block in the published batch.
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import wikidata_lockout  # noqa: E402

RING = ROOT / "reports" / "ancestor-ring.tsv"
IDS = ROOT / "out" / "wikidata" / "p2889-all.tsv"
OUT = ROOT / "reports" / "ancestor-ring-today.txt"
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
SEX = {"M": "wd:Q6581097", "F": "wd:Q6581072"}


def date(text):
    """`20 MAR 1784` or `1784` as a QuickStatements date; anything less certain (ABT, BEF) gives none."""
    m = re.fullmatch(r"(?:(?:(\d{1,2}) )?([A-Z]{3}) )?(\d{4})", (text or "").strip())
    if not m or (m[2] and m[2] not in MONTHS):
        return ""
    month = MONTHS.index(m[2]) + 1 if m[2] else 0
    return f"+{m[3]}-{month:02d}-{int(m[1] or 0):02d}T00:00:00Z/{11 if m[1] else 10 if m[2] else 9}"


def block(row, qid):
    fs, src = row["fs_id"], f'S2889\t"{row["fs_id"]}"'
    child, spouse = qid.get(row["child_fs"]), qid.get(row["spouse_fs"])
    out = ["CREATE", f'LAST\tLmul\t"{row["name"]}"', f'LAST\tLen\t"{row["name"]}"', "LAST\tP31\twd:Q5",
           f"LAST\tP21\t{SEX[row['sex']]}", f'LAST\tP2889\t"{fs}"\tP1810\t"{row["name"]}"']
    for prop, col in (("P569", "birth"), ("P570", "death")):
        if date(row[col]):
            out.append(f"LAST\t{prop}\t{date(row[col])}\t{src}")
    out.append(f"LAST\tP40\t{child}\t{src}")
    if spouse:
        out.append(f"LAST\tP26\t{spouse}\t{src}")
    out.append(f"{child}\t{'P22' if row['sex'] == 'M' else 'P25'}\tLAST\t{src}")
    if spouse:
        out.append(f"{spouse}\tP26\tLAST\t{src}")
    return out


def pick(rows, qid):
    """The first row to create: no item yet, not held, and the child has an item that may be edited."""
    for row in rows:
        child = qid.get(row["child_fs"])
        if row["fs_id"] in qid or row["hold"].strip() or not child:
            continue
        lines = block(row, qid)
        if not any(wikidata_lockout.touches_protected(l.replace("wd:", "")) for l in lines):
            return row, lines
    return None, []


def main():
    qid = {}
    for line in IDS.read_text(encoding="utf-8").splitlines():
        q, _, fs = line.partition("\t")
        if q.startswith("wd:Q") and fs:
            qid.setdefault(fs, q)
    rows = list(csv.DictReader(RING.open(encoding="utf-8"), delimiter="\t"))
    row, lines = pick(rows, qid)
    OUT.write_text("".join(l + "\n" for l in lines), encoding="utf-8", newline="\n")
    left = [r for r in rows if r["fs_id"] not in qid]
    print(f"ancestor ring: {len(left)} of {len(rows)} without an item, {sum(bool(r['hold'].strip()) for r in left)} held; "
          + (f"this run {row['name']} {row['fs_id']}" if row else "nobody this run"))


if __name__ == "__main__":
    main()
