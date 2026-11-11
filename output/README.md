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

| Current `got` label | New `got` label |
|---|---|
| Ian Hume | 𐌴𐌹𐌰𐌽 𐌷𐌾𐌿𐌼 |
| Robert Hoeggen | 𐍂𐌰𐌿𐌱𐌰𐌹𐍂𐍄 𐌷𐍉𐌰𐌹𐌲𐌲𐌰𐌹𐌽 |
| Kari Ikonen (+ mul) | 𐌺𐌰𐌹𐍂𐌴𐌹 𐌹𐌺𐍉𐌽𐌰𐌹𐌽 |
| Jana Záhumenská | 𐌳𐌾𐌰𐌽𐌰 𐌶𐌰𐌷𐌿𐌼𐌰𐌹𐌽𐍃𐌺𐌰 |
| Martina Belušková | 𐌼𐌰𐍂𐍄𐌴𐌹𐌽𐌰 𐌱𐌴𐌻𐌿𐍃𐌺𐍉𐌱𐌰 |
| Klaus Tröger | 𐌺𐌻𐌰𐍅𐍃 𐍄𐍂𐍉𐌲𐌰𐌹𐍂 |
| Steffi Weichelt | 𐍃𐍄𐌰𐌹𐍆𐍆𐌴𐌹 𐍅𐌰𐌹𐌺𐌷𐌰𐌹𐌻𐍄 |
| Sebastian Haardt | 𐍃𐌰𐌹𐌱𐌰𐍃𐍄𐍃𐌰𐌽 𐌷𐌰𐌰𐍂𐌳𐍄 |

## Known weaknesses

- **Non-English names get English pronunciations** when CMUdict knows the
  word: Sebastian → 𐍃𐌰𐌹𐌱𐌰𐍃𐍄𐍃𐌰𐌽 (English "Sebastchan"), Jana → 𐌳𐌾𐌰𐌽𐌰 (j as
  English j). Fix: use the person's language (citizenship or native-language
  property) to pick spelling rules instead of CMUdict for non-English names.
- German ch is written 𐌺𐌷 by the spelling fallback (Weichelt), not 𐌷.
- The Gothic Wikipedia precedent is itself split on several points (see
  `docs/gothic-transliteration.md`); the majority form is used.
