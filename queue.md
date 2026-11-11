# Queue

Current step: 1. Gothic labels for people, family names and given names.

1. Derive the transliteration rules from Gothic Wikipedia's titles
   (`data_lake/downloads/gotwiki_people_and_names_titles.csv`): write them up
   in `docs/gothic-transliteration.md` with the examples behind each rule.
2. Write `gothic/transliterate.py`: Latin name → Gothic script, following those
   rules (English pronunciation via CMUdict where available, spelling rules
   otherwise), with pytest tests built from the Gothic Wikipedia titles.
3. Measure it: run against the ~220 Gothic Wikipedia titles and report how
   many it reproduces exactly and where it differs.
4. Pull the target set from QLever: people, family names and given names with
   a `got` label equal to a Latin-script label, plus whether each has a `mul`
   label.
5. Generate QuickStatements batches: `Lgot` replacements (Gothic script) and
   `Lmul` additions where missing. Sample them for review in
   `output/README.md`. Do not submit (NEEDS-DECISION: user).
6. Set up CI (GitHub Actions running pytest).
