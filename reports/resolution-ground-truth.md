# The ground truth for FamilySearch-to-Wikidata resolution

Step one of her method (Emma, 2026-12-09): *"first a ground-truth set (items that already carry both `P2600` and
`P2889`); measure any matcher on it, precision first, and read its failures by hand before it is used."* Written
2026-12-21 03:2x BCDT. The reason she asked for it in that order: the automatic resolution failed before because it was
*"barreled through ... without doing serious analysis"* and the code was treated *"as being a deliverable"*. The
outputs are the deliverable.

## What is in it

| | count |
|---|---:|
| Wikidata items carrying a Geni id (`P2600`) | 542,874 |
| Wikidata items carrying a FamilySearch id (`P2889`) | 42,427 |
| **Items carrying BOTH — the ground truth** | **18,681** |
| of those, more than one Geni id | 224 |
| of those, more than one FamilySearch id | 31 |

`reports/resolution-ground-truth.tsv` holds them, one row per item, ids pipe-separated.

## What it is for

Any matcher that proposes "this FamilySearch person is this Wikidata item" can be run against these 18,681 and scored,
because the answer is already known for every one of them. **Precision first**, by her instruction: a matcher that
proposes 100 pairs and gets 98 right is usable; one that proposes 10,000 and gets 8,000 right is not, because the
2,000 are false identities written onto real items, and CLAUDE.md already rules that a wrong identity is worse than a
duplicate.

The rule the matcher must obey, also hers: **match only on family agreement** — the same parents, or a spouse and
children already identified — never on position. The positional walk is the refuted approach (3.9% error in round 1,
27.1% by round 8).

## The size of the job this measures against

42,427 items carry a FamilySearch id and 18,681 of them also carry a Geni id, so **23,746 FamilySearch-identified items
have no Geni id at all**. Those are the ones a matcher would be proposing links for, and the 18,681 are how its
proposals get judged before any of them go out.

Nothing here goes to Wikidata. Nothing does without her explicit go-ahead.
