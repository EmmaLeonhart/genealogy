# Small-script languages on Wikidata: how many labels are real?

Counts from QLever's Wikidata index, 2026-11-11 (02:20–02:26 BCDT). "Copied"
means the label is character-for-character identical to the English label.
Gothic and Toki Pona are included for comparison.

| Code | Language (script) | Labels | Copied from en | Copied share | People copied | Descriptions | Aliases |
|---|---|---|---|---|---|---|---|
| got | Gothic (Gothic) | 306,974 | 195,144 | 64% | 30,770 | 246,821 | 419,350 |
| cu | Old Church Slavonic (Cyrillic/Glagolitic) | 199,174 | 194,350 | 98% | 28,691 | 141,798 | 420,281 |
| chr | Cherokee (Cherokee syllabary) | 199,219 | 195,528 | 98% | 30,672 | 254,569 | 419,440 |
| iu | Inuktitut (syllabics) | 198,423 | 195,384 | 98% | 30,666 | 27,902 | 440,876 |
| sat | Santali (Ol Chiki) | 324,869 | 196,803 | 61% | 31,758 | 265,340 | 422,185 |
| bug | Buginese (Lontara) | 243,517 | 236,773 | 97% | 50,576 | 5,803,708 | 421,276 |
| ti | Tigrinya (Ethiopic) | 155,614 | 152,861 | 98% | 227 | 630 | 415,174 |
| ii | Nuosu Yi (Yi) | 154,318 | 152,826 | 99% | 217 | 13 | 415,195 |
| zgh | Standard Moroccan Tamazight (Tifinagh) | 159,477 | 151,951 | 95% | 1 | 1,245 | 132,810 |
| nqo | N'Ko (N'Ko) | 253,565 | 151,871 | 60% | 0 | 35,579 | 155,597 |
| dz | Dzongkha (Tibetan) | 251,829 | 153,171 | 61% | 223 | 71 | 415,705 |
| bo | Tibetan (Tibetan) | 290,656 | 153,154 | 53% | 243 | 223,504 | 442,234 |
| am | Amharic (Ethiopic) | 284,133 | 153,346 | 54% | 310 | 409,750 | 440,370 |
| shn | Shan (Myanmar) | 288,288 | 156,362 | 54% | 1,311 | 14,609 | 420,193 |
| xmf | Mingrelian (Georgian) | 293,671 | 156,378 | 53% | 221 | 458,063 | 416,057 |
| sa | Sanskrit (Devanagari) | 469,247 | 152,950 | 33% | 243 | 350,617 | 439,313 |
| dv | Dhivehi (Thaana) | 524,349 | 504,343 | 96% | 249 | 3,563,318 | 415,310 |
| ka | Georgian (Georgian) | 522,838 | 173,019 | 33% | 357 | 35,656,737 | 632,507 |
| hy | Armenian (Armenian) | 1,072,573 | 307,766 | 29% | 825 | 34,830,964 | 668,737 |
| cop | Coptic (Coptic) | 124 | 4 | 3% | | 19 | 49 |
| tok | Toki Pona (Latin) | 9,761 | 1,363 | 14% | | 2,382 | 2,093 |

`xcl` (Classical Armenian) and
`gez` (Ge'ez) have essentially no labels (0 and 1).

## Extended survey: more obscure scripts (2026-11-11, 02:43 BCDT)

| Code | Language (script) | Labels | Copied from en | People copied |
|---|---|---|---|---|
| arc | Aramaic (Imperial Aramaic/Syriac) | 267,424 | 262,715 (98%) | 216 |
| mni | Meitei (Meitei Mayek/Bengali) | 254,550 | 152,072 (60%) | 1 |
| cr | Cree (syllabics/Latin) | 202,407 | 200,172 (99%) | 33,065 |
| mnc | Manchu (Mongolian) | 6,362 | 89 | 1 |
| egy | Egyptian (hieroglyphs) | 2,687 | 0 | 0 |
| akk | Akkadian (cuneiform) | 1,418 | 0 | 0 |
| bax | Bamum | 44 | 7 | 2 |
| oj | Ojibwe | 36 | 0 | 0 |
| syc | Classical Syriac | 24 | 0 | 0 |
| peo | Old Persian (cuneiform) | 18 | 0 | 0 |
| osa, sog, vai, sux, lis | Osage, Sogdian, Vai, Sumerian, Lisu | 0–8 | 0 | 0 |

- **Aramaic** carries the same ~108k Wikipedia taxonomy templates as Gothic
  (107,601), copied as plain English titles, on top of the Unicode floor.
  None of the 173,174 taxonomy-template items has a sitelink to Gothic or
  Aramaic Wikipedia (they live mainly on Urdu, English, Serbian and Bengali
  Wikipedia), so these got/arc labels do not come from any page in those
  languages; they were generated.
- **Cree** is part of the five-language people copy (33,065 people). Cree is
  written in both syllabics and Latin script, so it is borderline rather than
  clearly wrong.
- **The truly obscure scripts are small and clean:** Egyptian labels are
  hieroglyphs (𓅓, 𓆓𓂧𓇋𓈖), Akkadian labels are cuneiform (𒆳, 𒊓𒂉); none are
  copies. Copying only hit languages that already had a large label footprint.

## What stands out

1. **A floor of about 152,000 copied labels in nearly every language.** Every
   small-script language here has 151k–157k labels identical to English. The
   likely source is the ~150k Unicode-character items, which carry the
   character itself as a label in many languages (Gothic's breakdown showed
   150,446 of them). Confirmed for Tigrinya, Yi and Cherokee: in each,
   149,519 copied labels are on Unicode-character items, plus the same
   sinogram, CJKV, Hangul and encoding-standard character items.
2. **Gothic, Old Church Slavonic, Cherokee, Inuktitut and Santali were filled
   in together.** Each has about 30k people whose label is the English name
   copied verbatim, and 28,571 people carry that identical copy in all five
   languages at once. That is one bulk operation, not five independent ones.
   Which account did it is not yet known; finding out needs a few Wikidata
   API calls on one item's history (for example Q1000721, Budd Porter), which
   are waiting on the user's go-ahead.
3. **The alias counts are nearly the same everywhere** (415k–442k in 15
   languages, 419k for Gothic). In Gothic most of these sat on family-name
   items (255k) and Unicode characters (130k); the near-identical numbers
   suggest the same bulk alias copy across these languages.
4. **The big established languages are different.** Georgian and Armenian
   have 35 million descriptions each, and they are ordinary bot descriptions
   in the real language: Georgian "სამეცნიერო სტატია" (scientific article,
   27.3M) and "ვიკიპედია:კატეგორიზაცია" (4.7M); Armenian Wikimedia category
   (5.7M) and "գիտական հոդված" (scientific article, 5.6M). Buginese's 5.8M are
   "kategori Wikimedia" (5.6M). They have only a few hundred copied people
   labels. Tibetan, Amharic
   and Thaana also have few copied people.
5. **Outside the five-language copy, copied people are few.** The ~220 in
   most languages are people whose name was copied into about 415 languages,
   that is every label language Wikidata has (Richard de Grijs, Virginie
   Duvat, Mika Schneider; mostly little-known researchers). Buginese's 50,576
   copied people are a separate bulk copy, mainly citizens of the US (23,954),
   Japan (10,729), India (4,883), South Korea (2,346) and Australia.
6. **The real labels are translation work.** In Cherokee, Inuktitut, Old
   Church Slavonic and Tigrinya the non-copied labels sampled are mostly
   property names in the native script (Cherokee ᎤᏂᏥ "mother", Old Church
   Slavonic вѣра "religion", Tigrinya ሞያ "occupation").
7. **Copied share is highest where the language has the least real use:**
   98–99% for Old Church Slavonic, Cherokee, Inuktitut, Tigrinya and Yi.
   Coptic is almost empty (124 labels) but what is there is mostly not
   copied.

## Next questions

- Who ran the five-language people copy, and when?
