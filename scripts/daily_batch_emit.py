"""
Write the day's picked people as QuickStatements -- the emission step of the rebuilt pipeline.

`daily_batch_pick.py` chooses the fifty; this turns them into lines. It writes a file and sends nothing:
every edit goes through QuickStatements in the browser, with Run, and a separate decision of hers.

What it reuses rather than rewrites, deliberately:

  * **`life_description` is imported from `build-garborg-day.py`.** ⛔ The description logic is FROZEN
    (Emma, 2026-09-28): a description is the deduplication key, so Wikibase refuses a second item only when
    the label AND description both match, and on 2026-09-27 the same 136 people were created twice because
    the wording changed between builds. Improving it IS the defect. So the new emitter must produce the
    same bytes as the old one, which means calling the same function, not a tidier copy of it.
  * **The bans are asked before anything is written** (`batch_bans.Bans`), not filtered out afterwards.

What it enforces:

  * **A FamilySearch id on every creation** (Emma, 2026-12-06): "A FamilySearch ID is necessary for every
    single creation. Everything needs a FamilySearch ID". The id is looked up through the person's
    authority UUID, so a Geni-keyed record gets the FamilySearch id of the same PERSON. Anyone without one
    is dropped here, with their names written to `reports/daily-batch-familysearch-wanted.tsv`, rather than
    emitted and dropped later by `compose-published-batch.py`.
  * **`Lmul` is never blank** (Emma, 2026-12-20): "these people need you know their actual fucking mul
    labels in latin and not mass removal". A person with no Latin label is dropped, never given `Lmul ""`.
  * `mul` is categorically Latin, so a label carrying any non-Latin letter is not written.

    python scripts/daily_batch_emit.py                    reports/daily-batch-<date>.txt
    python scripts/daily_batch_emit.py --pick <file>      another pick

Stdlib only.
"""
import csv
import datetime
import importlib.util
import os
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch_bans import Bans                                    # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
PICK = REPORTS / "daily-batch-pick.tsv"
LABELS = REPORTS / "derived-labels.csv"
FACTS = REPORTS / "derived-facts.csv"
PLACES = REPORTS / "derived-places.csv"
FAMILY = REPORTS / "derived-family.csv"
WANTED = REPORTS / "daily-batch-familysearch-wanted.tsv"
#: ⛔ WHERE THE AUTHORITY TABLES ARE. They live in the order.life repo, beside this one on Emma's machine.
#: In Actions that repo is checked out INSIDE the workspace, so `ROOT.parent` is wrong there and the path
#: is taken from `AUTHORITY_DIR` instead. Both repos are public; the tables are not secret.
AUTHORITY_DIR = Path(os.environ.get("AUTHORITY_DIR") or (ROOT.parent / "order.life" / "authority"))
AUTHORITY_TREE = AUTHORITY_DIR / "tree-individuals.tsv.gz"
AUTHORITY_PEOPLE = AUTHORITY_DIR / "individuals.tsv"


def life_description():
    """The frozen description function, from the generator that owns it."""
    spec = importlib.util.spec_from_file_location("bgd", Path(__file__).parent / "build-garborg-day.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.life_description


# ⛔ The `mul` guard is imported, not written again. `docs/rules/names.md` § *A GUARD IN ONE EMITTER IS
# NOT A GUARD*: "rules live in `namemodel`". The copy that stood here tested `"LATIN" in
# unicodedata.name(ch)`, which PASSES fullwidth Latin letters (`ｆｕｌｌｗｉｄｔｈ`) because their names
# merely contain the word -- so this emitter would have written a `mul` label that
# `build-mul-labels.py` refuses. Proven by hand on 2027-01-01 before it was replaced.
from namemodel import is_latin  # noqa: E402


def read_rows(path: Path, keys: set[str], want: tuple[str, ...]) -> dict[str, dict[str, str]]:
    csv.field_size_limit(10 ** 8)
    out: dict[str, dict[str, str]] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            k = (row.get("geni_id") or "").strip()
            if k in keys:
                out[k] = {c: (row.get(c) or "").strip() for c in want if c in row} or dict(row)
    return out


def identifiers(keys: set[str]) -> dict[str, dict[str, str]]:
    """`{record key: {familysearch, geni, uuid}}`, resolved through the authority UUID.

    The whole point of the keying: a FamilySearch-keyed record and a Geni-keyed record of one person share
    a UUID, so either can be given the other's identifier, and neither is created twice.
    """
    import gzip
    uuid_of: dict[str, str] = {}
    with gzip.open(AUTHORITY_TREE, "rt", encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 3 and p[0] in keys:
                uuid_of[p[0]] = p[2]
    want = set(uuid_of.values())
    by_uuid: dict[str, dict[str, str]] = {}
    with AUTHORITY_PEOPLE.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if row["uuid"] in want:
                by_uuid[row["uuid"]] = row
    out = {}
    for k in keys:
        u = uuid_of.get(k, "")
        row = by_uuid.get(u, {})
        fs = next((x.strip() for x in (row.get("familysearch") or "").split("|") if x.strip()), "")
        if not fs and k.startswith("FS"):
            raw = k[2:]
            fs = raw[:4] + "-" + raw[4:] if len(raw) > 4 else raw
        geni = next((x.strip() for x in (row.get("geni") or "").split("|") if x.strip()), "")
        if not geni and not k.startswith("FS") and k.isdigit():
            geni = k
        out[k] = {"uuid": u, "familysearch": fs, "geni": geni}
    return out


def main() -> int:
    args = sys.argv[1:]
    pick_path = Path(args[args.index("--pick") + 1]) if "--pick" in args else PICK
    with pick_path.open(encoding="utf-8") as fh:
        picked = [r for r in csv.DictReader(fh, delimiter="\t")]
    keys = {(r.get("geni_id") or "").strip() for r in picked}
    keys.discard("")
    print(f"{len(keys)} people picked, from {pick_path.name}")

    bans = Bans()
    if not bans.available:
        sys.exit("the dated do-not-edit list is not readable: refusing to write a batch")

    ids = identifiers(keys)
    labels = read_rows(LABELS, keys, ("geni_id", "qid", "label_mul", "label_en"))
    facts = read_rows(FACTS, keys, ())
    places = read_rows(PLACES, keys, ("geni_id", "birth_place", "death_place"))
    family = read_rows(FAMILY, keys, ("geni_id", "father", "father_qid", "mother", "mother_qid"))
    describe = life_description()

    lines: list[str] = []
    wanted: list[tuple[str, str]] = []
    no_label, emitted = 0, 0
    for r in picked:
        k = (r.get("geni_id") or "").strip()
        lab = labels.get(k, {})
        mul = lab.get("label_mul") or lab.get("label_en") or ""
        fs = ids.get(k, {}).get("familysearch", "")
        if not fs:
            wanted.append((k, mul))
            continue
        if not mul or not is_latin(mul):
            no_label += 1
            continue
        desc = describe(facts.get(k), places.get(k)) or ""
        lines.append("CREATE")
        lines.append(f'LAST\tLmul\t"{mul}"')
        if desc:
            lines.append(f'LAST\tDen\t"{desc}"')
        lines.append("LAST\tP31\tQ5")
        lines.append(f'LAST\tP2889\t"{fs}"')
        if ids[k].get("geni"):
            lines.append(f'LAST\tP2600\t"{ids[k]["geni"]}"')
        # Links only to a parent who already has an item: a statement goes in when BOTH ends have a QID,
        # and two people created in one batch cannot point at each other.
        fam = family.get(k, {})
        for prop, col in (("P22", "father_qid"), ("P25", "mother_qid")):
            q = (fam.get(col) or "").strip()
            q = q.split(" | ")[0].strip() if q else ""
            if q:
                q = q[3:] if q.startswith("wd:") else q
                allowed, blocked = bans.split([q])
                if allowed:
                    lines.append(f"LAST\t{prop}\t{q}")
        emitted += 1

    out = REPORTS / f"daily-batch-{datetime.date.today().isoformat()}.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with WANTED.open("w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["record_key", "label"])
        for row in wanted:
            w.writerow(row)
    print(f"  emitted:                              {emitted}")
    print(f"  dropped, no FamilySearch id:          {len(wanted)}  -> {WANTED.name}")
    print(f"  dropped, no Latin label (never blanked): {no_label}")
    print(f"  {len(lines)} lines -> {out.relative_to(ROOT)}")
    print("\n  ⛔ NOTHING IS SENT. Wikidata editing is blocked until 2027-01-06; this is a file.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
