# Queue

Current step: 4. Fix the mass copy across scripts (user decision 2026-11-11).

0. Fix plan for the mass copy (see `research/masscopy-damage.md`): ~260k
   wrong-script people labels in brh, sat, got, chr, iu, cu, luz, my, tt, as,
   lo. Transliterate per script, or remove and rely on `mul`:
   NEEDS-DECISION (user). Both work through QuickStatements: a label is
   removed by setting it to an empty string (`Q123<TAB>Ltt<TAB>""`, per
   Help:QuickStatements, checked 2026-11-11). If transliterate: start with the Cyrillic pair (tt,
   cu), reusing the Gothic pipeline's language-aware structure.

1. Target set: every person whose label in any of the 11 wrong-script
   languages (brh, sat, got, chr, iu, cu, luz, my, tt, as, lo) equals the
   English label, with their `mul`/`en` labels and which languages are copied
   (QLever, one query per language).
2. `mul` batch: add `mul` (the copied Latin name) to those without one.
3. Generalize the name pipeline: one phoneme step (CMUdict for English,
   spelling rules otherwise) feeding per-script writers, as in `tokipona/`.
4. Per script, in this order, each with precedent from existing native-script
   labels on people (QLever sample), tests, a sample table and a batch:
   Cyrillic (tt, cu); Arabic script (brh, luz); Cherokee syllabary (chr);
   Inuktitut syllabics (iu); Ol Chiki (sat); Assamese (as); Burmese (my);
   Lao (lo).
