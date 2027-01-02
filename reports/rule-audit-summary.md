# The rule audit of genealogy.order.life, 2027-01-01/02

The first step of the pipeline reform, in Emma's words in the queue item: "genealogy's CLAUDE.md and
docs/rules, rule by rule, each marked enforced, only written down or out of date, with counts and an example
of each." Every row, with its evidence, is in `reports/rule-audit.tsv`; `scripts/rule_audit.py` finds the
rules so the list cannot quietly lose one.

A rule here is a paragraph carrying the repo's own ⛔ marker. There are **175** of them across 6,915 lines.

| page | rules | enforced | written down only | out of date |
| --- | ---: | ---: | ---: | ---: |
| `CLAUDE.md` | 107 | 42 | 25 | 40 |
| `docs/rules/names.md` | 24 | 8 | 15 | 1 |
| `docs/rules/wikidata-editing.md` | 18 | 4 | 8 | 6 |
| `docs/rules/collector-and-browser.md` | 13 | 1 | 3 | 9 |
| `docs/rules/working-here.md` | 7 | 0 | 6 | 1 |
| `docs/rules/ci-and-pipeline.md` | 3 | 0 | 2 | 1 |
| `docs/rules/corpus-and-tree.md` | 3 | 2 | 1 | 0 |
| **all** | **175** | **57** | **60** | **58** |

## What each verdict means for the rewrite

**Enforced (57).** Something in the code or CI actually holds it. These are the rules a rewrite must carry
over deliberately, because deleting the code deletes the rule: `PLAC` excluded from `KEEP_TAGS`; the five
caps with their counters; `PROTECTED_ITEMS`; `LABEL_LANGUAGES` as the one gate on the written batch;
`retire_applied_labels`, which stops a hand application becoming a claim asserted forever; the start date as
a UTC gate rather than a switch; `qns.py` as the single place a namespaced Q is stripped; and the absence of
`--also out/wikidata-tree.ged`, which is a rule enforced by something *not* being there.

**Written down only (60).** Nothing checks it, and for about a third of them nothing should: eight are her
written identity principles, which she has ruled must never become code, and another eight are measurements
kept so a refuted idea is not proposed again. The rest are rules a session holds by reading them -- which
works until a session does not read them. The clearest case is § *NEVER GREP THE WHOLE CORPUS*, written in
three places, enforced nowhere, and broken by the session writing this audit.

**Out of date (58).** A third of every rule in the repo. They fall into four kinds, and the count matters
more than any single entry:

* **Geni work, 19 rules.** Geni is not accessed at all any more. The whole of the path-runner section, most
  of `collector-and-browser.md`, the session-start QuickStatements loop, the daily audit-then-run loop, the
  Monte Carlo round. **Every script they name is still in `scripts/`** -- `pathrun.js`,
  `daily-audit-sample.py`, `qs-loop-status.py`, `hold-live-creations.py` -- so a session that checks whether
  the machinery exists finds it and concludes the rule is live.
* **The decks, 6 rules.** NO DECKS, EVER was ruled 2026-10-04 and the pipeline still builds three of them on
  every run, publishes two as pages and links one from the daily-batch issue.
* **Deleted machinery, 8 rules.** `scripts/wikidata-edit-run.py` does not exist, so the automatic sender, the
  noticeboard gate and the receipt rule govern nothing -- while the pipeline still composes
  `wikidata-garborg-day-auto.txt` on every run for that missing sender to send. `morning-batch.yml`,
  `ring-watch.yml` and `reports/bio-qids.tsv` are gone the same way.
* **Superseded in place, the rest.** Rules marked superseded in their own text, or overridden later by the
  private repo, kept so the reversal stays legible. Those are working as intended.

## The one finding that is not a rule's fault

§ *A GUARD IN ONE EMITTER IS NOT A GUARD* says "there are two emitters; rules live in `namemodel`". There are
15 importers of `namemodel`, and the `mul` guard had **four** definitions, none of them there, which did not
agree: the newest passed fullwidth Latin letters. The newest was written on 2027-01-01 by the session running
this audit. It is now one definition, in `namemodel`.
