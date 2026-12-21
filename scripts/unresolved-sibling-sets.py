"""The sibling sets the exact-name matcher refuses, written out for a session to judge by hand.

    python scripts/unresolved-sibling-sets.py GED [GED ...]

⛔ WHY THIS IS A WORKSHEET AND NOT A WIDER MATCHER. The family-agreement matcher resolves a sibling
set only when the first given name matches EXACTLY and is unique on both sides. Her namosphere rule
says Johan, Hans, Jöns and Johannes are one name before 1900, so exact matching misses real pairs by
design -- and `reports/family-agreement-matcher.md` named "encode the namosphere rule" as the next
measurement. That was wrong. CLAUDE.md rules it twice, in the same words both times:

    ⛔ EUROPE IS ONE NAMOSPHERE ... A written principle for the session's own judgment, never code.
    ⛔ PRE-1900 EUROPEANS: THE NAME OUTWEIGHS THE YEAR ... never a script rule.

and gives the reason (Emma, 2026-10-04): "once it becomes code, it suddenly gets applied in areas
that it wasn't designed for." Her ranking of who decides an identity, the same day: the automatic
walk is "by far the worst", a deck is second worst, and the session reading the evidence itself is
best.

So this script proposes nothing and decides nothing. It writes out each unresolved case with the
evidence a session needs -- the GEDCOM sibling set, the candidate items, their labels and their
dates -- and the session records a verdict and its reason, one case at a time.
"""
import collections, io, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "rootsmagic-monitor"))
from gedcom_diff import parse, year  # noqa: E402


def given(text):
    if not text:
        return ""
    parts = [w for w in text.split("/")[0].replace(",", " ").split() if w]
    return parts[0].casefold() if parts else ""


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    geds = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not geds:
        print(__doc__)
        return 1

    fs_to_qid, qid_to_fs = {}, {}
    for line in open(ROOT / "out/wikidata/p2889-all.tsv", encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 2 and p[0].startswith("wd:Q"):
            fs_to_qid.setdefault(p[1], p[0])
            qid_to_fs.setdefault(p[0], p[1])

    # Both label files, the same as the matcher: garborg-live-labels.tsv is only what this account
    # has edited, and without candidate-labels.tsv most candidates printed here as "?".
    # ⛔ THE WORKSHEET FALLS BACK TO ANY LANGUAGE; THE MATCHER MUST NOT. A candidate printed with no
    # name gets refused by whoever reads the page -- wd:Q21106446 was refused that way on
    # 2026-12-21 and is Mechthild von Kiew, labelled in German, with exactly the stated parents. So
    # here the order is mul, then en, then whatever language the item does have: a reader can judge
    # Mechthild against Mechtild, and judging that is hers. The matcher keeps to mul and en on
    # purpose, because matching a name ACROSS languages is the namosphere judgment her rules place
    # with the session and never in code.
    label, fallback = {}, {}
    for name in ("reports/garborg-live-labels.tsv", "reports/candidate-labels.tsv",
                 "reports/candidate-labels-more.tsv"):
        path = ROOT / name
        if not path.exists():
            continue
        for line in open(path, encoding="utf-8"):
            c = line.rstrip("\n").split("\t")
            if len(c) >= 3 and c[0].startswith("wd:Q") and c[2]:
                if c[1] == "mul" or (c[1] == "en" and c[0] not in label):
                    label[c[0]] = c[2]
                elif c[1] != "-":
                    fallback.setdefault(c[0], f"{c[2]} [{c[1]}]")
    for q, v in fallback.items():
        label.setdefault(q, v)

    # ⛔ A CASE THE MATCHER NOW SETTLES IS NOT AN UNRESOLVED CASE. With the labels in place it
    # proposes 280, many of them families this worksheet was still listing, and a worksheet that
    # asks a session to re-judge what the script already answers wastes the reading.
    settled_fs, refused_items = set(), set()   # refused_items: refused OR spent
    # A verdict a session already recorded is settled too, however it was reached. Every
    # reports/sibling-verdicts-*.tsv counts, including the REFUSED rows: a case refused by hand on
    # stated grounds is not waiting to be judged again, it has been judged and the answer was no.
    for vf in sorted(ROOT.glob("reports/sibling-verdicts-*.tsv")):
        with open(vf, encoding="utf-8") as f:
            next(f, None)
            for line in f:
                c = line.rstrip("\n").split("\t")
                if len(c) >= 3 and c[0] not in ("", "(none)"):
                    settled_fs.update(c[0].split("+"))
                # ⛔ AN ITEM A VERDICT ALREADY GAVE TO SOMEONE IS NOT A FREE CANDIDATE EITHER.
                # Measured 2026-12-21: 17 families came back on the list offering an item that a
                # hand verdict had already assigned to one of their OTHER children -- wd:Q720262
                # offered beside Rollo when it belongs to his brother Thorir, wd:Q135528860 beside
                # Vigdís when it belongs to Helga. All 17 of 17 checked were that. One item is one
                # person, so a verdict spends it; excluding only the refused ones left every
                # assigned item on offer to the next sibling along, which is the original bug in a
                # third guise.
                if len(c) >= 3 and c[2] in ("REFUSED", "same"):
                    refused_items.add(c[1])
    proposals = ROOT / "reports/family-agreement-proposals.tsv"
    if proposals.exists():
        with open(proposals, encoding="utf-8") as f:
            next(f, None)
            for line in f:
                c = line.rstrip("\n").split("\t")
                if c and c[0]:
                    settled_fs.add(c[0])
                    # ⛔ A PROPOSAL SPENDS ITS ITEM TOO. Measured 2026-12-21: wd:Q6219132 Ulf
                    # Gudmarsson was still offered to three other children of Gudmar Magnusson
                    # although the matcher had already proposed it for LZ6T-9S4. Excluding only the
                    # person left the item free, which is the same spent-item bug the hand verdicts
                    # already had.
                    if len(c) > 1 and c[1].startswith("wd:Q"):
                        refused_items.add(c[1])

    by_parents = collections.defaultdict(list)
    with open(ROOT / "out/wikidata/relations.tsv", encoding="utf-8") as f:
        next(f)
        for line in f:
            c = line.rstrip("\n").split("\t")
            if len(c) < 3 or not c[0].startswith("wd:Q"):
                continue
            for fa in [x for x in c[1].split("|") if x]:
                for mo in [x for x in c[2].split("|") if x]:
                    by_parents[(fa, mo)].append(c[0])

    cases = []
    for ged in geds:
        people, fams = parse(ged)
        byx = {p["x"]: p for p in people.values()}
        for fam in fams:
            fa_x, mo_x = fam.get("HUSB"), fam.get("WIFE")
            kids = [c for c in fam.get("CHIL", []) if c in byx]
            if not fa_x or not mo_x or fa_x not in byx or mo_x not in byx or len(kids) < 2:
                continue
            fa_q = fs_to_qid.get(byx[fa_x]["fs"] or "")
            mo_q = fs_to_qid.get(byx[mo_x]["fs"] or "")
            if not fa_q or not mo_q:
                continue
            cands = [c for c in by_parents.get((fa_q, mo_q), []) if qid_to_fs.get(c) is None]
            cands = [c for c in cands if c not in refused_items]
            if not cands:
                continue
            unknown = [k for k in kids if not fs_to_qid.get(byx[k]["fs"] or "")
                       and (byx[k]["fs"] or "") not in settled_fs]
            if not unknown:
                continue
            # Only the cases the exact test could not settle: no unique exact name pairing.
            settled = {given(byx[k]["name"]) for k in unknown} & {given(label.get(c, ""))
                                                                 for c in cands}
            if settled and len(unknown) == 1 and len(cands) == 1:
                continue
            cases.append({
                "father": f"{fa_q} {label.get(fa_q, '?')}",
                "mother": f"{mo_q} {label.get(mo_q, '?')}",
                "children": [(byx[k]["fs"], byx[k]["name"], byx[k]["birth"]) for k in unknown],
                "candidates": [(c, label.get(c, "?")) for c in cands],
                "ged": os.path.basename(ged)})

    cases.sort(key=lambda c: (len(c["children"]) + len(c["candidates"]), c["father"]))
    out = ROOT / "reports/unresolved-sibling-sets.md"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Sibling sets the exact-name test refuses\n\n")
        f.write(f"{len(cases):,} families. Each is judged by a session reading the evidence, one "
                "at a time, under her namosphere and pre-1900 rules — never by a script.\n\n")
        for i, c in enumerate(cases, 1):
            f.write(f"## {i}. {c['father']} × {c['mother']}\n\n")
            f.write("Unidentified children in the GEDCOM:\n\n")
            for fs, nm, bi in c["children"]:
                f.write(f"- `{fs}` **{nm}**{(' — b. ' + bi) if bi else ''}\n")
            f.write("\nWikidata items with those parents and no FamilySearch id:\n\n")
            for q, lb in c["candidates"]:
                f.write(f"- `{q}` **{lb}**\n")
            f.write("\n**Verdict:** _(unjudged)_\n\n")
    print(f"{len(cases):,} unresolved families -> {out.relative_to(ROOT)}")
    size = collections.Counter(f"{len(c['children'])} children, {len(c['candidates'])} candidates"
                               for c in cases)
    for k, v in size.most_common(8):
        print(f"  {v:>4}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
