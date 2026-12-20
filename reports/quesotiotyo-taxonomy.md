# Quesotiotyo's edits on our items, by type

Emma, 2026-12-19: "what I want is for you to categorize his edits, his recent edits that
touched mine, based off of a taxonomy."

**137 edits, on 110 of our items, 18-20 December.** "Ours" means an item carrying a Geni
(P2600) or FamilySearch (P2889) id: 111 of the 2,235 items he touched in that window, out of
3,000 edits in all.

| n | type | example |
| --- | --- | --- |
| 87 | bulk edit, property not named in the comment | Q47540750, QuickStatements 3.0 |
| 24 | name parts added, P734 / P735 / P5056 | Q75512037, P735 -> Q107404542 |
| 6 | mul label removed | Q141672709, LabelLister, en + mul |
| 5 | FamilySearch id added, P2889 | Q120868067, G3ZQ-PS5 |
| 2 | other identifier added, P1819 genealogics | Q75512050, I00483679 |
| 1 | label reworded | Q142619213, "proper capitalization" |
| 1 | Geni id changed, P2600 | Q141672709 |
| 1 | **undo of our edit** | Q141679715, "those are her husband's given names" |
| 10 | citizenship P27, references on P22 and P21, misc | Q120868067 |

## What it adds up to

**One edit in 137 undoes anything of ours.** He is overwhelmingly adding: name items,
identifiers, references, citizenship. That is the same campaign this repo runs, through the
same tool.

**The one undo is correct.** Geni puts the husband in the GIVN field and something downstream
took it as the wife's name, which is a defect this repo's own rules already name: "A NAME FIELD
THAT NAMES A RELATIVE IS NOT A NAME."

## Which types the pipeline now corrects, and which need nothing

- **mul label removed (6)** — corrected. `promote-latin-mul.py` fills an empty mul from the
  Latin name already on the item, so these come back on the next batch.
- **label reworded (1), Geni id changed (1)** — nothing to do, and nothing will fight him:
  those labels were emitted 2026-10-09 and `reports/label-edits-emitted.tsv` stops re-emission.
- **name parts, identifiers, references, citizenship (118)** — additions. Nothing to correct.

So of the nine types, exactly one produced work for us, and it is six items.
