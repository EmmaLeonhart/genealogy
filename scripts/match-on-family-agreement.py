#!/usr/bin/env python3
"""Propose FamilySearch-to-Wikidata identities from family agreement, and score the proposals.

Her method, 2026-12-09, after the positional walk failed: *"first a ground-truth set (items that
already carry both P2600 and P2889); measure any matcher on it, precision first, and read its
failures by hand before it is used ... match only on family agreement (the same parents, or a
spouse and children already identified), never on position."*

So this matcher proposes an identity for a FamilySearch person ONLY when both of their parents are
already identified with Wikidata items, and exactly one Wikidata item has that pair as its P22 and
P25. One candidate or none: an ambiguous pair proposes nothing.

    python scripts/match-on-family-agreement.py GEDCOM [GEDCOM ...]

Scores itself on the ground truth, which costs nothing extra: where the proposed person's own
FamilySearch id is already stated on some Wikidata item, the answer is known, so the proposal is
right or wrong with no judgement involved. Precision is printed first because that is the number
she asked for, and because a wrong identity writes false family links onto a real item, which
CLAUDE.md ranks worse than a duplicate.

Writes `reports/family-agreement-proposals.tsv` (every proposal, scored where scorable) and
`reports/family-agreement-failures.tsv` (the wrong ones, for reading by hand, which is the step
her method requires before any of this is used).

Reads only. Nothing goes to Wikidata without her explicit go-ahead.
"""

from __future__ import annotations

import collections
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "rootsmagic-monitor"))
import namemodel as _nm  # noqa: E402
from gedcom_diff import parse  # noqa: E402

#: With --all-siblings the sole-child gate is lifted, which is how the 48.3% was measured.
STRICT_OFF = False
#: With --by-name the sole-child gate is lifted too, but a sibling set is resolved by NAME instead
#: of by position. Emma, 2026-12-09, is the rule this follows: match only on family agreement,
#: never on position. A name is not a position, so telling two siblings apart by their names stays
#: inside that rule where "the second child on each side" never would.
#:
#: The test is deliberately the strictest one first, so it has a precision number before anything
#: looser is tried: the person's first given name must match the candidate's first given name
#: exactly (casefolded), AND be unique on both sides -- exactly one sibling in the GEDCOM family
#: carries it, and exactly one candidate item carries it. Where two brothers are both Johan,
#: nothing is proposed.
#:
#: Her namosphere rule (CLAUDE.md, 2026-10-04) says Johan/Hans/Johannes are ONE name before 1900,
#: so exact matching will miss real pairs. That is the point of measuring exact first: the variant
#: table is the next widening, and it gets its own number rather than being folded in here.
BY_NAME = False
#: Emma, 2026-12-21: attempt it with a single identified parent and see what comes out.
ONE_PARENT = False
#: where the proposals land; --out puts a separate run in its own file.
OUT_STEM = "reports/family-agreement"


#: ⛔ A PLACEHOLDER IS NOT A NAME. Measured 2026-12-21: `974L-PTT` "Unknown of Poland" was matched
#: to wd:Q75574614, whose own mul label is "unknown daughter" -- the word "unknown" agreeing with
#: the word "unknown". That is the nameless-against-nameless case refused by hand for the Ponthieu
#: family (both sides blank cannot identify anybody), and her own rule only makes an unnamed person
#: ONE person with a NAMED one, never with another unnamed one.
def patronymic_of(name: str) -> str:
    """The folded patronymic in `name`, or "" if it carries none namemodel recognises.

    Reuses `namemodel.is_patronymic` and `_patronymic_key` rather than adding a second parser:
    the key folds spelling apart (`Olson`/`Olsson`, `Ericsen`/`Eriksen`) and nothing further.
    """
    for tok in reversed((name or "").replace("/", " ").split()):
        if _nm.is_patronymic(tok):
            key = _nm._patronymic_key(tok)
            # ⛔ THE COMPARISON IS THE FATHER'S NAME, NOT THE TOKEN. Measured 2026-12-21: comparing
            # whole tokens refused Olof Olsson against Olof Olofsson and Margareta Nilsdotter
            # against Margareta Nilsson -- the SAME patronymic both times. CLAUDE.md already rules
            # that "the daughter and son forms are the same thing -- one category, not two", and
            # the sex of the bearer is the sex check's business, one block above. So strip the
            # suffix and keep the stem.
            # `tytar` and `poika` are the Finnish daughter and son words. They do NOT make the
            # Finnish and Swedish forms of one patronymic agree -- Pentintytar against Bengtsdotter
            # is Pentti against Bengt, one name in two languages, and no script can know that. That
            # is her namosphere rule, which is the session's own judgment and never code, so this
            # refusal WILL decline a true cross-language match. A refusal costs one proposal; a
            # wrong statement costs an item, so the trade is the right way round.
            for suf in ("sdttr", "sdtt", "sdtr", "doter", "dotir", "tytar", "poika", "son", "sen",
                        "syn", "sd", "sdr", "sdt", "s"):
                if key.endswith(suf) and len(key) > len(suf) + 1:
                    key = key[: -len(suf)]
                    break
            return key.rstrip("s")
    return ""


NOT_A_NAME = frozenset({
    "unknown", "unnamed", "nn", "n", "none", "private", "deceased", "infant", "child", "baby",
    "son", "daughter", "dau", "sons", "daughters", "filia", "filius", "fille", "fils", "tytar",
    "mr", "mrs", "miss", "lady", "lord", "of", "de", "van", "von",
})


def byname_disagrees(ged_name, wd_label):
    """True when both sides carry a byname past the given name and they share none.

    ⛔ INFORMATIONAL ONLY. THIS NEVER REFUSES A PROPOSAL. A byname that disagrees is not evidence
    of a different person: Montdidier, Ramerupt and Roucy are one comital family, and two of the
    twelve sampled new identities on 2026-12-21 paired correctly across exactly that difference.
    Her namosphere rule is explicit that fuzzy text comparison calls one person two when nothing in
    the name disagrees, and refusing on a byname would be that mistake in code. The matcher tests
    only the first given name, so a byname difference is invisible to it; this column makes it
    visible to whoever reads the row, and changes nothing.
    """
    def tail(text):
        parts = [w.strip(",.'\"") for w in text.replace("/", " ").split()]
        return {w.casefold() for w in parts[1:] if len(w) > 2}
    a, b = tail(ged_name or ""), tail(wd_label or "")
    return bool(a) and bool(b) and not (a & b)


def gedcom_sex(path):
    """xref -> M/F, read straight from the file: gedcom_diff.parse drops SEX.

    ⛔ WHY THIS GUARD IS NOT A NAME RULE. Her namosphere and pre-1900 rules are for the session's
    own judgment and never code, so the matcher may not loosen its name test. Sex is not a judgment
    about names: it is a fact each side states about the person. On 2026-12-21 the hand reading of
    the worksheet found GS6Z-RB1 Judith von Friaul proposed against wd:Q76300031 Eberhard III von
    Nellenburg -- a woman against a man, her own brother -- and that is the shape this refuses.
    """
    sexes, cur = {}, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("0 @") and " INDI" in line:
                cur = line.split("@")[1]
            elif cur and line.startswith("1 SEX "):
                sexes[cur] = line[6:].strip()[:1].upper()
            elif line.startswith("0 "):
                cur = None
    return sexes


def given_name(text):
    """The first given name, casefolded. GEDCOM writes `Given /Surname/`; a label writes it plain."""
    if not text:
        return ""
    head = text.split("/")[0]
    parts = [w for w in head.replace(",", " ").split() if w]
    return parts[0].casefold() if parts else ""


refused_patronymic: list = []


def main() -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    args = sys.argv[1:]
    global STRICT_OFF
    global BY_NAME
    STRICT_OFF = "--all-siblings" in args or "--by-name" in args
    BY_NAME = "--by-name" in args
    global ONE_PARENT
    ONE_PARENT = "--one-parent" in args
    # ⛔ A FLAG'S VALUE IS NOT A GEDCOM. --out ate its own filename and the parser tried to read
    # the TSV as a tree (2026-12-21). Her one-parent run must land in its own file: "The single
    # parent attempts should be stored in a different spot".
    global OUT_STEM
    if "--out" in args:
        OUT_STEM = args[args.index("--out") + 1]
    skip = {args[args.index(f) + 1] for f in ("--out",) if f in args}
    geds = [a for a in args if not a.startswith("--") and a not in skip]
    if not geds:
        print(__doc__)
        return 1

    # fs id -> QID, from the roster tree.yml refreshes.
    fs_to_qid: dict[str, str] = {}
    qid_to_fs: dict[str, str] = {}
    for line in open(ROOT / "out/wikidata/p2889-all.tsv", encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 2 and p[0].startswith("wd:Q"):
            fs_to_qid.setdefault(p[1], p[0])
            qid_to_fs.setdefault(p[0], p[1])

    # qid -> M/F. Read always: the guard costs one pass and refuses a whole class of wrong pair.
    wd_sex = {}
    for line in open(ROOT / "out/wikidata/sex.tsv", encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        if len(c) >= 2 and c[0].startswith("wd:Q"):
            wd_sex[c[0]] = c[1][:1].upper()

    # The label of each item, for --by-name. mul first, then en: mul is the Latin universal label.
    # ⛔ BOTH FILES, OR THE TEST IS BLIND. garborg-live-labels.tsv holds only the 26,689 items this
    # account has edited, so for every other candidate the right-hand side of the name comparison
    # was an empty string and the test declined without saying so. candidate-labels.tsv is the rest,
    # fetched by scripts/fetch-candidate-labels.py. Measured 2026-12-21: of 14 two-candidate
    # families judged by hand, 12 were invisible for this reason alone.
    label: dict[str, str] = {}
    if BY_NAME:
        for name in ("reports/garborg-live-labels.tsv", "reports/candidate-labels.tsv"):
            path = ROOT / name
            if not path.exists():
                continue
            for line in open(path, encoding="utf-8"):
                c = line.rstrip("\n").split("\t")
                if len(c) >= 3 and c[0].startswith("wd:Q") and c[2]:
                    if c[1] == "mul" or (c[1] == "en" and c[0] not in label):
                        label[c[0]] = c[2]

    # (father, mother) -> the items having exactly that pair.
    by_parents: dict[tuple[str, str], list[str]] = collections.defaultdict(list)
    by_parent: dict[str, list[str]] = collections.defaultdict(list)
    with open(ROOT / "out/wikidata/relations.tsv", encoding="utf-8") as f:
        next(f)
        for line in f:
            c = line.rstrip("\n").split("\t")
            if len(c) < 3 or not c[0].startswith("wd:Q"):
                continue
            # A cell may hold several values; a person with two fathers is a disputed parentage
            # (CLAUDE.md, 2026-10-04) and every combination it states is a legitimate key.
            fathers = [x for x in c[1].split("|") if x]
            mothers = [x for x in c[2].split("|") if x]
            for fa in fathers:
                for mo in mothers:
                    by_parents[(fa, mo)].append(c[0])
            # ⛔ ONE PARENT IS ENOUGH POSITIONALLY (Emma, 2026-12-21): "in my eyes, positionally,
            # you kind of only need 1 parent". So index each parent alone as well. The candidate
            # list is wider -- a man's children by every wife, not one couple's -- so --one-parent
            # leans entirely on the sibling-name uniqueness test to cut it back down, and is
            # measured separately from the two-parent run, never mixed into it.
            for q in fathers + mothers:
                by_parent[q].append(c[0])

    proposals = []
    for ged in geds:
        people, fams = parse(ged)
        byx = {p["x"]: p for p in people.values()}
        ged_sex = gedcom_sex(ged)
        parents: dict[str, tuple[str | None, str | None]] = {}
        for fam in fams:
            for ch in fam.get("CHIL", []):
                parents[ch] = (fam.get("HUSB"), fam.get("WIFE"))
        # ⛔ THE SIBLING BUG, measured 2026-12-21: "exactly one Wikidata item with this parent
        # pair" means only one of the siblings is on Wikidata, and the matcher then hands that one
        # item to every sibling. One pair proposed the same QID for 15 different people, and
        # precision over the ground truth was 48.3%. So the person must be the sole child on BOTH
        # sides, which is family agreement with no position in it (her rule, 2026-12-09).
        parents_children: dict[tuple, list] = {}
        for fam in fams:
            parents_children[(fam.get("HUSB"), fam.get("WIFE"))] = fam.get("CHIL", [])
        sibs = collections.Counter()
        for fam in fams:
            kids = [c for c in fam.get("CHIL", []) if c in byx]
            for ch in kids:
                sibs[ch] = len(kids)

        for x, p in byx.items():
            if not STRICT_OFF and sibs.get(x, 0) != 1:
                continue
            fa_x, mo_x = parents.get(x, (None, None))
            fa_q = fs_to_qid.get(byx[fa_x]["fs"] or "") if fa_x in byx else None
            mo_q = fs_to_qid.get(byx[mo_x]["fs"] or "") if mo_x in byx else None
            if ONE_PARENT:
                # exactly one side identified: the other is unknown to us, so the candidates are
                # the known parent's children by anyone.
                if bool(fa_q) == bool(mo_q):
                    continue
                cands = by_parent.get(fa_q or mo_q, [])
            else:
                if not fa_q or not mo_q:
                    continue
                cands = by_parents.get((fa_q, mo_q), [])
            # ⛔ An item that already states a DIFFERENT FamilySearch id is not this person.
            # Measured 2026-12-21: the sole failure at 94.7% was wd:Q141205930, which has the right
            # parents and already carries 27DS-T27, while the person's own id L4J2-99S sits on
            # wd:Q141515236. Either two items for one person (FamilySearch holds duplicates of its
            # own, CLAUDE.md) or two children. Either way it is not a proposal to make.
            cands = [c for c in cands
                     if qid_to_fs.get(c) in (None, p["fs"])]
            # ⛔ THE SIBLING BUG, SECOND FORM, measured 2026-12-21. The name test below used to run
            # only when there was more than one candidate, so a sibling set with exactly ONE item
            # on Wikidata skipped it and handed that item to every sibling -- the original bug in
            # new clothes. wd:Q135528860 went to both Sighvatur and Thórður Sturluson, wd:Q2656291
            # to two people, wd:Q130320401 to two. So the test runs whenever the person HAS
            # siblings, however many candidates there are.
            # ⛔ WITH ONE PARENT, A LONE CANDIDATE MUST STILL PASS THE NAME TEST. Measured
            # 2026-12-21: two of the three wrong one-parent proposals were a lone candidate
            # handed over unread -- wd:Q141216398 Malin Olofsdotter proposed for Jon Olofsson
            # Bure (a woman for a man), and Thrugot Ulfsen Fagerskind for Thord Ulfsson
            # Bonde. The two-parent run can afford to skip it because the couple's own
            # children are a narrow list; one parent's children by anyone are not.
            if BY_NAME and (ONE_PARENT or len(cands) > 1 or sibs.get(x, 0) > 1):
                # Resolve the sibling set by name, unique on BOTH sides or not at all.
                mine = given_name(p["name"])
                if not mine or mine in NOT_A_NAME:
                    continue
                kin = [c for c in (parents_children.get((fa_x, mo_x)) or []) if c in byx]
                if ONE_PARENT and not kin:
                    # the GEDCOM family may be keyed on the other spouse; fall back to every child
                    # of the identified parent in this file.
                    kin = [c for (f, m), ks in parents_children.items()
                           for c in ks if c in byx and (f == fa_x or m == mo_x)]
                if sum(1 for k in kin if given_name(byx[k]["name"]) == mine) != 1:
                    continue        # a brother of the same name: nothing to propose
                named = [c for c in cands
                         if given_name(label.get(c, "")) == mine
                         and given_name(label.get(c, "")) not in NOT_A_NAME]
                if len(named) != 1:
                    continue        # no candidate with that name, or two of them
                cands = named
            if len(cands) != 1:
                continue            # none, or ambiguous: propose nothing
            # ⛔ A woman is not a man -- AND THIS RUNS ONLY ON THE SOLE SURVIVOR, NEVER AS A FILTER
            # THAT NARROWS THE CANDIDATE SET. Measured 2026-12-21: filtering candidates by sex
            # before the ambiguity test RAISED the proposal count (20 -> 22 strict, 157 -> 159 by
            # name) and LOWERED precision (100% -> 95.0%, 99.3% -> 98.5%), because dropping one of
            # two candidates turns a case the matcher was right to refuse into a confident wrong
            # proposal: KCJY-3GW Sun Sik Sverkersson got wd:Q5884422 that way, truth wd:Q3736064.
            # Removing a candidate never makes the remaining one correct -- the right item may
            # simply not be on Wikidata. So sex can refuse a proposal and can never create one.
            mine_sex = ged_sex.get(x)
            if mine_sex in ("M", "F") and wd_sex.get(cands[0]) not in (None, mine_sex):
                continue

            # ⛔ A DIFFERENT PATRONYMIC MEANS A DIFFERENT PERSON. Emma, 2026-12-21: "if there's
            # different patronymics, usually that means different person. I think it's one of the
            # strongest indications of being a different person." Found through KZCR-M22 Erik
            # Turesson Bielke against wd:Q132083397 Erik Stensson (Bielke), where given name and
            # family agree and Ture against Sten is two fathers.
            #
            # LIKE SEX, IT CAN ONLY REFUSE. It runs on the sole survivor, never as a filter over
            # the candidate set, for the reason measured directly above: removing a candidate never
            # makes the remaining one correct. And it fires only where BOTH sides carry a
            # patronymic namemodel recognises and the two disagree -- a missing patronymic on
            # either side says nothing, because the trees record a name at whatever length the
            # clerk wrote it. Nothing else is inferred from the patronymic: her namosphere and
            # pre-1900 rules stay the session's own judgment, never a script rule.
            mine_pat = patronymic_of(p["name"])
            theirs_pat = patronymic_of(label.get(cands[0], ""))
            # A CONTRACTION IS NOT A DISAGREEMENT: Ols- is Olof- shortened, so a stem that is a
            # prefix of the other agrees. That is the same folding the key does for spelling, one
            # level up, and it is what keeps Olsson and Olofsson one patronymic.
            if (mine_pat and theirs_pat
                    and not mine_pat.startswith(theirs_pat)
                    and not theirs_pat.startswith(mine_pat)):
                refused_patronymic.append((p["fs"], p["name"], cands[0], label.get(cands[0], "")))
                continue
            proposals.append({
                "fs": p["fs"], "name": p["name"], "proposed": cands[0],
                "father": fa_q, "mother": mo_q,
                "known": fs_to_qid.get(p["fs"] or ""), "ged": os.path.basename(ged),
                "byname": "byname-differs" if byname_disagrees(p["name"],
                                                               label.get(cands[0], "")) else ""})

    # ⛔ ONE ITEM IS ONE PERSON. Whatever reasoning produced them, two proposals naming the same
    # QID cannot both be right, and there is nothing here to say which one is. Both are dropped.
    # ⛔ THE SAME PERSON IN BOTH EXPORTS IS NOT TWO CLAIMANTS. Measured 2026-12-21: wd:Q205365
    # Cain was dropped as "claimed by L6G6-PQZ L6G6-PQZ" -- one FamilySearch id, once from each
    # GEDCOM. Counting rows instead of ids threw away a correct proposal. Count distinct ids.
    claimed: dict[str, set[str]] = collections.defaultdict(set)
    for r in proposals:
        claimed[r["proposed"]].add(r["fs"] or "")
    contested = {q for q, who in claimed.items() if len(who) > 1}
    # ⛔ ONE PERSON IS ONE PROPOSAL, HOWEVER MANY EXPORTS HOLD THEM. Measured 2026-12-21 running
    # over every export instead of two: 1,503 proposal rows that were only 499 distinct people,
    # because rootsmagic/ keeps about thirty successive helena-descendants dumps of ONE export and
    # each proposes the same person again. Every id mapped to exactly one item (499 of each), so
    # folding them is lossless -- but left in, the batch would have carried each statement thirty
    # times. A row per (person, file) is right for the failure sheet and wrong for a batch.
    seen: set = set()
    folded = []
    for r in proposals:
        if r["fs"] in seen:
            continue
        seen.add(r["fs"])
        folded.append(r)
    if len(folded) != len(proposals):
        print(f"<!-- {len(proposals)} rows folded to {len(folded)} distinct people -->")
        proposals = folded

    if refused_patronymic:
        print(f"<!-- refused {len(refused_patronymic)} on a disagreeing patronymic -->")
        for fs, mine, q, theirs in refused_patronymic[:10]:
            print(f"<!--   {fs} {mine} vs {q} {theirs} -->")
    if contested:
        dropped = sum(1 for r in proposals if r["proposed"] in contested)
        print(f"<!-- dropped {dropped} proposals over "
              f"{len(contested)} items claimed by more than one person -->")
        # ⛔ NAME THEM. A contested item is the one shape of refusal a live FamilySearch
        # check can settle: two records claiming one item are usually one merged person
        # (Emma, 2026-12-21). Printing the ids is what makes that checkable at all.
        for q in sorted(contested):
            who = " ".join(r["fs"] for r in proposals if r["proposed"] == q)
            print(f"<!--   {q} claimed by {who} -->")
    proposals = [r for r in proposals if r["proposed"] not in contested]

    scorable = [r for r in proposals if r["known"]]
    right = [r for r in scorable if r["known"] == r["proposed"]]
    wrong = [r for r in scorable if r["known"] != r["proposed"]]

    print("# Matching on family agreement\n")
    print(f"- Proposals: **{len(proposals):,}**")
    if scorable:
        print(f"- Scorable against the ground truth: **{len(scorable):,}**")
        print(f"- **Precision: {100 * len(right) / len(scorable):.1f}%** "
              f"({len(right):,} right, {len(wrong):,} wrong)")
    else:
        print("- Scorable against the ground truth: **0** — precision cannot be stated, so none "
              "of this may be used yet.")
    print(f"- New identities proposed (no id on Wikidata yet): "
          f"**{len(proposals) - len(scorable):,}**")
    flagged = [r for r in proposals if r.get("byname")]
    if flagged:
        print(f"- Carrying a byname that disagrees, to be READ and not trusted: "
              f"**{len(flagged):,}** ({100 * len(flagged) / len(proposals):.0f}%)")

    with open(ROOT / f"{OUT_STEM}-proposals.tsv", "w",
              encoding="utf-8", newline="\n") as f:
        f.write("fs_id\tproposed_qid\tknown_qid\tverdict\tread_this\tfather_qid\tmother_qid"
                "\tname\tgedcom\n")
        for r in proposals:
            v = "" if not r["known"] else ("right" if r["known"] == r["proposed"] else "WRONG")
            f.write(f"{r['fs']}\t{r['proposed']}\t{r['known'] or ''}\t{v}\t{r.get('byname', '')}"
                    f"\t{r['father']}\t{r['mother']}\t{r['name']}\t{r['ged']}\n")
    with open(ROOT / f"{OUT_STEM}-failures.tsv", "w",
              encoding="utf-8", newline="\n") as f:
        f.write("fs_id\tproposed_qid\tknown_qid\tfather_qid\tmother_qid\tname\tgedcom\n")
        for r in wrong:
            f.write(f"{r['fs']}\t{r['proposed']}\t{r['known']}\t{r['father']}\t{r['mother']}"
                    f"\t{r['name']}\t{r['ged']}\n")
    print(f"\nWrote {OUT_STEM}-proposals.tsv and {OUT_STEM}-failures.tsv.")
    print("\nHer method requires the failures be read by hand before any of this is used.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
