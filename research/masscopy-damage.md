# The mass copy of people's names: how far it reaches

Question (user, 2026-11-11): for the ~30k people whose English name was
copied into Gothic, which other languages got the same copy, "to see the
degree that the damage has occurred"?

Method: a random sample of 500 of the 30,770 people with a copied Gothic
label (seed 11); all their labels fetched from QLever (122,572 labels,
`data_lake/downloads/masscopy_sample500_all_labels_2026-11-11.csv`); each
language's writing systems from Wikidata (P305 + P282,
`data_lake/downloads/language_code_scripts_2026-11-11.csv`). Exact totals for
the wrong-script languages were then counted one language at a time.

## How far it reaches

The copy put the English name into **about 245 language codes** for nearly
every one of these people (497 of 500 in most of them). Most of those are
Latin-script languages (Dutch, Swedish, Yoruba, Hawaiian...), where a copied
Latin name is redundant now that `mul` exists, but not wrong.

## Where it is clearly wrong: languages not written in Latin script

| Code | Language | Its script | People with the copied Latin name |
|---|---|---|---|
| brh | Brahui | Perso-Arabic | 31,775 |
| sat | Santali | Ol Chiki | 31,758 |
| got | Gothic | Gothic | 30,770 |
| chr | Cherokee | Cherokee syllabary | 30,672 |
| iu | Inuktitut | Inuktitut syllabics | 30,666 |
| cu | Old Church Slavonic | Cyrillic / Glagolitic | 28,691 |
| luz | Southern Luri | Arabic | 28,167 |
| my | Burmese | Burmese | 21,381 |
| tt | Tatar | Cyrillic | 21,317 |
| as | Assamese | Assamese (Bengali) | 2,780 |
| lo | Lao | Lao | 1,806 |

Counts are all people (Q5) whose label in that language equals the English
label, so they include a few hundred copies from other sources (about 220
people have their name copied into every language).

Total: about 260,000 wrong-script labels on people across these 11 languages.

Borderline cases left out: `hak` (Hakka is often written in Pe̍h-ōe-jī, a
Latin script), `bbc` (Batak Toba is mostly written in Latin script today),
`hif` (Fiji Hindi is written in Latin script on Wikimedia), `mo` (deprecated
code).

## What fixing it means

Each wrong-script language needs its own transliterator from Latin names into
its script, like the Gothic one: Cyrillic (tt, cu), Arabic script (brh, luz),
Burmese, Cherokee syllabary, Inuktitut syllabics, Ol Chiki, Assamese, Lao.
The alternative that needs no transliterator is removing the copied label and
relying on `mul`, which is a decision for the user.
