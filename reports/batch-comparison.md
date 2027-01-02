# The new daily batch against the old composer's batch

Emma's condition for deleting the old code: "the old one keeps running until the new one's batch has been
compared with it, then its code is deleted." Written by `scripts/compare_batches.py`.

    old   wikidata-garborg-day.txt   51 people created, 0 edits on existing items
    new   daily-batch-2027-01-02.txt   50 people created, 0 edits on existing items

The two pick different people on different days, so this compares what each batch SAYS about a person it
creates, not which people it chose.

| property | old: people with it | % | new: people with it | % |
| --- | ---: | ---: | ---: | ---: |
| `Lmul` | 51 | 100% | 50 | 100% |
| `P31` | 51 | 100% | 50 | 100% |
| `Den` | 51 | 100% | 48 | 96% |
| `P2889` | 11 | 21% | 50 | 100% |
| `Len` | 51 | 100% | 0 | 0% |
| `Lko` | 50 | 98% | 0 | 0% |
| `Lzh` | 50 | 98% | 0 | 0% |
| `Lja` | 50 | 98% | 0 | 0% |
| `P1705` | 40 | 78% | 0 | 0% |
| `P282` | 40 | 78% | 0 | 0% |
| `P25` | 8 | 15% | 4 | 8% |
| `P569` | 11 | 21% | 0 | 0% |
| `P21` | 11 | 21% | 0 | 0% |
| `P22` | 8 | 15% | 2 | 4% |
| `P3373` | 9 | 17% | 0 | 0% |
| `P570` | 4 | 7% | 0 | 0% |
| `P2600` | 0 | 0% | 3 | 6% |
| `P40` | 1 | 1% | 0 | 0% |
| `P26` | 1 | 1% | 0 | 0% |

**Only the old batch writes: `Len`, `Lko`, `Lzh`, `Lja`, `P1705`, `P282`, `P569`, `P21`, `P3373`, `P570`, `P40`, `P26`.**

**Only the new batch writes: `P2600`.**

## The verdict: the old code cannot be deleted yet

The new batch creates a **poorer person** than the old one does, and one of the gaps breaks a rule the audit
marked enforced.

**⛔ `A CREATED PERSON GETS EVERY RELATIONSHIP OUR TREE GIVES THEM, AT CREATION` (ruled 2026-10-02):** "Father,
mother, spouses, children and siblings, both directions, to every relative with an item." The new emitter
writes `P22` and `P25` only. No `P3373` siblings (the old batch gave 17% of its people one), no `P40`
children, no `P26` spouses. The synoptic tree holds all of them -- the pick's own walk reads exactly those
links to find candidates, so the data is in hand and is being thrown away at the emission.

**What else the old batch writes and the new one does not:**

| property | what it is | old | why it matters |
| --- | --- | ---: | --- |
| `Len` | English label | 100% | every created person is currently label-less in English |
| `Lja` `Lzh` `Lko` | the CJK labels | 98% | composed from the name items (`COMPOSED_LANGS_LIVE`), not transliterated |
| `P1705` | native label | 78% | |
| `P282` | writing system | 78% | |
| `P569` `P570` | birth and death dates | 21%, 7% | the dates are already in `Den`, as prose, and not as statements |
| `P21` | sex or gender | 21% | the tree has `SEX` for nearly everyone |
| `P3373` `P40` `P26` | sibling, child, spouse | 17%, 1%, 1% | the rule above |

**What the new batch does better:** `P2889` on every single creation, against 21% of the old one's -- which is
her requirement that a creatable person must have a FamilySearch id, moved before the pick instead of after
it. And `P2600` where the person has a Geni id, which the old batch did not write at creation at all.

**So the comparison's answer is no.** The old composer keeps running, and the gaps above are the work before
it can be deleted. This is what her condition was for: deleting the old code today would have quietly stopped
writing English labels, CJK labels, dates, sex and three of five relationship kinds on every person created
from then on, and nothing in the new batch's own tests would have failed.
