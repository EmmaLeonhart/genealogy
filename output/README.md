# Gothic label batches (not submitted)

Built 2026-11-11 by `python -m gothic.build_batches` from
`data_lake/downloads/got_targets_people_names_2026-11-11.csv` (QLever).

**Nothing here has been sent to Wikidata.** Submitting is NEEDS-DECISION: the
user decides when and how. An edit of this size normally needs a Project chat
discussion or a bot request first.

## What is in the batches

- `quickstatements/got_names_*.txt`: QuickStatements v1 commands, 5,000 lines
  per file, 43,722 lines in total:
  - 40,486 `Lgot` lines: replace the copied Latin-script `got` label of a
    person, family name or given name with a Gothic-script transliteration.
  - 3,236 `Lmul` lines: add a `mul` label (the current Latin-script name) to
    items that had none.
- `batch_summary.csv`: one row per item: new `got` label, `mul` added (if any).
- `skipped.csv`: 635 items left alone:
  - 290 already have a Gothic-script label.
  - 238 have a `got` label that differs from both `mul` and English; these
    need a human look.
  - 107 have a non-Latin-script name.
- `precedent_eval.csv`: the transliterator scored against Gothic Wikipedia's
  own titles (12% exact, 0.79 mean similarity).

## A random sample

Each name is transliterated with rules for the person's language (from
citizenship, name language or native language; `rules_language` in
`batch_summary.csv`). English-language people and people with no known
language use CMUdict pronunciations; others use spelling rules for their
language.

| Current `got` label | Language rules | New `got` label |
|---|---|---|
| Ian Hume | en | 𐌴𐌹𐌰𐌽 𐌷𐌾𐌿𐌼 |
| Robert Hoeggen | nb | 𐍂𐍉𐌱𐌰𐌹𐍂𐍄 𐌷𐍉𐌰𐌹𐌲𐌲𐌰𐌹𐌽 |
| Jana Záhumenská | sk | 𐌾𐌰𐌽𐌰 𐌶𐌰𐌷𐌿𐌼𐌰𐌹𐌽𐍃𐌺𐌰 |
| Martina Belušková | sk | 𐌼𐌰𐍂𐍄𐌹𐌽𐌰 𐌱𐌴𐌻𐌿𐍃𐌾𐌺𐍉𐌱𐌰 |
| Steffi Weichelt | de | 𐍃𐍄𐌰𐌹𐍆𐍆𐌹 𐍅𐌰𐌹𐌷𐌰𐌹𐌻𐍄 |
| Siv Hemmingsen | da | 𐍃𐌹𐌱 𐌷𐌰𐌹𐌼𐌼𐌹𐌲𐌲𐍃𐌰𐌹𐌽 |
| Hsueh Ching-Hua | zh | 𐌷𐍃𐌿𐌴𐌷 𐍄𐍃𐌹𐌲𐌲-𐌷𐌿𐌰 |

Rules used: en 15,902; de 5,702; zh 2,245; da 1,838; es 1,648; ja 1,452;
cs 1,338; nb 892; id 813; ms 804; th 753; sk 598; sv 490; others fewer.

## Known weaknesses

- **English given names on non-English people** follow the person's language:
  Johnny Børlum (Danish) → 𐌾𐌰𐌿𐌷𐌽𐌽𐌴𐌹, not 𐌳𐌾𐌰𐌿𐌽𐌽𐌴𐌹.
- **Wade-Giles and other older romanizations** are read as pinyin (Hsueh).
- **Countries with several official languages** pick one code (Switzerland:
  de; India: English rules when English is listed).
- About 10k people have no language on Wikidata and get English rules.
- The Gothic Wikipedia precedent is itself split on several points (see
  `docs/gothic-transliteration.md`); the majority form is used.

# Toki Pona label batches (not submitted)

Built 2026-11-11 by `python -m tokipona.build_batches`. Rules:
`docs/toki-pona-names.md`, from the 800 existing `jan ...` labels on Wikidata.

- `quickstatements/tok_people_*.txt`: 31,204 `Ltok` lines adding
  `jan <name>` labels to the people in the Gothic target set that have no
  `tok` label yet. This target set is an assumption (see `INTENT.md`); the
  user decides the real one.
- `tok_batch_summary.csv`: name, new label and the language whose rules were
  used (en 7,105; de 5,693; zh 2,225; da 1,847; es 1,685; cs 1,307; ...).
- `tok_precedent_eval.csv`: scored against 779 existing `jan` labels: 151
  exact (19%), at least one identical name word in 479 (61%), similarity 0.83.
  The existing labels are hand-made and often keep only one part of the name
  (jan Loka for Federico García Lorca), so exact agreement is capped.

| Name | Rules | New `tok` label |
|---|---|---|
| Cheryl Seinen | nl | jan Seli Seinen |
| Nadine Julien | en | jan Nasin Sulijan |
| Joana Eduardo | pt | jan Jowana Etuwato |
| Konstantin Abramov | ru | jan Konsansin Apamo |
| Craig Cooper | en | jan Ke Kupa |
| Muhammad Hafifi Hashim | ms | jan Muwama Apipi Asin |

Family-name and given-name items are not included: their existing `tok`
labels are plain Latin copies, and whether to adapt them is NEEDS-DECISION.

# Mass-copy fix batches (not submitted)

About 32,480 people had their English name copied verbatim into non-Latin-script
languages (`research/masscopy-damage.md`). These batches replace each copy with
a transliteration into that language's script and add `mul` where missing.
Built by `python -m masscopy.build_mul` and `python -m masscopy.build_labels`.

| File | Labels | Notes |
|---|---|---|
| `quickstatements/mul_masscopy_01.txt` | 398 `Lmul` | the other 3,236 missing `mul` labels are in the Gothic batches |
| `quickstatements/tt_masscopy_*.txt` | 21,257 `Ltt` | Tatar Cyrillic; scored on 400 existing tt labels of English speakers: 12% exact, a word identical 63%, similarity 0.80 |
| `quickstatements/cu_masscopy_*.txt` | 28,610 `Lcu` | Old Church Slavonic Cyrillic (є, оу, final ъ/ь) |

Gothic for these people is covered by the `got_names_*` batches above. Still to
come: Brahui and Southern Luri (Arabic script), Cherokee, Inuktitut, Santali,
Assamese, Burmese, Lao.

| Name | Rules | Tatar |
|---|---|---|
| Ann-Sofi Bergman | sv | Ан-Софи Бергман |
| Éva Ráduly | hu | Эва Радули |
| Bernd Kaluza | de | Бернд Калутса |
| Anette Holrik | de | Анетте Һолрик |

| Name | Rules | Old Church Slavonic |
|---|---|---|
| Chiang Mei Yi | zh | Чиангъ Мєи И |
| Burroughs | en | Баррозъ |
| Hoffschulze | de | Хоффшоултсє |
| Aman Santosa | id | Аманъ Сантоса |
