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
