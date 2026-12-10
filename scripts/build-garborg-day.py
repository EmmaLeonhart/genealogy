"""One day's Garborg batch: everything that can run in a SINGLE QuickStatements run.

    python scripts/build-garborg-day.py

**Established 2026-08-24, after running the previous day's file.** Only part of it could
run: many statements needed links that could not exist yet — siblings that should be
connected to each other but could not be, because the connection needed QIDs the same batch
had just created. That is the practical limit of what a QuickStatements batch can do, and
each day is one full run of what the frontier allows.

So the rule is: **a statement goes in only if both ends already have a QID.** Nothing
deferred, nothing commented out, nothing that fails. What could not run today becomes
tomorrow's batch, because tomorrow those items exist.

`reports/garborg-qids.tsv` is the ledger of who has one. It is filled from **the account's
Wikidata contributions**, not from a bulk download: the contributions are what say which
items have just been created. The account is 日巫女.

Each day therefore does three things, all runnable:

1. **Close the links that yesterday's creations made possible** — the reciprocal `P40`
   from the parents, and `P3373` among siblings who all have QIDs now.
2. **Create the next ring**, everyone one edge away from someone who has a QID.
3. **Link the new people to anything that already exists** — parents, spouses,
   siblings — but never to each other, because they are being minted right now.

Labels come with `ja` and `zh` from `reports/garborg-name-transliterations.tsv`: names go
in languages other than English, Japanese and Chinese at a minimum (2026-08-24).

Writes `reports/wikidata-garborg-day.txt` and `reports/garborg-carry-forward.tsv`.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import csv
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
csv.field_size_limit(1 << 30)
sys.stdout.reconfigure(encoding="utf-8")

from datequals import date_quals  # noqa: E402
import descriptions  # noqa: E402 -- the one description rule, shared with the FamilySearch batch
import qs_v1  # noqa: E402 -- the one module that knows what a CREATE block is
from tanba_batch_block import tanba_blocked_qids  # noqa: E402 — day batch must never edit Tanba
from namemodel import (  # noqa: E402
    qualifier_value,
    aliases_for, classify, classify_fields, load_plan,
    names_a_relative as _namemodel_names_a_relative,
    lead_with_given_name, own_given_name, married_is_primary, married_name_of,
    creation_label_debris, drop_description_suffix, drop_repeated_patronymic, generation_suffix_key,
    normalise_generation_suffix, native_generation_labels, patronymic_culture, statements_for,
    suffix_is_native)


def _load_gaps():
    """`garborg-existing-gaps.py` has a hyphen, so `import` cannot reach it."""
    import importlib.util
    path = Path(__file__).resolve().parent / "garborg-existing-gaps.py"
    spec = importlib.util.spec_from_file_location("garborg_existing_gaps", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.existing_state


existing_state = _load_gaps()

NEWLINE = chr(10)
ROOT = Path(__file__).resolve().parent.parent

#: **Ruled 2026-08-25:** sibling relationships are too numerous to send at once, so sibling
#: adding is limited per day. This builder was
#: emitting **162** `P3373` in one file. Siblings grow as the SQUARE of a family -- nine
#: children is 72 statements by itself -- while parents grow linearly, so a batch that looks
#: balanced by people is mostly sibling links by statement. The cap is per DAY across every
#: batch, so it is shared with `build-missing-reciprocals.py`, and the overflow is carried
#: rather than dropped: the statements are correct, there are just too many at once.
#: ⛔ **5x, 2026-09-28 (Emma, by AskUserQuestion):** the browser QuickStatements runs take ~2,500 to 3,000
#: edits an hour with no refusals (`reports/browser-run-rates.csv`); the caps were set for the old QuickStatements.
#: ⛔ **Back to a fifth, 2026-10-08 (Emma's answer "Scale back" to the 2026-10-06 scope question):** one batch a
#: day, about 2,000 edits; every serious incident fell in the fast weeks and was found days later.
SIBLING_CAP = 60
#: Existing sibling statements given `P1039` a day (ruled 2026-09-26: 40, like siblings).
SIBLING_KINSHIP_REPAIR_CAP = 40
#: Existing `P5056` statements given their culture role a day (the Spak model, 2026-10-02;
#: 358 measured on 180 people).
PATRONYMIC_ROLE_REPAIR_CAP = 100
#: Relational labels re-anchored on the father per run (queue item 2026-09-27; 95 measured).
RELATION_RELABEL_CAP = 100
#: NN items of ours given their relational labels a day after creation, per run (2026-10-03).
LATER_RELATIONAL_CAP = 200
_siblings_emitted = []

#: ⛔ **`P3448` STEPPARENT, ruled 2026-09-15:** *"our general relationship emitter stuff should be
#: emitting distinguishing step parents on Wikidata, too."*
#:
#: **The relation is DERIVED from the family objects, never from a tag**, which is how GEDCOM
#: models it and how Geni exports it: a step-parent is the other spouse of one of my parents, who
#: is not my parent. Read off `exports/isolate-exports/export-Forest-6000000227738818838.ged` —
#: Bach's child by his first marriage is `CHIL` of the first `FAM`, Anna Magdalena is `WIFE` of
#: the second, both share the same `HUSB`, and no tag anywhere says *step*.
#:
#: **2,032 pairs derivable across the ledger, 291 with a QID on both ends.** Capped like the
#: siblings, for the same reason: a new property appearing on hundreds of items in one day from
#: an account that emitted none yesterday is the shape that draws attention.
STEP_CAP = 40
_steps_emitted = []

SEX = {"M": "Q6581097", "F": "Q6581072"}

#: **The only two people whose CJK labels were not written by us.** Ruled 2026-08-30: Arne
#: Garborg and Johannes Bureus are the only ledger people whose CJK labels came from elsewhere,
#: so only those two are taken as gospel.
#:
#: Checked live the same day, and both readings are visibly not ours -- our own transliterator
#: would never produce either:
#:
#:     Q467497  Arne Garborg     ja アルネ・ガルボルグ   zh 阿尔内·嘉宝
#:     Q633094  Johannes Bureus  ja ヨーハン・ブーレ     zh 约翰内斯·托马松
#:
#: `嘉宝` is the established Chinese rendering of *Garbo*, against our `加尔博格`; `ヨーハン・
#: ブーレ` is the Swedish reading, against our letter-by-letter one. Every other `ja`/`zh` on a
#: ledger item came from this pipeline, which is what makes redoing them safe.
CJK_LABELS_NOT_OURS = {"Q467497", "Q633094"}


def may_write_cjk_label(qid, code, live, value, cjk_ours):
    """Is `value` allowed into `qid`'s `code` label?

    **⛔ A LABEL THIS PIPELINE NEVER WROTE IS SOMEBODY ELSE'S AND IT STANDS.** The three cases,
    and only the third is new:

    * no live label, or the live label already says `value` — nothing is being taken away, so
      yes. An absent live value means *we have not looked*, and the caller has already handled
      that separately against the offline store's language list.
    * a live label we emitted ourselves — yes, and this is the whole of the 2026-08-30 ruling:
      a corrected rule has to be able to reach the items the old rule labelled.
    * a live label we did NOT emit — **no**. `Q45383466` held `朱操` from 2022 and this branch
      wrote a katakana transliteration of the Latin romanisation over it.
    """
    if live is None or live == value:
        return True
    return (qid, "L" + code) in cjk_ours


def cjk_slots_we_have_emitted():
    """`{(qid, slot)}` for every `Lja`/`Lzh`/`Lko` this pipeline has ever put in a batch.

    **⛔ A CJK LABEL WE DID NOT WRITE IS NOT OURS TO OVERWRITE**, and `CJK_LABELS_NOT_OURS`
    could only ever list the ones somebody happened to notice. Emma, 2026-09-12, on
    `Q45383466`: *"Look at the shit that you did to this profile oh my god you bastard this is
    unacceptable"*. The batch of 06:13 that morning replaced `朱操` — the Han name another editor
    gave a Tang-dynasty Chinese man in 2022 — with `ズフ・カオ` and `兹胡·卡奥`: a katakana and a
    Mandarin-phonetic transcription **of the Latin romanisation of his own name**. His son
    `Q11094143` `朱敬則` was in the same batch.

    **The 2026-08-30 ruling that turned the overwrite on is not reversed and does not need to
    be.** It rests on one premise — *"we wrote essentially all of them, so declining to
    overwrite meant a rule fix never reached the items the old rule had already labelled"* —
    which is true of the 2,408 items in the ledger and false of an item whose CJK label arrived
    with it. So the premise becomes the test, asked per item instead of assumed over the
    population: a rule fix still reaches every label we emitted, and a label we never emitted
    stands.

    `reports/label-edits-emitted.tsv` is the record — 10,543 CJK rows on 2,408 items — and it is
    keyed on `(qid, slot)` here deliberately, **not** on the value. The value key at
    `_cap_label_edits` exists so a corrected rule can re-emit the same slot; this asks the
    different question *has this pipeline ever labelled this item in this language*, which any
    value answers.
    """
    path = ROOT / "reports" / "label-edits-emitted.tsv"
    out = set()
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # label-edits-emitted.tsv stores wd:Qn in its first column (2026-11-29)
        for row in csv.DictReader(fh, delimiter="	"):
            if row["slot"] in ("Lja", "Lzh", "Lko"):
                out.add((row["qid"], row["slot"]))
    return out

#: **The Chinese overwrite is ON because the reason not to do it was fixed.** Queried
#: 2026-08-30: was 塞恩 right for `sen`, or had the coda `-n` been given its own character
#: instead of being merged? It had. `translit_no` gave every coda consonant its own character,
#: so a syllable-final nasal came out as a separate 恩 -- `sen` as 塞 + 恩 rather than 森.
#: **1,701 rows carried the shape and 1,201 a standalone 恩.**
#:
#: The ruling on a proposal to gate the Chinese half instead was to fix it rather than gate it,
#: and then do the overwrite. `translit_no.NASAL_FINAL` is
#: the fix; agreement with the rows the engine did not write went **11.7% -> 46.5%**, and
#: 1,078 cached rows were re-derived by `refresh-rule-transliterations.py`.
#:
#: Japanese was never affected: `ン` is a real mora, so `アブサロン` was always right.
ZH_OVERWRITE = True

#: Geni ids released from the duplicate guard by hand, with the unmatched item that held them.
#: The guard refuses to create anybody whose parent has a `P40` child item we have not matched,
#: because the person may BE that item. It is conservative on purpose and these two are false
#: positives: the unmatched item is a NAMED OTHER PERSON, which the guard cannot see because it
#: compares QIDs and not labels.
#:
#: Both were released by hand on 2026-08-26 when they were put up for a decision.
RELEASED_FROM_DUPLICATE_GUARD = {
    # Ramborg Knutsdotter Lejon. The parent `Q5915800` has unmatched children `Q4955715`
    # *Ingegerd Knutsdotter* and `Q16595443` *Katarina Knutsdotter* -- Ramborg's sisters, both
    # named, neither of them Ramborg.
    "6000000004870648136": "the two unmatched children are her named sisters",
    # Algot Bryniolfsson. `Q101247444` has unmatched child `Q101247439` *NN Brynolvsdotter* --
    # a daughter, where Algot is a son. The patronymic settles it.
    "6000000005795638082": "the unmatched child is a -dotter and Algot is a -son",
}


def sibling_budget_left():
    return SIBLING_CAP - len(_siblings_emitted)


def step_budget_left():
    """How many `P3448` lines are left today."""
    return STEP_CAP - len(_steps_emitted)
HUMAN = "Q5"
#: `P734` family name = "no value" placeholder (Emma, 2026-10-03), for a name with a patronymic and no surname.
NO_FAMILY_NAME = "Q108474139"


def qs(text):
    """QuickStatements V1 cannot escape a double quote inside a string."""
    return (text or "").replace('"', "").strip()


def ledger():
    """Geni id -> QID for everybody we can already point at an item.

    **The HAND identifications are folded in, and they have to be.**
    `reports/manual-identifications.csv` is where a correspondence recognised by hand lives,
    and it is the only thing that knows about an item carrying no `P2600` yet -- which is
    exactly the shape of the account owner's own item. Without it the spine walk reached step 1
    of `paths/bergitte-to-emma.tsv`, found that person in neither `garborg-qids.tsv` nor
    `p2600-all.tsv`, and emitted a `CREATE` that would have minted a SECOND item beside the
    existing one. That person has an item already and needs an id added, not a creation.
    """
    out = {}
    with open(ROOT / "reports" / "garborg-qids.tsv", encoding="utf-8") as f:
        f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # garborg-qids.tsv stores wd:Qn (2026-11-29)
        for row in csv.DictReader(f, delimiter="\t"):
            out[row["geni_id"]] = row["qid"]

    # **The hand identity confirmations have to be READ, not appended once.**
    #
    # On 2026-08-31 thirteen blocked creations were judged to be the same person as an existing
    # Wikidata item, one `AskUserQuestion` each. Those verdicts were appended to
    # `reports/wikidata-garborg-day.txt`, which this script rewrites from scratch every run, so
    # the next regeneration would have dropped all 13 and gone back to proposing the creations
    # that had just been ruled out. A verdict has to be permanent, not a thing that disappears
    # on the next run.
    #
    # `reports/emma-judgments.tsv` is the durable record — `CLAUDE.md` § *The chain of
    # provenance* calls it the place the hand verdicts live, and says they are nodes in
    # the provenance graph rather than a side note. Folding it in here makes a confirmation
    # permanent in the only way that counts: the person is never created again, the item becomes
    # something statements can point AT, and it anchors its neighbours.
    try:
        # **`reports/manual-identifications.csv` is the file now, and it is a superset.**
        # Ruled 2026-09-01: every hand identification comes from one manual-identification CSV,
        # and the `RIGHT` verdicts have to be implemented too.
        #
        # This used to read `emma-judgments.tsv` and accept only `SAME`, which left **17 `RIGHT`
        # verdicts inert** -- all from the 2026-08-25 `positional-walk-sample` batch, all carrying both
        # ids, every one an affirmation nothing acted on. `RIGHT` is the older word from before
        # the deck settled on `SAME`; the fold never learned it.
        #
        # ⛔ **ONE READER, TWO COLUMNS, NO VERDICT AND NO NOTE. Ruled 2026-09-17.**
        #
        # This walked `reports/manual-identifications.csv` and filtered on a `verdict` column,
        # and `manual_p2600_lines` below filtered on a free-text `note`. Both columns are gone
        # with the three-ledger change: *"these IDs are accepted as gospel by you. You do not
        # question them. You do not question them. I add to them."*
        #
        # Retraction did not need a column. A wrong identification is a row deleted from the
        # TSV, which is simpler than a verdict this reader had to remember to honour -- and
        # forgetting to honour it is exactly what happened on `Q22678387` NN de Courtenay in
        # September 2026. Note-gating is refuted outright by `CLAUDE.md` § *AN EDIT GOES ON AN
        # ITEM IN THE UNIVERSE, OR ONE STEP BEYOND IT*, which names it as one of two
        # over-corrections that must not return.
        import ledgers

        for q, g in ledgers.identifications():
            out.setdefault(g, q)
    except Exception as exc:                                        # noqa: BLE001
        print(f"WARNING: emma-judgments.tsv not folded into the ledger ({exc}) -- "
              f"a person already confirmed by hand could be created a second time")
    return out


def cbdb_identifications():
    """Geni id -> QID through the CBDB id (Emma, 2026-10-03: *"the cbdb people have their cbdb ids
    as entity resolution"*). A CBDB-managed Geni profile states its CBDB id in its About note
    (`reports/derived-cbdb.csv`, harvested by the slim), and Wikidata carries it as `P497`
    (`out/wikidata/p497-all.tsv`). An exact join, like `P2600`: 20,637 of the 77,774 `P497` items had
    no `P2600` on 2026-10-03, so without it a ring creation could duplicate one. A CBDB id on more
    than one item is left out rather than guessed. Folded into `known_pair` (link, never create),
    not into `ledger()`, which is the set of our own items the universe walk starts from."""
    ids, items = ROOT / "reports" / "derived-cbdb.csv", ROOT / "out" / "wikidata" / "p497-all.tsv"
    if not ids.exists() or not items.exists():
        return {}
    by_cbdb = collections.defaultdict(set)
    for line in items.read_text(encoding="utf-8").splitlines():
        q, _, c = line.partition("\t")
        q = q.removeprefix("wd:")   # the roster stores wd:Qn (2026-11-29)
        # Wikidata writes the CBDB id zero-padded to seven digits (`0030158`) and the Geni About
        # link does not (`person.php?id=30158`), so both sides drop their leading zeros.
        if q.startswith("Q") and c.strip():
            by_cbdb[c.strip().lstrip("0")].add(q)
    out = {}
    with open(ids, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            qs_ = by_cbdb.get(row["cbdb_id"].strip().lstrip("0"), set())
            if len(qs_) == 1:
                out[row["geni_id"]] = next(iter(qs_))
    return out


def translit():
    """The token table. **A CURATED row beats a rule-minted one, whatever the file order.**

    The file holds two kinds of row and only the `note` column tells them apart: readings
    somebody attested or chose by hand, and readings `_render_token` invented. This used to be a
    plain last-wins read, so a rule-minted row sitting later in the file silently overrode a
    curated one — which is exactly what happened on 2026-09-04, when `d.y.` reverted to `ドイ`
    and `Jr.` to `イル` hours after `ジュニア` had been chosen. The writer now keeps one row per
    token, and this is the second half of that: even a file that somehow carries both, the
    curated one wins.
    """
    out, from_rule = {}, set()
    with open(ROOT / "reports" / "garborg-name-transliterations.tsv",
              encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            token = row["token"]
            minted = (row.get("note") or "").startswith("by rule")
            if token in out and from_rule.isdisjoint({token}) and minted:
                continue
            # Three languages, not two. `ko` joined the table on 2026-09-01 and 96% of the
            # 18,536 tokens carry one; a row written before that has an empty `ko` and is
            # re-rendered by the funnel like any other gap.
            out[token] = (row["ja"], row["zh"], row.get("ko", ""))
            if minted:
                from_rule.add(token)
            else:
                from_rule.discard(token)
    return out


def _words():
    """The per-language relationship table from `build-nn-label-batch.py`.

    Imported rather than restated: it carries decisions that were paid for, notably
    that Danish and Norwegian take a different preposition depending on which way the
    relation runs (`datter af` but `mor til`), and that Slavic and Welsh are left out
    because they inflect the name after the relationship word.
    """
    import importlib.util
    path = Path(__file__).resolve().parent / "build-nn-label-batch.py"
    spec = importlib.util.spec_from_file_location("build_nn_label_batch", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.WORDS


WORDS = _words()


#: QIDs that have gained a name statement on an EXISTING item this run -- the counter behind
#: `NAME_ADD_CAP`, mirroring `_siblings_emitted` behind `SIBLING_CAP`.
_name_added: set[str] = set()


def _relationship_prefixes():
    """`{"son of ", "sønn av ", "filla de ", ...}` -- every opening a DESCRIPTION can have.

    **A descriptive label is not a name, and the whole bug is that nothing said so.** The
    `en` label of a redacted person is `son of Astri Torchelsdatter Øvre Time` by design --
    `CLAUDE.md` § *The NN/Private label algorithm applies to EVERY unnamed person*. Two
    places then treated that sentence as the person's name.

    Built from `WORDS`, never restated: the table already holds the relationship word per sex
    and the preposition per direction (`datter af` but `mor til`), so a language added there
    is covered here with no second edit. Danish and Norwegian carry `of` as a dict keyed on
    the group, which is exactly that direction rule, so both forms are generated.
    """
    out = set()
    for words in WORDS.values():
        joiner = words["of"]
        for group, forms in words.items():
            if group == "of" or not isinstance(forms, dict):
                continue
            j = joiner.get(group, joiner[""]) if isinstance(joiner, dict) else joiner
            for word in forms.values():
                if word:
                    out.add(f"{word} {j} ".casefold())
    return frozenset(out)


RELATIONSHIP_PREFIXES = _relationship_prefixes()

#: **`names_a_relative` LIVES IN `namemodel` NOW**, applied inside `classify_fields` so every
#: emitter is covered rather than this one. It was defined here alone from 2026-09-07 to
#: 2026-09-09, and `build-garborg-name-items.py` -- which builds its own `fields` from
#: `display-names.csv` -- went on emitting a husband's given name as `P735` the whole time.
names_a_relative = _namemodel_names_a_relative


def is_relationship_description(text):
    """True when `text` is one of our own descriptive labels rather than a name.

    **What it cost, measured on the 2026-09-03 batch.** `Q141249589` went out as
    `Amul "NN"` + `Lmul "son of Astri Torchelsdatter Øvre Time"` -- demoting the marker
    `CLAUDE.md` § *`NN` is PRESERVED in `mul`* says is *"always preserved"* -- and then as
    `Lja "ソン・オフ・アストリ・トルケルスダッテル・オヴレ・ティメ"`, which is the English words
    *son* and *of* spelled out in katakana. `zh` and `ko` the same: `松·奥夫·`, `손 오프`.
    Eight such labels in one batch, on a rolling window with 2,552 more behind it.

    The correct CJK form is built by `describe_all`, which puts the native relationship word
    after the name -- `…の息子`, `…之子`, `…의 아들`. Nothing here reconstructs it; this only
    stops a description being fed to the name transliterator, and the description keeps
    living in `en` and the other languages where it belongs.

    A PREFIX test, and deliberately not a search: `Anne of Denmark` is a name, and only a
    label that OPENS with a relationship word is one of ours.
    """
    low = (text or "").strip().casefold()
    return any(low.startswith(p) for p in RELATIONSHIP_PREFIXES)



# ⛔ DISABLED 2026-09-27, commented out rather than removed (Emma). These labels are to be COMPOSED
# from canonical representations of each name in the language (name items' own labels), with a
# person eligible only when every name part has one -- not transliterated. See todo.md and
# LABEL_LANGUAGES, which also gates any such label out of a batch today.
# #: ⛔ **THE SIXTEEN STANDARDIZED SCRIPTS, on every creation.** `queue.md`, 2026-09-25: *"Finally
# #: implement standardized labels in Russian, Ukrainian, Greek, Hindi, Arabic, Persian, Bengali,
# #: Hebrew, Tamil, Cherokee, Inuktitut, Ethiopian, Maldivian, Armenian, Georgian and zgh."*
# #: `scripts/translit_scripts.py` holds the engines, letter for letter from the Latin `mul`
# #: label; "Ethiopian" is Amharic (`am`) and "Maldivian" is Dhivehi (`dv`).
# STANDARD_SCRIPT_CODES = ("ru", "uk", "el", "hi", "ar", "fa", "bn", "he", "ta", "chr", "iu",
#                          "am", "dv", "hy", "ka", "zgh")
#
#
# def standard_script_labels(label):
#     """`{code: label}` for the sixteen, or `{}` when the label is not one to transcribe.
#
#     Only a wholly Latin label is transcribed, and not one carrying an unknown-name marker
#     (`NN`, `NN1`, `Unknown`): those have descriptive labels in the languages that have the
#     words, and spelling `NN` out in Cherokee is not a name. A Roman numeral (`II`) or an
#     initial (`A.`) keeps its Latin letters in every script, as it does in CJK.
#     """
#     from labels import WORDS_MEANING_UNKNOWN
#     from translit_scripts import SCRIPTS, _CASED, _CLUSTERS
#     tokens = (label or "").split()
#     if not tokens or any(ch.isalpha() and not ("A" <= ch <= "z" or "\u00c0" <= ch <= "\u024f")
#                          for ch in label):
#         return {}
#     unknown = {w.lower() for w in WORDS_MEANING_UNKNOWN if " " not in w} | {"nn", "unknown"}
#     if any(re.fullmatch(r"nn\d*", t.lower().strip(".,")) or t.lower().strip(".,") in unknown
#            for t in tokens):
#         return {}
#     out = {}
#     for code in STANDARD_SCRIPT_CODES:
#         words = []
#         for token in tokens:
#             if re.fullmatch(r"[IVXLC]+|[A-Z]\.?", token.strip(",")):
#                 words.append(token)
#                 continue
#             low = token.lower()
#             for a, b in _CLUSTERS:
#                 low = low.replace(a, b)
#             got = SCRIPTS[code](low)
#             if not got:
#                 words = []
#                 break
#             # A cased script follows the source token's case: `von` stays lower case.
#             up = code in _CASED and token[:1].isupper()
#             words.append(got[0].upper() + got[1:] if up else got)
#         if words:
#             out[code] = " ".join(words)
#     return out


def lonely_private_people(family=None, names=None):
    """The private people (Geni name `Private` or `<private> …`) left with at most one relative
    once every such person is taken away in turn (Emma, 2026-10-03). Relatives are parents,
    children and spouses in `derived-family.csv`; a chain of private people is eaten from its
    end inwards, and a named person is never taken away."""
    family = family or ROOT / "reports" / "derived-family.csv"
    names = names or ROOT / "reports" / "display-names.csv"
    private, seen = set(), set()
    with open(names, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            g = row["geni_id"]
            if g in seen:
                continue
            seen.add(g)
            raw = (row.get("name_raw") or "").strip().lower()
            if "<private>" in raw or (row.get("display_name") or "").strip().lower() == "private":
                private.add(g)
    links = collections.defaultdict(set)
    with open(family, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            g = row["geni_id"]
            for col in ("father", "mother", "fathers", "mothers", "spouses", "children"):
                for other in (row.get(col) or "").split(" | "):
                    other = other.strip()
                    if other and other != g:
                        links[g].add(other)
                        links[other].add(g)
    gone = set()
    queue = [g for g in private if len(links.get(g, ())) <= 1]
    while queue:
        g = queue.pop()
        if g in gone:
            continue
        gone.add(g)
        for other in links.get(g, ()):
            links[other].discard(g)
            if other in private and other not in gone and len(links[other]) <= 1:
                queue.append(other)
    return gone


def describe_all(geni_id, facts, father, mother, labels, table,
                 children=None, spouses=None, siblings=None,
                 qid_of=None, live_labels=None, fields=None):
    """`{lang: "daughter of Arne Olaus Fjørtoft Garborg"}` for a redacted person.

    ⛔ **AND IT OPENS WITH THE PERSON'S OWN GIVEN NAME WHEN THERE IS ONE.** Ruled 2026-09-21:
    *"a person's first name is known, but their labels that they're given are relational.
    That is not supposed to be happening."* `Tora`, whose surname is unknown, took
    `mère de Brita Danielsdotter Berg` in every language while her `mul` correctly read
    `Tora NN` -- so the one label that identified her was the one nobody reads, and the rest
    named her daughter. She is `Tora, mother of Brita Danielsdotter Berg` now.

    `fields` is what carries the given name, and it is threaded in rather than re-read:
    `own_given_name` in `namemodel` is what decides a `GIVN` is really this person's, because
    a marker and a relative's name both reach that column.

    Built from the nearest named parent. `ja` and `zh` are included **here** where
    `build-nn-label-batch.py` excludes them, and the reason it excludes them is the
    reason this can: it warns the phrase would come out `Gerard Spencerの娘`, mixing
    scripts, *because the relative's name has not been transliterated*. In this family
    it has — `reports/garborg-name-transliterations.tsv` covers every token — so the
    Japanese and Chinese forms are whole rather than half Latin.
    """
    children = children or {}
    spouses = spouses or {}
    siblings = siblings or {}
    qid_of = qid_of or {}
    live_labels = live_labels or {}
    sex = (facts.get(geni_id, {}).get("sex") or "")

    def named(gid):
        """The relative's name, or `""` when it names nobody and the walk must fall through.

        **A marker plus a surname names nobody either**, and only the bare forms were being
        caught. `<private> Skårland` passed, so a redacted *parent* put the marker into ten
        descriptive labels at once -- `filla de <private> Skårland`, `datter af <private>
        Skårland`, down the whole language table -- on a person whose own `mul` correctly read
        `NN Undheim`. The rule was enforced on a person's own label and not on their child's.

        **Falling through is the fix, not reconstructing.** Rewriting the relative to
        `NN Skårland` was tried first and is wrong for the reason
        `test_a_redacted_person_gets_the_marker_in_mul_and_a_description_elsewhere` already
        states: a description built on an unnamed relative describes nobody, so the walk should
        move to the next relative -- the other parent, then a child, spouse or sibling -- which
        `BY` exists to do.

        `WORDS_MEANING_UNKNOWN` is imported rather than restated; `CLAUDE.md` names
        `scripts/labels` as the one place that owns which words mean the name is unknown.
        """
        from labels import WORDS_MEANING_UNKNOWN

        def usable(n):
            """The name if it names somebody, `""` if it names nobody.

            One test, applied to BOTH sources below, so Wikidata's label and Geni's are held
            to the same standard and a bad Wikidata label falls back rather than winning.
            """
            n = (n or "").strip()
            low = n.lower()
            if not n or low in ("nn", "private", "unknown", "?") or "<private>" in low:
                return ""
            # A PREFIX test, not a head-token one: the set holds multi-word phrases
            # (`name not known`, `no name`) as well as single words, so splitting on space
            # would miss exactly the longest and most obvious markers.
            markers = {w.lower() for w in WORDS_MEANING_UNKNOWN} | {"nn", "unknown", "ukjent"}
            # PREFIX catches `NN Surname` and multi-word markers (`name not known`).
            # TOKEN catches the mirror shape `Given NN` / `Margreta NN`, which the prefix
            # test misses and which put `father of Margreta NN` into the day batch.
            if any(low == w or low.startswith(w + " ") for w in markers):
                return ""
            single_word = {w for w in markers if " " not in w}
            tokens = low.replace("/", " ").split()
            if any(t in single_word for t in tokens):
                return ""
            # **A NUMBERED `NN` NAMES NOBODY EITHER.** Geni numbers its placeholders (`NN1`,
            # `NN2`), and `Q141550971` went out as `Mariet, daughter of NN1` with a bare
            # transliterated name in `ja`/`zh`/`ko`, because `NN1` has no reading. Falling through
            # reaches her husband Jon Karlsson. 27 people are labelled this way (2026-09-26).
            if any(re.fullmatch(r"nn\d+", t) for t in tokens):
                return ""
            # **A relative whose own label is one of these descriptions names nobody either**,
            # and it composes into nonsense rather than stopping: `daughter of father of`, and
            # `wife of Son of Menon III Pharsalos`. 21 of those are sitting in
            # `reports/wikidata-placeholder-labels.json`. Same fix as a marker -- fall through
            # to the next relative, never reconstruct.
            return "" if is_relationship_description(n) else n

        # ⛔ **WIKIDATA'S LABEL FOR THE RELATIVE BEATS GENI'S.** Ruled 2026-09-15:
        # *"I notice on this one https://www.wikidata.org/wiki/Q141447199 and many others that
        # relational labels are using the geni labels and not the wikidata labels. This is a bit
        # of a problem because well the geni labels are not always the best"*.
        #
        # `Q141447199` is the case exactly. Its `en` reads **`son of Anna Olsdtr. Atletveit`**,
        # built from Geni's spelling of his mother -- while that mother is `Q141444560` and her
        # own Wikidata label has read **`Anna Olsdatter Atletveit`** all along. So the
        # abbreviation had already been resolved on the item, and this emitter kept copying the
        # unresolved Geni form back over it, into ten languages at once.
        #
        # It is `CLAUDE.md` § *Wikidata's label beats ours* applied one step out: the rule was
        # being honoured for a person's OWN label and ignored for the name of their relative
        # inside somebody else's -- the same one-place-only failure as § *A GUARD IN ONE EMITTER
        # IS NOT A GUARD*. And it is what makes the next queue item (`Olsdtr.` -> `Olsdatter`)
        # stick: fixing a mother's label is pointless while every child's description re-states
        # the abbreviation.
        #
        # `mul` first, then `en`: `mul` is this project's primary label. A Wikidata label that
        # names nobody -- a marker, or itself a relationship description -- falls through to
        # Geni rather than being taken, which is why `usable` gates both.
        q = qid_of.get(gid) or ""
        if q:
            for lang in ("mul", "en"):
                from_wikidata = usable(live_labels.get((q, lang), ""))
                if from_wikidata:
                    return from_wikidata
        return usable(labels.get(gid))

    #: Which relative to describe by, nearest first, and the `WORDS` group naming the
    #: relationship FROM this person TO them.
    #:
    #: **Only `child_of` was ever used, and that left people undescribed.** A redacted person
    #: with no recorded parent got `Lmul "NN Skårland"` and nothing else -- while carrying a
    #: named CHILD, which `CLAUDE.md` covers: the description is built *"from the nearest named
    #: relative"*, and a child is one. The `WORDS` table already carried `parent_of`,
    #: `spouse_of` and `sibling_of` with the right word per sex and the right preposition per
    #: direction (`datter af` but `mor til`); nothing consulted them.
    #: **SPOUSE BEATS CHILD.** Ruled 2026-09-07: parents are the most significant identifier of
    #: a person, then spouse, then child. This tuple had child in second place, so it
    #: disagreed with `build-nn-label-batch.nearest`, which has had parent -> spouse -> child
    #: since it was written -- two emitters, one model, and they had drifted apart. The
    #: 2026-08-25 reliability ranking says the same thing from the other side: parents are
    #: always the most reliable, then spouses, then children.
    #:
    #: **9,256 unnamed people are described by a different relative because of it** -- those
    #: with no named parent but both a named spouse and a named child. Reading them settles
    #: which order is better than arguing it does: `1260387` was *parent of Johan Israelsson
    #: Klockare* and becomes *spouse of Israel Olofsson*, where the child's own patronymic
    #: names the spouse anyway.
    BY = (("child_of", (father.get(geni_id), mother.get(geni_id))),
          ("spouse_of", tuple(spouses.get(geni_id, ()))),
          ("parent_of", tuple(children.get(geni_id, ()))),
          ("sibling_of", tuple(siblings.get(geni_id, ()))))

    for group_name, relatives in BY:
        for rel in relatives:
            name = named(rel) if rel else ""
            if not name:
                continue
            # **The person's OWN given name leads every one of these**, when they have one.
            # Ruled 2026-09-21 -- see this function's docstring. `own_given_name` is the
            # model's, so `build-nn-label-batch` gets the identical reading of what counts.
            own = own_given_name((fields or {}).get(geni_id))
            # A non-Latin given name never leads a Latin-script phrase: `Q141198548` went out
            # `덕장, wife of Buyeo Deokjang` in `en` (2026-10-04; the Hangul is her husband's name,
            # which Geni put in her `GIVN`).
            if own and not is_latin_text(own):
                own = ""
            out = {}
            for lang, words in WORDS.items():
                group = words[group_name]
                word = group.get(sex) or group[""]
                joiner = words["of"]
                if isinstance(joiner, dict):
                    joiner = joiner.get(group_name, joiner[""])
                out[lang] = lead_with_given_name(
                    own, f"{word} {joiner} {qs(name)}", lang)
            ja, zh, ko = label_in(name, table)
            if ja:
                JA, ZH, KO = CJK_RELATION["ja"][0], CJK_RELATION["zh"][0], CJK_RELATION["ko"][0]
                out["ja"] = f"{ja}の{JA[group_name].get(sex) or JA[group_name]['']}"
                out["zh"] = f"{zh}之{ZH[group_name].get(sex) or ZH[group_name]['']}"
                if ko:
                    out["ko"] = f"{ko}의 {KO[group_name].get(sex) or KO[group_name]['']}"
                # **The name goes LAST in CJK**, ruled 2026-09-21 -- `マリンの父アンドレアス`
                # is *Malin's father Andreas*, which is where an apposition goes in Japanese.
                # `namemodel._DESCRIBE_TRAILS` holds the order; this supplies the name in the
                # script it is going into, because `lead_with_given_name` never transliterates.
                #
                # ⛔ **AND A NAME THAT WILL NOT TRANSLITERATE DROPS THE CJK THREE.** Splicing
                # a Latin `Tora` onto `…の娘` is the mixed-script label the 2026-09-03
                # `ソン・オフ・` ruling is about, and § *Partial is worse than absent* already
                # decides it. The Latin languages keep theirs -- only CJK is affected.
                if own:
                    own_ja, own_zh, own_ko = label_in(own, table)
                    if own_ja and own_zh:
                        out["ja"] = lead_with_given_name(own_ja, out["ja"], "ja")
                        out["zh"] = lead_with_given_name(own_zh, out["zh"], "zh")
                        if "ko" in out:
                            if own_ko:
                                out["ko"] = lead_with_given_name(own_ko, out["ko"], "ko")
                            else:
                                del out["ko"]
                    else:
                        for code in ("ja", "zh", "ko"):
                            out.pop(code, None)
            return out
    return {}


def read_live_values():
    """`{(qid, property, value)}` -- every statement the ledger items already hold.

    Built by `scripts/refresh-live-values.py` from whole items. Missing file means an empty
    set and today's behaviour, which is the safe direction: a redundant statement is a no-op
    in QuickStatements, a suppressed one would be a loss.
    """
    out = set()
    path = ROOT / "reports" / "garborg-live-values.tsv"
    if not path.exists():
        print("WARNING: reports/garborg-live-values.tsv missing - the batch will re-emit "
              "statements the items already hold. Run scripts/refresh-live-values.py")
        return out
    with open(path, encoding="utf-8") as f:
        f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # the table stores wd:Qn (2026-11-29)
        for row in csv.DictReader(f, delimiter="	"):
            out.add((row["qid"], row["property"], row["value"]))
    return out


def read_suppressed():
    """`{(qid, property, value)}` -- statements ANOTHER editor removed. Never re-emit them.

    **The edit war, 2026-08-30.** `OBender12` merged our duplicate name items and stripped the
    `P734` links pointing at the losers. The next build put them straight back, because the
    generator emits a name statement when the item does not have one — and his deletion is
    exactly what "does not have one" looks like. The undos then had to be undone by hand, with
    cosmetic edits to cover the trail.

    **It is not statefulness, it is the absence of it.** Nothing recorded that a human had
    decided about that statement, so every rebuild saw a fresh gap and filled it. Any *emit
    what is missing* pipeline fights any editor who deletes, indefinitely, and gets more
    confident each round.

    **This is the opposite safe direction from `read_live_values`, and deliberately so.** There
    a missing file costs a redundant statement, which QuickStatements merges away. Here a
    missing file costs an edit war with a stranger, so it warns loudly rather than shrugging.

    Built by `scripts/refresh-suppressed-statements.py`, which reads the contributions of
    editors *other than* the account and keeps their `wbremoveclaims` edits on ledger items.
    **A removal by the account itself is not in it** — the account runs the batches, and it
    removing something the batch re-adds is a conversation with its own pipeline, not an edit
    war.

    **This sits ALONGSIDE `OBENDER_HOLD_EXPIRES`; neither supersedes the other.** The queue
    asked which, and they answer different questions:

    * the hold is **temporary, per ITEM, and one editor** — it buys time by controlling how
      many further times that particular person sees the account: recognition decays more
      slowly than the errors do. It expires on its own, 2026-09-30.
    * this is **permanent, per STATEMENT, and every editor** — it fixes the mechanism that
      caused the war rather than the exposure to one witness.

    If the hold superseded this, the war would simply restart on 2026-10-01 when it lapses.
    If this superseded the hold, the mechanism would be fixed while that editor kept seeing
    the account in their batch through the month meant to be quiet. Both, therefore.
    """
    out = set()
    path = ROOT / "reports" / "suppressed-statements.tsv"
    if not path.exists():
        print("WARNING: reports/suppressed-statements.tsv missing - the batch may re-add "
              "statements another editor deleted. Run "
              "scripts/refresh-suppressed-statements.py")
    else:
        with open(path, encoding="utf-8") as f:
            f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # the removed/suppressed statements tables stores wd:Qn (2026-11-29)
            for row in csv.DictReader(f, delimiter="	"):
                out.add((row["qid"], row["property"], row["value"]))
    # ⛔ **AND EVERY REMOVAL SEEN IN AN ITEM'S HISTORY, BY EMMA OR ANYONE.** 2026-09-27 (the
    # queue item on the batches arguing with edits on Wikidata): read from the histories of the
    # items whose labels we checked, 21 removals by Emma by hand and 774 by other editors (bots
    # resolving a merged item's redirect among them, which must not be re-added either). The
    # snapshot above is one editor's and is rewritten when its script runs; this file is
    # committed and only grows.
    removed = ROOT / "reports" / "removed-statements.tsv"
    if removed.exists():
        with open(removed, encoding="utf-8") as f:
            f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # the removed/suppressed statements tables stores wd:Qn (2026-11-29)
            for row in csv.DictReader(f, delimiter="\t"):
                out.add((row["qid"], row["property"], row["value"]))
    # ⛔ **A REMOVED RELATIONSHIP BLOCKS ITS INVERSE TOO. 2026-09-28** (the model half of the
    # arguing item): a person who takes `P40` child off the parent has said the two are not parent
    # and child, and re-sending `P22`/`P25` from the child's side is the same claim again. 31
    # relationships between two of our people were removed by a person while our tree still
    # asserts them (`reports/relationship-corrections.csv`); each now stays off in both directions.
    inverse = {"P40": ("P22", "P25"), "P22": ("P40",), "P25": ("P40",), "P26": ("P26",)}
    for qid, prop, value in list(out):
        if value.startswith("Q"):
            for back in inverse.get(prop, ()):
                out.add((value, back, qid))
    return out


#: ⛔ **ITEMS THAT TAKE NO `mul` LABEL OR ALIAS, FOR A YEAR.** Ruled per item, by hand, and this
#: list is only ever extended on an instruction.
#:
#: `Q320139` **Zerubbabel**, 2026-09-15: *"Block Zerubabbel from getting mul labels or aliases."*
#: Our batch set `Lmul "Zorobabel"` and `Amul "Zerubbabel . 3rd Exilarch"` on 2026-09-14; the
#: alias is malformed on its face -- a title glued on after a stray full stop -- and `Infovarius`
#: reverted the lot on 2026-09-15 with *"Latin doesn't related to this item"*. A Hebrew biblical
#: figure does not take a Latin `mul`, and this is the class of person where a language-neutral
#: label is a claim rather than a convenience.
#:
#: **This is stronger than `read_reverted_labels` on purpose.** That one is derived from revert
#: tags and lapses if a tag is lost, a page is deleted, or the refresher does not run. A ruling
#: does not lapse.
#: **A YEAR, not forever.** Ruled 2026-09-15: *"Block lasts a year lol"*. Each entry carries the
#: date it stops applying and `mul_blocked_today()` is the only reader.
#:
#: **The lapse is SILENT and that is deliberate.** A first version printed a notice when a block
#: expired; ruled the same day: *"You think there's going to be a session active a year from now?
#: It'll pass unnoticed, and that's intentional."* The date arrives, the block stops, nothing
#: announces it.
MUL_BLOCKED = {
    # Zerubbabel -- ruled 2026-09-15, lapses 2027-09-15
    "Q320139": datetime.date(2027, 9, 15),
}


def mul_blocked_today(today=None):
    """The QIDs whose `mul` block is still in force."""
    today = today or datetime.date.today()
    return {q for q, until in MUL_BLOCKED.items() if today < until}


def read_reverted_labels():
    """`{(qid, lang)}` -- label slots a human has already had an opinion about.

    ⛔ **THE LABEL HALF OF THE EDIT-WAR FIX, ruled 2026-09-15.** `queue.md` section
    *Unintentional edit wars*: *"our algorithm is relatively resistant to editors fixing its
    mistakes and this is drawing attention."*

    `read_suppressed` closed the same hole for STATEMENTS on 2026-08-30 and labels were left
    open, which is where the war actually moved. The generator emits `L<lang>` when the live
    label differs from ours -- and an editor's correction is exactly what "differs from ours"
    looks like, so every rebuild undoes it again.

    **Measured over the last 15,000 of the account's edits: 43 contested slots on 19 items,
    `zh` 15, `ja` 14, `ko` 14** -- almost perfectly balanced across the three, which is the
    signature of the CJK label path rather than of anything about those particular people.
    **17 of the 43 are `mw-manual-revert`: our own batch restoring its earlier value, undoing a
    human.** A bot being reverted is ordinary; a bot that reverts a human back on a schedule is
    what gets noticed, and being noticed is the complaint.

    Built by `scripts/refresh-reverted-labels.py`, which reads the ACCOUNT'S OWN contributions.
    That is not the thing ruled against in `refresh-suppressed-statements.py` -- that ruling is
    about watching another editor continuously, and this names nobody.

    **Missing file means an empty set and today's behaviour**, with a warning. The safe
    direction is the same as `read_suppressed`: a suppressed slot costs one label we might have
    been right about, an unsuppressed one costs another round of the war.
    """
    out = set()
    path = ROOT / "reports" / "reverted-labels.tsv"
    if not path.exists():
        print("WARNING: reports/reverted-labels.tsv missing - the batch may re-assert labels "
              "an editor already reverted. Run scripts/refresh-reverted-labels.py")
        return out
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="	"):
            out.add((row["qid"], row["lang"]))
    # ⛔ **AND THE SLOTS A HUMAN CORRECTED AFTER OUR VALUE WENT LIVE.** Measured 2026-09-27 from
    # the item histories (Emma: a correction on Wikidata is evidence, not a gap): 42 corrected by
    # Emma by hand, 5 by other editors, and 12 changed by a merge or restore, of the label slots
    # whose live value differs from what we emitted. `reports/corrected-label-slots.tsv` is
    # committed and only grows; `reverted-labels.tsv` above is rebuilt every run.
    corrected = ROOT / "reports" / "corrected-label-slots.tsv"
    if corrected.exists():
        with open(corrected, encoding="utf-8") as f:
            f = (f_ln[3:] if f_ln.startswith("wd:Q") else f_ln for f_ln in f)  # corrected-label-slots.tsv stores wd:Qn in its first column (2026-11-29)
            for row in csv.DictReader(f, delimiter="\t"):
                out.add((row["qid"], row["lang"]))
    return out


def read_live_labels():
    """`{(qid, lang): label}` -- what each ledger item's label actually SAYS, live.

    Ruled 2026-08-30: every label gets redone, and where they disagree the disagreement goes
    into the generated QuickStatements. A disagreement needs the value, and
    `live_state()` gives only which languages exist, from a store that predates these items.

    Written by `refresh-live-values.py` off the same fetch as the statements. A missing file
    yields an empty map, which makes every label look absent -- so callers must treat "no live
    value" as "do not know", never as "the item has nothing".
    """
    out = {}
    path = ROOT / "reports" / "garborg-live-labels.tsv"
    if not path.exists():
        print("WARNING: reports/garborg-live-labels.tsv missing - label disagreements cannot "
              "be seen. Run scripts/refresh-live-values.py")
        return out
    with open(path, encoding="utf-8") as f:
        f = (f_ln[3:] if f_ln.startswith("wd:Q") else f_ln for f_ln in f)  # garborg-live-labels.tsv stores wd:Qn in its first column (2026-11-29)
        for row in csv.DictReader(f, delimiter="	"):
            out[(row["qid"], row["lang"])] = row["label"]
    return out


def live_state():
    """`{qid: (label languages, properties)}` from the 2026-08-24 live read.

    Ground truth, and it outranks the store: the store was downloaded before most of these
    items were made, and the fallback in `absent` assumes an item outside the store was made by
    our own batch and so carries no name statements. Items are edited by hand, so that
    assumption is wrong exactly where it matters most.

    A row marked `no` was **not** re-read and is deliberately omitted from the result,
    so it falls through to the store and then to the assumption rather than being
    reported as an item with no properties at all.
    """
    out = {}
    path = ROOT / "reports" / "garborg-live-state.tsv"
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or line.startswith("qid\t"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 4 or parts[1] == "no":
                continue
            langs = {p.strip() for p in parts[2].replace(",", " ").split()
                     if p.strip().isalpha()}
            out[parts[0].removeprefix("wd:")] = (langs, set(parts[3].split()))  # stored wd:Qn (2026-11-29)
    return out


#: The four family maps, extracted once during a tree rebuild so this script can run without
#: the 409 MB `out/merged.ged`.
#:
#: **Why it exists: the scheduled pipeline could not run without it.** `--compose` was believed
#: to read only the derived CSVs -- that is what `rebuild-everything.py`'s docstring says and what
#: the CI checkout was scoped for -- and on 2026-09-01 the first pipeline run died in two seconds
#: with `FileNotFoundError: out/merged.ged`. The GEDCOM is gitignored because GitHub refuses a
#: 409 MB file, so no runner can ever have it.
#:
#: **It is the same data, not a reinterpretation.** `reports/derived-family.csv` holds parents and
#: children per PERSON and would need siblings re-derived by indexing the whole file; the two
#: call sites below ask *who shares a family with this person*, which is a question about
#: FAMILIES. So the family grouping is written out verbatim rather than reconstructed, and
#: `read_tree` returns byte-identical maps from either source.
#:
#: 630,050 families, 54 MB, 14 MB gzipped -- `pack-derived.py` carries it.
FAMILY_STRUCTURE = ROOT / "out" / "family-structure.tsv"


#: How many manual `P2600` statements go out per run. Specified 2026-09-01: the pipeline
#: generates a fixed number of QuickStatements adding the Geni id to the individuals at the
#: start of each generation, taken from the CSV rows found not to be present already.
#: ⛔ **5x, 2026-09-28 (Emma, by AskUserQuestion):** the browser QuickStatements runs take ~2,500 to 3,000
#: edits an hour with no refusals (`reports/browser-run-rates.csv`); the caps were set for the old QuickStatements.
#: ⛔ **Back to a fifth, 2026-10-08 (Emma's answer "Scale back" to the 2026-10-06 scope question):** one batch a
#: day, about 2,000 edits; every serious incident fell in the fast weeks and was found days later.
MANUAL_P2600_PER_RUN = 30

#: How many existing items a run gives their own `P2889` *FamilySearch person ID*. Emma,
#: 2026-10-01: the FamilySearch ids are pipeline output; the 706 lines of the hand batch that
#: never ran (de Flon `Q141583911` among them) reach Wikidata this way. Paced like the line above.
FS_ID_BACKFILL_PER_RUN = 150

#: The `P2889` values removed on Emma's order, 2026-10-01 (the name did not match the
#: FamilySearch person). The backfill never sends one again.
FS_ID_REMOVALS = ROOT / "reports" / "wikidata-p2889-removals.qs"

#: Live `P2889` statements given their `P1810` *subject named as* a run (Emma, 2026-10-01).
FS_NAMED_AS_PER_RUN = 150
_FS_NAMES = None


def familysearch_names():
    """`{fs_id: name}` as the FamilySearch downloads give it, from the positional walk's own reader.

    Emma, 2026-10-01: every `P2889` carries `P1810` *subject named as*, the FamilySearch name,
    the way a Geni id carries the Geni name. Empty when the downloads are absent.
    """
    global _FS_NAMES
    if _FS_NAMES is None:
        _FS_NAMES = {}
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "positional_walk", ROOT / "scripts" / "positional-walk.py")
            zj = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(zj)
            _FS_NAMES = {fs: " ".join(n.split()) for fs, n in zj.load_familysearch()[1].items()
                         if n and n.split()}
        except Exception as exc:                                    # noqa: BLE001
            print(f"FamilySearch names unavailable ({exc}); P2889 goes out without P1810")
    return _FS_NAMES


def fs_named_as(fs):
    """The `\\tP1810\\t"..."` qualifier for FamilySearch id `fs`, or `""`; never a marker name."""
    name = familysearch_names().get(fs, "")
    if (not name or _carries_marker(re.sub(r"[-–]", " ", name))
            or "private" in name.casefold()):
        return ""
    return f'\tP1810\t"{qs(name)}"'


def _jan1_pairs():
    """`{geni_id: qid}` from `build-qid-links-gedcom.PAIRS` -- the pairs that become entry
    points on 2027-01-01 and must not be emitted as a `P2600` before then.

    Read by PARSING rather than importing: the file's name is hyphenated, and importing it
    would run its `main()` guard-free on some paths. A missing or unreadable file yields an
    empty map, which fails OPEN -- the note test above is the other gate and the one the data
    itself carries.
    """
    src = ROOT / "scripts" / "build-qid-links-gedcom.py"
    out = {}
    try:
        text = src.read_text(encoding="utf-8")
    except OSError:
        return out
    body = text.partition("PAIRS = {")[2].partition("}")[0]
    for g, q in re.findall(r'"(\d+)"\s*:\s*"(Q\d+)"', body):
        out[g] = q
    return out


def _manual_p2600_agent():
    """The contact for the live P2600 lookup: bot_identity.agent() (BOT_CONTACT, else the gitignored .bot-contact,
    which holds emma@order.life: Emma, 2026-12-04, "emma@order.life is the email that should be attached")."""
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        from bot_identity import agent
        return agent() or "emma@order.life"
    except Exception:                                                # noqa: BLE001
        return "emma@order.life"


def manual_p2600_lines(priority_qids=(), subgraph=None, ring=None):
    """PRIORITY: items this run is about to touch come first and are NOT capped.

    **The ordering defect, found 2026-09-03.** This picked the first ten missing pairs in file
    order and had no idea which items the run was about to label. So `Q138582215` and
    `Q29246906` -- both identified by hand -- received `P735`, `P5056` and `ja`/`zh`/`ko`
    labels from the daily batch while their Geni id waited behind 7,000 others, and
    `Q138582215` had no `P2600` line generated anywhere at all.

    That inverts `CLAUDE.md` § *An item with no relationships is not a missing item*: *"The
    Geni ID needs to be present before any properties derived from Geni can be taken from it."*
    We were publishing Geni-derived names onto items while withholding the statement saying
    where they came from.
    """
    """Up to ten `Q… P2600 "geni"` lines for identifications Wikidata does not yet hold.

    **The candidates come from `reports/manual-identifications.csv`** -- the hand verdicts,
    `SAME` and `RIGHT` both, plus the pairs given in conversation.

    **"found not to be present" is checked LIVE**, in one batched request, not against
    `out/wikidata/p2600-all.tsv`. That file was last refreshed 2026-08-30 while `P2600`
    statements are added by hand continuously; a stale check would keep re-proposing pairs
    already made. `CLAUDE.md` § *The tree and the items are edited BY HAND* is explicit that a snapshot
    goes stale in minutes.

    **No reference**, ruled 2026-08-31: Geni ids do not get sources, because an `S2600` citing
    the very id being added is circular.

    ⛔ **AND IT IS GATED ON THE SUBGRAPH, 2026-09-17.** *"why the fuck were geni ids added to so
    many people who are not 1 hop away from the universe"*. They were, because nothing here ever
    asked. This function read `reports/manual-identifications.csv` -- **1,691 rows** -- and emitted
    a `P2600` for every one Wikidata did not already hold, up to 90 a run, wherever in the world
    tree the item happened to sit. `wikidata-edits.yml` sends that unattended every morning.

    Two things allowed it and both are worth naming:

    * `CLAUDE.md` § *The subgraph gates CREATIONS only; filling in existing items is ledger-wide*.
      A `P2600` onto an existing item is "filling in", so this path was ungated **by rule**. The
      rule is about not withholding facts from items we already work on; it was never a licence
      to spray ids across the whole of Wikidata.
    * The roster is exactly what `CLAUDE.md` § *"MANUAL ENTITY RESOLUTION" IS A MISLEADING NAME*
      predicted: *"a later agent will put anything hand-checked into it"*. At 1,691 rows it had
      become the dumping ground that warning describes, and this function treated every row as a
      licence to write.

    So `subgraph` is now required in practice: a QID outside Arne's contiguous group is REFUSED
    and counted. Passing `None` keeps the old behaviour and is only for callers that have no
    subgraph to hand -- `main()` always has one.

    Returns `(lines, checked, already_held, refused)`.
    """
    # ⛔ **A HAND IDENTIFICATION DOES GO TO WIKIDATA. THE GATE IS WHERE THE ITEM SITS.**
    # Ruled 2026-09-17:
    #
    #     "the hand identification is supposed to fucking go to Wikidata. It just is supposed to
    #      go to things that actually are allowed to have valid edits put on them ... That means
    #      they must be in the universe or one step beyond the universe. As all edits go."
    #
    # So this is not a special rule for this source. It is **the** rule, the one every other
    # emitter here already obeys. What went wrong was never that the pairs are unfit to send --
    # they are hand-adjudicated and they are the best identifications in the repo -- it was that
    # this function sent them **anywhere**, up to 90 a day, unattended, onto items nothing else in
    # the run touches. `Yi Un`, `Emperor Ku`, `Huaxu` and `Imperial Consort Sunheon` are what that
    # looked like from the contributions page. The subgraph gate below is the fix.
    #
    # ⛔ **AND THE TWO OVER-CORRECTIONS STAY REFUTED**: gating on a free-text note, and
    # withholding the file wholesale. Neither is about where the item sits. Both are now
    # impossible rather than merely forbidden -- the ledgers carry `qid` and `geni_id` and there
    # is no note column left to gate on.
    #
    # ⛔ **ALL THREE LEDGERS, INCLUDING THE JANUARY ONE.** *"If any one of the January 1st one is
    # eligible to be edited, it can have the Geni ID added to it before it's an entry point."*
    # `ledgers.identifications()` ignores the date deliberately; the subgraph gate decides.
    import ledgers

    want = [(q, g, "") for q, g in ledgers.identifications()]
    if not want:
        return [], 0, 0, 0

    # ⛔ THE GATE: in the universe, or ONE STEP BEYOND IT. `subgraph` is Arne's contiguous group
    # and `ring` is the items a single relationship removes from it -- the same reach `compose`
    # already builds from for creations, consulted here rather than reimplemented.
    refused = 0
    if subgraph is not None:
        allowed = set(subgraph) | set(ring or ())
        keep = [t for t in want if t[0] in allowed]
        refused = len(want) - len(keep)
        want = keep
    if not want:
        return [], 0, 0, refused
    held = set()
    import json as _json
    import urllib.parse as _up
    import urllib.request as _ur
    ids = [q for q, _, _ in want]
    for i in range(0, len(ids), 50):
        try:
            qs = _up.urlencode({"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]),
                                "format": "json", "props": "claims"})
            rq = _ur.Request("https://www.wikidata.org/w/api.php?" + qs,
                             headers={"User-Agent": _manual_p2600_agent()})
            data = _json.loads(_ur.urlopen(rq, timeout=90).read().decode("utf-8"))
        except Exception as exc:                                    # noqa: BLE001
            # **Fail CLOSED here, unlike the pipeline gate.** Unknown means "might already be
            # there", and re-adding a statement Wikidata holds is noise on the watchlist.
            print(f"WARNING: manual P2600 check could not reach Wikidata ({exc}); "
                  f"emitting none this run")
            return [], 0, 0, refused
        for qid, ent in (data.get("entities") or {}).items():
            for st in (ent.get("claims") or {}).get("P2600", []):
                v = st.get("mainsnak", {}).get("datavalue", {}).get("value")
                if isinstance(v, str):
                    held.add((qid, v))
    missing = [(q, g, n) for q, g, n in want if (q, g) not in held]
    # Anything this run touches leads, and is exempt from the cap: the cap is a pacing rule for
    # speculative identifications, never a reason to label an item whose id we are withholding.
    pri = set(priority_qids or ())
    lead = [t for t in missing if t[0] in pri]
    rest = [t for t in missing if t[0] not in pri]
    lines = []
    # The lead is exempt from `MANUAL_P2600_PER_RUN` on purpose -- never label an item whose id
    # we are withholding -- but exempt is not unbounded. `P2600_LEAD_CAP` is the backstop; the
    # real fix is `NAME_ADD_CAP`, which stops the run touching 1,269 items in the first place.
    for q, g, n in lead[:P2600_LEAD_CAP] + rest[:MANUAL_P2600_PER_RUN]:
        if n:
            lines.append(f"#   {q} {n}: P2600 from a hand identification")
        lines.append(f'{q}\tP2600\t"{g}"')
    return lines, len(want), len(want) - len(missing), refused


#: ⛔ **THE TWO PEOPLE WHOSE ANCESTRY GROWS EVERY RUN.** Ruled 2026-09-18, given as two Geni
#: links and two QIDs: *"for these two people I want you to go crazy with their ancestors. Every
#: run should add a full ring to their ancestry."*
#:
#:     6000000000757999620  Q141493478  Inger Axelsdatter Guntersberg
#:     6000000002621242041  Q141450322  Olfvir / Olver Romer
#:
#: ⛔ **AND THE LEDGER'S GENI ID FOR `Q141450322` IS THE HUSK.** `garborg-qids.tsv` pairs that
#: QID with `6000000227289508960`, which `queue.md` records as a merged-away profile that
#: REDIRECTS to `6000000002621242041`. Both ids seed the walk, because the tree may hold either
#: and a seed that resolves to nobody grows nothing while printing a cheerful zero.
PRIORITY_ANCESTOR_SEEDS = (
    "6000000000757999620",      # Inger Axelsdatter Guntersberg, Q141493478
    "6000000002621242041",      # Olfvir / Olver Romer, Q141450322
    "6000000227289508960",      # the husk the ledger still pairs with Q141450322
    # ⛔ **PICKED OUT BY HAND OFF THE HETHEL GAPS PAGE, 2026-09-18**: *"these are the most
    # interesting people"*. Both are already in the synoptic tree, so the ring grows their
    # ancestry the same way it grows the two above -- nothing had to be created first.
    #
    # Their Hethel ancestry is why they are here, and it is clean -- no `Hethelo`, no `Kroll`,
    # no `Several generations` anywhere in either:
    #   Gellone    71 ancestors over 9 generations. Carolingian and Merovingian on one side,
    #              and on the other the Babylonian exilarchs -- Natronai, Nehemiah Bar Hanini,
    #              Bustanai -- married into Sassanid Persia through Dara-Izdundad. That is the
    #              descent from antiquity this campaign is for.
    #   Torgeir    11 ancestors over 9 generations, the Icelandic Haukdaelir: Tume Kolbeinsson,
    #              Kolbein Arnorsson, Lawspeaker Gizur Hallsson, Bishop Isleiv Gizursson,
    #              Teit Ketilbjornsson.
    "6000000006128315972",      # Saint William of Gellone / Sant Guilhem de Gellona, 755-812
    "6000000015677500609",      # Torgeir Ingemundsson, b. 1200
    # ⛔ **ADDED 2026-09-20 BY HAND**: *"I think I want an ancestor ring to go from
    # Q141223733 every time too. for future generations."* Hans Bertil Frisk, in the
    # account owner's own MATERNAL line -- which is the side the ring is worth most on,
    # because the maternal ancestry is 570 people against 7,684 paternal and the surname
    # leads keep landing where the tree is thinnest.
    "6000000177921459066",      # Hans Bertil Frisk, Q141223733
    # ⛔ **ADDED 2026-09-24 BY HAND**: *"Add an ancestor ring for Arne Garborg and Johannes
    # Bureus and Robert Ettinger. It is not appropriate for them to be overly focused on me."*
    # Seeded on the QIDs named, which are descendants of the figures and override them:
    "5130591198120138104",      # Elsebe Hartniksdatter Rømer, Q141529420, 1358-1419
    "6000000008367536363",      # Margareta Jöransdotter Sabelfana (Bureus), Q141523581, d. 1681
    "6000000003022010249",      # Robert Chester Wilson Ettinger, Q714044, 1918-2011
    "6000000005607426344",      # Hans Eivind Garborg, Q141168827, 1925-2008
    # ⛔ **ADDED 2026-09-24 BY HAND, REPLACING `build-ancestor-creations.py`**: *"completely
    # scratch that thing and just have me as an ancestor that a ring comes from"*. That script
    # made two of the owner's ancestors a day -- 6,475 lacked an item, ~3,240 days -- where a
    # ring makes the next full generation every run.
    "6000000087535357291",      # Emma Leonhart, the account owner
    # ⛔ **ADDED 2026-09-24 BY HAND**: the 19 Bure entry points outside the world-tree
    # component on Wikidata (`reports/bure-wikidata-connectivity.csv`), all reachable from
    # another Bure person in our tree.
    "311815313480004654",    # Olof Nauclér, Q16649960
    "6000000017424989989",   # Nils Abraham Bruncrona, Q16945159
    "6000000006783257558",   # Erik Carlsson Odelström, Q19631563
    "6000000078709755794",   # Olof Broman, Q2021113
    "5580434788100067215",   # Carl Reinhold Sahlberg, Q2361145
    "6000000033257118889",   # Peter Artedi, Q524071
    "6000000007293370456",   # Johan Fredrik Adelheim Borgström, Q5542574
    "6000000038458872253",   # Erik Alstrin, Q5547967
    "6000000172119806833",   # Daniel Djurberg, Q5622753
    "6000000007548228373",   # Martinus Erici Gestrinius, Q5757435
    "6000000003770432103",   # Engelbert Hallenius, Q5783613
    "6000000008831013351",   # Gustaf Harmens, Q5790728
    "6000000019777574162",   # Israel Hwasser, Q5818420
    "6000000044191693814",   # Gabriel Hansson Marklin, Q5976894
    "6000000023896755915",   # Lars Georg Rabenius, Q6060350
    "6000000017425518359",   # Olof Ingelsson Rabenius, Q6060365
    "6000000006783102821",   # Erik Odelstierna, Q6158199
    "6000000012044161205",   # Anders Sidner, Q6175446
    "6000000009585266046",   # Per Henrik Widmark, Q6240337
    # ⛔ **ADDED 2026-10-03 BY HAND**: *"add ancestors of https://www.wikidata.org/wiki/Q185152
    # to ring as well as current Japanese emperor and https://en.wikipedia.org/wiki/Yi_Ku"*.
    "6000000009796535956",   # Puyi, Q185152
    "6000000001783830969",   # Naruhito, Q217096
    "6000000028895625641",   # Yi Ku, Q496421
)


#: Ring people created per run (Emma, 2026-10-02: "cap out the ring", 500).
RING_CAP = 500


def priority_ancestor_ring(our_items, fam_p, famc, on_wikidata=()):
    """The next FULL generation of ancestors of `PRIORITY_ANCESTOR_SEEDS`, uncapped.

    Walks up from the seeds THROUGH people who already hold a QID and stops at the first person
    above who does not. Everybody standing on that boundary is returned -- the whole ring, not a
    sample of it and not a quota slice, because the instruction was *a full ring* every run.

    **It advances itself.** The people this returns are created, enter the ledger, and are
    therefore walked THROUGH on the next run rather than returned again -- so the boundary moves
    one generation further out each time with nothing to maintain. That is the whole design: no
    depth counter, no cursor, no state, and no way for it to quietly stop.

    **It is a frontier and not a depth.** Where one branch is already on Wikidata six
    generations up and another stops at two, this returns both boundaries at once. A depth
    counter would hold the deep branch back to the shallow one's pace.

    ⛔ **AND IT WALKS THROUGH EVERYBODY WIKIDATA ALREADY HAS, NOT ONLY THE LEDGER.** Measured
    2026-09-27: the ring was 689 people, and about 400 of them were dropped from the batch
    because Wikidata already carries their `P2600` or the correspondence already pairs them
    (`on_wikidata`). Stopping at them returned the same people every run and never reached
    their parents, so the ring looked nearly finished (58 new a run) while it was stuck.
    """
    # ⛔ **THE SEEDS TAKE TURNS (2026-10-03).** The frontier came back as one set and the cap kept
    # its 500 lowest Geni ids sorted as text, so a seed whose line has high ids never got a place:
    # Puyi's 13 frontier people sat at positions 762-841 of a 2,876-person ring and none reached
    # a batch (error report, Emma, 2026-10-03). Each seed's frontier is walked and sorted on its
    # own, and the result interleaves them, one from each seed in turn, so a cap on the front of
    # it gives every seed its share. Deterministic: the seed order and the sort fix the order.
    per_seed = []
    for seed in PRIORITY_ANCESTOR_SEEDS:
        frontier, seen, stack = {}, set(), [seed]
        while stack:
            g = stack.pop()
            if g in seen:
                continue
            seen.add(g)
            for fam in famc.get(g, []):
                for parent in fam_p.get(fam, []):
                    if parent in our_items or parent in on_wikidata:
                        stack.append(parent)
                    else:
                        frontier.setdefault(parent, fam)
        per_seed.append(sorted(frontier.items()))
    out = {}
    for i in range(max((len(f) for f in per_seed), default=0)):
        for f in per_seed:
            if i < len(f):
                out.setdefault(*f[i])
    return out


#: ⛔ **A CREATED INDIVIDUAL GETS A LIFE DESCRIPTION. Ruled 2026-09-19**, reversing the hard rule
#: that stood from 2026-08-30: *"($DATE_OF_BIRTH - $DATE_OF_DEATH) should be the descriptions we
#: make on individuals. Include the gedcom qualifiers ... include them in the descriptions we
#: generate. These descriptions will be verbose enough that they will hopefully never collide
#: but stop us from recreating our own items multiple times."*
#:
#: **The point is the collision, and it runs the opposite way from the old rule.** Wikibase
#: refuses a creation only when the label AND a NON-EMPTY description both match. Measured
#: 2026-09-19: eleven live items are labelled `Margareta` with no description and four are
#: labelled `Hans Larsson`, all coexisting -- so a blank description means OUR OWN duplicate is
#: never refused either. A description dense enough to be unique is what makes Wikidata catch us
#: re-creating somebody we already made.
#:
#: **The form is the attested one, cleaned of its failure modes.** Sampled over 158 humans in a
#: Genealogics/WikiTree import: 61% carry dates, but only 8% cleanly -- 20% open with a bare
#: dash when the birth is unknown, 15% leak `Est`/`Abt`/`Bef`/`Aft`, and 3% are junk like
#: `Peerage person ID=131840`. The qualifiers are KEPT here on instruction, because they are
#: what the GEDCOM actually says; what is not kept is the leading dash, because a description
#: starting `- 1590` reads as a typo rather than a fact.
DESC_MAX = 240


#: GEDCOM writes its months and its qualifiers in capitals -- `25 OCT 1801`, `ABT 1518`,
#: `BET 848 AND 850`. Ruled 2026-09-19 off a live item: *"a lot of the dates are in ALL CAPS
#: abbreviations ... Gunder Larssen Tjorn (Q141499899) is 25 OCT 1801 - 22 AUG 1888 but should
#: be 25 Oct 1801 - 22 Aug 1888. ALL CAPS is not good."*
#:
#: Only the KNOWN keywords are touched. A capitalised word this does not recognise is left
#: exactly as it is, because a date field can carry a place or a note and lower-casing an
#: unknown token would corrupt a name -- `NN`, `II`, an initial. The connectors inside a range
#: go lower-case because `Bet 848 And 850` reads as a title and `Bet 848 and 850` reads as a
#: date.
DATE_WORDS = {w: w.title() for w in (
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
    "AFT", "BEF", "EST", "CAL", "INT", "BET", "FROM",
)}
# ABT is the one GEDCOM abbreviation with an ordinary English word behind it, and it is the
# commonest of them. Ruled 2026-09-19: *"ABT should turn into circa"*. Lower case, because it
# is a word in the sentence rather than a label on it.
DATE_WORDS["ABT"] = "circa"
DATE_WORDS.update({"AND": "and", "TO": "to", "BC": "BC", "AD": "AD"})


def normalise_date_case(raw):
    """`25 OCT 1801` -> `25 Oct 1801`; `BET 848 AND 850` -> `Bet 848 and 850`."""
    return " ".join(DATE_WORDS.get(tok, tok) for tok in (raw or "").split())

def is_latin_text(text):
    """True when every letter in `text` is a Latin letter (an English description's script)."""
    import unicodedata
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and all(unicodedata.name(ch, "").startswith("LATIN") for ch in letters)


#: A relationship phrase inside a Geni place field, from the separator in front of it to the end.
PLACE_RELATION_RE = re.compile(
    r"[\s,;-]*(?:\?\s*)?(?:natural\s+)?\b(?:son|daughter|child|father|mother|parent|wife|husband|"
    r"spouse|brother|sister|widow|widower|datter|dotter)\s+(?:of|av|til|till)\b.*$", re.I)


def life_description(facts_row, places_row):
    """`12 Mar 1550 Bergen - Aft 1596 Isnäinen, Pernaja` or `""`.

    Dates come from `birth_date_raw`/`death_date_raw`, so the GEDCOM qualifier survives
    rather than being parsed away: `ABT 1518` reads out as `circa 1518`. Places come
    from `reports/derived-places.csv`, which the merge writes beside the tree because
    `CLAUDE.md`'s 2026-09-10 ruling keeps `PLAC` out of `merged.ged`.

    A side with neither a date nor a place is omitted entirely rather than left as an empty
    half, so the output is never `- 1590` and never trails a dash.
    """
    f = facts_row or {}
    p = places_row or {}

    def side(date_key, place_key):
        d = normalise_date_case(" ".join((f.get(date_key) or "").split()))
        raw = " ".join((p.get(place_key) or "").split())
        # ⛔ **NO RELATIONSHIP PHRASE IN ANY DESCRIPTION (Emma, 2026-09-30) reaches it through the
        # PLACE either.** 95 Geni place fields carry one (`Norway - son of Sigurd I`, `Italy - ? wife
        # of Cesare Borgia`), and this rung copied it: `Q141611057` went out `born circa 1110
        # Trondheim - son of Sautha-Ulf`. The place is cut where the phrase starts (2026-10-07).
        raw = PLACE_RELATION_RE.split(raw, 1)[0].rstrip(" -,;?")
        # ⛔ Ruled 2026-09-26: a RESOLVED place gives its English label, an unresolved one its
        # raw source string. A description exists to be unique, not good, so the raw string is
        # the default and the label is a compromise with Wikidata.
        pl = place_label(raw) or raw
        return " ".join(x for x in (d, pl) if x)

    born, died = side("birth_date_raw", "birth_place"), side("death_date_raw", "death_place")
    if born and died:
        out = f"{born} - {died}"
    elif born:
        out = f"born {born}"
    elif died:
        out = f"died {died}"
    else:
        return ""
    return out[:DESC_MAX].rstrip(" -,")



_PLACE_QIDS = None


def place_qid(raw):
    """The item `reports/place-qids.tsv` reads `raw` as, or `""` when it reads nothing usable.

    A string that resolved no further than its country (`Stokka, Gjesdal, Rogaland, Norge` reaching
    only `Norge`) is too coarse to state as where somebody was born, so it is left out; a string
    that WAS just a country (`Norway`) is stated as written.
    """
    global _PLACE_QIDS
    if _PLACE_QIDS is None:
        _PLACE_QIDS = {}
        path = ROOT / "reports" / "place-qids.tsv"
        if path.exists():
            with open(path, encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh, delimiter="\t"):
                    depth, parts = int(row.get("depth") or 0), int(row.get("parts") or 0)
                    if row.get("qid") and (depth >= 2 or parts == 1):
                        _PLACE_QIDS[row["place"]] = row["qid"].removeprefix("wd:")  # stored wd:Qn (2026-11-29)
                        _PLACE_LABELS[row["place"]] = (row.get("label_en") or "").strip()
    return _PLACE_QIDS.get(raw, "") if raw else ""


_PLACE_LABELS = {}

_FAMILY_SOURCES = None
_FS_IDS = {}


def family_source(g, relation, relative):
    """`fs`, `both` or `geni`: which database gives the link `g` -[relation]-> `relative`.

    ⛔ **A LINK ONLY FAMILYSEARCH GIVES IS NOT CITED TO GENI** (the citation queue item,
    2026-09-27). The merged tree carries FamilySearch renders on Geni xrefs, so without this every
    such link went out as `S2600`: a false citation. `derive-family.py` writes the provenance to
    `reports/derived-family-sources.csv` from the family records (`@FFS…@` against
    `@F<digits>@`); a link with no row there is Geni's alone. A missing file means `geni`
    everywhere, which is how every link was cited before.
    """
    global _FAMILY_SOURCES
    if _FAMILY_SOURCES is None:
        _FAMILY_SOURCES = {}
        path = ROOT / "reports" / "derived-family-sources.csv"
        # ⛔ A FamilySearch id removed on Emma's order is never loaded, so no statement and no
        # `S2889` citation can use it (2026-10-02: links still cited `G644-GSR` after removal).
        removed = removed_fs_ids()
        if path.exists():
            with open(path, encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    if row["relation"] == "fs_id":
                        if row["relative"] not in removed:
                            _FS_IDS.setdefault(row["geni_id"], row["relative"])
                    else:
                        _FAMILY_SOURCES[(row["geni_id"], row["relation"],
                                         row["relative"])] = row["source"]
    return _FAMILY_SOURCES.get((g, relation, relative), "geni")


def cite(g, relation=None, relative=None):
    """The reference fragment for a statement about `g`, by the source that gives it.

    `S2600` Geni for a Geni link and for everything not yet traced (dates, places, siblings);
    `S2889` FamilySearch for a link only FamilySearch gives; both snaks in ONE reference when
    both give it (a second line would reach the sender as a second, duplicate statement, since
    a CREATE's claims are sent as a list). The FamilySearch id is `g`'s own, else the relative's;
    a FamilySearch-only link with neither goes out uncited rather than cited to Geni.
    """
    geni = f'\tS2600\t"{g}"'
    if not relation:
        return geni
    src = family_source(g, relation, relative)
    if src == "geni":
        return geni
    fs = _FS_IDS.get(g) or _FS_IDS.get(relative, "")
    fs_ref = f'\tS2889\t"{fs}"' if fs else ""
    return fs_ref if src == "fs" else geni + fs_ref


def cite_sibling(a, b, fam_rows):
    """The reference for `a P3373 b`: a database gives a sibling link when it links BOTH to the
    same parent (`build-relationship-sources-backfill.reference_for` applies the same rule).
    Siblings with no shared parent on record stay `S2600`, as every sibling was cited before."""
    fa, ma = _parents(a, fam_rows)
    fb, mb = _parents(b, fam_rows)
    shared = [(rel, par) for rel, pa, pb in (("father", fa, fb), ("mother", ma, mb))
              for par in pa if par in pb]
    pairs = [(family_source(a, rel, par), family_source(b, rel, par)) for rel, par in shared]
    geni = not pairs or any(all(x != "fs" for x in pr) for pr in pairs)
    fs = any(all(x != "geni" for x in pr) for pr in pairs)
    fs_id = _FS_IDS.get(a) or _FS_IDS.get(b, "")
    out = f'\tS2600\t"{a}"' if geni else ""
    if fs and fs_id:
        out += f'\tS2889\t"{fs_id}"'
    return out


_DATE_SOURCES = None


def cite_date(g, event, raw):
    """The reference for `g`'s `event` (`BIRT`/`DEAT`) date `raw`, by the database that gives it.

    `reports/derived-date-sources.csv` is written by the merge (`genimerge.merge.merge_files`)
    for the people the FamilySearch renders put on Geni xrefs: `fs`, `geni` or `both` per date
    value. A date with no row is Geni's, as every date was cited before. Same shapes as `cite`.
    """
    global _DATE_SOURCES
    if _DATE_SOURCES is None:
        _DATE_SOURCES = {}
        path = ROOT / "reports" / "derived-date-sources.csv"
        if path.exists():
            with open(path, encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    _DATE_SOURCES[(row["geni_id"], row["event"], row["date"])] = row["source"]
    family_source(g, None, None)          # loads the FamilySearch ids
    src = _DATE_SOURCES.get((g, event, " ".join((raw or "").split())), "geni")
    geni = f'\tS2600\t"{g}"'
    fs = _FS_IDS.get(g, "")
    fs_ref = f'\tS2889\t"{fs}"' if fs else ""
    return geni if src == "geni" else (fs_ref if src == "fs" else geni + fs_ref)


_MARRIAGE_PLACES = None


def marriage_qualifiers(a, b):
    """The qualifiers a `P26` between Geni people `a` and `b` carries for where they married.

    ⛔ **RULED 2026-09-27 (the marriage-places item):** `P2842` *place of marriage* with our reading
    of the place, and ALSO `P6375` *street address* holding Geni's exact place string, the way
    `P1932` holds it on a birth or death place -- *"not strictly an address, but an address is the
    usual home for this information"*. Checked live the same day: `P6375` is monolingual text, its
    property scope allows qualifier use, and `P26`'s allowed-qualifiers constraint lists both; the
    live `P26`s already qualified with it report no violation. The language is `und`
    (undetermined, used on 1,138 `P6375` values already): Geni's strings mix languages
    (`Klepp, Rogaland, Norway`) and guessing one per string is the inference refused for
    nicknames. Only a place `place_qid` resolves goes out, as for birth and death: an unresolved
    string (`4 born` is one) sends nothing. `""` when there is nothing to say.
    """
    global _MARRIAGE_PLACES
    if _MARRIAGE_PLACES is None:
        _MARRIAGE_PLACES = {}
        path = ROOT / "reports" / "derived-marriages.csv"
        if path.exists():
            with open(path, encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    raw = " ".join((row.get("marriage_place") or "").split())
                    if raw and row.get("husband") and row.get("wife"):
                        _MARRIAGE_PLACES.setdefault(frozenset((row["husband"], row["wife"])), raw)
    raw = _MARRIAGE_PLACES.get(frozenset((a, b)), "")
    qid = place_qid(raw)
    return f'\tP2842\t{qid}\tP6375\tund:"{qs(raw)}"' if qid else ""


def place_label(raw):
    """The English label of the place `raw` resolves to, or `""` when it does not resolve."""
    place_qid(raw)
    return _PLACE_LABELS.get(raw, "") if raw else ""


_OCCUPATIONS = None


def occupation_of(raw):
    """`(qid, English label)` that `reports/occupation-qids.tsv` reads `raw` as, else `("", "")`."""
    global _OCCUPATIONS
    if _OCCUPATIONS is None:
        _OCCUPATIONS = {}
        path = ROOT / "reports" / "occupation-qids.tsv"
        if path.exists():
            with open(path, encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh, delimiter="\t"):
                    if row.get("qid"):
                        _OCCUPATIONS[row["occupation"]] = (row["qid"].removeprefix("wd:"), row.get("label_en") or "")  # stored wd:Qn (2026-11-29)
    return _OCCUPATIONS.get(raw, ("", "")) if raw else ("", "")


#: `P1039` *kinship to subject* on a `P3373` *sibling* statement: what the VALUE is to the
#: subject. Labels read live 2026-09-26. Half-siblings only; see `sibling_kinship`.
KINSHIP = {
    ("paternal", "M"): "Q19595226",     # paternal half-brother
    ("paternal", "F"): "Q19595228",     # paternal half-sister
    ("maternal", "M"): "Q19595227",     # maternal half-brother
    ("maternal", "F"): "Q19595229",     # maternal half-sister
}


def _parents(g, fam_rows):
    row = fam_rows.get(g) or {}
    split = lambda v: tuple(x.strip() for x in (v or "").split(" | ") if x.strip())
    return split(row.get("fathers") or row.get("father")), split(row.get("mothers") or row.get("mother"))


#: `(a, b) -> "paternal" | "maternal"` for half-siblings, filled from the family objects in `main`.
HALF_SIBLINGS = {}


def patronymic_role_repairs(entities, ours, item_label, cap):
    """`Qperson P5056 Qitem P3831 Qrole` lines for live patronymic statements lacking their role.

    Emma's model on `Q141562457` (2026-09-27, `docs/rules/names.md`): a person with more than one
    patronymic carries each one's culture as `P3831`. `statements_for` writes it on new
    statements; this brings the live ones of people we created to it. The line repeats the
    statement WITH the qualifier, which the sender attaches by GUID (`plan_attachments`) and
    QuickStatements adds to the existing statement. A statement already carrying `P3831` is
    skipped, so the pass stops by itself. `entities` is `[(qid, entity)]`, `item_label(qid)`
    the name item's Latin label.
    """
    out = []
    for q, entity in entities:
        if q not in ours:
            continue
        claims = [c for c in ((entity or {}).get("claims") or {}).get("P5056", [])
                  if c.get("rank") != "deprecated"]

        def value(c):
            v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
            return v.get("id") if isinstance(v, dict) else None
        if len({value(c) for c in claims} - {None}) < 2:
            continue
        for c in claims:
            if len(out) >= cap:
                return out
            v = value(c)
            role = patronymic_culture(item_label(v) or "") if v else ""
            if role and "P3831" not in (c.get("qualifiers") or {}):
                out.append(f"{q}	P5056	{v}	P3831	{role}")
    return out


def sibling_kinship(subject, sibling, fam_rows, facts):
    """The `P1039` qualifier fragment for `sibling` as the subject's half-sibling, or `""`.

    ⛔ **FROM THE FAMILY OBJECTS. Ruled 2026-09-26 (Emma): siblings are about the GEDCOM family
    objects, and the family objects are the core thing** (grounded 2026-09-27). Two children of the
    SAME family are siblings with no qualifier, whether full or unknown. Two children of DIFFERENT
    families are half-siblings only when those families share one parent and each has a different,
    known other parent; the shared parent's sex makes it paternal or maternal. `HALF_SIBLINGS` holds
    those pairs (built in `main`, where the family maps are read). The recorded-parent rule this
    replaces could not tell a second family from a duplicate of the same couple.
    """
    kind = HALF_SIBLINGS.get((subject, sibling))
    if not kind:
        return ""
    sex = ((facts.get(sibling) or {}).get("sex") or "").upper()
    qid = KINSHIP.get((kind, sex))
    return f"\tP1039\t{qid}" if qid else ""

def _places_table():
    """`{geni_id: {"birth_place", "death_place"}}` from the file the merge writes beside the tree.

    A missing file yields an empty table and dates-only descriptions, which is the safe
    direction: the batch is no worse than it was and nothing waits on a rebuild.
    """
    path = ROOT / "reports" / "derived-places.csv"
    if not path.exists():
        return {}
    out = {}
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            g = (row.get("geni_id") or "").strip()
            if g:
                out[g] = row
    return out


def read_tree():
    fam_p = collections.defaultdict(list)
    fam_c = collections.defaultdict(list)
    fams = collections.defaultdict(list)
    famc = collections.defaultdict(list)
    merged = ROOT / "out" / "merged.ged"
    if not merged.exists() and FAMILY_STRUCTURE.exists():
        # **All four maps are stored, not two of them inverted.** Deriving `fams`/`famc` by
        # inverting `fam_p`/`fam_c` looked equivalent and is not: those come from the PERSON's
        # `FAMS`/`FAMC` pointers while the others come from the FAMILY's `HUSB`/`WIFE`/`CHIL`,
        # and the two disagree wherever one side of the pair is missing -- 842,548 against
        # 833,632, and 1,182,519 against 1,177,873. Measured before shipping, not after.
        into = {"fam_p": fam_p, "fam_c": fam_c, "fams": fams, "famc": famc}
        with open(FAMILY_STRUCTURE, encoding="utf-8") as f:
            next(f, None)
            for line in f:
                name, _, rest = line.rstrip(chr(10)).partition(chr(9))
                key, _, values = rest.partition(chr(9))
                target = into.get(name)
                if target is not None and key:
                    target[key].extend(values.split())
        return fam_p, fam_c, fams, famc
    cur = kind = None
    with open(merged, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("0 @"):
                p = line.split()
                cur, kind = p[1][2:-1], (p[2].strip() if len(p) > 2 else "")
            elif cur and line.startswith("1 "):
                tag, _, val = line[2:].strip().partition(" ")
                if kind == "FAM":
                    if tag in ("HUSB", "WIFE"):
                        fam_p[cur].append(val[2:-1])
                    elif tag == "CHIL":
                        fam_c[cur].append(val[2:-1])
                elif kind == "INDI":
                    if tag == "FAMS":
                        fams[cur].append(val[2:-1])
                    elif tag == "FAMC":
                        famc[cur].append(val[2:-1])
    return fam_p, fam_c, fams, famc



#: The path whose CJK labels were asked for by name on 2026-09-07: the entire line from Arne to
#: Charlemagne needs CJK labels, in the next batch. Read as DATA from the
#: file the repo already holds; this is not a resurrection of the spine machinery removed on
#: 2026-09-02, and nothing else in the run consults it.
CJK_PRIORITY_PATH = "paths/charlemagne-to-arne-garborg.tsv"

#: **The QIDs handed over directly, which outrank anything derived.** Nine items were sent as
#: photographs on 2026-09-07 with their QIDs, and reading those beats deriving a set:
#: `Q141205937` **Ragnhild Eyvindsdotter Byre** has no `ja`, `zh` or `ko` at all and is **not on
#: the Charlemagne path**, so `CJK_PRIORITY_PATH` misses her entirely. A file, not a literal, so
#: the next one named is one line.
CJK_PRIORITY_FILE = "reports/cjk-priority-qids.tsv"


def _cjk_priority_qids(our_items):
    """QIDs of the people on `CJK_PRIORITY_PATH`, for the label cap to take first.

    **Newest-QID-first puts this path LAST**, which is the standing ordering working against
    this request: its people are `Q3044` Charlemagne and `Q43974` Louis the Pious, the oldest items
    in the ledger, and with 963 items waiting behind a cap of 30 "next batch" would have meant
    about a month. A missing file yields an empty set and the ordering is unchanged.
    """
    out = set()
    named = ROOT / CJK_PRIORITY_FILE
    if named.exists():
        with open(named, encoding="utf-8", newline="") as fh:
            out |= {(row.get("qid") or "").strip().removeprefix("wd:")  # stored wd:Qn (2026-11-29)
                    for row in csv.DictReader(fh, delimiter="\t")
                    if (row.get("qid") or "").strip().removeprefix("wd:").startswith("Q")}
    path = ROOT / CJK_PRIORITY_PATH
    if path.exists():
        ids = set(re.findall(r"geni:(\d+)", path.read_text(encoding="utf-8")))
        out |= {q for g, q in our_items.items() if g in ids}
    return out



def drop_held_restatements(lines, live_values):
    """Drop every line that only restates a statement the item already holds. `(lines, n)`.

    ⛔ **THE GATE MUST RUN ON WHAT IS WRITTEN, INCLUDING THE HEAD** — the same lesson
    `refuse_non_local` records one function below. The in-compose version of this ran over
    `lines` alone, and the hand-identification block is prepended as `head` afterwards, so
    `Q141502960 P2600 "375732891600013185"` reached line 9 of the composed batch as a pure
    no-op. `manual_p2600_lines` checks live and is usually right; when its one batched request
    misses, nothing downstream was asking.

    **Bare only.** A line carrying a qualifier or a reference is attaching something the item
    does not have, which is a real edit and the whole point of the growth passes.

    `LAST` is never dropped — it names an item this run is creating, so the statement cannot
    already exist. Labels, aliases and descriptions are never dropped either: they REPLACE, and
    whether to send one is a different question from whether a claim is present.
    """
    kept, dropped = [], 0
    for line in lines:
        parts = line.split(chr(9))
        if (len(parts) == 3 and parts[0].startswith("Q") and parts[1].startswith("P")
                and parts[2] != "LAST"
                and (parts[0], parts[1], parts[2].strip('"')) in live_values):
            dropped += 1
            continue
        kept.append(line)
    return kept, dropped


def refuse_non_local(lines, allowed):
    """Drop every batch line whose SUBJECT is an existing item outside the universe and its ring.

    ⛔ **THE LAST GATE, AND IT IS A FUNCTION SO IT CAN BE TESTED.** It was written inline in
    `main()` on 2026-09-18 and could not be exercised without a full compose -- which then died
    three times on an unrelated `resolve-merged-qids.py` failure and an HTTP 429, so the gate was
    claimed as a fix while never once having executed. A guard nobody has watched run is the
    failure this whole night is made of.

    **Scope is the batch, not a path through it.** The first attempt filtered `derived_labels`
    only, and the very next batch still carried `P22`, `P40` and `P2600` lines on the same
    out-of-universe items: 936, 962 and 985 of them across the three day files, on 300, 321 and
    348 distinct items. `CLAUDE.md` § *AN EDIT GOES ON AN ITEM IN THE UNIVERSE, OR ONE STEP
    BEYOND IT. ALL EDITS, NO EXCEPTIONS*.

    `CREATE` blocks and their `LAST` lines pass untouched: a creation carries no QID yet, and
    `compose` already picks creations from inside the universe by construction.
    """
    if not allowed:
        raise ValueError("refuse_non_local called with an empty universe -- that is the absence "
                         "of the gate, not permission; recompose the universe first")
    never = _never_edit()
    # A relative of a person this batch creates is one hop from an edited item, so a member
    # (Emma, 2026-10-02); `qs_v1.creation_relatives` carries the ruling.
    allowed = set(allowed) | qs_v1.creation_relatives(lines)
    kept, dropped = [], []
    for ln in lines:
        m = re.match(r"^(Q\d+)	", ln)
        if m and m.group(1) in never:
            dropped.append(m.group(1))
            continue
        if m and m.group(1) not in allowed:
            dropped.append(m.group(1))
            continue
        kept.append(ln)
    if dropped:
        names = sorted(set(dropped))
        print("BATCH GATE: dropped %d line(s) on %d item(s) neither in the universe nor one step "
              "beyond it: %s%s" % (len(dropped), len(names), ", ".join(names[:8]),
                                   " ..." if len(names) > 8 else ""))
    return kept


def _missing_cjk_labels(our_items, labels, table, live_labels):
    """`Lja`/`Lzh`/`Lko` for a ledger item whose LATIN label is already right and that has none.

    **Raised 2026-09-07**, on the whole Arne → Charlemagne line reading with no Japanese label
    at all: the entire line needs CJK labels, and a lot of them are missing. It was not
    scheduled. The ones that render cleanly ship in the next batch.

    **Why nothing reached them.** `_label_corrections` emits CJK only as a SIDE EFFECT of a
    `mul`/`en` correction — its two grounds are an abbreviation expansion and the birth-name
    flip. An item whose Latin label is already correct is skipped, and its missing `ja`/`zh`/`ko`
    is never noticed. Measured on the batch of 2026-09-07: **0 of the 34 spine items appear in
    it at all**, and the whole 1,717-line file carried 48 `Lja` lines.

    **PURELY ADDITIVE. It never rewrites a label that exists.** A language is emitted only where
    `live_labels` has no value for it, so this cannot touch a hand-edit and cannot restate
    § *The purpose is to ADD to Wikidata, not to correct it*. A disagreement with an existing
    CJK label is a different question and stays with `_label_corrections`.

    **An absent live-labels file means "we do not know", not "the item has nothing"** — the rule
    `read_live_labels` states in its own docstring. With no file this emits nothing rather than
    blanket-writing every item.
    """
    out = []
    if not live_labels:
        return out
    seen = {qid for (qid, _lang) in live_labels}
    for geni_id, qid in sorted(our_items.items(), key=lambda kv: kv[1]):
        if qid not in seen:
            continue                      # never fetched: we do not know what it holds
        want = labels.get(geni_id, "")
        if not want or is_relationship_description(want):
            continue
        if qid in CJK_LABELS_NOT_OURS:
            continue
        # **⛔ NEVER DERIVE CJK FROM A LATIN LABEL THAT DISAGREES WITH THE LIVE ONE.** The CJK
        # forms are a transliteration of the primary label, so emitting them while the two
        # disagree writes our disagreement into three more languages at once — and the
        # disagreement is often OURS. Of the five items photographed twice, three are
        # blocked by exactly this:
        #
        #   Q6197518   ours `Svantepolk Knutsson Knutsson Skarsholmsätten` against live
        #              `Svantepolk Knutsson` — the duplicated patronymic reported by hand
        #   Q19842232  ours `Algot Bryniolfsson` against live `Algot Brynolfsson`
        #   Q141205942 ours `Tore II Gardson Gard` against live `Tore Gardsson`
        #
        # An item with no live `mul` is not a disagreement, only an absence, and still qualifies.
        current_mul = live_labels.get((qid, "mul"))
        if current_mul and current_mul != want:
            continue
        ja, zh, ko = label_in(want, table)
        if not ja:
            continue
        value = {"ja": ja, "zh": zh, "ko": ko}
        # **A WRONG CJK label is the other half of this, and the additive rule alone skips it.**
        # Three of the nine items photographed on 2026-09-07 -- `Q141336505` Carl August
        # Tigerstedt, `Q141313961` Helena Maria Linnerhielm and `Q141337174` NN Torbjørnsdotter
        # Skofteland -- HOLD all three languages and hold them wrong, built before the `-dt`
        # fix, before `ogift` came out of the label, and from a child-based description. An
        # item whose Latin label is already right is exactly where those went unnoticed.
        #
        # Overwriting a CJK value is what `_label_corrections` already does whenever a Latin
        # correction fires; this reaches the same items when the Latin label needs nothing.
        # `CJK_LABELS_NOT_OURS` is the guard for a value set by hand.
        # ⛔ **ABSENT ONLY. THIS OVERWROTE KANJI WITH KATAKANA AND HAD TO BE UNDONE BY HAND.**
        # Reported 2026-09-18: *"non-local Japanese label application that overwrote kanji"*.
        # This line used to fire wherever the live value DIFFERED from ours, which on a Japanese
        # person means replacing a real kanji name with a katakana transliteration of the LATIN
        # spelling. Nine went out at 07:31 -- `Q135525010` カンポ・モトカトス, `Q135579354`
        # トスサヒメ・ノ・ミコト and seven more -- and were reverted one by one at 07:32. **81 more
        # were sitting in the batch behind them**, 90 in each of the three day files.
        #
        # The docstring above this function already says **PURELY ADDITIVE, it never rewrites a
        # label that exists**, and it was true when written; a later edit changed the test to a
        # disagreement check and left the docstring standing. `CLAUDE.md` says it twice over:
        # § *A title inside a label takes the NATIVE form in CJK, never a transliteration*, and
        # § *Wikidata's label beats ours. An existing `mul` is not ours to overwrite.*
        #
        # So: emit a language only where Wikidata holds NOTHING for it. A disagreement with an
        # existing CJK label is a different question and does not belong in an additive pass.
        todo = [c for c in ("ja", "zh", "ko")
                if value[c] and not (live_labels.get((qid, c)) or "").strip()]
        if not todo:
            continue
        absent = [c for c in todo if not live_labels.get((qid, c))]
        if absent:
            out.append(f"#   {qid}: {want!r} has no {'/'.join(absent)} label")
        for code in todo:
            live = live_labels.get((qid, code))
            if live:
                out.append(f"#   {qid}: holds {live!r} in {code}; ours is {value[code]!r}")
            out.append(f"#   {qid}: set the {code} label")
            out.append(f'{qid}\tL{code}\t"{qs(value[code])}"')
    if out:
        out = ["", "# " + "-" * 72,
               "# MISSING CJK LABELS -- ledger items whose Latin label is already right and",
               "#   that carry no ja/zh/ko. Purely additive: a language already holding a",
               "#   value is left alone. Raised 2026-09-07 on the Charlemagne line, where a",
               "#   lot of them were missing.",
               "# " + "-" * 72] + out
    return out


FORCED_LABELS_FILE = ROOT / "reports" / "forced-labels.tsv"



def _description_overwrites():
    """`Q… Den "…"` for the one description Emma ruled gibberish, while it still reads so.

    Ruled 2026-09-26: descriptions exist to be UNIQUE, not good, so the raw place strings in them
    stay, and the descriptions we made are not to be fixed -- except the one that was plain
    nonsense, `Q141499081`, whose place field carried the citation `jfr g og æ bok 2 s 422`.
    `reports/description-overwrites.tsv` holds its exact current text and the replacement, which
    keeps the dates and both place strings and drops only the citation. It is emitted only while
    the live description still equals the recorded text, so it goes once.
    """
    path = ROOT / "reports" / "description-overwrites.tsv"
    if not path.exists():
        return []
    rows = {r["qid"].removeprefix("wd:"): r for r in csv.DictReader(path.open(encoding="utf-8"), delimiter="\t")}  # stored wd:Qn (2026-11-29)
    out = []
    for shard in sorted((ROOT / "reports").glob("garborg-live-items-*.json")):
        for qid, entity in json.loads(shard.read_text(encoding="utf-8")).items():
            live = ((((entity or {}).get("descriptions") or {}).get("en") or {}).get("value"))
            if qid in rows and live == rows[qid]["description"]:
                out.append(f"#   {qid}: replace the nonsense description")
                out.append(f'{qid}\tDen\t"{qs(rows[qid]["replacement"])}"')
    return out


#: The report of labels composed from the name items, beside what each item holds live.
COMPOSED_LABELS_OUT = ROOT / "reports" / "composed-labels.tsv"
COMPOSED_LANGS = ("en", "ja", "zh", "ko")


def _name_parts(entity):
    """The QIDs of a person's name items in name order: given names by `P1545` (then as listed),
    then patronymics, then family names. Deprecated statements are skipped."""
    def ordered(prop):
        out = []
        for i, st in enumerate((entity.get("claims") or {}).get(prop) or []):
            if st.get("rank") == "deprecated":
                continue
            v = ((st.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
            if not isinstance(v, dict) or not v.get("id"):
                continue
            ords = [((q.get("datavalue") or {}).get("value") or "")
                    for q in (st.get("qualifiers") or {}).get("P1545") or []]
            try:
                key = int(ords[0]) if ords else None
            except ValueError:
                key = None
            out.append((key, i, v["id"]))
        # A statement with no `P1545` takes the lowest position the numbered ones leave free, in
        # the order listed (2026-09-28: `Q141550240` has Efraim unnumbered and Wilhelm numbered 2,
        # and sending the unnumbered one last composed `Wilhelm Efraim`).
        taken = {k for k, _i, _q in out if k is not None}
        free = (n for n in range(1, len(out) + len(taken) + 2) if n not in taken)
        out = [(k if k is not None else next(free), i, q) for k, i, q in out]
        return [q for _k, _i, q in sorted(out)]
    return ordered("P735") + ordered("P5056") + ordered("P734")


#: The languages whose label is filled from the name items (`composed-labels.tsv`). Emma,
#: 2026-10-02 by AskUserQuestion: English; 2026-10-03 by AskUserQuestion: ja, zh and ko too.
COMPOSED_LANGS_LIVE = ("en", "ja", "zh", "ko")


def _composed_en_labels(our_items, live_labels):
    """`Q Len "…"` for an item of ours with NO live label in a switched-on language, from the
    label its name items compose to (`write_composed_labels`). Empty slots only, never an
    overwrite; nothing at all when the live labels are unknown."""
    if not live_labels or not COMPOSED_LABELS_OUT.exists():
        return []
    ours = set(our_items.values()) if isinstance(our_items, dict) else set(our_items)
    out = []
    with open(COMPOSED_LABELS_OUT, encoding="utf-8", newline="") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # composed-labels.tsv stores wd:Qn in its first column (2026-11-29)
        for r in csv.DictReader(fh, delimiter="\t"):
            q, lang, composed = r["qid"], r["lang"], r["composed"]
            if (lang in COMPOSED_LANGS_LIVE and composed and not r["live"] and q in ours
                    and not live_labels.get((q, lang))):
                out.append(f'{q}\tL{lang}\t"{qs(composed)}"')
    if out:
        print(f"composed labels: {len(out)} empty {'/'.join(COMPOSED_LANGS_LIVE)} label(s) filled "
              f"from the name items")
    return out


def write_composed_labels():
    """`reports/composed-labels.tsv`: for every person in the live item shards, the label their
    name items compose to in each language (`namemodel.compose_label`, strictly), beside the live
    label. REPORT ONLY (2026-09-27): nothing here reaches the batch; each language is switched over
    on its own once the report shows coverage allows (queue, label composition)."""
    from namemodel import compose_label
    labels_path = ROOT / "reports" / "name-item-cjk-labels.tsv"
    if not labels_path.exists():
        print("composed labels: no reports/name-item-cjk-labels.tsv; report not written")
        return
    names = collections.defaultdict(dict)
    with open(labels_path, encoding="utf-8", newline="") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # name-item-cjk-labels.tsv stores wd:Qn in its first column (2026-11-29)
        for r in csv.DictReader(fh, delimiter="	"):
            names[r["qid"]][r["lang"]] = r["label"]
    rows, done = [], collections.Counter()
    people = 0
    for shard in sorted((ROOT / "reports").glob("garborg-live-items-*.json")):
        for qid, entity in sorted(json.loads(shard.read_text(encoding="utf-8")).items()):
            entity = entity or {}
            parts = _name_parts(entity)
            if not parts:
                continue
            live = {k: (v or {}).get("value", "") for k, v in (entity.get("labels") or {}).items()}
            whole = live.get("mul") or live.get("en") or ""
            people += 1
            for lang in COMPOSED_LANGS:
                got = compose_label(parts, lang, lambda q, l: names.get(q, {}).get(l), whole)
                if got:
                    done[lang] += 1
                    rows.append({"qid": qid, "lang": lang, "composed": got,
                                 "live": live.get(lang, "")})
    with open(COMPOSED_LABELS_OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["qid", "lang", "composed", "live"], delimiter="	")
        w.writeheader()
        w.writerows({**r, "qid": "wd:" + r["qid"]} for r in rows)   # wd:Qn: every stored Q carries its namespace (2026-11-29)
    print(f"composed labels: {people:,} people with name statements; composable " +
          ", ".join(f"{l} {done[l]:,}" for l in COMPOSED_LANGS) +
          f" -> {COMPOSED_LABELS_OUT.relative_to(ROOT)}")


#: `P1039` *kinship to subject* on a foster or adoptive parent's `P22`/`P25`. Emma, 2026-10-03:
#: *"Qualifier figure it out, for Toresfoestre I did it myself and that should be the standard"*:
#: Haakon Magnusson `Q1752172` `P22` Tore Tordsson with `P1039` foster father, `P25` Tore's wife
#: with foster mother, and the reverse `P40` left bare.
NON_BIRTH_KINSHIP = {("foster", "P22"): "Q20747105", ("foster", "P25"): "Q20747106",
                     ("adopted", "P22"): "Q61740757", ("adopted", "P25"): "Q61740758"}


def qualify_non_birth_parents(lines, our_items, live_entities=None, editable=None):
    """Put `P1039` on every `P22`/`P25` line whose child and parent are a foster or adoptive pair in
    `reports/derived-pedigree.csv`, and add one qualifying line for each such statement already
    live without it (subject in `editable` only, the locality the gate applies)."""
    path = ROOT / "reports" / "derived-pedigree.csv"
    if not path.exists():
        return lines
    kind = {}
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            for parent in (r["husb"], r["wife"]):
                if parent and r["pedigree"] in ("foster", "adopted"):
                    kind[(r["child"], parent)] = r["pedigree"]
    geni_of = {q: g for g, q in our_items.items()}
    out, current, done = [], None, 0
    for ln in lines:
        if ln == "CREATE":
            current = None
        m = re.match(r'^LAST\tP2600\t"([^"]+)"', ln)
        if m:
            current = m.group(1)
        parts = ln.split("\t")
        if len(parts) >= 3 and parts[1] in ("P22", "P25") and "P1039" not in parts[3:]:
            child = current if parts[0] == "LAST" else geni_of.get(parts[0])
            k = kind.get((child, geni_of.get(parts[2])))
            if k:
                parts[3:3] = ["P1039", NON_BIRTH_KINSHIP[(k, parts[1])]]
                ln = "\t".join(parts)
                done += 1
        out.append(ln)
    added = []
    for (child, parent), k in sorted(kind.items()):
        qc, qp = our_items.get(child), our_items.get(parent)
        entity = (live_entities or {}).get(qc) if qc and qp else None
        if not entity or (editable is not None and qc not in editable):
            continue
        for prop in ("P22", "P25"):
            for c in (entity.get("claims") or {}).get(prop, []):
                if ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value", {}).get("id") == qp \
                        and "P1039" not in (c.get("qualifiers") or {}):
                    added.append(f"{qc}\t{prop}\t{qp}\tP1039\t{NON_BIRTH_KINSHIP[(k, prop)]}")
    if done or added:
        print(f"foster/adoptive parents: {done} batch line(s) qualified, {len(added)} live "
              f"statement(s) given P1039")
    return out + added


def gate_label_languages(lines):
    """Drop every `L`/`A` line outside `LABEL_LANGUAGES`, except Emma's own hand labels.

    The gate for the ruling of 2026-09-27 (labels only in en, ja, zh, ko; see the call in
    `main`). It runs on the composed lines AND on the final ones just before the file is written:
    the label-correction pass is added after the first call, and on 2026-09-27 it put
    generation-suffix labels (`d.y.`, `d.e.`) in da/nb/nn/no/sv into the batch past it.
    """
    hand_emma = set()
    hand_path = ROOT / "reports" / "label-applications.tsv"
    if hand_path.exists():
        with open(hand_path, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="	"):
                if (r.get("source") or "").strip() in HAND_LABEL_SOURCES:
                    hand_emma.add((r["qid"].removeprefix("wd:"), (r.get("kind") or "L") + r["lang"]))  # stored wd:Qn (2026-11-29)
    dropped = collections.Counter()
    out = []
    for ln in lines:
        parts = ln.strip().split("	")
        m = re.fullmatch(r"[LA]([a-z]{2,3}(?:-[a-z0-9]+)*)", parts[1]) if len(parts) >= 3 else None
        if m and m.group(1) not in LABEL_LANGUAGES and (parts[0], parts[1]) not in hand_emma:
            dropped[m.group(1)] += 1
            continue
        out.append(ln)
    if dropped:
        print(f"labels outside {sorted(LABEL_LANGUAGES)}: {sum(dropped.values())} dropped "
              f"({', '.join(f'{k} {v}' for k, v in dropped.most_common(8))})")
    return out


#: Every possible creation this run, with why it would be made and what became of it. Written to
#: `out/` (not committed: tens of thousands of rows a run); `split-daily-batch.py --order` counts it
#: against the finished batch into `reports/creation-candidates-summary.tsv`, which the site shows.
CREATION_CANDIDATES_OUT = ROOT / "out" / "wikidata" / "creation-candidates.tsv"


def creation_category(g, ring, why):
    """The kind of creation a candidate is (Emma, 2026-09-27: how the people of a batch divide)."""
    if g in ring:
        return "ring (FamilySearch)" if str(g).startswith("FS") else "ring (Geni)"
    reason = why.get(g) or ""
    for prefix, name in (("child of", "child"), ("spouse of childless", "spouse (no child to add)"),
                         ("parent of", "parent"), ("free parent", "free parent")):
        if reason.startswith(prefix):
            return name
    return "not picked this run"


def write_creation_candidates(candidates, ring, why, carried):
    """`out/wikidata/creation-candidates.tsv`: geni_id, category, held (the reason a picked person
    was held back, if they were). Every uncreated person one relationship from our items, plus the
    ring."""
    held = {g: r for g, _label, r in carried}
    CREATION_CANDIDATES_OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(CREATION_CANDIDATES_OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="	")
        w.writerow(["geni_id", "category", "held"])
        for g in sorted(set(candidates) | set(ring) | set(why)):
            w.writerow([g, creation_category(g, ring, why), (held.get(g) or "")[:120]])
    print(f"wrote {CREATION_CANDIDATES_OUT.relative_to(ROOT)}: "
          f"{len(set(candidates) | set(ring) | set(why)):,} possible creations")


#: ⛔ **WHAT WE APPLIED, AND WHAT BECAME OF IT. Built 2026-09-28 (Emma's queue item on the batches
#: arguing with edits on Wikidata).** One row per label or statement a batch sends to an EXISTING
#: item: `pending` when first sent, `live` once the item is seen holding it, `gone` when it was
#: live and is not any more (`gone_since`, and `replaced_by`: what the slot holds now). Updated
#: every run from the live snapshots the pipeline already downloads; no extra requests. Only a
#: fact seen live counts as ours, so a batch that never ran is never mistaken for a correction,
#: and a `gone` fact is never sent again: somebody took it off.
APPLIED_FACTS = ROOT / "reports" / "applied-facts.csv"
APPLIED_FIELDS = ["qid", "kind", "slot", "value", "first_live", "status", "gone_since",
                  "replaced_by"]


def _fact_of(line):
    """`(qid, kind, slot, value)` for a label or statement line on an existing item, else None."""
    parts = line.rstrip("\n").split("\t")
    if len(parts) < 3 or not re.fullmatch(r"Q\d+", parts[0]):
        return None
    slot, raw = parts[1], parts[2]
    if re.fullmatch(r"L[a-z]{2,3}(?:-[a-z0-9]+)*", slot):
        return parts[0], "label", slot, raw.strip('"')
    if re.fullmatch(r"P\d+", slot):
        value = raw.strip('"')
        if value[:1] in "+-" and "T" in value:
            value = value.split("T")[0]
        return parts[0], "statement", slot, value
    return None


def update_applied_facts(lines, live_labels, live_values, today, path=APPLIED_FACTS):
    """Update `path` from this run's snapshots and batch, and return `lines` without the
    facts that are `gone`. Nothing is marked gone for an item the snapshot does not hold."""
    # Every stored Q carries its namespace (Emma, 2026-11-29, the inochi-no-michikyo rework item): the file holds
    # wd:Qn for the item, and for a statement's value and replaced_by items; a label's value is text and stays as it is.
    def _item(v):
        return v[:1] == "Q" and v[1:].isdigit()

    def _stored(r):
        st = r["kind"] == "statement"
        return {**r, "qid": ("wd:" + r["qid"]) if _item(r["qid"]) else r["qid"],
                "value": ("wd:" + r["value"]) if st and _item(r["value"]) else r["value"],
                "replaced_by": " | ".join(("wd:" + x) if st and _item(x) else x
                                          for x in r["replaced_by"].split(" | ")) if r["replaced_by"] else ""}

    def _bare(r):
        st = r["kind"] == "statement"
        strip = lambda v: v[3:] if v.startswith("wd:Q") else v
        return {**r, "qid": strip(r["qid"]), "value": strip(r["value"]) if st else r["value"],
                "replaced_by": " | ".join(strip(x) if st else x for x in r["replaced_by"].split(" | "))
                if r.get("replaced_by") else ""}

    rows = {}
    if path.exists():
        with open(path, encoding="utf-8", newline="") as fh:
            for r in map(_bare, csv.DictReader(fh)):
                rows[(r["qid"], r["kind"], r["slot"], r["value"])] = r
    seen = {q for q, _p, _v in live_values} | {q for q, _l in live_labels}
    by_slot = collections.defaultdict(list)
    for q, p, v in live_values:
        by_slot[(q, p)].append(v)

    def now_holds(key):
        q, kind, slot, value = key
        if kind == "label":
            return live_labels.get((q, slot[1:])) == value
        return (q, slot, value) in live_values

    def replaced(key):
        q, kind, slot, _value = key
        if kind == "label":
            return live_labels.get((q, slot[1:]), "")
        return " | ".join(sorted(by_slot.get((q, slot), [])))

    for key, r in rows.items():
        if key[0] not in seen:
            continue
        if now_holds(key):
            r["status"], r["gone_since"], r["replaced_by"] = "live", "", ""
            r["first_live"] = r["first_live"] or today
        elif r["status"] == "live":
            r["status"], r["gone_since"], r["replaced_by"] = "gone", today, replaced(key)
    kept, dropped = [], 0
    for line in lines:
        key = _fact_of(line)
        if key and rows.get(key, {}).get("status") == "gone":
            dropped += 1
            continue
        if key and key not in rows:
            rows[key] = {"qid": key[0], "kind": key[1], "slot": key[2], "value": key[3],
                         "first_live": "", "status": "pending", "gone_since": "", "replaced_by": ""}
        kept.append(line)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=APPLIED_FIELDS, lineterminator="\n")
        w.writeheader()
        for key in sorted(rows):
            w.writerow(_stored(rows[key]))
    status = collections.Counter(r["status"] for r in rows.values())
    print(f"applied facts: {len(rows):,} ({', '.join(f'{k} {v:,}' for k, v in sorted(status.items()))})"
          f"; {dropped} line(s) dropped: a fact that was live and was taken off is not re-sent")
    return kept


def hand_corrected_names():
    """`{qid: name}` from `reports/corrected-label-slots.tsv`: the `mul` label a human corrected
    ours to (else the `en` one), where the correction left a value rather than removing it."""
    path = ROOT / "reports" / "corrected-label-slots.tsv"
    out = {}
    if not path.exists():
        return out
    with open(path, encoding="utf-8") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # corrected-label-slots.tsv stores wd:Qn in its first column (2026-11-29)
        for row in csv.DictReader(fh, delimiter="	"):
            value = (row.get("value_now") or "").strip()
            if not value or row["lang"] not in ("mul", "en"):
                continue
            if row["lang"] == "mul" or row["qid"] not in out:
                out[row["qid"]] = value
    return out


def ledger_redirects():
    """`{old_qid: target_qid}` for ledger items Wikidata has merged away, from the redirect
    record `wbgetentities` puts on each entity in the live item shards."""
    out = {}
    for shard in sorted((ROOT / "reports").glob("garborg-live-items-*.json")):
        for qid, entity in json.loads(shard.read_text(encoding="utf-8")).items():
            to = (((entity or {}).get("redirects") or {}).get("to") or "")
            if to and to != qid:
                out[qid] = to
    return out


def removed_fs_ids():
    """The `P2889` values removed on Emma's order, from `FS_ID_REMOVALS`."""
    removed = set()
    if FS_ID_REMOVALS.exists():
        for rl in FS_ID_REMOVALS.read_text(encoding="utf-8").splitlines():
            rp = rl.split("\t")
            if len(rp) == 3 and rp[0].startswith("-Q") and rp[1] == "P2889":
                removed.add(rp[2].strip('"'))
    return removed


def add_fs_id_statements(lines, our_items, live_values):
    """`P2889` *FamilySearch person ID* as a statement wherever we cite it, not only as a reference.

    Asked on Wikidata (GZWDer, `User talk:日巫女`, 2026-09-28): an item we cite FamilySearch on
    should carry its own FamilySearch id as a top-level statement. A person being created gets it
    beside their `P2600`; an existing item a line cites `S2889` on gets it once, unless it already
    holds it. Only the item's OWN id is used, never a relative's (a reference may cite either).
    """
    family_source("", "", "")                       # loads `_FS_IDS`
    qid_to_geni = {q: g for g, q in our_items.items()}
    # ⛔ A value removed on Emma's order (2026-10-01) is never sent again, BY ANY PASS BELOW.
    # Only the backfill checked it, so the cited pass put 55 of the 574 back on 2026-10-02
    # (`G644-GSR` on `Q101247862` among them, batch 1790931548881), and the `P1810` repair pass
    # restated them.
    removed = removed_fs_ids()
    out, added, current_geni, block_has = [], 0, None, False
    cited, stated = set(), {q for q, p, _v in live_values if p == "P2889"}
    for ln in lines:
        parts = ln.split("\t")
        if ln.strip().upper() == "CREATE":
            current_geni, block_has = None, False
        elif parts[0] == "LAST" and len(parts) >= 3 and parts[1] == "P2889":
            block_has = True
        out.append(ln)
        if parts[0] == "LAST" and len(parts) >= 3 and parts[1] == "P2600" and not block_has:
            current_geni = parts[2].strip('"')
            fs = _FS_IDS.get(current_geni)
            if fs:
                out.append(f'LAST\tP2889\t"{fs}"{fs_named_as(fs)}')
                block_has, added = True, added + 1
        if re.fullmatch(r"Q\d+", parts[0]) and "\tS2889\t" in ln:
            cited.add(parts[0])
    for q in sorted(cited - stated, key=lambda x: int(x[1:])):
        fs = _FS_IDS.get(qid_to_geni.get(q, ""))
        if fs and fs not in removed:
            out.append(f"#   {q}: its FamilySearch person ID as a statement, not only a reference")
            out.append(f'{q}\tP2889\t"{fs}"{fs_named_as(fs)}')
            added += 1
    # Backfill: an existing item whose claims we hold (so "no P2889" is known, not guessed) and
    # that has none gets its own id, at most FS_ID_BACKFILL_PER_RUN a run.
    known = {q for q, _p, _v in live_values if re.fullmatch(r"Q\d+", q)}
    backfill = []
    for q in sorted(known - cited - stated, key=lambda x: int(x[1:])):
        fs = _FS_IDS.get(qid_to_geni.get(q, ""))
        if fs and fs not in removed:
            backfill.append((q, fs))
    if backfill:
        out.append(f"#   FamilySearch person ID backfill: {min(len(backfill), FS_ID_BACKFILL_PER_RUN)}"
                   f" of {len(backfill)} existing items with none")
    for q, fs in backfill[:FS_ID_BACKFILL_PER_RUN]:
        out.append(f'{q}\tP2889\t"{fs}"{fs_named_as(fs)}')
        added += 1
    if added:
        print(f"FamilySearch ids: {added} P2889 statement(s) added where we cite FamilySearch")
    # The live `P2889`s with no `P1810`: the statement again WITH the qualifier, which the sender
    # attaches by GUID and QuickStatements adds to the existing statement (as for `P1039`).
    named = fs_named_as_repairs(
        ((q, e) for shard in sorted((ROOT / "reports").glob("garborg-live-items-*.json"))
         for q, e in sorted(json.loads(shard.read_text(encoding="utf-8")).items())),
        set(qid_to_geni), fs_named_as, FS_NAMED_AS_PER_RUN)
    named = [ln for ln in named if not any(f'"{fs}"' in ln for fs in removed)]
    out.extend(named)
    print(f"FamilySearch ids: {len(named)} live P2889 given P1810 (cap {FS_NAMED_AS_PER_RUN})")
    return out


def fs_named_as_repairs(entities, ours, named_as, cap):
    """`Q P2889 "id" P1810 "name"` for live `P2889` statements of our items that carry no
    `P1810` (Emma, 2026-10-01). `named_as(fs)` is the qualifier fragment or `""`."""
    out = []
    for q, entity in entities:
        if q not in ours:
            continue
        for c in ((entity or {}).get("claims") or {}).get("P2889", []):
            if len(out) >= cap:
                return out
            if c.get("rank") == "deprecated" or "P1810" in (c.get("qualifiers") or {}):
                continue
            fs = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
            qual = named_as(fs) if isinstance(fs, str) else ""
            if qual:
                out.append(f'{q}\tP2889\t"{fs}"{qual}')
    return out


def retire_applied_labels(path, live_labels):
    """Drop every LABEL row of `path` whose value Wikidata already holds. Returns how many went.

    ⛔ **A LABEL IS APPLIED UNTIL IT IS LIVE, THEN IT IS JUST DATA. Ruled 2026-09-27** (Emma):
    `label-applications.tsv` and `forced-labels.tsv` rows were never retired -- skipped while the
    live label matched, and SENT AGAIN the moment anybody changed it -- so a hand correction on
    Wikidata was reverted by the next batch, *"a persistently asserted claim ... no matter how much
    I try to correct it, it reverts"*. Now a row is emitted every run until the live label equals
    it, and the run that sees it live removes the row, which the pipeline commits. From then on a
    later hand correction stands. Only a known live value retires a row: a missing one means
    "do not know" and the row stays. Aliases (`A` rows) have no live value to compare and stay.
    """
    if not path.exists() or not live_labels:
        return 0
    text = path.read_text(encoding="utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    head = lines[0].split("\t")
    col = {name: i for i, name in enumerate(head)}
    keep, retired = [lines[0]], 0
    for line in lines[1:]:
        f = line.split("\t")
        if len(f) > max(col.get("qid", 0), col.get("lang", 0), col.get("value", 0)) and (line[:1] == "Q" or line[:4] == "wd:Q"):
            kind = f[col["kind"]].strip().upper() if "kind" in col else "L"
            qid, lang, value = f[col["qid"]].strip().removeprefix("wd:"), f[col["lang"]].strip(), f[col["value"]].strip()  # stored wd:Qn (2026-11-29)
            if kind == "L" and live_labels.get((qid, lang)) == value:
                retired += 1
                continue
        keep.append(line)
    if retired:
        path.write_text(nl.join(keep), encoding="utf-8", newline="")
        print(f"{path.name}: {retired} row(s) retired -- their labels are live on Wikidata")
    return retired


def _forced_labels(live_labels=None, path=None):
    """`reports/forced-labels.tsv` as label lines, for every row the live label does not match.

    See the call site: never capped, never retired by the `done` ledger, gone only once
    Wikidata holds the value.
    """
    path = path or FORCED_LABELS_FILE
    if not path.exists():
        return []
    retire_applied_labels(path, live_labels)
    out = []
    for row in csv.DictReader(path.open(encoding="utf-8"), delimiter="\t"):
        qid, lang, value = row["qid"], row["lang"], row["value"]
        if (live_labels or {}).get((qid, lang)) == value:
            continue
        out.append(f"#   {qid}: force the {lang} label back to {value!r} -- {row.get('note', '')}")
        out.append(f'{qid}\tL{lang}\t"{qs(value)}"')
    return out


#: The hand-dictated label applications. See `_hand_label_applications`.
LABEL_APPLICATIONS_FILE = ROOT / "reports" / "label-applications.tsv"


def hand_label_applications(path=None):
    """Read `reports/label-applications.tsv` -> `[(qid, kind, lang, value, note), ...]`.

    Split out from the emitter so the file can be validated without composing a batch.
    """
    path = path or LABEL_APPLICATIONS_FILE
    rows = []
    if not path.exists():
        return rows
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            qid = (row.get("qid") or "").strip().removeprefix("wd:")  # stored wd:Qn (2026-11-29)
            kind = (row.get("kind") or "").strip().upper()
            lang = (row.get("lang") or "").strip()
            value = (row.get("value") or "").strip()
            if not qid or qid.startswith("#"):
                continue
            # ⛔ **A `D` ROW IS REFUSED, LOUDLY.** `CLAUDE.md` § *NO descriptions and NO edit
            # summaries* is categorical, and the ONE exception is a name item's
            # `Den "patronymic"`, which is minted by `build-garborg-name-items.py` and never by
            # a hand file. This format could carry a `D` and nothing else would stop it, so it
            # is stopped here rather than discovered in a live batch.
            if kind == "D":
                print(f"REFUSING {qid} D{lang}: descriptions are categorically not emitted "
                      f"(CLAUDE.md § NO descriptions and NO edit summaries)")
                continue
            if kind not in ("L", "A"):
                print(f"REFUSING {qid}: kind must be L or A, not {kind!r}")
                continue
            if not re.fullmatch(r"Q[1-9][0-9]*", qid):
                print(f"REFUSING {qid!r}: not a QID")
                continue
            if not re.fullmatch(r"[a-z]{2,3}(-[a-z0-9]+)*", lang):
                print(f"REFUSING {qid} {kind}{lang!r}: not a language code")
                continue
            if not value:
                print(f"REFUSING {qid} {kind}{lang}: empty value")
                continue
            if '"' in value:
                # QuickStatements V1 cannot escape a double quote inside a string, and `qs()`
                # would silently strip it -- which would emit a DIFFERENT name from the one
                # that was written. Refusing is the only honest option.
                print(f"REFUSING {qid} {kind}{lang}: the value contains a double quote, which "
                      f"QuickStatements V1 cannot carry")
                continue
            rows.append((qid, kind, lang, value, (row.get("note") or "").strip()))
    return rows


def _hand_label_applications(live_labels=None, path=None):
    """The labels and aliases DICTATED BY HAND, straight into the batch. Verbatim, never derived.

    **The first four, given 2026-09-08:**

        Q140568870|Lzh|"李命玥"
        Q140568870|Lja|"エマ・レオンハート"
        Q140568870|Aja|"閻魔獅心"
        Q140568870|Lko|"엠마 레온하트"

    They are the first of many labels to be applied over time through the label-correction
    system, wired into the QuickStatements generation.

    **The channel did not exist, and the file that sounds like it is a different thing.**
    `reports/label-corrections.tsv` is keyed on the **Geni id**, carries **one Latin label**, and
    is consumed by `derive-labels.py` at DERIVATION -- it corrects what our tree thinks a person
    is called, and reaches Wikidata only by whatever the ordinary emitters then make of it. It
    cannot express *this QID, this language, this exact string*, and it cannot express an alias
    at all. `_label_corrections` next to this is every ground we DERIVE -- an abbreviation we
    expanded, the birth-name flip, a description marker, a generation suffix -- and each is
    computed from our own data by construction. Neither is a channel for a hand-supplied value.

    **So this is that channel, and its whole content is that it does not think.** No
    transliteration, no consensus vote, no `label_in`, no title rule. The value written by hand is
    the value emitted. `CLAUDE.md` § *WIKIDATA'S LABEL BEATS OURS* protects an item somebody else
    labelled from OUR derived proposal; a hand-typed string is not that -- it comes from the
    editor running the batch.

    **Idempotence has two halves and they are different.**

    * A **label** REPLACES, so an `L` row whose live value already matches is skipped outright,
      read from `reports/garborg-live-labels.tsv` -- refreshed every run by
      `refresh-live-values.py`.
    * An **alias** ADDS, and `refresh-live-values.py` does not capture aliases at all, so there
      is nothing to compare against. It is emitted, and `_cap_label_edits`'s `done` ledger --
      `reports/label-edits-emitted.tsv`, keyed on `(qid, slot, value)` -- is what stops it
      repeating. Re-adding an alias Wikidata already holds is a no-op anyway.

    **It queues like any other label edit.** Ruled 2026-09-08: these are like regular label
    applications but a stronger level of them — not taking priority, going out like anything
    else. The first version put these QIDs in `_cap_label_edits(priority=...)`; that is not
    what stronger means. **Stronger is that it WINS ITS SLOT** — `_without_hand_covered` drops
    the derived edit for a slot set by hand — and when it goes out is the cap's business.
    """
    retire_applied_labels(path or LABEL_APPLICATIONS_FILE, live_labels)
    rows = hand_label_applications(path)
    if not rows:
        return []
    live = live_labels or {}
    out, skipped = [], 0
    for qid, kind, lang, value, note in rows:
        # `live_labels()` is keyed on the `(qid, lang)` PAIR, not nested. A missing key means
        # "do not know" rather than "the item has nothing" — its own docstring says so — which
        # is the right way round here: not knowing emits the line, and a repeat is a no-op.
        if kind == "L" and live.get((qid, lang), "") == value:
            skipped += 1
            continue
        what = "label" if kind == "L" else "alias"
        out.append(f"#   {qid}: {lang} {what}, hand-supplied -- reports/label-applications.tsv"
                   + (f" ({note})" if note else ""))
        out.append(f'{qid}\t{kind}{lang}\t"{value}"')
    if skipped:
        print(f"hand label applications: {skipped} already live, {len(out) // 2} to emit")
    return out


def _hand_covered_slots(hand_lines):
    """`{(qid, slot)}` the hand file sets a LABEL for. Aliases are not covered; they add."""
    out = set()
    for ln in hand_lines:
        if ln.startswith("Q") and "\t" in ln:
            qid, slot = ln.split("\t")[0], ln.split("\t")[1]
            if slot.startswith("L"):
                out.add((qid, slot))
    return out


def _without_hand_covered(derived, covered):
    """Drop a DERIVED label edit that a hand application already sets for the same slot.

    ⛔ **WITHOUT THIS, THE HAND VALUE LOSES AND THE BATCH LOOKS FINE.** A hand row is typically
    correcting a value the RULE wrote earlier -- that is the usual reason to write one at all --
    so the derived emitters go on proposing their own version of the same slot. Both
    the hand line and a derived one for the same slot would be emitted, `_cap_label_edits` sorts
    within a person by `(language_rank, rank, order)` — so they land adjacent, in that order —
    and a label REPLACES. The LAST one wins, which would be the derived one, and the file would
    read as though the hand correction had been applied.

    A comment belongs to the edit below it, which is how the batch is written, so a dropped edit
    takes its comments with it — the same shape as the exclusion filter at the foot of `main`.
    """
    if not covered:
        return derived
    kept, pending = [], []
    for ln in derived:
        if not ln.strip() or ln.lstrip().startswith("#"):
            pending.append(ln)
            continue
        if ln.startswith("Q") and "\t" in ln:
            qid, slot = ln.split("\t")[0], ln.split("\t")[1]
            if (qid, slot) in covered:
                pending = []          # the edit is dropped, and its comments with it
                continue
        kept.extend(pending)
        kept.append(ln)
        pending = []
    kept.extend(pending)
    return kept


#: The proposals file, read for its piped rows. See `_piped_label_fixes`.
PIPE_PROPOSALS_FILE = ROOT / "reports" / "title-label-proposals.tsv"


def piped_label_rows(path=None):
    """The rows of `title-label-proposals.tsv` whose live label carries a `|` and is resolved.

    Split out from the emitter so the file can be read without composing a batch.
    """
    path = path or PIPE_PROPOSALS_FILE
    if not path.exists():
        return []
    out = []
    with path.open(encoding="utf-8", newline="") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # the title-label tables store wd:Qn in their first column (2026-11-29)
        for row in csv.DictReader(fh, delimiter="\t"):
            live = row.get("live_mul") or row.get("live_en") or ""
            if "|" not in live or row.get("hold") or not row.get("proposed_label"):
                continue
            out.append(row)
    return out


def _piped_label_fixes(live_labels=None, path=None):
    """`Lmul`/`L<lang>`/`Len`/`Amul` for every imported label carrying Genealogics' `|`.

    **Genealogics separates two spellings of one name with a pipe**, and GZWDer's semi-automatic
    import of January 2022 carried the separator into the label; Kristbaumbot then copied `en`
    into `mul` in June 2025. `name modelling.txt` § *A PIPE IN AN IMPORTED LABEL* ruled all three
    shapes on 2026-09-09 — 1,372 rows of two given names over one surname, 136 of a pipe inside
    one name, and 132 bracketed variant groups whose fourteen situations were each ruled
    separately. `scripts/pipelabels.py` is the reader and
    `scripts/apply-pipe-labels.py` writes its output into `proposed_label`, `proposed_en` and
    `proposed_aliases`.

    ⛔ **THIS IS THE STEP THAT WAS MISSING, and it is why the ruling had not reached Wikidata.**
    The reader was written and tested and called by nothing; the proposals file was computed and
    read by nothing that emits. `CLAUDE.md` § *Code that is WRITTEN but never CALLED is not
    done*.

    **Every language carrying the string is corrected, measured rather than assumed** — the
    `langs_carrying_live` column — for the reason § *`NN` is PRESERVED in `mul`* records:
    emitting on one language while another holds the same value leaves the defect live. `mul` is
    added to that set when the item has none, because the ruled output is an `Lmul` and an item
    with no `mul` is not one whose label is being overwritten. § *Wikidata's label beats ours*
    is not in play either way: the only labels touched are ones that still hold the pipe.

    ⛔ **SO `Len` GOES OUT EVEN WHERE IT EQUALS `mul`, AND THAT CONTRADICTS `pipelabels.
    statements`** — which renders `Len` on 36 rows only, *"everywhere else English inherits
    `mul` and writing it again would be a second copy that can drift."* That reasoning holds for
    an item with **no** `en` label. It does not hold here: `langs_carrying_live` says English
    holds the piped string on 1,623 of these items, a language-specific label beats `mul`, and
    an `Lmul` alone would leave `Mary|Maria Butler` sitting in `en` while `mul` read
    `Mary Butler`. `statements()` renders a `Reading` in isolation and cannot see which languages
    carry the defect; this can, so it decides. `build-pipe-label-batch.py` — written for this
    same population the day the pipe was first ruled — emits every carrying language too.

    **Where the comma tail makes English differ, `Len` takes the tail** — situation A, 36 rows.
    `Isabel Fraunceys (Francis|Frauncis), Heiress of Giffords Hall` gives
    `Lmul Isabel Fraunceys` and `Len Isabel Fraunceys, Heiress of Giffords Hall`.

    **The alias is `Amul` and never `Aen`** — § *The MARRIED name is the real name*: a variant
    spelling is not an English fact, it is another way the same person's name is written.

    **It queues like any other label edit**, under `LABEL_EDIT_CAP` — ruled 2026-09-09. No
    special batch and no queue-jumping: roughly 28 runs alongside everything else. The cap is not
    suspended for a backlog. Measured 2026-09-10: **1,628 items, 5,802 edits** — the whole 1,640
    less `Q99707312` and the 11 rows held for an unruled lowercase rank word — which is 27 runs
    at 60 people, and that is where the queue item's *"roughly 28 runs"* comes from.
    """
    live = live_labels or {}
    out, skipped = [], 0
    for row in sorted(piped_label_rows(path),
                      key=lambda r: (int(r["qid"][1:]) if r["qid"][1:].isdigit() else 0,
                                     r["qid"])):
        qid = row["qid"]
        label = row["proposed_label"]
        english = row.get("proposed_en") or ""
        aliases = [a for a in (a.strip() for a in row["proposed_aliases"].split(" | ")) if a]
        langs = set(row["langs_carrying_live"].split())
        if not row.get("live_mul"):
            langs.add("mul")
        edits = []
        for lang in sorted(langs):
            value = english if (lang == "en" and english) else label
            # A missing key means "do not know" rather than "the item has nothing" -- see
            # `read_live_labels`. Not knowing emits the line, and a repeat is a no-op.
            if live.get((qid, lang), object()) == value:
                skipped += 1
                continue
            edits.append((f"L{lang}", value))
        edits.extend(("Amul", alias) for alias in aliases)
        if not edits:
            continue
        source = row.get("live_mul") or row.get("live_en") or ""
        out.append(f"#   {qid}: {source} -> {label}"
                   + (f"   + {' | '.join(aliases)}" if aliases else ""))
        for slot, value in edits:
            out.append(f'{qid}\t{slot}\t"{value}"')
    if out:
        print(f"piped labels: {len([ln for ln in out if ln[:1] == 'Q'])} edit(s) over "
              f"{len([ln for ln in out if ln[:1] == '#'])} item(s)"
              + (f"; {skipped} already live" if skipped else ""))
    return out



#: The 118 unnamed items that kept their `P2889` on 2026-10-01, against the FamilySearch names
#: (`reports/p2889-unnamed-fs-names.tsv`, columns qid, wikidata_label, fs_id, familysearch_name,
#: item_sex, fs_sex, class), and the renders the raw `NAME` is read from.
UNNAMED_FS_NAMES = ROOT / "reports" / "p2889-unnamed-fs-names.tsv"
#: A FamilySearch record whose given-name slot holds the relationship (`Mother /Anders/`,
#: `P3VD-VBF`) or the Norwegian article (`Ei /Ormsdatter Byre/`, `L2NR-LZV`: *a daughter of
#: Orm*, an unnamed woman) instead of a name, 2026-10-02. Named by what was seen, not generalised.
RELATION_WORDS_AS_GIVEN = frozenset({"mother", "father", "wife", "husband", "widow", "daughter",
                                     "son", "mrs", "mr", "miss", "mor", "far", "hustru", "enke",
                                     "ei", "en", "ein"})


def _patronymic_root(label):
    """The root of the first patronymic token of a label (`Jonsdatter` -> `jon`), or `""`."""
    from namemodel import SCANDINAVIAN_PATRONYMIC
    for token, usage, _o in classify(label or ""):
        if usage == "patronymic":
            m = SCANDINAVIAN_PATRONYMIC.match(token)
            return (token[:m.start(1)] if m else token).casefold().rstrip("s")
    return ""
FS_RENDERS = ROOT / "exports" / "familysearch"


def _unnamed_take_familysearch_names(live_labels, table, path=None, renders=None,
                                     relatives=None):
    """`Amul`/`Lmul`/`Len`/`Lja`/`Lzh`/`Lko` for our unnamed items whose FamilySearch record
    names them. **Ruled 2026-10-01 (Emma):** the 118 unnamed or `NN` items keep their `P2889`,
    and *the FamilySearch person's name becomes the item's name*: it replaces the Latin labels,
    and the CJK labels are re-read from it. Through the pipeline, not a hand batch.

    **The name goes through the same choke point as a Geni name.** The raw `1 NAME` of the
    FamilySearch record (`exports/familysearch/`, the first untyped form) is read by
    `labels.labels_for`, so markers (`Ukendt //`), titles and the surname slashes are handled
    the way every creation's are. Four refusals, each measured on the 118 (2026-10-02):
    a record whose given-name slot holds no given name (`Bjørnsdatter /Tau/`,
    ` /Olsdatter Skjelbrei/`, `på /Kartevoll/`: a patronymic, a farm or a preposition is not a
    name to put on a person); a record whose sex differs from the item's; a name that is a
    RELATIVE's in our tree (`NN (Frille)`, wife of Knut Algotsson, has `Knut /Algotsson/` as
    her FamilySearch name: the husband written in the wife's record, the same shape as Geni's
    *a name field that names a relative is not a name*); and an item whose live labels are not
    held (unknown is not empty). The outgoing `mul` is kept as an `Amul` so the surname form
    the item was found under stays searchable.

    `mul`/`en` only: `LABEL_LANGUAGES` drops anything else, and the relational labels in other
    languages stay by the 2026-10-01 ruling. `ja` is re-read only where the live `ja` is empty
    or katakana (never over kanji); `zh`/`ko` follow it. Capped with every other label edit by
    `LABEL_EDIT_CAP`.
    """
    from labels import labels_for, leads_with_a_marker, UNNAMED_MARKER
    path = UNNAMED_FS_NAMES if path is None else path
    renders = FS_RENDERS if renders is None else renders
    if not path.exists() or not live_labels:
        return []
    rows = [r for r in csv.DictReader((ln[3:] if ln.startswith("wd:Q") else ln for ln in path.open(encoding="utf-8", newline="")), delimiter="\t")
            if (r.get("qid") or "").startswith("Q") and r.get("fs_id")]  # stored wd:Qn (2026-11-29)
    if not rows:
        return []
    want_fs = {r["fs_id"] for r in rows}
    raw_name = {}
    for ged in sorted(Path(renders).glob("*.ged")) if Path(renders).is_dir() else []:
        text = ged.read_text(encoding="utf-8")
        for m in re.finditer(r"^0 @[^@]+@ INDI\n((?:(?!^0 ).*\n)*)", text, re.M):
            body = m.group(1)
            fs = re.search(r"^1 _FSFTID (\S+)", body, re.M)
            if not fs or fs.group(1) not in want_fs or fs.group(1) in raw_name:
                continue
            # The first untyped NAME: a `2 TYPE married`/`aka` form is not the person's name.
            for nm in re.finditer(r"^1 NAME (.*)\n((?:2 .*\n)*)", body, re.M):
                if "2 TYPE" not in nm.group(2):
                    raw_name[fs.group(1)] = nm.group(1).strip()
                    break
    if relatives is None:
        relatives = _geni_relative_names({r["qid"] for r in rows})
    out, why = [], collections.Counter()
    for r in sorted(rows, key=lambda r: int(r["qid"][1:])):
        qid, fs = r["qid"], r["fs_id"]
        raw = raw_name.get(fs, "")
        if not raw:
            why["no NAME in the renders"] += 1
            continue
        if (qid, "mul") not in live_labels and (qid, "en") not in live_labels:
            why["live labels not held"] += 1
            continue
        givn, _, rest = raw.partition("/")
        surn = rest.rstrip("/").strip()
        if not any(u == "given" for _t, u, _o in classify_fields(givn.strip(), surn)):
            why["no given name in the record"] += 1
            continue
        if r.get("item_sex") and r.get("fs_sex") and r["item_sex"] != r["fs_sex"]:
            why["sex differs"] += 1
            continue
        from namemodel import drop_label_title
        new = qs(drop_label_title(labels_for(raw).get("mul", "").strip()))
        if not new or new == UNNAMED_MARKER or leads_with_a_marker(new):
            why["the name is a marker"] += 1
            continue
        if len(new.split()) == 1:
            why["a bare given name is not a label"] += 1
            continue
        first = new.split()[0].casefold()
        if any(first and rel.split() and rel.split()[0].casefold() == first
               for rel in relatives.get(qid, ())):
            why["a relative's name in the record"] += 1
            continue
        old_mul = (live_labels.get((qid, "mul")) or "").strip()
        if old_mul and old_mul != UNNAMED_MARKER and not leads_with_a_marker(old_mul):
            # `p2889-name-comparison.tsv` called a first name it could not compare "unknown",
            # which swept in named people (`Abel of Denmark`, `Bjaðǫk`); only an item still
            # labelled with the marker is unnamed.
            why["the item is named"] += 1
            continue
        if givn.strip().split()[0].casefold() in RELATION_WORDS_AS_GIVEN:
            why["a relationship word where the given name should be"] += 1
            continue
        if old_mul == new:
            why["already live"] += 1
            continue
        old_root, new_root = _patronymic_root(old_mul), _patronymic_root(new)
        if old_root and new_root and old_root != new_root:
            # `NN Jonsdatter Stillufseike` against `Magla Oddsdatter Fevoll`: the item already
            # knows the father's name, and the record names another man's daughter.
            why["the patronymic disagrees with the item's"] += 1
            continue
        out.append(f"#   {qid}: unnamed ({old_mul or live_labels.get((qid, 'en')) or '-'}); "
                   f"FamilySearch {fs} names them {new!r} (Emma, 2026-10-01)")
        if old_mul:
            out.append(f'{qid}\tAmul\t"{qs(old_mul)}"')
        out.append(f'{qid}\tLmul\t"{new}"')
        out.append(f'{qid}\tLen\t"{new}"')
        ja, zh, ko = label_in(new, table)
        live_ja = (live_labels.get((qid, "ja")) or "").strip()
        if ja and (not live_ja or _is_katakana(live_ja)):
            for code, value in (("ja", ja), ("zh", zh), ("ko", ko)):
                if value and (live_labels.get((qid, code)) or "").strip() != value:
                    out.append(f'{qid}\tL{code}\t"{qs(value)}"')
    if out or why:
        print(f"unnamed items named from FamilySearch: {sum(1 for l in out if l.startswith('#'))} "
              f"of {len(rows)}; refused: " + ", ".join(f"{n} {k}" for k, n in why.most_common()))
    return out


def _geni_relative_names(qids):
    """`{qid: [labels of the Geni person's spouses and parents]}`, from the derived CSVs."""
    geni_of = {}
    ledger = ROOT / "reports" / "garborg-qids.tsv"
    if ledger.exists():
        for row in csv.DictReader((ln.replace("\twd:Q", "\tQ") for ln in ledger.open(encoding="utf-8")), delimiter="\t"):  # garborg-qids.tsv stores wd:Qn in its qid column (2026-11-29)
            if row.get("qid") in qids and row.get("geni_id"):
                geni_of.setdefault(row["geni_id"], row["qid"])
    fam = ROOT / "reports" / "derived-family.csv"
    rel_ids = {}
    if geni_of and fam.exists():
        csv.field_size_limit(10 ** 8)
        with open(fam, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row["geni_id"] in geni_of:
                    ids = [x.strip() for col in ("spouses", "fathers", "mothers")
                           for x in (row.get(col) or "").split("|") if x.strip()]
                    rel_ids[geni_of[row["geni_id"]]] = ids
    need = {x for ids in rel_ids.values() for x in ids}
    names = {}
    lab = ROOT / "reports" / "derived-labels.csv"
    if need and lab.exists():
        with open(lab, encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row["geni_id"] in need:
                    names[row["geni_id"]] = row["label_en"] or row["label_mul"]
    return {q: [names[x] for x in ids if names.get(x)] for q, ids in rel_ids.items()}


def _our_relational_phrase(label, lang):
    """Is `label` a relation phrase in the exact shape OUR emitter writes -- `mother of X`,
    `mor til X`, `Mutter von X` -- built from `WORDS`, the table `describe_all` uses?

    `labels.is_description` is narrow on purpose and misses `far til`, `mor til`,
    `Mutter von`, `dochter van`. Reading our own vocabulary instead recognises precisely what
    we wrote and nothing somebody else did, which is the only kind of label this block may
    correct -- § *WIKIDATA'S LABEL BEATS OURS*.
    """
    words = WORDS.get(lang)
    if not words or not label:
        return False
    of = words.get("of")
    preps = set(of.values()) if isinstance(of, dict) else {of}
    low = label.casefold()
    for group, forms in words.items():
        if group == "of" or not isinstance(forms, dict):
            continue
        for w in forms.values():
            for p in preps:
                if w and p and low.startswith(f"{str(w).casefold()} {str(p).casefold()} "):
                    return True
    return False


#: The CJK relation words `describe_all` writes, with the genitive each language joins them by.
#: **Korean too**, ruled 2026-09-01: CJK includes Korean. Without it the NN/relationship people
#: were the one population still leaving Wikidata with two CJK labels out of three. Korean takes
#: the genitive 의 and the relationship word after it, the same shape as の and 之.
CJK_RELATION = {
    "ja": ({"child_of": {"M": "息子", "F": "娘", "": "子"},
            "parent_of": {"M": "父", "F": "母", "": "親"},
            "spouse_of": {"M": "夫", "F": "妻", "": "配偶者"},
            "sibling_of": {"M": "兄弟", "F": "姉妹", "": "きょうだい"}}, "の"),
    "zh": ({"child_of": {"M": "子", "F": "女", "": "子女"},
            "parent_of": {"M": "父", "F": "母", "": "父母"},
            "spouse_of": {"M": "夫", "F": "妻", "": "配偶"},
            "sibling_of": {"M": "兄弟", "F": "姐妹", "": "同胞"}}, "之"),
    "ko": ({"child_of": {"M": "아들", "F": "딸", "": "자녀"},
            "parent_of": {"M": "아버지", "F": "어머니", "": "부모"},
            "spouse_of": {"M": "남편", "F": "아내", "": "배우자"},
            "sibling_of": {"M": "형제", "F": "자매", "": "형제자매"}}, "의 "),
}

#: Katakana, which is what our transliteration writes a European name in.
_KATAKANA = re.compile("[゠-ヿ]")

#: `NN` read as a name by the transliterator: `ン・ペーデシュダッテル・フォス`, `恩·阿拉努斯`, `느느 롬멜`
#: (live on our items, 2026-10-03). `恩德雷` (Endre) is a real name, so the separator is required.
_NN_TRANSLITERATED = re.compile("^(?:ン・|恩·|恩・|느느 )")


def _our_cjk_relational_phrase(label, lang):
    """Is `label` exactly a CJK relation phrase `describe_all` writes, with no name yet?

    `<name>の父`, `<name>之父`, `<name>의 아버지` -- the phrase ENDS on the relation word, so a
    label that already carries the given name after it (`マリンの父アンドレアス`) is not matched and
    the correction cannot fire twice. ⛔ **A `ja` label counts only if its name part holds
    katakana**: a kanji `ja` is the Sinosphere signal, and writing over it flips the person into
    the Latin pipeline (`CLAUDE.md` § *THE KANJI SIGNAL*).
    """
    words, joiner = CJK_RELATION.get(lang, (None, None))
    if not words or not label:
        return False
    for forms in words.values():
        for w in forms.values():
            if label.endswith(joiner + w):
                name = label[:-len(joiner + w)]
                return bool(name) and (lang != "ja" or bool(_KATAKANA.search(name)))
    return False


def _label_corrections(our_items, labels, table, state, fields=None,
                       generation=None, live_labels=None):
    """`Lmul`/`Len`/`Lja`/`Lzh` for existing items whose label is still the BIRTH name.

    **Ruled 2026-08-29:** the generated QuickStatements need a block carrying all of these
    corrections onto the existing items.

    `derive-labels.py` flipped 251,707 labels to the married form on 2026-08-29. Every item
    created before that carries the birth name in `mul` and `en` -- and, because `ja`/`zh`
    are transliterated from `label_mul`, in Japanese and Chinese too — so the CJK names were
    going out in the birth-name form as well.

    **The live label comes from `reports/garborg-qids.tsv`**, whose `label` column is written
    by the contributions refresh at the top of every run, so it is what Wikidata says today.
    `state` was the obvious-looking source and is the wrong one: it records which *languages*
    an item has, not what they say.

    **Only where it actually differs**, so the block empties itself as it is run rather than
    repeating unconditionally the way the clan block did. A label REPLACES, so the outgoing
    value goes out as an `Amul` on the line above -- § *The MARRIED name is the real name*,
    *"first amul added if applicable"* -- which is what stops a hand correction being
    silently overwritten.
    """
    theirs = {}
    dl = ROOT / "reports" / "derived-labels.csv"
    if dl.exists():
        csv.field_size_limit(10 ** 8)
        want_ids = set(our_items)
        for row in csv.DictReader(dl.open(encoding="utf-8")):
            if row["geni_id"] in want_ids:
                # **Wikidata's OWN label for this person, from the bulk store.** Non-empty
                # means somebody outside this project labelled the item, which is what
                # § *WIKIDATA'S LABEL BEATS OURS* protects. The generation-suffix ground
                # below is the only one that could reach such an item, so it is the only one
                # that has to check.
                theirs[row["geni_id"]] = (
                    (row.get("wikidata_en") or "").strip(),
                    (row.get("wikidata_mul") or "").strip())

    live = {}
    ledger = ROOT / "reports" / "garborg-qids.tsv"
    if ledger.exists():
        for row in csv.DictReader((ln.replace("\twd:Q", "\tQ") for ln in ledger.open(encoding="utf-8")), delimiter="	"):  # garborg-qids.tsv stores wd:Qn in its qid column (2026-11-29)
            lab = (row.get("label") or "").strip()
            if row.get("qid") and lab:
                live[row["qid"]] = lab

    from labels import UNNAMED_MARKER
    codes_of = {}
    for (_q, _code) in (live_labels or {}):
        codes_of.setdefault(_q, []).append(_code)

    out = []
    for geni_id, qid in sorted(our_items.items(), key=lambda kv: kv[1]):
        # ⛔ **A RELATIONAL LABEL WE WROTE, ON A PERSON WHOSE GIVEN NAME IS KNOWN.** Ruled
        # 2026-09-21 as the biggest defect of the campaign, and the queue item's owed half:
        # *"fix what already went out"*. `describe_all` now leads with the given name at
        # creation; this puts it on the items created before that -- `wife of Matts Nilsson`
        # becomes `Mariet, wife of Matts Nilsson`. Only a phrase in OUR vocabulary is touched,
        # and only Latin-script languages: a CJK apposition needs the name rendered natively
        # and in the other order, which `lead_with_given_name` cannot do from a Latin name.
        # No `Amul` for the outgoing value: a relation phrase is not a name to search by.
        _own = own_given_name((fields or {}).get(geni_id))
        if _own:
            for _code in sorted(codes_of.get(qid, ())):
                if _code in ("ja", "zh", "ko", "mul"):
                    continue
                _have = live_labels[(qid, _code)]
                if _our_relational_phrase(_have, _code):
                    _new = qs(lead_with_given_name(_own, _have, _code))
                    out.append(f"#   {qid}: {_code} label {_have!r} is only a relation; "
                               f"the given name is {_own!r}")
                    out.append(f'{qid}\tL{_code}\t"{_new}"')
            # The CJK half, owed since 2026-09-21: the given name rendered natively and placed
            # LAST (`マリンの父アンドレアス`). `ja` decides whether the item is ours to touch at
            # all, and a name that will not transliterate leaves all three alone -- the same
            # rule `describe_all` applies at creation (§ *Partial is worse than absent*).
            _live = live_labels or {}
            if _our_cjk_relational_phrase(_live.get((qid, "ja")), "ja"):
                _own_cjk = dict(zip(("ja", "zh", "ko"), label_in(_own, table)))
                if _own_cjk["ja"] and _own_cjk["zh"]:
                    for _code in ("ja", "zh", "ko"):
                        _have = _live.get((qid, _code))
                        if _own_cjk[_code] and _our_cjk_relational_phrase(_have, _code):
                            out.append(f"#   {qid}: {_code} label {_have!r} is only a "
                                       f"relation; the given name is {_own!r}")
                            out.append(f'{qid}\tL{_code}\t"'
                                       f'{qs(lead_with_given_name(_own_cjk[_code], _have, _code))}"')
            # And `mul` is `Given NN` when the given name is known and no surname is -- the
            # other test the ruling named. Only a `mul` that is EXACTLY the marker: `NN Stromer`
            # carries a surname and is a different question.
            _surn = " ".join(((fields or {}).get(geni_id) or {}).get("surn", "").split())
            if (live_labels.get((qid, "mul")) == UNNAMED_MARKER
                    and (not _surn or _surn.casefold().strip(".") in ("nn", "n.n"))):
                out.append(f"#   {qid}: mul is the bare marker; the given name is {_own!r}")
                out.append(f'{qid}\tLmul\t"{qs(_own)} {UNNAMED_MARKER}"')
        # The languages that write `d.y.`/`d.e.`/`d.ä.` get their own label on our existing
        # items too, queued 2026-09-24 -- only where nobody else labelled the item, and only
        # where the live label in that language is not already it.
        _gen_key = (generation or {}).get(geni_id, "")
        if _gen_key and not any(theirs.get(geni_id, ("", ""))):
            for _code, _native in native_generation_labels(
                    labels.get(geni_id, ""), _gen_key).items():
                _native = qs(_native)
                # Additive only: a language that already holds a label keeps it.
                if not (live_labels or {}).get((qid, _code)):
                    out.append(f"#   {qid}: set the {_code} label to {_native!r}, the "
                               f"generation suffix as {_code} writes it")
                    out.append(f'{qid}\tL{_code}\t"{_native}"')
        # **The label we want is the EXPANDED one.** Ruled 2026-08-27: abbreviations like
        # `-dtr` are fixed, because a Wikidata `mul` label is supposed to carry the full form.
        # That is part of the compliance work. `expand_abbreviations` ran only on the
        # creation path, so an item created before the census covered its form keeps the
        # abbreviation forever and nothing here ever noticed.
        want = qs(expand_abbreviations(labels.get(geni_id, ""), geni_id))
        have = live.get(qid, "")
        if not want or not have or have == want:
            continue
        # ⛔ **A CORRECTION NEVER PUTS A NON-LATIN NAME OVER A LATIN LABEL.** Error report 2026-10-03,
        # `Q141610242`: `labels` falls back to the Hebrew record when Geni has no Latin label, and the
        # married-name branch below replaced `Abigail Ogla Katzenellenbogen` with
        # `אביגיל אוגלה לבית יפה?` in `mul` AND `en`.
        if is_latin_text(have) and not is_latin_text(want):
            continue
        # **An abbreviation expansion is its own ground for a correction**, alongside the
        # birth-name case below. It cannot rewrite anything else: the test is that the live
        # label expands to exactly what we want, so the only difference between the two IS the
        # abbreviation. `Q141271379` was fixed by hand on 2026-09-04, correcting an
        # abbreviation of `Ormsdatter`, and an item already fixed simply matches `want` and is
        # skipped by the line above.
        if expand_abbreviations(have, geni_id) == want:
            out.append(f"#   {qid}: holds the abbreviated {have!r}; the full form is {want!r}")
            out.append(f"#   {qid}: keep the outgoing label as an alias before it is replaced")
            out.append(f'{qid}\tAmul\t"{have}"')
            out.append(f"#   {qid}: set the mul label to {want!r}")
            out.append(f'{qid}\tLmul\t"{want}"')
            out.append(f"#   {qid}: set the en label to {want!r}")
            out.append(f'{qid}\tLen\t"{want}"')
            ja, zh, ko = label_in(want, table)
            if ja:
                for code, value in (("ja", ja), ("zh", zh), ("ko", ko)):
                    # ADDITIVE ONLY -- see the note on the birth-name branch below.
                    if (live_labels or {}).get((qid, code)):
                        continue
                    out.append(f"#   {qid}: set the {code} label")
                    out.append(f'{qid}\tL{code}\t"{value}"')
            continue
        # **A MISSING GENERATION SUFFIX is its own ground.** Raised 2026-09-07 over
        # `Q141242551` and `Q141219063`, both labelled *Lars Osmundsen Nese*: two clearly
        # different people, with the `I`/`II`/`Sr`/`Jr`/`d.y.` suffixing not done properly on
        # either. The younger carries `NSFX` = `d. y.` on a name record that is not the one
        # his label was built from, so it fell between them -- and this block had no ground for
        # it, though `CLAUDE.md` § *WIKIDATA'S LABEL BEATS OURS* has listed "a generation
        # suffix" among the narrow exceptions all along.
        #
        # **The test is that the live label PLUS this person's own suffix is exactly what we
        # want**, so the only difference between the two is the suffix and nothing else can be
        # rewritten -- the same shape as the abbreviation ground above.
        #
        # `mul` takes the numeral and `en` the abbreviation, per § *A GENERATION SUFFIX GOES
        # LAST*, so the two languages get different strings here where the other grounds emit
        # one. The CJK labels follow the `mul` form.
        # **⛔ AND IT MUST NOT REACH AN ITEM SOMEBODY ELSE LABELLED.** Measured before this
        # shipped: **240 items** hold a Wikidata label that is exactly ours minus the suffix --
        # `Q6230601` *Marcus Wallenberg*, `Q47102` *Joseph Smith*, `Q768342` *Augustine
        # Washington* -- and without a gate this ground would have rewritten every one of them
        # to `… Jr.`. § *WIKIDATA'S LABEL BEATS OURS*: the exceptions are corrections of OUR
        # OWN earlier writes, and those are not ours.
        #
        # The other two grounds are gated by construction -- the abbreviation one tests that
        # the live label expands to ours, the birth-name one that it is a birth form we
        # flipped -- and this one had nothing, because a suffix Geni records says nothing about
        # who wrote the label. `wikidata_en`/`wikidata_mul` from the bulk store is the evidence
        # available: non-empty means the item was labelled independently of us.
        _key = (generation or {}).get(geni_id, "")
        _their_en, _their_mul = theirs.get(geni_id, ("", ""))
        _want_mul = normalise_generation_suffix(have, "mul", _key)
        _want_en = normalise_generation_suffix(have, "en", _key)
        if (_key and want in (_want_mul, _want_en) and _want_mul != have
                and not _their_en and not _their_mul):
            out.append(f"#   {qid}: holds {have!r}; Geni records the suffix {_key!r}")
            out.append(f"#   {qid}: keep the outgoing label as an alias before it is replaced")
            out.append(f'{qid}\tAmul\t"{have}"')
            out.append(f"#   {qid}: set the mul label to {_want_mul!r}")
            out.append(f'{qid}\tLmul\t"{_want_mul}"')
            out.append(f"#   {qid}: set the en label to {_want_en!r}")
            out.append(f'{qid}\tLen\t"{_want_en}"')
            ja, zh, ko = label_in(_want_mul, table)
            if ja:
                for code, value in (("ja", ja), ("zh", zh), ("ko", ko)):
                    out.append(f"#   {qid}: set the {code} label")
                    out.append(f'{qid}\tL{code}\t"{value}"')
            continue
        # ⛔ **THE BIRTH-NAME GROUND IS BACK, AND IT IS A BACKFILL. Ruled 2026-10-01 (Emma):**
        # *"Birth names are the default ... married name is an alias. I am taking this with the
        # full accountability that it's going to mass-change a very large amount of names."*
        # An item of ours whose live label is the MARRIED form (Geni's `_MARNM` is in it and not
        # in the birth form we now want) gets the birth form as `mul`/`en`, the married form as
        # an `Amul`, and CJK labels re-read from the birth form where the live ones are ours
        # (katakana `ja`, never kanji). `LABEL_EDIT_CAP` paces it batch by batch.
        _married = married_name_of((fields or {}).get(geni_id) or {})
        if (_married and _married in have and _married not in want
                and not _their_en and not _their_mul):
            out.append(f"#   {qid}: holds the married form {have!r}; the birth name {want!r} is the label")
            out.append(f'{qid}\tAmul\t"{have}"')
            out.append(f'{qid}\tLmul\t"{want}"')
            out.append(f'{qid}\tLen\t"{want}"')
            ja, zh, ko = label_in(want, table)
            old_ja, old_zh, old_ko = label_in(have, table)
            for code, value, old in (("ja", ja, old_ja), ("zh", zh, old_zh), ("ko", ko, old_ko)):
                live_cjk = (live_labels or {}).get((qid, code))
                if value and (not live_cjk or live_cjk == old):
                    out.append(f'{qid}\tL{code}\t"{value}"')
    if out:
        out = ["", "# " + "-" * 72,
               "# LABEL CORRECTIONS -- our own items: an abbreviation expanded, a generation",
               "#   suffix placed, a relational label given its name, a native d.y./d.e. label",
               "#   added. A policy change is never backfilled onto established labels.",
               "# " + "-" * 72] + out
    return out


#: **Labels written onto items that ALREADY EXIST, per batch.** Ruled 2026-08-28: adding CJK
#: labels to existing items was far too aggressive and they were being removed from the
#: QuickStatements by hand, as disruptive and suspicion-raising. Label changes go at the
#: beginning of the batch and are limited to a fixed count per batch.
#:
#: **A label at CREATION time is not capped and is not counted.** The distinction, same message:
#: a label added AFTER item creation is a risk, and one added DURING creation is good. So this
#: counts only `Q… L…`/`Q… A…` lines, never `LAST L…`.
#: ⛔ **5x, 2026-09-28 (Emma, by AskUserQuestion):** the browser QuickStatements runs take ~2,500 to 3,000
#: edits an hour with no refusals (`reports/browser-run-rates.csv`); the caps were set for the old QuickStatements.
#: ⛔ **Back to a fifth, 2026-10-08 (Emma's answer "Scale back" to the 2026-10-06 scope question):** one batch a
#: day, about 2,000 edits; every serious incident fell in the fast weeks and was found days later.
LABEL_EDIT_CAP = 90

#: **How many EXISTING people may gain name statements in one run.** Ruled 2026-09-09, on a
#: 4,081-statement batch carrying seemingly uncapped Geni ids and other things: they should be
#: capped.
#:
#: **The additions pass iterates the WHOLE LEDGER and had no cap at all**, which was survivable
#: only while `_has_given_name` was suppressing most of it. Removing that gate the same day --
#: correctly, it was withholding 6,978 statements people were owed -- turned the pass into
#: **2,033 name statements on 1,269 existing items in one batch**: 1,192 `P735`, 748 `P734`,
#: 93 `P5056`, 62% of the whole file.
#:
#: **60 PEOPLE, the same unit and the same number as `LABEL_EDIT_CAP`**, because it is the same
#: shape of work: a rolling window over the ledger that drains a little each run. Nothing is
#: lost -- what does not go today goes tomorrow.
#: ⛔ **RAISED 50% ON 2026-09-14.** Ruled that day: *"the current amount of edits is the daily
#: cap ... you are specifically making 50% more quickstatements and then segregating out a third
#: of that to be run by cicd"*. So the caps ARE the daily volume, and the instruction is about
#: generating more of it, not about sending a fraction of what already exists.
#:
#: The arithmetic is why a third: generate `cap x 1.5`, give CI/CD a third of the new total, and
#: the third it takes is exactly the 50% that was added -- `1.5 / 3 = 0.5`. The hand-run keeps
#: the volume it has today and the autonomous run is purely the increase, which is what
#: *"an additional smaller amount of edits ... run autonomously"* asks for.
#: ⛔ **5x, 2026-09-28 (Emma, by AskUserQuestion):** the browser QuickStatements runs take ~2,500 to 3,000
#: edits an hour with no refusals (`reports/browser-run-rates.csv`); the caps were set for the old QuickStatements.
#: ⛔ **Back to a fifth, 2026-10-08 (Emma's answer "Scale back" to the 2026-10-06 scope question):** one batch a
#: day, about 2,000 edits; every serious incident fell in the fast weeks and was found days later.
NAME_ADD_CAP = 50

#: **A ceiling on the `P2600` lead**, which is exempt from `MANUAL_P2600_PER_RUN` by design: an
#: id must never be withheld from an item this run is labelling. That exemption is right and is
#: kept -- but it made the id count a FUNCTION of how many items the run touched, so 1,269
#: touched items produced 47 `P2600` where the cap says 20. Capping the pass above fixes it at
#: the cause; this is the backstop.
#: ⛔ **5x, 2026-09-28 (Emma, by AskUserQuestion):** the browser QuickStatements runs take ~2,500 to 3,000
#: edits an hour with no refusals (`reports/browser-run-rates.csv`); the caps were set for the old QuickStatements.
#: ⛔ **Back to a fifth, 2026-10-08 (Emma's answer "Scale back" to the 2026-10-06 scope question):** one batch a
#: day, about 2,000 edits; every serious incident fell in the fast weeks and was found days later.
P2600_LEAD_CAP = 60


#: **The order label edits go out in, by LANGUAGE. Set 2026-09-04:**
#:
#:     En / Mul / Ja / Zh / Ko
#:     Then any ordering of our actively supported languages
#:     Then any other language labels that might be changed for some reason
#:
#: It was given after the 15-a-batch cap turned out to be spent before `mul` was reached, so it
#: is both an ordering and a priority: the tiers are taken in turn until the budget runs out, so
#: an `en` edit displaces a `hi` one rather than merely printing above it.
#:
#: **The five are the creation gate.** § *The label gate* makes `ja` + `zh` + `ko` the condition
#: for creating anybody, and § *The MARRIED name is the real name* shows the shape of an item as
#: `en`, `mul`, `Amul`, `ja` — so these are the labels the programme is actually about, and the
#: four scripts below are the ones it adds afterwards.
#:
#: **The actively supported set is `hi`, `ar`, `ru`, `el`** — `build-four-script-labels.CODES`,
#: 151,320 labels, § *THE RULINGS OF 2026-09-01* — read from that module rather than restated, so
#: adding a language there moves it up this list for free.
LABEL_LANGUAGE_ORDER = ("en", "mul", "ja", "zh", "ko")
#: The only label and alias languages a batch writes (ruled 2026-09-27). `en-us` is English.
LABEL_LANGUAGES = frozenset({"mul", "en", "en-us", "ja", "zh", "ko"})
#: `label-applications.tsv` sources whose rows pass `LABEL_LANGUAGES` in any language: Emma's own hand labels,
#: and the Sinosphere overrides in fr/es/ru that her queue item of 2026-10-04 asked for (values are the
#: session's; this source allowed by Emma by AskUserQuestion, 2026-10-06).
HAND_LABEL_SOURCES = frozenset({"Emma", "Emma queue 2026-10-04 (Sinosphere overrides)"})


def _supported_languages():
    """`hi`/`ar`/`ru`/`el`, read from the script that emits them rather than copied."""
    try:
        import importlib.util
        path = ROOT / "scripts" / "build-four-script-labels.py"
        spec = importlib.util.spec_from_file_location("four_script_labels", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return tuple(module.CODES)
    except Exception:                                               # noqa: BLE001
        # Never let the ordering break the batch: an unreadable list means those languages
        # rank with "any other", which is one tier lower and nothing worse.
        return ()


def _label_tiers():
    """The slot-name sets to take in turn, in the specified order.

    A slot is `Lmul`, `Amul`, `Lja`… so the language is everything after the first character.
    Both the label and the alias for one language sit in the same tier and keep the order they
    were emitted in — which is what protects the `Amul` that preserves an outgoing `mul` label
    from being separated from the `Lmul` that replaces it.
    """
    named = list(LABEL_LANGUAGE_ORDER)
    supported = [c for c in _supported_languages() if c not in named]
    return [{"L" + lang, "A" + lang, "D" + lang} for lang in named] + [
        {"L" + lang for lang in supported} | {"A" + lang for lang in supported}
        | {"D" + lang for lang in supported}]


#: The label edits `_cap_label_edits` chose for this batch, waiting for `record_emitted_labels`.
_EMITTED_PENDING = []


def record_emitted_labels(final_lines, path=None):
    """Append to `reports/label-edits-emitted.tsv` the chosen label edits that are IN the written batch.

    ⛔ **ONLY WHAT SURVIVED THE GATES (2026-10-06).** The edits were recorded when `_cap_label_edits`
    chose them, and several gates run after it (locality, the label-language gate, the restatement and
    applied-facts drops). An edit a later gate removed was recorded as emitted and never sent: `Q141640588`
    Fujiwara no Tokitaka had `en`/`mul`/`ja`/`zh`/`ko` recorded on 2026-10-06 while every batch file carried
    only its `ru`/`fr`/`es` lines. An edit that is not in the file is not recorded, so it stays eligible.
    """
    path = path or ROOT / "reports" / "label-edits-emitted.tsv"
    present = set()
    for ln in final_lines:
        parts = ln.split("\t")
        if (len(parts) >= 3 and re.match(r"^Q[1-9][0-9]*$", parts[0])
                and re.match(r"^[LAD][a-z-]+$", parts[1])):
            present.add((parts[0], parts[1], parts[2].strip('"')))
    # A label in a language the language gate always drops (the `da`/`nb`/`nn`/`no`/`sv` generation
    # suffixes, all 71 of batch `476738075`'s dropped edits) can never go out: it is recorded as before,
    # or it would come back every run and hold a place under the cap.
    passes = set(gate_label_languages([f'{q}\t{s}\t"{v}"' for q, s, v in _EMITTED_PENDING]))
    never = {(q, s, v) for q, s, v in _EMITTED_PENDING if f'{q}\t{s}\t"{v}"' not in passes}
    kept = [k for k in _EMITTED_PENDING if k in present or k in never]
    if kept:
        today = datetime.date.today().isoformat()
        fresh = not path.exists()
        with path.open("a", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, delimiter="\t", lineterminator="\n")
            if fresh:
                w.writerow(["qid", "slot", "value", "first_emitted"])
            for qid, slot, value in kept:
                w.writerow(["wd:" + qid, slot, value, today])   # every stored Q carries its namespace (2026-11-29)
    print(f"label edits recorded as emitted: {len(kept)} of {len(_EMITTED_PENDING)} chosen "
          f"({len(never)} in a language never sent); {len(_EMITTED_PENDING) - len(kept)} removed "
          f"by a later gate stay eligible")
    _EMITTED_PENDING.clear()


def _cap_label_edits(lines, clan_block, corrections, priority=()):
    """Move label edits on existing items to the FRONT, capped at `LABEL_EDIT_CAP` QIDS.

    **⛔ The cap counts PEOPLE, not lines, and everything for one person goes at once.** Ruled
    2026-09-04: everything for one QID goes at once, a fixed number of QIDs, in descending QID
    order. It counted lines until then, which split a person across runs — an item could get its `mul` today and
    its `ja` in a fortnight, and be wrong in the meantime in a way that reads as carelessness
    rather than as a queue.

    **Descending QID: the newest items first, and the backlog objection was pre-empted.** That
    descending QIDs can theoretically starve a backlog forever is known and is not considered a
    major concern, for two reasons: a very recently made item with an error in it looks worse
    than a long-standing one with the same error, and the real answer is upstream — items should
    ideally never be created with errors like this at all. So the starvation is **intentional**,
    a deliberate effect of prioritising by recency. Do not add a fairness pass, an age bonus or
    an oldest-first sweep: that is an invented safety mechanism nobody asked for.

    **Within a person, the specified language order**, `LABEL_LANGUAGE_ORDER` then the supported
    set then the rest — `en`, `mul`, `ja`, `zh`, `ko`, then any ordering of the actively
    supported languages, then any other language that might be changed. With all of a QID's
    edits going out together this is a LAYOUT within the person, not a priority between people;
    it was read as a priority when the cap still counted lines, and this supersedes that.

    **The cap itself is unchanged.** Ruled 2026-08-28: adding CJK labels to existing items was
    far too aggressive; label changes go at the beginning of the batch and are limited to a fixed
    count per batch. A label at CREATION time is neither counted nor capped — a label added
    during item creation is good — so this only ever sees `Q… L…`/`Q… A…`, never `LAST L…`.

    **Corrections before the clan block, within a person.** Fixing something wrong outranks
    adding something missing.

    **What has already gone out, so the cap DRAINS instead of repeating**, keyed on
    `(qid, slot, value)` — see the note at `done` below.
    """
    # See the module note: keyed on the VALUE too, so a rule fixed after an item was labelled
    # can still reach it. It was `(qid, slot)` until 2026-09-04 and that froze 220 of the 1,860
    # emitted CJK labels against every later correction.
    done_path = ROOT / "reports" / "label-edits-emitted.tsv"
    done = set()
    # ⛔ **A LABEL IS DONE WHEN IT LANDED, NOT WHEN IT WAS WRITTEN INTO A BATCH (2026-10-06 pipeline
    # audit).** A batch whose label lines never ran (held, stopped, its tab closed with Chrome on
    # 2026-10-04) lost them for good: 221 `en` rows of 2026-10-04, 8 regnal-ordinal relabels and 50 NN
    # labels were recorded here and never sent again. So an `L` row drains only once an edit of the
    # account set that value (`account-label-sets.tsv`, written by the ledger refresh this run), or while
    # it is under a day old and may still be in a running batch. A label that landed and was changed later
    # by somebody stays drained, which keeps the repeat from undoing a hand correction. Aliases (`A`)
    # drain on emission as before: nothing records whether one landed, and a repeat is a no-op anyway.
    # ⛔ **AND A SLOT EVER EDITED BY HAND STAYS DRAINED (2026-10-06).** `hand` 1 is a label set or removed
    # outside QuickStatements, which under this account is Emma. Emma removed the `en` of `Q141523636` by hand
    # on 2026-09-21, before the values the generator emitted for it on 2026-09-28 and 2026-10-03, and without
    # this the next batch would put one back. A slot a BATCH changed later is not held: the 16 such re-emissions
    # in batch `476738075` were the generator's own later corrections (`… Sr.` to `… I`, `Q141586230`'s birth
    # name), and other editors' corrections are `read_reverted_labels`'s job.
    landed, touched = set(), {}
    landed_path = ROOT / "reports" / "account-label-sets.tsv"
    if landed_path.exists():
        # account-label-sets.tsv stores wd:Qn in its first column (2026-11-29); value is label text
        landed_lines = (ln[3:] if ln.startswith("wd:Q") else ln for ln in landed_path.open(encoding="utf-8"))
        for row in csv.DictReader(landed_lines, delimiter="	"):
            landed.add((row["qid"], row["slot"], row["value"]))
            if row.get("hand") == "1":
                touched[(row["qid"], row["slot"])] = "9999"
    recent = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    if done_path.exists():
        first, last = {}, {}
        # stored wd:Qn in the first column (2026-11-29); the value column is label text, so only a leading wd: goes
        emitted_lines = (ln[3:] if ln.startswith("wd:Q") else ln for ln in done_path.open(encoding="utf-8"))
        for row in csv.DictReader(emitted_lines, delimiter="	"):
            key = (row["qid"], row["slot"], row.get("value", ""))
            when = row.get("first_emitted") or ""
            first[key] = min(first.get(key, when), when)
            last[key] = max(last.get(key, when), when)
        for key in first:
            if (not landed_path.exists() or not key[1].startswith("L") or key in landed
                    or last[key] >= recent or touched.get(key[:2], "") >= first[key]):
                done.add(key)

    def is_label_edit(ln):
        return bool(re.match(r"^Q[1-9][0-9]*	[LAD][a-z-]+	", ln))

    def split(source, rank):
        """`(kept, edits)` — the non-label lines in order, and each edit with its comments.

        A `#` comment or blank line belongs to the edit below it, which is how the batch is
        written; carrying them together is what keeps a regrouped file readable. `rank` orders
        the sources within one person.
        """
        kept, edits, pending = [], [], []
        for ln in source:
            if not ln.strip() or ln.lstrip().startswith("#"):
                pending.append(ln)
                continue
            if is_label_edit(ln):
                qid, slot = ln.split("	")[0], ln.split("	")[1]
                value = ln.split("	")[2].strip('"')
                edits.append({"qid": qid, "slot": slot, "value": value,
                              "lines": pending + [ln], "rank": rank,
                              "order": len(edits)})
                pending = []
                continue
            kept.extend(pending)
            kept.append(ln)
            pending = []
        kept.extend(pending)
        return kept, edits

    clan_lines = clan_block.splitlines()
    _, correction_edits = split(corrections, 0)
    _, clan_edits = split(clan_lines, 1)
    lines, line_edits = split(lines, 2)
    # ⛔ **AN ALIAS THAT RESCUES A LABEL TRAVELS WITH THE LABEL, DRAINED OR NOT.** The drain keys
    # on `(qid, slot, value)`, so the `Amul` an earlier batch wrote for the outgoing label was
    # dropped here while a NEW label value for the same item went out alone: `Q141574857`
    # (`Lmul "Maurits Rasmusson Maudal"` with no alias for the live `Ø. Maudal` form),
    # `Q141586230`, `Q141583446` on 2026-10-02, each failing the never-overwrite-without-rescue
    # test. A repeated alias is a no-op on Wikidata; a label without its rescue is the thing the
    # test exists to stop.
    all_edits = correction_edits + clan_edits + line_edits
    rescued = {e["qid"] for e in all_edits
               if e["slot"].startswith("L") and (e["qid"], e["slot"], e["value"]) not in done}
    every = [e for e in all_edits
             if (e["qid"], e["slot"], e["value"]) not in done
             or (e["slot"].startswith("A") and e["qid"] in rescued)]

    #: Language rank inside a person. Anything unnamed sorts last, stably.
    tiers = _label_tiers()
    def language_rank(slot):
        for i, tier in enumerate(tiers):
            if slot in tier:
                return i
        return len(tiers)

    by_qid = collections.defaultdict(list)
    for edit in every:
        by_qid[edit["qid"]].append(edit)

    # **THE SPINE JUMPS THE QUEUE, and only because it was asked for.** Ruled 2026-09-07, on
    # the Arne → Charlemagne line having no Japanese label at all: it goes in the next batch.
    # Newest QID first is the standing ordering — a recent item with an error looks worse —
    # and it puts the spine LAST, because its people are `Q3044` Charlemagne
    # and `Q43974` Louis the Pious, the oldest items in the ledger. With 963 items waiting and
    # a cap of 30, "next batch" would have meant about a month.
    #
    # This is a priority for ONE named path, not a general ranking: `SPINE_PATHS` is the same
    # constant the spine builder reads, so nothing new decides what counts.
    priority = set(priority)
    # Descending QID — numerically, because `Q9` is newer than `Q10000` as a string and older
    # as an item.
    chosen = sorted(by_qid,
                    key=lambda q: (q not in priority, -int(q[1:])))[:LABEL_EDIT_CAP]
    held = sum(len(v) for q, v in by_qid.items() if q not in chosen)

    head, newly = [], []
    for qid in chosen:
        for edit in sorted(by_qid[qid],
                           key=lambda e: (language_rank(e["slot"]), e["rank"], e["order"])):
            head.extend(edit["lines"])
            newly.append((edit["qid"], edit["slot"], edit["value"]))

    if head:
        head = ["# " + "-" * 72,
                "# LABEL EDITS ON EXISTING ITEMS -- at the head of the batch and capped at "
                f"{LABEL_EDIT_CAP} PEOPLE,",
                "#   both by instruction: label changes go at the beginning of the batch and",
                "#   are limited per batch, and everything for one QID goes at once, in",
                "#   descending QID order. A label set at CREATION time is neither counted nor",
                "#   capped -- a label added during item creation is good.",
                "#   Newest items first, deliberately: a recent item with an error in it looks",
                "#   worse than an old one. Within a person: en, mul, ja, zh, ko, the supported",
                "#   languages, then the rest.",
                f"#   {len(chosen)} people, {len(newly)} edits; {held} edits held for a later run",
                "#   across " + str(len(by_qid) - len(chosen)) + " more people. A repeat is a "
                "no-op, so nothing is lost.",
                "# " + "-" * 72] + head + [""]

    # Recorded by `record_emitted_labels` once the batch is written, and only for the lines still in it.
    _EMITTED_PENDING[:] = newly
    print(f"label edits on existing items: {len(newly)} edits over {len(chosen)} people "
          f"(cap {LABEL_EDIT_CAP} people); {held} edits held across "
          f"{len(by_qid) - len(chosen)} more people; "
          f"{len(done):,} already done in earlier batches")
    return head + lines




def expand_abbreviations(label, geni_id):
    """`Guri Pedersdtr. Foss` -> `Guri Pedersdatter Foss`.

    **Ruled 2026-08-27:** abbreviations like `-dtr` — `Rasmusdtr.` for `Rasmusdatter` — are
    fixed, because a Wikidata `mul` label is supposed to carry the full form. That is part of
    the compliance work.

    **The expansion is per person, not per abbreviation**, and the corpus is what says so:
    `-dtr` is Norwegian `-datter` or Swedish `-dotter`, 81,530 against 57,085 overall, and the
    split reverses by stem — `Olsdtr` is `Olsdatter` 6,981 to 1,058 while `Andersdtr` is
    `Andersdotter` 5,172 to 3,126. A single global rule would be wrong several thousand times.

    `scripts/census-abbreviated-patronymics.py` decides each one and records **why** in a `basis`
    column: this person's own other `NAME` records first (588 of 10,923), the stem's corpus
    majority second (10,100), and the hand-given example where the corpus knows nothing (235).
    This
    function only looks the answer up — the reasoning is in the CSV, where it can be read and
    disagreed with.

    Only **11** of the 10,923 are on people who already hold a Wikidata item, so this changes
    almost nothing today and everything about what future creations look like.
    """
    # The census is read in one place, `namemodel.expand_abbreviated`, so the label and the
    # name model cannot disagree about a person's patronymic.
    from namemodel import expand_abbreviated
    return expand_abbreviated(label, geni_id)


#: **`without_nickname` now lives in `scripts/namemodel.py`**, the module that models a name,
#: because applying it only at emission left `reports/derived-labels.csv` holding the bracketed
#: form for all 48 readers of `label_en`/`label_mul`. `derive-labels.py` applies it at source.
#: Re-exported here so this file's own callers are unchanged.
from namemodel import without_nickname  # noqa: E402,F401


def nn_form(raw):
    """`<private> Skårland` → `NN Skårland`; anything else is returned untouched.

    The reconstruction `CLAUDE.md` § *The NN/Private label algorithm applies to EVERY unnamed
    person* specifies: the marker goes, **the surname stays** because it survives redaction and
    is real data, and `NN` marks that the given name is withheld.

    **Extracted so the two callers cannot drift, which they had.** The `mul` line built this
    inline and was right — `NN Garborg`. `referred_to_as`, which is what `describe_all` names a
    relative by, did not, so a redacted *parent* leaked the marker into ten descriptive labels
    at once: `filla de <private> Skårland`, `datter af <private> Skårland`, and so on down the
    language table. The rule that a marker must not reach a label was being enforced on the
    person's own label and not on their child's.
    """
    low = (raw or "").lower()
    if "<private>" not in low and low.strip() not in ("private", "nn"):
        return raw
    surname = " ".join(t for t in (raw or "").split()
                       if not t.lower().startswith("<private")
                       and t.lower() not in ("private", "nn"))
    return ("NN " + surname).strip()


def _cjk_follows_mul(table):
    """`Lja`/`Lzh` for items whose CJK label was transliterated from a SUPERSEDED `mul`.

    **Raised 2026-08-27 on `Q141180412`:** its Japanese and Chinese labels are not derived from
    the `mul` label as they should be, and the `mul` label takes priority.

    The item shows it: `mul` and `en` read `Marta Rasmusdatter Li` while
    `ja` reads `マルタ・ラスムスダッテル・ヘーレ` and `zh` `玛尔塔·拉斯穆斯达特·赫勒` — **Helle**,
    a different surname. The CJK was derived when `mul` held the other form, `mul` later changed,
    and nothing brought the CJK with it.

    **`_label_corrections` cannot see this**, and that is the gap rather than a second opinion about
    it: that block fires only when the live `mul` differs from ours. Here `mul` *agrees*. So an item
    can be right in the two languages anyone reads and wrong in the two nobody checks.

    **The population is small and unambiguous: 24 items, 46 label rows**, measured over
    `reports/name-audit.csv` on 2026-08-29. Unambiguous because `mul` is agreed by *both* sides, so
    the CJK is not a judgement call — it follows from a string neither of us disputes. `CLAUDE.md`
    already records one of them, `Q141168785`, and rules on it: the stale half was ours, not
    the hand-made one.

    **Reads the audit rather than re-fetching.** `scripts/audit-ledger-names.py` fetched all 508
    items live; doing it again inside every daily build would be eleven more requests a run for a
    number that moves slowly. The cost is that this is a **snapshot** — re-run the audit before
    trusting it after any hand editing.

    Everything here is a label edit on an existing item, so `LABEL_EDIT_CAP` governs how many
    actually go out; at 15 a batch these 46 drain in four runs.
    """
    audit = ROOT / "reports" / "name-audit.csv"
    if not audit.exists():
        return []
    out = []
    rows = {}
    # name-audit.csv stores wd:Qn in qid and redirected_to (2026-11-29)
    for row in csv.DictReader((ln[3:] if ln.startswith("wd:Q") else ln).replace(",wd:Q", ",Q") for ln in audit.open(encoding="utf-8")):
        rows.setdefault(row["qid"], {})[row["lang"]] = row
    for qid, by_lang in sorted(rows.items()):
        if (by_lang.get("mul") or {}).get("state") != "match":
            continue
        for lang in ("ja", "zh"):
            r = by_lang.get(lang)
            if not r or r["state"] != "differs" or not r["ours"]:
                continue
            out.append(f"#   {qid}: {lang} was transliterated from a superseded mul "
                       f"({r['wikidata']!r}); mul now says {by_lang['mul']['ours']!r}")
            out.append(f'{qid}	L{lang}	"{r["ours"]}"')
    if out:
        out = ["", "# " + "-" * 72,
               "# CJK FOLLOWS mul -- items whose ja/zh came from a mul that has since changed.",
               "#   The mul label takes priority. These are ours: mul is agreed by both",
               "#   sides, so the CJK is not a judgement call, it follows from it.",
               "#   Snapshot from reports/name-audit.csv -- re-run the audit after hand edits.",
               "# " + "-" * 72] + out
    return out


#: Words that introduce a place a person was *of*, rather than a further name token.
#:
#: **`van`, `von`, `af` and `av` are deliberately NOT here, and the first draft had them.** They
#: form surnames rather than designations -- `Reinoud I van Brederode` truncated to `Reinoud`,
#: losing the family name, and `CLAUDE.md` § *A parenthesised token* records the ruling that
#: particles are *"integral parts of what the people are called"* and belong in the label.
#: `Hård af Segerstad` is a family in this corpus, not a man of Segerstad.
#:
#: What is left is the Scandinavian locative, which is never a surname: `till Krageholm`,
#: `til Gundestrup`, `i Gjesdal`, `på Berg`. That is 10,898 of the 11,873 affected people;
#: giving up the `av`/`af` 727 is the price of not destroying a surname.
TERRITORIAL = {"till", "til", "i", "på", "paa"}


def _drop_territorial(label):
    """Everything from the first territorial word onward, removed. See `label_in`.

    Only when something FOLLOWS it: a trailing `i` with nothing after it is a name token that
    happens to look like the preposition, and truncating there would delete a real name. And
    never when it is the first token, which would empty the label entirely.
    """
    tokens = (label or "").split()
    for n, token in enumerate(tokens):
        if not n or n + 1 >= len(tokens):
            continue
        bare = token.strip(",")
        # **`i` is the preposition ONLY in lower case.** A capital `I` is a regnal ordinal or
        # an initial -- `Reinoud I van Brederode` truncated to `Reinoud` while this folded
        # case, losing the whole name. `CLAUDE.md` § *A middle initial keeps its Latin letter*
        # records the mirror image of the same trap: `Ragnhild … i Gjesdal` read the Norwegian
        # `i` as an initial because `.upper()` was applied. Case separates them and is never
        # changed in either direction.
        if bare == "i" or (bare != "I" and bare.casefold() in TERRITORIAL):
            return " ".join(tokens[:n])
    return label


#: A label written in Latin script -- letters, marks, spaces and the punctuation names carry.
_LATIN_LABEL = re.compile(r"^[A-Za-zÀ-ÿĀ-ſĲ-ŉŊ-ž'’.,()\-\s]+$")


#: Words that open a Wikidata label and are a TITLE rather than a name. Used for one narrow
#: question only -- see `_only_adds_a_title`.
_LEADING_TITLE = re.compile(
    r"^(?:Baron|Baroness|Count|Countess|Duke|Duchess|Lord|Lady|Sir|Dame|King|Queen|Prince|"
    r"Princess|Earl|Friherre|Friherrinna|Greve|Grevinna|Graf|Gr\u00e4fin|Freiherr|Freifrau|"
    r"Hertig|Kung|Drottning)\s+", re.I)


def _only_adds_a_title(current, proposed):
    """True when `proposed` is `current` with nothing but title words stuck on the front.

    **A label that already reads correctly is not improved by a title.** Found 2026-09-04, when
    `mul` was given first claim on the label cap and the pending values were read: `Q136376245`
    holds `Fredrik Elof Gyllenkrok` and the consensus proposed `Baron Fredrik Elof Gyllenkrok`.
    That is a live label being made worse, at 15 a batch.

    **It does NOT stop a titled label being ADDED**, which is the other 7 of the 8 titled values
    pending: those items have no `mul` at all, and a label with a title on it is a label.
    § *A TITLE IS NOT A NAME* is about what becomes a `P735`/`P734` and says in terms that it
    *"does not touch the LABEL"* — so this stays as narrow as it can be and only refuses the
    replacement.

    Title-word matching is used rather than a general prefix test on purpose: `Anne` becoming
    `Carl Anne` is somebody's given name being added and is not this.
    """
    if not current or not proposed or current == proposed:
        return False
    rest = proposed
    while True:
        stripped = _LEADING_TITLE.sub("", rest, count=1)
        if stripped == rest:
            break
        rest = stripped
    return rest != proposed and rest.strip() == current.strip()


def consensus_latin_label(labels):
    """The Latin name an item is called by, by a VOTE across its own languages. `''` when none.

    **⛔ The specification of 2026-09-04, correcting what was here.** Where English is the only
    Latin-script label, the English name becomes the `mul` label. Where two or more Latin-script
    labels exist, they vote on which becomes the `mul` label. The single-English case is the same
    rule: English is one vote, and it is also the tiebreaker.

    So it is one rule and not two, and English has **no special standing except as a tiebreaker**:

    * every Latin-script label is a vote for its own string;
    * the string with the most votes wins;
    * a tie is broken by the English label, if English is one of the tied;
    * **one vote is enough** — a lone Latin label is a majority of one.

    **Two things here were wrong and both changed the answer.** The old version returned the
    `en` label immediately whenever it was Latin, so English did not vote, it decided — twelve
    languages agreeing on `Fredrik Elof Gyllenkrok` would have lost to one `en` reading
    `Baron Fredrik Elof Gyllenkrok`. And it required `n >= 2`, so an item whose only Latin label
    was English got **no `mul` at all**, which is a large part of why many people were never
    given a `mul` label at all.

    **`mul` itself does not vote**, and that is deliberate rather than an oversight in the
    specification: `mul` is the output. Letting it vote for itself makes the rule self-reinforcing —
    a wrong `mul` would defend its own position against a single correcting label — and no
    correction could ever reach an item, which is the same shape as the emitted-labels set that
    froze 220 CJK labels until 2026-09-04.

    **A tie with English not among the tied is broken by sorting**, so the answer is a function
    of the labels and not of dict order — `CLAUDE.md` § *SORTING MUST BE DETERMINISTIC*.

    `Q6161733` remains the worked case for why this reads the item's own labels rather than our
    Geni string: `en` and `sv` both say `Carl Fredrik Piper`, so that is the `mul` and what
    `ja`/`zh` are built from, while our `Carl Fredrik Piper till Krageholm` goes to `P1810`
    *subject named as* and to an `Amul` alias.
    """
    votes = collections.Counter(
        value.strip() for lang, value in labels.items()
        if lang != "mul" and value and _LATIN_LABEL.match(value.strip()))
    if not votes:
        return ""
    best = max(votes.values())
    tied = sorted(v for v, n in votes.items() if n == best)
    if len(tied) == 1:
        return tied[0]
    # **⛔ THE INCUMBENT `mul` BREAKS ITS OWN TIE, BEFORE ENGLISH.** Ruled 2026-09-07: Wikidata's
    # labels beat our own, a rule violated several times by `mul` labels being overwritten with
    # the English one — most notably Svantepolk of Viby.
    #
    # `Q6197518` is the worked case and the vote is exactly 2–2:
    #
    #     Svantepolk Knutsson    fr, sv   — and the label `mul` already holds
    #     Svantepolk of Viby     en, nl
    #
    # English broke it, so the batch would have replaced a correct `mul` with the English
    # territorial form. `mul` still does NOT vote — the docstring above is right that a wrong
    # `mul` must not defend itself — and it does not have to: any string with strictly more
    # votes still wins outright, and a lone correcting label is a majority of one. What the
    # incumbent wins is a TIE, which is precisely the case where there is no consensus to
    # overturn it with.
    current = (labels.get("mul") or "").strip()
    if current in tied:
        return current
    english = (labels.get("en") or "").strip()
    return english if english in tied else tied[0]


#: Tokens this run rendered on the fly, flushed to the shared table at the end. See the funnel
#: note in `label_in`.
MINTED_TOKENS = {}


def _render_token(token):
    """`(ja, zh, ko)` for a token nothing has read yet, or `(None, None, None)`.

    The standard that makes an on-the-fly rendering acceptable: incorrect romanisation or an
    incorrect katakana spelling is fine, because nobody knows how half these words are pronounced
    anyway; an incorrect NAME is not. A rendering a native reader would spell differently is
    acceptable; dropping the label entirely is what the funnel exists to stop.

    `translit_no` is the engine, the same one `extend-transliterations.py` uses, so a token
    rendered here and a token rendered by the batch step come out identical.
    """
    # **⛔ The funnel mints readings for NAMES. It was minting them for anything.**
    #
    # The funnel was asked for and its standard is the docstring above: an approximate katakana
    # spelling of a name nobody can pronounce is fine. That standard is about NAMES. Applied to
    # a token that is not one it produces confident nonsense, and because the result is written
    # into the shared table it becomes sticky — every defect reported on 2026-09-04 came out
    # of here: `III` as `イイイ`, `d.e.` as `ドエ`, `d.y.` as `ドイ`, `Jr.` as `イル`, `Sr.` as
    # `スル`, `St.` as `スト`, `F.` as `フ`, `J.` as `イ`.
    #
    # Measured over the 31,163 rule-minted rows: **30,615 are name-shaped and about 548 are
    # not** — 306 dotted abbreviations (`A.B.D` as `アブド`, `a.d.H` as `アド`), 221 one- and
    # two-letter fragments (`'A`, `'o`, `'s`, `AF`), 16 bare lowercase letters (`i` as `イ`,
    # which is Norwegian for *in*), 4 Roman numerals, and one row of pure punctuation whose
    # reading came out EMPTY. So the funnel is right about 98% of what it sees and the other 2%
    # is where every one of tonight's corrections lived.
    #
    # A refusal here costs the person their CJK label until somebody supplies a reading, which
    # is § *partial is worse than absent* working as intended — a missing label is recoverable
    # and a wrong one is live.
    if not token or not any(c.isalpha() for c in token):
        return None, None, None
    if any(c.isdigit() for c in token):
        return None, None, None
    # Belt and braces on the two classes that have a RULE. `label_in` consults
    # `labels.ordinal_readings` and `INITIAL_RE` before it ever reaches the funnel, so these
    # should not arrive -- but the funnel writes what it makes into the shared table, and a
    # single caller that forgets the order would poison it permanently. `III` minted here as
    # `イイイ` once already.
    from labels import INITIAL_RE, ORDINAL_RE
    if ORDINAL_RE.match(token) or INITIAL_RE.match(token):
        return None, None, None
    try:
        from translit_no import translit
        from translit_ko import render as ko_han
        from translit_ko_latin import render as ko_latin
        ja, zh = translit(token)
        # Han first: a token already written in Han characters has a Sino-Korean reading, and
        # routing it through the Latin renderer would be nonsense. `translit_ko.render` returns
        # `''` for anything that is not Han, so the fallback is exact rather than a guess.
        ko = ko_han(token) or ko_latin(token)
    except Exception:                                               # noqa: BLE001
        return None, None, None
    # An empty rendering in any of the three is a failure, not a reading: the table already
    # carries one row whose `ja` and `zh` are blank, and a blank reaching a label either kills
    # it or leaves a hole in the middle of a name.
    if not (ja and ja.strip() and zh and zh.strip() and ko and ko.strip()):
        return None, None, None
    return ja, zh, ko


_NAME_ITEM_CJK = None


def _is_katakana(text):
    return bool(text) and all("゠" <= ch <= "ヿ" for ch in text)


def _is_han(text):
    return bool(text) and all("一" <= ch <= "鿿" or ch == "·" for ch in text)


def _is_hangul(text):
    return bool(text) and all("가" <= ch <= "힣" or ch == " " for ch in text)


def name_item_cjk():
    """`{token: {lang: label}}` from the name items' live CJK labels, for tokens whose name item
    is unambiguous. Empty when `reports/name-item-cjk-labels.tsv` is absent."""
    global _NAME_ITEM_CJK
    if _NAME_ITEM_CJK is None:
        _NAME_ITEM_CJK = {}
        labels_path = ROOT / "reports" / "name-item-cjk-labels.tsv"
        plan_path = ROOT / "reports" / "name-item-plan.csv"
        if labels_path.exists() and plan_path.exists():
            by_qid = collections.defaultdict(dict)
            with open(labels_path, encoding="utf-8", newline="") as fh:
                fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # name-item-cjk-labels.tsv stores wd:Qn in its first column (2026-11-29)
                for r in csv.DictReader(fh, delimiter="	"):
                    by_qid[r["qid"]][r["lang"]] = r["label"]
            qids_of = collections.defaultdict(set)
            with open(plan_path, encoding="utf-8", newline="") as fh:
                fh = (ln.replace(",wd:Q", ",Q") for ln in fh)  # name-item-plan.csv stores wd:Qn in existing_qid (2026-11-29)
                for r in csv.DictReader(fh):
                    q = (r.get("existing_qid") or "").strip()
                    if q:
                        qids_of[r["token"]].add(q)
            for token, qs in qids_of.items():
                if len(qs) == 1 and next(iter(qs)) in by_qid:
                    _NAME_ITEM_CJK[token] = by_qid[next(iter(qs))]
    return _NAME_ITEM_CJK


def label_in(label, table):
    """(ja, zh, ko) for a whole name, or (None, None, None) if any token is unknown.

    **Korean is the third CJK language and was missing until 2026-09-01** — CJK includes
    Korean. All three are required together: a person with two of them is not a person whose
    CJK labels are done.

    Partial is worse than absent: half a name in katakana and half in Latin is not a
    Japanese label, it is a broken one. **A middle initial is the one exception** —
    `labels.transliterate_token` keeps `F` as `F` in every script, ruled 2026-08-27.
    """
    from labels import (ARABIC_ORDINAL_RE, ORDINAL_RE, FINAL_ORDINALS, transliterate_token,
                        transliterate_token_ko)

    # **A DESCRIPTION is not a name and never goes through here.** This is the choke point
    # rather than the callers, because every CJK label in the batch comes out of this one
    # function -- guarding it once covers the additions pass, the label corrections and the
    # creations alike, and a caller added next month is covered without knowing about this.
    # `describe_all` builds the right CJK form for these people (`…の息子`), so refusing here
    # loses nothing and stops `son of X` becoming `ソン・オフ・X`.
    if is_relationship_description(label):
        return None, None, None

    # **A REDACTION MARKER IS NOT A NAME AND MUST NOT BE TRANSLITERATED.** `NN Torbjørnsdotter
    # Skofteland` came out `ン・トルビョルンスドッテル・スコフテランド` -- `NN` rendered as a bare
    # mora nasal -- and `느느 …` in Korean. `CLAUDE.md` § *`NN` is PRESERVED in `mul`* keeps the
    # marker in the language-neutral label and puts the description in the others; nothing
    # anywhere asks for it spelled out in katakana, which is the same shape as the
    # `ソン・オフ・` failure of 2026-09-03.
    #
    # `describe_all` already builds the right CJK form for these people (`…の娘`), so refusing
    # here loses nothing. Guarded at the choke point rather than at the callers, for the reason
    # the description check above gives.
    if _carries_marker(label):
        return None, None, None

    # **A territorial designation is not part of the name, and transliterating it is how
    # `Q6161733` got `カール・フレドリク・パイパー・ティル・クラゲホルム`.** It was caught and the
    # item corrected by hand to `カール・フレドリク・パイパー`.
    #
    # `till Krageholm` is Swedish for *of Krageholm*, an estate he held. Read token by token it
    # becomes two more name syllables, so the label reads as a five-part personal name. The
    # same shape is `til Gundestrup`, `i Gjesdal`, `av Norge`, `på Berg` -- and `CLAUDE.md`
    # already records the Norwegian `i` biting once before, on
    # `Ragnhild Toresdatter Håland i Gjesdal`.
    #
    # **11,873 people in `derived-labels.csv` carry one**: `i` 5,428, `til` 3,592, `till`
    # 1,878, `av` 695, `på` 248, `paa` 32. Every one of them would get the estate rendered as
    # part of their name.
    #
    # The Latin label keeps it -- that is how Geni renders the person and it is real
    # information -- and only the CJK label truncates, which is exactly the hand edit made.
    label = _drop_territorial(label)

    # **A TITLE TAKES ITS NATIVE FORM, never a transliteration.** Ruled 2026-09-07 between four
    # readings: **イタリアのベレンガーリオ1世**, because kings and dukes have Japanese names of
    # their own. Before this, `Berengar I, emperor of the Romans` came
    # out `ベレンガル・I・エムペロル・オフ・テ・ロマンス`: `オフ` is the English word *of* in
    # katakana and `テ` is *the*, the same failure as the `ソン・オフ・` descriptions.
    #
    # `namemodel.drop_title_tail` finds the split — the connective rule, 29,119 labels — and
    # `scripts/cjk_titles` renders the tail from a vocabulary. **An unknown place or title is
    # DROPPED, never transliterated**, so `the Pious` and `of that Ilk` yield the name alone
    # rather than an invented reading.
    #
    # Stripping the tail also makes a trailing `I` the FINAL token, which is what
    # `labels.FINAL_ORDINALS` needs to read it as `1世` — before, `Berengar I, emperor…` left
    # the `I` mid-string and it stayed a Latin letter while `II` became `2世`.
    from cjk_titles import is_bare_place, render_tail, split_epithet
    from namemodel import drop_title_tail as _drop_title_tail
    _kept = _drop_title_tail(label)
    _title_cjk, _bare = None, False
    if _kept and _kept != label:
        _tail = label[len(_kept):].strip()
        _title_cjk = render_tail(_tail)
        _bare = is_bare_place(_tail)
        label = _kept
    # **An epithet carries no connective**, so the tail rule never sees it and
    # `Louis I, The Pious` came out `ルイ・I・ザ・ピオウス`. `敬虔王` is the established
    # Japanese form. An unknown byname stays on the label -- it may be a name.
    label, _epithet = split_epithet(label)
    # **A title WINS over an epithet when both are present.** `フランドル伯髭王ボールドウィン
    # 4世` stacks two bynames where Japanese writes one; the territorial title is the more
    # identifying of the two, and it is the one ja.wikipedia keeps.
    if _epithet and _title_cjk is None:
        _title_cjk, _bare = _epithet, False

    # **Punctuation stuck to a token is not part of the name.** `Christina, Sofia Carlsdotter`
    # tokenised to `Christina,` with the comma attached, which is in no table and therefore
    # killed the whole label -- one stray comma costing a person both their `ja` and `zh`.
    # Stripped for the LOOKUP only; the label itself is untouched, so a name that genuinely
    # carries punctuation still reads as it does.
    ja, zh, ko = [], [], []
    # **An ordinal ATTACHES; every other token takes the separator.** The hand fix of
    # `Q141223436` on 2026-09-04 reads `トーレ・ウンデルベルゲ3世` and `托雷·温德尔贝尔盖三世` -- the
    # `・` and the `·` stop before the ordinal. `ko` is unaffected because it separates every
    # word with a space anyway, and that item reads `토레 운데르베르게 3세`.
    attached = []
    amp_next = False   # the token after `&` attaches to it
    tokens = list(classify(label))
    for position, (token, _usage, _o) in enumerate(tokens):
        clean = token.strip(",;:")
        # A single `I`/`V` is an ordinal only in the FINAL position; anywhere else it is a
        # middle initial and keeps its letter. `labels.FINAL_ORDINALS` carries the census.
        final = position == len(tokens) - 1 and len(tokens) > 1
        # **`&` joins two names and is read as the word it stands for**, と / 和 / 와, never
        # transliterated: it had no reading at all, so `Ann & John` lost every CJK label
        # (2026-10-17, Emma's "Build it" for gaiad.ged).
        # It attaches on both sides, as a particle does: アンとジョン, 安和约翰, and in Korean it
        # joins the word before it, 과 after a final consonant and 와 after a vowel (안과 존).
        if clean == "&" and ja:
            attached.append(True)
            ja.append("と")
            zh.append("和")
            prev = ko[-1][-1:] if ko and ko[-1] else ""
            batchim = bool(prev) and "가" <= prev <= "힣" and (ord(prev) - 0xAC00) % 28 != 0
            ko[-1] = ko[-1] + ("과" if batchim else "와")
            amp_next = True
            continue
        attached.append(bool(ORDINAL_RE.match(clean)) or bool(ARABIC_ORDINAL_RE.match(clean))
                        or (final and clean in FINAL_ORDINALS) or amp_next)
        amp_next = False
        a, b = transliterate_token(clean, table, final=final)
        c = transliterate_token_ko(clean, table, final=final)
        # The name item's own reading wins where it has one (ruled 2026-09-14, "they should even
        # be the source of it"); `ja` only when it is katakana, since a kanji `ja` flips the
        # person into the Sinosphere (`CLAUDE.md` § THE KANJI SIGNAL).
        item = name_item_cjk().get(clean)
        if item:
            if item.get("ja") and _is_katakana(item["ja"]):
                a = item["ja"]
            # zh only in Han and ko only in Hangul: items carry `William` as a zh label and the
            # Hanja `臣` as a ko one, and either would put the wrong script into the person's label.
            if item.get("zh") and _is_han(item["zh"]):
                b = item["zh"]
            if item.get("ko") and _is_hangul(item["ko"]):
                c = item["ko"]
        if a is None or b is None or c is None:
            # **THE FUNNEL, at the call rather than only in the pipeline.** Ruled 2026-08-29:
            # anything that would otherwise generate without katakana or Chinese characters goes
            # through the funnel, which adds the token to the library and then continues.
            #
            # It was wired as STEP 0d of `build-daily-batch.py`, which fills the table before
            # anything composes -- and that covers the pipeline and **not the builder**. Running
            # `build-garborg-day.py --compose` directly, which happens constantly, skipped it
            # entirely, so the guarantee held only when somebody used the wrapper. That is the
            # same *"the pieces existed and nothing called them"* shape the funnel was written
            # against, one layer up.
            #
            # A rendered token is cached in `table` for the rest of the run and collected in
            # `MINTED_TOKENS`, which `main` appends to the shared file at the end. Writing
            # per-token would interleave writes into a file other scripts read.
            #
            # **All three readings, or none.** The gate tested `ja` and `ko` only, so a name item
            # with a katakana `ja`, a Hangul `ko` and no Han `zh` (`Benoit`, whose item's `zh` is
            # `贝诺瓦 (名字)`; `Uthman`, whose item has none) passed it with `zh` still `None`
            # and crashed the join below (found 2026-10-02 running the FamilySearch builder with
            # its pause off; 4 of 66,799 names). The funnel fills only the readings that are
            # missing, so the item's own readings still win where it has them.
            ra, rb, rc = _render_token(clean)
            a, b, c = (a if a is not None else ra, b if b is not None else rb,
                       c if c is not None else rc)
            if a is None or b is None or c is None:
                return None, None, None
            table[clean] = (a, b, c)
            MINTED_TOKENS[clean] = (a, b, c)
        ja.append(a)
        zh.append(b)
        ko.append(c)
    # **Korean separates the words of a personal name with a SPACE**, where `ja` takes the
    # middle dot and `zh` its own. Joining on nothing gave 안나츠리스티나프리가레 for
    # `Anna Christina Flygare` -- one unreadable run of fourteen syllables.
    def joined(parts, sep):
        out = ""
        for i, part in enumerate(parts):
            out += part if (i == 0 or attached[i]) else sep + part
        return out

    from cjk_titles import compose
    return compose((joined(ja, "・"), joined(zh, "·"), " ".join(ko)), _title_cjk, _bare)


def name_lines(label, plan, geni_id, father_qid, fields=None, sex="",
               father_name="", father_aka="", father_given="", cjk="", children_names=""):
    """`P735`/`P734`/`P5056` lines for one person, and what could not be emitted.

    None at all for a Sinosphere person (`namemodel.sinosphere_person`, decided 2026-10-06).

    **Only tokens whose item already exists.** A name item this run is creating
    cannot be pointed at, same single-run rule as everybody else, so the rest waits
    for `reports/wikidata-garborg-name-items.txt` to have been run.

    QuickStatements takes qualifiers exactly like references, property then value on
    the same line: `LAST<TAB>P735<TAB>Q629347<TAB>P1545<TAB>"1"<TAB>P7452<TAB>Q3409033`.
    """
    out, notes = [], []
    from namemodel import expand_abbreviated, expand_abbreviated_fields, sinosphere_person
    if sinosphere_person(fields, cjk):
        return [], ["Sinosphere name: not modelled (namemodel.sinosphere_person)"]
    label = expand_abbreviated(label, geni_id)
    fields = expand_abbreviated_fields(fields, geni_id)
    lines, why = statements_for(label, plan, geni_id, father_qid=father_qid,
                                fields=fields, sex=sex, father_name=father_name,
                                father_aka=father_aka, father_given=father_given,
                                children_names=children_names)
    for prop, value, quals in lines:
        # `P1449` *nickname* never arrives: `namemodel.statements_for` stops modelling it,
        # per the 2026-08-29 ruling. The drop used to be here, and having it in the emitter
        # while the model still produced it is what gave `model-vs-reality.py` 66 phantom
        # "missing nickname" rows.
        parts = [f"LAST	{prop}	{value}"]
        for qprop, qvalue in quals:
            # The rule lives in `namemodel` -- § *A GUARD IN ONE EMITTER IS NOT A GUARD*. It used
            # to be inline here and nowhere else, which is how an unquoted ordinal reached the
            # batch from the other emitter.
            parts.append(f"{qprop}	{qualifier_value(qprop, qvalue)}")
        out.append("	".join(parts))
    notes.extend(why)
    return out, notes



# ---------------------------------------------------------------------------------
# THE BATCH COMPOSITION -- `docs/batch-rules.md`, dictated 2026-08-25 and clarified the
# same day.
#
# **The subgraph is Arne's component ON WIKIDATA, as it currently stands.** Not a radius
# over our Geni tree: everyone within n hops of Arne whose family exists on Wikidata.
# Asking what `n` should be over OUR tree misunderstands it completely -- the ball is what
# the programme is building, so it is 42 items today and larger after every run. Each
# run draws its random work from what exists and enlarges the pool the next run draws
# from. That is what makes the thing self-bootstrapping and why it takes ~18 runs.
#
# This is also why Bure needs its own algorithm rather than a bigger `n`: Bure is a bunch
# of unlinked people carrying entity resolutions to Geni, so it is not dense but a
# different kind of area needing its own algorithm. There the items already exist and
# carry `P2600`; the work is linking, not creating.
#
# One run is:
#
#   1. the spine couple  -- the next chain person and their spouse
#   2. 4 random sets of parents, drawn from the ball
#   3. 4 random families -- a solitary individual gets their spouse and children
#   4. 1 random existing couple -- all their children, properly linked
#   5. mutual sibling links, which the additions pass emits under SIBLING_CAP
#
# Every component reduces to *which people go in `frontier`*, because the emitter below
# already does labels, names, dates, sex, `S2600` references and the duplicate guard.
# Components 2-4 differ only in how the people are chosen.
#
# **The reading of component 4, replacing what the spec called "Arne's side":** it is part
# of adding four sets of parents randomly in the neighbourhood, not a thing of its own.
# What is worth doing separately is choosing an existing couple at random and adding all
# their children.
#
# **Solitary means an item with no `P26` spouse and no `P40` child**, specifically -- and it
# explicitly counts the people our own earlier runs created, since a fresh `CREATE` starts
# with neither.


#: **The revised caps, 2026-08-26**, after a run of 50 creations was stopped partway:
#: creating individuals with all of their children is not a thing to do, so the shape is a
#: fixed number of parents, spouses and children. Then, revising in the same message, spouses
#: were folded into the children step -- spouses are added only through the parents and
#: children buckets. A person gets a child added; if their marriage is childless their spouse
#: is generated instead; and the next run generates that child's parent.
#:
#: So there is **no independent spouse bucket**. The later revision wins over the earlier
#: separate spouse count, and the shape is two caps plus a substitution.
#: Arne Olaus Fjørtoft Garborg — the centre the whole programme is measured from.
ARNE_GENI = "6000000005607426327"

#: **Never emitted, in any position, ever.** Ruled 2026-08-27: the Kitajima people are not in
#: the traversable graph.
#:
#: **The Kitajima/Kitashima hold — MONTH-LONG, not permanent.** Ruled 2026-09-01: a month-long
#: exclusion. Same shape as `OBENDER_HOLD_EXPIRES` and for the same reason recorded there: a
#: hold that has to be remembered to be lifted is a hold that stays forever.
#:
#: **The account owner is NOT in these sets any more**, ruled the same day. That exclusion was
#: added on 2026-08-27, removed by `9968793c`, and put back in `ad14619a` on 2026-08-31 because
#: `build-missing-reciprocals.py` emitted two live edits to `Q232803` and a test went red — the
#: nearest existing mechanism was reached for instead of asking which of the two instructions
#: won, and it was then described in the queue as though nothing had been re-added. The
#: anonymisation instruction is the one that governs: **remove code that treats one person's
#: item as special.**





#: ⛔ **THE DAILY CREATION BUDGET. Ruled 2026-09-19, and it is a measured ceiling, not a guess.**
#:
#: *"500 creations a day is a realistic cap. Anything more raises issues ... Every run makes 400
#: regular people, up to 50 names, plus any of the mandatory people (10 of my ancestors plus the
#: ancestral rings of the other people, plus the creating the other parent on single parents),
#: and the relationship creations."*
#:
#: **Where the number comes from.** The bot account is `*, user, autoconfirmed` and holds
#: **neither `noratelimit` nor `apihighlimits`** -- it is not in the `bot` group. So Wikidata's
#: anti-abuse cap on minting items applies, and on 2026-09-19 it engaged after **642 creations**:
#: every later `CREATE` came back `no-automatic-entity-id: Cannot automatically assign ID`, while
#: statements kept flowing untouched. One run executed 18 edits and created **zero** items.
#:
#: 500 sits under that observed ceiling on purpose. Raising it does not buy creations -- it buys
#: refusals from an account that is already being throttled, which is the behaviour the
#: anti-abuse measure exists to catch. **The only change that lifts the ceiling is a bot flag**,
#: which is a Wikidata community approval and needs a person.
#:
#: **The 500 is a ceiling over the whole day, not a per-run quota**, because `pipeline.yml`
#: recomposes several times a day and each composition is a fresh pick.
DAILY_CREATION_CAP = 500

#: The regular half of that budget: ordinary people picked by `compose`, split evenly between
#: the children and parents stages. 400 of the 500, leaving 50 for names and the rest for the
#: mandatory categories, which ride ON TOP and are never traded against this.
REGULAR_CREATIONS_PER_RUN = 400

CHILDREN_PER_RUN = REGULAR_CREATIONS_PER_RUN // 2
PARENTS_PER_RUN = REGULAR_CREATIONS_PER_RUN // 2

#: **Free parents, and they do not count against `PARENTS_PER_RUN`.** The rolling rule: where a
#: child is present and appears to have a single mother or single father, the next run gives them
#: their parents for free, and parents added for that reason do not count against the total.
#:
#: A half-attached child is the structural wart the old algorithm left behind -- one parent
#: linked, the other never created -- so this closes them as it goes rather than accumulating
#: them. Capped anyway at a number far above what the corpus produces per run, because
#: "uncapped" is what stopped the last run; the cap is reported when it bites.
#: **The formula, 2026-08-26: ten free parents plus half of the remainder.** So of the
#: half-attached people eligible for one, the first `FREE_PARENTS_FREE` are free and half of
#: whatever is left beyond that comes too. It bounds the step without stalling the backlog,
#: and the rest wait for the next run. **The constant is 20 since 2026-09-07**, when every
#: batch size was doubled again, so 34 eligible gives 20 + 7 = 27.
#:
#: Two earlier readings were wrong: a flat ceiling of 40, and scoping it to this run's children
#: alone, which gave 5 and under-served the backlog.
FREE_PARENTS_FREE = 20


def free_parent_budget(eligible):
    """`FREE_PARENTS_FREE + (n - FREE_PARENTS_FREE) // 2` -- free ones, then half the rest."""
    return eligible if eligible <= FREE_PARENTS_FREE else (
        FREE_PARENTS_FREE + (eligible - FREE_PARENTS_FREE) // 2)


from qscomment import annotate  # noqa: E402


#: The two roots of the Wikidata subgraph the ring grows from. These are NOT spine
#: machinery -- they survived the 2026-09-02 spine removal because `subgraph_roots()`
#: needs them: `CLAUDE.md` § *The seed set is the WIKIDATA SUBGRAPH from Arne*.
ARNE_QID = "Q11959067"      # Arne Olaus Fjortoft Garborg
#: **Johannes Bureus -- the second root.** Specified 2026-08-28: subgraphs come from both
#: Johannes Bureus and Arne Garborg.
BUREUS_QID = "Q633094"


def subgraph_roots():
    """**Arne, Bureus, and EVERY Bureätten person. 252 entry points, not 2.**

    **Ruled 2026-08-29:** there are 252 entry points into the graph — all of the Bure people
    plus Arne — and, restated when it turned out to still be two: every Bure person is an entry
    point.

    They were in the `universe` -- walkable *through* -- but not roots, so they only joined the
    subgraph if a walk from Arne or Bureus happened to land on them. **113 of the 251 are islands
    of exactly one person**, so they were unreachable by construction, and 2 of 251 were inside.

    **The prediction was right and it is measured, not argued.** Two roots gave 284 Arne-side
    against 36 Bureus-side. All 252 gives 284 against 281 -- **50/50**, as predicted, for the
    reason given: the Bure people have far more entry points but each
    reaches almost nothing, so the extra 250 roots buy only ~245 people. Subgraph 316 -> 565,
    and 565 of 614 ledger people seed instead of 316.

    Read from `reports/bureatten.csv`, the sv.wikipedia Category:Bureätten listing, taking only
    rows that carry a Geni id -- the same 251 the coverage campaign used. Reading the file rather
    than pasting the ids keeps one list of these people in the repo.

    **ARNE IS THE ONE EXCEPTION, and that is the design.** Checked 2026-09-03: of the 252 roots
    before the drip-in, **251 are Bure** -- Johannes Bureus is himself in `bureatten.csv` -- and
    Arne is the only one who is not: almost all of the roots are Bure people, and Arne Garborg
    is the one exception.

    **Why the two sides differ.** Arne's family was pre-created by hand and is already well
    connected internally. The Bure family is in a different situation: a large number of them
    have Wikidata items from Swedish Wikipedia articles while nobody did any genealogical work
    on Wikidata, so as entry points they have a high level of activity connecting to each other.
    Arne's people were added almost entirely by one editor, there are about as many of them,
    they carry slightly less surface area, and they primarily connect to other groups.

    So the imbalance is not lopsidedness to correct: an item that exists and states no
    relationships is the highest-yield entry point there is, which is exactly what a sv.wikipedia
    article with no genealogical work leaves behind. The roster stays at **about 250** --
    instructed the same day -- so `reports/entry-points.tsv` is a trickle, not a second campaign.
    ⛔ **ONE CSV NOW. Ruled 2026-09-20:** *"all the Bure people, plus Arne, plus all of the
    people that we've added to the entry points for miscellaneous reasons all need to be in one
    single CSV file for the immediate entry points."*

    `reports/entry-points-immediate.csv`, three columns -- `qid`, `geni_id`, `source`. It is
    built by `scripts/build-immediate-entry-points.py` from `bureatten.csv`, the two roots, and
    the added rosters, so the answer to *who is an entry point today* is ONE file read rather
    than three assembled here at import time.

    ⛔ **AND A MISSING FILE IS NOW FATAL, NOT A SILENT FALLBACK.** The old body did
    `if roster.exists():` around `bureatten.csv` and otherwise carried on with two roots. That
    is a 252-to-2 collapse of the universe with nothing said, and it is exactly the shape of
    failure this file keeps being bitten by.
    """
    if ledgers.ONLY_ENTRY_POINTS:   # the Moon people alone (Emma, 2026-11-28; scripts/ledgers.py)
        return tuple(q for q, _g in ledgers.entry_points())
    path = ROOT / "reports" / "entry-points-immediate.csv"
    if not path.exists():
        raise SystemExit(
            f"{path.relative_to(ROOT)} is missing. It is the single source of immediate entry "
            "points; rebuild it with scripts/build-immediate-entry-points.py. Refusing to run "
            "on two roots, which is what silently happened before.")
    roots = []
    with open(path, encoding="utf-8") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # the entry-point table stores wd:Qn in its first column (2026-11-29)
        for row in csv.DictReader(fh):
            q = (row.get("qid") or "").strip()
            if q.startswith("Q"):
                roots.append(q)
    if len(roots) < 200:
        raise SystemExit(
            f"{path.relative_to(ROOT)} holds only {len(roots)} entry points. The roster is about "
            "250 and has been since 2026-08-29; refusing to run on a truncated one.")
    # ⛔ **AND EVERY ENTRY POINT ACTIVE TODAY, FROM `ledgers`.** Found 2026-10-02: the 441 January
    # pairs switched on 2026-09-30 (`ledgers.JAN1_DATE`), and every dated per-person entry point
    # since, were never roots, because the immediate CSV was last built before the gate opened and
    # nothing rebuilds it from `ledgers.entry_points()`. Of 481 active entry points, 23 were roots.
    # The owner's and her family's items are never roots (`wikidata_lockout.PROTECTED_ITEMS`).
    import wikidata_lockout
    roots += [q for q, _g in ledgers.entry_points() if q.startswith("Q")]
    roots = [q for q in roots if q not in wikidata_lockout.PROTECTED_ITEMS]
    return tuple(dict.fromkeys(roots))


#: Where the dripped-in entry points live. One row per person, with the date they switch on.
# ⛔ **THE ENTRY POINTS ARE THREE FLAT TSVs NOW. Ruled 2026-09-17.**
#
#     reports/entry-points-now.tsv    an entry point TODAY
#     reports/entry-points-jan1.tsv   an entry point on 2027-01-01
#     reports/identifications.tsv     passive: a QID identification and nothing more
#
# `scripts/ledgers.py` is the only reader. What was here before was ~260 lines spread over two
# mechanisms -- `reports/entry-points.tsv` with an `active_from` per PERSON, and
# `reports/entry-point-groups.tsv` with an `active_from` per GROUP naming seven roster files and
# a GEDCOM -- and answering *is this person an entry point* meant holding all of it together.
#
# *"we are doing this because of the fact that you aren't able to hold these things consistently
# together ... despite the fact it was working fine, you were always consistently breaking it
# because it was not transparent enough to you what it was."*
#
# The group machinery is gone entirely: `entry_point_groups`, `group_qids`, `group_pairs`,
# `active_group_qids`, `group_status`, and `unresolved_entry_points` with them -- a ledger row
# cannot lack a QID, so there is nothing left for that last one to report.
import ledgers  # noqa: E402


def active_entry_points(today=None):
    """The entry points switched on as of `today`, as `(qid, label)`.

    ⛔ **THE LABEL IS ALWAYS BLANK AND THAT IS THE POINT.** The ledgers carry two columns and no
    provenance -- *"these IDs are accepted as gospel by you. You do not question them."* The
    shape is kept because callers unpack a pair; nothing should be read from the second element.
    """
    import datetime

    if isinstance(today, str):
        today = datetime.date.fromisoformat(today)
    return [(qid, "") for qid, _gid in ledgers.entry_points(today)]


def pending_entry_points(today=None):
    """The January bucket, while it is still waiting. Reported so a timer is never silent."""
    import datetime

    if isinstance(today, str):
        today = datetime.date.fromisoformat(today)
    today = today or datetime.date.today()
    if today >= ledgers.JAN1_DATE:
        return []
    return [(qid, "", ledgers.JAN1_DATE.isoformat()) for qid, _gid in ledgers.jan1_pairs()]

SUBGRAPH_ROOTS = subgraph_roots()

#: **A KLUGE, and it is labelled one on purpose. Expires 2026-10-01.**
#:
#: **Defined 2026-08-29:** a kluge is a deliberately unscalable fix meant to operate
#: temporarily. This one blocks three people from being considered part of the universe until
#: October.
#:
#: These three are hand-made Korean work -- Buyeo Deokjang and Buyeo Taebi are items that gained
#: a `P2600` by hand, and the wife was minted by the ring on 2026-08-27 at 17:41, **41 minutes before
#: the subgraph gate landed** (`ebf88d64` 18:22, `5ddf8560` 18:52). The gate already stops that
#: recurring and none of the three is in the subgraph today. This is belt and braces over a
#: mechanism that is already fixed, which is exactly why it is a kluge and not a rule: it does
#: not scale, it names three people, and it is dated.
#:
#: It removes them from the **universe**, not merely from the roots -- so no walk may pass
#: *through* them either. That is the whole point: the worry is Korean princes being reached,
#: not their seeding.
KLUGE_UNIVERSE_BLOCK = ("Q19657284", "Q12598947", "Q141198548")

#: **The Asian people named on 2026-08-29, plus Ame no Hohi.**
#:
#: **Ruled 2026-08-29:** overinclude all the Asian people from the side file discussed earlier,
#: Ame no Hohi above all. The reason is linkage: the concern is that the connection is worked
#: out from other things.
#:
#: The side file this pointed at was deleted the same day; this list was read back out of
#: git (`12f3134a^`) rather than reconstructed from memory. It held nine Wikidata items. Four are
#: already blocked -- Buyeo Deokjang and Buyeo Taebi above, Kitajima no Tokitaka `Q135579474`
#: and Kitajima no Yasutaka `Q135579480` through a ban list retired 2026-09-09. One is **the account owner's
#: own item and is deliberately left out**, by instruction. These are the remaining four, plus
#: Ame no Hohi.
#:
#: The first three are also the whole content of `exports/post-merge/wikidata-qid-links.ged`,
#: the bio-link GEDCOM, which is the other place these pairings live.
KLUGE_ENTITY_RESOLUTION_ASIA = (
    "Q11596350",    # 稚武彦命, geni 6000000001835522164
    "Q11078587",    # 播磨稲日大郎姫, geni 6000000001844033355
    "Q24890131",    # 物部伊莒弗 Mononobe, geni 6000000002039751362
    "Q11443857",    # 太媛 Futohime, geni 6000000001902786893
    # Ame no Hohi 天穂日命 -- the one named aloud, and he is not in that file by QID.
    # Resolved offline against out/wikidata/labels.tsv, which carries him with the aliases
    # 天菩比神 / 天之菩卑能命 / 天穂日神 / アメノホヒ. He is the ancestor the Izumo line
    # descends from, so he is the doorway the Kitajima people would be reached through.
    "Q10940685",
)

# ⛔ **THE 39 HAND IDENTIFICATIONS ARE NOT BLOCKED, AND THE TUPLE THAT BLOCKED THEM IS GONE.**
# Ruled 2026-09-15: *"The identification one goes into the gedcom it isn't blocked but they are
# added to the entry ponys and universe and p2600 can be added there at Jan 1 no blocking lol"*.
#
# `EMMA_LOCAL_ONLY_IDENTIFICATIONS` stood here for one session: 39 QIDs joined into `excluded`,
# so any line naming Fuxi, the Yellow Emperor, Scorpion I or a Korean crown prince was dropped
# from the finished batch. It read *"I do not want to draw more attention than I've been getting
# from being non-local"* as a ban, and a ban is the wrong instrument — **the answer to
# non-locality in this repo is the DATE, never a denylist.** A blocked pairing expires into
# nothing; a dated one arrives.
#
# The 38 with a Geni id are now pairs in `scripts/build-qid-links-gedcom.py`, which writes
# `exports/post-merge/wikidata-qid-links.ged`. `reports/entry-point-groups.tsv` reads that file
# through `identifications-gedcom` at `active_from 2027-01-01`, so they are inert today,
# join the universe on the day, and **can take a `P2600` then.** `Q236972` Fuxi had no Geni id
# recorded against it and is already in the ledger, so it needed no row and simply stops being
# excluded. § *LEGACY CODE IS DELETED*.



def kluge_blocked_from_universe():
    """The kluge's full set: the three Buyeo people **and the 178 CJK clan individuals**.

    **Extended 2026-08-29:** every one of those clan individuals mechanically stays out of the
    universe until October. Their labelling probably changes in September; universe membership
    does not happen until October.

    So this blocks **universe membership only**. It does not touch labelling: `CJK_CLAN_BLOCK`
    is emitted through `_cap_label_edits` and never consults the subgraph, so the 15-a-day
    label drip is unaffected and September's labelling can proceed exactly as planned.

    The clan QIDs are read out of `CJK_CLAN_BLOCK` rather than restated, so the two cannot
    drift apart -- there is one list of these people in this file, not two.
    """
    clan = set(re.findall(r"^(Q\d+)", CJK_CLAN_BLOCK, re.M))

    # ⛔ THE `NEVER_TOUCH` SETS ARE GONE, ruled 2026-09-09: *"the never touch QID stuff is
    # completely outdated and completely obsolete at this point."* They existed because the
    # algorithm was poorly specified and items were being edited off vague spine paths; the
    # spine paths no longer exist (`SPINE_PATHS` is defined nowhere) and the universe is
    # specified by entry points. A ban list that outlives the defect it patched is legacy code.
    return set(KLUGE_UNIVERSE_BLOCK) | set(KLUGE_ENTITY_RESOLUTION_ASIA) | clan

#: The date the block above stops applying. After this, `wikidata_subgraph` ignores it.
KLUGE_UNIVERSE_BLOCK_EXPIRES = datetime.date(2026, 10, 1)


def _never_edit():
    """`wikidata_lockout.NEVER_EDIT` -- items an edit of ours already damaged. Never again."""
    import importlib.util
    path = Path(__file__).resolve().parent / "wikidata_lockout.py"
    spec = importlib.util.spec_from_file_location("wikidata_lockout", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return frozenset(module.NEVER_EDIT)


def _clan_gate_date():
    """`wikidata_lockout.CLAN_BLOCK_GATE`, which is the only copy of that date."""
    import importlib.util
    path = Path(__file__).resolve().parent / "wikidata_lockout.py"
    spec = importlib.util.spec_from_file_location("wikidata_lockout", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.CLAN_BLOCK_GATE

#: The clan labels do not go out before this date. See the gate at its use site.
#:
#: **ONE COPY, IN `scripts/wikidata_lockout.py`.** It moved there on 2026-09-14 because this
#: gate was real and working here while a hand-committed batch went round it to
#: `wikidata-edit-run.py` with 1,431 clan-seat labels -- § *A GUARD IN ONE EMITTER IS NOT A
#: GUARD*. The runner now applies it to every batch it reads, keyed on provenance rather than on
#: the 163 QIDs `CJK_CLAN_BLOCK` happens to name, and a second copy of the date here is the
#: exact shape `tests/test_wikidata_start_date.py` was written to prevent.
CLAN_BLOCK_GATE = _clan_gate_date()

#: The month-long hold on every item `OBender12` has touched.
#:
#: **A hold set 2026-08-30.** The live constraint after that day is
#: not the errors themselves -- those clear -- but **one editor holding a recent memory of the
#: account**. The issue was specifically that one editor, and the fact that they saw the same
#: error many times. Recognition decays more slowly than duplicates do, so the
#: single variable worth controlling is how many further times that person sees us.
#:
#: The hold is on the FULL contributions list, not on its overlap with the ledger. Holding the
#: overlap would re-derive the collision set on every run, which is the coupling the hold
#: exists to break -- a batch tomorrow is not a batch today, and the ledger grows.
#:
#: It expires on its own. A hold that has to be remembered to be lifted is a hold that stays
#: forever, and the whole premise here is that recognition decays.
OBENDER_HOLD_EXPIRES = datetime.date(2026, 9, 30)

#: Written by `scripts/fetch-obender12-touched.py`.
OBENDER_TOUCHED = ROOT / "reports" / "obender12-touched.tsv"


def held_items(today=None):
    """Items our QuickStatements may not edit, because that editor has touched them.

    **Subject only, never value.** The control is that our QuickStatements may not edit it, and
    a QuickStatements line edits its SUBJECT. `Q1 P22 Q2` is an edit to `Q1`; `Q2` is only
    referenced, and appears on nobody's batch for it. Holding values as well would drop
    every statement pointing at a held person -- which is most of the ring, since the items
    that editor merged are exactly the well-connected ones -- and would buy no reduction in
    what they see.

    **This is also what closes the re-emission loop for the people they edited.** A generator
    that emits what is missing cannot tell a deletion from an absence, so it re-adds anything
    anyone removes; see `queue.md` § *The unintentional edit war*. Holding the subject stops
    that for exactly the items where it actually happened, which is a narrower fix than
    suppression tracking and lands first.

    Returns an empty set once the hold expires, so nothing has to remember to lift it.
    """
    today = today or datetime.date.today()
    if today >= OBENDER_HOLD_EXPIRES:
        return set()
    if not OBENDER_TOUCHED.exists():
        return set()
    held = set()
    with OBENDER_TOUCHED.open(encoding="utf-8") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # obender12-touched.tsv stores wd:Qn in its first column (2026-11-29)
        next(fh, None)
        for line in fh:
            qid = line.split("\t")[0].strip()
            if qid.startswith("Q"):
                held.add(qid)
    return held


#: Every item the account has edited, with its relationship statements (`refresh-garborg-ledger.py`).
ACCOUNT_EDITED_LINKS = ROOT / "reports" / "account-edited-links.tsv"

#: The relationship properties that make two Wikidata items neighbours in the subgraph.
#: P22 father, P25 mother, P26 spouse, P40 child, P3373 sibling.
SUBGRAPH_PROPS = ("P22", "P25", "P26", "P40", "P3373")


def wikidata_subgraph(roots=SUBGRAPH_ROOTS, universe=None):
    """The connected group reachable from Arne and Bureus **through the account's own items**.

    **Specified 2026-08-28:** the algorithm is based entirely on whoever is on the continuous
    Wikidata subgraph from Arne, run from Johannes Bureus and Arne Garborg as two roots — and
    the sentence that decides the shape: the subgraph is stored, and added to by the account's
    contributions.

    **The walk is restricted to the account's own items.** Unrestricted it is not a
    neighbourhood: Bureus `Q633094` sits in Wikidata's 1,339,227-item genealogical component, so
    following every `P22`/`P25`/`P26`/`P40`/`P3373` from him reaches **1.34 million** people and
    the ring becomes the whole world tree. The humans the account has edited that sit *outside*
    the contiguous group were listed by hand — Buyeo Taebi `Q12598947`, Cecilie Ebbesdatter
    `Q116150300`, Buyeo Deokjang `Q19657284`, Jon Jonsen `Q116150298`, Cecilie Jonsdatter
    `Q141189062`, Tøre Jonsen `Q141189110`, Lave `Q141189080` — and the unrestricted walk puts
    four of those seven *inside* it, which is how the mistake was caught.

    So `universe` is the ledger: the account's items, plus the two roots. An edge counts only
    when both ends are in it. That is what makes the group grow *with the contributions* rather
    than swallow Wikidata the moment one of those items touches the world tree.

    Two edge sources, because neither is current alone: the bulk `out/wikidata/relations.tsv`,
    which predates most of those edits, and `reports/garborg-live-values.tsv`, refreshed each
    run.

    ⛔ **EVERY ITEM THE ACCOUNT HAS EDITED, AND ONE HOP FROM IT. Ruled 2026-10-02 (Emma):**
    *"Anything one hop over from edited items is a part of the universe"* and *"any edited item
    at all is in the universe if it is linked no need for the geni id or familysearch id"*.
    The ledger is only the edited items carrying our `P2600`; `reports/account-edited-links.tsv`
    (written by `refresh-garborg-ledger.py`) adds every other item the account touched, a
    FamilySearch creation or a "subject named as" edit, with its relationship statements. So an
    edge counts when EITHER end was edited by us: an edited item linked to the group is in it, and
    so is the item one relationship from it. The walk does not continue from that unedited item
    except through another edge to an edited one, which keeps it from swallowing the world tree.
    The owner's and her family's items (`wikidata_lockout.PROTECTED_ITEMS`) are never walked.
    """
    import wikidata_lockout

    universe = set(universe or ()) | set(roots)
    # ⛔ **WHILE THE MOON WORK IS THE ONLY PART, THE UNIVERSE IS THE MOON ITEMS (2026-11-29).** The first
    # Moon-rooted run (46236428853) composed 109 creations from the old edited world (Torgrim Holum, Håkan
    # Persson, ...): the Moon items, edited, reach it through the Moon wives, and the 2026-10-02 rule
    # ("Anything one hop over from edited items is a part of the universe") then let the walk spread along
    # every account-edited item. Emma, 2026-11-28: "we're essentially supposed to be running the algorithm as
    # though, Robert Moon is our only entry point [...] All the Moon people that we have ever created or edited
    # are our entry points. And we have a chain that is being built to Robert Moon with an E." So in Moon mode
    # the universe is the Moon entry points and the Cometan chain ledger's items alone; one hop beyond them is
    # still the ring, but the walk goes on only through Moon items. Session's reading of how the 10-02 rule
    # applies, recorded as a guess (inochi-no-michikyo devlog 2026-11-29); setting ONLY_ENTRY_POINTS to None
    # restores the old universe.
    moon_mode = bool(ledgers.ONLY_ENTRY_POINTS)
    if moon_mode:
        universe = {q for q, _g in ledgers.entry_points()} | set(roots)
        chain = ROOT / "reports" / "cometan" / "chain-qids.tsv"
        if chain.exists():
            with open(chain, encoding="utf-8") as fh:
                universe |= {r["qid"].removeprefix("wd:") for r in csv.DictReader(fh, delimiter="\t")
                             if (r.get("qid") or "").removeprefix("wd:").startswith("Q")}  # stored wd:Qn (2026-11-29)
    edited_links = []
    if ACCOUNT_EDITED_LINKS.exists():
        with open(ACCOUNT_EDITED_LINKS, encoding="utf-8") as fh:
            fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # account-edited-links.tsv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(fh, delimiter="\t"):
                edited_links.append((row["qid"], row["value"]))
                if not moon_mode:
                    universe.add(row["qid"])
    if datetime.date.today() < KLUGE_UNIVERSE_BLOCK_EXPIRES:
        universe -= kluge_blocked_from_universe()
    universe -= wikidata_lockout.PROTECTED_ITEMS
    adj = collections.defaultdict(set)

    def link(a, b):
        if (a in universe or b in universe) and not (
                a in wikidata_lockout.PROTECTED_ITEMS or b in wikidata_lockout.PROTECTED_ITEMS):
            adj[a].add(b)
            adj[b].add(a)

    for a, b in edited_links:
        link(a, b)

    rel = ROOT / "out" / "wikidata" / "relations.tsv"
    if rel.exists():
        with open(rel, encoding="utf-8") as fh:
            fh = (ln.replace("wd:", "") for ln in fh)  # relations.tsv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(fh, delimiter="	"):
                q = row["qid"]
                for col in ("p22", "p25", "p40", "p26"):
                    # relations.tsv is semicolon-separated -- see build-parent-candidates.
                    # Splitting on "|" here meant an item with two parents or two children
                    # contributed one glued token that linked to nothing real, so the
                    # subgraph this gates every creation on was missing those edges.
                    for v in (row.get(col) or "").split(";"):
                        v = v.strip()
                        if v.startswith("Q"):
                            link(q, v)
    live = ROOT / "reports" / "garborg-live-values.tsv"
    if live.exists():
        with open(live, encoding="utf-8") as fh:
            fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # the table stores wd:Qn (2026-11-29)
            for row in csv.DictReader(fh, delimiter="	"):
                if row["property"] in SUBGRAPH_PROPS and row["value"].startswith("Q"):
                    link(row["qid"], row["value"])

    seen = set(roots)
    stack = list(seen)
    while stack:
        for other in adj[stack.pop()]:
            if other not in seen:
                seen.add(other)
                stack.append(other)
    return seen


def _carries_marker(label):
    """True when any token of the label is an unknown-name marker.

    Shares `scripts/labels`' vocabulary, so a marker added there is detected here with no
    second list to keep in step. Case-folded, because Geni writes `nn`, `Nn` and `NN`.
    """
    from labels import NARROW_MARKERS, WORDS_MEANING_UNKNOWN
    markers = NARROW_MARKERS | WORDS_MEANING_UNKNOWN
    if any(tok.casefold().strip(".,") in markers for tok in (label or "").split()):
        return True
    # A marker of more than one word is a phrase: `No Name /Datskaya/` read ノ・ナメ・ダトスカヤ token by token.
    text = " " + " ".join((label or "").replace("/", " ").casefold().split()) + " "
    return any(" " in m and f" {m} " in text for m in markers)


_SINO_HAN = re.compile("[㐀-䶿一-鿿豈-﫿]")
#: `1世` is a regnal numeral after a European name, not a Sinosphere signal (§ THE KANJI SIGNAL).
_SINO_ORDINAL = re.compile(r"\d+\s*世")


def sinosphere_name(cjk):
    """The person's own Han-script name when they are a Sinosphere person, else `""`.

    ⛔ **A PERSON GENI NAMES IN KANJI IS CREATED UNDER THAT NAME, NOT A ROMANISATION OF IT.**
    Reported 2026-10-03 on `Q141634581`: Geni's primary name is `信子 /鳥居小路/` with a second,
    Latin record `Nobuko Toriikoji`. The loader takes `label_en` before `cjk_names`, so she was
    created as `Nobuko Toriikoji` in `mul` and `en`, the CJK labels were `label_in` transliterations
    of the romanisation (`ノブコ・トリイコイ`), and the real name survived only as an `Amul`. Emma
    set `ja` and `zh` to `信子 鳥居小路` by hand and removed the `ko` transliteration. A kanji `ja`
    is what puts a person in the Sinosphere label universe, so writing katakana at creation put
    her in the wrong one.

    `cjk_names` is Geni's string, used verbatim: it is what she wrote back. Han script only: a
    katakana-only form (`クヌート1世 (イングランド王)`, kanji only in its title) is a
    European's Japanese reading, and a form with the
    transliteration dot (`·`, `・`) is a Western name spelled in Chinese or Japanese. An
    unknown-name marker (`未詳`, `未知`) is not a name.
    """
    name = " ".join((cjk or "").split())
    # Hangul is not a `ja`/`zh` label (12 people mix it in, `중희 盧`); they keep the old path.
    if not name or '"' in name or "·" in name or "・" in name \
            or re.search("[가-힯]", name):
        return ""
    # The Han must be in the name itself, not in a parenthetical title (`(イングランド王)`).
    bare = re.sub(r"[(（][^)）]*[)）]", "", _SINO_ORDINAL.sub("", name))
    if not _SINO_HAN.search(bare) or _carries_marker(name):
        return ""
    return name


def statements_tokens(record):
    """`(token, usage, ordinal)` for one `fields` row, with the never-items dropped.

    The same reading `build-garborg-name-items.py` does, so the file the ring writes and the
    file the name step reads cannot disagree about what a token IS.
    """
    got = classify_fields(record.get("givn", ""), record.get("surn", ""),
                          marnm=record.get("marnm", ""))
    out = []
    for token, usage, ordinal in got:
        if usage in ("particle", "unknown", "nickname"):
            continue
        out.append((token, "family" if usage == "married" else usage, ordinal))
    return out


def _name_fields(record):
    """`(givn, surn, marnm)` off a `fields` row, whitespace-normalised. `()`-safe."""
    record = record or {}
    return tuple(" ".join((record.get(k) or "").split())
                 for k in ("givn", "surn", "marnm"))


def _nn_surname(label, givn="", surn="", marnm=""):
    """`labels.name_with_unknown_surname`, imported lazily like `_strip_markers`."""
    from labels import name_with_unknown_surname
    return name_with_unknown_surname(label, givn, surn, marnm)


def _strip_markers(label):
    """`labels.strip_markers`, imported lazily — `scripts/` is on the path only at runtime."""
    from labels import strip_markers
    return strip_markers(label)


#: **Appended verbatim to the end of every batch. Hard-coded on purpose. Do not generalise it.**
#:
#: Asked for exactly this on 2026-08-27, with a warning about what would otherwise happen to it:
#: the solution is a deliberate kludge — every QuickStatements batch adds these QIDs at the end,
#: as a hard-coded block of text that stays in forever and adds them every single time.
#:
#: **These are manual positional walks.** Each line says *this Wikidata item is that Geni person*.
#: The daily algorithm needs those eight pairings to exist on Wikidata for the Charlemagne chain
#: to link up, and the work depending on it is due within about a week. Until the statement is on
#: the item, the pairing lives only in `reports/garborg-qids.tsv`, where nothing outside this
#: repo can see it and a ledger rebuild would lose it.
#:
#: **It is self-healing by being stupid.** The first run that reaches an item adds the statement;
#: every run after that adds a duplicate, which QuickStatements merges away. Eight no-op lines a
#: day, no state, no check, no dated logic. When the eight are done, delete the block.
#:
#: **The explicit fear, recorded because it is the likely failure:** that this gets
#: over-engineered into something slow to build and later repurposed into something actively
#: harmful. Any clever idea about making it more scalable is refused. So: no lookup, no
#: filtering, no *only emit if absent*, no reading it from a file. A literal string.
#:
#: **European only.** The Asian identifications were ruled out: they are long-term and carry
#: potential concerns.


#: **The CJK clan labels, hard-coded and appended to every batch, exactly like
#: the spine `P2600` block (since removed).** Ordered wired in on 2026-08-28, after the formula
#: was worked out on `Q10864996` and measured across the population.
#:
#: 177 people, 1,947 statement lines. Larger than the `P2600` block by two orders of
#: magnitude, and the same mechanism for the same reason: the first run that reaches an
#: item sets the labels, every run after that sets them to what they already say, and
#: QuickStatements makes that a no-op. No state, no check, no conditional. Delete the
#: block when the 177 are done.
#:
#: Built by `scripts/build-cjk-clan-labels.py` from `reports/cjk-clan-labels.tsv` and
#: pasted here as a literal. It is not read from the file at run time on purpose — the
#: same reason the `P2600` block is a literal.
CJK_CLAN_BLOCK = """
# **15 of these people are NOT unnamed, and they are removed from this block.**
# Ruled 2026-08-29: the idea of these people having unknown names should not be in the pipeline
# at all if the names are remotely real, even where there may be errors.
#
# Measured by joining each item's P2600 to its Geni record. Three shapes, not one:
#   162  BOTH say unknown -- Wikidata's `Li Mou` is the marker transliterated, since 李某 is
#        literally "Li so-and-so". Calling these people unnamed is correct.
#    11  BOTH have a real name. Geni carries the given name in front of the marker and the
#        pipeline was reading the whole GIVN as a marker: `道古 某` -> Li Daogu, `鎮 某` ->
#        Liu Zhen, `渠牟 某` -> Wei Qumou, `杲之 某` -> Cui Gaozhi.
#     4  WIKIDATA has a name and Geni does not -- Wanshou, Guangde, Liu Yushi, Li Ru. Exactly
#        the predicted case: Geni holds an unknown name while Wikidata holds a known one.
#
# Writing `Lmul "NN"` on the 15 would assert something one or both databases contradict, on an
# item that already reads with a real name in English. Removed here rather than filtered at the
# use site, so the block itself never carries a false claim.
Q10881168	Lmul	"NN"
#   Q10881168: set the nb label
Q10881168	Lnb	"kvinne av Li-slekten, fra Longxi Didao"
#   Q10881168: set the da label
Q10881168	Lda	"kvinde af Li-slægten, fra Longxi Didao"
#   Q10881168: set the sv label
Q10881168	Lsv	"kvinna av Li-ätten, från Longxi Didao"
#   Q10881168: set the de label
Q10881168	Lde	"Frau des Klans Li, aus Longxi Didao"
#   Q10881168: set the it label
Q10881168	Lit	"donna del clan Li, da Longxi Didao"
#   Q10881168: set the pt label
Q10881168	Lpt	"mulher do clã Li, de Longxi Didao"
#   Q10881168: set the ca label
Q10881168	Lca	"dona del clan Li, de Longxi Didao"
Q11180129	Lmul	"NN"
#   Q11180129: set the nb label
Q11180129	Lnb	"kvinne av Li-slekten, fra Longxi Didao"
#   Q11180129: set the da label
Q11180129	Lda	"kvinde af Li-slægten, fra Longxi Didao"
#   Q11180129: set the sv label
Q11180129	Lsv	"kvinna av Li-ätten, från Longxi Didao"
#   Q11180129: set the de label
Q11180129	Lde	"Frau des Klans Li, aus Longxi Didao"
#   Q11180129: set the es label
Q11180129	Les	"mujer del clan Li, de Longxi Didao"
#   Q11180129: set the it label
Q11180129	Lit	"donna del clan Li, da Longxi Didao"
#   Q11180129: set the pt label
Q11180129	Lpt	"mulher do clã Li, de Longxi Didao"
#   Q11180129: set the ca label
Q11180129	Lca	"dona del clan Li, de Longxi Didao"
#   Q15954845 (李 of ): mul label = NN
Q15954845	Lmul	"NN"
#   Q15954845: set the nb label
Q15954845	Lnb	"kvinne av Li-slekten"
#   Q15954845: set the da label
Q15954845	Lda	"kvinde af Li-slægten"
#   Q15954845: set the sv label
Q15954845	Lsv	"kvinna av Li-ätten"
#   Q15954845: set the de label
Q15954845	Lde	"Frau des Klans Li"
#   Q15954845: set the es label
Q15954845	Les	"mujer del clan Li"
#   Q15954845: set the it label
Q15954845	Lit	"donna del clan Li"
#   Q15954845: set the pt label
Q15954845	Lpt	"mulher do clã Li"
#   Q15954845: set the ca label
Q15954845	Lca	"dona del clan Li"
#   Q16603665 (李 of 隴西狄道): mul label = NN
Q16603665	Lmul	"NN"
#   Q16603665: set the nb label
Q16603665	Lnb	"kvinne av Li-slekten, fra Longxi Didao"
#   Q16603665: set the da label
Q16603665	Lda	"kvinde af Li-slægten, fra Longxi Didao"
#   Q16603665: set the sv label
Q16603665	Lsv	"kvinna av Li-ätten, från Longxi Didao"
#   Q16603665: set the de label
Q16603665	Lde	"Frau des Klans Li, aus Longxi Didao"
#   Q16603665: set the es label
Q16603665	Les	"mujer del clan Li, de Longxi Didao"
#   Q16603665: set the it label
Q16603665	Lit	"donna del clan Li, da Longxi Didao"
#   Q16603665: set the pt label
Q16603665	Lpt	"mulher do clã Li, de Longxi Didao"
#   Q16603665: set the ca label
Q16603665	Lca	"dona del clan Li, de Longxi Didao"
Q45429773	Lmul	"NN"
#   Q45429773: set the nb label
Q45429773	Lnb	"mann av Wei-slekten, fra Xiangzhou Gucheng"
#   Q45429773: set the da label
Q45429773	Lda	"mand af Wei-slægten, fra Xiangzhou Gucheng"
#   Q45429773: set the sv label
Q45429773	Lsv	"man av Wei-ätten, från Xiangzhou Gucheng"
#   Q45429773: set the de label
Q45429773	Lde	"Mann des Klans Wei, aus Xiangzhou Gucheng"
#   Q45429773: set the it label
Q45429773	Lit	"uomo del clan Wei, da Xiangzhou Gucheng"
#   Q45429773: set the pt label
Q45429773	Lpt	"homem do clã Wei, de Xiangzhou Gucheng"
#   Q45429773: set the ca label
Q45429773	Lca	"home del clan Wei, de Xiangzhou Gucheng"
#   Q45448943 (蕭 of 蘭陵): mul label = NN
Q45448943	Lmul	"NN"
#   Q45448943: set the nb label
Q45448943	Lnb	"mann av Xiao-slekten, fra Lanling"
#   Q45448943: set the da label
Q45448943	Lda	"mand af Xiao-slægten, fra Lanling"
#   Q45448943: set the sv label
Q45448943	Lsv	"man av Xiao-ätten, från Lanling"
#   Q45448943: set the de label
Q45448943	Lde	"Mann des Klans Xiao, aus Lanling"
#   Q45448943: set the it label
Q45448943	Lit	"uomo del clan Xiao, da Lanling"
#   Q45448943: set the pt label
Q45448943	Lpt	"homem do clã Xiao, de Lanling"
#   Q45448943: set the ca label
Q45448943	Lca	"home del clan Xiao, de Lanling"
#   Q45449130 (蕭 of 蘭陵): mul label = NN
Q45449130	Lmul	"NN"
#   Q45449130: set the nb label
Q45449130	Lnb	"mann av Xiao-slekten, fra Lanling"
#   Q45449130: set the da label
Q45449130	Lda	"mand af Xiao-slægten, fra Lanling"
#   Q45449130: set the sv label
Q45449130	Lsv	"man av Xiao-ätten, från Lanling"
#   Q45449130: set the de label
Q45449130	Lde	"Mann des Klans Xiao, aus Lanling"
#   Q45449130: set the it label
Q45449130	Lit	"uomo del clan Xiao, da Lanling"
#   Q45449130: set the pt label
Q45449130	Lpt	"homem do clã Xiao, de Lanling"
#   Q45449130: set the ca label
Q45449130	Lca	"home del clan Xiao, de Lanling"
Q45450834	Lmul	"NN"
#   Q45450834: set the nb label
Q45450834	Lnb	"mann av Xiao-slekten, fra Lanling"
#   Q45450834: set the da label
Q45450834	Lda	"mand af Xiao-slægten, fra Lanling"
#   Q45450834: set the sv label
Q45450834	Lsv	"man av Xiao-ätten, från Lanling"
#   Q45450834: set the de label
Q45450834	Lde	"Mann des Klans Xiao, aus Lanling"
#   Q45450834: set the it label
Q45450834	Lit	"uomo del clan Xiao, da Lanling"
#   Q45450834: set the pt label
Q45450834	Lpt	"homem do clã Xiao, de Lanling"
#   Q45450834: set the ca label
Q45450834	Lca	"home del clan Xiao, de Lanling"
#   Q45453968 (韋 of 京兆杜陵): mul label = NN
Q45453968	Lmul	"NN"
#   Q45453968: set the nb label
Q45453968	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45453968: set the da label
Q45453968	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45453968: set the sv label
Q45453968	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45453968: set the de label
Q45453968	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45453968: set the it label
Q45453968	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45453968: set the pt label
Q45453968	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45453968: set the ca label
Q45453968	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45461450 (崔 of 清河東武城): mul label = NN
Q45461450	Lmul	"NN"
#   Q45461450: set the nb label
Q45461450	Lnb	"mann av Cui-slekten, fra Qinghe Dongwucheng"
#   Q45461450: set the da label
Q45461450	Lda	"mand af Cui-slægten, fra Qinghe Dongwucheng"
#   Q45461450: set the sv label
Q45461450	Lsv	"man av Cui-ätten, från Qinghe Dongwucheng"
#   Q45461450: set the de label
Q45461450	Lde	"Mann des Klans Cui, aus Qinghe Dongwucheng"
#   Q45461450: set the it label
Q45461450	Lit	"uomo del clan Cui, da Qinghe Dongwucheng"
#   Q45461450: set the pt label
Q45461450	Lpt	"homem do clã Cui, de Qinghe Dongwucheng"
#   Q45461450: set the ca label
Q45461450	Lca	"home del clan Cui, de Qinghe Dongwucheng"
Q45471981	Lmul	"NN"
#   Q45471981: set the nb label
Q45471981	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45471981: set the da label
Q45471981	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45471981: set the sv label
Q45471981	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45471981: set the de label
Q45471981	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45471981: set the es label
Q45471981	Les	"hombre del clan Li, de Longxi Didao"
#   Q45471981: set the it label
Q45471981	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45471981: set the pt label
Q45471981	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45471981: set the ca label
Q45471981	Lca	"home del clan Li, de Longxi Didao"
#   Q45472107 (李 of 隴西狄道): mul label = NN
Q45472107	Lmul	"NN"
#   Q45472107: set the nb label
Q45472107	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45472107: set the da label
Q45472107	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45472107: set the sv label
Q45472107	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45472107: set the de label
Q45472107	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45472107: set the es label
Q45472107	Les	"hombre del clan Li, de Longxi Didao"
#   Q45472107: set the it label
Q45472107	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45472107: set the pt label
Q45472107	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45472107: set the ca label
Q45472107	Lca	"home del clan Li, de Longxi Didao"
#   Q45473385 (李 of 隴西狄道): mul label = NN
Q45473385	Lmul	"NN"
#   Q45473385: set the nb label
Q45473385	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45473385: set the da label
Q45473385	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45473385: set the sv label
Q45473385	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45473385: set the de label
Q45473385	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45473385: set the es label
Q45473385	Les	"hombre del clan Li, de Longxi Didao"
#   Q45473385: set the it label
Q45473385	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45473385: set the pt label
Q45473385	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45473385: set the ca label
Q45473385	Lca	"home del clan Li, de Longxi Didao"
#   Q45474359 (李 of 隴西狄道): mul label = NN
Q45474359	Lmul	"NN"
#   Q45474359: set the nb label
Q45474359	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45474359: set the da label
Q45474359	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45474359: set the sv label
Q45474359	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45474359: set the de label
Q45474359	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45474359: set the es label
Q45474359	Les	"hombre del clan Li, de Longxi Didao"
#   Q45474359: set the it label
Q45474359	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45474359: set the pt label
Q45474359	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45474359: set the ca label
Q45474359	Lca	"home del clan Li, de Longxi Didao"
#   Q45481279 (李 of 隴西狄道): mul label = NN
Q45481279	Lmul	"NN"
#   Q45481279: set the nb label
Q45481279	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45481279: set the da label
Q45481279	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45481279: set the sv label
Q45481279	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45481279: set the de label
Q45481279	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45481279: set the es label
Q45481279	Les	"hombre del clan Li, de Longxi Didao"
#   Q45481279: set the it label
Q45481279	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45481279: set the pt label
Q45481279	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45481279: set the ca label
Q45481279	Lca	"home del clan Li, de Longxi Didao"
Q45484673	Lmul	"NN"
#   Q45484673: set the nb label
Q45484673	Lnb	"mann av Chen-slekten, fra Wuxing Changcheng"
#   Q45484673: set the da label
Q45484673	Lda	"mand af Chen-slægten, fra Wuxing Changcheng"
#   Q45484673: set the sv label
Q45484673	Lsv	"man av Chen-ätten, från Wuxing Changcheng"
#   Q45484673: set the de label
Q45484673	Lde	"Mann des Klans Chen, aus Wuxing Changcheng"
#   Q45484673: set the it label
Q45484673	Lit	"uomo del clan Chen, da Wuxing Changcheng"
#   Q45484673: set the pt label
Q45484673	Lpt	"homem do clã Chen, de Wuxing Changcheng"
#   Q45484673: set the ca label
Q45484673	Lca	"home del clan Chen, de Wuxing Changcheng"
#   Q45484869 (陳 of 昇州江寧): mul label = NN
Q45484869	Lmul	"NN"
#   Q45484869: set the nb label
Q45484869	Lnb	"mann av Chen-slekten, fra Shengzhou Jiangning"
#   Q45484869: set the da label
Q45484869	Lda	"mand af Chen-slægten, fra Shengzhou Jiangning"
#   Q45484869: set the sv label
Q45484869	Lsv	"man av Chen-ätten, från Shengzhou Jiangning"
#   Q45484869: set the de label
Q45484869	Lde	"Mann des Klans Chen, aus Shengzhou Jiangning"
#   Q45484869: set the it label
Q45484869	Lit	"uomo del clan Chen, da Shengzhou Jiangning"
#   Q45484869: set the pt label
Q45484869	Lpt	"homem do clã Chen, de Shengzhou Jiangning"
#   Q45484869: set the ca label
Q45484869	Lca	"home del clan Chen, de Shengzhou Jiangning"
#   Q45484932 (陳 of 昇州江寧): mul label = NN
Q45484932	Lmul	"NN"
#   Q45484932: set the nb label
Q45484932	Lnb	"mann av Chen-slekten, fra Shengzhou Jiangning"
#   Q45484932: set the da label
Q45484932	Lda	"mand af Chen-slægten, fra Shengzhou Jiangning"
#   Q45484932: set the sv label
Q45484932	Lsv	"man av Chen-ätten, från Shengzhou Jiangning"
#   Q45484932: set the de label
Q45484932	Lde	"Mann des Klans Chen, aus Shengzhou Jiangning"
#   Q45484932: set the it label
Q45484932	Lit	"uomo del clan Chen, da Shengzhou Jiangning"
#   Q45484932: set the pt label
Q45484932	Lpt	"homem do clã Chen, de Shengzhou Jiangning"
#   Q45484932: set the ca label
Q45484932	Lca	"home del clan Chen, de Shengzhou Jiangning"
#   Q45484995 (陳 of 昇州江寧): mul label = NN
Q45484995	Lmul	"NN"
#   Q45484995: set the nb label
Q45484995	Lnb	"mann av Chen-slekten, fra Shengzhou Jiangning"
#   Q45484995: set the da label
Q45484995	Lda	"mand af Chen-slægten, fra Shengzhou Jiangning"
#   Q45484995: set the sv label
Q45484995	Lsv	"man av Chen-ätten, från Shengzhou Jiangning"
#   Q45484995: set the de label
Q45484995	Lde	"Mann des Klans Chen, aus Shengzhou Jiangning"
#   Q45484995: set the it label
Q45484995	Lit	"uomo del clan Chen, da Shengzhou Jiangning"
#   Q45484995: set the pt label
Q45484995	Lpt	"homem do clã Chen, de Shengzhou Jiangning"
#   Q45484995: set the ca label
Q45484995	Lca	"home del clan Chen, de Shengzhou Jiangning"
#   Q45485126 (陳 of 京兆長安): mul label = NN
Q45485126	Lmul	"NN"
#   Q45485126: set the nb label
Q45485126	Lnb	"mann av Chen-slekten, fra Jingzhao Chang'an"
#   Q45485126: set the da label
Q45485126	Lda	"mand af Chen-slægten, fra Jingzhao Chang'an"
#   Q45485126: set the sv label
Q45485126	Lsv	"man av Chen-ätten, från Jingzhao Chang'an"
#   Q45485126: set the de label
Q45485126	Lde	"Mann des Klans Chen, aus Jingzhao Chang'an"
#   Q45485126: set the it label
Q45485126	Lit	"uomo del clan Chen, da Jingzhao Chang'an"
#   Q45485126: set the pt label
Q45485126	Lpt	"homem do clã Chen, de Jingzhao Chang'an"
#   Q45485126: set the ca label
Q45485126	Lca	"home del clan Chen, de Jingzhao Chang'an"
#   Q45485317 (陳 of 京兆長安): mul label = NN
Q45485317	Lmul	"NN"
#   Q45485317: set the nb label
Q45485317	Lnb	"mann av Chen-slekten, fra Jingzhao Chang'an"
#   Q45485317: set the da label
Q45485317	Lda	"mand af Chen-slægten, fra Jingzhao Chang'an"
#   Q45485317: set the sv label
Q45485317	Lsv	"man av Chen-ätten, från Jingzhao Chang'an"
#   Q45485317: set the de label
Q45485317	Lde	"Mann des Klans Chen, aus Jingzhao Chang'an"
#   Q45485317: set the it label
Q45485317	Lit	"uomo del clan Chen, da Jingzhao Chang'an"
#   Q45485317: set the pt label
Q45485317	Lpt	"homem do clã Chen, de Jingzhao Chang'an"
#   Q45485317: set the ca label
Q45485317	Lca	"home del clan Chen, de Jingzhao Chang'an"
#   Q45485382 (陳 of 京兆長安): mul label = NN
Q45485382	Lmul	"NN"
#   Q45485382: set the nb label
Q45485382	Lnb	"mann av Chen-slekten, fra Jingzhao Chang'an"
#   Q45485382: set the da label
Q45485382	Lda	"mand af Chen-slægten, fra Jingzhao Chang'an"
#   Q45485382: set the sv label
Q45485382	Lsv	"man av Chen-ätten, från Jingzhao Chang'an"
#   Q45485382: set the de label
Q45485382	Lde	"Mann des Klans Chen, aus Jingzhao Chang'an"
#   Q45485382: set the it label
Q45485382	Lit	"uomo del clan Chen, da Jingzhao Chang'an"
#   Q45485382: set the pt label
Q45485382	Lpt	"homem do clã Chen, de Jingzhao Chang'an"
#   Q45485382: set the ca label
Q45485382	Lca	"home del clan Chen, de Jingzhao Chang'an"
Q45485716	Lmul	"NN"
#   Q45485716: set the nb label
Q45485716	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45485716: set the da label
Q45485716	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45485716: set the sv label
Q45485716	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45485716: set the de label
Q45485716	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45485716: set the it label
Q45485716	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45485716: set the pt label
Q45485716	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45485716: set the ca label
Q45485716	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45486474 (蕭 of ): mul label = NN
Q45486474	Lmul	"NN"
#   Q45486474: set the nb label
Q45486474	Lnb	"mann av Xiao-slekten"
#   Q45486474: set the da label
Q45486474	Lda	"mand af Xiao-slægten"
#   Q45486474: set the sv label
Q45486474	Lsv	"man av Xiao-ätten"
#   Q45486474: set the de label
Q45486474	Lde	"Mann des Klans Xiao"
#   Q45486474: set the it label
Q45486474	Lit	"uomo del clan Xiao"
#   Q45486474: set the pt label
Q45486474	Lpt	"homem do clã Xiao"
#   Q45486474: set the ca label
Q45486474	Lca	"home del clan Xiao"
#   Q45486525 (陳 of 湖州長城): mul label = NN
Q45486525	Lmul	"NN"
#   Q45486525: set the nb label
Q45486525	Lnb	"mann av Chen-slekten, fra Huzhou Changcheng"
#   Q45486525: set the da label
Q45486525	Lda	"mand af Chen-slægten, fra Huzhou Changcheng"
#   Q45486525: set the sv label
Q45486525	Lsv	"man av Chen-ätten, från Huzhou Changcheng"
#   Q45486525: set the de label
Q45486525	Lde	"Mann des Klans Chen, aus Huzhou Changcheng"
#   Q45486525: set the it label
Q45486525	Lit	"uomo del clan Chen, da Huzhou Changcheng"
#   Q45486525: set the pt label
Q45486525	Lpt	"homem do clã Chen, de Huzhou Changcheng"
#   Q45486525: set the ca label
Q45486525	Lca	"home del clan Chen, de Huzhou Changcheng"
#   Q45486588 (陳 of 湖州長城): mul label = NN
Q45486588	Lmul	"NN"
#   Q45486588: set the nb label
Q45486588	Lnb	"mann av Chen-slekten, fra Huzhou Changcheng"
#   Q45486588: set the da label
Q45486588	Lda	"mand af Chen-slægten, fra Huzhou Changcheng"
#   Q45486588: set the sv label
Q45486588	Lsv	"man av Chen-ätten, från Huzhou Changcheng"
#   Q45486588: set the de label
Q45486588	Lde	"Mann des Klans Chen, aus Huzhou Changcheng"
#   Q45486588: set the it label
Q45486588	Lit	"uomo del clan Chen, da Huzhou Changcheng"
#   Q45486588: set the pt label
Q45486588	Lpt	"homem do clã Chen, de Huzhou Changcheng"
#   Q45486588: set the ca label
Q45486588	Lca	"home del clan Chen, de Huzhou Changcheng"
#   Q45486909 (陳 of 湖州長城): mul label = NN
Q45486909	Lmul	"NN"
#   Q45486909: set the nb label
Q45486909	Lnb	"mann av Chen-slekten, fra Huzhou Changcheng"
#   Q45486909: set the da label
Q45486909	Lda	"mand af Chen-slægten, fra Huzhou Changcheng"
#   Q45486909: set the sv label
Q45486909	Lsv	"man av Chen-ätten, från Huzhou Changcheng"
#   Q45486909: set the de label
Q45486909	Lde	"Mann des Klans Chen, aus Huzhou Changcheng"
#   Q45486909: set the it label
Q45486909	Lit	"uomo del clan Chen, da Huzhou Changcheng"
#   Q45486909: set the pt label
Q45486909	Lpt	"homem do clã Chen, de Huzhou Changcheng"
#   Q45486909: set the ca label
Q45486909	Lca	"home del clan Chen, de Huzhou Changcheng"
Q45501359	Lmul	"NN"
#   Q45501359: set the nb label
Q45501359	Lnb	"mann av Yang-slekten, fra Hongnong Huayin"
#   Q45501359: set the da label
Q45501359	Lda	"mand af Yang-slægten, fra Hongnong Huayin"
#   Q45501359: set the sv label
Q45501359	Lsv	"man av Yang-ätten, från Hongnong Huayin"
#   Q45501359: set the de label
Q45501359	Lde	"Mann des Klans Yang, aus Hongnong Huayin"
#   Q45501359: set the it label
Q45501359	Lit	"uomo del clan Yang, da Hongnong Huayin"
#   Q45501359: set the pt label
Q45501359	Lpt	"homem do clã Yang, de Hongnong Huayin"
#   Q45501359: set the ca label
Q45501359	Lca	"home del clan Yang, de Hongnong Huayin"
#   Q45501424 (楊 of 弘農華陰): mul label = NN
Q45501424	Lmul	"NN"
#   Q45501424: set the nb label
Q45501424	Lnb	"mann av Yang-slekten, fra Hongnong Huayin"
#   Q45501424: set the da label
Q45501424	Lda	"mand af Yang-slægten, fra Hongnong Huayin"
#   Q45501424: set the sv label
Q45501424	Lsv	"man av Yang-ätten, från Hongnong Huayin"
#   Q45501424: set the de label
Q45501424	Lde	"Mann des Klans Yang, aus Hongnong Huayin"
#   Q45501424: set the it label
Q45501424	Lit	"uomo del clan Yang, da Hongnong Huayin"
#   Q45501424: set the pt label
Q45501424	Lpt	"homem do clã Yang, de Hongnong Huayin"
#   Q45501424: set the ca label
Q45501424	Lca	"home del clan Yang, de Hongnong Huayin"
Q45502705	Lmul	"NN"
#   Q45502705: set the nb label
Q45502705	Lnb	"mann av Yang-slekten, fra Hongnong Huayin"
#   Q45502705: set the da label
Q45502705	Lda	"mand af Yang-slægten, fra Hongnong Huayin"
#   Q45502705: set the sv label
Q45502705	Lsv	"man av Yang-ätten, från Hongnong Huayin"
#   Q45502705: set the de label
Q45502705	Lde	"Mann des Klans Yang, aus Hongnong Huayin"
#   Q45502705: set the it label
Q45502705	Lit	"uomo del clan Yang, da Hongnong Huayin"
#   Q45502705: set the pt label
Q45502705	Lpt	"homem do clã Yang, de Hongnong Huayin"
#   Q45502705: set the ca label
Q45502705	Lca	"home del clan Yang, de Hongnong Huayin"
#   Q45503478 (楊 of 弘農華陰): mul label = NN
Q45503478	Lmul	"NN"
#   Q45503478: set the nb label
Q45503478	Lnb	"mann av Yang-slekten, fra Hongnong Huayin"
#   Q45503478: set the da label
Q45503478	Lda	"mand af Yang-slægten, fra Hongnong Huayin"
#   Q45503478: set the sv label
Q45503478	Lsv	"man av Yang-ätten, från Hongnong Huayin"
#   Q45503478: set the de label
Q45503478	Lde	"Mann des Klans Yang, aus Hongnong Huayin"
#   Q45503478: set the it label
Q45503478	Lit	"uomo del clan Yang, da Hongnong Huayin"
#   Q45503478: set the pt label
Q45503478	Lpt	"homem do clã Yang, de Hongnong Huayin"
#   Q45503478: set the ca label
Q45503478	Lca	"home del clan Yang, de Hongnong Huayin"
#   Q45503541 (楊 of 弘農華陰): mul label = NN
Q45503541	Lmul	"NN"
#   Q45503541: set the nb label
Q45503541	Lnb	"mann av Yang-slekten, fra Hongnong Huayin"
#   Q45503541: set the da label
Q45503541	Lda	"mand af Yang-slægten, fra Hongnong Huayin"
#   Q45503541: set the sv label
Q45503541	Lsv	"man av Yang-ätten, från Hongnong Huayin"
#   Q45503541: set the de label
Q45503541	Lde	"Mann des Klans Yang, aus Hongnong Huayin"
#   Q45503541: set the it label
Q45503541	Lit	"uomo del clan Yang, da Hongnong Huayin"
#   Q45503541: set the pt label
Q45503541	Lpt	"homem do clã Yang, de Hongnong Huayin"
#   Q45503541: set the ca label
Q45503541	Lca	"home del clan Yang, de Hongnong Huayin"
#   Q45507781 (柳 of 河東解縣): mul label = NN
Q45507781	Lmul	"NN"
#   Q45507781: set the nb label
Q45507781	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45507781: set the da label
Q45507781	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45507781: set the sv label
Q45507781	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45507781: set the de label
Q45507781	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45507781: set the it label
Q45507781	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45507781: set the pt label
Q45507781	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45507781: set the ca label
Q45507781	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45508685 (楊 of 弘農華陰): mul label = NN
Q45508685	Lmul	"NN"
#   Q45508685: set the nb label
Q45508685	Lnb	"mann av Yang-slekten, fra Hongnong Huayin"
#   Q45508685: set the da label
Q45508685	Lda	"mand af Yang-slægten, fra Hongnong Huayin"
#   Q45508685: set the sv label
Q45508685	Lsv	"man av Yang-ätten, från Hongnong Huayin"
#   Q45508685: set the de label
Q45508685	Lde	"Mann des Klans Yang, aus Hongnong Huayin"
#   Q45508685: set the it label
Q45508685	Lit	"uomo del clan Yang, da Hongnong Huayin"
#   Q45508685: set the pt label
Q45508685	Lpt	"homem do clã Yang, de Hongnong Huayin"
#   Q45508685: set the ca label
Q45508685	Lca	"home del clan Yang, de Hongnong Huayin"
#   Q45508942 (楊 of 弘農華陰): mul label = NN
Q45508942	Lmul	"NN"
#   Q45508942: set the nb label
Q45508942	Lnb	"mann av Yang-slekten, fra Hongnong Huayin"
#   Q45508942: set the da label
Q45508942	Lda	"mand af Yang-slægten, fra Hongnong Huayin"
#   Q45508942: set the sv label
Q45508942	Lsv	"man av Yang-ätten, från Hongnong Huayin"
#   Q45508942: set the de label
Q45508942	Lde	"Mann des Klans Yang, aus Hongnong Huayin"
#   Q45508942: set the it label
Q45508942	Lit	"uomo del clan Yang, da Hongnong Huayin"
#   Q45508942: set the pt label
Q45508942	Lpt	"homem do clã Yang, de Hongnong Huayin"
#   Q45508942: set the ca label
Q45508942	Lca	"home del clan Yang, de Hongnong Huayin"
#   Q45509891 (楊 of 弘農華陰): mul label = NN
Q45509891	Lmul	"NN"
#   Q45509891: set the nb label
Q45509891	Lnb	"mann av Yang-slekten, fra Hongnong Huayin"
#   Q45509891: set the da label
Q45509891	Lda	"mand af Yang-slægten, fra Hongnong Huayin"
#   Q45509891: set the sv label
Q45509891	Lsv	"man av Yang-ätten, från Hongnong Huayin"
#   Q45509891: set the de label
Q45509891	Lde	"Mann des Klans Yang, aus Hongnong Huayin"
#   Q45509891: set the it label
Q45509891	Lit	"uomo del clan Yang, da Hongnong Huayin"
#   Q45509891: set the pt label
Q45509891	Lpt	"homem do clã Yang, de Hongnong Huayin"
#   Q45509891: set the ca label
Q45509891	Lca	"home del clan Yang, de Hongnong Huayin"
#   Q45510761 (柳 of 河東解縣): mul label = NN
Q45510761	Lmul	"NN"
#   Q45510761: set the nb label
Q45510761	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45510761: set the da label
Q45510761	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45510761: set the sv label
Q45510761	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45510761: set the de label
Q45510761	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45510761: set the it label
Q45510761	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45510761: set the pt label
Q45510761	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45510761: set the ca label
Q45510761	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45510826 (柳 of 河東解縣): mul label = NN
Q45510826	Lmul	"NN"
#   Q45510826: set the nb label
Q45510826	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45510826: set the da label
Q45510826	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45510826: set the sv label
Q45510826	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45510826: set the de label
Q45510826	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45510826: set the it label
Q45510826	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45510826: set the pt label
Q45510826	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45510826: set the ca label
Q45510826	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45510888 (柳 of 河東解縣): mul label = NN
Q45510888	Lmul	"NN"
#   Q45510888: set the nb label
Q45510888	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45510888: set the da label
Q45510888	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45510888: set the sv label
Q45510888	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45510888: set the de label
Q45510888	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45510888: set the it label
Q45510888	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45510888: set the pt label
Q45510888	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45510888: set the ca label
Q45510888	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45511272 (柳 of 河東解縣): mul label = NN
Q45511272	Lmul	"NN"
#   Q45511272: set the nb label
Q45511272	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45511272: set the da label
Q45511272	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45511272: set the sv label
Q45511272	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45511272: set the de label
Q45511272	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45511272: set the it label
Q45511272	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45511272: set the pt label
Q45511272	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45511272: set the ca label
Q45511272	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45511461 (柳 of 河東解縣): mul label = NN
Q45511461	Lmul	"NN"
#   Q45511461: set the nb label
Q45511461	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45511461: set the da label
Q45511461	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45511461: set the sv label
Q45511461	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45511461: set the de label
Q45511461	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45511461: set the it label
Q45511461	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45511461: set the pt label
Q45511461	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45511461: set the ca label
Q45511461	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45511905 (柳 of 河東解縣): mul label = NN
Q45511905	Lmul	"NN"
#   Q45511905: set the nb label
Q45511905	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45511905: set the da label
Q45511905	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45511905: set the sv label
Q45511905	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45511905: set the de label
Q45511905	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45511905: set the it label
Q45511905	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45511905: set the pt label
Q45511905	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45511905: set the ca label
Q45511905	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45512915 (柳 of 河東解縣): mul label = NN
Q45512915	Lmul	"NN"
#   Q45512915: set the nb label
Q45512915	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45512915: set the da label
Q45512915	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45512915: set the sv label
Q45512915	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45512915: set the de label
Q45512915	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45512915: set the it label
Q45512915	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45512915: set the pt label
Q45512915	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45512915: set the ca label
Q45512915	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45513489 (柳 of 河東解縣): mul label = NN
Q45513489	Lmul	"NN"
#   Q45513489: set the nb label
Q45513489	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45513489: set the da label
Q45513489	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45513489: set the sv label
Q45513489	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45513489: set the de label
Q45513489	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45513489: set the it label
Q45513489	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45513489: set the pt label
Q45513489	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45513489: set the ca label
Q45513489	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45513552 (柳 of 河東解縣): mul label = NN
Q45513552	Lmul	"NN"
#   Q45513552: set the nb label
Q45513552	Lnb	"mann av Liu-slekten, fra Hedong Jiexian"
#   Q45513552: set the da label
Q45513552	Lda	"mand af Liu-slægten, fra Hedong Jiexian"
#   Q45513552: set the sv label
Q45513552	Lsv	"man av Liu-ätten, från Hedong Jiexian"
#   Q45513552: set the de label
Q45513552	Lde	"Mann des Klans Liu, aus Hedong Jiexian"
#   Q45513552: set the it label
Q45513552	Lit	"uomo del clan Liu, da Hedong Jiexian"
#   Q45513552: set the pt label
Q45513552	Lpt	"homem do clã Liu, de Hedong Jiexian"
#   Q45513552: set the ca label
Q45513552	Lca	"home del clan Liu, de Hedong Jiexian"
#   Q45517450 (房 of 齊州臨淄): mul label = NN
Q45517450	Lmul	"NN"
#   Q45517450: set the nb label
Q45517450	Lnb	"mann av Fang-slekten, fra Qizhou Linzi"
#   Q45517450: set the da label
Q45517450	Lda	"mand af Fang-slægten, fra Qizhou Linzi"
#   Q45517450: set the sv label
Q45517450	Lsv	"man av Fang-ätten, från Qizhou Linzi"
#   Q45517450: set the de label
Q45517450	Lde	"Mann des Klans Fang, aus Qizhou Linzi"
#   Q45517450: set the it label
Q45517450	Lit	"uomo del clan Fang, da Qizhou Linzi"
#   Q45517450: set the pt label
Q45517450	Lpt	"homem do clã Fang, de Qizhou Linzi"
#   Q45517450: set the ca label
Q45517450	Lca	"home del clan Fang, de Qizhou Linzi"
#   Q45517515 (房 of 齊州臨淄): mul label = NN
Q45517515	Lmul	"NN"
#   Q45517515: set the nb label
Q45517515	Lnb	"mann av Fang-slekten, fra Qizhou Linzi"
#   Q45517515: set the da label
Q45517515	Lda	"mand af Fang-slægten, fra Qizhou Linzi"
#   Q45517515: set the sv label
Q45517515	Lsv	"man av Fang-ätten, från Qizhou Linzi"
#   Q45517515: set the de label
Q45517515	Lde	"Mann des Klans Fang, aus Qizhou Linzi"
#   Q45517515: set the it label
Q45517515	Lit	"uomo del clan Fang, da Qizhou Linzi"
#   Q45517515: set the pt label
Q45517515	Lpt	"homem do clã Fang, de Qizhou Linzi"
#   Q45517515: set the ca label
Q45517515	Lca	"home del clan Fang, de Qizhou Linzi"
#   Q45517579 (房 of 齊州臨淄): mul label = NN
Q45517579	Lmul	"NN"
#   Q45517579: set the nb label
Q45517579	Lnb	"mann av Fang-slekten, fra Qizhou Linzi"
#   Q45517579: set the da label
Q45517579	Lda	"mand af Fang-slægten, fra Qizhou Linzi"
#   Q45517579: set the sv label
Q45517579	Lsv	"man av Fang-ätten, från Qizhou Linzi"
#   Q45517579: set the de label
Q45517579	Lde	"Mann des Klans Fang, aus Qizhou Linzi"
#   Q45517579: set the it label
Q45517579	Lit	"uomo del clan Fang, da Qizhou Linzi"
#   Q45517579: set the pt label
Q45517579	Lpt	"homem do clã Fang, de Qizhou Linzi"
#   Q45517579: set the ca label
Q45517579	Lca	"home del clan Fang, de Qizhou Linzi"
#   Q45517644 (房 of 齊州臨淄): mul label = NN
Q45517644	Lmul	"NN"
#   Q45517644: set the nb label
Q45517644	Lnb	"mann av Fang-slekten, fra Qizhou Linzi"
#   Q45517644: set the da label
Q45517644	Lda	"mand af Fang-slægten, fra Qizhou Linzi"
#   Q45517644: set the sv label
Q45517644	Lsv	"man av Fang-ätten, från Qizhou Linzi"
#   Q45517644: set the de label
Q45517644	Lde	"Mann des Klans Fang, aus Qizhou Linzi"
#   Q45517644: set the it label
Q45517644	Lit	"uomo del clan Fang, da Qizhou Linzi"
#   Q45517644: set the pt label
Q45517644	Lpt	"homem do clã Fang, de Qizhou Linzi"
#   Q45517644: set the ca label
Q45517644	Lca	"home del clan Fang, de Qizhou Linzi"
#   Q45517670 (李 of 隴西狄道): mul label = NN
Q45517670	Lmul	"NN"
#   Q45517670: set the nb label
Q45517670	Lnb	"kvinne av Li-slekten, fra Longxi Didao"
#   Q45517670: set the da label
Q45517670	Lda	"kvinde af Li-slægten, fra Longxi Didao"
#   Q45517670: set the sv label
Q45517670	Lsv	"kvinna av Li-ätten, från Longxi Didao"
#   Q45517670: set the de label
Q45517670	Lde	"Frau des Klans Li, aus Longxi Didao"
#   Q45517670: set the es label
Q45517670	Les	"mujer del clan Li, de Longxi Didao"
#   Q45517670: set the it label
Q45517670	Lit	"donna del clan Li, da Longxi Didao"
#   Q45517670: set the pt label
Q45517670	Lpt	"mulher do clã Li, de Longxi Didao"
#   Q45517670: set the ca label
Q45517670	Lca	"dona del clan Li, de Longxi Didao"
#   Q45518351 (房 of 齊州臨淄): mul label = NN
Q45518351	Lmul	"NN"
#   Q45518351: set the nb label
Q45518351	Lnb	"mann av Fang-slekten, fra Qizhou Linzi"
#   Q45518351: set the da label
Q45518351	Lda	"mand af Fang-slægten, fra Qizhou Linzi"
#   Q45518351: set the sv label
Q45518351	Lsv	"man av Fang-ätten, från Qizhou Linzi"
#   Q45518351: set the de label
Q45518351	Lde	"Mann des Klans Fang, aus Qizhou Linzi"
#   Q45518351: set the it label
Q45518351	Lit	"uomo del clan Fang, da Qizhou Linzi"
#   Q45518351: set the pt label
Q45518351	Lpt	"homem do clã Fang, de Qizhou Linzi"
#   Q45518351: set the ca label
Q45518351	Lca	"home del clan Fang, de Qizhou Linzi"
#   Q45518415 (房 of 齊州臨淄): mul label = NN
Q45518415	Lmul	"NN"
#   Q45518415: set the nb label
Q45518415	Lnb	"mann av Fang-slekten, fra Qizhou Linzi"
#   Q45518415: set the da label
Q45518415	Lda	"mand af Fang-slægten, fra Qizhou Linzi"
#   Q45518415: set the sv label
Q45518415	Lsv	"man av Fang-ätten, från Qizhou Linzi"
#   Q45518415: set the de label
Q45518415	Lde	"Mann des Klans Fang, aus Qizhou Linzi"
#   Q45518415: set the it label
Q45518415	Lit	"uomo del clan Fang, da Qizhou Linzi"
#   Q45518415: set the pt label
Q45518415	Lpt	"homem do clã Fang, de Qizhou Linzi"
#   Q45518415: set the ca label
Q45518415	Lca	"home del clan Fang, de Qizhou Linzi"
#   Q45521650 (李 of 隴西狄道): mul label = NN
Q45521650	Lmul	"NN"
#   Q45521650: set the nb label
Q45521650	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45521650: set the da label
Q45521650	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45521650: set the sv label
Q45521650	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45521650: set the de label
Q45521650	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45521650: set the es label
Q45521650	Les	"hombre del clan Li, de Longxi Didao"
#   Q45521650: set the it label
Q45521650	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45521650: set the pt label
Q45521650	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45521650: set the ca label
Q45521650	Lca	"home del clan Li, de Longxi Didao"
#   Q45534434 (李 of 隴西狄道): mul label = NN
Q45534434	Lmul	"NN"
#   Q45534434: set the nb label
Q45534434	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45534434: set the da label
Q45534434	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45534434: set the sv label
Q45534434	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45534434: set the de label
Q45534434	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45534434: set the es label
Q45534434	Les	"hombre del clan Li, de Longxi Didao"
#   Q45534434: set the it label
Q45534434	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45534434: set the pt label
Q45534434	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45534434: set the ca label
Q45534434	Lca	"home del clan Li, de Longxi Didao"
#   Q45534750 (鄭 of 鄭州榮澤): mul label = NN
Q45534750	Lmul	"NN"
#   Q45534750: set the nb label
Q45534750	Lnb	"mann av Zheng-slekten, fra Zhengzhou Rongze"
#   Q45534750: set the da label
Q45534750	Lda	"mand af Zheng-slægten, fra Zhengzhou Rongze"
#   Q45534750: set the sv label
Q45534750	Lsv	"man av Zheng-ätten, från Zhengzhou Rongze"
#   Q45534750: set the de label
Q45534750	Lde	"Mann des Klans Zheng, aus Zhengzhou Rongze"
#   Q45534750: set the it label
Q45534750	Lit	"uomo del clan Zheng, da Zhengzhou Rongze"
#   Q45534750: set the pt label
Q45534750	Lpt	"homem do clã Zheng, de Zhengzhou Rongze"
#   Q45534750: set the ca label
Q45534750	Lca	"home del clan Zheng, de Zhengzhou Rongze"
#   Q45536767 (杜 of 京兆杜陵): mul label = NN
Q45536767	Lmul	"NN"
#   Q45536767: set the nb label
Q45536767	Lnb	"mann av Du-slekten, fra Jingzhao Duling"
#   Q45536767: set the da label
Q45536767	Lda	"mand af Du-slægten, fra Jingzhao Duling"
#   Q45536767: set the sv label
Q45536767	Lsv	"man av Du-ätten, från Jingzhao Duling"
#   Q45536767: set the de label
Q45536767	Lde	"Mann des Klans Du, aus Jingzhao Duling"
#   Q45536767: set the es label
Q45536767	Les	"hombre del clan Du, de Jingzhao Duling"
#   Q45536767: set the it label
Q45536767	Lit	"uomo del clan Du, da Jingzhao Duling"
#   Q45536767: set the pt label
Q45536767	Lpt	"homem do clã Du, de Jingzhao Duling"
#   Q45536767: set the ca label
Q45536767	Lca	"home del clan Du, de Jingzhao Duling"
#   Q45536832 (杜 of 京兆杜陵): mul label = NN
Q45536832	Lmul	"NN"
#   Q45536832: set the nb label
Q45536832	Lnb	"mann av Du-slekten, fra Jingzhao Duling"
#   Q45536832: set the da label
Q45536832	Lda	"mand af Du-slægten, fra Jingzhao Duling"
#   Q45536832: set the sv label
Q45536832	Lsv	"man av Du-ätten, från Jingzhao Duling"
#   Q45536832: set the de label
Q45536832	Lde	"Mann des Klans Du, aus Jingzhao Duling"
#   Q45536832: set the es label
Q45536832	Les	"hombre del clan Du, de Jingzhao Duling"
#   Q45536832: set the it label
Q45536832	Lit	"uomo del clan Du, da Jingzhao Duling"
#   Q45536832: set the pt label
Q45536832	Lpt	"homem do clã Du, de Jingzhao Duling"
#   Q45536832: set the ca label
Q45536832	Lca	"home del clan Du, de Jingzhao Duling"
#   Q45541151 (李 of 隴西狄道): mul label = NN
Q45541151	Lmul	"NN"
#   Q45541151: set the nb label
Q45541151	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45541151: set the da label
Q45541151	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45541151: set the sv label
Q45541151	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45541151: set the de label
Q45541151	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45541151: set the es label
Q45541151	Les	"hombre del clan Li, de Longxi Didao"
#   Q45541151: set the it label
Q45541151	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45541151: set the pt label
Q45541151	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45541151: set the ca label
Q45541151	Lca	"home del clan Li, de Longxi Didao"
#   Q45542682 (李 of 隴西狄道): mul label = NN
Q45542682	Lmul	"NN"
#   Q45542682: set the nb label
Q45542682	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45542682: set the da label
Q45542682	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45542682: set the sv label
Q45542682	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45542682: set the de label
Q45542682	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45542682: set the es label
Q45542682	Les	"hombre del clan Li, de Longxi Didao"
#   Q45542682: set the it label
Q45542682	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45542682: set the pt label
Q45542682	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45542682: set the ca label
Q45542682	Lca	"home del clan Li, de Longxi Didao"
#   Q45544329 (李 of 隴西狄道): mul label = NN
Q45544329	Lmul	"NN"
#   Q45544329: set the nb label
Q45544329	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45544329: set the da label
Q45544329	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45544329: set the sv label
Q45544329	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45544329: set the de label
Q45544329	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45544329: set the es label
Q45544329	Les	"hombre del clan Li, de Longxi Didao"
#   Q45544329: set the it label
Q45544329	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45544329: set the pt label
Q45544329	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45544329: set the ca label
Q45544329	Lca	"home del clan Li, de Longxi Didao"
#   Q45553927 (李 of 京兆長安): mul label = NN
Q45553927	Lmul	"NN"
#   Q45553927: set the nb label
Q45553927	Lnb	"mann av Li-slekten, fra Jingzhao Chang'an"
#   Q45553927: set the da label
Q45553927	Lda	"mand af Li-slægten, fra Jingzhao Chang'an"
#   Q45553927: set the sv label
Q45553927	Lsv	"man av Li-ätten, från Jingzhao Chang'an"
#   Q45553927: set the de label
Q45553927	Lde	"Mann des Klans Li, aus Jingzhao Chang'an"
#   Q45553927: set the es label
Q45553927	Les	"hombre del clan Li, de Jingzhao Chang'an"
#   Q45553927: set the it label
Q45553927	Lit	"uomo del clan Li, da Jingzhao Chang'an"
#   Q45553927: set the pt label
Q45553927	Lpt	"homem do clã Li, de Jingzhao Chang'an"
#   Q45553927: set the ca label
Q45553927	Lca	"home del clan Li, de Jingzhao Chang'an"
#   Q45556055 (李 of 河南洛陽): mul label = NN
Q45556055	Lmul	"NN"
#   Q45556055: set the nb label
Q45556055	Lnb	"mann av Li-slekten, fra Henan Luoyang"
#   Q45556055: set the da label
Q45556055	Lda	"mand af Li-slægten, fra Henan Luoyang"
#   Q45556055: set the sv label
Q45556055	Lsv	"man av Li-ätten, från Henan Luoyang"
#   Q45556055: set the de label
Q45556055	Lde	"Mann des Klans Li, aus Henan Luoyang"
#   Q45556055: set the es label
Q45556055	Les	"hombre del clan Li, de Henan Luoyang"
#   Q45556055: set the it label
Q45556055	Lit	"uomo del clan Li, da Henan Luoyang"
#   Q45556055: set the pt label
Q45556055	Lpt	"homem do clã Li, de Henan Luoyang"
#   Q45556055: set the ca label
Q45556055	Lca	"home del clan Li, de Henan Luoyang"
#   Q45557842 (崔 of 貝州清河): mul label = NN
Q45557842	Lmul	"NN"
#   Q45557842: set the nb label
Q45557842	Lnb	"mann av Cui-slekten, fra Beizhou Qinghe"
#   Q45557842: set the da label
Q45557842	Lda	"mand af Cui-slægten, fra Beizhou Qinghe"
#   Q45557842: set the sv label
Q45557842	Lsv	"man av Cui-ätten, från Beizhou Qinghe"
#   Q45557842: set the de label
Q45557842	Lde	"Mann des Klans Cui, aus Beizhou Qinghe"
#   Q45557842: set the it label
Q45557842	Lit	"uomo del clan Cui, da Beizhou Qinghe"
#   Q45557842: set the pt label
Q45557842	Lpt	"homem do clã Cui, de Beizhou Qinghe"
#   Q45557842: set the ca label
Q45557842	Lca	"home del clan Cui, de Beizhou Qinghe"
#   Q45562647 (裴 of 京兆萬年): mul label = NN
Q45562647	Lmul	"NN"
#   Q45562647: set the nb label
Q45562647	Lnb	"mann av Pei-slekten, fra Jingzhao Wannian"
#   Q45562647: set the da label
Q45562647	Lda	"mand af Pei-slægten, fra Jingzhao Wannian"
#   Q45562647: set the sv label
Q45562647	Lsv	"man av Pei-ätten, från Jingzhao Wannian"
#   Q45562647: set the de label
Q45562647	Lde	"Mann des Klans Pei, aus Jingzhao Wannian"
#   Q45562647: set the it label
Q45562647	Lit	"uomo del clan Pei, da Jingzhao Wannian"
#   Q45562647: set the pt label
Q45562647	Lpt	"homem do clã Pei, de Jingzhao Wannian"
#   Q45562647: set the ca label
Q45562647	Lca	"home del clan Pei, de Jingzhao Wannian"
#   Q45562711 (裴 of 河東聞喜): mul label = NN
Q45562711	Lmul	"NN"
#   Q45562711: set the nb label
Q45562711	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45562711: set the da label
Q45562711	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45562711: set the sv label
Q45562711	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45562711: set the de label
Q45562711	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45562711: set the it label
Q45562711	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45562711: set the pt label
Q45562711	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45562711: set the ca label
Q45562711	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45562775 (裴 of 河東聞喜): mul label = NN
Q45562775	Lmul	"NN"
#   Q45562775: set the nb label
Q45562775	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45562775: set the da label
Q45562775	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45562775: set the sv label
Q45562775	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45562775: set the de label
Q45562775	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45562775: set the it label
Q45562775	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45562775: set the pt label
Q45562775	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45562775: set the ca label
Q45562775	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45570419 (李 of 京兆萬年): mul label = NN
Q45570419	Lmul	"NN"
#   Q45570419: set the nb label
Q45570419	Lnb	"mann av Li-slekten, fra Jingzhao Wannian"
#   Q45570419: set the da label
Q45570419	Lda	"mand af Li-slægten, fra Jingzhao Wannian"
#   Q45570419: set the sv label
Q45570419	Lsv	"man av Li-ätten, från Jingzhao Wannian"
#   Q45570419: set the de label
Q45570419	Lde	"Mann des Klans Li, aus Jingzhao Wannian"
#   Q45570419: set the es label
Q45570419	Les	"hombre del clan Li, de Jingzhao Wannian"
#   Q45570419: set the it label
Q45570419	Lit	"uomo del clan Li, da Jingzhao Wannian"
#   Q45570419: set the pt label
Q45570419	Lpt	"homem do clã Li, de Jingzhao Wannian"
#   Q45570419: set the ca label
Q45570419	Lca	"home del clan Li, de Jingzhao Wannian"
#   Q45570482 (李 of 京兆萬年): mul label = NN
Q45570482	Lmul	"NN"
#   Q45570482: set the nb label
Q45570482	Lnb	"mann av Li-slekten, fra Jingzhao Wannian"
#   Q45570482: set the da label
Q45570482	Lda	"mand af Li-slægten, fra Jingzhao Wannian"
#   Q45570482: set the sv label
Q45570482	Lsv	"man av Li-ätten, från Jingzhao Wannian"
#   Q45570482: set the de label
Q45570482	Lde	"Mann des Klans Li, aus Jingzhao Wannian"
#   Q45570482: set the es label
Q45570482	Les	"hombre del clan Li, de Jingzhao Wannian"
#   Q45570482: set the it label
Q45570482	Lit	"uomo del clan Li, da Jingzhao Wannian"
#   Q45570482: set the pt label
Q45570482	Lpt	"homem do clã Li, de Jingzhao Wannian"
#   Q45570482: set the ca label
Q45570482	Lca	"home del clan Li, de Jingzhao Wannian"
#   Q45574741 (李 of 趙州贊皇): mul label = NN
Q45574741	Lmul	"NN"
#   Q45574741: set the nb label
Q45574741	Lnb	"mann av Li-slekten, fra Zhaozhou Zanhuang"
#   Q45574741: set the da label
Q45574741	Lda	"mand af Li-slægten, fra Zhaozhou Zanhuang"
#   Q45574741: set the sv label
Q45574741	Lsv	"man av Li-ätten, från Zhaozhou Zanhuang"
#   Q45574741: set the de label
Q45574741	Lde	"Mann des Klans Li, aus Zhaozhou Zanhuang"
#   Q45574741: set the es label
Q45574741	Les	"hombre del clan Li, de Zhaozhou Zanhuang"
#   Q45574741: set the it label
Q45574741	Lit	"uomo del clan Li, da Zhaozhou Zanhuang"
#   Q45574741: set the pt label
Q45574741	Lpt	"homem do clã Li, de Zhaozhou Zanhuang"
#   Q45574741: set the ca label
Q45574741	Lca	"home del clan Li, de Zhaozhou Zanhuang"
#   Q45574802 (李 of 趙州贊皇): mul label = NN
Q45574802	Lmul	"NN"
#   Q45574802: set the nb label
Q45574802	Lnb	"mann av Li-slekten, fra Zhaozhou Zanhuang"
#   Q45574802: set the da label
Q45574802	Lda	"mand af Li-slægten, fra Zhaozhou Zanhuang"
#   Q45574802: set the sv label
Q45574802	Lsv	"man av Li-ätten, från Zhaozhou Zanhuang"
#   Q45574802: set the de label
Q45574802	Lde	"Mann des Klans Li, aus Zhaozhou Zanhuang"
#   Q45574802: set the es label
Q45574802	Les	"hombre del clan Li, de Zhaozhou Zanhuang"
#   Q45574802: set the it label
Q45574802	Lit	"uomo del clan Li, da Zhaozhou Zanhuang"
#   Q45574802: set the pt label
Q45574802	Lpt	"homem do clã Li, de Zhaozhou Zanhuang"
#   Q45574802: set the ca label
Q45574802	Lca	"home del clan Li, de Zhaozhou Zanhuang"
#   Q45583513 (鄭 of 滎陽開封): mul label = NN
Q45583513	Lmul	"NN"
#   Q45583513: set the nb label
Q45583513	Lnb	"mann av Zheng-slekten, fra Xingyang Kaifeng"
#   Q45583513: set the da label
Q45583513	Lda	"mand af Zheng-slægten, fra Xingyang Kaifeng"
#   Q45583513: set the sv label
Q45583513	Lsv	"man av Zheng-ätten, från Xingyang Kaifeng"
#   Q45583513: set the de label
Q45583513	Lde	"Mann des Klans Zheng, aus Xingyang Kaifeng"
#   Q45583513: set the it label
Q45583513	Lit	"uomo del clan Zheng, da Xingyang Kaifeng"
#   Q45583513: set the pt label
Q45583513	Lpt	"homem do clã Zheng, de Xingyang Kaifeng"
#   Q45583513: set the ca label
Q45583513	Lca	"home del clan Zheng, de Xingyang Kaifeng"
#   Q45600896 (陸 of 吳郡吳縣): mul label = NN
Q45600896	Lmul	"NN"
#   Q45600896: set the nb label
Q45600896	Lnb	"mann av Lu-slekten, fra Wujun Wuxian"
#   Q45600896: set the da label
Q45600896	Lda	"mand af Lu-slægten, fra Wujun Wuxian"
#   Q45600896: set the sv label
Q45600896	Lsv	"man av Lu-ätten, från Wujun Wuxian"
#   Q45600896: set the de label
Q45600896	Lde	"Mann des Klans Lu, aus Wujun Wuxian"
#   Q45600896: set the es label
Q45600896	Les	"hombre del clan Lu, de Wujun Wuxian"
#   Q45600896: set the it label
Q45600896	Lit	"uomo del clan Lu, da Wujun Wuxian"
#   Q45600896: set the pt label
Q45600896	Lpt	"homem do clã Lu, de Wujun Wuxian"
#   Q45600896: set the ca label
Q45600896	Lca	"home del clan Lu, de Wujun Wuxian"
#   Q45602475 (李 of 京兆長安): mul label = NN
Q45602475	Lmul	"NN"
#   Q45602475: set the nb label
Q45602475	Lnb	"mann av Li-slekten, fra Jingzhao Chang'an"
#   Q45602475: set the da label
Q45602475	Lda	"mand af Li-slægten, fra Jingzhao Chang'an"
#   Q45602475: set the sv label
Q45602475	Lsv	"man av Li-ätten, från Jingzhao Chang'an"
#   Q45602475: set the de label
Q45602475	Lde	"Mann des Klans Li, aus Jingzhao Chang'an"
#   Q45602475: set the es label
Q45602475	Les	"hombre del clan Li, de Jingzhao Chang'an"
#   Q45602475: set the it label
Q45602475	Lit	"uomo del clan Li, da Jingzhao Chang'an"
#   Q45602475: set the pt label
Q45602475	Lpt	"homem do clã Li, de Jingzhao Chang'an"
#   Q45602475: set the ca label
Q45602475	Lca	"home del clan Li, de Jingzhao Chang'an"
#   Q45611337 (鄭 of 鄭州榮澤): mul label = NN
Q45611337	Lmul	"NN"
#   Q45611337: set the nb label
Q45611337	Lnb	"mann av Zheng-slekten, fra Zhengzhou Rongze"
#   Q45611337: set the da label
Q45611337	Lda	"mand af Zheng-slægten, fra Zhengzhou Rongze"
#   Q45611337: set the sv label
Q45611337	Lsv	"man av Zheng-ätten, från Zhengzhou Rongze"
#   Q45611337: set the de label
Q45611337	Lde	"Mann des Klans Zheng, aus Zhengzhou Rongze"
#   Q45611337: set the it label
Q45611337	Lit	"uomo del clan Zheng, da Zhengzhou Rongze"
#   Q45611337: set the pt label
Q45611337	Lpt	"homem do clã Zheng, de Zhengzhou Rongze"
#   Q45611337: set the ca label
Q45611337	Lca	"home del clan Zheng, de Zhengzhou Rongze"
#   Q45620545 (楊 of ): mul label = NN
Q45620545	Lmul	"NN"
#   Q45620545: set the nb label
Q45620545	Lnb	"mann av Yang-slekten"
#   Q45620545: set the da label
Q45620545	Lda	"mand af Yang-slægten"
#   Q45620545: set the sv label
Q45620545	Lsv	"man av Yang-ätten"
#   Q45620545: set the de label
Q45620545	Lde	"Mann des Klans Yang"
#   Q45620545: set the it label
Q45620545	Lit	"uomo del clan Yang"
#   Q45620545: set the pt label
Q45620545	Lpt	"homem do clã Yang"
#   Q45620545: set the ca label
Q45620545	Lca	"home del clan Yang"
#   Q45621550 (李 of 趙州贊皇): mul label = NN
Q45621550	Lmul	"NN"
#   Q45621550: set the nb label
Q45621550	Lnb	"mann av Li-slekten, fra Zhaozhou Zanhuang"
#   Q45621550: set the da label
Q45621550	Lda	"mand af Li-slægten, fra Zhaozhou Zanhuang"
#   Q45621550: set the sv label
Q45621550	Lsv	"man av Li-ätten, från Zhaozhou Zanhuang"
#   Q45621550: set the de label
Q45621550	Lde	"Mann des Klans Li, aus Zhaozhou Zanhuang"
#   Q45621550: set the es label
Q45621550	Les	"hombre del clan Li, de Zhaozhou Zanhuang"
#   Q45621550: set the it label
Q45621550	Lit	"uomo del clan Li, da Zhaozhou Zanhuang"
#   Q45621550: set the pt label
Q45621550	Lpt	"homem do clã Li, de Zhaozhou Zanhuang"
#   Q45621550: set the ca label
Q45621550	Lca	"home del clan Li, de Zhaozhou Zanhuang"
#   Q45621738 (李 of 趙州贊皇): mul label = NN
Q45621738	Lmul	"NN"
#   Q45621738: set the nb label
Q45621738	Lnb	"mann av Li-slekten, fra Zhaozhou Zanhuang"
#   Q45621738: set the da label
Q45621738	Lda	"mand af Li-slægten, fra Zhaozhou Zanhuang"
#   Q45621738: set the sv label
Q45621738	Lsv	"man av Li-ätten, från Zhaozhou Zanhuang"
#   Q45621738: set the de label
Q45621738	Lde	"Mann des Klans Li, aus Zhaozhou Zanhuang"
#   Q45621738: set the es label
Q45621738	Les	"hombre del clan Li, de Zhaozhou Zanhuang"
#   Q45621738: set the it label
Q45621738	Lit	"uomo del clan Li, da Zhaozhou Zanhuang"
#   Q45621738: set the pt label
Q45621738	Lpt	"homem do clã Li, de Zhaozhou Zanhuang"
#   Q45621738: set the ca label
Q45621738	Lca	"home del clan Li, de Zhaozhou Zanhuang"
#   Q45622685 (唐 of 晉昌冥安): mul label = NN
Q45622685	Lmul	"NN"
#   Q45622685: set the nb label
Q45622685	Lnb	"mann av Tang-slekten, fra Jinchang Ming'an"
#   Q45622685: set the da label
Q45622685	Lda	"mand af Tang-slægten, fra Jinchang Ming'an"
#   Q45622685: set the sv label
Q45622685	Lsv	"man av Tang-ätten, från Jinchang Ming'an"
#   Q45622685: set the de label
Q45622685	Lde	"Mann des Klans Tang, aus Jinchang Ming'an"
#   Q45622685: set the it label
Q45622685	Lit	"uomo del clan Tang, da Jinchang Ming'an"
#   Q45622685: set the pt label
Q45622685	Lpt	"homem do clã Tang, de Jinchang Ming'an"
#   Q45622685: set the ca label
Q45622685	Lca	"home del clan Tang, de Jinchang Ming'an"
#   Q45628948 (薛 of 蒲州寶鼎): mul label = NN
Q45628948	Lmul	"NN"
#   Q45628948: set the nb label
Q45628948	Lnb	"mann av Xue-slekten, fra Puzhou Baoding"
#   Q45628948: set the da label
Q45628948	Lda	"mand af Xue-slægten, fra Puzhou Baoding"
#   Q45628948: set the sv label
Q45628948	Lsv	"man av Xue-ätten, från Puzhou Baoding"
#   Q45628948: set the de label
Q45628948	Lde	"Mann des Klans Xue, aus Puzhou Baoding"
#   Q45628948: set the it label
Q45628948	Lit	"uomo del clan Xue, da Puzhou Baoding"
#   Q45628948: set the pt label
Q45628948	Lpt	"homem do clã Xue, de Puzhou Baoding"
#   Q45628948: set the ca label
Q45628948	Lca	"home del clan Xue, de Puzhou Baoding"
#   Q45632756 (裴 of 河東聞喜): mul label = NN
Q45632756	Lmul	"NN"
#   Q45632756: set the nb label
Q45632756	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45632756: set the da label
Q45632756	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45632756: set the sv label
Q45632756	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45632756: set the de label
Q45632756	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45632756: set the it label
Q45632756	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45632756: set the pt label
Q45632756	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45632756: set the ca label
Q45632756	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45635644 (蕭 of 蘭陵): mul label = NN
Q45635644	Lmul	"NN"
#   Q45635644: set the nb label
Q45635644	Lnb	"mann av Xiao-slekten, fra Lanling"
#   Q45635644: set the da label
Q45635644	Lda	"mand af Xiao-slægten, fra Lanling"
#   Q45635644: set the sv label
Q45635644	Lsv	"man av Xiao-ätten, från Lanling"
#   Q45635644: set the de label
Q45635644	Lde	"Mann des Klans Xiao, aus Lanling"
#   Q45635644: set the it label
Q45635644	Lit	"uomo del clan Xiao, da Lanling"
#   Q45635644: set the pt label
Q45635644	Lpt	"homem do clã Xiao, de Lanling"
#   Q45635644: set the ca label
Q45635644	Lca	"home del clan Xiao, de Lanling"
#   Q45639455 (薛 of 蒲州寶鼎): mul label = NN
Q45639455	Lmul	"NN"
#   Q45639455: set the nb label
Q45639455	Lnb	"mann av Xue-slekten, fra Puzhou Baoding"
#   Q45639455: set the da label
Q45639455	Lda	"mand af Xue-slægten, fra Puzhou Baoding"
#   Q45639455: set the sv label
Q45639455	Lsv	"man av Xue-ätten, från Puzhou Baoding"
#   Q45639455: set the de label
Q45639455	Lde	"Mann des Klans Xue, aus Puzhou Baoding"
#   Q45639455: set the it label
Q45639455	Lit	"uomo del clan Xue, da Puzhou Baoding"
#   Q45639455: set the pt label
Q45639455	Lpt	"homem do clã Xue, de Puzhou Baoding"
#   Q45639455: set the ca label
Q45639455	Lca	"home del clan Xue, de Puzhou Baoding"
#   Q45642399 (裴 of 河東聞喜): mul label = NN
Q45642399	Lmul	"NN"
#   Q45642399: set the nb label
Q45642399	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45642399: set the da label
Q45642399	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45642399: set the sv label
Q45642399	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45642399: set the de label
Q45642399	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45642399: set the it label
Q45642399	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45642399: set the pt label
Q45642399	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45642399: set the ca label
Q45642399	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45642460 (裴 of 河東聞喜): mul label = NN
Q45642460	Lmul	"NN"
#   Q45642460: set the nb label
Q45642460	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45642460: set the da label
Q45642460	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45642460: set the sv label
Q45642460	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45642460: set the de label
Q45642460	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45642460: set the it label
Q45642460	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45642460: set the pt label
Q45642460	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45642460: set the ca label
Q45642460	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45642520 (裴 of 河東聞喜): mul label = NN
Q45642520	Lmul	"NN"
#   Q45642520: set the nb label
Q45642520	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45642520: set the da label
Q45642520	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45642520: set the sv label
Q45642520	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45642520: set the de label
Q45642520	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45642520: set the it label
Q45642520	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45642520: set the pt label
Q45642520	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45642520: set the ca label
Q45642520	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45642643 (裴 of 河東聞喜): mul label = NN
Q45642643	Lmul	"NN"
#   Q45642643: set the nb label
Q45642643	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45642643: set the da label
Q45642643	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45642643: set the sv label
Q45642643	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45642643: set the de label
Q45642643	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45642643: set the it label
Q45642643	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45642643: set the pt label
Q45642643	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45642643: set the ca label
Q45642643	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45642829 (裴 of 河東聞喜): mul label = NN
Q45642829	Lmul	"NN"
#   Q45642829: set the nb label
Q45642829	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45642829: set the da label
Q45642829	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45642829: set the sv label
Q45642829	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45642829: set the de label
Q45642829	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45642829: set the it label
Q45642829	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45642829: set the pt label
Q45642829	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45642829: set the ca label
Q45642829	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45644430 (李 of 趙州平棘): mul label = NN
Q45644430	Lmul	"NN"
#   Q45644430: set the nb label
Q45644430	Lnb	"mann av Li-slekten, fra Zhaozhou Pingji"
#   Q45644430: set the da label
Q45644430	Lda	"mand af Li-slægten, fra Zhaozhou Pingji"
#   Q45644430: set the sv label
Q45644430	Lsv	"man av Li-ätten, från Zhaozhou Pingji"
#   Q45644430: set the de label
Q45644430	Lde	"Mann des Klans Li, aus Zhaozhou Pingji"
#   Q45644430: set the es label
Q45644430	Les	"hombre del clan Li, de Zhaozhou Pingji"
#   Q45644430: set the it label
Q45644430	Lit	"uomo del clan Li, da Zhaozhou Pingji"
#   Q45644430: set the pt label
Q45644430	Lpt	"homem do clã Li, de Zhaozhou Pingji"
#   Q45644430: set the ca label
Q45644430	Lca	"home del clan Li, de Zhaozhou Pingji"
#   Q45644491 (李 of 趙州平棘): mul label = NN
Q45644491	Lmul	"NN"
#   Q45644491: set the nb label
Q45644491	Lnb	"mann av Li-slekten, fra Zhaozhou Pingji"
#   Q45644491: set the da label
Q45644491	Lda	"mand af Li-slægten, fra Zhaozhou Pingji"
#   Q45644491: set the sv label
Q45644491	Lsv	"man av Li-ätten, från Zhaozhou Pingji"
#   Q45644491: set the de label
Q45644491	Lde	"Mann des Klans Li, aus Zhaozhou Pingji"
#   Q45644491: set the es label
Q45644491	Les	"hombre del clan Li, de Zhaozhou Pingji"
#   Q45644491: set the it label
Q45644491	Lit	"uomo del clan Li, da Zhaozhou Pingji"
#   Q45644491: set the pt label
Q45644491	Lpt	"homem do clã Li, de Zhaozhou Pingji"
#   Q45644491: set the ca label
Q45644491	Lca	"home del clan Li, de Zhaozhou Pingji"
#   Q45644550 (李 of 趙州平棘): mul label = NN
Q45644550	Lmul	"NN"
#   Q45644550: set the nb label
Q45644550	Lnb	"mann av Li-slekten, fra Zhaozhou Pingji"
#   Q45644550: set the da label
Q45644550	Lda	"mand af Li-slægten, fra Zhaozhou Pingji"
#   Q45644550: set the sv label
Q45644550	Lsv	"man av Li-ätten, från Zhaozhou Pingji"
#   Q45644550: set the de label
Q45644550	Lde	"Mann des Klans Li, aus Zhaozhou Pingji"
#   Q45644550: set the es label
Q45644550	Les	"hombre del clan Li, de Zhaozhou Pingji"
#   Q45644550: set the it label
Q45644550	Lit	"uomo del clan Li, da Zhaozhou Pingji"
#   Q45644550: set the pt label
Q45644550	Lpt	"homem do clã Li, de Zhaozhou Pingji"
#   Q45644550: set the ca label
Q45644550	Lca	"home del clan Li, de Zhaozhou Pingji"
#   Q45645832 (李 of 河南): mul label = NN
Q45645832	Lmul	"NN"
#   Q45645832: set the nb label
Q45645832	Lnb	"mann av Li-slekten, fra Henan"
#   Q45645832: set the da label
Q45645832	Lda	"mand af Li-slægten, fra Henan"
#   Q45645832: set the sv label
Q45645832	Lsv	"man av Li-ätten, från Henan"
#   Q45645832: set the de label
Q45645832	Lde	"Mann des Klans Li, aus Henan"
#   Q45645832: set the es label
Q45645832	Les	"hombre del clan Li, de Henan"
#   Q45645832: set the it label
Q45645832	Lit	"uomo del clan Li, da Henan"
#   Q45645832: set the pt label
Q45645832	Lpt	"homem do clã Li, de Henan"
#   Q45645832: set the ca label
Q45645832	Lca	"home del clan Li, de Henan"
#   Q45645892 (李 of 河南): mul label = NN
Q45645892	Lmul	"NN"
#   Q45645892: set the nb label
Q45645892	Lnb	"mann av Li-slekten, fra Henan"
#   Q45645892: set the da label
Q45645892	Lda	"mand af Li-slægten, fra Henan"
#   Q45645892: set the sv label
Q45645892	Lsv	"man av Li-ätten, från Henan"
#   Q45645892: set the de label
Q45645892	Lde	"Mann des Klans Li, aus Henan"
#   Q45645892: set the es label
Q45645892	Les	"hombre del clan Li, de Henan"
#   Q45645892: set the it label
Q45645892	Lit	"uomo del clan Li, da Henan"
#   Q45645892: set the pt label
Q45645892	Lpt	"homem do clã Li, de Henan"
#   Q45645892: set the ca label
Q45645892	Lca	"home del clan Li, de Henan"
#   Q45645904 (裴 of 河東聞喜): mul label = NN
Q45645904	Lmul	"NN"
#   Q45645904: set the nb label
Q45645904	Lnb	"mann av Pei-slekten, fra Hedong Wenxi"
#   Q45645904: set the da label
Q45645904	Lda	"mand af Pei-slægten, fra Hedong Wenxi"
#   Q45645904: set the sv label
Q45645904	Lsv	"man av Pei-ätten, från Hedong Wenxi"
#   Q45645904: set the de label
Q45645904	Lde	"Mann des Klans Pei, aus Hedong Wenxi"
#   Q45645904: set the it label
Q45645904	Lit	"uomo del clan Pei, da Hedong Wenxi"
#   Q45645904: set the pt label
Q45645904	Lpt	"homem do clã Pei, de Hedong Wenxi"
#   Q45645904: set the ca label
Q45645904	Lca	"home del clan Pei, de Hedong Wenxi"
#   Q45645953 (李 of 河南): mul label = NN
Q45645953	Lmul	"NN"
#   Q45645953: set the nb label
Q45645953	Lnb	"mann av Li-slekten, fra Henan"
#   Q45645953: set the da label
Q45645953	Lda	"mand af Li-slægten, fra Henan"
#   Q45645953: set the sv label
Q45645953	Lsv	"man av Li-ätten, från Henan"
#   Q45645953: set the de label
Q45645953	Lde	"Mann des Klans Li, aus Henan"
#   Q45645953: set the es label
Q45645953	Les	"hombre del clan Li, de Henan"
#   Q45645953: set the it label
Q45645953	Lit	"uomo del clan Li, da Henan"
#   Q45645953: set the pt label
Q45645953	Lpt	"homem do clã Li, de Henan"
#   Q45645953: set the ca label
Q45645953	Lca	"home del clan Li, de Henan"
#   Q45646012 (李 of 河南): mul label = NN
Q45646012	Lmul	"NN"
#   Q45646012: set the nb label
Q45646012	Lnb	"mann av Li-slekten, fra Henan"
#   Q45646012: set the da label
Q45646012	Lda	"mand af Li-slægten, fra Henan"
#   Q45646012: set the sv label
Q45646012	Lsv	"man av Li-ätten, från Henan"
#   Q45646012: set the de label
Q45646012	Lde	"Mann des Klans Li, aus Henan"
#   Q45646012: set the es label
Q45646012	Les	"hombre del clan Li, de Henan"
#   Q45646012: set the it label
Q45646012	Lit	"uomo del clan Li, da Henan"
#   Q45646012: set the pt label
Q45646012	Lpt	"homem do clã Li, de Henan"
#   Q45646012: set the ca label
Q45646012	Lca	"home del clan Li, de Henan"
#   Q45646435 (李 of 趙州平棘): mul label = NN
Q45646435	Lmul	"NN"
#   Q45646435: set the nb label
Q45646435	Lnb	"mann av Li-slekten, fra Zhaozhou Pingji"
#   Q45646435: set the da label
Q45646435	Lda	"mand af Li-slægten, fra Zhaozhou Pingji"
#   Q45646435: set the sv label
Q45646435	Lsv	"man av Li-ätten, från Zhaozhou Pingji"
#   Q45646435: set the de label
Q45646435	Lde	"Mann des Klans Li, aus Zhaozhou Pingji"
#   Q45646435: set the es label
Q45646435	Les	"hombre del clan Li, de Zhaozhou Pingji"
#   Q45646435: set the it label
Q45646435	Lit	"uomo del clan Li, da Zhaozhou Pingji"
#   Q45646435: set the pt label
Q45646435	Lpt	"homem do clã Li, de Zhaozhou Pingji"
#   Q45646435: set the ca label
Q45646435	Lca	"home del clan Li, de Zhaozhou Pingji"
#   Q45646493 (李 of 趙州平棘): mul label = NN
Q45646493	Lmul	"NN"
#   Q45646493: set the nb label
Q45646493	Lnb	"mann av Li-slekten, fra Zhaozhou Pingji"
#   Q45646493: set the da label
Q45646493	Lda	"mand af Li-slægten, fra Zhaozhou Pingji"
#   Q45646493: set the sv label
Q45646493	Lsv	"man av Li-ätten, från Zhaozhou Pingji"
#   Q45646493: set the de label
Q45646493	Lde	"Mann des Klans Li, aus Zhaozhou Pingji"
#   Q45646493: set the es label
Q45646493	Les	"hombre del clan Li, de Zhaozhou Pingji"
#   Q45646493: set the it label
Q45646493	Lit	"uomo del clan Li, da Zhaozhou Pingji"
#   Q45646493: set the pt label
Q45646493	Lpt	"homem do clã Li, de Zhaozhou Pingji"
#   Q45646493: set the ca label
Q45646493	Lca	"home del clan Li, de Zhaozhou Pingji"
#   Q45646554 (李 of 趙州平棘): mul label = NN
Q45646554	Lmul	"NN"
#   Q45646554: set the nb label
Q45646554	Lnb	"mann av Li-slekten, fra Zhaozhou Pingji"
#   Q45646554: set the da label
Q45646554	Lda	"mand af Li-slægten, fra Zhaozhou Pingji"
#   Q45646554: set the sv label
Q45646554	Lsv	"man av Li-ätten, från Zhaozhou Pingji"
#   Q45646554: set the de label
Q45646554	Lde	"Mann des Klans Li, aus Zhaozhou Pingji"
#   Q45646554: set the es label
Q45646554	Les	"hombre del clan Li, de Zhaozhou Pingji"
#   Q45646554: set the it label
Q45646554	Lit	"uomo del clan Li, da Zhaozhou Pingji"
#   Q45646554: set the pt label
Q45646554	Lpt	"homem do clã Li, de Zhaozhou Pingji"
#   Q45646554: set the ca label
Q45646554	Lca	"home del clan Li, de Zhaozhou Pingji"
#   Q45646854 (李 of 滑州匡城): mul label = NN
Q45646854	Lmul	"NN"
#   Q45646854: set the nb label
Q45646854	Lnb	"mann av Li-slekten, fra Huazhou Kuangcheng"
#   Q45646854: set the da label
Q45646854	Lda	"mand af Li-slægten, fra Huazhou Kuangcheng"
#   Q45646854: set the sv label
Q45646854	Lsv	"man av Li-ätten, från Huazhou Kuangcheng"
#   Q45646854: set the de label
Q45646854	Lde	"Mann des Klans Li, aus Huazhou Kuangcheng"
#   Q45646854: set the es label
Q45646854	Les	"hombre del clan Li, de Huazhou Kuangcheng"
#   Q45646854: set the it label
Q45646854	Lit	"uomo del clan Li, da Huazhou Kuangcheng"
#   Q45646854: set the pt label
Q45646854	Lpt	"homem do clã Li, de Huazhou Kuangcheng"
#   Q45646854: set the ca label
Q45646854	Lca	"home del clan Li, de Huazhou Kuangcheng"
#   Q45646912 (李 of 滑州匡城): mul label = NN
Q45646912	Lmul	"NN"
#   Q45646912: set the nb label
Q45646912	Lnb	"mann av Li-slekten, fra Huazhou Kuangcheng"
#   Q45646912: set the da label
Q45646912	Lda	"mand af Li-slægten, fra Huazhou Kuangcheng"
#   Q45646912: set the sv label
Q45646912	Lsv	"man av Li-ätten, från Huazhou Kuangcheng"
#   Q45646912: set the de label
Q45646912	Lde	"Mann des Klans Li, aus Huazhou Kuangcheng"
#   Q45646912: set the es label
Q45646912	Les	"hombre del clan Li, de Huazhou Kuangcheng"
#   Q45646912: set the it label
Q45646912	Lit	"uomo del clan Li, da Huazhou Kuangcheng"
#   Q45646912: set the pt label
Q45646912	Lpt	"homem do clã Li, de Huazhou Kuangcheng"
#   Q45646912: set the ca label
Q45646912	Lca	"home del clan Li, de Huazhou Kuangcheng"
#   Q45646972 (李 of 滑州匡城): mul label = NN
Q45646972	Lmul	"NN"
#   Q45646972: set the nb label
Q45646972	Lnb	"mann av Li-slekten, fra Huazhou Kuangcheng"
#   Q45646972: set the da label
Q45646972	Lda	"mand af Li-slægten, fra Huazhou Kuangcheng"
#   Q45646972: set the sv label
Q45646972	Lsv	"man av Li-ätten, från Huazhou Kuangcheng"
#   Q45646972: set the de label
Q45646972	Lde	"Mann des Klans Li, aus Huazhou Kuangcheng"
#   Q45646972: set the es label
Q45646972	Les	"hombre del clan Li, de Huazhou Kuangcheng"
#   Q45646972: set the it label
Q45646972	Lit	"uomo del clan Li, da Huazhou Kuangcheng"
#   Q45646972: set the pt label
Q45646972	Lpt	"homem do clã Li, de Huazhou Kuangcheng"
#   Q45646972: set the ca label
Q45646972	Lca	"home del clan Li, de Huazhou Kuangcheng"
#   Q45647031 (李 of 滑州匡城): mul label = NN
Q45647031	Lmul	"NN"
#   Q45647031: set the nb label
Q45647031	Lnb	"mann av Li-slekten, fra Huazhou Kuangcheng"
#   Q45647031: set the da label
Q45647031	Lda	"mand af Li-slægten, fra Huazhou Kuangcheng"
#   Q45647031: set the sv label
Q45647031	Lsv	"man av Li-ätten, från Huazhou Kuangcheng"
#   Q45647031: set the de label
Q45647031	Lde	"Mann des Klans Li, aus Huazhou Kuangcheng"
#   Q45647031: set the es label
Q45647031	Les	"hombre del clan Li, de Huazhou Kuangcheng"
#   Q45647031: set the it label
Q45647031	Lit	"uomo del clan Li, da Huazhou Kuangcheng"
#   Q45647031: set the pt label
Q45647031	Lpt	"homem do clã Li, de Huazhou Kuangcheng"
#   Q45647031: set the ca label
Q45647031	Lca	"home del clan Li, de Huazhou Kuangcheng"
#   Q45647089 (李 of 滑州匡城): mul label = NN
Q45647089	Lmul	"NN"
#   Q45647089: set the nb label
Q45647089	Lnb	"mann av Li-slekten, fra Huazhou Kuangcheng"
#   Q45647089: set the da label
Q45647089	Lda	"mand af Li-slægten, fra Huazhou Kuangcheng"
#   Q45647089: set the sv label
Q45647089	Lsv	"man av Li-ätten, från Huazhou Kuangcheng"
#   Q45647089: set the de label
Q45647089	Lde	"Mann des Klans Li, aus Huazhou Kuangcheng"
#   Q45647089: set the es label
Q45647089	Les	"hombre del clan Li, de Huazhou Kuangcheng"
#   Q45647089: set the it label
Q45647089	Lit	"uomo del clan Li, da Huazhou Kuangcheng"
#   Q45647089: set the pt label
Q45647089	Lpt	"homem do clã Li, de Huazhou Kuangcheng"
#   Q45647089: set the ca label
Q45647089	Lca	"home del clan Li, de Huazhou Kuangcheng"
#   Q45647334 (李 of 滑州匡城): mul label = NN
Q45647334	Lmul	"NN"
#   Q45647334: set the nb label
Q45647334	Lnb	"mann av Li-slekten, fra Huazhou Kuangcheng"
#   Q45647334: set the da label
Q45647334	Lda	"mand af Li-slægten, fra Huazhou Kuangcheng"
#   Q45647334: set the sv label
Q45647334	Lsv	"man av Li-ätten, från Huazhou Kuangcheng"
#   Q45647334: set the de label
Q45647334	Lde	"Mann des Klans Li, aus Huazhou Kuangcheng"
#   Q45647334: set the es label
Q45647334	Les	"hombre del clan Li, de Huazhou Kuangcheng"
#   Q45647334: set the it label
Q45647334	Lit	"uomo del clan Li, da Huazhou Kuangcheng"
#   Q45647334: set the pt label
Q45647334	Lpt	"homem do clã Li, de Huazhou Kuangcheng"
#   Q45647334: set the ca label
Q45647334	Lca	"home del clan Li, de Huazhou Kuangcheng"
#   Q45647512 (李 of 滑州匡城): mul label = NN
Q45647512	Lmul	"NN"
#   Q45647512: set the nb label
Q45647512	Lnb	"mann av Li-slekten, fra Huazhou Kuangcheng"
#   Q45647512: set the da label
Q45647512	Lda	"mand af Li-slægten, fra Huazhou Kuangcheng"
#   Q45647512: set the sv label
Q45647512	Lsv	"man av Li-ätten, från Huazhou Kuangcheng"
#   Q45647512: set the de label
Q45647512	Lde	"Mann des Klans Li, aus Huazhou Kuangcheng"
#   Q45647512: set the es label
Q45647512	Les	"hombre del clan Li, de Huazhou Kuangcheng"
#   Q45647512: set the it label
Q45647512	Lit	"uomo del clan Li, da Huazhou Kuangcheng"
#   Q45647512: set the pt label
Q45647512	Lpt	"homem do clã Li, de Huazhou Kuangcheng"
#   Q45647512: set the ca label
Q45647512	Lca	"home del clan Li, de Huazhou Kuangcheng"
Q45648222	Lmul	"NN"
#   Q45648222: set the nb label
Q45648222	Lnb	"mann av Li-slekten, fra Henan Luoyang"
#   Q45648222: set the da label
Q45648222	Lda	"mand af Li-slægten, fra Henan Luoyang"
#   Q45648222: set the sv label
Q45648222	Lsv	"man av Li-ätten, från Henan Luoyang"
#   Q45648222: set the de label
Q45648222	Lde	"Mann des Klans Li, aus Henan Luoyang"
#   Q45648222: set the es label
Q45648222	Les	"hombre del clan Li, de Henan Luoyang"
#   Q45648222: set the it label
Q45648222	Lit	"uomo del clan Li, da Henan Luoyang"
#   Q45648222: set the pt label
Q45648222	Lpt	"homem do clã Li, de Henan Luoyang"
#   Q45648222: set the ca label
Q45648222	Lca	"home del clan Li, de Henan Luoyang"
#   Q45648878 (薛 of 蒲州寶鼎): mul label = NN
Q45648878	Lmul	"NN"
#   Q45648878: set the nb label
Q45648878	Lnb	"mann av Xue-slekten, fra Puzhou Baoding"
#   Q45648878: set the da label
Q45648878	Lda	"mand af Xue-slægten, fra Puzhou Baoding"
#   Q45648878: set the sv label
Q45648878	Lsv	"man av Xue-ätten, från Puzhou Baoding"
#   Q45648878: set the de label
Q45648878	Lde	"Mann des Klans Xue, aus Puzhou Baoding"
#   Q45648878: set the it label
Q45648878	Lit	"uomo del clan Xue, da Puzhou Baoding"
#   Q45648878: set the pt label
Q45648878	Lpt	"homem do clã Xue, de Puzhou Baoding"
#   Q45648878: set the ca label
Q45648878	Lca	"home del clan Xue, de Puzhou Baoding"
#   Q45648938 (薛 of 蒲州寶鼎): mul label = NN
Q45648938	Lmul	"NN"
#   Q45648938: set the nb label
Q45648938	Lnb	"mann av Xue-slekten, fra Puzhou Baoding"
#   Q45648938: set the da label
Q45648938	Lda	"mand af Xue-slægten, fra Puzhou Baoding"
#   Q45648938: set the sv label
Q45648938	Lsv	"man av Xue-ätten, från Puzhou Baoding"
#   Q45648938: set the de label
Q45648938	Lde	"Mann des Klans Xue, aus Puzhou Baoding"
#   Q45648938: set the it label
Q45648938	Lit	"uomo del clan Xue, da Puzhou Baoding"
#   Q45648938: set the pt label
Q45648938	Lpt	"homem do clã Xue, de Puzhou Baoding"
#   Q45648938: set the ca label
Q45648938	Lca	"home del clan Xue, de Puzhou Baoding"
#   Q45649066 (李 of 河南): mul label = NN
Q45649066	Lmul	"NN"
#   Q45649066: set the nb label
Q45649066	Lnb	"mann av Li-slekten, fra Henan"
#   Q45649066: set the da label
Q45649066	Lda	"mand af Li-slægten, fra Henan"
#   Q45649066: set the sv label
Q45649066	Lsv	"man av Li-ätten, från Henan"
#   Q45649066: set the de label
Q45649066	Lde	"Mann des Klans Li, aus Henan"
#   Q45649066: set the es label
Q45649066	Les	"hombre del clan Li, de Henan"
#   Q45649066: set the it label
Q45649066	Lit	"uomo del clan Li, da Henan"
#   Q45649066: set the pt label
Q45649066	Lpt	"homem do clã Li, de Henan"
#   Q45649066: set the ca label
Q45649066	Lca	"home del clan Li, de Henan"
#   Q45649184 (李 of 趙州平棘): mul label = NN
Q45649184	Lmul	"NN"
#   Q45649184: set the nb label
Q45649184	Lnb	"mann av Li-slekten, fra Zhaozhou Pingji"
#   Q45649184: set the da label
Q45649184	Lda	"mand af Li-slægten, fra Zhaozhou Pingji"
#   Q45649184: set the sv label
Q45649184	Lsv	"man av Li-ätten, från Zhaozhou Pingji"
#   Q45649184: set the de label
Q45649184	Lde	"Mann des Klans Li, aus Zhaozhou Pingji"
#   Q45649184: set the es label
Q45649184	Les	"hombre del clan Li, de Zhaozhou Pingji"
#   Q45649184: set the it label
Q45649184	Lit	"uomo del clan Li, da Zhaozhou Pingji"
#   Q45649184: set the pt label
Q45649184	Lpt	"homem do clã Li, de Zhaozhou Pingji"
#   Q45649184: set the ca label
Q45649184	Lca	"home del clan Li, de Zhaozhou Pingji"
#   Q45650019 (李 of 趙州平棘): mul label = NN
Q45650019	Lmul	"NN"
#   Q45650019: set the nb label
Q45650019	Lnb	"mann av Li-slekten, fra Zhaozhou Pingji"
#   Q45650019: set the da label
Q45650019	Lda	"mand af Li-slægten, fra Zhaozhou Pingji"
#   Q45650019: set the sv label
Q45650019	Lsv	"man av Li-ätten, från Zhaozhou Pingji"
#   Q45650019: set the de label
Q45650019	Lde	"Mann des Klans Li, aus Zhaozhou Pingji"
#   Q45650019: set the es label
Q45650019	Les	"hombre del clan Li, de Zhaozhou Pingji"
#   Q45650019: set the it label
Q45650019	Lit	"uomo del clan Li, da Zhaozhou Pingji"
#   Q45650019: set the pt label
Q45650019	Lpt	"homem do clã Li, de Zhaozhou Pingji"
#   Q45650019: set the ca label
Q45650019	Lca	"home del clan Li, de Zhaozhou Pingji"
#   Q45651316 (薛 of 河南洛陽): mul label = NN
Q45651316	Lmul	"NN"
#   Q45651316: set the nb label
Q45651316	Lnb	"mann av Xue-slekten, fra Henan Luoyang"
#   Q45651316: set the da label
Q45651316	Lda	"mand af Xue-slægten, fra Henan Luoyang"
#   Q45651316: set the sv label
Q45651316	Lsv	"man av Xue-ätten, från Henan Luoyang"
#   Q45651316: set the de label
Q45651316	Lde	"Mann des Klans Xue, aus Henan Luoyang"
#   Q45651316: set the it label
Q45651316	Lit	"uomo del clan Xue, da Henan Luoyang"
#   Q45651316: set the pt label
Q45651316	Lpt	"homem do clã Xue, de Henan Luoyang"
#   Q45651316: set the ca label
Q45651316	Lca	"home del clan Xue, de Henan Luoyang"
#   Q45651377 (薛 of 河南洛陽): mul label = NN
Q45651377	Lmul	"NN"
#   Q45651377: set the nb label
Q45651377	Lnb	"mann av Xue-slekten, fra Henan Luoyang"
#   Q45651377: set the da label
Q45651377	Lda	"mand af Xue-slægten, fra Henan Luoyang"
#   Q45651377: set the sv label
Q45651377	Lsv	"man av Xue-ätten, från Henan Luoyang"
#   Q45651377: set the de label
Q45651377	Lde	"Mann des Klans Xue, aus Henan Luoyang"
#   Q45651377: set the it label
Q45651377	Lit	"uomo del clan Xue, da Henan Luoyang"
#   Q45651377: set the pt label
Q45651377	Lpt	"homem do clã Xue, de Henan Luoyang"
#   Q45651377: set the ca label
Q45651377	Lca	"home del clan Xue, de Henan Luoyang"
#   Q45655203 (鄭 of 河南府): mul label = NN
Q45655203	Lmul	"NN"
#   Q45655203: set the nb label
Q45655203	Lnb	"mann av Zheng-slekten, fra Henan Prefecture"
#   Q45655203: set the da label
Q45655203	Lda	"mand af Zheng-slægten, fra Henan Prefecture"
#   Q45655203: set the sv label
Q45655203	Lsv	"man av Zheng-ätten, från Henan Prefecture"
#   Q45655203: set the de label
Q45655203	Lde	"Mann des Klans Zheng, aus Henan Prefecture"
#   Q45655203: set the it label
Q45655203	Lit	"uomo del clan Zheng, da Henan Prefecture"
#   Q45655203: set the pt label
Q45655203	Lpt	"homem do clã Zheng, de Henan Prefecture"
#   Q45655203: set the ca label
Q45655203	Lca	"home del clan Zheng, de Henan Prefecture"
#   Q45655848 (李 of 京兆府): mul label = NN
Q45655848	Lmul	"NN"
#   Q45655848: set the nb label
Q45655848	Lnb	"mann av Li-slekten, fra Jingzhao Prefecture"
#   Q45655848: set the da label
Q45655848	Lda	"mand af Li-slægten, fra Jingzhao Prefecture"
#   Q45655848: set the sv label
Q45655848	Lsv	"man av Li-ätten, från Jingzhao Prefecture"
#   Q45655848: set the de label
Q45655848	Lde	"Mann des Klans Li, aus Jingzhao Prefecture"
#   Q45655848: set the es label
Q45655848	Les	"hombre del clan Li, de Jingzhao Prefecture"
#   Q45655848: set the it label
Q45655848	Lit	"uomo del clan Li, da Jingzhao Prefecture"
#   Q45655848: set the pt label
Q45655848	Lpt	"homem do clã Li, de Jingzhao Prefecture"
#   Q45655848: set the ca label
Q45655848	Lca	"home del clan Li, de Jingzhao Prefecture"
#   Q45657616 (韋 of 京兆杜陵): mul label = NN
Q45657616	Lmul	"NN"
#   Q45657616: set the nb label
Q45657616	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45657616: set the da label
Q45657616	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45657616: set the sv label
Q45657616	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45657616: set the de label
Q45657616	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45657616: set the it label
Q45657616	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45657616: set the pt label
Q45657616	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45657616: set the ca label
Q45657616	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45657676 (韋 of 京兆杜陵): mul label = NN
Q45657676	Lmul	"NN"
#   Q45657676: set the nb label
Q45657676	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45657676: set the da label
Q45657676	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45657676: set the sv label
Q45657676	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45657676: set the de label
Q45657676	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45657676: set the it label
Q45657676	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45657676: set the pt label
Q45657676	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45657676: set the ca label
Q45657676	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45659526 (韋 of 京兆杜陵): mul label = NN
Q45659526	Lmul	"NN"
#   Q45659526: set the nb label
Q45659526	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45659526: set the da label
Q45659526	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45659526: set the sv label
Q45659526	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45659526: set the de label
Q45659526	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45659526: set the it label
Q45659526	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45659526: set the pt label
Q45659526	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45659526: set the ca label
Q45659526	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45659585 (韋 of 京兆杜陵): mul label = NN
Q45659585	Lmul	"NN"
#   Q45659585: set the nb label
Q45659585	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45659585: set the da label
Q45659585	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45659585: set the sv label
Q45659585	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45659585: set the de label
Q45659585	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45659585: set the it label
Q45659585	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45659585: set the pt label
Q45659585	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45659585: set the ca label
Q45659585	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45659766 (韋 of 京兆杜陵): mul label = NN
Q45659766	Lmul	"NN"
#   Q45659766: set the nb label
Q45659766	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45659766: set the da label
Q45659766	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45659766: set the sv label
Q45659766	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45659766: set the de label
Q45659766	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45659766: set the it label
Q45659766	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45659766: set the pt label
Q45659766	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45659766: set the ca label
Q45659766	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45660005 (韋 of 京兆杜陵): mul label = NN
Q45660005	Lmul	"NN"
#   Q45660005: set the nb label
Q45660005	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45660005: set the da label
Q45660005	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45660005: set the sv label
Q45660005	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45660005: set the de label
Q45660005	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45660005: set the it label
Q45660005	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45660005: set the pt label
Q45660005	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45660005: set the ca label
Q45660005	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45660063 (韋 of 京兆杜陵): mul label = NN
Q45660063	Lmul	"NN"
#   Q45660063: set the nb label
Q45660063	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45660063: set the da label
Q45660063	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45660063: set the sv label
Q45660063	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45660063: set the de label
Q45660063	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45660063: set the it label
Q45660063	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45660063: set the pt label
Q45660063	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45660063: set the ca label
Q45660063	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45660721 (韋 of 京兆杜陵): mul label = NN
Q45660721	Lmul	"NN"
#   Q45660721: set the nb label
Q45660721	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45660721: set the da label
Q45660721	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45660721: set the sv label
Q45660721	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45660721: set the de label
Q45660721	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45660721: set the it label
Q45660721	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45660721: set the pt label
Q45660721	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45660721: set the ca label
Q45660721	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45660780 (韋 of 京兆杜陵): mul label = NN
Q45660780	Lmul	"NN"
#   Q45660780: set the nb label
Q45660780	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45660780: set the da label
Q45660780	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45660780: set the sv label
Q45660780	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45660780: set the de label
Q45660780	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45660780: set the it label
Q45660780	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45660780: set the pt label
Q45660780	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45660780: set the ca label
Q45660780	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45660841 (韋 of 京兆杜陵): mul label = NN
Q45660841	Lmul	"NN"
#   Q45660841: set the nb label
Q45660841	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45660841: set the da label
Q45660841	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45660841: set the sv label
Q45660841	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45660841: set the de label
Q45660841	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45660841: set the it label
Q45660841	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45660841: set the pt label
Q45660841	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45660841: set the ca label
Q45660841	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45664697 (韋 of 京兆杜陵): mul label = NN
Q45664697	Lmul	"NN"
#   Q45664697: set the nb label
Q45664697	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45664697: set the da label
Q45664697	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45664697: set the sv label
Q45664697	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45664697: set the de label
Q45664697	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45664697: set the it label
Q45664697	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45664697: set the pt label
Q45664697	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45664697: set the ca label
Q45664697	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45664752 (韋 of 京兆杜陵): mul label = NN
Q45664752	Lmul	"NN"
#   Q45664752: set the nb label
Q45664752	Lnb	"mann av Wei-slekten, fra Jingzhao Duling"
#   Q45664752: set the da label
Q45664752	Lda	"mand af Wei-slægten, fra Jingzhao Duling"
#   Q45664752: set the sv label
Q45664752	Lsv	"man av Wei-ätten, från Jingzhao Duling"
#   Q45664752: set the de label
Q45664752	Lde	"Mann des Klans Wei, aus Jingzhao Duling"
#   Q45664752: set the it label
Q45664752	Lit	"uomo del clan Wei, da Jingzhao Duling"
#   Q45664752: set the pt label
Q45664752	Lpt	"homem do clã Wei, de Jingzhao Duling"
#   Q45664752: set the ca label
Q45664752	Lca	"home del clan Wei, de Jingzhao Duling"
#   Q45678944 (郭 of 太原): mul label = NN
Q45678944	Lmul	"NN"
#   Q45678944: set the nb label
Q45678944	Lnb	"mann av Guo-slekten, fra Taiyuan"
#   Q45678944: set the da label
Q45678944	Lda	"mand af Guo-slægten, fra Taiyuan"
#   Q45678944: set the sv label
Q45678944	Lsv	"man av Guo-ätten, från Taiyuan"
#   Q45678944: set the de label
Q45678944	Lde	"Mann des Klans Guo, aus Taiyuan"
#   Q45678944: set the it label
Q45678944	Lit	"uomo del clan Guo, da Taiyuan"
#   Q45678944: set the pt label
Q45678944	Lpt	"homem do clã Guo, de Taiyuan"
#   Q45678944: set the ca label
Q45678944	Lca	"home del clan Guo, de Taiyuan"
#   Q45682618 (武 of 太原文水): mul label = NN
Q45682618	Lmul	"NN"
#   Q45682618: set the nb label
Q45682618	Lnb	"mann av Wu-slekten, fra Taiyuan Wenshui"
#   Q45682618: set the da label
Q45682618	Lda	"mand af Wu-slægten, fra Taiyuan Wenshui"
#   Q45682618: set the sv label
Q45682618	Lsv	"man av Wu-ätten, från Taiyuan Wenshui"
#   Q45682618: set the de label
Q45682618	Lde	"Mann des Klans Wu, aus Taiyuan Wenshui"
#   Q45682618: set the it label
Q45682618	Lit	"uomo del clan Wu, da Taiyuan Wenshui"
#   Q45682618: set the pt label
Q45682618	Lpt	"homem do clã Wu, de Taiyuan Wenshui"
#   Q45682618: set the ca label
Q45682618	Lca	"home del clan Wu, de Taiyuan Wenshui"
#   Q45684235 (蘇 of 京兆萬年): mul label = NN
Q45684235	Lmul	"NN"
#   Q45684235: set the nb label
Q45684235	Lnb	"mann av Su-slekten, fra Jingzhao Wannian"
#   Q45684235: set the da label
Q45684235	Lda	"mand af Su-slægten, fra Jingzhao Wannian"
#   Q45684235: set the sv label
Q45684235	Lsv	"man av Su-ätten, från Jingzhao Wannian"
#   Q45684235: set the de label
Q45684235	Lde	"Mann des Klans Su, aus Jingzhao Wannian"
#   Q45684235: set the es label
Q45684235	Les	"hombre del clan Su, de Jingzhao Wannian"
#   Q45684235: set the it label
Q45684235	Lit	"uomo del clan Su, da Jingzhao Wannian"
#   Q45684235: set the pt label
Q45684235	Lpt	"homem do clã Su, de Jingzhao Wannian"
#   Q45684235: set the ca label
Q45684235	Lca	"home del clan Su, de Jingzhao Wannian"
#   Q45685725 (張 of 襄州襄陽): mul label = NN
Q45685725	Lmul	"NN"
#   Q45685725: set the nb label
Q45685725	Lnb	"mann av Zhang-slekten, fra Xiangzhou Xiangyang"
#   Q45685725: set the da label
Q45685725	Lda	"mand af Zhang-slægten, fra Xiangzhou Xiangyang"
#   Q45685725: set the sv label
Q45685725	Lsv	"man av Zhang-ätten, från Xiangzhou Xiangyang"
#   Q45685725: set the de label
Q45685725	Lde	"Mann des Klans Zhang, aus Xiangzhou Xiangyang"
#   Q45685725: set the it label
Q45685725	Lit	"uomo del clan Zhang, da Xiangzhou Xiangyang"
#   Q45685725: set the pt label
Q45685725	Lpt	"homem do clã Zhang, de Xiangzhou Xiangyang"
#   Q45685725: set the ca label
Q45685725	Lca	"home del clan Zhang, de Xiangzhou Xiangyang"
#   Q45685758 (張 of 襄州襄陽): mul label = NN
Q45685758	Lmul	"NN"
#   Q45685758: set the nb label
Q45685758	Lnb	"mann av Zhang-slekten, fra Xiangzhou Xiangyang"
#   Q45685758: set the da label
Q45685758	Lda	"mand af Zhang-slægten, fra Xiangzhou Xiangyang"
#   Q45685758: set the sv label
Q45685758	Lsv	"man av Zhang-ätten, från Xiangzhou Xiangyang"
#   Q45685758: set the de label
Q45685758	Lde	"Mann des Klans Zhang, aus Xiangzhou Xiangyang"
#   Q45685758: set the it label
Q45685758	Lit	"uomo del clan Zhang, da Xiangzhou Xiangyang"
#   Q45685758: set the pt label
Q45685758	Lpt	"homem do clã Zhang, de Xiangzhou Xiangyang"
#   Q45685758: set the ca label
Q45685758	Lca	"home del clan Zhang, de Xiangzhou Xiangyang"
#   Q45686328 (李 of 隴西狄道): mul label = NN
Q45686328	Lmul	"NN"
#   Q45686328: set the nb label
Q45686328	Lnb	"kvinne av Li-slekten, fra Longxi Didao"
#   Q45686328: set the da label
Q45686328	Lda	"kvinde af Li-slægten, fra Longxi Didao"
#   Q45686328: set the sv label
Q45686328	Lsv	"kvinna av Li-ätten, från Longxi Didao"
#   Q45686328: set the de label
Q45686328	Lde	"Frau des Klans Li, aus Longxi Didao"
#   Q45686328: set the es label
Q45686328	Les	"mujer del clan Li, de Longxi Didao"
#   Q45686328: set the it label
Q45686328	Lit	"donna del clan Li, da Longxi Didao"
#   Q45686328: set the pt label
Q45686328	Lpt	"mulher do clã Li, de Longxi Didao"
#   Q45686328: set the ca label
Q45686328	Lca	"dona del clan Li, de Longxi Didao"
#   Q45691897 (李 of 隴西狄道): mul label = NN
Q45691897	Lmul	"NN"
#   Q45691897: set the nb label
Q45691897	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45691897: set the da label
Q45691897	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45691897: set the sv label
Q45691897	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45691897: set the de label
Q45691897	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45691897: set the es label
Q45691897	Les	"hombre del clan Li, de Longxi Didao"
#   Q45691897: set the it label
Q45691897	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45691897: set the pt label
Q45691897	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45691897: set the ca label
Q45691897	Lca	"home del clan Li, de Longxi Didao"
#   Q45692090 (李 of 隴西狄道): mul label = NN
Q45692090	Lmul	"NN"
#   Q45692090: set the nb label
Q45692090	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45692090: set the da label
Q45692090	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45692090: set the sv label
Q45692090	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45692090: set the de label
Q45692090	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45692090: set the es label
Q45692090	Les	"hombre del clan Li, de Longxi Didao"
#   Q45692090: set the it label
Q45692090	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45692090: set the pt label
Q45692090	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45692090: set the ca label
Q45692090	Lca	"home del clan Li, de Longxi Didao"
#   Q45692318 (李 of 隴西狄道): mul label = NN
Q45692318	Lmul	"NN"
#   Q45692318: set the nb label
Q45692318	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45692318: set the da label
Q45692318	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45692318: set the sv label
Q45692318	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45692318: set the de label
Q45692318	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45692318: set the es label
Q45692318	Les	"hombre del clan Li, de Longxi Didao"
#   Q45692318: set the it label
Q45692318	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45692318: set the pt label
Q45692318	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45692318: set the ca label
Q45692318	Lca	"home del clan Li, de Longxi Didao"
#   Q45692515 (李 of 隴西狄道): mul label = NN
Q45692515	Lmul	"NN"
#   Q45692515: set the nb label
Q45692515	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45692515: set the da label
Q45692515	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45692515: set the sv label
Q45692515	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45692515: set the de label
Q45692515	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45692515: set the es label
Q45692515	Les	"hombre del clan Li, de Longxi Didao"
#   Q45692515: set the it label
Q45692515	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45692515: set the pt label
Q45692515	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45692515: set the ca label
Q45692515	Lca	"home del clan Li, de Longxi Didao"
#   Q45692573 (李 of 隴西狄道): mul label = NN
Q45692573	Lmul	"NN"
#   Q45692573: set the nb label
Q45692573	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45692573: set the da label
Q45692573	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45692573: set the sv label
Q45692573	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45692573: set the de label
Q45692573	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45692573: set the es label
Q45692573	Les	"hombre del clan Li, de Longxi Didao"
#   Q45692573: set the it label
Q45692573	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45692573: set the pt label
Q45692573	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45692573: set the ca label
Q45692573	Lca	"home del clan Li, de Longxi Didao"
#   Q45692881 (李 of 隴西狄道): mul label = NN
Q45692881	Lmul	"NN"
#   Q45692881: set the nb label
Q45692881	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45692881: set the da label
Q45692881	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45692881: set the sv label
Q45692881	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45692881: set the de label
Q45692881	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45692881: set the es label
Q45692881	Les	"hombre del clan Li, de Longxi Didao"
#   Q45692881: set the it label
Q45692881	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45692881: set the pt label
Q45692881	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45692881: set the ca label
Q45692881	Lca	"home del clan Li, de Longxi Didao"
#   Q45692909 (李 of 隴西狄道): mul label = NN
Q45692909	Lmul	"NN"
#   Q45692909: set the nb label
Q45692909	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45692909: set the da label
Q45692909	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45692909: set the sv label
Q45692909	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45692909: set the de label
Q45692909	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45692909: set the es label
Q45692909	Les	"hombre del clan Li, de Longxi Didao"
#   Q45692909: set the it label
Q45692909	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45692909: set the pt label
Q45692909	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45692909: set the ca label
Q45692909	Lca	"home del clan Li, de Longxi Didao"
#   Q45692937 (李 of 秦州成紀): mul label = NN
Q45692937	Lmul	"NN"
#   Q45692937: set the nb label
Q45692937	Lnb	"mann av Li-slekten, fra Qinzhou Chengji"
#   Q45692937: set the da label
Q45692937	Lda	"mand af Li-slægten, fra Qinzhou Chengji"
#   Q45692937: set the sv label
Q45692937	Lsv	"man av Li-ätten, från Qinzhou Chengji"
#   Q45692937: set the de label
Q45692937	Lde	"Mann des Klans Li, aus Qinzhou Chengji"
#   Q45692937: set the es label
Q45692937	Les	"hombre del clan Li, de Qinzhou Chengji"
#   Q45692937: set the it label
Q45692937	Lit	"uomo del clan Li, da Qinzhou Chengji"
#   Q45692937: set the pt label
Q45692937	Lpt	"homem do clã Li, de Qinzhou Chengji"
#   Q45692937: set the ca label
Q45692937	Lca	"home del clan Li, de Qinzhou Chengji"
#   Q45692964 (李 of 揚州): mul label = NN
Q45692964	Lmul	"NN"
#   Q45692964: set the nb label
Q45692964	Lnb	"mann av Li-slekten, fra Yangzhou"
#   Q45692964: set the da label
Q45692964	Lda	"mand af Li-slægten, fra Yangzhou"
#   Q45692964: set the sv label
Q45692964	Lsv	"man av Li-ätten, från Yangzhou"
#   Q45692964: set the de label
Q45692964	Lde	"Mann des Klans Li, aus Yangzhou"
#   Q45692964: set the es label
Q45692964	Les	"hombre del clan Li, de Yangzhou"
#   Q45692964: set the it label
Q45692964	Lit	"uomo del clan Li, da Yangzhou"
#   Q45692964: set the pt label
Q45692964	Lpt	"homem do clã Li, de Yangzhou"
#   Q45692964: set the ca label
Q45692964	Lca	"home del clan Li, de Yangzhou"
#   Q45692991 (李 of 隴西狄道): mul label = NN
Q45692991	Lmul	"NN"
#   Q45692991: set the nb label
Q45692991	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45692991: set the da label
Q45692991	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45692991: set the sv label
Q45692991	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45692991: set the de label
Q45692991	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45692991: set the es label
Q45692991	Les	"hombre del clan Li, de Longxi Didao"
#   Q45692991: set the it label
Q45692991	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45692991: set the pt label
Q45692991	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45692991: set the ca label
Q45692991	Lca	"home del clan Li, de Longxi Didao"
#   Q45693019 (李 of 隴西狄道): mul label = NN
Q45693019	Lmul	"NN"
#   Q45693019: set the nb label
Q45693019	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45693019: set the da label
Q45693019	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45693019: set the sv label
Q45693019	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45693019: set the de label
Q45693019	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45693019: set the es label
Q45693019	Les	"hombre del clan Li, de Longxi Didao"
#   Q45693019: set the it label
Q45693019	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45693019: set the pt label
Q45693019	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45693019: set the ca label
Q45693019	Lca	"home del clan Li, de Longxi Didao"
#   Q45693047 (李 of 隴西狄道): mul label = NN
Q45693047	Lmul	"NN"
#   Q45693047: set the nb label
Q45693047	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45693047: set the da label
Q45693047	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45693047: set the sv label
Q45693047	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45693047: set the de label
Q45693047	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45693047: set the es label
Q45693047	Les	"hombre del clan Li, de Longxi Didao"
#   Q45693047: set the it label
Q45693047	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45693047: set the pt label
Q45693047	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45693047: set the ca label
Q45693047	Lca	"home del clan Li, de Longxi Didao"
#   Q45697303 (李 of 隴西狄道): mul label = NN
Q45697303	Lmul	"NN"
#   Q45697303: set the nb label
Q45697303	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45697303: set the da label
Q45697303	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45697303: set the sv label
Q45697303	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45697303: set the de label
Q45697303	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45697303: set the es label
Q45697303	Les	"hombre del clan Li, de Longxi Didao"
#   Q45697303: set the it label
Q45697303	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45697303: set the pt label
Q45697303	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45697303: set the ca label
Q45697303	Lca	"home del clan Li, de Longxi Didao"
#   Q45698977 (李 of 隴西狄道): mul label = NN
Q45698977	Lmul	"NN"
#   Q45698977: set the nb label
Q45698977	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45698977: set the da label
Q45698977	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45698977: set the sv label
Q45698977	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45698977: set the de label
Q45698977	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45698977: set the es label
Q45698977	Les	"hombre del clan Li, de Longxi Didao"
#   Q45698977: set the it label
Q45698977	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45698977: set the pt label
Q45698977	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45698977: set the ca label
Q45698977	Lca	"home del clan Li, de Longxi Didao"
#   Q45699052 (李 of 隴西狄道): mul label = NN
Q45699052	Lmul	"NN"
#   Q45699052: set the nb label
Q45699052	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45699052: set the da label
Q45699052	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45699052: set the sv label
Q45699052	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45699052: set the de label
Q45699052	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45699052: set the es label
Q45699052	Les	"hombre del clan Li, de Longxi Didao"
#   Q45699052: set the it label
Q45699052	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45699052: set the pt label
Q45699052	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45699052: set the ca label
Q45699052	Lca	"home del clan Li, de Longxi Didao"
#   Q45699104 (李 of 隴西狄道): mul label = NN
Q45699104	Lmul	"NN"
#   Q45699104: set the nb label
Q45699104	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45699104: set the da label
Q45699104	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45699104: set the sv label
Q45699104	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45699104: set the de label
Q45699104	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45699104: set the es label
Q45699104	Les	"hombre del clan Li, de Longxi Didao"
#   Q45699104: set the it label
Q45699104	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45699104: set the pt label
Q45699104	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45699104: set the ca label
Q45699104	Lca	"home del clan Li, de Longxi Didao"
#   Q45699589 (李 of 潤州): mul label = NN
Q45699589	Lmul	"NN"
#   Q45699589: set the nb label
Q45699589	Lnb	"mann av Li-slekten, fra Runzhou"
#   Q45699589: set the da label
Q45699589	Lda	"mand af Li-slægten, fra Runzhou"
#   Q45699589: set the sv label
Q45699589	Lsv	"man av Li-ätten, från Runzhou"
#   Q45699589: set the de label
Q45699589	Lde	"Mann des Klans Li, aus Runzhou"
#   Q45699589: set the es label
Q45699589	Les	"hombre del clan Li, de Runzhou"
#   Q45699589: set the it label
Q45699589	Lit	"uomo del clan Li, da Runzhou"
#   Q45699589: set the pt label
Q45699589	Lpt	"homem do clã Li, de Runzhou"
#   Q45699589: set the ca label
Q45699589	Lca	"home del clan Li, de Runzhou"
#   Q45699613 (李 of 潤州): mul label = NN
Q45699613	Lmul	"NN"
#   Q45699613: set the nb label
Q45699613	Lnb	"mann av Li-slekten, fra Runzhou"
#   Q45699613: set the da label
Q45699613	Lda	"mand af Li-slægten, fra Runzhou"
#   Q45699613: set the sv label
Q45699613	Lsv	"man av Li-ätten, från Runzhou"
#   Q45699613: set the de label
Q45699613	Lde	"Mann des Klans Li, aus Runzhou"
#   Q45699613: set the es label
Q45699613	Les	"hombre del clan Li, de Runzhou"
#   Q45699613: set the it label
Q45699613	Lit	"uomo del clan Li, da Runzhou"
#   Q45699613: set the pt label
Q45699613	Lpt	"homem do clã Li, de Runzhou"
#   Q45699613: set the ca label
Q45699613	Lca	"home del clan Li, de Runzhou"
#   Q45699639 (李 of 潤州): mul label = NN
Q45699639	Lmul	"NN"
#   Q45699639: set the nb label
Q45699639	Lnb	"mann av Li-slekten, fra Runzhou"
#   Q45699639: set the da label
Q45699639	Lda	"mand af Li-slægten, fra Runzhou"
#   Q45699639: set the sv label
Q45699639	Lsv	"man av Li-ätten, från Runzhou"
#   Q45699639: set the de label
Q45699639	Lde	"Mann des Klans Li, aus Runzhou"
#   Q45699639: set the es label
Q45699639	Les	"hombre del clan Li, de Runzhou"
#   Q45699639: set the it label
Q45699639	Lit	"uomo del clan Li, da Runzhou"
#   Q45699639: set the pt label
Q45699639	Lpt	"homem do clã Li, de Runzhou"
#   Q45699639: set the ca label
Q45699639	Lca	"home del clan Li, de Runzhou"
#   Q45699665 (李 of 潤州): mul label = NN
Q45699665	Lmul	"NN"
#   Q45699665: set the nb label
Q45699665	Lnb	"mann av Li-slekten, fra Runzhou"
#   Q45699665: set the da label
Q45699665	Lda	"mand af Li-slægten, fra Runzhou"
#   Q45699665: set the sv label
Q45699665	Lsv	"man av Li-ätten, från Runzhou"
#   Q45699665: set the de label
Q45699665	Lde	"Mann des Klans Li, aus Runzhou"
#   Q45699665: set the es label
Q45699665	Les	"hombre del clan Li, de Runzhou"
#   Q45699665: set the it label
Q45699665	Lit	"uomo del clan Li, da Runzhou"
#   Q45699665: set the pt label
Q45699665	Lpt	"homem do clã Li, de Runzhou"
#   Q45699665: set the ca label
Q45699665	Lca	"home del clan Li, de Runzhou"
#   Q45699690 (李 of 潤州): mul label = NN
Q45699690	Lmul	"NN"
#   Q45699690: set the nb label
Q45699690	Lnb	"mann av Li-slekten, fra Runzhou"
#   Q45699690: set the da label
Q45699690	Lda	"mand af Li-slægten, fra Runzhou"
#   Q45699690: set the sv label
Q45699690	Lsv	"man av Li-ätten, från Runzhou"
#   Q45699690: set the de label
Q45699690	Lde	"Mann des Klans Li, aus Runzhou"
#   Q45699690: set the es label
Q45699690	Les	"hombre del clan Li, de Runzhou"
#   Q45699690: set the it label
Q45699690	Lit	"uomo del clan Li, da Runzhou"
#   Q45699690: set the pt label
Q45699690	Lpt	"homem do clã Li, de Runzhou"
#   Q45699690: set the ca label
Q45699690	Lca	"home del clan Li, de Runzhou"
#   Q45699766 (李 of 隴西狄道): mul label = NN
Q45699766	Lmul	"NN"
#   Q45699766: set the nb label
Q45699766	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45699766: set the da label
Q45699766	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45699766: set the sv label
Q45699766	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45699766: set the de label
Q45699766	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45699766: set the es label
Q45699766	Les	"hombre del clan Li, de Longxi Didao"
#   Q45699766: set the it label
Q45699766	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45699766: set the pt label
Q45699766	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45699766: set the ca label
Q45699766	Lca	"home del clan Li, de Longxi Didao"
#   Q45699789 (李 of 隴西狄道): mul label = NN
Q45699789	Lmul	"NN"
#   Q45699789: set the nb label
Q45699789	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45699789: set the da label
Q45699789	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45699789: set the sv label
Q45699789	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45699789: set the de label
Q45699789	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45699789: set the es label
Q45699789	Les	"hombre del clan Li, de Longxi Didao"
#   Q45699789: set the it label
Q45699789	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45699789: set the pt label
Q45699789	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45699789: set the ca label
Q45699789	Lca	"home del clan Li, de Longxi Didao"
#   Q45699816 (李 of 隴西狄道): mul label = NN
Q45699816	Lmul	"NN"
#   Q45699816: set the nb label
Q45699816	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45699816: set the da label
Q45699816	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45699816: set the sv label
Q45699816	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45699816: set the de label
Q45699816	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45699816: set the es label
Q45699816	Les	"hombre del clan Li, de Longxi Didao"
#   Q45699816: set the it label
Q45699816	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45699816: set the pt label
Q45699816	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45699816: set the ca label
Q45699816	Lca	"home del clan Li, de Longxi Didao"
#   Q45699868 (李 of 隴西狄道): mul label = NN
Q45699868	Lmul	"NN"
#   Q45699868: set the nb label
Q45699868	Lnb	"mann av Li-slekten, fra Longxi Didao"
#   Q45699868: set the da label
Q45699868	Lda	"mand af Li-slægten, fra Longxi Didao"
#   Q45699868: set the sv label
Q45699868	Lsv	"man av Li-ätten, från Longxi Didao"
#   Q45699868: set the de label
Q45699868	Lde	"Mann des Klans Li, aus Longxi Didao"
#   Q45699868: set the es label
Q45699868	Les	"hombre del clan Li, de Longxi Didao"
#   Q45699868: set the it label
Q45699868	Lit	"uomo del clan Li, da Longxi Didao"
#   Q45699868: set the pt label
Q45699868	Lpt	"homem do clã Li, de Longxi Didao"
#   Q45699868: set the ca label
Q45699868	Lca	"home del clan Li, de Longxi Didao"
#   Q45700460 (李 of 秦州成紀): mul label = NN
Q45700460	Lmul	"NN"
#   Q45700460: set the nb label
Q45700460	Lnb	"mann av Li-slekten, fra Qinzhou Chengji"
#   Q45700460: set the da label
Q45700460	Lda	"mand af Li-slægten, fra Qinzhou Chengji"
#   Q45700460: set the sv label
Q45700460	Lsv	"man av Li-ätten, från Qinzhou Chengji"
#   Q45700460: set the de label
Q45700460	Lde	"Mann des Klans Li, aus Qinzhou Chengji"
#   Q45700460: set the es label
Q45700460	Les	"hombre del clan Li, de Qinzhou Chengji"
#   Q45700460: set the it label
Q45700460	Lit	"uomo del clan Li, da Qinzhou Chengji"
#   Q45700460: set the pt label
Q45700460	Lpt	"homem do clã Li, de Qinzhou Chengji"
#   Q45700460: set the ca label
Q45700460	Lca	"home del clan Li, de Qinzhou Chengji"
#   Q45700483 (李 of 秦州成紀): mul label = NN
Q45700483	Lmul	"NN"
#   Q45700483: set the nb label
Q45700483	Lnb	"mann av Li-slekten, fra Qinzhou Chengji"
#   Q45700483: set the da label
Q45700483	Lda	"mand af Li-slægten, fra Qinzhou Chengji"
#   Q45700483: set the sv label
Q45700483	Lsv	"man av Li-ätten, från Qinzhou Chengji"
#   Q45700483: set the de label
Q45700483	Lde	"Mann des Klans Li, aus Qinzhou Chengji"
#   Q45700483: set the es label
Q45700483	Les	"hombre del clan Li, de Qinzhou Chengji"
#   Q45700483: set the it label
Q45700483	Lit	"uomo del clan Li, da Qinzhou Chengji"
#   Q45700483: set the pt label
Q45700483	Lpt	"homem do clã Li, de Qinzhou Chengji"
#   Q45700483: set the ca label
Q45700483	Lca	"home del clan Li, de Qinzhou Chengji"
#   Q45700509 (李 of 秦州成紀): mul label = NN
Q45700509	Lmul	"NN"
#   Q45700509: set the nb label
Q45700509	Lnb	"mann av Li-slekten, fra Qinzhou Chengji"
#   Q45700509: set the da label
Q45700509	Lda	"mand af Li-slægten, fra Qinzhou Chengji"
#   Q45700509: set the sv label
Q45700509	Lsv	"man av Li-ätten, från Qinzhou Chengji"
#   Q45700509: set the de label
Q45700509	Lde	"Mann des Klans Li, aus Qinzhou Chengji"
#   Q45700509: set the es label
Q45700509	Les	"hombre del clan Li, de Qinzhou Chengji"
#   Q45700509: set the it label
Q45700509	Lit	"uomo del clan Li, da Qinzhou Chengji"
#   Q45700509: set the pt label
Q45700509	Lpt	"homem do clã Li, de Qinzhou Chengji"
#   Q45700509: set the ca label
Q45700509	Lca	"home del clan Li, de Qinzhou Chengji"
#   Q45700685 (李 of 秦州成紀): mul label = NN
Q45700685	Lmul	"NN"
#   Q45700685: set the nb label
Q45700685	Lnb	"mann av Li-slekten, fra Qinzhou Chengji"
#   Q45700685: set the da label
Q45700685	Lda	"mand af Li-slægten, fra Qinzhou Chengji"
#   Q45700685: set the sv label
Q45700685	Lsv	"man av Li-ätten, från Qinzhou Chengji"
#   Q45700685: set the de label
Q45700685	Lde	"Mann des Klans Li, aus Qinzhou Chengji"
#   Q45700685: set the es label
Q45700685	Les	"hombre del clan Li, de Qinzhou Chengji"
#   Q45700685: set the it label
Q45700685	Lit	"uomo del clan Li, da Qinzhou Chengji"
#   Q45700685: set the pt label
Q45700685	Lpt	"homem do clã Li, de Qinzhou Chengji"
#   Q45700685: set the ca label
Q45700685	Lca	"home del clan Li, de Qinzhou Chengji"
#
# -------------------------------------------------------------------------
# THE CLAN PREFIX, on a NAMED person. Not one of the 177 above.
#
# Ruled 2026-08-29: put Futohime in the queued clan block and implement the idea
# in question. The idea is the clan prefix, and it is already carried by every
# other CJK person named -- checked live that day: Q24890131 reads "Mononobe no
# Ikofutsu", Q135579474 "Kitajima no Tokitaka", Q135579480 "Kitajima no
# Yasutaka". Futohime is the one straggler.
#
# The instruction is older and unambiguous: her name becomes
# "Mononobe no Futohime". Live 2026-08-29 the item read en "Futohime", with mul,
# ja and zh all empty and no aliases.
#
# The outgoing "Futohime" is kept as an Amul rather than lost: mul was empty, so
# nothing is overwritten and the bare given name stays searchable.
#
# ja and zh are left alone for the same reason the block above leaves them alone.
# Her Geni name is 太媛, so 物部太媛 is the obvious Japanese form -- and "obvious"
# is not the standard here, and it has not been ruled on.
# -------------------------------------------------------------------------
#   Q11443857: keep the outgoing label as an alias before replacing it
Q11443857	Amul	"Futohime"
#   Q11443857 Futohime: mul label = Mononobe no Futohime
Q11443857	Lmul	"Mononobe no Futohime"
#   Q11443857: set the en label
Q11443857	Len	"Mononobe no Futohime"
"""


_WD_RELATIONS = None


def load_wd_relations():
    """`(kids_of, parents_of, wd_fathers, wd_mothers)` from relations.tsv and the live values, loaded once:
    the duplicate guard reads it before the pick as well as after (Emma, 2026-12-08)."""
    global _WD_RELATIONS
    if _WD_RELATIONS is not None:
        return _WD_RELATIONS
    kids_of = {}
    parents_of = {}
    #: `P22`/`P25` kept apart, for the single-value guard at the end of the run.
    wd_fathers, wd_mothers = {}, {}
    rel = ROOT / "out" / "wikidata" / "relations.tsv"
    if rel.exists():
        with open(rel, encoding="utf-8") as f:
            f = (ln.replace("wd:", "") for ln in f)  # relations.tsv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(f, delimiter="	"):
                if row.get("p40"):
                    kids_of[row["qid"]] = [x for x in row["p40"].split(";") if x]
                ps = [x for c in ("p22", "p25") for x in (row.get(c) or "").split(";") if x]
                if ps:
                    parents_of[row["qid"]] = ps
                for c, into in (("p22", wd_fathers), ("p25", wd_mothers)):
                    for x in (row.get(c) or "").split(";"):
                        if x:
                            into.setdefault(row["qid"], set()).add(x)
        print(f"{len(kids_of):,} items with a P40 child list, for the duplicate guard")
        print(f"{len(parents_of):,} items with a P22/P25 parent, for the rival-parent "
              f"guard ({len(wd_fathers):,} with a father, {len(wd_mothers):,} with a "
              f"mother, for the single-value guard)")

    # The store predates most of the ledger, so a person created this week has no row in
    # it. `reports/garborg-live-values.tsv` is refreshed every run and carries the current
    # statements for exactly those people, which is where a fresh rival would show up.
    live = ROOT / "reports" / "garborg-live-values.tsv"
    if live.exists():
        with open(live, encoding="utf-8") as f:
            f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # the table stores wd:Qn (2026-11-29)
            for row in csv.DictReader(f, delimiter="	"):
                if row.get("property") in ("P22", "P25") and row.get("value", "").startswith("Q"):
                    parents_of.setdefault(row["qid"], [])
                    if row["value"] not in parents_of[row["qid"]]:
                        parents_of[row["qid"]].append(row["value"])
                    into = wd_fathers if row["property"] == "P22" else wd_mothers
                    into.setdefault(row["qid"], set()).add(row["value"])
    else:
        print("WARNING: out/wikidata/relations.tsv missing - duplicate guard is OFF")
    _WD_RELATIONS = (kids_of, parents_of, wd_fathers, wd_mothers)
    return _WD_RELATIONS


def compose(our_items, fam, rng, ring_seeds=None, not_eligible=frozenset()):
    """`{geni_id: why}` -- the people this run creates, per `docs/daily-algorithm.md`.

    **The revised algorithm, 2026-08-26**, written after a run of 50 creations was stopped
    partway through: creating individuals with all of their children is not a thing to do.
    The old shape drew 28 of its 50 from one component -- five couples with their *entire*
    children, one of which had eleven.

    The new shape is two caps, one substitution and one free rule:

    1. **The spine, always, outside the caps.** The ancestral couples from Arne to Bergitte to
       Charlemagne are always made. Both saved paths are walked, so the downward line advances
       every run as well as the line up to Charlemagne -- the previous run was suspected of not
       producing the critical downward path, and it had not: all 16 steps of
       `paths/bergitte-to-emma.tsv` were uncreated.
    2. **`CHILDREN_PER_RUN` children.** A random person who has an uncreated child gets
       **one** child.
    3. **The substitution.** A person whose marriage is childless generates their spouse
       instead. So a person picked in step 2 who has a spouse we lack and no child to add
       contributes the spouse. There is **no independent spouse bucket** -- the earlier separate
       spouse count was revised away in the same message.
    4. **`PARENTS_PER_RUN` parents.** A random person missing a parent gets one, and the next
       run generates that child's parent.
    5. **Free parents, not counted against that cap.** Where a child is present and appears to
       have a single mother or single father, the next run gives them their parents for free.

    `have` is the ball: every Geni id we can already point at a Wikidata item.
    `fam` is `reports/derived-family.csv` keyed by Geni id.
    """
    ring_seeds = our_items if ring_seeds is None else ring_seeds

    def kin(g, col):
        # The strip is load-bearing: `derived-family.csv` separates with ` | `, and
        # returning the raw token made 59 people a run resolve to nothing.
        return [x.strip() for x in re.split(r"[,;|]", (fam.get(g) or {}).get(col) or "")
                if x.strip() and x.strip() in fam]

    picked, why = {}, []

    def take(gid, reason):
        # `not_eligible`: people no later gate would let through (no FamilySearch id), so they never
        # take a slot (Emma, 2026-12-08).
        if gid and gid not in our_items and gid not in picked and gid not in not_eligible:
            picked[gid] = reason
            return True
        return False

    # --- 2 & 3. children, or a spouse where the marriage is childless -----------
    # The seed pool, not the whole ledger: spine steps are excluded upstream.
    pool = sorted(ring_seeds)
    rng.shuffle(pool)
    kids = spouses_instead = 0
    for g in pool:
        if kids + spouses_instead >= CHILDREN_PER_RUN:
            break
        new_kids = [k for k in kin(g, "children") if k not in our_items and k not in picked
                    and k not in not_eligible]
        if new_kids:
            # ONE child, not all of them. This is the change.
            if take(rng.choice(new_kids), f"child of {g}"):
                kids += 1
            continue
        new_spouses = [x for x in kin(g, "spouses")
                       if x not in our_items and x not in picked and x not in not_eligible]
        if new_spouses and take(rng.choice(new_spouses), f"spouse of childless couple {g}"):
            spouses_instead += 1
    why.append(f"2. {kids}/{CHILDREN_PER_RUN} children, one per person")
    why.append(f"3. {spouses_instead} spouses instead, where the marriage had no child "
               f"left to add")

    # --- 4. parents --------------------------------------------------------------
    rng.shuffle(pool)
    parents = 0
    for g in pool:
        if parents >= PARENTS_PER_RUN:
            break
        missing = [p for p in kin(g, "father") + kin(g, "mother")
                   if p not in our_items and p not in picked and p not in not_eligible]
        if missing and take(rng.choice(missing), f"parent of {g}"):
            parents += 1
    why.append(f"4. {parents}/{PARENTS_PER_RUN} parents, one per person")

    # --- 5. free parents for anyone half-attached --------------------------------
    # The rolling rule. A person with one parent linked and the other never created is
    # the structural wart the old algorithm left behind; this closes them as it goes.
    # **Every half-attached person is eligible; the budget is
    # `FREE_PARENTS_FREE + half the rest`.**
    # The specified formula. The eligible set is counted first and the budget derived from it, so the
    # number is a function of the backlog rather than of iteration order.
    eligible = []
    # Bounded the same way: a half-attached person 40 hops out is still a real wart,
    # but repairing it is not what 'one hop a day from Arne' means.
    for g in sorted(set(ring_seeds) | set(picked)):
        father, mother = kin(g, "father"), kin(g, "mother")
        if not father or not mother:
            continue
        known = [x for x in father + mother if x in our_items or x in picked]
        absent = [x for x in father + mother if x not in our_items and x not in picked
                  and x not in not_eligible]
        if known and absent:
            eligible.append((g, absent[0]))
    budget = free_parent_budget(len(eligible))
    rng.shuffle(eligible)
    free = 0
    for g, missing in eligible:
        if free >= budget:
            break
        if take(missing, f"free parent: {g} had only one"):
            free += 1
    why.append(f"5. {free} free parents of {len(eligible)} eligible "
               f"({FREE_PARENTS_FREE} free + half the remaining = {budget}), outside the cap")

    # ⛔ **REPORT THE PICK AGAINST THE DAILY CAP.** `DAILY_CREATION_CAP` is a ceiling on what the
    # bot account can actually mint before Wikidata starts refusing -- measured at 642 on
    # 2026-09-19 -- so a composition that sails past it is not ambitious, it is a composition
    # whose tail will come back `no-automatic-entity-id`. It is REPORTED rather than enforced
    # because the mandatory categories above are deliberately outside every cap: the free
    # parents say so on the line above, and the priority ancestor ring is uncapped by
    # construction. Silently trimming those to fit a number would defeat both rulings.
    why.append(f"6. {len(picked)} people picked against a {DAILY_CREATION_CAP}/day cap"
               + (f" -- OVER by {len(picked) - DAILY_CREATION_CAP}, expect the tail to be"
                  " refused as no-automatic-entity-id"
                  if len(picked) > DAILY_CREATION_CAP else ""))

    return picked, why


def main():
    # `--skip-nn` is a per-run choice, not a rule. Ruled 2026-08-24 that the NN people were
    # not worth creating -- for THAT run only. The
    # standing rule in `CLAUDE.md` is that redacted people go in, with the marker in
    # `mul` and a formulaic description elsewhere, so this must not become the default.
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-nn", action="store_true",
                    help="omit redacted/NN people from this batch (a per-run choice)")
    # **Ruled 2026-08-25:** there are far too many people to do everything, so the focus is
    # ancestry and the in-laws that reach the target item. Without this the frontier is every
    # edge out of every item that has a QID -- 138 creations in all directions on the day this
    # was added -- and most of them lead away from the target rather than toward Charlemagne or
    # toward Arne.
    #
    # The roster is a file of Geni ids, one per line or in a `geni_id` column;
    # `reports/charlemagne-route.csv` is the 399-step spine to Charlemagne and
    # `paths/isolate-geni-aadne-eivindson-garborg-1851-1924.tsv` is the pair of paths to Arne.
    # Spouses of roster members are kept too -- those are the in-laws named.
    ap.add_argument("--roster", action="append", default=[], metavar="FILE",
                    help="restrict the ring to these Geni ids (repeatable)")
    # **The ledger is only what the account created.** `reports/charlemagne-route.csv` carries
    # 383 people who already had a Wikidata item long before this programme, with their QIDs in
    # a `qid` column — and the "both ends must exist" rule needs those to count as existing,
    # or the ring around them is empty and the route can never be worked. Without this the
    # roster filter cut the ring to zero: the 41 items made by hand are Arne's family, and
    # the route is a separate ancestry that touches them only at the far end.
    ap.add_argument("--known", action="append", default=[], metavar="FILE",
                    help="CSV/TSV with geni_id and qid columns of items that already exist")
    # **In-laws are opt-in, because they are the bulk.** With the Charlemagne route as the
    # roster, the spine itself needs 16 creations and adding spouses took that to 510 --
    # far past the "up to 4 people a day" the queue asks for. The spine first, the in-laws
    # when the spine is done.
    ap.add_argument("--in-laws", action="store_true",
                    help="also include spouses of roster members")
    ap.add_argument("--compose", action="store_true",
                    help="build the batch to docs/batch-rules.md instead of taking the "
                         "whole one-edge ring: spine couple, 4 random parent sets, 4 "
                         "random families off a solitary individual, 1 existing couple's "
                         "children, and the sibling links the additions pass emits.")
    ap.add_argument("--exclude", action="append", default=[], metavar="QS",
                    help="a .qs already produced today; everyone it CREATES is held out of "
                         "this batch. Two runs on the same day both see a ledger that has "
                         "not caught up yet, so without this the second run re-creates "
                         "people the first one already makes -- 4 of 9 on the first attempt.")
    ap.add_argument("--roster-is-frontier", action="store_true",
                    help="take the roster AS the people to create, instead of using it to "
                         "filter the one-edge ring. Needed for the spine, whose middle sits "
                         "many edges from anyone holding a QID. Every guard still applies.")
    ap.add_argument("--seed", type=int, default=0, metavar="N",
                    help="seed for --compose, so a run is reproducible.")
    ap.add_argument("--no-refresh", action="store_true",
                    help="do NOT read the Wikidata contributions first. Only for offline "
                         "work: the batch is then built against whatever the ledger last "
                         "recorded, which is how already-made items get re-created.")
    ap.add_argument("--limit", type=int, default=0, metavar="N",
                    help="create only the N people closest to Arne (0 = no limit)")
    args = ap.parse_args()

    # **A bare run is a DIFFERENT PROGRAM, and it overwrites a committed day.**
    #
    # Measured 2026-08-27 by doing it: bare, this emits **272 creations**; with `--compose` --
    # the flag `build-daily-batch.py` passes, and where `CHILDREN_PER_RUN`, `PARENTS_PER_RUN`,
    # `FREE_PARENTS_FREE` and `SIBLING_CAP` all live -- it emits **34**. The bare path is not a
    # smaller daily algorithm; it skips the algorithm.
    #
    # Both write `reports/wikidata-garborg-day.txt`, so a bare run silently replaces a batch that
    # may already have been run, and `--compose` itself ADVANCES the sequence: it consumes and
    # rewrites `reports/garborg-carry-forward.tsv`, so re-running it on the same day produced a
    # batch differing by 19 people out and 17 in -- the next hop, not today's.
    #
    # `--roster` runs are a real second mode and stay allowed. What is refused is the
    # argument-free invocation, which has no purpose except the mistake.
    if not args.compose and not args.roster:
        sys.exit(
            "refusing an argument-free run: it skips the daily caps (272 creations against 34) "
            "and overwrites reports/wikidata-garborg-day.txt, which may be a day already run.\n"
            "  the daily batch:  python scripts/build-daily-batch.py\n"
            "  this script only: --compose (the daily algorithm) or --roster FILE")

    # **The contributions are read EVERY run, before anything else.**
    #
    # Ruled 2026-08-28: the ledger must not be built as a separate step; the script goes through
    # the contributions and updates the ledger every time. It was separate, and it cost exactly
    # what was predicted: a batch built at 17:33 used a ledger refreshed hours earlier, so
    # `Q141198835` Bergitte Gunnbjørnsdatter Aukland — the hinge of all three lines, created
    # minutes before — read as missing, and the spine reported the Charlemagne path as unable to
    # reach her.
    #
    # It **fails the run** rather than falling back to the file on disk. A stale ledger does not
    # look like an error, it looks like work to do, and the work it invents is re-creating items
    # that already exist.
    if args.compose and not args.no_refresh:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "refresh-garborg-ledger.py")],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            sys.exit("the ledger refresh failed, so the batch would be built against a stale "
                     "picture of what has already been created:\n"
                     + (r.stderr or r.stdout)[-800:])
        print((r.stdout or "").strip().splitlines()[-1] if r.stdout.strip() else
              "ledger refreshed")

        # **And the live values, for the same reason.** `add()` drops a statement the item
        # already holds by checking `reports/garborg-live-values.tsv`; if that file is stale the
        # check silently passes and the batch re-emits work already done. Measured
        # 2026-08-27: the file was 21 hours old and covered 131 of 209 ledger items, so 78
        # people had no dedupe at all. This is the same defect as the ledger being refreshed
        # separately, ruled on the same day: the script goes through the contributions and
        # updates the ledger every time.
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "refresh-live-values.py")],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        if r.returncode != 0:
            sys.exit("the live-values refresh failed, so every duplicate check would silently "
                     "pass and the batch would re-emit statements already on Wikidata:\n"
                     + (r.stderr or r.stdout)[-800:])
        # ⛔ **AND ITS REDIRECT WARNING, NOT ONLY ITS LAST LINE.** The refresh names every requested
        # item that did not come back (merged away, so a redirect, or deleted); keeping only the
        # last line dropped that list from every run's log, which is how an item forced onto a
        # redirect goes unseen (queue item on scripts that force redirects, 2026-09-28).
        _lines = (r.stdout or "").strip().splitlines()
        _warn = next((k for k, l in enumerate(_lines) if "did not come back" in l), None)
        if _warn is not None:
            print(chr(10).join(_lines[_warn:_warn + 40]))
        print(_lines[-1] if _lines else "live values refreshed")

        # **And the name items already created, which is the SAME BUG a third time.**
        # Reported 2026-09-05: the most recently run QuickStatements tried to make duplicate
        # surnames again -- `Låge-Håland`, refused by Wikidata because `Q141257135`
        # already held that label and description, which then broke the four `LAST` lines
        # after it.
        #
        # `refresh-created-name-items.py` was written on 2026-08-30 against exactly this and
        # **nothing ever called it**, so `reports/created-name-items.tsv` sat at 18 rows from a
        # hand-run while items kept being created. A name item has no `P2600`, so the ledger
        # refresh above cannot see it; this reads the contributions for page creations whose
        # `P31` is a name class, and follows redirects so a merged-away item resolves to its
        # survivor.
        #
        # The other three lookups all failed on this token and each for its own reason: the
        # offline store predates the item, the bearers do not point at it yet, and
        # `wbsearchentities` is asynchronous -- an item created minutes ago is not in the
        # search index, so the live check is exactly blind to the newest duplicates, which are
        # the ones a daily batch makes. This source has no such lag.
        #
        # `CLAUDE.md` § *Code that is WRITTEN but never CALLED is not done* -- the fifth in that
        # table, and the second found today.
        r = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "refresh-created-name-items.py")],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            sys.exit("the created-name-items refresh failed, so the batch would re-propose "
                     "name items that already exist and QuickStatements would refuse them "
                     "mid-run, breaking every LAST line after:\n"
                     + (r.stderr or r.stdout)[-800:])
        print((r.stdout or "").strip().splitlines()[-1] if r.stdout.strip() else
              "created name items refreshed")

    our_items = ledger()
    # ⛔ **A MERGED ITEM IS FOLLOWED TO ITS TARGET, NEVER EDITED. 2026-09-28** (queue item on
    # scripts that force redirects): the ledger keeps the QID an item had when we first met it,
    # and a merge since leaves that QID a redirect; every statement then went to the redirect.
    # The live item shards record each redirect (`from` -> `to`), so the ledger follows them here.
    _merged = ledger_redirects()
    if _merged:
        our_items = {g: _merged.get(q, q) for g, q in our_items.items()}
        print(f"ledger: {len(_merged)} merged-away QID(s) followed to their targets, e.g. "
              f"{sorted(_merged.items())[:3]}")
    # **`linked` is every Geni id Wikidata already carries a `P2600` for. `have` is not.**
    #
    # These are two different questions and conflating them cost a run: `have` seeds the
    # FRONTIER ("everyone one edge from somebody with a QID"), so folding 517,750 ids into it
    # made the frontier most of the tree and the build never finished. `linked` answers only
    # "would creating this person duplicate an item", which is a set lookup.
    #
    # The gap this closes was caught by `tests/test_p2600_batches.py` on `5101295410550070399`,
    # whose item exists and was about to be duplicated. The parent-`P40` duplicate guard does
    # not cover it: that fires when a PARENT has an unmatched child item, and here the person
    # themselves is already present.
    #
    # This is the offline half of the check that was refused in its live form -- no live
    # `P2600` check -- and it costs nothing, because the file is on disk. It is a floor, not the
    # whole answer: the map predates most of the hand-made items, which is why
    # `scripts/refresh-garborg-ledger.py` reads the contributions separately.
    any_wikidata_item = {}
    p2600_all = ROOT / "out" / "wikidata" / "p2600-all.tsv"
    if p2600_all.exists():
        with open(p2600_all, encoding="utf-8") as f:
            f = (ln.replace("wd:", "") for ln in f)  # p2600-all.tsv may store wd:Qn (2026-11-29)
            for row in csv.reader(f, delimiter="\t"):
                if len(row) >= 2 and row[0].startswith("Q") and row[1].strip().isdigit():
                    any_wikidata_item.setdefault(row[1].strip(), row[0])
        print(f"{len(any_wikidata_item):,} Geni ids already carry a P2600 somewhere on Wikidata")
    else:
        print("WARNING: out/wikidata/p2600-all.tsv missing - a person whose item nobody here "
              "made is invisible and could be created twice")

    def father_item(dad):
        """The QID for a patronymic's `P144` *based on*, or `None`.

        **Reported 2026-09-02:** patronymics were not getting the names they derive from, which
        is essential to the specified algorithm. The cause was scope, not a missing feature:
        `namemodel.statements_for` has taken a `father_qid` since it was written, and both call
        sites passed one -- but they looked the father up in `our_items`, **the 1,179-row
        ledger**, when 518,855 Geni ids carry a `P2600` on Wikidata. So `P144` fired only where
        the father happened to have been made by hand. Measured before the change: 6 `P5056`
        statements, 2 with `P144`.

        **The ledger first, then any `P2600` -- and the correspondence union NOT at all.** Those
        first two are direct statements of identity: one made by hand, one Wikidata already
        holds.
        `known_pair` is 568,535 wide and includes positional-walk-inferred pairs, which
        `reports/positional-walk-reliability.md` measures at 2.8-4.8% error. A wrong `P144` does not
        merely mis-rank something -- it asserts this patronymic derives from THAT man, which is
        a false claim about a named person. `CLAUDE.md`: labels confirm a position, they never
        choose one, and the same caution applies to a father.
        """
        if not dad:
            return None
        return our_items.get(dad) or any_wikidata_item.get(dad)

    # **A P2600 is not the only way we know somebody already has an item -- and on 2026-09-01 it
    # let a duplicate through.** `Q550343` *Welf I, Duke of Bavaria*, an item with 27 sitelinks,
    # was re-created by a batch as `Q141249742` -- reported as an error with no obvious cause.
    #
    # Welf carried **no `P2600` at all**, so the map above could not see him. The positional walk could,
    # and did: `4927821250240067090 -> Q550343` was in `reports/positional-walk-pairs.tsv` on 2026-08-26,
    # a week before the batch, and `reports/synoptic-correspondence.tsv` recorded it as
    # `structural;positional-walk` -- two independent sources.
    #
    # **The rule was already known and applied in the wrong script.**
    # `scripts/build-parent-candidates.py` treats the correspondence as authoritative for "this
    # person is spoken for", with a comment recording exactly this failure: most of them already
    # have an identification on Wikidata. The script that CREATES items never
    # learned it. That is `CLAUDE.md` § *Code that is WRITTEN but never CALLED*, one level up --
    # the lesson landed, in one place only.
    #
    # **Held, not linked, matching how the `P2600` guard already behaves.** A positional walk pair carries
    # a measured 2.8-4.8% error, so some of these will be wrong -- and the two outcomes are not
    # symmetric. Holding a creation costs a day, because tomorrow's batch runs again; creating a
    # duplicate costs a manual merge on Wikidata, which is what this is written against.
    correspondence = ROOT / "reports" / "synoptic-correspondence.tsv"
    #: Sources that infer an identity rather than state it; see `_known_qid` below.
    # "zipper" is the positional walk's tag before 2026-10-06, kept until every file is rebuilt.
    INFERRED_SOURCES = {"positional-walk", "zipper", "structural"}
    known_pair = {}
    if correspondence.exists():
        with open(correspondence, encoding="utf-8") as f:
            f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # synoptic-correspondence.tsv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(f, delimiter="	"):
                g, q = (row.get("geni_id") or "").strip(), (row.get("qid") or "").strip()
                if g and q:
                    known_pair.setdefault(g, (q, row.get("sources") or "?"))
        print(f"{len(known_pair):,} Geni ids identified with an item in the correspondence union")
    # The CBDB join (Emma, 2026-10-03) is an identification like the correspondence: the person
    # is linked to the existing item, never created. It is NOT one of our items, so it stays out
    # of `ledger()`: there it widened the universe walk through the CBDB families into Korea
    # (CI, 2026-10-03: Buyeo Taebi inside the group).
    _cbdb = cbdb_identifications()
    for g, q in _cbdb.items():
        known_pair.setdefault(g, (q, "cbdb"))
    print(f"{len(_cbdb):,} Geni ids identified with an item through their CBDB id")
    for path in args.known:
        with open(path, encoding="utf-8") as f:
            head = f.readline()
            f.seek(0)
            rd = csv.DictReader(f, delimiter="\t" if "\t" in head else ",")
            n = 0
            for row in rd:
                # `candidate_qid` is what `reports/spine-already-on-wikidata.tsv` calls the
                # column, and that file is the canonical list of spine people who already have
                # an item. Without this it reads as having no QIDs at all and the batch offers
                # to CREATE seven people who exist -- the Q2183430 failure, on the exact
                # population most carefully checked against it.
                g = (row.get("geni_id") or "").strip()
                q = (row.get("qid") or row.get("candidate_qid") or "").strip()
                if g.isdigit() and q.startswith("Q") and g not in our_items:
                    our_items[g] = q
                    n += 1
        print(f"{n} already-existing items read from {path}")
    table = translit()
    _PLACES = _places_table()
    print(f"{len(_PLACES):,} people have a birth or death place for their description")
    plan = load_plan()
    fam_p, fam_c, fams, famc = read_tree()
    print(f"{len(our_items)} people already carry a QID; {len(table)} tokens transliterated")

    # Everyone one edge away from somebody who has a QID.
    to_create = {}
    if args.roster_is_frontier:
        # **The roster IS the frontier.** `--roster` alone cannot build the spine: it FILTERS
        # the one-edge ring, and steps 4-22 sit many edges away from anybody holding a QID --
        # that distance is the whole reason the spine needs building. Filtering a ring they are
        # not in returns nothing, which reads as "no work to do".
        #
        # This is the mode `queue.md`'s pinned last item asks for: *"queue says to build the
        # thing that makes a lot of them"*. Every other guard still applies -- the modern
        # cutoff, the duplicate guard, `linked`, `--exclude` -- so it is a different way of
        # CHOOSING people, not a way of skipping checks.
        for path in args.roster:
            text = Path(path).read_text(encoding="utf-8")
            for gid in re.findall(r"(?:geni:)?(\d{10,})", text):
                if gid not in our_items:
                    to_create.setdefault(gid, "")
        print(f"--roster-is-frontier: {len(to_create)} people taken straight from "
              f"{len(args.roster)} roster file(s), not from the one-edge ring")
    else:
        for person in our_items:
            for fam in fams.get(person, []) + famc.get(person, []):
                for other in set(fam_p.get(fam, [])) | set(fam_c.get(fam, [])):
                    if other not in our_items:
                        to_create.setdefault(other, fam)
        print(f"{len(to_create)} people one edge away and not yet on Wikidata")

    # **There is no birth-year filter, deliberately.** `MODERN_CUTOFF = 1880` lived here
    # from 2026-08-25 to 2026-08-27. It came from one objection to one person on one day,
    # generalised into a demographic exclusion nobody asked for, and it was dead code under
    # `--compose` the whole time, filtering a ring that `compose()` then replaced while
    # printing a reassuring "112 dropped". Ruled **totally undesired** on 2026-08-27, and the
    # person in question was explicitly wanted. Do not reintroduce it in any form.

    if args.roster:
        # **Find the ids by pattern, not by parsing the file's shape.** Two attempts
        # failed before this one, both silently: the first accepted only bare digits and
        # missed `geni:6000000003492005116`; the second sniffed the delimiter from line
        # one, which in a path file is a `#` comment with no tab, so a TSV was read as
        # CSV and every row came back as one uncut string. Both reported "0 ids" and cut
        # the ring to nothing, which looks exactly like "there is no work to do".
        wanted = set()
        for path in args.roster:
            text = Path(path).read_text(encoding="utf-8")
            found = set(re.findall(r"(?:geni:)?(\d{10,})", text))
            print(f"  {len(found)} Geni ids in {path}")
            wanted |= found

        # **In-laws means SPOUSES, not everyone in the family.** The first cut unioned
        # every parent and child of every family a roster member appears in, which took the
        # ring from 138 to 2569 -- it pulled in whole sibling sets and their descendants,
        # which is the sprawl the roster exists to stop. A spouse is the *other parent* of
        # a family the roster member parents, and that is all this adds.
        near = set(wanted)
        if args.in_laws:
            for person in wanted:
                for fam in fams.get(person, []):
                    near |= set(fam_p.get(fam, []))
        before = len(to_create)
        to_create = {g: f for g, f in to_create.items() if g in near}
        print(f"roster: {len(wanted)} ids from {len(args.roster)} file(s); "
              f"ring cut {before} -> {len(to_create)} (roster members and their in-laws)")

    # ---- THE COMPOSITION replaces the ring entirely, when asked for -------------
    if args.compose:
        fam_rows = {}
        with open(ROOT / "reports" / "derived-family.csv", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                fam_rows[row["geni_id"]] = row
        # Seeded so a run is reproducible and reviewable. `Math.random`-style
        # irreproducibility would make a batch impossible to explain after the fact.
        rng = random.Random(args.seed)
        # **The seed pool is the Wikidata subgraph reachable from Arne — the specified
        # algorithm.**
        #
        # Not the ledger, which is "every item the account has made" and therefore includes the
        # Izumo and Kitajima work; not a hop radius, which was invented here and cut a batch
        # to 7.
        # A person seeds a ring when Wikidata already connects them to Arne by any chain of
        # relationship statements, however long.
        our_wikidata_subgraph = wikidata_subgraph(universe=set(our_items.values()))
        ring_seeds = {g for g, q in our_items.items() if q in our_wikidata_subgraph}
        # ⛔ **ONE STEP BEYOND THE UNIVERSE IS PART OF THE RULE, NOT AN EXTENSION OF IT.** Ruled
        # 2026-09-17: edits go *"to things that actually are allowed to have valid edits put on
        # them ... they must be in the universe or one step beyond the universe. As all edits
        # go."* `compose` already reaches exactly one relationship out of `ring_seeds` when it
        # picks creations; this names that same reach as a set of QIDs so the other emitters can
        # ask the question instead of each inventing an answer.
        # ⛔ **THE QIDs ARE ALREADY IN THE TABLE. THE FIRST VERSION WENT ROUND THEM AND GOT 0.**
        # `derived-family.csv` carries `father_qid`, `mother_qid` and `spouse_qids` directly, and
        # the first attempt ignored them, mapped `father`/`mother`/`children`/`spouse` through
        # the ledger, and asked for a column named **`spouse`** when the file says **`spouses`**.
        # It wrote `one_step: 0`, so the gate became universe-only -- stricter than the rule it
        # was implementing -- and **refused 223 legitimate targets**. Found by recomputing it by
        # hand against the same file: 3,237 in the universe, 857 of them present here, 223
        # relatives outside it.
        #
        # Children are the exception and still go through the ledger: the file has `children` as
        # Geni ids and a `child_count`, but no `child_qids` column to read.
        one_step_qids = set()
        for _g in ring_seeds:
            _row = fam_rows.get(_g) or {}
            for _col in ("father_qid", "mother_qid", "spouse_qids"):
                for _q in re.split(r"[,;|\s]+", _row.get(_col) or ""):
                    _q = _q.strip()
                    if _q.startswith("Q") and _q not in our_wikidata_subgraph:
                        one_step_qids.add(_q)
            for _k in re.split(r"[,;|]", _row.get("children") or ""):
                _q = our_items.get(_k.strip())
                if _q and _q not in our_wikidata_subgraph:
                    one_step_qids.add(_q)
        print(f"one step beyond the universe: {len(one_step_qids)} items")
        # ⛔ **THE ITEMS AN EMITTER MAY EDIT, DECIDED ONCE, BEFORE ANY EMITTER RUNS.** Reported
        # 2026-09-24: *"the logic should simply never create any statements affecting them"*.
        # `our_items` is the whole ledger -- 442 Jan-1 entry points, the Izumo and Tanba rosters
        # -- and every walk over it generated statements that `refuse_non_local` then deleted,
        # leaving their comments behind in the batch and on the site. `our_items` stays the
        # ledger for LOOKUPS (who already has an item, so nobody is created twice); `editable`
        # is who may be the SUBJECT of an edit. An entry point the universe reaches on its own
        # is in it, and so becomes editable, with nothing else to switch.
        editable = set(our_wikidata_subgraph) | set(one_step_qids)
        editable_items = {g: q for g, q in our_items.items() if q in editable}
        # ⛔ **THE SENDER HAS TO BE ABLE TO ASK THE SAME QUESTION.** `wikidata-edit-run.py` reads
        # a batch off disk hours later, in a workflow, with no tree and no subgraph, so it cannot
        # recompute this -- and a gate that exists only in the composer is one stale artifact
        # away from being no gate at all, which is exactly how 2026-09-17 went. Writing it out
        # makes it **one** rule with two readers rather than two implementations, which is
        # `CLAUDE.md` § *A GUARD IN ONE EMITTER IS NOT A GUARD*.
        _universe_out = ROOT / "out" / "wikidata" / "edit-universe.json"
        _universe_out.parent.mkdir(parents=True, exist_ok=True)
        _universe_out.write_text(json.dumps({
            "universe": ["wd:" + q for q in sorted(our_wikidata_subgraph)],  # edit-universe.json writes wd:Qn (2026-11-29)
            "one_step": ["wd:" + q for q in sorted(one_step_qids)],
        }), encoding="utf-8")
        print(f"wrote {_universe_out.relative_to(ROOT)} "
              f"({len(our_wikidata_subgraph):,} + {len(one_step_qids):,} QIDs)")
        write_composed_labels()
        print(f"contiguous group from Arne {ARNE_QID} and Bureus {BUREUS_QID}, through the "
              f"account's own "
              f"items: {len(our_wikidata_subgraph)} items; {len(ring_seeds)} of {len(our_items)} ledger people seed")
        # **A timer that fires silently is a timer nobody can check.** Both lists print every
        # run, so the day one switches on is visible in the output rather than inferred.
        for qid, label in active_entry_points():
            print(f"  entry point LIVE  {qid} {label}")
        for qid, label, when in pending_entry_points():
            print(f"  entry point PENDING {qid} {label} — switches on {when}")
        if not ring_seeds:
            sys.exit(f"no ledger person is in the group reachable from {ARNE_QID}/{BUREUS_QID} "
                     f"— that is a broken join over relations.tsv/garborg-live-values.tsv, not "
                     f"an unconnected Arne")
        # ⛔ **THE PICK IS MADE FROM THE PEOPLE WHO MAY BE CREATED, NOT FILTERED AFTER IT** (Emma, 2026-12-08:
        # "we shouldn't be choosing 32 random individuals and then filtering them further. The 32 selected
        # individuals should be of the population of individuals we're allowed to use"; the order she gave is
        # the ring, then the FamilySearch gate, then the duplicate guard and the universe gate, then the pick).
        # Run 47963599531 picked 32 of 733 and the later gates left 0. No person is created without a
        # FamilySearch id (compose-published-batch.familysearch_required), so a person without one is not
        # eligible to be picked at all.
        family_source("", "", "")                       # loads `_FS_IDS`
        _removed_fs = removed_fs_ids()
        # A FamilySearch-keyed person (`FS…`) is eligible: this builder does not write them (it skips any key that is
        # not digits), so the picked ones are handed to build-familysearch-day.py through priority-ring.json below.
        # Run 48303806612 picked 25 of them and wrote 0; run 48446237072, with them excluded, picked none at all.
        not_eligible = {g for g in fam_rows
                        if g not in our_items and (not (g.isdigit() or g.startswith("FS")) or not _FS_IDS.get(g)
                                                   or _FS_IDS.get(g) in _removed_fs)}
        # The duplicate guard, before the pick too (the same test as the guard after it, read from the
        # derived family): a person whose parent item has a child item nobody accounts for, or whose child item
        # already names a parent item nobody accounts for, may already exist, and is not eligible.
        _kids_of, _parents_of, _, _ = load_wd_relations()
        _claimed = set(our_items.values()) | set(any_wikidata_item.values())

        def _fam_kin(g, col):
            return [x.strip() for x in re.split(r"[,;|]", (fam_rows.get(g) or {}).get(col) or "")
                    if x.strip() and x.strip() in fam_rows]
        _dup = set()
        for g in set(to_create) - not_eligible:
            if g in RELEASED_FROM_DUPLICATE_GUARD:
                continue
            if any(our_items.get(par) and [k for k in _kids_of.get(our_items[par], []) if k not in _claimed]
                   for par in _fam_kin(g, "father") + _fam_kin(g, "mother")) or                any(our_items.get(c) and [x for x in _parents_of.get(our_items[c], []) if x not in _claimed]
                   for c in _fam_kin(g, "children")):
                _dup.add(g)
        not_eligible |= _dup
        print(f"duplicate guard before the pick: {len(_dup)} ring people not eligible")
        _ring_n = len(set(to_create))
        print(f"eligible before the pick: {len(set(to_create) - not_eligible)} of {_ring_n} ring people "
              f"have a FamilySearch id")
        picked, why = compose(our_items, fam_rows, rng, ring_seeds=ring_seeds, not_eligible=not_eligible)
        print("\ncomposition, per docs/batch-rules.md:")
        for line in why:
            print("   " + line)
        before = len(to_create)
        _candidates = set(to_create)
        to_create = {g: to_create.get(g, "") for g in picked}
        compose_why = picked
        print(f"composed batch: {len(to_create)} people to create "
              f"(the unrestricted ring would have been {before})")

        # ⛔ **THE TWO PRIORITY SEEDS ARE ADDED AFTER THE PICK AND ARE NOT SUBJECT TO IT.**
        # `compose` chooses a batch to a shape, and a full ring is not a shape it can express --
        # it would take a slice of the ring and the ancestry would advance a fraction of a
        # generation a day. So the ring is unioned in afterwards, uncapped. Every other guard
        # below still applies: the duplicate check, `--exclude`, the label-collision hold and
        # the locality gate all run after this point.
        _ring = priority_ancestor_ring(our_items, fam_p, famc,
                                       set(any_wikidata_item) | {
                                           g for g, v in known_pair.items()
                                           if not set(str(v[1]).split(";")) <= INFERRED_SOURCES})
        # ⛔ **NO PRIORITY ANCESTOR RING WHILE THE MOON WORK IS THE ONLY PART (2026-11-30).** Run 46314139492
        # composed 6 people from the Moon universe and then this ring added 500 more from the old
        # PRIORITY_ANCESTOR_SEEDS (Scandinavian lines, none on the Moon work). Emma, 2026-11-28: "All of the Moon
        # people that we created, they are our only entry points." The ring comes back when ONLY_ENTRY_POINTS is None.
        if ledgers.ONLY_ENTRY_POINTS:
            print(f"priority ancestor ring: {len(_ring)} on the boundary, none taken (Moon entry points only)")
            _ring = {}
        # ⛔ **AT MOST `RING_CAP` RING PEOPLE A RUN. Ruled 2026-10-02 (Emma):** *"We're going to
        # cap out the ring"*, 500 a run; the rings are capped, not stopped. One batch on
        # 2026-10-02 held 1,275 once the locality gate stopped holding ring people back. The
        # pick is deterministic (the seeds take turns); the rest stand on the ring for the next run.
        if len(_ring) > RING_CAP:
            print(f"priority ancestor ring: {len(_ring)} on the boundary, capped to {RING_CAP}")
            _ring = {g: _ring[g] for g in list(_ring)[:RING_CAP]}   # the seeds' turns
        _added = {g: f for g, f in _ring.items() if g not in to_create}
        to_create.update(_added)
        print(f"priority ancestor ring: {len(_ring)} people directly above the ancestry of "
              f"{len(PRIORITY_ANCESTOR_SEEDS)} seed(s) already on Wikidata, "
              f"{len(_added)} of them new to this batch")
        # ⛔ **THE SPLITTER HAS TO KNOW WHICH PEOPLE THE RING PUT HERE, OR THE RING IS NOT
        # AUTOMATIC.** `split-daily-batch` deals the first third of person creations IN COMPOSED
        # ORDER to the automatic half. The ring is unioned in AFTER `compose` has picked, so its
        # people sort late and land in the manual two-thirds -- which is published for a person
        # to paste. On 2026-09-19 that is exactly where Olver's parents went, and the scheduled
        # sender was never going to touch them.
        #
        # *"Every run should add a full ring to their ancestry"* is a statement about what runs
        # BY ITSELF, so the ring's creations go to the automatic half whatever the arithmetic
        # says. Written as data because the splitter is a separate process at the end of the
        # pipeline and cannot see this one's variables.
        _ring_out = ROOT / "out" / "wikidata" / "priority-ring.json"
        _ring_out.parent.mkdir(parents=True, exist_ok=True)
        # The picked FamilySearch-only people go in too: build-familysearch-day.py creates every person this file
        # names (`FS` + the id without its dash), and split-daily-batch puts them in THE RING section (2026-12-09).
        _fs_picked = {g for g in to_create if g.startswith("FS")}
        print(f"{len(_fs_picked)} picked FamilySearch-only people handed to build-familysearch-day.py")
        _ring_out.write_text(json.dumps(sorted(set(_ring) | _fs_picked)), encoding="utf-8")
        print(f"wrote {_ring_out.relative_to(ROOT)}: {len(_ring)} geni id(s) the splitter "
              f"must put in the automatic half")

    else:
        compose_why = {}
        # A `--roster` run walks no universe of its own: it edits only what the last compose's
        # `edit-universe.json` allows, the gate the sender and `build-familysearch-day.py` read.
        _u = ROOT / "out" / "wikidata" / "edit-universe.json"
        _u = {_k: [_x.removeprefix("wd:") for _x in _v] if isinstance(_v, list) else _v for _k, _v in (json.loads(_u.read_text(encoding="utf-8"))).items()} if _u.exists() else {}  # edit-universe.json stores wd:Qn (2026-11-29)
        our_wikidata_subgraph = set(_u.get("universe") or ())
        one_step_qids = set(_u.get("one_step") or ())
        editable = our_wikidata_subgraph | one_step_qids
        editable_items = {g: q for g, q in our_items.items() if q in editable}
        with open(ROOT / "reports" / "derived-family.csv", encoding="utf-8") as f:
            fam_rows = {row["geni_id"]: row for row in csv.DictReader(f)}

    # ⛔ **A PRIVATE PERSON LINKED TO ONE PERSON IS NOT CREATED, RECURSIVELY. Emma, 2026-10-03:**
    # *"if a private individual links to exactly one other individual then they are excluded.
    # This is applied recursively so if there were a long chain of NN individuals it would get
    # eaten up by this into nothing."*
    _lonely = lonely_private_people()
    _pruned = [g for g in to_create if g in _lonely]
    for g in _pruned:
        del to_create[g]
    print(f"private people linked to one person (recursively): {len(_lonely):,} in the tree, "
          f"{len(_pruned)} taken out of this batch")
    # ⛔ **A SUPER ENTRY POINT IS CREATED IF MISSING (Emma, 2026-10-03).** The Geni-keyed ones join
    # the creation set whether or not a relative has an item; the FamilySearch-keyed ones are
    # `build-familysearch-day.py`'s. `qs_v1.super_entry_points` is the one list.
    _super = qs_v1.super_entry_points()
    _super_added = [g for g in sorted(_super) if g.isdigit() and g not in our_items
                    and g not in to_create]
    for g in _super_added:
        to_create[g] = ""
    if _super_added:
        print(f"super entry points without an item, added to the creations: {len(_super_added)}")

    # **`--exclude` applies to EVERY batch shape, not only `--compose`.** It lived inside the
    # compose branch, so a `--roster` run ignored it completely -- which is how a roster batch
    # came out re-creating two people an earlier batch the same day had already emitted.
    # A guard that silently does not run is worse than none, because it gets reported as
    # protection -- a deduplication claimed and not actually done.
    #
    # The ledger only catches up once a file has actually been run, so within a single day this
    # is the only thing keeping two batches disjoint.
    # `carried` collects everyone held back, with the reason. Defined here rather than beside
    # `lines` because the exclusion and duplicate checks below both append to it.
    carried = []

    # ⛔ A blocked Geni profile is never created (`wikidata_lockout.BLOCKED_GENI`, Emma 2026-10-02).
    import wikidata_lockout as _wl
    for g in [g for g in to_create if g in _wl.BLOCKED_GENI]:
        to_create.pop(g, None)
        carried.append((g, "", "blocked Geni profile (wikidata_lockout.BLOCKED_GENI)"))

    # Anyone Wikidata already links is never created, whatever the batch shape asked for.
    dup = [g for g in to_create if g in any_wikidata_item and g not in our_items]
    for g in dup:
        to_create.pop(g, None)
        carried.append((g, "", f"Wikidata already links this profile as {any_wikidata_item[g]} "
                               f"(out/wikidata/p2600-all.tsv) - creating it would duplicate"))
    if dup:
        print(f"{len(dup)} dropped: Wikidata already carries a P2600 for them")

    # The same rule, from the correspondence rather than the P2600 snapshot. See the note above.
    #: Every Geni id Wikidata already has an item for, whatever the route: the `P2600` roster and
    #: the correspondence. Used to LINK a new creation to such a relative (see `_rq` below).
    _known_qid = {g: q for g, q in any_wikidata_item.items() if str(q).startswith("Q")}
    # ⛔ **NOT THROUGH THE POSITIONAL WALK (Emma, 2026-10-04: "it's probably better to make duplicates over
    # doing this sheer level of reckless merging").** A correspondence row whose only sources are
    # inferred (`positional walk`, `structural`) no longer links a creation to an item: 1,829 statements went
    # out that way from 2026-09-28 (`reports/positional-walk-only-links-on-wikidata.csv`). It still HOLDS the
    # person from creation (`corr_dup` below), which writes nothing.
    _known_qid.update({g: v[0] for g, v in known_pair.items()
                       if g not in _known_qid and str(v[0]).startswith("Q")
                       and not set(str(v[1]).split(";")) <= INFERRED_SOURCES})
    corr_dup = [g for g in to_create if g in known_pair and g not in our_items]
    for g in corr_dup:
        q, src = known_pair[g]
        to_create.pop(g, None)
        carried.append((g, "", f"already identified as {q} via {src} "
                               f"(reports/synoptic-correspondence.tsv) - creating it would "
                               f"duplicate; link it instead"))
    if corr_dup:
        print(f"{len(corr_dup)} dropped: already identified with an item by the correspondence")

    already = set()
    for path in args.exclude:
        already |= set(re.findall('P2600\\t"(\\d+)"',
                                  Path(path).read_text(encoding="utf-8")))
    if already:
        drop = [g for g in to_create if g in already]
        for g in drop:
            to_create.pop(g, None)
        print(f"--exclude: {len(already)} created by an earlier batch today, "
              f"{len(drop)} of them dropped from this one")


    ids = set(to_create) | set(our_items)
    facts, labels = {}, {}
    #: Every OTHER spelling a person is recorded under -- aliases, further Latin names, and
    #: their own `givn`/`nick` from `display-names.csv`. Read for ONE purpose: deciding whether
    #: a child's `-son`/`-sen` token is a patronymic, where the father is routinely written in
    #: Latin (`Olaus Petri Niurenius`) while the child's token is vernacular (`Olofsson`).
    #: `namemodel.patronymic_or_surname` has the measurement. It is never a label and never an
    #: alias we emit.
    aka = {}
    #: The person's GIVEN name only -- the first token of each recorded form. The Latin
    #: genitive test confirms against this and not against the whole label; see
    #: `namemodel.latin_patronymic`.
    given_name = {}
    #: How a person is named when SOMEBODY ELSE's label refers to them -- the married
    #: form where there is one. Separate from `labels` on purpose; see the comment at
    #: the assignment below.
    referred_to_as = {}
    #: The person's own CJK name (`cjk_names`, first form), read by `sinosphere_name` at creation.
    cjk_first = {}
    #: Everybody's sex, not only the batch's: a parent outside `ids` had no `facts` row, read as
    #: sex "" and was filed as a MOTHER (2026-10-04, Infovarius on User talk:日巫女: `Q141640492`
    #: Hervé I de Mortagne was created with `P25` = his father Hugh I of Maine). See `sex_of`.
    sex_all = {}
    with open(ROOT / "reports" / "derived-facts.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["sex"] in ("M", "F"):
                sex_all[row["geni_id"]] = row["sex"]
            if row["geni_id"] in ids:
                facts[row["geni_id"]] = row
    _wd_sex = {}
    _sex_tsv = ROOT / "out" / "wikidata" / "sex.tsv"
    if _sex_tsv.exists():
        with open(_sex_tsv, encoding="utf-8") as f:
            # stored wd:Qn (every stored Q carries its namespace, 2026-11-29); bare in use
            _wd_sex = {r["qid"].removeprefix("wd:"): r["sex"] for r in csv.DictReader(f, delimiter="	")}
    with open(ROOT / "reports" / "derived-labels.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["geni_id"] in ids:
                # **Fall back to the NON-LATIN name before calling somebody unnamed.**
                # 55,547 people in `derived-labels.csv` have `label_en` and `label_mul`
                # both empty while carrying a name in `cjk_names` (44,028) or
                # `other_script_names` (11,519); only 22,174 are genuinely nameless.
                # Without this they reach the redacted branch and are created as a bare
                # `NN`, losing a name Geni actually recorded --
                # `6000000186285688241`, whose name is `부여융 무명`, is the case a batch
                # surfaced.
                #
                # `CLAUDE.md` § *Do not confuse redacted with unnamed* is exactly this
                # distinction: the test is never "is the label bad", it is "is there
                # anything real underneath it".
                raw_label = (
                    row["label_en"] or row["label_mul"]
                    or (row.get("cjk_names") or "").split(" | ")[0].strip()
                    or (row.get("other_script_names") or "").split(" | ")[0].strip())
                # **An unknown-name marker never becomes part of a name.** Geni records
                # `Sara /NN/` — given name Sara, surname field the marker `NN`, meaning the
                # surname is unknown — and `display_name` concatenates the fields, so the label
                # reached this batch as `Sara NN` and would have been written to Wikidata as
                # the person's name. `NN` is a statement that a name is missing.
                #
                # Only stripped when a real name survives. A label that is nothing but markers
                # is left exactly as it is, so the NN treatment below still fires and
                # § *`NN` is PRESERVED in `mul`* holds.
                # **Stored RAW.** Normalising the marker here destroys the signal the
                # redacted branch keys on: `<private> Garborg` became `NN Garborg`, the
                # `"<private>" in low` test then failed, and three redacted people took the
                # ordinary-name path — so they got `Len "NN Garborg"` and none of the ten
                # formulaic descriptions. `strip_markers` belongs where a label is emitted
                # for a person who is NOT redacted, which is the `Sara NN` case.
                labels[row["geni_id"]] = raw_label
                cjk_first[row["geni_id"]] = (row.get("cjk_names") or "").split(" | ")[0].strip()
                aka[row["geni_id"]] = " ".join(
                    (row.get(c) or "").replace(" | ", " ")
                    for c in ("alias_names", "further_latin_names"))
                firsts = [row.get("label_en") or "", row.get("label_mul") or ""]
                firsts += (row.get("alias_names") or "").split(" | ")
                given_name[row["geni_id"]] = " ".join(
                    dict.fromkeys(w.split()[0] for w in firsts if w.split()))
                # **How a person is named when somebody ELSE's label refers to them.**
                #
                # Reported 2026-08-29 on `Q141205933`: it used the wife's birth name, which
                # suggested a lot of places were primarily using women's birth names and
                # causing an inconsistency.
                #
                # It was an inconsistency between two layers of this one file.
                # `derived-labels.csv` puts the BIRTH name in `label_mul` and the married one
                # in `aliases_from_married_name` -- 185,426 women. The CREATION path never
                # reads those columns; it recomputes primary-vs-birth from raw `SURN`/`_MARNM`
                # and correctly makes the married name primary, per § *The MARRIED name is the
                # real name*. `describe_all` read `labels`, so one run created a woman as
                # `Thelma Geraldine Bagby` while calling a man "husband of Mona Beth Tunheim",
                # the BIRTH name -- two readings of one rule in a single file.
                #
                # A SEPARATE dict rather than changing `labels`, because `labels` also feeds
                # `name_lines`, where the birth surname and the married surname are DIFFERENT
                # `P734` statements carrying different `P3831` roles (`Q2507958` birth name,
                # `Q28418670` married name). Overwriting it there would put the married form
                # into both slots and lose the distinction the name model is built on.
                # `derive-labels.py` now emits the MARRIED form as `label_en`/`label_mul`,
                # so `raw_label` already is the name a relative should be called by. The
                # dict stays as the seam: it is what `describe_all` reads, and keeping it
                # separate from `labels` is still right, because `labels` feeds
                # `name_lines` where birth and married surnames are two DIFFERENT `P734`
                # statements (`Q2507958` birth name, `Q28418670` married name).
                referred_to_as[row["geni_id"]] = raw_label
    # ⛔ **A NAME A PERSON CORRECTED ON WIKIDATA IS THE NAME. 2026-09-28** (the model half of the
    # arguing item, labels): where a human changed our `mul` (else `en`) label after it went live,
    # that value becomes the person's label here, so the other languages are derived from the
    # corrected name instead of from the one they rejected. The corrected slot itself is never
    # re-sent (`read_reverted_labels`).
    _hand_names = hand_corrected_names()
    _took = 0
    for _g, _q in our_items.items():
        if _q in _hand_names and _g in labels and labels[_g] != _hand_names[_q]:
            labels[_g] = _hand_names[_q]
            _took += 1
    if _took:
        print(f"hand-corrected names: {_took} person(s) take the name a human gave them on Wikidata")

    # **The GEDCOM name FIELDS, which is where name objects come from.** Caught
    # 2026-08-24: name objects are resolved from the fields, not by choosing which name
    # field to use as a source of the label -- the name model was re-parsing the rendered
    # label. The first NAME record wins; later ones
    # are alternate forms and `derive-labels.py` already owns those.
    fields = {}
    generation = {}
    with open(ROOT / "reports" / "display-names.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["geni_id"] in ids and row["geni_id"] not in fields:
                # `display_name` is the name GENI renders, untouched by our married-name
                # flip -- it is what `P1810` *subject named as* must carry, per the 2026-08-28
                # rule that `P1810` holds the specific name Geni gives a person.
                # Taking it from the same first row is the point: `derived-labels.csv`
                # holds our derived label, which is a different claim.
                # **`nsfx` is read so the name model can REFUSE it.** Geni puts a title in the
                # name-suffix field -- `Queen of Sweden`, `Graf`, `Knight` -- and
                # `build-display-names.py` concatenates every piece into `display_name`, so
                # without this column nothing downstream can tell a title from a surname.
                fields[row["geni_id"]] = {k: row.get(k, "") for k in
                                          ("givn", "surn", "nick", "marnm", "nsfx",
                                           "display_name")}
                # `nick` is where Geni keeps the vernacular form of a Latinised name --
                # `Olof Persson` on a man whose label is `Olaus Petri Niurenius` -- so it
                # belongs in the spellings the patronymic test may read.
                aka[row["geni_id"]] = " ".join(
                    x for x in (aka.get(row["geni_id"], ""),
                                row.get("givn", ""), row.get("nick", "")) if x)
                given_name[row["geni_id"]] = " ".join(dict.fromkeys(
                    given_name.get(row["geni_id"], "").split()
                    + (row.get("givn") or "").split()
                    + (row.get("nick") or "").split()[:1]))
            # **The generation suffix is read off EVERY record, not just the first.** It is a
            # fact about the person, and Geni files it on whichever name record carries it --
            # for `Q141219063` that is his Foss-Eikeland record, while his label comes from the
            # one holding `_MARNM` = `Nese`, so it fell between them. Reported 2026-09-07: the
            # `I`/`II`/`Sr`/`Jr`/`d.y.` suffixing was not done properly. This sits OUTSIDE the
            # first-wins guard above on purpose; everything else there is per-record.
            if row["geni_id"] in ids and not generation.get(row["geni_id"]):
                key = generation_suffix_key(row.get("nsfx", ""))
                if key:
                    generation[row["geni_id"]] = key
            # **⛔ THE FIRST NAME RECORD IS OFTEN THE ONE WITH NO COMPONENTS.** Reported
            # 2026-09-07: individuals are supposed to be created already carrying name links,
            # and that was not happening reliably. Geni writes the bare rendered form
            # as one `NAME` record and the parsed one as another, and the bare one carries empty
            # `GIVN`, `SURN` and `_MARNM`:
            #
            #     0  Anders Persson Hägg   givn=''       surn=''        marnm=''
            #     1  Anders /Persson/      givn='Anders' surn='Persson' marnm='Persson Hägg'
            #
            # First-wins takes row 0, `statements_for` has nothing to parse, and the person is
            # created with **NO name statement at all** -- 6 of 56 creations in one batch, every
            # one of them somebody whose name Geni records perfectly well.
            #
            # **The components are backfilled; `display_name` is NOT.** That column is what
            # `P1810` *subject named as* carries -- the specific name Geni gives a person --
            # and for `Anders Persson Hägg` the bare row
            # is the fuller rendering. Two different questions off two different rows, which is
            # why this is a separate pass rather than a change to which row wins.
            held = fields.get(row["geni_id"])
            if held is not None and not any(
                    (held.get(k) or "").strip() for k in ("givn", "surn", "marnm")):
                for key in ("givn", "surn", "nick", "marnm", "nsfx"):
                    if (row.get(key) or "").strip():
                        held[key] = row[key]
            # **⛔ A NAME FIELD THAT NAMES A RELATIVE IS EMPTIED, HERE, ONCE.** Reported
            # 2026-09-07: the NN people were getting the names of their relatives.
            # `Q141352505` is recorded on Geni as `NN ektefelle Søren Jonson /Aukland/`, so her
            # `GIVN` holds her HUSBAND -- and she went out with his `P735` Søren, his `P5056`
            # Jonson and `P734` Aukland. See `names_a_relative`; **552 people**.
            #
            # **Emptied HERE as well as in `classify_fields`, and both are wanted.** The
            # model's copy is what stops a relative's name becoming a statement, wherever it is
            # read from; this one stops `statements_tokens` putting that name into
            # `reports/name-tokens-needed.tsv`, which is what the next day's name-item step
            # ranks first. The label path is unaffected: these people are `redacted` on the
            # marker in their label and take `describe_all`.
            if held is not None:
                for key in ("givn", "surn", "marnm"):
                    if names_a_relative(held.get(key, "")):
                        held[key] = ""

    def sex_of(g):
        """`M`, `F` or "": the tree's sex, else the sex Wikidata states for the person's item."""
        return sex_all.get(g) or _wd_sex.get(our_items.get(g) or _known_qid.get(g) or "", "")

    # Relationships, from the tree, in both directions.
    father, mother = {}, {}
    children = collections.defaultdict(set)
    spouses = collections.defaultdict(set)
    siblings = collections.defaultdict(set)
    # **A person can sit in several parent families, and this used to keep whichever came
    # last.** `(father if sex == "M" else mother)[k] = p` is a plain dict write, so for anyone
    # with more than one recorded parent-family the last one processed silently won — and the
    # synthetic placeholders minted by `build-scraped-gedcom.py` (`9995…`, which carry no QID
    # and never will) compete on equal terms with the real parent.
    #
    # Found 2026-08-31 on `Kristofer Sahlin`, step 6 of the Arne↔Bureus spine. His mothers are
    # `4520166 | 9995000000000000647 | 9995000000000102355`; the real one is Maria Nordenfelt,
    # a hardcoded anchor holding `Q116760688`. With a placeholder winning, he had no relative
    # with a QID, so his creation was dropped as *"no relationship could be emitted"* and the
    # spine stalled a step short at that end.
    #
    # **Collect every candidate, then choose.** A parent we can actually point at beats one we
    # cannot; a real Geni id beats a minted placeholder; otherwise keep the first, which is at
    # least stable between runs rather than dependent on dict ordering. This is the same shape
    # as the `fathers`/`mothers` plural-column bug: multi-valued data flattened to one
    # arbitrary value, producing a clean number that is about the flattening.
    father_all = collections.defaultdict(list)
    mother_all = collections.defaultdict(list)
    for fam, parents in fam_p.items():
        kids = fam_c.get(fam, [])
        for p in parents:
            for k in kids:
                children[p].add(k)
                sex = sex_of(p)
                # ⛔ Unknown sex is neither father nor mother: it used to fall into `mother_all`.
                if sex == "M":
                    father_all[k].append(p)
                elif sex == "F":
                    mother_all[k].append(p)
        for a in parents:
            for b in parents:
                if a != b:
                    spouses[a].add(b)
        for a in kids:
            for b in kids:
                if a != b:
                    siblings[a].add(b)
    # ⛔ **HALF-SIBLINGS, FROM THE FAMILY OBJECTS** (see `sibling_kinship`). Children of two
    # different families sharing one parent, where each family has a different KNOWN other parent,
    # so a duplicate family for the same couple (a FamilySearch render beside a Geni export) is
    # never read as a second marriage. Linked as siblings with `P1039` paternal/maternal half:
    # 1,128 such pairs among our items were never linked at all (measured 2026-09-27).
    _fams_of_parent = collections.defaultdict(list)
    for fam, parents in fam_p.items():
        for p in parents:
            _fams_of_parent[p].append(fam)
    for p, fams in _fams_of_parent.items():
        if len(fams) < 2:
            continue
        side = "paternal" if (facts.get(p, {}).get("sex") or "").upper() == "M" else (
            "maternal" if (facts.get(p, {}).get("sex") or "").upper() == "F" else "")
        if not side:
            continue
        for i, f1 in enumerate(fams):
            o1 = set(fam_p.get(f1, ())) - {p}
            for f2 in fams[i + 1:]:
                o2 = set(fam_p.get(f2, ())) - {p}
                if len(o1) != 1 or len(o2) != 1 or o1 == o2:
                    continue
                for a in fam_c.get(f1, ()):
                    for b in fam_c.get(f2, ()):
                        if a != b and b not in siblings[a]:
                            siblings[a].add(b)
                            siblings[b].add(a)
                            HALF_SIBLINGS[(a, b)] = side
                            HALF_SIBLINGS[(b, a)] = side

    def _best_parent(candidates):
        """The parent worth pointing at: one with a QID, else a real profile, else the first."""
        for c in candidates:
            if c in our_items:
                return c
        for c in candidates:
            if not c.startswith(("9995", "9990")):
                return c
        return candidates[0]

    for _k, _v in father_all.items():
        father[_k] = _best_parent(_v)
    for _k, _v in mother_all.items():
        mother[_k] = _best_parent(_v)
    # The children's names, for the no-father patronymic test (`namemodel.patronymic_or_surname`,
    # Emma 2026-10-07): a token the children carry too is a family name.
    children_of = collections.defaultdict(list)
    for _k, _v in list(father_all.items()) + list(mother_all.items()):
        for _p in _v:
            children_of[_p].append(_k)

    lines = []
    # ---- THE DUPLICATE GUARD -------------------------------------------------------
    # **Reported 2026-08-25, after running a batch:** a person who already had an item was
    # created a second time -- https://www.wikidata.org/wiki/Q2183430
    #
    # `Q2183430` is *Benedicta Ebbesdotter of Hvide*, b.1165 d.1199, father `Q16063657`. The
    # batch created a second item for her -- same father, same death year, and it even wrote
    # `Benedicta` as her nickname, which is that item's own label. She was in our local store
    # the whole time with 30 properties on her.
    #
    # **Why nothing caught it.** The builder knew about existing items two ways only:
    # `garborg-qids.tsv`, the 41 people made by hand, and `p2600-all.tsv`, items carrying a
    # `P2600`. `Q2183430` has no `P2600`, so it was invisible to both.
    #
    # **The check that does catch it is the parent's own child list.** `Q16063657`'s `P40` is
    # `Q2183430; Q12320052; Q116150300` -- the duplicate was sitting in a list the batch
    # already had a QID for. So: before creating anyone, look at every parent of theirs that
    # has a QID, and if that parent has a `P40` child item **not already matched to one of
    # our people**, refuse. The person being created may BE that item.
    #
    # This is conservative on purpose and will hold back people who really are new, whenever
    # a sibling of theirs has an unmatched item. Holding a real person back costs a day;
    # creating a duplicate costs a manual merge on a public database.
    #
    # `out/wikidata/relations.tsv` (scripts/extract-wikidata-relations.py) carries `P40` for
    # every item in the store, so this is a dict lookup rather than a shard read.
    #
    # **THE MIRROR, and it is the half that was actually reported.** On 2026-08-29: rival
    # parent profiles were being created in a way that is harmful, and one had to be merged.
    #
    # The `P40` check above is the CHILD direction: it holds a person whose parent already has
    # unclaimed children. It says nothing about the PARENT direction -- creating a father for a
    # child who, on Wikidata, already declares one. Only `p40` was ever loaded here, so
    # `P22`/`P25` were never consulted and a rival parent could not be seen.
    #
    # So: before creating anyone, look at every CHILD of theirs that has a QID, and if that
    # child already declares a `P22`/`P25` parent item **not matched to one of our people**,
    # refuse. The person being created may BE that item.
    #
    # Same conservatism and same trade as the child direction: holding a real person back costs
    # a day, creating a rival costs a manual merge on a public database.
    kids_of, parents_of, wd_fathers, wd_mothers = load_wd_relations()

    # **A QID that already carries a `P2600` is SPOKEN FOR, whoever holds it.** `claimed` was
    # built from the ledger alone, so a child item Wikidata has already tied to some other Geni
    # profile counted as "unmatched" and blocked a creation that could not possibly duplicate it.
    #
    # Found 2026-08-31 on `Kristofer Sahlin`, step 6 of the Arne↔Bureus spine. His mother
    # `Q116760688` has two children on Wikidata, `Q6088529` and `Q6088489` — and both already
    # state `P2600` for *other* people (Mauritz Sahlin `6000000004565255638` and Enar Sahlin
    # `6000000023073624991`). Kristofer is `6000000003002231602`, neither of them. The guard
    # nevertheless held him, because neither QID was in the ledger.
    #
    # This is the same blind spot the spine anchors had (since removed): knowledge that lives in
    # `out/wikidata/p2600-all.tsv` and never reached the logic that needed it. Widening
    # `claimed` does not weaken the guard — it still refuses when a parent has a child item
    # nothing accounts for. It stops it refusing when Wikidata plainly accounts for it.
    claimed = set(our_items.values()) | set(any_wikidata_item.values())
    blocked = {}
    for g in list(to_create):
        if g in RELEASED_FROM_DUPLICATE_GUARD:
            print(f"   released from the duplicate guard: {labels.get(g, g)} -- "
                  f"{RELEASED_FROM_DUPLICATE_GUARD[g]}")
            continue
        hit = None
        for parent in (father.get(g), mother.get(g)):
            pq = our_items.get(parent) if parent else None
            if not pq:
                continue
            loose = [k for k in kids_of.get(pq, []) if k not in claimed]
            if loose:
                hit = (pq, loose, "child")
                break

        # The mirror: a child of theirs already names a parent item we do not hold.
        if hit is None:
            for c in children.get(g, ()):
                cq = our_items.get(c)
                if not cq:
                    continue
                loose = [x for x in parents_of.get(cq, []) if x not in claimed]
                if loose:
                    hit = (cq, loose, "parent")
                    break

        if hit is not None:
            blocked[g] = hit
    if blocked:
        kinds = collections.Counter()
        for g, (other, loose, kind) in blocked.items():
            kinds[kind] += 1
            what = ("parent {0} has unmatched child item(s) {1} - this person may already be one"
                    if kind == "child" else
                    "child {0} already names parent item(s) {1} - this person may already be one")
            carried.append((g, labels.get(g, ""),
                            "HELD by the duplicate guard: "
                            + what.format(other, ";".join(loose[:4]))))
            to_create.pop(g, None)
        print(f"duplicate guard held {len(blocked)} people "
              f"({kinds['child']} whose parent has an unmatched child item, "
              f"{kinds['parent']} whose child already names a parent item)")

    # `--skip-nn` must bite BEFORE `--limit`, or the limit spends slots on people the run
    # is about to drop: asking for 10 named people returned 7, because 3 of the 10 closest
    # were redacted and were removed afterwards.
    if args.skip_nn:
        dropped = [g for g in to_create
                   if (labels.get(g, "").strip().lower().startswith(("nn", "private", "<private"))
                       or not labels.get(g, "").strip())]
        for g in dropped:
            to_create.pop(g, None)
            carried.append((g, labels.get(g, ""), "redacted: skipped by --skip-nn for this run"))
        if dropped:
            print(f"--skip-nn: {len(dropped)} redacted people held for a later run")

    # ---- order the ring by CLOSENESS TO ARNE ---------------------------------------
    # The goal is more connected Arne Garborg individuals, roughly ten a run. The ring was
    # emitted in label
    # order, which is alphabetical and meaningless. Distance is measured over the same
    # parent/child/spouse edges the tree records.
    ARNE = "6000000003492005116"
    if ledgers.ONLY_ENTRY_POINTS:   # the Moon entry points: the ring is ordered by closeness to Robert Moone (2026-11-28)
        ARNE = ledgers.CHAIN_APEX_GENI
    dist, seen_d = {ARNE: 0}, [ARNE]
    while seen_d:
        nxt = []
        for x in seen_d:
            for y in (list(children.get(x, ())) + list(spouses.get(x, ()))
                      + [father.get(x), mother.get(x)]):
                if y and y not in dist:
                    dist[y] = dist[x] + 1
                    nxt.append(y)
        seen_d = nxt
    ring_order = sorted(to_create, key=lambda g: (dist.get(g, 10**6), labels.get(g, "")))
    if args.limit:
        keep = set(ring_order[:args.limit])
        for g in list(to_create):
            if g not in keep:
                carried.append((g, labels.get(g, ""),
                                f"beyond --limit {args.limit}; "
                                f"{dist.get(g, '?')} steps from Arne"))
                to_create.pop(g, None)
        ring_order = [g for g in ring_order if g in keep]
        print(f"--limit {args.limit}: keeping the {len(ring_order)} closest to Arne "
              f"({dist.get(ring_order[0], '?')}-{dist.get(ring_order[-1], '?')} steps)")


    def ref(g, relation=None, relative=None):
        if relation == "sibling" and relative:
            return cite_sibling(g, relative, fam_rows)
        return cite(g, relation, relative)

    #: `P22`/`P25`/`P26`/`P40`/`P3373` read from the subject's side, for `family_source`.
    RELATION_OF = {"P22": "father", "P25": "mother", "P26": "spouse", "P40": "child",
                   "P3373": "sibling"}
    _geni_of_qid = {q: gg for gg, q in our_items.items()}

    # ---- 1. everything missing from people who ALREADY have QIDs ------------
    # Asked 2026-08-24 whether to add properties to items that already exist: yes.
    # This section used to close *links* only, so an item that existed was never
    # asked whether it was missing a date, a name statement or a label -- which is a
    # large part of what "not remotely comprehensive" meant. `Q467497` Arne Garborg
    # had no `P22` father and no `P25` mother while both his parents had QIDs.
    state = existing_state(set(our_items.values()))
    # What the labels actually SAY, live, so a disagreement can be seen. See
    # `read_live_labels` and the rule of 2026-08-30.
    live_labels = read_live_labels()
    # The CJK overwrite is allowed only where the label being overwritten is one this
    # pipeline emitted -- see `cjk_slots_we_have_emitted` and `Q45383466`.
    cjk_ours = cjk_slots_we_have_emitted()
    # A live read beats both the store and the guess. `reports/garborg-live-state.tsv`
    # records what each item held on 2026-08-24; the store predates most of them and
    # the fallback below assumes our own batch made them, which is wrong wherever an item was
    # edited by hand. Eivind is the case: he carries P735/P734/P5056 added by hand.
    state.update(live_state())
    live_values = read_live_values()
    _live_props_of = collections.defaultdict(set)
    for _q, _prop, _v in live_values:
        _live_props_of[_q].add(_prop)
    # The items this account CREATED, as against existing items it only gave a Geni id: the
    # ledger's note says `(P2600 added to an existing item)` for the second kind.
    with open(ROOT / "reports" / "garborg-qids.tsv", encoding="utf-8") as _f:
        _f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in _f)  # garborg-qids.tsv stores wd:Qn (2026-11-29)
        _created_by_us = {r["qid"] for r in csv.DictReader(_f, delimiter="\t")
                          if r.get("qid") and "existing item" not in (r.get("note") or "")}
    suppressed = read_suppressed()
    suppressed_hits = set()
    # **The order of the two sections is the spec and it is structurally rigid.** Set
    # 2026-08-26: creation of individuals first, then creation of names, then the relationships
    # between individuals. The order is structurally rigid because it depends on certain things
    # being referenceable in certain situations.
    # This file emitted relationships first until 2026-08-26. Both sections are built in the
    # order the code finds convenient and CONCATENATED in the specified order at the end -- see
    # `preamble`, `rel_from` and `create_from` below.
    preamble = len(lines)
    lines += [
        "# RELATIONSHIPS between items that already exist -- the links yesterday's",
        "#    creations made possible, and the properties never emitted. Every subject",
        "#    and every value already has a QID, so this section depends on nothing above",
        "#    it. It is emitted LAST, per the specified order: individuals, names, relationships.",
        "",
    ]
    rel_from = preamble
    seen = set()

    def named_as(g):
        """The `\\tP1810\\t"..."` qualifier for this person, or `""` where there is nothing to say.

        **Set 2026-08-28:** `P1810` carries the specific name Geni gives a person. So the value
        is `display_name` from `display-names.csv` — the name GENI
        renders — and never our own label, which since 2026-08-29 is the married form we chose.
        `P1810` is a plain `string` qualifier and it belongs on an external identifier: confirmed
        offline against `wikidata/items/`, where every `P1810` sits on one (`P396`, `P1280`,
        `P8034`, `P12458`). Hanging it on `P2600` is that shape, not an invention.

        **NEITHER form of private gets a qualifier.** Ruled 2026-08-30, on
        `Q141223549` carrying `P1810 "Private"` while Geni's site displays `<private> Paulson`:

        There are two kinds of `private` on Geni — a backend difference that affects the GEDCOM
        export while displaying identically — so there is no consistent subject name to take from
        the export for these people, and neither form belongs in the qualifier.

        **This reverses the 2026-08-29 ruling that the marker went in verbatim**, and why that
        one failed is the part worth keeping: it assumed the export and the web display agree.
        They do not. Both forms are in the corpus — `<private> /Surname/` **19,945** times and
        bare `Private` **99,645** — and Geni shows the same thing for both, so which one a
        profile exports as is a backend artefact rather than a fact about the person. A
        qualifier built from it records our export, not what the source displays, which is the
        entire justification for the property.

        `P1810` on a NAMED person is unchanged and still carries what Geni renders.
        """
        raw = (fields.get(g) or {}).get("display_name", "")
        # A hyphen glued to the marker (`NN- Kona til Tore fra Bjarkøy`) hid it from the token test.
        if (not raw or _carries_marker(re.sub(r"[-\u2013]", " ", raw))
                or "<private>" in raw.casefold()):
            return ""
        return f'\tP1810\t"{qs(raw)}"'

    def add(q, prop, value, g, qual=""):
        # `qual` is a ready-made qualifier fragment, tab-prefixed, and is deliberately NOT
        # part of the dedupe key: a statement is the same statement whether or not we also
        # say what the source database called the person.
        if (q, prop, value) in seen:
            return
        # **Never re-emit a statement the item already states.** Raised 2026-08-27, on the
        # relationship section never shrinking and always being huge. Measured that day: **229 of 306**
        # statements on existing items were already on Wikidata, 75% of the section.
        #
        # `absent()` could not have caught them. It is property-level -- it knows an item has
        # SOME `P40`, not which children -- and it reads a file frozen at 2026-08-24. And
        # `P40`, `P26` and `P3373` never consulted it at all, so every child, spouse and
        # sibling link went out on every run. QuickStatements merges a duplicate rather than
        # failing, which is why nothing ever broke.
        # A `P26` the item already states still goes out when it carries a marriage place: the
        # sender (`plan_attachments`) and QuickStatements both add the qualifiers to the existing
        # statement rather than making a second one.
        if (q, prop, value.strip('"')) in live_values and "\tP2842\t" not in qual:
            return
        # **Never re-add what another editor removed.** `read_suppressed` carries the why.
        # This sits after the live-values check on purpose: a statement the item still holds
        # is a no-op, but one a stranger deleted is the start of an edit war, so it is the
        # last word before a line is written.
        if (q, prop, value.strip('"')) in suppressed:
            suppressed_hits.add((q, prop, value.strip('"')))
            return
        seen.add((q, prop, value))
        # **An identifier is not sourced to itself**, ruled 2026-08-31: Geni ids do not get
        # sources. `Q6014618 P2600 "4198641" S2600 "4198641"` cites the Geni id statement to
        # the Geni id -- circular, and it says nothing a reader did not already have in the
        # value. `S2600` is right on every *derived* statement, because there the Geni profile
        # is external evidence for a claim; on `P2600` it IS the claim.
        #
        # The CREATE path already had this right -- it emits `LAST P2600 "..." P1810 "..."`
        # with no reference -- so this is the two paths disagreeing, not a new rule.
        reference = ("" if prop == "P2600" else
                     ref(g, RELATION_OF.get(prop), _geni_of_qid.get(value)))
        lines.append(f"{q}\t{prop}\t{value}{qual}{reference}")

    def absent(q, prop):
        """True when the item demonstrably lacks `prop`, or our own batch made it.

        The store answers exactly for an item it holds. For one it does not hold --
        the last two days' creations -- what the item carries is what our
        `CREATE` block carried, and name statements were only added on 2026-08-24, so
        those are genuinely absent. Either way QuickStatements merges an identical
        statement rather than duplicating it, so a redundant line is a no-op.
        """
        known = state.get(q)
        return prop not in known[1] if known else True

    for g, q in sorted(editable_items.items()):
        before_this_person = len(seen)
        for prop, target in (("P22", father.get(g)), ("P25", mother.get(g))):
            if target and target in our_items and absent(q, prop):
                add(q, prop, our_items[target], g)
        for kid in sorted(children.get(g, ())):
            if kid in our_items:
                add(q, "P40", our_items[kid], g)
        for sib in sorted(siblings.get(g, ())):
            if sib in our_items:
                if sibling_budget_left() <= 0:
                    carried.append((g, labels.get(g, ""),
                                    f"P3373 sibling {our_items[sib]} held: over the "
                                    f"{SIBLING_CAP}-a-day cap"))
                    continue
                _siblings_emitted.append((q, our_items[sib]))
                add(q, "P3373", our_items[sib], g,
                    sibling_kinship(g, sib, fam_rows, facts))
        for sp in sorted(spouses.get(g, ())):
            if sp in our_items:
                add(q, "P26", our_items[sp], g, marriage_qualifiers(g, sp))
        # ⛔ **`P3448` stepparent — derived from the family objects.** See `STEP_CAP`. A
        # step-parent is the other spouse of one of my parents who is not my parent; there is no
        # tag for it in GEDCOM and none is looked for.
        _parents = [p for p in (father.get(g), mother.get(g)) if p]
        _steps = set()
        for _p in _parents:
            for _s in spouses.get(_p, ()):
                if _s not in _parents and _s != g:
                    _steps.add(_s)
        for _s in sorted(_steps):
            if _s not in our_items:
                continue
            if step_budget_left() <= 0:
                carried.append((g, labels.get(g, ""),
                                f"P3448 stepparent {our_items[_s]} held: over the "
                                f"{STEP_CAP}-a-day cap"))
                continue
            _steps_emitted.append((q, our_items[_s]))
            add(q, "P3448", our_items[_s], g)

        # **If we linked this person to anybody, write their Geni id too.**
        #
        # Specified 2026-08-27: when the algorithm attaches people together it also adds the
        # Geni id -- linking a person to a parent who is a real person in the tree, and putting
        # that parent's Geni id onto them. Asked which people should get it, the ruling was
        # **only when actually linked in that batch** rather than every ledger member — so it is self-limiting: an item gets its `P2600` at the
        # moment the algorithm asserts a relationship about it, and never otherwise.
        #
        # Why it matters beyond tidiness: a pairing that exists only in
        # `reports/garborg-qids.tsv` is invisible to Wikidata, so a ledger rebuilt from the
        # contributions cannot recover it. Writing the statement makes the pairing resolvable
        # by anyone, including the next rebuild. `add()` drops it if the item already has it.
        if len(seen) > before_this_person:
            # Same `P1810` *subject named as* qualifier as the creation path, so an item
            # that gets its Geni id late is not modelled differently from one created with it.
            add(q, "P2600", f'"{g}"', g, named_as(g))

        # Name statements, but never onto an item that already states one: `Q467497`
        # carries `P735` Arne, and our label reads the parenthesised `(Arne)` as a
        # middle name -- emitting it would contradict a curated statement rather than
        # add to it. `CLAUDE.md`: the purpose is to ADD, not to correct.
        # **A person with no name gets no name statements.** Ruled 2026-08-30 on
        # `Q141224141`: stop assigning names to a person who has no names at all. Geni records
        # him `En dodfodd son Bielke` -- Swedish for
        # *a stillborn son* -- and this emitted `P735` given name `En`, the indefinite article,
        # carrying `P7452` *usual forename*. 505 people in the corpus carry a stillborn word.
        #
        # The label fix in `labels.strip_markers` is not enough on its own, because the name
        # model reads the raw `GIVN`/`SURN` fields rather than the label, which is exactly the
        # separation `namemodel` was built for. So the gate goes here as well.
        # **⛔ NO GIVEN NAME IS NOT NO NAME.** Reported 2026-09-09: people's names were not
        # being linked as soon as they were created, though the name items existed and were
        # ready. `_has_given_name` gated this WHOLE block, so `NN Andersson` and `Brita NN` -- and
        # `En dodfodd son Bielke`, the case the function was written for -- went out with no
        # name statement at all, while `Q2817217` *Andersson* and `Q37547315` *Bielke* sat
        # there waiting. The function's own docstring promised the opposite: *"`Bielke` still
        # reaches `P734` through the ordinary path."* It could not, because the caller never
        # let it.
        #
        # The given-name side is already suppressed where it belongs: `classify_fields` drops
        # markers and the stillborn phrase, so `NN Andersson` yields `P734` alone and
        # `En dodfodd son Bielke` yields `P734` alone -- measured, not assumed. The gate was
        # a second guard for a case the model already handles, paid for with every family
        # name and patronymic those people should have had.
        # **CAPPED AT `NAME_ADD_CAP` PEOPLE.** Uncapped this emitted 2,033 statements on 1,269
        # items in a single batch. The window rolls: the ledger is walked in a stable order, so
        # the people held today are first in line tomorrow.
        # ⛔ **LIVE, AND OUR OWN CREATIONS GET WHAT THEY ARE MISSING.** Measured 2026-09-26: in CI
        # the store index is absent, so `absent()` is always True and this gate let everyone
        # through -- and the SAME ~25 people (23 of 29 from 2026-09-24 still there today) were
        # re-emitted statements they already held, `Q141244207 P735 Q666578` among them, a
        # merged no-op that used up the `NAME_ADD_CAP` slots every day. Meanwhile a person created
        # the same day as one of their name items (68 on 2026-09-26) can never be linked in the
        # creating batch -- `LAST` names only the latest creation -- and waited for a slot the
        # no-ops held. So: a line already live is never emitted; an item WE created gets every
        # name link it lacks; anybody else's item keeps the old rule, read live, that one
        # carrying `P735` or `P734` is not ours to add names to.
        _live_props = _live_props_of.get(q, set())
        _ours = q in _created_by_us
        if ((_ours or ("P735" not in _live_props and "P734" not in _live_props
                       and absent(q, "P735") and absent(q, "P734")))
                and len(_name_added) < NAME_ADD_CAP):
            dad = father.get(g)
            # The father's NAME, not just his QID: the test reads his given name and
            # his own patronymic to decide whether this token is inherited or derived.
            # **`fields` was NOT passed here, and that is how `Queen` became a given name.**
            # Without it `statements_for` falls back to parsing the rendered label
            # positionally, and the rendered label is `givn + surn + NSFX` run together --
            # so `Bengta Ebbesdotter Ebbesdatter Hvide Queen of Sweden` gave `P735` *given
            # name* Queen and `P734` *family name* Sweden on `Q2183430`. The creation path
            # 400 lines below always passed them; this one never did.
            for line in name_lines(labels.get(g, ""), plan, g,
                                   father_item(dad),
                                   fields=fields.get(g),
                                   father_name=labels.get(dad, "") if dad else "",
                                   father_aka=aka.get(dad, "") if dad else "",
                                   father_given=given_name.get(dad, "") if dad else "",
                                   cjk=cjk_first.get(g, ""),
                                   children_names=" ".join(
                                       labels.get(k, "") for k in children_of.get(g, ())))[0]:
                _parts = line.split("\t")
                if (q, _parts[1], _parts[2]) in live_values:
                    continue
                lines.append(line.replace("LAST\t", f"{q}\t", 1))
                # **The cap counts people who actually GAIN a statement, not people who reach
                # the block.** Counting arrivals burnt 48 of the 60 slots on people whose tokens
                # have no item yet -- 60 entered and 12 statements came out.
                _name_added.add(q)

        # **Every CJK label is redone, and a DISAGREEMENT is emitted**, ruled 2026-08-30:
        # every label gets redone, and where they disagree the disagreement goes into the
        # generated QuickStatements.
        #
        # This used to emit only into a language the item did not have, on the reasoning that
        # `Lja`/`Lzh` REPLACE and overwriting is dangerous. That reasoning was right about
        # `en`/`mul`, which can hold a curated Norwegian label, and wrong about `ja`/`zh`:
        # **we wrote essentially all of them**, so declining to overwrite meant a rule fix
        # never reached the items the old rule had already labelled. The `ck` doubling
        # (`モルクク`) would have sat on every affected item forever.
        #
        # The absence check also could not work: `langs` comes from the offline store, which
        # predates most of the hand-made items, so one created yesterday looks label-less
        # whatever it holds. `reports/garborg-live-labels.tsv` is the live value, from the same
        # fetch as the live statements.
        langs = state.get(q, (set(), set()))[0]
        # **Transliterate the item's OWN Latin label, not our Geni display string.**
        #
        # Reported 2026-08-30 on `Q6161733`: the Japanese label we added read oddly, because
        # it carried something the Wikidata label does not -- the Geni display name. The item
        # reads `Carl Fredrik Piper` in both `en`
        # and `sv`; our derived label reads `Carl Fredrik Piper till Krageholm`, and reading
        # that token by token produced `カール・フレドリク・パイパー・ティル・クラゲホルム`.
        #
        # `CLAUDE.md` already states this for the Latin label -- *"emitting ours would
        # overwrite a better label with a Geni display string"*, on `Q467497` -- and the CJK
        # label is derived from a label, so the same reasoning applies one step earlier and was
        # simply never applied there.
        #
        # It is not only estates. Of 701 ledger items with a live label, **41 differ from
        # ours**, and the differences are Geni disambiguators: `(1745–1800)`, `(jurist)`,
        # `Erik Benzelius den yngre` against `the Younger`. Every one of those would have been
        # transliterated as part of the name.
        #
        # A creation has no item yet, so there ours is all there is; that path keeps
        # `_drop_territorial`.
        #
        # **The `mul` label is chosen by CONSENSUS across the item's own languages**, and
        # everything else follows from it. The specification, 2026-08-30:
        #
        # > A person either has an English-language label in Latin characters, or a consistent
        # > Latin label across two or more languages. Whichever is the most common is assigned
        # > as the multi-language label, and also as the English label where English lacked one.
        # > The Chinese and Japanese are derived from the multi-language label. The Geni form is
        # > added as the `P1810` subject-named-as qualifier and as a `mul` alias.
        #
        # And the point closed explicitly: the transliteration of the Geni display name does
        # NOT go into Japanese or Chinese aliases. No `Aja`, no `Azh`.
        mine = {lang: value for (qq, lang), value in live_labels.items() if qq == q}
        # **No live labels means we do not know what the item says, and a `Lmul` REPLACES.**
        # `Q19842232` got `Lmul "Algot Brynolfsson"` written over whatever it held, because an
        # item outside the ledger is never fetched, so `mine` was empty, so the consensus read
        # as "it has no `mul`" rather than "we have not looked". Absence of evidence was being
        # treated as evidence of absence -- the same shape as every other bug today.
        mul = consensus_latin_label(mine) if mine else ""
        # **`consensus_latin_label` reads `en` first, and for a redacted person `en` is our own
        # descriptive sentence** -- `CLAUDE.md` § *The NN/Private label algorithm* puts it
        # there on purpose. Promoting it to `mul` displaced the marker that
        # § *`NN` is PRESERVED in `mul`* calls *"always preserved"*: `Q141249589` went out as
        # `Amul "NN"` followed by `Lmul "son of Astri Torchelsdatter Øvre Time"`, which is the
        # exact erasure that section was written against, in the one slot every language falls
        # back to. Dropping it here leaves `mul` alone; the description keeps living in `en`.
        if is_relationship_description(mul):
            mul = ""
        # **The consensus label carries whatever language Wikidata wrote it in**, and for a
        # generation suffix that is the wrong language for `mul`. `Q106206114` reads
        # `Elias Lagerheim den yngre` in `sv` and in `en`, so the consensus is the Swedish
        # phrase; `mul` takes `Elias Lagerheim II` and `en` takes `Elias Lagerheim Jr.`
        # See `namemodel.GENERATION_SUFFIX`.
        # **`en` is derived from the RAW consensus, never from the normalised `mul`.** Running
        # the normaliser twice is a no-op by design -- `II` is already a target form, so the
        # dedupe returns it untouched -- and the `en` line then came out `Lars Jonson Skrudland
        # II` where the ruling is `Jr.` Each style is computed from the same source string.
        raw_consensus = mul
        mul = normalise_generation_suffix(mul, "mul")
        # **`ogift` is Swedish for *unmarried*, and it is on the live item.** Reported
        # 2026-09-07 on `Q141313961` *Helena Maria Linnerhielm ogift*: a suffix that should
        # never have been treated as part of the name. The consensus is read off the
        # LIVE labels, so an item created before the fix agrees with itself and nothing would
        # otherwise be emitted; dropping it here is what makes the marker its own ground for
        # a correction, the way an expanded abbreviation is.
        _nsfx = (fields.get(g) or {}).get("nsfx", "")
        mul = drop_description_suffix(mul, _nsfx)
        raw_consensus = drop_description_suffix(raw_consensus, _nsfx)
        source = mul or labels.get(g, "")

        # A live label that already reads correctly is not replaced by the same thing with a
        # title on the front. See `_only_adds_a_title`.
        if _only_adds_a_title(mine.get("mul"), mul):
            mul = ""
            source = labels.get(g, "")

        if mul:
            # A label REPLACES, so whatever `mul` currently reads goes out as an alias FIRST --
            # `CLAUDE.md` § *The MARRIED name is the real name*, where some of those values are
            # hand-edits that nothing else records.
            current = mine.get("mul")
            if current and current != mul:
                lines.append(f'{q}\tAmul\t"{qs(current)}"')
            if current != mul:
                lines.append(f'{q}\tLmul\t"{qs(mul)}"')
            if not mine.get("en"):
                lines.append(
                    f'{q}\tLen\t"{qs(normalise_generation_suffix(raw_consensus, "en"))}"')
            # The Geni rendering is an ALIAS on `mul`, never a label and never a CJK alias.
            # A redaction marker is not a name and does not become one here either.
            geni_name = (fields.get(g) or {}).get("display_name", "")
            if (geni_name and geni_name != mul
                    and not _carries_marker(re.sub(r"[-\u2013]", " ", geni_name))
                    and "<private>" not in geni_name.casefold()
                    and geni_name not in {v for (qq, _l), v in live_labels.items() if qq == q}):
                lines.append(f'{q}\tAmul\t"{qs(geni_name)}"')

        ja, zh, ko = label_in(source, table)
        if ja and q not in CJK_LABELS_NOT_OURS:
            for code, value in (("ja", ja), ("zh", zh), ("ko", ko)):
                live = live_labels.get((q, code))
                if live is None and code in langs:
                    # The store says the language exists but we do not know its value, and a
                    # blind overwrite is what this branch used to refuse to do. Leave it: the
                    # next live refresh gives the value and the disagreement is emitted then.
                    continue
                if not may_write_cjk_label(q, code, live, value, cjk_ours):
                    continue
                if live != value:
                    lines.append(f'{q}\tL{code}\t"{value}"')

        # **A generation suffix stays in the languages that USE it and is normalised in the
        # rest.** Ruled 2026-09-05: the `d.y.` stays in the languages that use it, and the
        # suffixes we emit always go at the end; in the languages it does not belong in, the
        # label takes the `II` form.
        #
        # `Q106206114` is the case: `den yngre` is Swedish, correct in `sv`, and wrong in every
        # other language that inherited the string. So `sv` and the Norwegian and Danish codes
        # keep their own form where their own grammar puts it, and a language that does not use
        # that form takes the `mul` shape -- the suffix converted and moved to the end.
        #
        # **Each language is normalised from ITS OWN label, not overwritten with `mul`.** A
        # French or German label may spell the name differently for good reason, and replacing
        # the whole string to fix a suffix would throw that away; `CLAUDE.md` § *1600-1900 is the
        # band where NAMES LIE* is the standing warning about treating a spelling difference as
        # an error. Only the suffix moves.
        for code, value in sorted(mine.items()):
            if code in {"mul", "en", "ja", "zh", "ko"} or not value:
                continue
            if suffix_is_native(value, code):
                continue
            fixed = normalise_generation_suffix(value, "mul")
            if fixed != value:
                lines.append(f'{q}\tL{code}\t"{qs(fixed)}"')

        # **A description marker is native to NO language**, which is what separates it from a
        # generation suffix: `d.y.` is correct Swedish and stays in `sv`, while `ogift` is a
        # note about the record rather than a thing the person is called, in Swedish as much
        # as in French. So this runs over every language including `en`, which the loop above
        # excludes because `en` gets its generation suffix from `raw_consensus` instead.
        # `Q141313961` carried the marker in `mul`, `en`, `en-ca`, `en-us` and `fr`.
        for code, value in sorted(mine.items()):
            if code in {"mul", "ja", "zh", "ko"} or not value:
                continue
            fixed = drop_description_suffix(value, _nsfx)
            if fixed != value and f'{q}\tL{code}\t"{qs(fixed)}"' not in lines:
                lines.append(f'{q}\tL{code}\t"{qs(fixed)}"')
    print(f"{len(seen)} statements added to existing items")

    # ⛔ **THE SIBLING KINSHIP REPAIR, 40 A DAY.** Ruled 2026-09-26: the sibling statements this
    # repo already made get `P1039` *kinship to subject* at the sibling cap's pace, under the same
    # strict half-sibling rule as new statements (`sibling_kinship`). The line repeats the existing statement WITH the qualifier;
    # the sender attaches a qualifier to the live claim additively (`wbsetqualifier` on its GUID),
    # so it never makes a second statement. A statement that already carries `P1039` is skipped,
    # read from the live items, so the pass stops by itself once they are all done.
    geni_of = {q: g for g, q in our_items.items()}
    repaired = 0
    for shard in sorted((ROOT / "reports").glob("garborg-live-items-*.json")):
        if repaired >= SIBLING_KINSHIP_REPAIR_CAP:
            break
        for q, entity in sorted(json.loads(shard.read_text(encoding="utf-8")).items()):
            if repaired >= SIBLING_KINSHIP_REPAIR_CAP:
                break
            if q not in editable or q not in geni_of:
                continue
            for claim in ((entity or {}).get("claims") or {}).get("P3373", []):
                if "P1039" in (claim.get("qualifiers") or {}):
                    continue
                v = (((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {})
                v = v.get("id") if isinstance(v, dict) else None
                if not v or v not in geni_of:
                    continue
                kin = sibling_kinship(geni_of[q], geni_of[v], fam_rows, facts)
                if kin:
                    lines.append(f"{q}\tP3373\t{v}{kin}{ref(geni_of[q], 'sibling', geni_of[v])}")
                    repaired += 1
                    if repaired >= SIBLING_KINSHIP_REPAIR_CAP:
                        break
    print(f"sibling kinship repair: {repaired} existing statement(s) qualified "
          f"(cap {SIBLING_KINSHIP_REPAIR_CAP})")
    # The culture role on live patronymic statements (the Spak model), `patronymic_role_repairs`.
    _item_names = collections.defaultdict(dict)
    _names_path = ROOT / "reports" / "name-item-cjk-labels.tsv"
    if _names_path.exists():
        with open(_names_path, encoding="utf-8", newline="") as fh:
            fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # name-item-cjk-labels.tsv stores wd:Qn in its first column (2026-11-29)
            for r in csv.DictReader(fh, delimiter="	"):
                _item_names[r["qid"]][r["lang"]] = r["label"]
    _roles = patronymic_role_repairs(
        ((q, e) for shard in sorted((ROOT / "reports").glob("garborg-live-items-*.json"))
         for q, e in sorted(json.loads(shard.read_text(encoding="utf-8")).items())
         if q in editable),
        _created_by_us, lambda v: _item_names[v].get("mul") or _item_names[v].get("en"),
        PATRONYMIC_ROLE_REPAIR_CAP)
    lines.extend(_roles)
    print(f"patronymic role repair: {len(_roles)} existing statement(s) qualified "
          f"(cap {PATRONYMIC_ROLE_REPAIR_CAP})")
    lines.append("")

    # ⛔ **A RELATIONAL LABEL ANCHORS ON THE FATHER WHEN THE TREE NAMES HIM. Queue item,
    # 2026-09-27** (Emma: relational descriptions *"define the person ... based off of the primary
    # relationship that already exists on Wikidata"*). The retired `build-nn-label-batch.py`
    # chose the nearest relative recorded ON WIKIDATA, so a father not yet linked there was
    # skipped for the mother or a spouse: 95 of our 668 relational `en` labels, measured that
    # day. `describe_all` chooses from our tree, father first, so its phrase replaces the old one
    # where the old one is still OUR wording (`_our_relational_phrase`; a label a human wrote is
    # left alone) and the new one names the father while the old one does not. `ja`/`zh`/`ko`
    # follow where they too are still ours.
    _child_of = re.compile(r"(?:^|, )(?:son|daughter|child) of (.+)$")
    _relabelled = 0
    for g, q in sorted(our_items.items(), key=lambda kv: kv[1]):
        if _relabelled >= RELATION_RELABEL_CAP:
            break
        have = live_labels.get((q, "en"), "")
        if not have or not _our_relational_phrase(have, "en") or not father.get(g):
            continue
        new = describe_all(g, facts, father, mother, referred_to_as, table,
                           children, spouses, siblings, qid_of=our_items,
                           live_labels=live_labels, fields=fields)
        m = _child_of.search(new.get("en") or "")
        if not m or new.get("en") == have or m.group(1) in have:
            continue
        lines.append(f"#   {q}: en label {have!r} anchors on another relative; the father is named")
        # ⛔ **NO `Len` HERE. Ruled 2026-09-28 (no relationship phrase as an English label),
        # enforced 2026-10-01:** batch `30b61a451` relabelled `Q141522207` `en` to "Ols, father of
        # Britta Olsdotter" from this line. Only the CJK phrases are re-anchored.
        for code in ("ja", "zh", "ko"):
            old = live_labels.get((q, code), "")
            if new.get(code) and old and _our_cjk_relational_phrase(old, code) and new[code] != old:
                lines.append(f'{q}\tL{code}\t"{qs(new[code])}"')
        _relabelled += 1
    if _relabelled:
        print(f"relational labels re-anchored on the father: {_relabelled} (cap {RELATION_RELABEL_CAP})")
    lines.append("")

    # ⛔ **THE RELATIONAL LABELS COME A DAY AFTER CREATION, ENGLISH INCLUDED. Emma, 2026-10-03, by
    # AskUserQuestion ("Approve, English too later"):** an NN person is created `NN` in `mul` and
    # `en` with nothing relational; from the day after, this pass writes the standardized relational
    # label in `en`, `ja`, `zh` and `ko`, *"because then uniqueness isn't as much of an issue"*. Only
    # an item of ours whose `mul` is still a bare `NN …` (no given name), created on an earlier day,
    # and only a slot that is empty or still holds that same `NN …` value.
    from labels import UNNAMED_MARKER
    _created_on = {}
    with open(ROOT / "reports" / "garborg-qids.tsv", encoding="utf-8", newline="") as fh:
        fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # garborg-qids.tsv stores wd:Qn (2026-11-29)
        for r in csv.DictReader(fh, delimiter="\t"):
            if (r.get("created") or "")[:4].isdigit():
                _created_on[r["qid"]] = r["created"][:10]
    _today = datetime.date.today().isoformat()
    _later = 0
    for g, q in sorted(our_items.items(), key=lambda kv: kv[1]):
        if _later >= LATER_RELATIONAL_CAP:
            break
        nn = live_labels.get((q, "mul"), "")
        if (not nn.startswith(f"{UNNAMED_MARKER} ") and nn != UNNAMED_MARKER) \
                or not (_created_on.get(q, _today) < _today) or own_given_name(fields.get(g)):
            continue
        described = describe_all(g, facts, father, mother, referred_to_as, table,
                                 children, spouses, siblings, qid_of=our_items,
                                 live_labels=live_labels, fields=fields)
        wrote = False
        for code in ("en", "ja", "zh", "ko"):
            have = live_labels.get((q, code), "")
            # ⛔ **CONSISTENT ACROSS THE FOUR LANGUAGES. Emma, 2026-10-03 (NN interview):** a slot
            # holding OUR older relationship phrase, or a transliteration of `NN` itself (`ン・…`,
            # `恩·…`, `느느 …`, the ruling's third point), is rewritten to the current phrase too.
            # A label anybody else wrote is never matched by these tests and is left alone.
            stale = (have == nn
                     or (code == "en" and _our_relational_phrase(have, "en"))
                     or (code != "en" and (_our_cjk_relational_phrase(have, code)
                                           or _NN_TRANSLITERATED.match(have))))
            if described.get(code) and (not have or stale) and described[code] != have:
                lines.append(f'{q}\tL{code}\t"{qs(described[code])}"')
                wrote = True
        _later += wrote
    if _later:
        print(f"relational labels a day after creation: {_later} NN item(s) "
              f"(cap {LATER_RELATIONAL_CAP})")
    lines.append("")

    # ---- 2. the next ring ---------------------------------------------------
    create_from = len(lines)
    lines += ["# INDIVIDUALS. Each is linked only to items that already exist; links",
              "#    between two people created here wait for tomorrow, when they have",
              "#    QIDs -- two items minted in one batch cannot point at each other.",
              ""]
    # **⛔ THE NAME-ITEM STEP CANNOT SEE WHO THIS STEP IS ABOUT TO CREATE, so it never mints
    # their names.** Reported 2026-09-07: individuals are supposed to be created already
    # carrying name links, and that was not happening reliably.
    #
    # `build-garborg-name-items.py` draws its bearers from `garborg-qids.tsv` -- people who
    # ALREADY hold a QID -- and ranks by bearer count, so a token needed by somebody being
    # created today competes with tokens borne by hundreds of long-standing ledger people and
    # loses every time. Measured on this batch: the 56 people created need **184** name
    # statements, **107 of them have no item to link to**, and only **1 of the 56** could link
    # every token. The cap is 40 name items a day against ~90 new tokens a batch.
    #
    # So the ring writes what it needs and step 2 reads it. The two run in order --
    # `build-daily-batch.STEPS` is individuals then names -- which is what makes this possible
    # at all. **It does not make today's links appear**: a person and a name item minted in one
    # batch cannot point at each other. It makes TOMORROW's land, which is the sequence working
    # rather than drifting.
    wanted = collections.Counter()
    for g in to_create:
        f_ = fields.get(g) or {}
        for token, usage, _o in statements_tokens(f_):
            wanted[(token, usage)] += 1
    if wanted:
        path = ROOT / "reports" / "name-tokens-needed.tsv"
        with open(path, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, delimiter="\t", lineterminator="\n")
            w.writerow(["token", "usage", "people"])
            # A TOTAL sort key -- § *SORTING MUST BE DETERMINISTIC*.
            for (token, usage), n in sorted(wanted.items(),
                                            key=lambda kv: (-kv[1], kv[0][0], kv[0][1])):
                w.writerow([token, usage, n])
        print(f"{len(wanted)} name token(s) the ring needs -> reports/name-tokens-needed.tsv")

    created = 0
    for g in sorted(to_create, key=lambda x: labels.get(x, "")):
        f, label = facts.get(g), qs(expand_abbreviations(
            without_nickname(labels.get(g, ""), fields.get(g)), g))
        if not f:
            carried.append((g, label, "no derived facts"))
            continue
        # ⛔ **A CREATION CARRIES `P2600 "<g>"`, SO `g` MUST BE A GENI ID.** The tree also holds
        # people with no Geni profile -- FamilySearch `FS<n>` and, since 2026-09-24, the
        # label-only people of `scripts/parse-sweep-trees.py` (`L<n>`) -- and the ring reaches
        # them through the same family maps. Nothing stopped one going out as `P2600 "L123"`.
        # Dropped, not carried: a carry is tomorrow's batch, and this is never anybody's.
        if not g.isdigit():
            continue

        # ⛔ **THE LABEL-COLLISION HOLD IS DELETED, 2026-09-19.** *"This thing literally should
        # not exist."* It held anyone whose label already existed undescribed on Wikidata, and
        # it fired on a NAME MATCH -- `Margareta` against eleven unrelated items, `Hans Larsson`
        # against four, and `NN` against ten, which is a redaction marker that would have
        # collided forever. Twelve real people were being refused permanently to avoid one
        # recoverable refusal.
        #
        # A refusal is one edit; a hold is every run from now on. `wikidata-edit-run` skips a
        # label-collision refusal and carries on, so the cost of finding out from Wikidata is
        # one skipped create and a line in the log.

        # A redacted profile is created and gets NO label. `CLAUDE.md`: *"Private is
        # a redaction marker, not a name, and an item labelled that asserts something
        # false while being impossible to find. The P2600 is what makes it
        # retrievable."* The person is real and none of the structure is redacted —
        # the Geni id, the sex, the parents, the dates all come through.
        low = label.lower()
        # **An unknown-name marker of ANY kind takes the NN treatment, not just `<private>`.**
        # This tested for Geni's redaction markers only, so `NN Jonsdotter` — whose Geni name
        # is literally that — took the ordinary-name path and `NN` went out in the `en` label
        # with no description. `reports/partial-nn.csv` counts **9,539** people with a marker
        # in one name field and a real name in the other; every one of them belongs here.
        # **A BARE GIVEN NAME IS UNNAMED ON THE SURNAME SIDE, so it belongs here.** Ruled
        # 2026-09-07: a single given name is generally not acceptable, and `Given NN` is
        # strongly preferred -- with `NN` in the `mul` label and prose in every other language.
        # That is exactly
        # this branch — `CLAUDE.md` § *`NN` is PRESERVED in `mul`. Descriptive labels are ADDED
        # in other languages*, the `NN Garborg` shape with the halves swapped.
        #
        # `_carries_marker` cannot see them: `Ånon i /Byre/` carries no marker at all, and
        # `Maria /No name/` has already had hers dropped by `drop_marker_surname` upstream. The
        # test is the fields — one token, and no surname Geni actually records.
        # ⛔ **A GIVEN NAME WITH `NN` FOR THE SURNAME IS THE GIVEN NAME. Emma, 2026-10-03 (NN interview):**
        # Geni's `Sara /NN/` was created `Sara NN`; the label is `Sara` in every language now.
        _tk = label.split()
        if (len(_tk) >= 2 and _tk[-1] in ("NN", "N.N.", "nn") and _name_fields(fields.get(g))[0]
                and not _carries_marker(" ".join(_tk[:-1]))):
            label = " ".join(_tk[:-1])
        # A Han name in Geni's GIVEN field is the whole name (`春日大娘皇女`, `中臣可多能祜`): no
        # `NN` is appended to it (2026-10-03, created as `春日大娘皇女 NN`). Surname-only stays NN.
        _sino = sinosphere_name(cjk_first.get(g, ""))
        if _sino and not _name_fields(fields.get(g))[0]:
            # ⛔ **A HAN NAME IN THE SURNAME FIELD ONLY IS CARRIED, NOT ROMANISED.** 2026-10-03: the
            # Qing consorts known by clan name (`鈕祜祿` -> `Q141635363` "Niohuru", ja ニオフル, zh
            # 尼奥胡鲁, Emma: "looks Japanese where it should be Chinese"; `佟佳`, `喜塔臘`, `葉赫納喇`)
            # went out as transliterations of Geni's romanisation, and four were duplicates of
            # empresses Wikidata already had. A reading of a romanisation is not a `ja`/`zh` label,
            # so § THE GATE (no ja/zh, no creation) holds them until their label is decided.
            carried.append((g, label, f"Han surname only ({_sino}): not created from a romanisation"))
            continue
        if _sino and not (re.search(r"[A-Za-z]", label) and not _SINO_HAN.search(label)):
            # ⛔ **NO LATIN LABEL, NO CREATION. Emma, 2026-10-04:** a Sinosphere person is created only
            # when Geni has a Latin record for the `en` label. Without one the item went out with
            # mul/ja/zh and no `en`, so no language held a label and the `en` description together,
            # Wikidata's label+description refusal never fired, and overlapping runs created the
            # same person twice (`reports/duplicate-creations-2026-10-04.csv`).
            carried.append((g, label, f"no Latin label ({_sino}): not created"))
            continue
        redacted = ("<private>" in low or low.startswith("private")
                    or _carries_marker(label)
                    or (not _sino and _nn_surname(label, *_name_fields(fields.get(g))) != label))
        if redacted and args.skip_nn:
            carried.append((g, label, "redacted: skipped by --skip-nn for this run"))
            continue

        block_start = len(lines)
        lines.append("CREATE")
        # Computed HERE so it can be emitted beside the label instead of after the
        # statements -- see the fallback at the end of this block for why that matters.
        #
        # ⛔ **THERE IS NO SUCH THING AS "NO DESCRIPTION". Ruled 2026-09-21:** *"no description
        # info means geni id referencing description not no description"*, said while the
        # duplicates were still coming -- *"we're making too many duplicates and it's
        # bothersome"*. A blank description is the ABSENCE of the deduplication guard, and the
        # guard is the only thing Wikibase refuses a creation on. `Anders Jørgensen Heier`
        # exists twice, `Q141504247` and `Q141502696`, because of this exact hole.
        #
        # So the ladder is fixed and has no bottom rung that emits nothing:
        #
        #     1. the life description        `circa 1518 Bergen, Norway - 1580`
        #     2. the occupation              `Kyrkoherde` (added 2026-09-26)
        #     3. THE GENI ID                 `Geni 6000000000757999620`
        #     (the relationship phrase was rung 3 until 2026-09-30, removed by Emma)
        #
        # Rung 3 is unique by construction -- it is the primary key of this whole project --
        # so two items of ours can never again collide on label plus description. It is a
        # pointer rather than a sentence, which is the point: it describes the record we hold
        # when nothing is known about the person, instead of describing nobody.
        _desc = life_description(f, _PLACES.get(g))
        # ⛔ **RUNG 2 IS THE OCCUPATION, ruled 2026-09-26:** with no dates to describe a person by,
        # the occupation string is the first fallback, before the relationship phrase and the Geni
        # id. A RESOLVED occupation would give its English label, as a place does; nothing
        # resolves occupations yet, so it is the raw string, the first of the `|`-separated values.
        if not _desc:
            _occ = ((f.get("occupations") or "").split(" | ")[0]).strip()
            if _occ and _occ.casefold() not in {"unknown", "ukjent", "okänd", "?", "nn"}:
                # ⛔ **An `en` description is in Latin script.** 2026-09-27: `Moshe Rothenburg`
                # went out with `Den "אבד אלטונה והמבורג"` (a rabbinic title in Hebrew), the raw
                # Geni occupation. An unresolved occupation in another script falls through to
                # the relationship phrase and the Geni id.
                _en = occupation_of(_occ)[1] or (_occ if is_latin_text(_occ) else "")
                _desc = _en[:DESC_MAX].rstrip(" -,")
        # ⛔ **NO RELATIONSHIP PHRASE IN A DESCRIPTION, EVER. Ruled 2026-09-30 (Emma):** *"get rid
        # of all relational things from descriptions. It's Geni ID, its occupation, or its birth
        # to death."* The old rung 3 put `Ingjald Olavson, father of Engel Olavsdotter Osgjerd`
        # on `Q141611110`. The ladder is three rungs now: life description, occupation, Geni id.
        if not _desc:
            _desc = f"Geni {g}"
        _desc_emitted = False
        # **Both branches must leave these bound.** The alias block below reads them after
        # the branch, and the redacted branch never set them -- so creating a redacted
        # person crashed with `UnboundLocalError`. It went unseen because the unfiltered
        # ring happened to contain no redacted people; restricting the ring to one line of
        # ancestry surfaced it immediately. A redacted person has no married-name alias to
        # emit, so empty strings are the right values, not a guard around the block.
        primary, birth = _strip_markers(label) or label, ""
        if redacted or not label:
            # **NOT unlabelled.** `CLAUDE.md` § *`NN` is PRESERVED in `mul`.
            # Descriptive labels are ADDED in other languages* -- the marker stays in
            # `mul` and every local language gets a formulaic description built from
            # the nearest named relative -- `NN` and `private` are the same thing here,
            # ruled 2026-08-16. The surname survives redaction and is real data, so
            # `mul` reads `NN Garborg`, not a bare `NN`.
            # The surname survives redaction and is real data -- CLAUDE.md measured
            # 3,605 such profiles. `<private> Garborg` -> `Garborg`.
            from labels import drop_marker_surname as _dms, UNNAMED_MARKER
            # **An empty label is never emitted, and `NN` is what an unnamed person gets.**
            # `6000000184732963823` is recorded on Geni as a bare `1 NAME` with nothing after
            # it, so the whole chain produced `""` and the batch carried `LAST Lmul ""` --
            # creating an item with no label at all, which is not a person anyone can find and
            # is not what `CLAUDE.md` § *`NN` is PRESERVED in `mul`* asks for. The marker is
            # the floor: `NN` is always preserved in the multi-language label.
            mul_value = _dms(nn_form(qs(labels.get(g, "")))) or UNNAMED_MARKER
            # **`Ånon` -> `Ånon NN`.** The marker sits where the unknown half is, which for
            # these people is the surname rather than the given name. A label that is already
            # two tokens, or is the bare marker, is returned untouched.
            mul_value = _nn_surname(mul_value, *_name_fields(fields.get(g)))
            # ⛔ **A NAME FIELD THAT NAMES A RELATIVE IS NOT A NAME, IN THE LABEL EITHER.**
            # Batch `30b61a451` (2026-10-01) created `Q141612062` as `NN wife of Eirik` and
            # `Q141612168` as `NN mother of Sigrlinn`: Geni's whole name is `Unknown wife of
            # Eirik`, and the marker was swapped for `NN` with the sentence kept. `classify_fields`
            # already empties such a field; the label read the raw string. Marker plus surname.
            if names_a_relative(mul_value):
                _rel_surn = _name_fields(fields.get(g))[1]
                _rel_surn = "" if names_a_relative(_rel_surn) else _rel_surn
                mul_value = f"{UNNAMED_MARKER} {qs(_rel_surn)}".strip()

            # **A married NN woman has TWO recorded surnames and was keeping one.**
            # This branch set `birth = ""` and never reached the alias block below, so
            # `NN /Thaulow/` who married a Hahn went out as one label and the birth
            # surname was dropped. **1,636 NN or redacted people carry a `SURN` and a
            # DIFFERENT `_MARNM`** -- measured over `display-names.csv`, not supposed.
            #
            # `CLAUDE.md` § *The MARRIED name is the real name* decides which way round:
            # the married form is the label and the birth form is the `Amul`. That is
            # exactly what the named branch does, and there is no reason a redacted
            # person should be treated differently -- the surname is the part redaction
            # does not take.
            _f = fields.get(g, {})
            _surn = " ".join((_f.get("surn") or "").split())
            _marnm = " ".join((_f.get("marnm") or "").split())
            _nn_birth = ""
            if _surn and _marnm and _surn.casefold() != _marnm.casefold():
                mul_value = f"{UNNAMED_MARKER} {qs(_marnm)}"
                _nn_birth = f"{UNNAMED_MARKER} {qs(_surn)}"
                # A woman goes under her MAIDEN name (ruled 2026-09-21), so hers swap.
                if not married_is_primary(f["sex"]):
                    mul_value, _nn_birth = _nn_birth, mul_value
            lines.append(f'LAST\tLmul\t"{mul_value}"')
            if _nn_birth and _nn_birth != mul_value:
                lines.append(f'LAST\tAmul\t"{_nn_birth}"')
            # ⛔ **RULED 2026-09-26: FOR AN NN PERSON THE RELATIONSHIP PHRASE IS THE DESCRIPTION
            # WHEN THE FIRST NAME IS KNOWN, AND THE GENI ID IS THE DESCRIPTION WHEN IT IS NOT.**
            # *"the relational thing on the NN people becomes their description"* if their first
            # name is known -- so `Tora NN` is labelled by her name (the `mul` above) and described
            # `mother of Brita Danielsdotter Berg`, where she used to be LABELLED `Tora, mother of
            # …` in every language. With no name at all the phrase stays the label, and *"the Geni
            # ID thing would be the thing that's used … on the NN people"* as the description.
            own = own_given_name(fields.get(g))
            described = describe_all(g, facts, father, mother, referred_to_as, table,
                                     children, spouses, siblings,
                                     qid_of=our_items, live_labels=live_labels,
                                     fields={} if own else fields)
            # ⛔ **AN NN CREATION ALWAYS CARRIES ITS OWN `en` LABEL (queue item, 2026-09-25).**
            # Wikidata refuses a second item only on a matching label AND description in ONE
            # language. `Q141562038` went out `Lmul "NN"` + `Den "Geni …"` with no `Len`, so the
            # `en` pair the refusal needs did not exist and nothing stopped a second creation.
            # 94 of the 716 people in the 2026-09-27 batch were shaped that way, every one an NN
            # person. The label is the `mul` value itself; the en-us pass leaves it alone, since
            # `en` and `mul` agree.
            # ⛔ **Ruled 2026-09-30 (Emma): the description is the life description, the
            # occupation or the Geni id (`_desc`), never the relationship phrase**, for an NN
            # person as for anyone else.
            if own or not described:
                lines.append(f'LAST\tLen\t"{mul_value}"')
                if not _desc_emitted:
                    lines.append(f'LAST\tDen\t"{qs(_desc)}"')
                    _desc_emitted = True
            else:
                # ⛔ **NO RELATIONSHIP PHRASE AS AN ENGLISH LABEL. Ruled 2026-09-28, enforced
                # 2026-10-01** (20 creations in batch `30b61a451` went out as `Len "wife of …"`):
                # an NN person is `NN` in `mul` and `NN` in `en`.
                # ⛔ **AND NO RELATIONSHIP PHRASE IN ANY LANGUAGE AT CREATION. Emma, 2026-10-03 (by
                # AskUserQuestion):** *"nothing should be created under them"*; the relational labels
                # come a day later, from `_later_relational_labels`, English included.
                lines.append(f'LAST\tLen\t"{mul_value}"')
                if not _desc_emitted:
                    lines.append(f'LAST\tDen\t"{qs(_desc)}"')
                    _desc_emitted = True
            if not described:
                carried.append((g, label, "redacted: no named relative to describe by"))
        elif _sino:
            # ⛔ **A SINOSPHERE PERSON: THE HAN NAME IN `mul`, `ja` AND `zh`; NO TRANSLITERATION.**
            # `sinosphere_name` says why. `en` takes Geni's own Latin record when there is one
            # (`Nobuko Toriikoji` is Geni's, not ours); `ko` is left empty rather than given a
            # reading of the romanisation, which is the line Emma removed from `Q141634581`.
            if re.search(r"[A-Za-z]", primary) and not _SINO_HAN.search(primary):
                lines.append(f'LAST\tLen\t"{qs(primary)}"')
                lines.append(f'LAST\tDen\t"{qs(_desc)}"')
                _desc_emitted = True
            lines.append(f'LAST\tLmul\t"{qs(_sino)}"')
            lines.append(f'LAST\tLja\t"{qs(_sino)}"')
            lines.append(f'LAST\tLzh\t"{qs(_sino)}"')
        else:
            # **The MARRIED name is the primary label; the BIRTH name is an alias.**
            # Ruled 2026-08-24, after running the first batch: the married name is the
            # primary label and the birth name is the `Amul`, with the outgoing `Lmul`
            # becoming an `Amul`, the `Lja` an `Aja`, and so on. The first version had it
            # exactly backwards -- birth name in `en` and `mul`, married name pushed out as
            # an `Aen` alias -- and cost a corrective run over five items.
            f_ = fields.get(g, {})
            surn = " ".join((f_.get("surn") or "").split())
            marnm = " ".join((f_.get("marnm") or "").split())
            # `SURN` must be populated for `_MARNM` to mean *married*: `CLAUDE.md`
            # measured 43% of `_MARNM` values as the ONLY surname on the record, where
            # it is the family name rather than a married one.
            is_married = bool(marnm and surn and marnm.casefold() != surn.casefold())

            # ⛔ **DROP TITLES, KEEP ORDINALS, on this rebuild too (2026-10-04).** `classify_fields`
            # reads `I` as `unknown`, so `Guy I /d'Aumelas/` with `_MARNM de Montpellier` was created
            # as `Q141632439` `Guy d'Aumelas`. A Roman numeral the derived label kept (it has
            # already been through the regnal/initial rules) stays.
            _label_toks = set(label.split())
            given = [t for t, u, _o in classify_fields(f_.get("givn", ""), "")
                     if u in ("given", "patronymic")
                     or (u == "unknown" and re.fullmatch(r"[IVXLC]+", t) and t in _label_toks)]
            # ⛔ **A MARRIED LABEL WITHOUT THE PERSON'S GIVEN NAMES IS NEVER BUILT.** With `given`
            # empty this made the label the bare married surname: `Q141492819` went out as
            # `Talgje`, and a census on 2026-09-25 found 7 of 8,350 created items shaped that way.
            # With no given tokens the derived label stands and the married form is not flipped in.
            if is_married and not given:
                is_married = False
            # **The expansion has to happen HERE, not on `label`.** For a married person
            # `primary` is rebuilt out of the raw `GIVN` and `_MARNM` fields, so an expansion
            # applied to `label` upstream is thrown away -- which is exactly how
            # `Anne Govertsdtr. Bratland` kept its abbreviation through two rebuilds while
            # `expand_abbreviations` tested correct in isolation. Married people are the
            # majority of the batch, so the upstream call alone fixed almost nobody.
            # ⛔ **THE PATRONYMIC ARRIVES TWICE HERE TOO** (the "Duplicated patronymics" item, Emma
            # 2026-10-05): Geni writes it into `GIVN` and `SURN` alike (`Marta Monsdatter /Monsdatter/`),
            # and this rebuild joined them raw, so a married woman went out as `Marta Monsdatter
            # Monsdatter` while `derived-labels.csv` (which calls the same function) had it right.
            primary = drop_repeated_patronymic(expand_abbreviations(
                " ".join(given + marnm.split()), g)) if is_married else label
            birth = drop_repeated_patronymic(expand_abbreviations(
                " ".join(given + surn.split()), g)) if is_married else ""

            # **A marker in the SURNAME slot never reaches a label.** Ruled 2026-08-29, on
            # `Q141217396` coming out *Maria No name*: such a person is called by their first
            # name alone. `is_marker_label` tests the whole label or a LEADING marker, so
            # `unknown Bloomfield` was caught and `Maria No name` was not -- and Geni puts
            # the marker in `SURN`, which is always the trailing position.
            from labels import drop_marker_surname
            primary = drop_marker_surname(primary, marnm, surn)
            birth = drop_marker_surname(birth, surn) if birth else birth
            # ⛔ **A WOMAN GOES UNDER HER MAIDEN NAME.** Ruled 2026-09-21, reversing the block
            # above for women only: her `mul`/`en` is the birth form and the married form is
            # the `Amul`. `birth` below is then the ALIAS, whichever name it holds.
            if is_married and not married_is_primary(f["sex"]):
                primary, birth = birth, primary

            # **`en` only for a name written in Latin script.** The non-Latin fallback
            # above rescues 55,547 people from being created as a bare `NN`, but their
            # name is Korean or Chinese and an ENGLISH label holding it is wrong twice
            # over -- it is not English, and `Help:Default values for labels and aliases`
            # says a name not in Latin script should not be a default label. `mul` is the
            # language-neutral slot and takes it.
            # **A generation suffix is normalised HERE too, and it was not.** Reported
            # 2026-09-05 on `Q141283784` *Lars Jonson d.y. Skrudland*, as a violation of the
            # `d.y.` rule. That rule, set the same day, is `Lmul … II` and
            # `Len … Jr.`, and `namemodel.normalise_generation_suffix` implements it — but
            # it was wired into `derive-labels.py` and the corrections pass and **never into
            # this block**, which is where a new item's labels are actually written. So every
            # creation went out carrying the Norwegian abbreviation in every language, and
            # `label_in` below then transliterated it as a name: `…・ドイ・…`, `…디…`.
            #
            # The suspected cause was the suffix's position, but the position is fine:
            # `_SUFFIX_RE` is unanchored and
            # takes `Lars Jonson d.y. Skrudland` to `Lars Jonson II Skrudland`. Nothing here
            # called it. `CLAUDE.md` § *Code that is WRITTEN but never CALLED is not done*.
            # **And the same for a description marker, wired here at the same time rather
            # than a day later.** `primary` comes from `derived-labels.csv`, which is clean
            # once `derive-labels.py` re-runs -- but the generation-suffix rule was correct in
            # exactly that way and still went out wrong from this block for a day, because a
            # label reaching here by any other route is unfiltered. It costs one call.
            _nsfx_new = (fields.get(g) or {}).get("nsfx", "")
            primary = drop_description_suffix(primary, _nsfx_new)
            # ⛔ A relative in the name field is not a name (2026-10-02, CI run 37083138171): Geni's
            # `Mary, wife of Maurice /de Menteith/` reached the batch as `Len "Mary, wife of Maurice
            # de Menteith"`. The given name stays, the relation goes: `Mary NN`.
            _rel = re.match(r"^(.{1,120}?),\s*(?:son|daughter|child|husband|wife|spouse|father"
                            r"|mother|parent) of\b", primary)
            if _rel:
                _given = _rel.group(1).strip(" ?")
                primary = f"{_given} NN" if re.search(r"[^\W\d_]", _given) else "NN"
            # ⛔ Source debris never reaches a new item's label (error report from the audit of
            # batch 8bb75afff, 2026-10-06): a stray bracket or `?`, a title out of `NSFX`, a
            # bracketed or comma-separated second name. `namemodel.creation_label_debris`.
            primary, _debris_alias = creation_label_debris(primary, _nsfx_new)
            if birth:
                birth = creation_label_debris(birth, _nsfx_new)[0]
            # `generation` rather than `_nsfx_new`: the suffix may sit on a name record
            # this person's `fields` row is not, and `primary` is rebuilt from `GIVN` +
            # `_MARNM` for a married person, which drops anything the label carried.
            _gen = generation.get(g, "")
            mul_form = normalise_generation_suffix(primary, "mul", _gen)
            en_form = normalise_generation_suffix(primary, "en", _gen)
            if re.search(r"[A-Za-z]", primary):
                lines.append(f'LAST\tLen\t"{qs(en_form)}"')
                # The languages that write `d.y.`/`d.e.`/`d.ä.` get it, suffix last.
                for _code, _native in native_generation_labels(primary, _gen).items():
                    lines.append(f'LAST\tL{_code}\t"{qs(_native)}"')
                # ⛔ **IMMEDIATELY AFTER THE `en` LABEL, AND EVERY INDIVIDUAL GETS ONE.**
                # Ruled 2026-09-19: *"every individual needs a description"*, after a
                # measurement on the composed batch -- **107 of 129 creations, 83%, carried no
                # `Den` at all**, because `life_description` returns empty for anyone with no
                # usable birth or death data and the emitter was `if _desc:`. Five of every six
                # items we created therefore had NO deduplication guard, which is how
                # `Anders Jørgensen Heier` came to exist as both `Q141504247` and `Q141502696`.
                # A blank description is not a weak guard, it is the absence of one.
                #
                # The fallback is `describe_all`, which is NOT invented here -- it is the
                # formulaic phrase the redacted branch above already writes as a LABEL,
                # *"daughter of Arne Olaus Fjørtoft Garborg"*. Dates are preferred when there
                # are any.
                #
                # ⛔ **AND THE HOLE THIS COMMENT USED TO END ON IS CLOSED.** It said *"a person
                # with neither dates nor a named relative still yields nothing, and that is the
                # only remaining hole"* -- a hole in the one guard against duplicating our own
                # items, left open and written down instead of filled. Ruled 2026-09-21: the
                # third rung is the Geni id, and it is applied at the top of the block so every
                # branch gets it. `_desc` is non-empty by the time control reaches here.
                if _desc:
                    lines.append(f'LAST\tDen\t"{qs(_desc)}"')
                    _desc_emitted = True
            lines.append(f'LAST\tLmul\t"{qs(mul_form)}"')
            # **No `Aen`. Ever.** Ruled 2026-08-26: no `Aen` is ever added, and only
            # non-Latin-script forms get aliases for a birth name that is not in `Amul`.
            # The birth name is an `Amul` and nothing else; the
            # `Aja`/`Azh` below are the one exception, and only because a non-Latin form
            # cannot live in `mul`.
            if birth and qs(birth) != qs(mul_form):
                lines.append(f'LAST\tAmul\t"{qs(birth)}"')
            if _debris_alias and qs(_debris_alias) not in (qs(mul_form), qs(birth or "")):
                lines.append(f'LAST\tAmul\t"{qs(_debris_alias)}"')

            # The CJK labels transliterate the PRIMARY form, which is `mul` -- `CLAUDE.md`
            # § *The MARRIED name is the real name*. So they follow the normalised label, not
            # the raw Geni one, and a suffix reaches them as an ordinal rather than as a word
            # to spell out.
            ja, zh, ko = label_in(mul_form, table)
            if ja:
                lines.append(f'LAST\tLja\t"{ja}"')
                lines.append(f'LAST\tLzh\t"{zh}"')
                # **Korean is CJK and a creation carries it too**, ruled 2026-09-01: CJK
                # includes Korean. Without this the gate could require `ko`
                # while the CREATE block never wrote one.
                lines.append(f'LAST\tLko\t"{ko}"')
                # Disabled 2026-09-27 (see the commented block above describe_all):
                # for _code, _label in standard_script_labels(mul_form).items():
                #     lines.append(f'LAST\tL{_code}\t"{qs(_label)}"')
                # **A TRANSLITERATED birth name is not a `ja`/`zh` alias**, ruled 2026-08-30:
                # the transliteration of the Geni display name does not go into Japanese or
                # Chinese aliases at all.
                #
                # The rule above was already narrower than what this did. `CLAUDE.md`
                # § *The MARRIED name is the real name* allows `Aja`/`Azh` for **a non-Latin
                # birth form**, *"which cannot live in `mul`"* -- a name already written in
                # CJK. This emitted `ペルネル・ヴェライネ・スヘルン`, our own transliteration of
                # a Latin name, which is a reading we invented rather than a form the person
                # actually has.
                #
                # So the alias survives only where the birth name is genuinely non-Latin, and
                # then it is the name itself, not a transliteration of it.
                if birth and not re.search(r"[A-Za-zÀ-ÿ]", birth):
                    lines.append(f'LAST\tAja\t"{qs(birth)}"')
                    lines.append(f'LAST\tAzh\t"{qs(birth)}"')
            else:
                # **THE GATE: no `ja`/`zh`, no creation.** Confirmed 2026-08-31, when asked
                # whether the seven-language rule is still real given that the daily batch
                # creates people every day: still a gate, and the daily batch was violating it.
                #
                # It was. This carried the person forward AND emitted the `CREATE` anyway, so
                # the carry-forward recorded a debt that was never owed while the person was
                # made without their CJK labels regardless. Abandoning the block is what the
                # carry always claimed to be doing.
                #
                # `queue.md` § *ABSOLUTE PREREQUISITE* is the earlier statement of the same
                # rule -- CJK labels are an absolute prerequisite for creating any individual --
                # filed for later. The 2026-08-31 ruling moves it to now.
                carried.append((g, label, "GATE: no ja/zh/ko label, so not created"))
                del lines[block_start:]
                continue
        lines.append(f"LAST\tP31\t{HUMAN}")
        if f["sex"] in SEX:
            lines.append(f"LAST\tP21\t{SEX[f['sex']]}")
        # **`P1810` *subject named as*, qualifying the Geni id with the name Geni renders.**
        # Set 2026-08-28: `P1810` carries the specific name Geni gives a person. Datatype
        # confirmed OFFLINE against the downloaded item store rather
        # than guessed: every `P1810` in `wikidata/items/` is a plain `string` qualifier and
        # every one of them sits on an external identifier -- `P396`, `P1280`, `P8034`,
        # `P12458` -- so hanging it on `P2600` is the established shape, not an invention.
        #
        # The value is `display_name` from `display-names.csv`, NOT our label: the point of
        # the property is what the source database calls the person, and our label is the
        # married form we chose on 2026-08-29. They differ for exactly the people it matters
        # for.
        lines.append(f'LAST\tP2600\t"{g}"{named_as(g)}')
        # **A date carries its GEDCOM modifier as a qualifier, or it asserts something Geni
        # does not.** Ruled 2026-08-29: the qualifiers are needed, and were close to a
        # prerequisite for putting any Geni information on Wikidata at all.
        #
        # Every `ABT`, `BEF`, `AFT` and `BET x AND y` was being flattened to a bare value --
        # **70,665 `about`, 5,923 `after`, 5,907 `before`, 3,004 `between`** in
        # `derived-facts.csv` -- which states a date the source explicitly hedges. The parse
        # was never the missing part: that file has carried `birth_date_modifier` and
        # `birth_date_year_end` all along, and `genimerge.dates` is the authority on the
        # grammar. Only the emission was absent.
        #
        # ⛔ **A DEATH BEFORE THE BIRTH WRITES NEITHER DATE. 2026-10-08** (error report on batch
        # `fb299cd39`): `Q141654716` Jeanne de Pacy went live born 1328 and died 1285, and
        # `Q141670688` Harald Gyrdsson born circa 830 (Geni) and died 815 (FamilySearch, which
        # gives born 735): the two dates can come from different sources, and nothing checked
        # that they fit. The pair contradicts itself, so neither goes out. The year carries its
        # sign, so a BCE pair compares the right way round.
        _yr = lambda iso: (-1 if iso.startswith("-") else 1) * int(iso.lstrip("+-").split("-")[0])
        _dates_contradict = bool(f["birth_date_iso"] and f["death_date_iso"]) and \
            _yr(f["death_date_iso"]) < _yr(f["birth_date_iso"])
        for prop, iso, prec, mod, end, event, raw in (
                ("P569", f["birth_date_iso"], f["birth_date_precision"],
                 f.get("birth_date_modifier", ""), f.get("birth_date_year_end", ""),
                 "BIRT", f.get("birth_date_raw", "")),
                ("P570", f["death_date_iso"], f["death_date_precision"],
                 f.get("death_date_modifier", ""), f.get("death_date_year_end", ""),
                 "DEAT", f.get("death_date_raw", ""))):
            if iso and prec and not _dates_contradict:
                lines.append(f"LAST\t{prop}\t{iso}/{prec}"
                             f"{date_quals(mod, iso, prec, end)}{cite_date(g, event, raw)}")
        # ⛔ **PLACE OF BIRTH AND DEATH: OUR READING AS THE VALUE, THE SOURCE'S STRING AS `P1932`.**
        # Ruled 2026-09-26: *"use the qualifier object named as to give whatever the actual string
        # was in the source and then our interpretation of the string."* The reading comes from
        # `reports/place-qids.tsv` (`scripts/resolve-places.py`), so every value stays checkable
        # against the text it was read from.
        for prop, key in (("P19", "birth_place"), ("P20", "death_place")):
            raw = " ".join(((_PLACES.get(g) or {}).get(key) or "").split())
            qid = place_qid(raw)
            if qid:
                _ev = "BIRT PLAC" if prop == "P19" else "DEAT PLAC"
                lines.append(f'LAST\t{prop}\t{qid}\tP1932\t"{qs(raw)}"{cite_date(g, _ev, raw)}')
        # `P106` *occupation* the same way: our reading as the value, the source string as `P1932`.
        _occ_raw = ((f.get("occupations") or "").split(" | ")[0]).strip()
        _occ_qid = occupation_of(_occ_raw)[0]
        if _occ_qid:
            lines.append(f'LAST\tP106\t{_occ_qid}\tP1932\t"{qs(_occ_raw)}"{ref(g)}')
        # **`LAST` IS valid as a VALUE, and this batch never used it.**
        #
        # Reported 2026-08-25: two-way relationship adding at creation time is completely
        # possible and was never done, on the belief that a line had to go `LAST PID QID`
        # rather than `QID PID LAST`.
        #
        # That belief was an invented limit. `LAST` cannot be the value in a statement whose
        # subject is *also* newly created -- two items minted in one run cannot point at each
        # other, because `LAST` names only the most recent. That is the real limit, and it is
        # the one the batch-rules dictation describes. **It says nothing about a
        # statement whose subject already exists**: `Q467497 P40 LAST` is ordinary
        # QuickStatements and resolves to the item this block just made.
        #
        # Generalising the narrow limit into "no reciprocals at all" is what produced the
        # one-way links that then had to be fixed by hand, and `build-missing-reciprocals.py`
        # exists only because of it. Every relationship to somebody who ALREADY has a QID is
        # now emitted in both directions in the same run.
        reciprocal = []
        # ⛔ **A RELATIVE WIKIDATA ALREADY HAS IS LINKED BY ITS QID, NOT ONLY A LEDGER ONE.
        # 2026-09-28:** the ancestor ring now walks through people Wikidata holds by `P2600` or by
        # the correspondence, and the parents above them were held (1,452 on 2026-09-28, "no
        # relationship could be emitted") because only ledger QIDs were linked. The locality gate
        # (`editable`) is unchanged, so the chain advances one generation a run.
        def _rq(x):
            return our_items.get(x) or _known_qid.get(x)
        for prop, target, back in (("P22", father.get(g), "P40"),
                                   ("P25", mother.get(g), "P40")):
            # ⛔ No locality test on a creation's own relatives (Emma, 2026-10-02): the new item
            # is edited, so everyone one hop from it is in the universe, and the gates read
            # them as members through `qs_v1.creation_relatives`.
            if target and _rq(target):
                _rel = (RELATION_OF[prop], target)
                lines.append(f"LAST\t{prop}\t{_rq(target)}{ref(g, *_rel)}")
                reciprocal.append((_rq(target), back, g, "", _rel))
        for sp in sorted(spouses.get(g, ())):
            if _rq(sp):
                _mq = marriage_qualifiers(g, sp)
                lines.append(f"LAST\tP26\t{_rq(sp)}{_mq}{ref(g, 'spouse', sp)}")
                reciprocal.append((_rq(sp), "P26", g, _mq, ("spouse", sp)))
        # **The cap is 10 a day ACROSS EVERY BATCH, and this site was escaping it.**
        # `CLAUDE.md` § *`P3373` sibling is capped at 10 a day*: *"A builder emitting
        # siblings must count them and stop."* The additions pass counted; this one, on the
        # people being CREATED, did not -- so a run came out with 10 capped statements and
        # **28 uncapped**, 38 in a file whose whole reason for the cap is that sibling links
        # are too numerous to send in one batch. `_siblings_emitted` is shared module state
        # precisely so both sites draw on one budget.
        #
        # ⛔ **SUPERSEDED FOR CREATIONS, 2026-10-02 (Emma):** *"The created people were supposed
        # to at their creation have all relationships possible to add for them added."* A new
        # person gets every sibling with an item, Wikidata's as well as ours, and the cap does
        # not hold them back; the budget is still drawn on so the additions pass sees them.
        for sib in sorted(siblings.get(g, ())):
            if _rq(sib):
                _siblings_emitted.append(("LAST", _rq(sib)))
                lines.append(f"LAST\tP3373\t{_rq(sib)}"
                             f"{sibling_kinship(g, sib, fam_rows, facts)}"
                             f"{ref(g, 'sibling', sib)}")
                reciprocal.append((_rq(sib), "P3373", g,
                                   sibling_kinship(sib, g, fam_rows, facts), ("sibling", sib)))
        for kid in sorted(children.get(g, ())):
            if _rq(kid):
                lines.append(f"LAST\tP40\t{_rq(kid)}{ref(g, 'child', kid)}")
                _sx = sex_of(g)
                if _sx in ("M", "F"):
                    reciprocal.append((_rq(kid), "P22" if _sx == "M" else "P25", g, "",
                                       ("child", kid)))

        # **The other direction, in the SAME run.** `Q… P… LAST` -- the subject already
        # exists, so QuickStatements resolves `LAST` to the item created just above.
        # This is what makes the batch two-way instead of leaving one-way links behind.
        # The reciprocal is the same link read from the other end, so it cites the same way;
        # the fifth element is `(relation, relative)` from the created person's side.
        for subject, prop, source, *rest in reciprocal:
            qual = rest[0] if rest else ""
            rel = rest[1] if len(rest) > 1 else (None, None)
            lines.append(f"{subject}\t{prop}\tLAST{qual}{ref(source, *rel)}")

        # The name model. Ruled 2026-08-24: the names are to be modelled properly, which
        # the earlier version did not do. Only tokens whose item ALREADY exists --
        # the ones still to be made are in reports/wikidata-garborg-name-items.txt and
        # join the batch the day after that runs, same single-run rule as everyone.
        # **⛔ A REDACTED PERSON'S SURNAME IS REAL DATA AND BECOMES A `P734`.** `CLAUDE.md`
        # § *Redacted people go in* says it outright: `<private> /Larsson/` withholds the
        # GIVEN name and not the family one, and the surname *"feeds the `P734` family-name
        # work"*. This gate withheld it -- so `NN Andersson`, `NN Skjelbrei` and every
        # `<private> Surname` went out with no name statement at all while their name items
        # sat there. Reported 2026-09-09: people's names were not being linked as soon as
        # they were created, though the items existed and were ready.
        #
        # The reasoning it was built on was a redundancy argument over THREE people --
        # *"`Garborg` is their father's family name, which `P22` already says"* -- and
        # redundancy is not a reason to withhold a statement (§ *The purpose is to ADD to
        # Wikidata*). It then generalised over a `redacted` test that has widened enormously
        # since: **114,782** people carry a marker or `<private>`, of whom **4,798** have a
        # name the model can resolve today -- 3,831 `P734`, 1,333 `P735`, 495 `P5056`.
        #
        # **Nothing is needed in its place, measured rather than assumed.** The marker never
        # becomes a name: `classify_fields` drops it through `name_shape`, so
        # `<private> Garborg` yields `P734` Garborg alone, `Private` yields nothing, and
        # `En dodfodd son Bielke` -- the stillborn case the old gate was written for -- yields
        # `P734` Bielke alone, which is exactly what that gate's own docstring promised and
        # its caller prevented.
        dad = father.get(g)
        name_statements, unresolved = name_lines(
            labels[g], plan, g, father_item(dad),
            fields=fields.get(g), sex=f["sex"],
            father_name=labels.get(dad, "") if dad else "",
            father_aka=aka.get(dad, "") if dad else "",
            father_given=given_name.get(dad, "") if dad else "",
            cjk=cjk_first.get(g, ""),
            children_names=" ".join(labels.get(k, "") for k in children_of.get(g, ())))
        lines.extend(name_statements)
        # ⛔ **A PATRONYMIC NAME WITH NO SURNAME SAYS SO: `P734` = `Q108474139`. Emma, 2026-10-03** (on
        # `Q141628094` Fernando Gundemárez): "with our name construction I think this is relatively
        # important". Only a given name plus a patronymic and no family token in Geni's fields: a bare
        # given name or an NN person has an UNKNOWN surname, which is not the same claim, and a Han name
        # carries its clan inside the given field.
        _usages = {u for _t, u, _o in statements_tokens(fields.get(g) or {})}
        if ("patronymic" in _usages and "family" not in _usages and not _sino and not redacted
                and not any(ln.startswith("LAST	P734	") for ln in name_statements)):
            lines.append(f"LAST	P734	{NO_FAMILY_NAME}")
        # Aliases: the nickname, and the full name under a married surname. These were
        # asked for alongside the second `P734` *family name*.
        # An alias identical to the label is noise. Now that the married name is
        # the primary label, `aliases_for`'s married-full-name alias often
        # duplicates it exactly -- `Aen "Inger Kristoffersdatter"` sitting beside
        # `Len "Inger Kristoffersdatter"`. The birth-name alias is already emitted
        # with the labels above, so this carries only what those do not.
        # **An alias is an `Amul` and nothing else**, ruled 2026-08-26: no `Aen` is ever
        # added. This block wrote both, and before 2026-08-25 it
        # wrote `Aen` alone — an alias that exists only in `en` is invisible to every
        # other language, which is why `mul` is the one that matters and `en` is the
        # one that never applies.
        emitted = {qs(primary), qs(birth), qs(_sino)}
        for alias in aliases_for(fields.get(g, {})):
            if qs(alias) and qs(alias) not in emitted:
                lines.append(f'LAST	Amul	"{qs(alias)}"')
                emitted.add(qs(alias))
        for note in unresolved:
            carried.append((g, label, f"name item missing: {note}"))

        # ⛔ **THE LIFE DESCRIPTION GOES BESIDE THE LABEL, NOT AT THE END.** Ruled 2026-09-19:
        # *"the den should be immediately after the en label"*. It is emitted with the labels
        # above; this is only the fallback for a branch that emitted no label at all, so a
        # description can never be silently dropped.
        #
        # **This comment used to say the opposite** -- *"emitted last in the block so it never
        # separates a CREATE from its labels"* -- and that reasoning is backwards. QuickStatements
        # applies a CREATE block line by line, so emitting `Den` last means the item is born
        # LABEL-ONLY and carries every statement before it ever gets a description. The
        # label-plus-description pair is the ONLY thing Wikibase deduplicates on, so a duplicate
        # cannot be refused until the final line -- by which point the duplicate exists and is
        # fully furnished. Measured on `Anders Jørgensen Heier`: `Q141504247` and `Q141502696`
        # both exist, and the `Den` on one failed with *already has label ... using the same
        # description text*, the guard firing far too late to prevent anything.
        if _desc and not _desc_emitted:
            lines.append(f'LAST\tDen\t"{qs(_desc)}"')

        # **A creation with NO relationship is not shipped. It is carried.**
        #
        # Reported 2026-08-29 on `Anders Persson`: an item with no relationships and no
        # place in the tree. Relationships at creation are what keep an item from being
        # deleted, and a bare `instance of human` with a `P2600` and nothing else is exactly
        # what gets nominated for deletion.
        #
        # The cause was a composition bug, not an emission one. Rule 3 picks a person **for**
        # a spouse — and when that spouse is also being created today, the same-run limit
        # (`LAST` names only the most recent item) strips the one link they were chosen for.
        # Anders Persson and Peder Tormodson Foss both arrived this way: every other relative
        # of theirs has no QID, and the single relative that mattered was in the same file.
        #
        # Holding them costs nothing. Tomorrow the spouse has a QID and the link is ordinary.
        if g not in _super and not any(re.match(r"^(LAST|Q[0-9]+)	(P22|P25|P26|P40|P3373)	", ln)
                                       for ln in lines[block_start:]):
            del lines[block_start:]
            carried.append((g, label,
                            "no relationship could be emitted: every relative either has no "
                            "QID or is being created in this same batch"))
            continue
        # ⛔ **NO `en` LABEL, NO CREATION, WHICHEVER BRANCH BUILT THE BLOCK. Emma, 2026-10-04:** *"the
        # no English language labels on unnamed people is a fucking crisis"*. 193 Han-named people
        # went out on 2026-10-04 with mul/ja/zh only; the `sinosphere_name` guard above catches that
        # branch, and this catches any branch that ever forgets.
        if not any(ln.startswith("LAST\tLen\t") for ln in lines[block_start:]):
            del lines[block_start:]
            carried.append((g, label, "no en label: not created"))
            continue

        lines.append("")
        created += 1

    # The specified order, applied at the last moment so neither section's construction has to
    # care: preamble, then the INDIVIDUALS this run creates, then the RELATIONSHIPS
    # between items that already existed. Names are the middle step and live in
    # `reports/wikidata-garborg-name-items.txt`, run between the two.
    lines = lines[:preamble] + lines[create_from:] + lines[rel_from:create_from]

    # **Drop every statement the item already holds, as a POST-PASS.** The check inside
    # `add()` caught only what `add()` emitted; the name-statement block appends to `lines`
    # directly, so 81 of 98 concrete-valued statements survived it. This file emits from a
    # dozen places and a rule applied at each call site is a rule missed at the thirteenth --
    # the same reason the per-line comments are a post-pass.
    #
    # `LAST` is never dropped: it names an item being created in this run, so the statement
    # cannot already exist. Labels and aliases are never dropped either -- they REPLACE, and
    # whether to send one is a different question from whether a claim is present.
    #
    # ⛔ **AND IT IS A BARE RESTATEMENT THAT IS THE WASTE, NOT EVERY RESTATEMENT.** This tested
    # `len(parts) >= 3`, which would also delete `Q… P2600 "…" P1810 "…"` — the subject-named-as
    # backfill, whose ENTIRE PURPOSE is to re-state a statement that already exists in order to
    # attach a qualifier it lacks. Ruled 2026-09-14: *"add the subject named as to existing
    # P2600 properties within the universe"*, and `CLAUDE.md` says the mechanism outright —
    # *"Re-stating property+value attaches the reference; it does not add a second statement."*
    #
    # The backfill escaped this only by appending in `pipeline.yml` after this script has
    # finished. It is one wiring change away from being silently gutted, so the predicate says
    # what it means: a line that carries NOTHING but the triple is a no-op and goes; a line that
    # attaches a qualifier or a reference is a real edit and stays. The emitter already checked
    # the qualifier is absent — `build-subject-named-as-backfill` counts those as `already`.
    if live_values:
        lines, _dropped = drop_held_restatements(lines, live_values)
        print(f"{_dropped} statements dropped: the item already holds them")

    # **Say what the suppressor stopped, every run.** A guard nobody can see is a guard
    # nobody trusts, and this one exists precisely because a silent re-emission started an
    # edit war. If this number is ever large, that is worth reading rather than ignoring.
    if suppressed_hits:
        print(f"suppressed: {len(suppressed_hits)} statement(s) another editor removed and "
              f"this batch would have re-added")
        for q, prop, value in sorted(suppressed_hits)[:10]:
            print(f"   {q} {prop} -> {value}")

    # **A comment above every line**, the format set 2026-08-26. `name_of` resolves either a
    # QID or a Geni id to a person, so the comments read as sentences rather than as pairs
    # of numbers; `qid_to_geni` inverts the ledger for that.
    qid_to_geni = {q: g for g, q in our_items.items()}

    def name_of(token):
        # **A redaction marker never reaches the file, not even as prose.** `qscomment` names
        # people from the raw display label, so `<private> Skårland` was appearing in comment
        # lines — asserting nothing on Wikidata, but writing out the marker `CLAUDE.md`
        # § *Redacted people go in. `Private` never becomes a label* exists to keep out. The
        # person is still named by whatever survives redaction, which for `<private> /Surname/`
        # is the surname — the part that is real data.
        geni = qid_to_geni.get(token, token)
        raw = labels.get(geni, "")
        low = raw.lower()
        if "<private>" in low or low.strip() == "private":
            raw = re.sub(r"(?i)<private>\s*", "", raw).strip() or "NN"
            raw = f"NN {raw}" if not raw.startswith("NN") else raw
        return qs(raw)

    lines = annotate(lines, name_of)

    # **The last gate: nothing excluded may reach the file, in any position.**
    #
    # Enforced here rather than only where statements are built, for the reason `qscomment`
    # gives about comments: this file emits from a dozen sites and a rule applied at each one
    # is a rule that will be missed at the thirteenth. It was — the batch of 2026-08-27 wrote
    # a `P22` and a `P25` onto an excluded item, attaching it to the
    # 1,339,227-person component containing Charlemagne, because that Geni id arrives through
    # `paths/bergitte-to-emma.tsv`, whose step 1 is that person.
    #
    # **A statement line is DROPPED; a `CREATE` for an excluded person REFUSES the run.**
    # Dropping a statement cannot change which item a later `LAST` resolves to — only a
    # dropped `CREATE` could do that — so the two cases are not the same risk and are not
    # treated the same way. The preceding comment goes with the line it describes.
    # **The kluge is enforced HERE too, not only in the subgraph walk.**
    #
    # **The premise, stated 2026-08-29:** assume the algorithm was broken somewhere and might
    # try to do something with these people anyway. That is the right premise, and removing them from the `universe` does not meet
    # it: `universe` only governs the subgraph walk, so it gates CREATIONS. The additions pass
    # iterates the whole ledger, and the three Buyeo people ARE in the ledger -- so a bug
    # anywhere upstream could still emit a statement about them.
    #
    # This filter is the last thing that touches the file, so it holds whatever the rest of the
    # algorithm did.
    #
    # **The 178 clan individuals are deliberately NOT here.** Ruled the same day: their
    # labelling probably changes in September, but universe membership does not happen until
    # October. They are blocked from the universe and their labels still
    # go out; excluding them here would silently drop the 15-a-day label drip.
    excluded = (set(KLUGE_UNIVERSE_BLOCK) | set(KLUGE_ENTITY_RESOLUTION_ASIA)
                | tanba_blocked_qids())

    def names_excluded(line):
        # QIDs, and the clan surname itself in annotations ("Yorikiyo Tanba").
        if "tanba" in line.lower():
            return True
        return any(tok in line for tok in excluded)

    kept, dropped = [], 0
    for ln in lines:
        # Comments naming an excluded person are dropped too: annotate() writes
        # multi-line description blocks, and popping only the immediate preceding
        # comment left a 500-line Tanba wall after the statements were gone.
        if names_excluded(ln):
            if not ln.lstrip().startswith("#"):
                while kept and kept[-1].lstrip().startswith("#"):
                    kept.pop()
            dropped += 1
            continue
        kept.append(ln)
    if dropped:
        print(f"excluded ids: {dropped} line(s) dropped incl. Tanba "
              f"({len(tanba_blocked_qids())} Tanba QIDs on disk) — never emitted")

    # ---- ⛔ A LABEL SLOT A HUMAN HAS RULED ON IS NEVER RE-ASSERTED ----------------------
    #
    # Ruled 2026-09-15, `queue.md` section *Unintentional edit wars*. See `read_reverted_labels`
    # for the measurement: 43 contested slots, 17 of them our own batch reverting a person.
    #
    # **It is ONE filter on the finished batch rather than a check in each emitter**, because
    # there are eleven places a label line is appended and § *A GUARD IN ONE EMITTER IS NOT A
    # GUARD*. A reverted slot is by definition on an item that already exists, so it always
    # appears as an explicit `Q<id>` line -- a `LAST L<lang>` under a `CREATE` is a brand new
    # item nobody can have reverted yet, and is deliberately untouched.
    # ---- ⛔ THE HAND-RULED `mul` BLOCK ---------------------------------------------------
    # See `MUL_BLOCKED`. Blocks `Lmul`, `Amul` and `Dmul` alike -- the ruling says "labels or
    # aliases", and a description on one of these would be the same claim in a third slot.
    mul_block = mul_blocked_today()
    if mul_block:
        mul_line = re.compile(r"^(Q\d+)\t[LAD]mul\t")
        kept_m, blocked = [], 0
        for ln in kept:
            m = mul_line.match(ln)
            if m and m.group(1) in mul_block:
                while kept_m and kept_m[-1].lstrip().startswith("#"):
                    kept_m.pop()
                blocked += 1
                continue
            kept_m.append(ln)
        if blocked:
            print(f"mul blocked: {blocked} line(s) dropped for "
                  f"{', '.join(sorted(mul_block))}")
        kept = kept_m

    reverted = read_reverted_labels()
    if reverted:
        label_line = re.compile(r"^(Q\d+)	[LAD]([a-z][a-z0-9-]*)	")
        kept2, undone = [], 0
        for ln in kept:
            m = label_line.match(ln)
            if m and (m.group(1), m.group(2)) in reverted:
                while kept2 and kept2[-1].lstrip().startswith("#"):
                    kept2.pop()
                undone += 1
                continue
            kept2.append(ln)
        if undone:
            print(f"reverted labels: {undone} line(s) dropped — a human has already ruled on "
                  f"{len(reverted)} slot(s); we do not re-assert them")
        kept = kept2

    # ---- NEVER emit the same statement twice in one CREATE block ------------------------
    #
    # **What produced it, seen 2026-08-30 in `wikidata-garborg-name-items.txt`:** the name-item
    # emitter writes one line per *bearer*, and a bearer is a Geni profile. Two Geni profiles
    # resolving to the same Wikidata item therefore write the same statement twice --
    # `Q141216607 P5056 LAST` under the `Erikson` block, whose third "bearer" had no name to
    # put in the comment because it was the second profile of the second one.
    #
    # `CLAUDE.md` § *Duplication is a DOUBLE-EDGED SWORD* is not in tension with this. That
    # duplication is deliberate and lives on ITEMS, where it attracts a bot. This is one file
    # saying the same thing twice, which is the unintentional repetition the same section names
    # as the actual failure -- and it is what a reader sees, not what a bot fixes.
    #
    # Scoped to the block, exactly as `tests/test_p2600_batches.py` scopes it: a `LAST` line is
    # only meaningful under the `CREATE` above it, so identical text in two different blocks is
    # two different subjects and must survive.
    seen_in_block, deduped, repeats = set(), [], 0
    for ln in kept:
        stripped = ln.strip()
        if stripped == "CREATE":
            seen_in_block = set()
            deduped.append(ln)
            continue
        if not stripped or stripped.startswith("#"):
            deduped.append(ln)
            continue
        if stripped in seen_in_block:
            while deduped and deduped[-1].lstrip().startswith("#"):
                deduped.pop()
            repeats += 1
            continue
        seen_in_block.add(stripped)
        deduped.append(ln)
    if repeats:
        print(f"repeated statements: {repeats} line(s) dropped")
    kept = deduped

    # ---- `en-us` WHEREVER `mul` AND `en` DIFFER, on everything we create -------------------
    #
    # Asked 2026-09-26 on `Q141550971`, created `Lmul "Mariet NN"` + `Len "Mariet, daughter of
    # NN1"`: American English labels go on items where the `mul` and `en` labels differ. `en-us`
    # falls back to `mul` before `en`, so without its own label a US reader sees the `mul` form
    # and not the English one. Per CREATE block, the `en` value is copied to `en-us` right after
    # its `Len` line, unless the block already sets one.
    with_us, block, added_us = [], [], 0

    def _flush_block():
        nonlocal added_us
        vals = {}
        for ln in block:
            parts = ln.strip().split("\t")
            if len(parts) == 3 and parts[0] == "LAST" and parts[1] in ("Lmul", "Len", "Len-us"):
                vals.setdefault(parts[1], parts[2])
        if "Len" in vals and "Len-us" not in vals and vals["Len"] != vals.get("Lmul"):
            for ln in block:
                with_us.append(ln)
                if ln.strip().split("\t")[:2] == ["LAST", "Len"]:
                    with_us.append(f'LAST\tLen-us\t{vals["Len"]}')
            added_us += 1
        else:
            with_us.extend(block)
        block.clear()

    for ln in kept:
        if ln.strip() == "CREATE":
            _flush_block()
        (block if block or ln.strip() == "CREATE" else with_us).append(ln)
    _flush_block()
    if added_us:
        print(f"en-us: {added_us} creation(s) given an en-us label (en differs from mul)")
    kept = with_us

    # ---- `en` ON OUR EXISTING NN ITEMS THAT HAVE NONE (queue item, 2026-09-25) -------------
    #
    # The creation fix above covers new items; this covers the ones already made. An item of
    # ours whose live `mul` has an `NN` token and which has no live `en` label gets `Len` = its
    # `mul`, so the label + description pair that stops a duplicate exists in `en`. Only items
    # the live-label file lists, so an item it does not know about is never assumed empty.
    _live_langs = collections.defaultdict(dict)
    for (_q, _lang), _lab in live_labels.items():
        _live_langs[_q][_lang] = _lab
    _ours = set(our_items.values()) if isinstance(our_items, dict) else set(our_items)
    from labels import UNNAMED_MARKER as _NN_MARK
    _nn_en = []
    for _q in sorted(_live_langs, key=lambda q: int(q[1:]) if q[1:].isdigit() else 0):
        _l = _live_langs[_q]
        if (_q in _ours and "en" not in _l
                and _NN_MARK in (_l.get("mul") or "").split()):
            _nn_en.append(f'{_q}\tLen\t"{qs(_l["mul"])}"')
    if _nn_en:
        kept.append("# en labels on our existing NN items that have none, so a duplicate is refused")
        kept.extend(_nn_en)
        print(f"NN en labels: {len(_nn_en)} existing item(s) given Len = their mul")

    # ⛔ **LABELS AND ALIASES ONLY IN THESE LANGUAGES. Ruled 2026-09-27:** *"the only actual
    # languages that I consider remotely like we should be including are Japanese, Chinese,
    # Korean, and English."* Everything else waits in `todo.md`: the sixteen transliterated
    # scripts added on 2026-09-26 (transliteration is not the easy thing it was assumed to be),
    # the relationship labels of NN people in Polish, French, German and the rest, and the
    # generation-suffix labels. One gate on the written batch, because a guard in one emitter is
    # not a guard: it drops any `L`/`A` line in another language, on a creation or an existing item.
    # Emma's OWN hand labels (`reports/label-applications.tsv`, source `Emma`) are deliberate
    # values, not generated ones, so they pass whatever their language.
    kept = gate_label_languages(kept)

    # ⛔ **NOTHING NAMES THE OWNER'S ITEM OR GENI PROFILE. Ruled 2026-09-27** (*"extremely
    # dangerous"*): the cycle through the owner's profile put `P40`/`P25` links to `Q140568870` on
    # strangers. `wikidata_lockout.touches_protected`, one definition read here, by
    # `check-batch-locality.py` over every batch file, and by the sender.
    import importlib.util as _ilu
    _spec = _ilu.spec_from_file_location("wikidata_lockout",
                                         str(Path(__file__).resolve().parent / "wikidata_lockout.py"))
    _lockout = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(_lockout)
    _protected = [ln for ln in kept if _lockout.touches_protected(ln)]
    if _protected:
        kept = [ln for ln in kept if not _lockout.touches_protected(ln)]
        print(f"protected: {len(_protected)} line(s) naming the owner's item or a protected Geni "
              f"profile dropped, e.g. {_protected[0].strip()[:80]}")

    # ⛔ **A FEMALE PATRONYMIC ABBREVIATION IS NEVER ACCEPTED IN ANYTHING WE WRITE. Ruled
    # 2026-09-27** (*"one of the worst things that could be done"*). The census expands each
    # person's own name upstream; what still reaches here is a relative's name copied into a
    # phrase (`son of Anna Olsdtr. Atletveit`) or a person the census does not cover. The
    # Scandinavian forms (`dtr`, `dttr`, `datr`, `dtt`, `dat`, `dotr`, `dott`, `dter`) are expanded with the ruled default,
    # `-dotter` (`-datter` only where the family shows it, which the census decides upstream).
    # Dutch `-dr` is left alone: its long form is `dochter`. An expanded label also gets the
    # other long form as an `Amul`, as ruled.
    _abbrev = re.compile(r"\b(\w+?s)(dtr|dttr|datr|dtt|dat|dotr|dott|dter)\.?(?=[\s,\"]|$)", re.I)
    _expanded, _gated = 0, []
    for ln in kept:
        parts = ln.split("\t")
        if (len(parts) >= 3 and re.fullmatch(r"[LAD][a-z-]+", parts[1])
                and _abbrev.search(parts[2])):
            value = _abbrev.sub(lambda m: m.group(1) + "dotter", parts[2])
            _gated.append("\t".join(parts[:2] + [value] + parts[3:]))
            _expanded += 1
            if parts[1].startswith("L"):
                other = _abbrev.sub(lambda m: m.group(1) + "datter", parts[2])
                _gated.append(f"{parts[0]}\tAmul\t{other}")
            continue
        _gated.append(ln)
    if _expanded:
        print(f"abbreviated female patronymics: {_expanded} value(s) expanded to -dotter")
    kept = _gated

    # And the same `Amul` when the CENSUS expanded the name upstream, at creation: the person's
    # Geni name had `Pedersdtr.`, the label now reads `Pedersdatter`, and the other long form
    # goes on as an alias (ruled 2026-09-27). The block's `P2600` names the person.
    _census = collections.defaultdict(set)
    _cpath = ROOT / "reports" / "abbreviated-patronymics.csv"
    if _cpath.exists():
        with open(_cpath, encoding="utf-8", newline="") as _fh:
            for _r in csv.DictReader(_fh):
                if _r.get("expansion"):
                    _census[_r["geni_id"]].add(_r["expansion"])
    if _census:
        _with_alias, _block, _added = [], [], 0

        def _flush():
            nonlocal _added
            geni = next((l.split("\t")[2].strip('"') for l in _block
                         if l.startswith("LAST\tP2600\t")), "")
            mul = next((l.split("\t")[2] for l in _block if l.startswith("LAST\tLmul\t")), "")
            aliases = {l.split("\t")[2] for l in _block if l.startswith("LAST\tAmul\t")}
            _with_alias.extend(_block)
            for exp in sorted(_census.get(geni, ())):
                if exp in mul:
                    swap = (exp[:-6] + "datter") if exp.endswith("dotter") else (
                        exp[:-6] + "dotter" if exp.endswith("datter") else "")
                    other = mul.replace(exp, swap) if swap else ""
                    if other and other not in aliases:
                        _with_alias.append(f"LAST\tAmul\t{other}")
                        aliases.add(other)
                        _added += 1
            _block.clear()

        for ln in kept:
            if ln.strip() == "CREATE":
                _flush()
            (_block if _block or ln.strip() == "CREATE" else _with_alias).append(ln)
        _flush()
        if _added:
            print(f"abbreviated female patronymics: {_added} creation(s) given the other long form as an Amul")
        kept = _with_alias

    # ⛔ **A DESCRIPTION MAY NOT EQUAL THE LABEL.** Wikibase refuses the whole creation:
    # *"Label and description for language code en can not have the same value."* Edit run
    # `36285263118` (2026-09-26) stopped on five of these in a row after 159 edits. A person with no
    # name is LABELLED by the relationship phrase ("father of X") and the description ladder falls
    # back to the same phrase. Where the two meet, the description drops to the last rung, the
    # Geni id, which is unique by construction.
    same, out = 0, []
    starts = [n for n, ln in enumerate(kept) if ln.strip() == "CREATE"] + [len(kept)]
    out.extend(kept[:starts[0]])
    for a, b in zip(starts, starts[1:]):
        blk = kept[a:b]
        en = next((l.split("\t", 2)[2] for l in blk if l.startswith("LAST\tLen\t")), None)
        geni = next((l.split("\t")[2].strip('"') for l in blk if l.startswith("LAST\tP2600\t")), "")
        if en is not None and geni:
            for n, l in enumerate(blk):
                if l.startswith("LAST\tDen\t") and l.split("\t", 2)[2] == en:
                    blk[n] = f'LAST\tDen\t"Geni {geni}"'
                    same += 1
        out.extend(blk)
    if same:
        print(f"description equal to the label: {same} creation(s) given the Geni id instead")
    kept = out

    # ---- THE HOLD: nothing we emit may edit an item that editor has touched -------------
    #
    # `held_items()` carries the reasoning. It is applied here, at the last thing that touches
    # the file, for the same reason the exclusion above is: whatever the rest of the algorithm
    # decided, this holds it. It is SUBJECT-only -- a line edits the item in its first field.
    #
    # A `CREATE` mints a new item and so can never be held; the `LAST` lines that follow it
    # address that new item, so they are not held either.
    held = held_items()
    if held:
        kept2, held_dropped = [], 0
        for ln in kept:
            stripped = ln.strip()
            if stripped == "CREATE":
                kept2.append(ln)
                continue
            subject = stripped.split("\t")[0].lstrip("-")
            if subject == "LAST":
                kept2.append(ln)
                continue
            if subject in held:
                while kept2 and kept2[-1].lstrip().startswith("#"):
                    kept2.pop()
                held_dropped += 1
                continue
            kept2.append(ln)
        if held_dropped:
            print(f"OBender12 hold: {held_dropped} statement line(s) dropped across "
                  f"{len(held):,} held items — expires {OBENDER_HOLD_EXPIRES}")
        kept = kept2

    # ---- NEVER give an item a SECOND father or mother -------------------------------
    #
    # **The rule, 2026-08-29, and it is narrower than "no duplicates".** It is not a rule
    # against creating duplicates: it is that the father property must not be added to
    # something that already has a father linked, nor the mother property to something that
    # already has a mother, because a duplicated `P22` or `P25` gets flagged -- that is what
    # the constraint is for, and the flagging causes problems.
    #
    # So the thing to stop is the STATEMENT, not the person. `P22` and `P25` carry a
    # single-value constraint on Wikidata; a second one is what trips it, and a tripped
    # constraint is what gets our work noticed.
    #
    # **No exception is built for two fathers.** It was raised and dismissed in the same
    # breath: whatever exception may exist for same-sex parents, this is not it. Adding an
    # exception nobody asked for is the over-engineering this repo
    # keeps having to undo.
    #
    # This sits beside the creation guard rather than replacing it. The guard holds the
    # PERSON before they are minted; this holds the LINE whatever produced it, including the
    # ledger-wide additions pass, which the guard never sees.
    # NB: iterate the PREVIOUS result under its own name. Rebinding `kept` before the loop
    # empties the very list being iterated, which silently drops the whole file.
    survivors, second_parent = [], []
    for ln in kept:
        m = re.match(r"^(Q\d+)	(P22|P25)	(\S+)", ln)
        if m:
            subject, prop, value = m.groups()
            held = (wd_fathers if prop == "P22" else wd_mothers).get(subject, set())
            if held and value not in held:
                while survivors and survivors[-1].lstrip().startswith("#"):
                    survivors.pop()
                second_parent.append((subject, prop, value, sorted(held)))
                continue
        survivors.append(ln)
    kept = survivors
    # **The drops are RECORDED, not just logged.** A `P22`/`P25` suppressed here leaves its
    # `P40` partner one-way, which is deliberate -- `P40` is multi-valued and states the same
    # fact from the side that permits it -- but it looks identical to the one-way links that
    # took weeks to repair by hand. `test_every_link_to_an_existing_item_is_emitted_in_BOTH
    # _directions` exempts exactly the pairs in this file and nothing else, so the exemption
    # cannot quietly widen into "one-way links are fine".
    drops = ROOT / "reports" / "single-value-drops.tsv"
    with open(drops, "w", encoding="utf-8", newline="") as f:
        f.write("subject\tproperty\tdropped_value\talready_holds\n")
        for subject, prop, value, held in second_parent:
            f.write(f"{subject}\t{prop}\t{value}\t{';'.join(held)}\n")
    if second_parent:
        print(f"single-value guard: {len(second_parent)} P22/P25 line(s) dropped -- the item "
              f"already has one, and a second trips the constraint")
        for subject, prop, value, held in second_parent[:6]:
            print(f"   {subject} {prop} -> {value}; already has {';'.join(held)}")
        print(f"   recorded in {drops.relative_to(ROOT)}")
    lines = kept

    # The CJK clan labels, same mechanism. See `CJK_CLAN_BLOCK`. **Removed on 2026-08-29 and
    # put straight back** -- an instruction to remove "that particular section" was read as this
    # block when it meant the spine `P2600` one, and the clan block had to be restored.
    # **The clan block is GATED until October.** Ruled 2026-08-29: the clan-name application is
    # blocked for one month, and once the October gate passes the QuickStatements generate with
    # these clan names in them.
    #
    # The reason is doubt about the labels themselves, not their volume: if the clan material is
    # wrong, it looks very bad. So this suppresses
    # the whole block rather than trimming it, and the date is the same 2026-10-01 the universe
    # kluge expires on.
    #
    # It appeared in every batch because it is hard-coded and appended unconditionally, NOT
    # because everyone else's `ja`/`zh` was finished -- on the day it was raised, 19 people in the
    # carry-forward still had no transliteration at all.
    clan_block = CJK_CLAN_BLOCK if datetime.date.today() >= CLAN_BLOCK_GATE else ""
    if not clan_block:
        print(f"CJK clan labels suppressed until {CLAN_BLOCK_GATE} (ruled 2026-08-29)")
    # **A hand application is an ORDINARY label edit and queues like every other one.** Ruled
    # 2026-09-08: it is like a regular label application but a stronger level of it, not taking
    # priority and going out like anything else. The first version put its QIDs in
    # `_cap_label_edits(priority=…)` so they jumped the queue; that is not what stronger means.
    #
    # **Stronger means it WINS ITS SLOT**, which is `_without_hand_covered` below: the derived
    # edit for a slot set by hand is dropped, so the hand value is the one that lands. When it
    # goes out is the cap's business, the same as anything else.
    hand = _hand_label_applications(live_labels)
    hand_qids = {ln.split("\t", 1)[0] for ln in hand if ln.startswith("Q")}
    if hand_qids:
        print(f"hand label applications: {len(hand) // 2} edit(s) over {len(hand_qids)} item(s), "
              f"queued like any other label edit")
    # **The piped fixes go FIRST, so a derived correction after them WINS the slot.** Both sit
    # in the same `corrections` list at rank 0, so `_cap_label_edits` breaks the tie on position
    # and a label REPLACES — the last one written lands. Where the two disagree about one item's
    # `Lmul` the derived one is the stronger claim: it is a fact about the person from our own
    # tree — § *The MARRIED name is the real name* — while the pipe fix only knows how to read
    # one broken string. 11 of the 201 resolved rows carry a Geni id at all, so the overlap is
    # small; the ordering is what decides it when it happens.
    # ⛔ **NO DESCRIPTION BACKFILL ON EXISTING ITEMS.** Ruled 2026-09-26: descriptions are mainly
    # a matter for new items, and backfilling existing ones is not desired. `_description_backfill`
    # wrote an `en` description onto every editable item of ours that had none; on 26 September
    # batch `temporary_batch_1790391174856` put raw source text onto a run of them ("jfr g og æ
    # bok 2 s 422", "Grannes bruk 7. Sola s95 nr 4"), from Geni place fields. It is deleted.
    # A composed label takes an empty slot ahead of the transliteration (Emma, 2026-10-03, ja/zh/ko
    # switched on): the transliterated line for the same slot is dropped rather than sent first.
    _composed = _composed_en_labels(editable_items, live_labels)
    _composed_slots = {tuple(ln.split("	")[:2]) for ln in _composed}
    derived_labels = (
        _description_overwrites()
        + _piped_label_fixes(live_labels)
        + _label_corrections(editable_items, labels, table, state, fields, generation,
                             live_labels)
        + _cjk_follows_mul(table)
        + [ln for ln in _missing_cjk_labels(editable_items, labels, table, live_labels)
           if tuple(ln.split("	")[:2]) not in _composed_slots]
        + _composed
        + _unnamed_take_familysearch_names(live_labels, table))
    # ⛔ **LOCALITY, ON EVERY DERIVED LABEL EDIT. THIS IS THE ALARM.**
    #
    # Ruled 2026-09-18, after nine `ja` labels were set on `Q135525010`, `Q135579354` and seven
    # more -- items this very run's log prints as `entry point PENDING ... switches on
    # 2027-01-01`, which is to say OUTSIDE THE UNIVERSE. They were reverted by hand, one at a
    # time. *"The point is the fact that you are just deciding one day to remove the locality
    # restriction."*
    #
    # The label emitters walk `our_items` -- the whole ledger -- and never asked where an item
    # sits. `CLAUDE.md` § *AN EDIT GOES ON AN ITEM IN THE UNIVERSE, OR ONE STEP BEYOND IT. ALL
    # EDITS, NO EXCEPTIONS* covers labels exactly as it covers statements; nothing about a label
    # makes it a smaller act on somebody else's item.
    #
    # Applied here, over the whole `derived_labels` list, rather than inside one emitter --
    # § *A GUARD IN ONE EMITTER IS NOT A GUARD*, which is the mistake that produced this: the
    # sender had a locality gate, the composer had one for statements, and the label path had
    # neither.
    # ⛔ **AN ITEM WITH A KANJI LABEL TAKES NO LABEL EDIT AT ALL. NONE. ANY LANGUAGE.**
    #
    # Ruled 2026-09-18: *"literally anything that has a japanese kanji label should just be
    # fucking ignored ... no label edits on that thing at all since it uses a totally different
    # algorithm"*.
    #
    # This is wider than the CJK columns and wider than locality. A person whose Japanese label
    # is written in kanji is modelled by a different set of rules from the Latin-name pipeline --
    # `name modelling.txt` and § *A title inside a label takes the NATIVE form in CJK, never a
    # transliteration* -- so our `mul`, `en`, `ja`, `zh`, `ko` and aliases are all derived the
    # wrong way for them. Emitting any of them is a guess dressed as a correction.
    #
    # What this prevents is what happened: nine katakana transliterations of a LATIN reading
    # written over real kanji on 2026-09-18, reverted by hand one at a time.
    #
    # ⛔ **THE HAN RANGE IS WRITTEN AS ASCII ESCAPES.** `CLAUDE.md` is explicit and the cost is
    # recorded: the literal form ate the Hangul block and lost 5,338 Korean people. Ranges are
    # CJK Unified Ideographs, Extension A, and Compatibility Ideographs.
    # ⛔ **A REGNAL NUMERAL IS NOT A SINOSPHERE NAME.** `世` is a kanji, and it is how an
    # ordinal is written after a digit: `アダルベルト2世` is Adalbert II in katakana, and
    # `ラスムス・ハンソン・リサ2世` is Rasmus Hansson Risa II. Testing for a Han character
    # without stripping the ordinal first classifies a European name as Sinosphere and freezes
    # every label edit on exactly the people this pipeline is for. Caught by
    # tests/test_batch_locality.py on 2026-09-18, on Q347480 and Q141494567.
    # `CLAUDE.md` § *A generation suffix goes LAST; a regnal ordinal stays put.*
    _ORDINAL = re.compile("[0-9]+\u4e16")
    # ⛔ A REGNAL NUMERAL IS NOT A SINOSPHERE NAME. The generation kanji after a digit is how
    # an ordinal is written -- Adalbert II and Rasmus Hansson Risa II are katakana names ending
    # in it. Testing for a Han character without stripping the ordinal first classifies a
    # European name as Sinosphere and freezes every label edit on exactly the people this
    # pipeline is for. Caught by tests/test_batch_locality.py on Q347480 and Q141494567.
    _ORDINAL = re.compile("[0-9]+\u4e16")
    _HAN = re.compile("[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")
    _is_kanji = lambda v: bool(_HAN.search(_ORDINAL.sub("", v or "")))
    _kanji_items = {q for (q, lang), v in (live_labels or {}).items()
                    if lang == "ja" and _is_kanji(v)}
    # ⛔ Then the NN items we made come back out (Emma, 2026-09-30): their `ja` label is ours, a
    # katakana name with a kinship word in kanji, and is no Sinosphere signal. Checked AFTER the
    # kanji test, as she put it.
    _nn = re.compile(r"(^|\s)NN(\s|$)")
    _kanji_items = {q for q in _kanji_items
                    if not any(_nn.search((live_labels or {}).get((q, lang)) or "")
                               for lang in ("mul", "en"))}
    if _kanji_items:
        print(f"label edits: {len(_kanji_items)} item(s) hold a KANJI ja label and are excluded "
              f"from every label edit, any language")

    _local = set(our_wikidata_subgraph) | set(one_step_qids)
    _nonlocal = []
    _kanji_skipped = []
    _kept = []
    for _ln in derived_labels:
        _m = re.match(r"^(Q\d+)	", _ln)
        if _m and _m.group(1) in _kanji_items:
            _kanji_skipped.append(_m.group(1))
        elif _m and _m.group(1) not in _local:
            _nonlocal.append(_m.group(1))
        else:
            _kept.append(_ln)
    if _nonlocal:
        _names = sorted(set(_nonlocal))
        print(f"label edits REFUSED as non-local: {len(_nonlocal)} on {len(_names)} item(s) "
              f"neither in the universe nor one step beyond it: "
              + ", ".join(_names[:6]) + (" ..." if len(_names) > 6 else ""))
    if _kanji_skipped:
        _kn = sorted(set(_kanji_skipped))
        print(f"label edits REFUSED, item holds a kanji label: {len(_kanji_skipped)} on "
              f"{len(_kn)} item(s): " + ", ".join(_kn[:6]) + (" ..." if len(_kn) > 6 else ""))
    derived_labels = _kept
    covered = _hand_covered_slots(hand)
    trimmed = _without_hand_covered(derived_labels, covered)
    if covered and len(trimmed) != len(derived_labels):
        print(f"hand label applications: dropped derived edits for {len(covered)} slot(s) set "
              f"by hand -- a label REPLACES, so the last one written would have won")
    lines = _cap_label_edits(
        lines, clan_block, hand + trimmed,
        priority=_cjk_priority_qids(our_items))
    # ⛔ **FORCED LABELS: RE-SENT EVERY RUN UNTIL WIKIDATA HOLDS THEM.** Ruled 2026-09-24, for the
    # five labels the deleted birth-name ground made worse: *"treat all of them as though they
    # have already been done and ... always attempt to force through"*. After the cap and outside
    # its `done` ledger on purpose -- that ledger is what sends an edit once and never again.
    # A row stops only when the live label equals it.
    lines = _forced_labels(live_labels) + lines

    # ⛔ **THE LAST GATE: LOCALITY OVER THE WHOLE BATCH, NOT ONE EMITTER.**
    #
    # Ruled 2026-09-18. Nine non-local `ja` labels reached Wikidata and were reverted by hand;
    # the fix put a locality filter on `derived_labels`, and the very next compose still carried
    # `P22`, `P40` and `P2600` lines on the same out-of-universe items. **Labels were never the
    # scope.** `CLAUDE.md` § *AN EDIT GOES ON AN ITEM IN THE UNIVERSE, OR ONE STEP BEYOND IT.
    # ALL EDITS, NO EXCEPTIONS* means the batch, not a path through it.
    #
    # The cause was a widened population: `ledger()` was changed to return all three
    # identification ledgers, which put 442 Jan-1 entry points -- deliberately inactive until
    # 2027-01-01 and outside the universe -- into `our_items`, the set every emitter walks. One
    # refactor, and every emitter silently acquired 442 new targets.
    #
    # So this sits where the file is written, after every emitter has had its say, and drops any
    # line whose SUBJECT is an existing item outside the universe and its ring. `CREATE` blocks
    # and their `LAST` lines are untouched: a creation has no QID yet and `compose` already picks
    # them from inside the universe.
    # The name items universe people bear are editable too (ruled 2026-09-24), here as at the final
    # gate below: a hand label row on one (`Q47246294` Eiane's CJK, 2026-10-02) was dropped here.
    _universe_file = ROOT / "out" / "wikidata" / "edit-universe.json"
    _bearable = (set({_k: [_x.removeprefix("wd:") for _x in _v] if isinstance(_v, list) else _v for _k, _v in (json.loads(_universe_file.read_text(encoding="utf-8"))).items()}.get("name_items") or ())  # edit-universe.json stores wd:Qn (2026-11-29)
                 if _universe_file.exists() else set())
    lines = refuse_non_local(lines, editable | _bearable)

    out = ROOT / "reports" / "wikidata-garborg-day.txt"
    # **ONE file, names first**, ruled 2026-08-30: one file rather than two, names first and
    # then everything else, in place of `wikidata-garborg-day.txt` plus
    # `wikidata-garborg-name-items.txt` and a run order to remember.
    #
    # The two files are the same shape they always were; what changes is that the name items are
    # regenerated in this run and land at the TOP of the day file, so there is no order left to
    # remember and no way to run half of it. `CLAUDE.md` § *Code that is WRITTEN but never
    # CALLED* is the reason this matters more than tidiness: the diagnosis of why no name
    # item was ever created is that name creations were segregated into a separate
    # QuickStatements generation pipeline that was never run.
    #
    # The name items go first because a person's `P735` may point at one. That only works for
    # items that ALREADY exist -- `LAST` names the most recent creation and nothing else, so a
    # person created here cannot reference a name item created here. The ordering is therefore
    # correct rather than load-bearing, and the day after, the link lands.
    name_file = ROOT / "reports" / "wikidata-garborg-name-items.txt"
    # **The hand identifications go FIRST, before the name items.** Specified 2026-09-01: the
    # pipeline generates the Geni-id QuickStatements for the individuals at the beginning of
    # each generation. A `P2600` on an existing item needs nothing created, so
    # it can lead; and putting it first means the ledger is truest at the moment the rest runs.
    # **Two blocks lead the file and they are kept SEPARATE**, because they were not and one
    # silently ate the other -- see the note at the name-items block below.
    ident_block = []
    # Every QID this run emits anything for -- so its Geni id leads the file.
    _touched = {ln.split("	", 1)[0] for ln in lines
                if ln[:1] == "Q" and "	" in ln}
    man_lines, man_total, man_held, man_refused = manual_p2600_lines(
        _touched, subgraph=our_wikidata_subgraph, ring=one_step_qids)
    if man_refused:
        print(f"hand identifications: {man_refused} REFUSED -- neither in the universe nor one "
              f"step beyond it, and an edit there is not ours to make")
    if man_lines:
        ident_block = ["# " + "=" * 72,
                       "# HAND IDENTIFICATIONS -- P2600 on items that do not carry it yet.",
                       "# These lead the file: the Geni id is the FIRST edit on any individual,",
                       "# and a name item is not an exception to that.",
                       f"# {man_total} in the three identification ledgers, {man_held} already "
                       f"on Wikidata, {MANUAL_P2600_PER_RUN} a run beyond the ones this run "
                       f"touches.",
                       "# " + "=" * 72] + man_lines + [""]
    print(f"manual identifications: {man_total} in the file, {man_held} already held, "
          f"{len([l for l in man_lines if not l.startswith('#')])} emitted")
    # **Its output is PRINTED, not swallowed.** This ran with `capture_output=True`, so the
    # four-stage duplicate lookup reported its decisions -- how many tokens were linked rather
    # than created, which were rescued live, which were held -- into a buffer that was thrown
    # away. When `Låge-Håland` was proposed for a second time on 2026-09-05 the log that would
    # have said why did not exist. A generator whose reasoning is invisible cannot be debugged
    # from a run, only from a re-run on a different machine.
    #
    # And a FAILURE is loud. It printed one WARNING and fell back to the file on disk, so a
    # crashed generator produced a batch built on a stale name-items file that looked exactly
    # like a fresh one -- the same shape as § *the derived tables WERE a PHOTOGRAPH*.
    # Local/Actions pipe-deadlock fix: capture_output=True fills the OS pipe when
    # name-items prints a lot while parent waits; redirect to a log file instead.
    _name_items_log = ROOT / "reports" / "name-items-compose.log"
    with open(_name_items_log, "w", encoding="utf-8", errors="replace") as _nf:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build-garborg-name-items.py")],
                           cwd=str(ROOT), stdout=_nf, stderr=subprocess.STDOUT,
                           text=True, encoding="utf-8", errors="replace")
    _name_out = _name_items_log.read_text(encoding="utf-8", errors="replace")
    for line in _name_out.splitlines():
        print(f"    [name-items] {line}")
    if r.returncode != 0:
        sys.exit("the name-items generator failed, so the batch would be built on whatever "
                 "reports/wikidata-garborg-name-items.txt happens to hold -- a stale file "
                 "looks identical to a fresh one:\n" + _name_out[-800:])
    # **This block used to ASSIGN `head`, and that discarded every `P2600` above it.** Reported
    # 2026-09-04: name objects were being linked onto people carrying no Geni id, which is
    # categorically not allowed -- the Geni id must be the first edit on any individual, and a
    # name object is no exception, since the name data comes from Geni in the first place.
    #
    # The cause was one character. `manual_p2600_lines` ran, found the ids,
    # `head += …` collected them, `print` reported them as emitted -- and then `head = [ … ]`
    # here replaced the list. **Measured on the batch of 2026-09-04: 161 existing items received
    # `P735`/`P734`/`P5056`, and a live `wbgetentities` says 161 of 161 carry no `P2600`.** Every
    # one is in `reports/manual-identifications.csv`, so the line that would have fixed it was
    # generated on every run and thrown away on every run.
    #
    # That is `CLAUDE.md` § *Code that is WRITTEN but never CALLED is not done* in its worst
    # form: the code ran, and only its output was dropped, so the log said the opposite of what
    # the file held.
    name_block = []
    if name_file.exists():
        body = name_file.read_text(encoding="utf-8").strip()
        if body:
            name_block = ["# " + "=" * 72,
                          "# NAME ITEMS. One file, per the 2026-08-30 rule -- there is no",
                          "# longer a second batch to remember to run. They follow the Geni ids",
                          "# above, per the 2026-09-04 correction.",
                          "# " + "=" * 72,
                          body, "",
                          "# " + "=" * 72,
                          "# THE DAY'S PEOPLE",
                          "# " + "=" * 72, ""]
            print(f"prepended {sum(1 for l in body.splitlines() if l.strip() and not l.startswith('#'))}"
                  f" name-item lines")
    head = ident_block + name_block
    # ⛔ **THE GATE RUNS ON WHAT IS WRITTEN, INCLUDING THE HEAD.** Filtering `lines` alone left 11
    # non-local `Qperson P734 LAST` bearer links in the name-items block, which is prepended here
    # as `head` and never passed through the gate -- the same mistake as filtering `derived_labels`
    # alone and leaving `P22`/`P40`/`P2600` behind. Gate the assembled file, once, at the only
    # place that can see all of it.
    # The name items universe people bear are editable too; `build-garborg-name-items.py`
    # generated its edits against that set and recorded it in the universe file.
    _names = set({_k: [_x.removeprefix("wd:") for _x in _v] if isinstance(_v, list) else _v for _k, _v in (json.loads((ROOT / "out" / "wikidata" / "edit-universe.json")
                            .read_text(encoding="utf-8"))).items()}.get("name_items") or ())  # edit-universe.json stores wd:Qn (2026-11-29)
    _final_lines = refuse_non_local(head + lines, editable | _names)
    # ⛔ **AND NO TWO CREATIONS MAY CARRY THE SAME LABEL AND DESCRIPTION.** Ruled 2026-09-21,
    # with the duplicates still coming: *"we're making too many duplicates and it's
    # bothersome"*. Wikibase refuses a creation only on the pair TOGETHER, so two people with
    # the same name and the same dates -- the commonest shape there is in a Scandinavian
    # corpus -- are a duplicate we mint ourselves and then merge by hand. The second one, and
    # anyone the corpus-wide audit lists as colliding, takes its Geni id AS the description,
    # which is unique by construction (ruled 2026-09-23: the id alone, not appended).
    #
    # Gated on the ASSEMBLED file for the same reason `refuse_non_local` is, one line above:
    # the composer cannot see what the growth passes append, and a guard the composer alone
    # applies is one appended section away from being no guard.
    _collided = descriptions.deduplicate(
        _final_lines, "P2600",
        descriptions.corpus_collisions(ROOT / descriptions.COLLISIONS))
    if _collided:
        print(f"{_collided} descriptions collided and took their Geni id")
    # ⛔ **AND NO CREATION SURVIVES THE GATE WITH NOTHING POINTING AT IT.** Ruled 2026-09-21 on
    # three live isolates: *"three isolated individuals were created."* `compose` has refused an
    # unrelated creation since 2026-08-29, but it runs before the growth passes append and
    # before `refuse_non_local` strips — and stripping the one reciprocal a creation carried is
    # exactly how `Q141529844`, `Q141529845` and `Q141529847` were minted with no links at all.
    # A guard that runs before the last thing to edit the file is not the last guard.
    # The already-holds drop AGAIN, over the assembled file — see `drop_held_restatements`.
    # The head is prepended above and is otherwise never filtered.
    if live_values:
        _final_lines, _held = drop_held_restatements(_final_lines, live_values)
        if _held:
            print(f"{_held} bare restatement(s) dropped from the assembled batch, head included")
    _final_lines = add_fs_id_statements(_final_lines, our_items, live_values or set())
    _live_entities = {}
    for _shard in sorted((ROOT / "reports").glob("garborg-live-items-*.json")):
        _live_entities.update(json.loads(_shard.read_text(encoding="utf-8")))
    _universe_file = ROOT / "out" / "wikidata" / "edit-universe.json"
    _editable = None
    if _universe_file.exists():
        _u = {_k: [_x.removeprefix("wd:") for _x in _v] if isinstance(_v, list) else _v for _k, _v in (json.loads(_universe_file.read_text(encoding="utf-8"))).items()}  # edit-universe.json stores wd:Qn (2026-11-29)
        _editable = set(_u.get("universe", [])) | set(_u.get("one_step", []))
    _final_lines = qualify_non_birth_parents(_final_lines, our_items, _live_entities, _editable)
    _final_lines = gate_label_languages(_final_lines)
    _final_lines = update_applied_facts(_final_lines, live_labels, live_values,
                                        datetime.date.today().isoformat())
    _final_lines, _orphans = qs_v1.drop_orphaned_creations(_final_lines)
    if _orphans:
        print(f"{len(_orphans)} creation(s) dropped: the gate stripped the only relationship "
              f"they had, e.g. {_orphans[:4]}")
    out.write_text(NEWLINE.join(_final_lines) + NEWLINE, encoding="utf-8", newline=NEWLINE)
    record_emitted_labels(_final_lines)
    write_creation_candidates(locals().get("_candidates", set()), locals().get("_ring", {}),
                              compose_why if isinstance(compose_why, dict) else {}, carried)
    print(f"wrote {out.relative_to(ROOT)}: {created} creations, {len(seen)} links")

    cf = ROOT / "reports" / "garborg-carry-forward.tsv"
    with open(cf, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["geni_id", "label", "why"])
        w.writerows(carried)
    print(f"wrote {cf.relative_to(ROOT)}: {len(carried)} carried to a later day")

    # **Flush what the funnel rendered on the fly.** A token minted inside `label_in` must
    # reach the shared table, or the next run re-derives it and a hand correction to it is
    # silently overwritten by the rule. Appended once, at the end, because writing per-token
    # would interleave into a file other scripts read while they read it.
    if MINTED_TOKENS:
        tpath = ROOT / "reports" / "garborg-name-transliterations.tsv"
        known = set()
        if tpath.exists():
            with open(tpath, encoding="utf-8") as fh:
                known = {r["token"] for r in csv.DictReader(fh, delimiter="\t")}
        fresh = {t: v for t, v in MINTED_TOKENS.items() if t not in known}
        if fresh:
            # **Read, merge, sort, replace -- never append.** Appending broke the file's
            # ordering, which `CLAUDE.md` § *SORTING MUST BE DETERMINISTIC* is about, and it did
            # worse than that on 2026-09-04: the loader keeps the LAST row for a token, so five
            # rule-minted rows sitting past the end silently overrode the readings just
            # chosen by hand. `d.y.` went back to `ドイ` and `Jr.` to `イル` after both had been fixed,
            # and the fix looked applied because the table's early rows said so.
            #
            # The `t not in known` guard was already there and is not enough on its own: a token
            # deleted from the table and re-minted in the same session is legitimately "not
            # known", and that is exactly how these five arrived. Rewriting the whole file with
            # one row per token makes a duplicate impossible rather than unlikely.
            rows = []
            if tpath.exists():
                with open(tpath, encoding="utf-8", newline="") as fh:
                    reader = csv.DictReader(fh, delimiter="\t")
                    fieldnames = reader.fieldnames
                    rows = list(reader)
            else:
                fieldnames = ["token", "ja", "zh", "ko", "note"]
            by_token = {r["token"]: r for r in rows}
            for t, (ja, zh, ko) in fresh.items():
                by_token[t] = {"token": t, "ja": ja, "zh": zh, "ko": ko,
                               "note": "by rule, minted during the run"}
            from translit_no import table_sort_key
            ordered = sorted(by_token.values(), key=table_sort_key)
            tmp = tpath.with_suffix(".tsv.tmp")
            with open(tmp, "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=fieldnames, delimiter="\t",
                                   lineterminator="\n")
                w.writeheader()
                w.writerows(ordered)
            os.replace(tmp, tpath)
        print(f"funnel: {len(MINTED_TOKENS)} tokens rendered on the fly, "
              f"{len(fresh)} new to the table")
    for g, label, why in carried[:10]:
        print(f"  {g}  {label[:40]:<40} {why}")


if __name__ == "__main__":
    main()
