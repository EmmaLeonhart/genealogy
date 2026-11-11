# Queue

Current step: 1. Gothic labels for people, family names and given names.

4. Pull the target set from QLever: people, family names and given names with
   a `got` label equal to a Latin-script label, plus whether each has a `mul`
   label.
5. Generate QuickStatements batches: `Lgot` replacements (Gothic script) and
   `Lmul` additions where missing. Sample them for review in
   `output/README.md`. Do not submit (NEEDS-DECISION: user).
6. Set up CI (GitHub Actions running pytest).
