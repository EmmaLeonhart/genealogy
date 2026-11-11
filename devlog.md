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
