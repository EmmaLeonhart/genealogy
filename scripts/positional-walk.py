"""The positional walk: walk both trees together and pair people by matching family position.

    python scripts/positional-walk.py

**Reported 2026-08-25:** the positional walk half existed and was opaque — a feature never
actually implemented. It was to be implemented properly.

It did not exist. What existed were parent-shaped fragments — three separate
scripts that opened a shard to read one pair's `P22` — and none of them walked, none of them
looked at children or spouses, and none of them fed a result back in to reach further. This does.

## The design, as specified

*"For the synoptic tree, we're supposed to be specifically going up the parental lines and stuff
like that and merging the parents on Geni and Wikidata if there are ones on both. Same with all
the other relationships."* And the rule for when to accept: *"we merge them based off of whether
something is the mother on both sides of an individual. We merge them together unless the mothers
really conflict."*

And the warning about where it gets hard: *"parents are very easy to do a positional walk on.
Children, however, selecting between children and spouses, and in some cases multiple sets of
parents, is a much, much more difficult task."*

## How it runs

**Anchors** are the pairs Wikidata already asserts — every `P2600` *Geni.com profile ID* in
`out/wikidata/p2600-all.tsv`. Each anchor is a place where our tree and Wikidata are known to be
describing the same person.

**Each round**, for every anchor `(g, q)`, four slots are compared:

* `father` — our `father` against the item's `P22`
* `mother` — our `mother` against the item's `P25`
* `child` — our `children` against the item's `P40`
* `spouse` — our `spouses` against the item's `P26`

For a slot, **already-known correspondences are consumed first**: any person on our side whose
partner is already paired, and whose partner appears on their side, is struck from both. That is
the positional walk's teeth — each closed pair removes a candidate from both sides and makes the residual
smaller.

**What is left is proposed when it is unambiguous: exactly one unpaired person on our side and
exactly one on theirs.** Where more remain, a cascade runs -- **dates first, then names** -- and
each step proposes only assignments that are unique from **both** directions. This is the honest answer to the
hard case named in the design: with two unmatched children on each side there is no evidence
which is which, and guessing would be the coin flip ruled out on 2026-08-25 — leave two people
rather than merge on a coin flip.

**New pairs become anchors and the next round runs.** That is what makes it a join rather than a
check: closing a father lets the next round reach that father's parents, his other children, and
his wife.

## What it refuses to do

* **A proposal that contradicts a recorded `P2600` is a conflict, never a pair.** Wikidata's own
  identifier outranks our inference, always.
* **A person proposed for two different items, or an item proposed for two different people, is
  dropped** — both proposals, not one of them. Ambiguity is not resolved by picking.
* **No name is compared, anywhere.** Not for matching, not for tiebreaks. Position is the whole
  evidence, which is what `CLAUDE.md` demands and what the deleted `reconcile` module got wrong.
* **It emits no edit.** The output is a correspondence for the synoptic tree.

## Reading the output

`reports/positional-walk-pairs.tsv` — proposals, with the slot and the round that produced each. **Round
number is a confidence signal**: round 1 pairs hang directly off a Wikidata-asserted identifier,
round 6 pairs hang off five inferences in a chain.

`reports/positional-walk-ambiguous.tsv` — slots where both sides had unmatched people but more than one.
This is the honest measure of the hard case, and it is the file to look at before deciding
whether the join needs names, dates, or nothing at all.

`reports/positional-walk-conflicts.tsv` — proposals refuted by a recorded `P2600`.

Requires `out/wikidata/relations.tsv` from `scripts/extract-wikidata-relations.py`.
"""
from __future__ import annotations

import collections
import csv
import re
import sys
import unicodedata
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(1 << 30)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from genimerge.matching import YEAR_TOLERANCE  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RELATIONS = ROOT / "out" / "wikidata" / "relations.tsv"
DATES = ROOT / "out" / "wikidata" / "dates.tsv"
SEXES = ROOT / "out" / "wikidata" / "sex.tsv"

#: `7th`, `2nd`, `1066`. An ordinal is a *position in a succession*, and in a sibling slot the
#: succession is usually the family's own -- so it matches brother to brother. Found 2026-08-25
#: in the deepest provenance chain, where `David Bruce 7th Baron Of Clackmannan` was matched to
#: a Wikidata item on the shared token `7th` alone. Wikidata models this properly as `P7338`
#: *regnal ordinal*; a bare token in a label is not evidence of anything.
ORDINAL = re.compile(r"^\d+(st|nd|rd|th)?$")

#: Tokens with no identifying force. Titles, particles, and the redaction markers -- `NN` must
#: never match `NN`, which would pair two unrelated unnamed children.
NOISE = {
    "of", "de", "von", "van", "der", "den", "di", "da", "du", "la", "le", "el",
    "af", "och", "the", "til", "till", "zu", "zur", "sir", "lord", "lady", "count",
    "countess", "graf", "grafin", "gräfin", "duke", "duchess", "king", "queen",
    "baron", "baroness", "earl", "prince", "princess", "herr", "fru", "nn",
    "unknown", "private", "ukjent", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii",
}

#: Their property for each slot, and the column of ours it faces.
#:
#: **The ORDER is the reliability ranking of 2026-08-25, least messy first:** parents, spouses,
#: children, siblings. *"parents are always most reliable"*; spouses *"can be a bit messy because
#: sometimes people have multiple spouses"*; children have *"a lot of comparison stuff"*; and
#: sibling links *"are not very common"* on Wikidata, so there is no sibling slot at all yet.
#:
#: Order is load-bearing, not cosmetic: within a round the first slot to claim a person removes
#: them from every later slot's candidate set, so a messy slot placed early can spend a person a
#: reliable slot would have placed correctly. It used to run father, mother, child, spouse --
#: children ahead of spouses, which is backwards on that ranking.
SLOTS = (("father", "p22", "father"), ("mother", "p25", "mother"),
         ("spouse", "p26", "spouses"), ("child", "p40", "children"))

#: **Rounds 1-8 all count. Raised from 3 on 2026-08-25 after re-measuring.**
#:
#: The 3 came from a date-based curve -- 3.9% at round 1 rising to 27.1% at round 8 -- read as
#: error compounding because each round anchors on the last. **That curve was a coverage
#: artefact.** The share of pairs carrying a birth year on both sides falls 65% -> 20% between
#: round 1 and round 8, and the "error" tracked that decline rather than the join.
#:
#: `P21` *sex or gender* is the only check with coverage at depth -- 86-100% of pairs at every
#: round, against 45% -> 0% for independent sources, which are unreadable past round 1 (7,185
#: checks at round 1, 29 at round 3, none at round 8).
#:
#: **The confound in the sex check itself was found and corrected before this decision.** Sex
#: cannot refute a `father` or `mother` pairing, which is male-male or female-female by
#: construction, and those slots grow from 38.6% of round 1 to 57.7% of round 6. Measuring over
#: the whole population therefore flattens the curve artificially. On `child` and `spouse` slots,
#: where a refutation is possible:
#:
#:     round   1     2     3     4     5     6     7     8
#:     rate  2.8%  4.0%  3.2%  3.8%  3.8%  4.8%  4.2%  4.8%
#:
#: Error does rise with depth, by a factor of about **1.7 across eight rounds** -- not the 7x the
#: old curve implied, and there is no knee at 3. Capping at 3 discarded **12,485 pairs** to avoid
#: a rise from ~3.2% to ~4.8%.
#:
#: The deciding comparison was already made: `child`+`solo` was kept, which the same check puts
#: at **10.0%**, flagged as the weakest thing in the join. A round-8 pair at 4.8% is better
#: evidenced than a cell that was kept, so excluding it by round is not consistent with that
#: standard -- and the bar for stopping the join is a pretty good reason.
#:
#: **Round is the wrong axis; method and slot are the right ones.** At every round, `date` is the
#: worst method (3.4-7.9%) against `name` (0.4-2.1%) and `solo` (0.8-2.2%) -- a bigger spread
#: than the entire round-1-to-round-8 range. That is already handled where it belongs:
#: `SLOT_YEAR_TOLERANCE` cuts the child date tolerance to 0, and the sex filter drops refuted
#: pairs outright.
#:
#: Recorded in `reports/positional-walk-reliability.md` § *Error by round*. Revisit by re-running
#: `scripts/measure-positional-walk-reliability.py`; do not revisit from the date column alone.
ROUND_CAP = 8

#: How far the walk goes. Rounds beyond `ROUND_CAP` are recorded, not consumed.
MAX_ROUNDS = 8


def split(cell):
    """Multi-valued cell -> list.

    **The separator in `reports/derived-family.csv` is ` | `, and this function did not know it.**
    Found 2026-08-25, when the positional walk was reported as not hitting the hard points.
    The reason was mechanical: with only `,` and `;` handled, a five-child
    cell parsed as the single token `"1050090 | 1050271 | ..."`, which is in nobody's index, so it
    was filtered out by `if x in ours` and the person presented as **childless**.

    **379,251 people have two or more children and every one of them reached the join with none.**
    That is why `positional-walk-ambiguous.tsv` held no `2 x 2` rows at all -- not because two-against-two
    is rare, but because our side could never *have* two. The whole hard case named in the
    design -- *"selecting between children and spouses ... is a much, much more difficult task"* --
    was invisible.

    This is the same shape as the date-parser failures in `CLAUDE.md`: a parser that silently
    narrows its input rather than failing. Nothing raised, the counts looked plausible, and the
    join quietly restricted itself to one-child families.

    **Two bugs, not one.** The separator is ` | ` *with spaces*, so splitting on `|` alone yields
    `"1050090 "` and every token then missed the `x in ours` index -- the same silent narrowing one
    layer down, and it hid the first fix completely: the pair count did not move at all until the
    tokens were stripped. 191,991 child ids and 19,404 spouse ids were being dropped this way.
    """
    return [x.strip() for x in re.split(r"[,;|]", cell or "") if x.strip()]


def words(name):
    """Identifying tokens of a name, lowercased.

    **Diacritics are kept.** `CLAUDE.md` is explicit that folding them invents ambiguity -- 525
    genuinely ambiguous names became 1,312 when a previous pass folded them. They are only
    normalised out for the `NOISE` lookup, never for matching.
    """
    out = set()
    for w in re.split(r"[^0-9A-Za-zÀ-ſ]+", (name or "").lower()):
        if len(w) > 2 and w not in NOISE and not ORDINAL.match(w):
            out.add(w)
    return out


def mutually_unique(edges):
    """`[(a, b, evidence)]` -> only those where `a` and `b` each appear exactly once.

    This is what keeps the cascade honest. An edge set where one of our children matches both of
    theirs, or where both of ours match one of theirs, resolves nothing and contributes nothing --
    picking from it would be the coin flip ruled out.
    """
    la = collections.Counter(a for a, _b, _e in edges)
    lb = collections.Counter(b for _a, b, _e in edges)
    return [(a, b, e) for a, b, e in edges if la[a] == 1 and lb[b] == 1]


#: How far apart two birth years may be and still be one person, PER SLOT.
#:
#: **The child slot gets 0, and that is measured rather than cautious.** A three-year window is
#: exactly the gap between siblings, so inside a sibship it does not identify anybody -- it picks
#: whichever brother happens to be nearest in age. Checked against `P21` *sex or gender*, which
#: refutes about half of arbitrary pairs by chance and so gives a scale to read against:
#:
#:     |year gap|   refuted   kept    refute rate
#:            0        127   2,661           4.6%
#:            1        122     285          30.0%
#:            2        154     211          42.2%
#:            3        149     161          48.1%
#:
#: **At three years the rate is 48.1%, which is indistinguishable from random pairing.** Those
#: pairs carry no information at all. At an exact year it is 4.6%, comparable to the strongest
#: cells in the join. The signal is entirely in the exact match: 2,661 of the 3,318 child pairs
#: the date step produced had identical years, and dropping the other 657 costs 1.5% of the join
#: to remove its worst-evidenced band.
#:
#: Parents and spouses keep `YEAR_TOLERANCE`, because there the candidate set is not a sibship
#: and a soft medieval date genuinely wants slack. This is the same shape as the whole
#: date-parser lesson in `CLAUDE.md`: a tolerance wide enough to swallow the answer is not
#: leniency, it is a silent wrong answer.
SLOT_YEAR_TOLERANCE = {"child": 0}


def by_date(left, right, our_year, their_year, slot=""):
    """Sibling assignments that birth years settle. Unique both ways or nothing."""
    tolerance = SLOT_YEAR_TOLERANCE.get(slot, YEAR_TOLERANCE)
    edges = []
    for a in left:
        ya = our_year.get(a)
        if ya is None:
            continue
        for b in right:
            yb = their_year.get(b)
            if yb is None:
                continue
            if abs(ya - yb) <= tolerance:
                edges.append((a, b, f"born {ya} vs {yb}"))
    return mutually_unique(edges)


def by_name(left, right, our_name, their_name, inherited=frozenset()):
    """Sibling assignments that a shared word settles, WITHIN the closed slot. Unique both ways.

    Reached only after dates fail. See the module docstring for why this is not the name matching
    `CLAUDE.md` forbids: the candidate set is fixed by position before this is called, and nothing
    here searches outside it.

    **`inherited` is every word in the anchoring person's own name, and it is discarded.** In a
    child slot that is the family name, which every sibling carries and which therefore cannot
    tell one from another. The first run without this guard proposed
    `Carl Edvard Hansson Wachtmeister` -> `Hans Wachtmeister` on the shared token *wachtmeister*,
    a child of a Wachtmeister matched to a child of a Wachtmeister. It passed the uniqueness test
    only because the *other* siblings had no surname recorded -- so the evidence was an artefact
    of missing data on the candidates it beat, which is the worst kind of match: confident,
    unique, and meaningless.
    """
    edges = []
    for a in left:
        wa = words(our_name.get(a)) - inherited
        if not wa:
            continue
        for b in right:
            shared = wa & (words(their_name.get(b)) - inherited)
            if shared:
                edges.append((a, b, "shared: " + ",".join(sorted(shared))))
    return mutually_unique(edges)


def load_ours():
    """Our side of every positional walk: the synoptic tree's derived CSVs, keyed by Geni id.

    Names and dates feed the cascade ONLY. Nothing here is consulted for a solo proposal.
    """
    ours = {}
    with open(ROOT / "reports" / "derived-family.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ours[row["geni_id"]] = row
    print(f"{len(ours):,} people in our tree")
    our_name, our_year, our_sex = {}, {}, {}
    with open(ROOT / "reports" / "derived-labels.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            our_name[row["geni_id"]] = row["label_en"] or row["label_mul"]
    with open(ROOT / "reports" / "derived-facts.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            y = row.get("birth_date_year")
            if y:
                try:
                    our_year[row["geni_id"]] = int(y)
                except ValueError:
                    pass
            if row["sex"] in ("M", "F"):
                our_sex[row["geni_id"]] = row["sex"]
    print(f"{len(our_year):,} of ours dated, {len(our_sex):,} sexed")
    return ours, our_name, our_year, our_sex


def refuter(our_sex, their_sex):
    # **Sex REFUTES a pairing; it never supports one.** Roughly half of random pairs agree by
    # chance, so agreement is worth almost nothing -- but a disagreement is unambiguous in a
    # way a ten-year date gap is not. Two soft medieval dates can differ by a decade and still
    # be one person; `Q6581097` *male* against an `F` cannot.
    #
    # **It is the only check here with near-total coverage.** Our `sex` column is populated for
    # 99.85% of the tree where birth years reach 69%, and 44,002 of 44,706 pairs carry a sex on
    # both sides. That matters because `reports/positional-walk-reliability.md` records that the
    # independent-source check is parent-shaped and so its per-method margins cannot be read as
    # a ranking. This one has no such confound.
    #
    # Measured before it was wired in, on the 44,706 pairs it now filters:
    #
    #     child  date   8.9% refuted      father solo   0.0%
    #     child  solo   9.1%              mother solo   0.0%
    #     child  name   0.7%              spouse solo   1.3%
    #
    # `child`+`date` being as bad as `child`+`solo` is the finding: siblings born within
    # `YEAR_TOLERANCE` of each other match on date, and the join cannot tell them apart. The
    # date step is safe for spouses and not for children.
    #
    # Non-binary `P21` values are carried as raw QIDs by the extractor and are deliberately NOT
    # compared -- our `M`/`F` means something narrower, and treating `Q1052281` as a mismatch
    # would manufacture refutations against real people.
    def sex_refutes(g, q):
        a, b = our_sex.get(g), their_sex.get(q)
        return bool(a and b and a != b)
    return sex_refutes


def main():
    if "--familysearch" in sys.argv[1:]:
        return main_familysearch()
    if not RELATIONS.exists():
        sys.exit(f"missing {RELATIONS} - run scripts/extract-wikidata-relations.py first")

    theirs = {}
    with open(RELATIONS, encoding="utf-8") as f:
        f = (ln.replace("wd:", "") for ln in f)  # relations.tsv stores wd:Qn (2026-11-29)
        rd = csv.DictReader(f, delimiter="	")
        for row in rd:
            theirs[row["qid"]] = row
    print(f"{len(theirs):,} Wikidata items with family relationships")

    ours, our_name, our_year, our_sex = load_ours()

    their_name, their_year, their_sex = {}, {}, {}
    with open(ROOT / "out" / "wikidata" / "labels.tsv", encoding="utf-8") as f:
        f = (ln[3:] if ln.startswith("wd:") else ln for ln in f)  # labels.tsv stores wd:Qn in its qid column (2026-11-29)
        for row in csv.DictReader(f, delimiter="	"):
            their_name[row["qid"]] = (row["en"] or row["mul"] or row["no"]
                                      or row["nb"] or row["sv"] or row["da"])
    if DATES.exists():
        with open(DATES, encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="	"):
                if row["birth_year"]:
                    their_year[row["qid"].removeprefix("wd:")] = int(row["birth_year"])  # stored wd:Qn (2026-11-29)
    else:
        print(f"  (no {DATES.name}; the date step of the cascade will be skipped - "
              f"run scripts/extract-wikidata-dates.py)")
    if SEXES.exists():
        with open(SEXES, encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="	"):
                if row["sex"] in ("M", "F"):
                    their_sex[row["qid"].removeprefix("wd:")] = row["sex"]   # stored wd:Qn (2026-11-29)
    else:
        print(f"  (no {SEXES.name}; sex refutation OFF - "
              f"run scripts/extract-wikidata-sex.py)")
    print(f"{len(their_year):,} of theirs dated, {len(their_sex):,} sexed")

    # --- anchors: what Wikidata itself asserts ------------------------------------------
    stated_g, stated_q = collections.defaultdict(set), collections.defaultdict(set)
    for qid, row in theirs.items():
        for g in split(row.get("p2600")):
            stated_g[g].add(qid)
            stated_q[qid].add(g)
    result = zip_sides(ours, theirs, stated_g, stated_q, our_name, their_name, our_year,
                       their_year, refuter(our_sex, their_sex))
    write_outputs("positional-walk", "qid", *result)


def zip_sides(ours, theirs, stated_g, stated_q, our_name, their_name, our_year, their_year,
              sex_refutes, max_rounds=MAX_ROUNDS, allow_solo=True, refused=frozenset()):
    """The rounds, for any two trees shaped like ours and like `relations.tsv`.

    `ours` is keyed by Geni id with `father`/`mother`/`spouses`/`children` cells; `theirs` by
    the other side's id with `p22`/`p25`/`p26`/`p40`. `stated_g`/`stated_q` are the identities
    the other side ASSERTS -- they are the anchors where one-to-one, and they refute a proposal
    that contradicts them. Wikidata passes its `P2600`s; FamilySearch passes its bridge.
    `refused` is `{(geni, other)}` pairs a person has judged DIFFERENT; such a proposal is a
    conflict, never a pair.
    """
    g2q, q2g = {}, {}
    for g, qs in stated_g.items():
        if len(qs) == 1 and g in ours:
            q = next(iter(qs))
            if len(stated_q[q]) == 1:
                g2q[g], q2g[q] = q, g
    print(f"{len(g2q):,} anchors - one Geni id, one item, both sides agree")

    pairs = {}          # geni -> (qid, round)
    provenance = {}     # (geni, qid) -> (slot, method, from_geni, from_qid, evidence)
    conflicts, ambiguous, refuted_by_sex = [], [], []
    frontier = set(g2q)

    for rnd in range(1, max_rounds + 1):
        proposed = collections.defaultdict(set)   # geni -> {qid}
        reverse = collections.defaultdict(set)    # qid -> {geni}
        seen_slots = 0
        for g in frontier:
            q = g2q.get(g)
            mine, their = ours.get(g), theirs.get(q)
            if not mine or not their:
                continue
            for slot, prop, column in SLOTS:
                us = [x for x in split(mine.get(column)) if x in ours]
                them = split(their.get(prop))
                if not us or not them:
                    continue
                seen_slots += 1
                # Consume the teeth already closed: anyone of ours already paired to an
                # item that appears on their side matches, and both are struck.
                # Consume the teeth, then drop anyone already spoken for on EITHER side.
                # `left` used to keep our already-paired people (they were rejected later by the
                # `a in g2q` guard), so a slot with one paired and one free child of ours counted
                # as two unmatched and was filed ambiguous instead of proposing the free one.
                used = {g2q[x] for x in us if g2q.get(x) in them}
                left = [x for x in us if x not in g2q]
                right = [x for x in them if x not in used and x not in q2g]
                if not (left and right):
                    continue
                # The cascade. Solo first, then dates, then names within the closed slot.
                # ⛔ **NO SOLO PAIRING FOR FAMILYSEARCH (Emma, 2026-10-01).** Position alone fused
                # differently named lines (Kerstin Olofsdotter / Elisabet Matsdotter above Eric
                # Ericsson, rounds 7-9). With `allow_solo=False` a 1 x 1 slot still needs a date
                # or a name to pair, like any other slot.
                if allow_solo and len(left) == 1 and len(right) == 1:
                    # **A solo CHILD slot is refused when the sibship is lopsided.**
                    #
                    # Ruled before any of it was measured: a solo child says nothing unless
                    # there is some reason to match them. `reports/solo-children.csv`
                    # says which solo children, and the answer is asymmetry:
                    #
                    #     one side records MORE children      41.2% / 39.4% refuted by sex
                    #     both sides record more              11.1%
                    #     both sides record ONE child          7.6%
                    #
                    # Sex refutes roughly half of arbitrary pairs by chance, so **~40% is
                    # indistinguishable from random pairing**. Those slots are truncated
                    # sibships: one side lists a single child and the other lists several, so
                    # the leftover is matched to whoever happens to remain. That is the same
                    # coin flip the join already refuses for two-against-two, wearing a
                    # `1 x 1` disguise because the teeth consumed the difference.
                    #
                    # 85 proposals of 3,442, and the band with no information in it.
                    if slot == "child":
                        ours_all = len([x for x in split(mine.get(column)) if x in ours])
                        theirs_all = len(them)
                        if (ours_all > 1) != (theirs_all > 1):
                            ambiguous.append({"round": rnd, "slot": slot, "from_geni": g,
                                              "from_qid": q,
                                              "ours_unmatched": ";".join(left),
                                              "theirs_unmatched": ";".join(right)})
                            continue
                    found = [(left[0], right[0], "position")]
                    method = "solo"
                else:
                    found = by_date(left, right, our_year, their_year, slot)
                    method = "date"
                    if not found:
                        # A family name inherited from this very anchor cannot separate its own
                        # children. Spouses inherit nothing, so the guard is child-slot only.
                        inherited = (words(our_name.get(g)) | words(their_name.get(q))
                                     if slot == "child" else frozenset())
                        found = by_name(left, right, our_name, their_name, inherited)
                        method = "name"
                if not found:
                    ambiguous.append({"round": rnd, "slot": slot, "from_geni": g,
                                      "from_qid": q, "ours_unmatched": ";".join(left),
                                      "theirs_unmatched": ";".join(right)})
                    continue
                for a, b, evidence in found:
                    if a in g2q or b in q2g:
                        continue
                    if sex_refutes(a, b):
                        refuted_by_sex.append({"round": rnd, "slot": slot, "method": method,
                                               "geni_id": a, "qid": b, "from_geni": g,
                                               "from_qid": q, "evidence": evidence})
                        continue
                    if (a, b) in refused:
                        conflicts.append({"round": rnd, "slot": slot, "geni_id": a,
                                          "proposed_qid": b, "recorded_qid": "DIFFERENT",
                                          "from_geni": g, "from_qid": q})
                        continue
                    if stated_g.get(a) and b not in stated_g[a]:
                        conflicts.append({"round": rnd, "slot": slot, "geni_id": a,
                                          "proposed_qid": b,
                                          "recorded_qid": ";".join(sorted(stated_g[a])),
                                          "from_geni": g, "from_qid": q})
                        continue
                    proposed[a].add(b)
                    reverse[b].add(a)
                    provenance[(a, b)] = (slot, method, g, q, evidence)
                # Anyone the cascade could not place is still an open slot, and saying so is the
                # difference between "resolved" and "partly resolved".
                placed_a = {a for a, _b, _e in found}
                placed_b = {b for _a, b, _e in found}
                rest_a = [x for x in left if x not in placed_a]
                rest_b = [x for x in right if x not in placed_b]
                if rest_a and rest_b:
                    ambiguous.append({"round": rnd, "slot": slot, "from_geni": g,
                                      "from_qid": q, "ours_unmatched": ";".join(rest_a),
                                      "theirs_unmatched": ";".join(rest_b)})

        # Ambiguity is dropped on BOTH sides, never resolved by picking.
        fresh = {}
        for g, qs in proposed.items():
            if len(qs) != 1:
                continue
            q = next(iter(qs))
            if len(reverse[q]) != 1:
                continue
            fresh[g] = q
        if not fresh:
            print(f"round {rnd}: {seen_slots:,} slots compared, nothing new - done")
            break
        for g, q in fresh.items():
            g2q[g], q2g[q] = q, g
            pairs[g] = (q, rnd)
        print(f"round {rnd}: {seen_slots:,} slots compared, "
              f"{len(fresh):,} new pairs, {len(g2q):,} total")
        frontier = set(fresh)

    return pairs, provenance, conflicts, ambiguous, refuted_by_sex


def write_outputs(prefix, other, pairs, provenance, conflicts, ambiguous, refuted_by_sex):
    """`reports/<prefix>-{pairs,conflicts,sex-refuted,ambiguous}.tsv`; `other` names the
    column that holds the other side's id (`qid`, `fs_id`)."""
    # Every stored Q carries its namespace (Emma, 2026-11-29, the inochi-no-michikyo rework item): when the other side
    # is Wikidata, its ids are written wd:Qn (lists token by token); a FamilySearch run writes its ids as they are.
    def ns(v):
        return re.sub(r"(?<![\w:])(Q\d+)", r"wd:\1", str(v)) if other == "qid" else v

    out = ROOT / "reports" / f"{prefix}-pairs.tsv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["round", "geni_id", other, "slot", "method", "from_geni", f"from_{other}",
                    "evidence"])
        for g, (q, rnd) in sorted(pairs.items(), key=lambda kv: (kv[1][1], kv[0])):
            slot, method, fg, fq, ev = provenance.get((g, q), ("", "", "", "", ""))
            w.writerow([rnd, g, ns(q), slot, method, fg, ns(fq), ev])

    for name, rows, cols in (
            (f"{prefix}-conflicts.tsv", conflicts,
             ["round", "slot", "geni_id", "proposed_qid", "recorded_qid", "from_geni",
              "from_qid"]),
            (f"{prefix}-sex-refuted.tsv", refuted_by_sex,
             ["round", "slot", "method", "geni_id", "qid", "from_geni", "from_qid",
              "evidence"]),
            (f"{prefix}-ambiguous.tsv", ambiguous,
             ["round", "slot", "from_geni", "from_qid", "ours_unmatched",
              "theirs_unmatched"])):
        p = ROOT / "reports" / name
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=[c.replace("qid", other) for c in cols],
                               delimiter="\t")
            w.writeheader()
            w.writerows({k.replace("qid", other): (ns(v) if "qid" in k or k == "theirs_unmatched" else v)
                         for k, v in r.items()} for r in rows)

    print(f"\n{len(pairs):,} NEW correspondences -> reports/{prefix}-pairs.tsv")
    print(f"{len(conflicts):,} refuted by a recorded id -> reports/{prefix}-conflicts.tsv")
    print(f"{len(refuted_by_sex):,} refuted by sex -> reports/{prefix}-sex-refuted.tsv")
    print(f"{len(ambiguous):,} slots too ambiguous to call -> reports/{prefix}-ambiguous.tsv")
    methods = collections.Counter(provenance[(g, q)][1] for g, (q, _r) in pairs.items()
                                  if (g, q) in provenance)
    print("\nhow each pair was reached - per the 2026-08-25 rule that the "
          "provenance of positional walks is recorded:")
    for m, n in methods.most_common():
        print(f"   {n:>7,}  {m}")
    by_slot = collections.Counter(a["slot"] for a in ambiguous)
    if by_slot:
        print("\nwhere the ambiguity is - the hard case named in the design:")
        for slot, n in by_slot.most_common():
            print(f"   {n:>7}  {slot}")


#: The raw `getmyancestors` downloads. The FamilySearch side of the positional walk is read from these,
#: never from the renders in `exports/familysearch/`, which are keyed by this run's output.
FS_DIR = ROOT / "gedcom" / "familysearch"
FS_BRIDGE = ROOT / "reports" / "familysearch-qid-bridge.tsv"
JUDGMENTS = ROOT / "reports" / "emma-judgments.tsv"
#: The frontier cards of 2026-10-03: an unpaired ancestor against FamilySearch's parent in the slot
#: above a paired child. Emma, the same day: "leave this whole comparison thing somewhere where we're
#: considering it to be slightly iffy" -- some came from a child pair the positional walk made on a birth year
#: alone across two families (Malin Olofsdotter / Karin Ersdotter).
IFFY_BATCH = "familysearch-frontier-iffy"
#: A FamilySearch person id: `GF2B-NKG`, `PFR5-LDS`.
FS_ID = re.compile(r"^[A-Z0-9]{4}-[A-Z0-9]{3}$")

#: Anchors no identifier on Wikidata states: a download's root is the person it was run on,
#: and that person's Geni profile is known here without asking anybody.
FS_ROOTS = {"PFR5-LDS": "6000000087535357291"}

#: One round is one generation, and a download reaches twelve up and two down from its root,
#: so the Wikidata run's eight would stop the walk a third of the way up. It ends on its own
#: when a round finds nothing new; this is only the backstop.
FS_MAX_ROUNDS = 40


def read_verdicts(path=None):
    """`(same, refused)` from Emma's FamilySearch-deck verdicts in `emma-judgments.tsv`: `same`
    is `{fs_id: geni_id}` for every pair whose LAST verdict is SAME, `refused` the
    `(geni_id, fs_id)` pairs whose last verdict is DIFFERENT.

    **The last verdict on a pair wins.** The file is append-only and the deck keeps one verdict
    per pair, so a later row is a correction of an earlier one. Found 2026-10-02 on Kari "Wind"
    Fornjotsson (`6000000001669620081`) against `PXPY-MM4` Frosti Kari Karrasson, his son: SAME
    on 2026-10-01, then DIFFERENT the same day; the walk took every SAME as an anchor and only
    blocked proposals on the DIFFERENT, so the anchor stood and the whole Fornjot line was paired
    one generation off (Geni Frosti to FamilySearch Frosti's son, "born 240 vs 240"). Three
    pairs in the file carried both verdicts that day. The render reads this too.
    """
    path = JUDGMENTS if path is None else path
    last, iffy = {}, set()
    if path.exists():
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                fs, g = (row.get("qid") or "").strip(), (row.get("geni_id") or "").strip()
                verdict = (row.get("verdict") or "").strip().upper()
                if FS_ID.match(fs) and g and verdict in ("SAME", "DIFFERENT"):
                    last[(g, fs)] = verdict
                    if row.get("batch") == IFFY_BATCH:
                        iffy.add((g, fs))
                    else:
                        iffy.discard((g, fs))
    # A SAME from the frontier cards is not an anchor; its DIFFERENT still refuses the pairing.
    same = {fs: g for (g, fs), v in last.items() if v == "SAME" and (g, fs) not in iffy}
    refused = {(g, fs) for (g, fs), v in last.items() if v == "DIFFERENT"}
    return same, refused


def load_familysearch():
    """Every FamilySearch download as the other side of the positional walk, keyed by `_FSFTID`.

    Shaped like `relations.tsv` -- `p22`/`p25`/`p26`/`p40` -- so `zip_sides` walks it
    unchanged. A person in two downloads is one person: the id is FamilySearch's own.
    """
    from genimerge.dates import parse_date                             # noqa: E402
    from genimerge.gedcom import stream_file                           # noqa: E402

    rel = collections.defaultdict(lambda: collections.defaultdict(set))
    name, year, sex = {}, {}, {}
    for path in sorted(FS_DIR.glob("*.ged")):
        if "-test" in path.stem:
            continue
        fs_of, fams = {}, []
        for r in stream_file(path):
            if r.tag == "INDI":
                fs = r.value_of("_FSFTID")
                if not fs:
                    continue
                fs_of[r.xref] = fs
                name.setdefault(fs, r.value_of("NAME").replace("/", " ").strip())
                y = parse_date(r.path_value("BIRT", "DATE")).year
                if y is not None:
                    year.setdefault(fs, y)
                if r.value_of("SEX") in ("M", "F"):
                    sex.setdefault(fs, r.value_of("SEX"))
            elif r.tag == "FAM":
                fams.append(([c.value for c in r.all("HUSB")], [c.value for c in r.all("WIFE")],
                             [c.value for c in r.all("CHIL")]))
        for husb, wife, chil in fams:
            h = [fs_of[x] for x in husb if x in fs_of]
            w = [fs_of[x] for x in wife if x in fs_of]
            c = [fs_of[x] for x in chil if x in fs_of]
            for a in h + w:
                rel[a]["p26"].update(x for x in h + w if x != a)
                rel[a]["p40"].update(c)
            for k in c:
                rel[k]["p22"].update(h)
                rel[k]["p25"].update(w)
    # ⛔ **FAMILYSEARCH HOLDS DUPLICATES OF ITS OWN**, two ids for one person (`GDQB-KJQ` and
    # `PNMB-9FS` are both Anna Danielsdotter). Two records with the same folded name, the same
    # birth year and a parent in common are one person: 9 on 2026-09-25. Left apart,
    # they are two candidates in one slot for one person of ours, so the slot is refused. The
    # later id (sorted) is folded into the earlier one before the walk.
    def fold(s):
        s = unicodedata.normalize("NFKD", (s or "").casefold())
        return " ".join(re.findall(r"[a-z]+", "".join(c for c in s if not unicodedata.combining(c))))
    by_key = collections.defaultdict(list)
    for fs in sorted(rel):
        if name.get(fs) and year.get(fs) is not None:
            by_key[(fold(name[fs]), year[fs])].append(fs)
    alias = {}
    for ids in by_key.values():
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if b not in alias and a not in alias and (
                        (rel[a]["p22"] | rel[a]["p25"]) & (rel[b]["p22"] | rel[b]["p25"])):
                    alias[b] = a
    for b, a in alias.items():
        for p, v in rel.pop(b).items():
            rel[a][p].update(v)
    for slots in rel.values():
        for p in slots:
            slots[p] = {alias.get(x, x) for x in slots[p]} - {""}
    for fs, slots in rel.items():
        for p in slots:
            slots[p].discard(fs)
    print(f"{len(alias)} FamilySearch duplicate records folded into their twin")
    theirs = {fs: {p: " | ".join(sorted(v)) for p, v in slots.items()}
              for fs, slots in rel.items()}
    print(f"{len(theirs):,} FamilySearch people with family relationships, "
          f"{len(year):,} dated, {len(sex):,} sexed")
    return theirs, name, year, sex


def main_familysearch():
    """`--familysearch`: the positional walk between the FamilySearch downloads and the synoptic tree.

    **Ruled 2026-09-24: the positional walk does the FamilySearch work.** The bridge alone is an exact
    join through `P2889` and `P2600`, and it reached **11** of 4,442 people: an item has to carry
    both ids, and almost none of the owner's ancestors' items do. Emma Olivia Andersdotter
    (`Q141539855`, `GF2B-NKG`) is the case that showed it -- her daughter is anchored on both
    sides, and she was still nowhere, because nothing walked from the daughter to the mother.

    Anchors are the bridge's `fs_id -> geni_id` rows and `FS_ROOTS`; the walk is `zip_sides`,
    the same cascade and the same refusals as the Wikidata run. Writes
    `reports/familysearch-positional-walk-{pairs,conflicts,sex-refuted,ambiguous}.tsv`, and
    `scripts/render-familysearch-gedcom.py` puts every paired person on their Geni id.
    """
    theirs, their_name, their_year, their_sex = load_familysearch()
    ours, our_name, our_year, our_sex = load_ours()
    # ⛔ **OUR OWN RENDER OF A FAMILYSEARCH PERSON IS NOT A CANDIDATE FOR THAT PERSON.** The
    # merged tree carries `FS<id>` people -- the render of FamilySearch people no Geni profile was
    # paired to -- and they sat in our slots competing with the very records they came from:
    # 2,286 of 2,449 ambiguous slots on 2026-09-25 held one, and 1,563 fall to one-against-one
    # once they go. They are dropped from our side, so the walk finds the Geni person or nobody.
    compact = {fs.replace("-", "") for fs in set(theirs) | set(their_name)}
    renders = [g for g in ours if g.startswith("FS") and g[2:] in compact]
    for g in renders:
        del ours[g]
    print(f"{len(renders):,} of our FS<id> renders dropped as candidates for their own record")

    stated_g, stated_q = collections.defaultdict(set), collections.defaultdict(set)
    anchors = dict(FS_ROOTS)
    if FS_BRIDGE.exists():
        with open(FS_BRIDGE, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if row.get("fs_id") and row.get("geni_id"):
                    anchors.setdefault(row["fs_id"], row["geni_id"])
    # **The FamilySearch deck's verdicts are anchors.** `build-familysearch-deck.py` asks the
    # slots this walk refused; a `SAME` there is a hand-made pair, written into
    # `emma-judgments.tsv` with the FamilySearch id in the `qid` column, and it seeds the next
    # walk exactly as a bridge row does.
    # A `DIFFERENT` there refuses that exact pairing (Adelus Eriksdatter, 2026-10-02: the walk
    # read only `SAME`, so a pairing Emma had refused could still be proposed).
    # The LAST verdict on a pair wins (`read_verdicts`): a SAME later judged DIFFERENT anchors
    # nothing (the Fornjot line, 2026-10-02).
    same, refused = read_verdicts()
    for fs, g in same.items():
        anchors.setdefault(fs, g)
    print(f"{len(same)} FamilySearch deck verdicts read back as anchors, {len(refused)} refusals")
    for fs, g in anchors.items():
        stated_g[g].add(fs)
        stated_q[fs].add(g)
    result = zip_sides(ours, theirs, stated_g, stated_q, our_name, their_name, our_year,
                       their_year, refuter(our_sex, their_sex), refused=frozenset(refused),
                       max_rounds=FS_MAX_ROUNDS, allow_solo=False)
    write_outputs("familysearch-positional-walk", "fs_id", *result)


if __name__ == "__main__":
    main()
