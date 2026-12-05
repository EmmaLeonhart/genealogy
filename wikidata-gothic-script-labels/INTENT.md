# What this project is for

_Maintained by Claude: a running read of what the user is trying to do. It is
analysis, not a transcript, and it changes as understanding improves._

Work mode started: 2026-11-11 01:45 BCDT (from `date`), when the user said
"Yeah so lets automate gothic labels".

## Current understanding

Survey and improve labels on Wikidata in small-script and constructed languages,
starting with Gothic (`got`).

Session 1 found that Gothic labels on Wikidata are numerous (306,974) but almost
none of them are Gothic. About 195k are exact copies of the English label
(Unicode characters, people, names, clubs, asteroids). About 108k are Gothic
Wikipedia taxonomy-template titles with only the namespace word in Gothic.
Roughly 1.4k are real Gothic text, mostly on lexemes. Toki Pona (`tok`, 9,761
labels) is the opposite: 86% differ from English and look like real
translations.

The user's goal, in their words: "a large-scale application of a lot of Gothic
labels to certain individuals. Plus, as well, like turning the currently English
labels into Gothic." The targets are people, family names and given names.

Order of work, as the user gave it (strict order):
1. Automate Gothic labels for people, family names and given names.
2. Then automate Toki Pona labels.
3. Then research Tibetan, Georgian, Armenian, Ethiopic (Amharic) "and any
   other really obscure scripts".

## Constraints the user gave in chat

- **Transliterate into Gothic script** rather than delete the copied labels:
  "imo we transliterate into Gothic script".
- **Follow Gothic Wikipedia's precedent** for how names are transliterated:
  "Use Gothic wikipedia precedent".
- **mul labels:** "These people are eventually gonna have the mul labels take
  over. I think almost all of them likely have mul labels, and we should apply
  mul labels to them if they do not have it."
- **No request floods against Wikimedia.** The user stopped my edit-history
  script ("stop the fucking mass ip ban generator script") after it hit HTTP
  429s. Do bulk reads through QLever (qlever.dev), not the Wikidata API. Any
  Wikidata API use: sequential, throttled, and it stops on the first 429
  instead of retrying.
- The user suspects much of the bulk Gothic labelling came from
  User:Florentyna (unverified; a 2-item partial sample showed Theknightwho).

## Assumptions

- "Automate" means building the pipeline that produces Gothic labels (and mul
  labels) as QuickStatements batches; the user runs them gradually (settled
  2026-11-11, see "Settled in chat").
- Name rules come from Gothic Wikipedia's ~220 article titles about people and
  names (see `data_lake/downloads/`), which are pronunciation-based with
  Wulfila's ai/au vowel conventions.

## Settled in chat

- Toki Pona mononyms are not a concern for automation. The user: "it was a
  theoretical issue, but it just kind of doesn't happen in reality ... a lot
  of Tokipona figures gave themselves mononyms, but ... it's not a real
  concern." The data agrees: 67 of 800 `jan` labels are mononyms (famous
  people and community figures, who already have `tok` labels and are
  excluded from the batches). Generated labels use the regular full-name form.

- Who did the mass copying does not matter. The user: "I don't care who did
  it." Dropped the API lookup.
- Next focus (user): for the people in the mass copy, check their other
  languages "to see the degree that the damage has occurred", so their labels
  can be fixed "across a lot of scripts", which is "going to be less
  controversial because we're fixing something that's really clearly an
  error."

- Delivery: the batches reach Wikidata through QuickStatements, gradually.
  The user: "they'll be reaching wiki data through quick statements
  gradually." The user submits them; nothing is submitted from here. The user
  expected a bot to remove labels duplicated by `mul` over time; about 37k of
  the 41k Gothic targets still carry a copy identical to `mul`.

- Fix for the mass copy (decided 2026-11-11). The user: "for all of these
  mass copied labels, ... it applies a multi-language label if they're not
  there, and for all these languages that basically effectively are like
  totally overridden by these like bad labels, ... we'll be applying labels
  that are decent to them." Read as: add `mul` where missing, and transliterate
  into each wrong-script language (not remove). Delivered as QuickStatements
  batches like the Gothic ones.

## Open questions

- Toki Pona target set: which items should get new `tok` labels?
  NEEDS-DECISION (user). Assumed for now: the people in the Gothic target set
  without a `tok` label (31,204). Family/given-name items' `tok` labels are
  plain copies like the Gothic ones; adapt them or leave them? NEEDS-DECISION.

- Add the Gothic nominative -s to names (Gothic Wikipedia does it
  inconsistently)? NEEDS-DECISION (user).
- English j as 𐌳𐌾 or 𐌳𐌶 (both used on Gothic Wikipedia)? NEEDS-DECISION (user).
- (Settled by default, 2026-11-11) Non-English names use spelling rules for
  the person's language (citizenship/name/native language); CMUdict only for
  English-language people. The user can override.

## Confidence

High on the goal and the order of work; medium on the transliteration details.
