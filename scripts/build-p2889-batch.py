#!/usr/bin/env python3
"""Turn the family-agreement proposals into QuickStatements, each one CITING its inference.

⛔ WHY THE CITATION (Emma, 2026-12-21): "Maybe you could somehow give a citation to the thing,
saying which individuals the inference was based off of. That actually might be a relatively useful
thing to add to the IDs. In addition to the subject named as ... a lot of names on Wikidata do
this, where they give a citation to some kind of inference for how they know what the last name
is."

So every statement carries:
  P1810  subject named as   -- the name the record itself uses
  S3452  inferred from      -- THE PARENT ITEMS the identity was inferred from, which is the whole
                               evidence: both parents identified (or one), and the given name
                               unique among the siblings on both sides.

P3452 is Wikidata's own reference property for exactly this: "used in references when information
was not stated directly about the subject, but can be inferred". P887 "based on heuristic" is left
OFF on purpose -- the closest existing heuristic items are "inferred from person's given name"
(Q69652498) and "inferred from family name" (Q105846476), and neither describes agreement of
parentage. Inventing a value would misdescribe the method; a proper heuristic item can be created
later if she wants one.

⛔ THIS WRITES A FILE AND SENDS NOTHING. Every edit goes through QuickStatements in her browser
(CLAUDE.md), and nothing here is run without her word.
"""
import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

PROTECTED = {"Q140568870", "Q141224814", "Q141223923", "Q141318957"}

#: ⛔ A SPECIFIC CASE, HELD BY NAME, NOT A RULE. Read 2026-12-21: KZCR-M22 "Erik Turesson Bielke"
#: proposes wd:Q132083397 "Erik Stensson (Bielke)". Given name and family agree and the patronymic
#: does not -- Ture against Sten is two different fathers -- so under her namosphere rule, where the
#: patronymic is part of the name, this one is not settled and does not go out with the rest.
HELD_BY_HAND = {
    ("KZCR-M22", "Q132083397"): "patronymic disagrees: Turesson against Stensson",
    # Found 2026-12-21 when Emma asked about Charles's ids; scripts/check-p2889-dates.py compares the years.
    ("G6JF-SVL", "Q546611"): "another Charles: born 876, died 877, against 847 to 866 (a younger half-brother)",
    ("P9H2-V4X", "Q16573125"): "Gudrod Halfdansson born 555 against 738",
    # Found 2026-12-24 by comparing the batch files: the item has another, better id in p2889-one-parent.qs.
    ("G6N4-N96", "Q141497502"): "a sister of the same name, born 1833, died 1834, against 1843 to 1888 (LCWK-YGF)",
    ("GRZY-DSM", "Q5854197"): "Herbrand Hildibrandsson, a brother; the item is Vigbrand (LTFX-V8V)",
    ("2CY9-JD8", "Q141450280"): "born 1662: that is wd:Q141560090, not Lars Larsen Skartveit born 1659",
    # Found 2026-12-25 by comparing each id's recorded name with the item's (parents agree, the person does not).
    ("GNXS-JPD", "Q141611143"): "Katarina, a sister; the item is Ogmund Sigurdsson",
    ("P94B-PNW", "Q141532466"): "Torleif Benkestok, a brother; the item is Anders",
    ("L3SC-2X6", "Q141655573"): "Per, born 1559; the item is Ommund Kristofferson, born 1624",
    ("PN9J-H8H", "Q141585233"): "Valdemar, a brother; the item is Bekka Lauritsdatter Erga, born 1894",
    ("L1ZD-83W", "Q141633292"): "Kristoffer, 1628 to 1706, a brother; the item is Torstein, 1632 to 1688",
    ("LBX2-2RS", "Q329848"): "Torleiv Breidskjegg, a brother; the item is Eystein Meyla",
    ("LL47-WZ7", "Q141611069"): "Thorberg Flatabø, another husband of Sigrid; the item is Sigurd Guttormson Galte",
    ("GK63-9B6", "Q141500677"): "Heinrich Stromer, son of Sebald and father of Beatrix; the item is Gerhard von Reichenbach",
    ("P6MV-2JW", "Q141636870"): "merged on FamilySearch into Childebrand III, the father; the item is Thierry (PV9D-HQM)",
}


def blocked_items() -> dict[str, str]:
    """research/data/wikidata-do-not-edit.tsv: items no batch may touch before their date."""
    out: dict[str, str] = {}
    path = ROOT.parent / "research/data/wikidata-do-not-edit.tsv"
    if not path.exists():
        return out
    for line in open(path, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        c = line.rstrip("\n").split("\t")
        if c and c[0]:
            out[c[0].replace("wd:", "")] = c[1] if len(c) > 1 else "?"
    return out


def read_and_held() -> dict[tuple[str, str], str]:
    """Pairs held in familysearch-family-match.tsv with a birth or death more than 10 years apart.

    Found 2026-12-24: wd:Q141442978 Karin Andersdotter (1730-1816) was proposed as LR8D-W6W, a sister
    who was born and died in 1731. A child who died young often has a sibling of the same name.
    """
    out: dict[tuple[str, str], str] = {}
    path = ROOT / "reports/familysearch-family-match.tsv"
    if not path.exists():
        return out
    for line in open(path, encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        if c[0] != "hold" or len(c) < 13:
            continue
        for ours, theirs in ((c[6], c[11]), (c[7], c[12])):
            years = [int(y) for y in ours.split(";") if y.strip().isdigit()]
            if years and theirs.strip().isdigit() and min(abs(y - int(theirs)) for y in years) > 10:
                out[(c[8], c[3].replace("wd:", ""))] = f"years more than 10 apart: {ours} against {theirs}"
    return out


def main() -> int:
    src = sys.argv[1] if len(sys.argv) > 1 else "reports/family-agreement-proposals.tsv"
    out_path = ROOT / (sys.argv[2] if len(sys.argv) > 2 else "reports/p2889-identifications.qs")
    rows = list(csv.DictReader(open(ROOT / src, encoding="utf-8"), delimiter="\t"))
    new = [r for r in rows if not r["known_qid"]]
    blocked, dropped, lines = blocked_items(), [], []
    held = read_and_held() | HELD_BY_HAND
    for r in new:
        q = r["proposed_qid"].replace("wd:", "")
        if q in PROTECTED:
            dropped.append((q, "the owner's or her family's item"))
            continue
        if q in blocked:
            dropped.append((q, f"on the do-not-edit list until {blocked[q]}"))
            continue
        if (r["fs_id"], q) in held:
            dropped.append((q, held[(r["fs_id"], q)]))
            continue
        name = (r["name"] or "").strip().replace('"', "'")
        parts = [q, "P2889", f'"{r["fs_id"]}"']
        if name:
            parts += ["P1810", f'"{name}"']
        for parent in (r["father_qid"], r["mother_qid"]):
            if parent and parent.startswith("wd:Q"):
                parts += ["S3452", parent.replace("wd:", "")]
        lines.append("\t".join(parts))
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{len(new)} new identities in {src}")
    print(f"{len(lines)} statements written to {out_path.relative_to(ROOT)}")
    if dropped:
        print(f"DROPPED {len(dropped)}:")
        for q, why in dropped:
            print(f"  wd:{q} -- {why}")
    else:
        print("dropped 0: none protected, none on the do-not-edit list")
    print("\nNothing is sent. Every edit goes through QuickStatements in her browser, on her word.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
