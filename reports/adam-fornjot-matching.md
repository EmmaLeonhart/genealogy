# The Adam and Fornjot exports matched to Wikidata and Geni (2026-12-27)

Emma, 2026-12-17: "Entity resolution on the Adam and Eve descendants export", beginning with the descendants of Fornjot
(wd:Q389673). Everything here came from saved files; Geni was not opened, and nothing was sent to Wikidata or FamilySearch.

| Export | People | Matched | To a Wikidata item | To a Geni profile | Items that would gain a FamilySearch id |
|---|---|---|---|---|---|
| Adam and Eve, descendants | 17,612 | 1,355 | 1,239 | 507 | 1,135 |
| Fornjot, descendants | 15,034 | 4,286 | 2,490 | 3,770 | 1,266 |

| How | Adam | Fornjot |
|---|---|---|
| Through a matched parent or child (`familysearch-parent-step.py`) | 952 | 2,373 |
| Same name, years and relatives on Wikidata (`familysearch-wikidata-by-relatives.py`, new) | 360 | 433 |
| The FamilySearch id was already on Wikidata | 39 | 1,116 |
| Same dates, names and relatives on Geni (`familysearch-geni-by-dates.py`) | 4 | 364 |

## Accuracy

- Direct Wikidata matches: of the 458 pairs Wikidata already knew, 453 came out right.
- Parent and child matches: 80 read by hand after the last change. Three are doubtful: Gerard of Hawarden, Mstislav
  Rostislavich (put on his namesake's reversed name, Rostislav) and Guillaume II d'Arles. The rest look right.
- A first sample had shown people matched on a family name alone (Joreidur Hallsdottir on Rannveig Hallsdottir). The given
  name must now agree too, in any of the usual languages. 599 matches went and 126 new ones came in, over all exports.
  A few of the 599 were probably right; the script skips what it cannot tell.

## Not matched

| Why | Adam | Fornjot |
|---|---|---|
| A relative is matched, this person not found or skipped as unclear | 1,962 | 3,714 |
| No relative is matched | 14,295 | 7,034 |

In the Adam export, 3,088 of the second group were born in 1500 or later and 6,502 have no birth year.
