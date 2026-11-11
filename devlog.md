# Devlog

## 2026-11-10/11, session 1

- Surveyed `got` and `tok` labels through QLever (counts, item classes,
  copy-of-English share). Snapshots in `data_lake/downloads/`.
- An edit-history sampler against the Wikidata API hit HTTP 429 and was
  stopped at the user's request; the approach was wasteful (per-item full
  histories plus full-content bisection). Not kept.
- Collected Gothic Wikipedia's titles for people and names (220) as the
  transliteration precedent.
- Work mode started 2026-11-11 01:45 BCDT; private repo
  `wikidata-gothic-script-labels` created.

## 2026-11-11

- Wrote `docs/gothic-transliteration.md`: name transliteration rules derived
  from Gothic Wikipedia's 220 titles for people and names (sound-based, ai/au
  vowels, ch 𐍄𐍃, sh 𐍃𐌾, j 𐌳𐌾, ng 𐌲𐌲, v 𐌱; -s off by default because 120 of
  182 consonant-final words lack it).
- Wrote `gothic/transliterate.py` (CMUdict pronunciations mapped to Gothic,
  spelling fallback, doubled letters kept, unstressed vowels from spelling) and
  14 pytest tests.
- Scored it against Gothic Wikipedia's titles with `gothic/evaluate_precedent.py`:
  182 names, 22 exact (12%), 25 exact ignoring -s (14%), mean character
  similarity 0.79. The lowest scores are historical Germanic names that Gothic
  Wikipedia rebuilds as Gothic forms (Theodemir -> 𐌸𐌹𐌿𐌳𐌰𐌼𐌴𐍂𐍃), which are not
  the targets. Results in `output/precedent_eval.csv`.
- Pulled the target set (41,121 people, family names and given names with a
  `got` label) from QLever. About 37k copy an existing `mul` label; 3,236 have
  no `mul`; 290 already have Gothic script.
- Built the QuickStatements batches with `gothic/build_batches.py`: 40,486
  Gothic `got` labels and 3,236 `mul` additions in `output/quickstatements/`
  (not submitted). Sample and known weaknesses in `output/README.md`.
- Added CI (GitHub Actions, pytest).
- Transliteration now follows each person's language (citizenship official
  language, name language, native language; fetched from QLever into
  `data_lake/downloads/got_targets_languages_2026-11-11.csv`). CMUdict is used
  only for English-language people and people with no known language; 14
  languages have their own spelling rules (German ch -> 𐌷, Spanish j -> 𐍇,
  Czech/Polish diacritics, pinyin, Hepburn...). Fixed ck being doubled.
  26 tests pass. Batches rebuilt (same counts: 40,486 got, 3,236 mul).
- Toki Pona: pulled the 1,189 existing `tok` labels on people and names as
  precedent (800 people use `jan` + adapted name; family/given-name items are
  mostly copies). Rules in `docs/toki-pona-names.md`. Wrote
  `tokipona/transliterate.py` + 8 tests (34 total pass). Scored against 779
  existing `jan` labels: 16% exact, 58% with at least one identical name word,
  similarity 0.83 (`output/tok_precedent_eval.csv`).
- Built Toki Pona batches (`tokipona/build_batches.py`): 31,204 `jan ...`
  labels for people in the Gothic target set with no `tok` label (target set
  is an assumption pending the user). Fixed vowel pairs (Jae, Weißling) and
  glides that formed forbidden ji/wu. 35 tests pass; precedent score now 19%
  exact, 61% one word identical.
- Surveyed 21 small-script languages via QLever (`research/scripts-survey.md`,
  data in `data_lake/downloads/script_languages_*`). Nearly all have a floor of
  ~152k labels copied from English; Gothic, Old Church Slavonic, Cherokee,
  Inuktitut and Santali share one bulk copy of ~30k people's English names
  (28,571 people identical in all five). Georgian and Armenian have 35M
  descriptions each but few copied people.
- Confirmed the ~152k copied floor is Unicode-character items (149,519 in
  ti/ii/chr), and that Georgian/Armenian/Buginese description counts are
  ordinary bot descriptions (scientific article, Wikimedia category).
- Measured copied people labels in the remaining 8 languages (about 220 each,
  Shan 1,311): the 30k copy is confined to got/cu/chr/iu/sat. Sampled real
  labels: mostly native-script property names.
- The ~220 copied people in most languages have their name in ~415 languages
  (all of them); Buginese's 50k copied people are a separate copy (US, Japan,
  India, South Korea, Australia).
- Damage check for the mass copy (`research/masscopy-damage.md`): the copied
  English names reach ~245 language codes; the clearly wrong ones are 11
  non-Latin-script languages with ~260k copied people labels (brh 31,775,
  sat 31,758, got 30,770, chr 30,672, iu 30,666, cu 28,691, luz 28,167,
  my 21,381, tt 21,317, as 2,780, lo 1,806).
- Extended survey to 15 more obscure-script codes: Aramaic is 98% copied
  (Unicode floor + 107,601 taxonomy templates); Cree has 33,065 copied people
  (part of the mass copy); Egyptian, Akkadian and other ancient scripts are
  small and contain no copies.
- Taxonomy templates: 173,174 items, none with a got or arc Wikipedia
  sitelink, so their got/arc labels are generated, not page titles.
- Checked Help:QuickStatements: labels can be removed by setting them to an
  empty string, so removal is possible through QuickStatements too (corrects
  an earlier claim in chat that it was not).
- Mass-copy fix, steps 1-2: target set of 32,480 people with 259,783
  wrong-script labels across 11 languages
  (`data_lake/downloads/masscopy_targets_2026-11-11.csv`); `mul` batch adds
  398 labels (`output/quickstatements/mul_masscopy_01.txt`), the other 3,236
  missing `mul` labels are already in the Gothic batches.
- Shared name pipeline: `names/phonemes.py` (CMUdict for English, spelling
  rules for 17 languages incl. Turkish, generic š/č/ž), `names/writers.py`
  registry, `names/evaluate.py` scorer. Cyrillic writer `names/cyrillic.py`
  (Tatar һ/җ; Old Church Slavonic є, оу, ꙗ, final ъ/ь). Tatar scores 12% exact,
  63% a word identical, 0.80 similarity on 400 existing labels. Batches: tt
  21,257, cu 28,610 (`masscopy/build_labels.py`). 51 tests pass.
