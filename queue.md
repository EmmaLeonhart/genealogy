# Queue

Current step: 2. Toki Pona labels.

1. Pull the precedent: every `tok` label on people, family names and given
   names, with its `mul`/`en` label (QLever) into `data_lake/downloads/`.
2. Derive the Toki Pona name rules from it (the `jan` prefix, how sounds map
   onto Toki Pona's syllables, what happens to clusters and final consonants)
   in `docs/toki-pona-names.md`, with the examples behind each rule.
3. Write `tokipona/transliterate.py` with pytest tests, and score it against
   the existing `tok` labels the way the Gothic one was scored.
4. Target set for Toki Pona batches: NEEDS-DECISION (user). Unlike Gothic,
   existing `tok` labels are mostly real, so there is nothing to replace; the
   question is which items should get new `tok` labels. Assumption until told
   otherwise: the same 41k people and names as the Gothic batches.
