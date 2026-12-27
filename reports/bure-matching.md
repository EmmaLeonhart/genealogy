# The Bure exports matched to Geni (2026-12-27)

Emma, 2026-12-15: "Resolve the Bure people between FamilySearch and Geni, using the FamilySearch export she started on
2026-12-15 from L5B6-YV3". Everything here came from saved files; Geni was not opened and FamilySearch was not changed.

**23,584 of the 116,572 people in the two exports are matched to a Geni profile** (7,116 of 31,497 in the Fartegn
export, 18,377 of 90,001 in the Gamle Olof export; some people are in both).

| How | People |
|---|---|
| Same dates, names and relatives (`familysearch-geni-by-dates.py`) | 15,894 |
| Through a matched parent or child (`familysearch-parent-step.py`) | 6,296 |
| Already joined on Wikidata | 1,394 |

2,001 of the 5,470 people on `bure-roster.tsv` are matched. 1,539 Wikidata items would gain a FamilySearch id.

## Accuracy

Of the date matches Wikidata already knew, 568 of 570 agree. One of the two (Eskil Magnusson) has the same name and
years on both Geni profiles. Random samples were read by hand; a few parent matches with birth years up to 30 apart
are less certain than the rest.

The child step had confused brothers and sisters given a dead child's name (Anders Pehrsson, born 1790, went onto
Anders Persson, born 1798). It now allows two years' difference from 1690, ten from 1550, thirty before that.

## The 92,988 not matched

| Why | Born before 1700 | 1700s | 1800 to 1849 | 1850 or later | No birth year | All |
|---|---|---|---|---|---|---|
| A relative is matched, this person not found in our Geni tree | 3,548 | 11,816 | 7,315 | 3,115 | 1,174 | 26,968 |
| No relative is matched | 8,919 | 19,308 | 13,101 | 21,816 | 2,876 | 66,020 |

"Not found" includes people whose names or years disagreed too much to accept. Whether the rest are on Geni at all is
not known: our saved tree is only the part of Geni that has been exported.

## Doubles

- `bure-two-geni-profiles.tsv`: people who fit two Geni profiles, nearly always the same person twice on Geni.
- 269 Geni profiles are matched by more than one FamilySearch record: probable FamilySearch duplicates, not each checked.
