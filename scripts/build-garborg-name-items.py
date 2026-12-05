"""The name items the Garborg batches need and Wikidata does not have.

    python scripts/build-garborg-name-items.py

Ruled 2026-08-24: the names are to be modelled properly, which they were not. `P735` given name, `P734` family name and `P5056` patronym all point at
**items**, and a link cannot be written before the item exists.

**A patronymic is its own item even when the spelling already exists.**
`CLAUDE.md` § *One name item per USAGE*: `Eivindsen` has a Wikidata item as a given
name, and the patronymic `Eivindsen` is a different object. The hand-made `Q141152710`
*Aadnesson* was the pattern — labels and `P31` → `Q110874` *patronymic* and nothing else.

⛔ **THAT MINIMALISM IS OVER, AND `Q69821896` *Björnsson* IS THE SHAPE NOW.** Ruled 2026-09-17,
shown the item directly: *"the ontology of that item is what we are striving towards"*. It
carries, beyond the label and the description:

    P31   Q110874      patronymic
    P31   Q130444148   masculine patronymic      <- Q130444179 feminine patronymic is the pair
    P31   Q10673705    son name                  <- Q10476255 daughter name is the pair
    P1705 mul:"Björnsson"                        native label
    P282  Q8229        Latin script              writing system
    P407  Q294, Q9027  Icelandic, Swedish        language of work or name

The old text said `P1705`, `P282` and `P407` were measured on most existing patronymic items and
*"they are not added here"* — the measurement was right and the conclusion was backwards. It read
a near-universal convention as decoration and copied a hand-made minimum instead.
`docs/rules/names.md` carries the counts: `P1705` 513, `P282` 579, `P407` 370, of 633.

⛔ **`P407` IS THE ONE NOT EMITTED, AND IT IS NOT AN OVERSIGHT.** Which languages a name belongs
to is not a fact about the string — `Björnsson` is Icelandic AND Swedish — and nothing here knows
it. A guessed language is a false claim on a name item, so it is left absent rather than invented;
§ *no guessing on the representations*. Everything above it is derived from the token itself.

⛔ **AND THE GENDERED CLASSES ARE ASSERTED ONLY WHEN THE ENDING SAYS SO.** `_suffix_sex` answers
`M` for everything that is not a `-datter`, which is a fallback and not a reading: it would put
*masculine patronymic* on `Nemanjić`. These classes match an explicit ending or are omitted.

**`P144` *based on* is the one thing that is NOT decoration, and it goes in**, ruled 2026-09-05:
add the source names to the patronymic items this file makes. It is the derivation — the
given names the fathers who attest the token actually carry — and the resolution algorithm
is gated on it (`scripts/build-patronymic-items.py`): *"the patronymic resolves to a patronymic
NAME ITEM / that item records the given names it derives from (its own P144 based on,
MULTI-VALUED) / the parent carries a given name OBJECT / parent's P735 item among the P144
values? -> emit P5056"*. Without it every item this file mints fails that identity test forever,
which is what *"it requires well developed patronymic objects we currently lack"* means.

The targets come from `reports/patronymic-items-to-create.tsv`, which resolves them ONCE against
the fathers our own tree names — the single string comparison the design allows — and leaves an
ambiguous or unattested given name out rather than guessing. **Multi-valued, by ruling:** every
given-name item the attesting fathers carry is emitted, because keeping only the commonest would
make the `Olsdatter`s whose father was `Ola` fail the identity test and get no `P5056` at all.

**Ambiguous tokens are never created.** Where `reports/name-item-plan.csv` says a
token already resolves to several items — `Marie`, `Olga`, `Anton` — creating one more
is the `Maria` failure that would have made a tenth. They are listed for a hand decision instead.

**It no longer runs first and on its own, because the limit it was built around is not
real.** This file said *"QuickStatements V1 cannot point at an item a `CREATE` in the same
batch has just minted"*, and that is the same false generalisation `CLAUDE.md` records for
relationship links: `LAST` **is** how you point at what was just created. What cannot be done
is having two items created in one run cite *each other*. A name item and a person who already
exists are not two new items.

**Ruled 2026-08-26:** for every missing name, the daily QuickStatements generation makes the
items for existing bearers and links them in the same run — the same shape as people being
linked to their relatives through `QID PID LAST`, inverted from the
creation property setting LAST PID QID."*

So each `CREATE` is followed immediately by the statements that use it:

    CREATE
    LAST    Len     "Mjolhus"          <- the name item
    LAST    P31     Q101352
    Q141152600  P734  LAST  S2600 "…"  <- every EXISTING bearer, in the same run

The bearers are the people in `reports/garborg-qids.tsv` who already hold a QID; a person the
day batch is *creating* still cannot be linked here, because `LAST` would then name the person
rather than the name item. Those wait for the next run, which is the ordinary carry-forward and
not a gate.

Writes `reports/wikidata-garborg-name-items.txt`.
"""
from __future__ import annotations

import collections
import csv
import itertools
import re
import sys
import datetime
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wikidata_lockout import _extended_latin  # noqa: E402
csv.field_size_limit(1 << 30)
sys.stdout.reconfigure(encoding="utf-8")

from namemodel import (  # noqa: E402
    qualifier_value,
    PATRONYMIC_CLASS, PATRONYMIC_PARTS, classify_fields, load_plan, patronymic_culture,
    statements_for, store_name_item)
from live_name_items import (LookupUnavailable,                   # noqa: E402
                              existing_item as live_existing_item,
                              _get as api_get)
from qscomment import annotate  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

#: `CLAUDE.md` § Wikidata properties and items.
INSTANCE_OF = "P31"
FAMILY_NAME_CLASS = "Q101352"     # family name
#: `Q1076664` *matronymic* -- "personal name component based on ones mother's given name".
#: The id was supplied by hand on 2026-09-07, answering the one thing this container could not
#: look up; `Q110874` *patronymic* is its sibling and is not it.
MATRONYMIC_CLASS = "Q1076664"     # matronymic
GIVEN_NAME_CLASS = "Q202444"      # given name

#: **3 name items a run while the hold is on; 10 after it lifts.**
#:
#: The original cap was set 2026-08-26: a fixed number of name items a day, taken from those
#: missing in the ideal state, with the links specifically made in the same run.
#: WHICH ones is not specified, so the most-borne tokens go first -- that maximises the links
#: each created item earns in the same run. Rejected: taking them at random, which would leave
#: a nine-bearer surname waiting behind a one-bearer one for no reason. Falsified by a ruling
#: that the choice should be random, as the parent pairs are.
#:
#: **The reduction was set the same way, 2026-08-30**, asked directly and cut to a handful a
#: day. The reasoning: name-item creation is
#: the highest-risk operation in the pipeline, because the duplicates another editor merged
#: were name items and the people side has no comparable audience. Three keeps the vocabulary
#: growing while staying well under the rate that produced them.
#:
#: **It restores itself.** The reduction is tied to the `OBender12` hold, so it lifts on the
#: same date rather than needing to be remembered -- the same reasoning as `held_items()` in
#: `build-garborg-day.py`, and for the same reason: a limit that must be remembered to be
#: lifted is a limit that never lifts.
NAME_ITEMS_PER_RUN_HELD = 12
NAME_ITEMS_PER_RUN_NORMAL = 40

#: Kept in step with `build-garborg-day.OBENDER_HOLD_EXPIRES`; `tests/test_obender_hold.py`
#: fails if the two dates drift apart.
NAME_ITEM_HOLD_EXPIRES = datetime.date(2026, 9, 30)

NAME_ITEMS_PER_RUN = (NAME_ITEMS_PER_RUN_HELD
                      if datetime.date.today() < NAME_ITEM_HOLD_EXPIRES
                      else NAME_ITEMS_PER_RUN_NORMAL)

CLASS_FOR = {
    "patronymic": PATRONYMIC_CLASS,
    "matronymic": MATRONYMIC_CLASS,
    "family": FAMILY_NAME_CLASS,
    "given": GIVEN_NAME_CLASS,
}

#: **The English description each kind of name item carries**, and it is the one exception to
#: `CLAUDE.md` § *NO descriptions and NO edit summaries*.
#:
#: Ruled 2026-09-01: all patronymics get the description `patronymic` so that they deduplicate
#: properly, because duplicate patronymics were being created to the point of intolerability.
#: Then: all surnames get `family name`, all matronymics (do we even have
#: any) get 'matronymic'."*
#:
#: **The description is what makes WIKIDATA ITSELF refuse the duplicate.** A label and description
#: must be unique together per language, so two undescribed `Olsdatter` items are both legal while
#: a second `Olsdatter` + `patronymic` is refused at creation. That is the same uniqueness
#: constraint § *NO descriptions* calls *"by far the worst trap"* -- turned round and pointed at
#: the problem.
#:
#: **`matronymic` FIRES NOW, and the answer to the open question is 110 tokens over 214 people.**
#: This comment read *"matronymic currently fires for nothing, and that answers the question"*
#: until 2026-09-07, and it was measuring the classifier rather than the corpus: a `-datter`
#: token is classified `patronymic` whether or not it names a mother, so nothing could ever have
#: fired. Walking the MOTHER settles it — `Mariasson`, `Annasson`, `Evasdotter`, `Britasson`,
#: `Bodilsen`, `Rannveigsson` are attested by a mother and by no father.
#:
#: `matronymic_tokens()` reads that verdict off the plan, because it is a corpus-wide fact the
#: classifier cannot see from one token. `P5056` is *patronym or matronym*, one property for
#: both, so only the item's own `P31` and description move.
#:
#: **`given` is deliberately absent.** The ruling named patronymics, surnames and matronymics.
#: A given name is not obviously one description -- Wikidata distinguishes male, female and
#: unisex given names -- so guessing one would invent a description nobody asked for, which is what
#: the rule this overrides exists to prevent.
DESCRIPTION_FOR = {
    "patronymic": "patronymic",
    "family": "family name",
    "matronymic": "matronymic",
    # ⛔ **A GIVEN NAME ITEM WAS THE ONE KIND GOING OUT WITH NO DESCRIPTION AT ALL**, and
    # `CLASS_FOR` has had a `given` entry all along, so every one of them was created blank.
    # Found 2026-09-21 by counting blank descriptions across the composed batches:
    # `Berete`, labelled in five languages, `P31 Q202444 given name`, and no `Den`.
    #
    # Ruled 2026-09-01 and the reasoning is the whole of it: patronymics got a description
    # *"so that they deduplicate properly, because duplicate patronymics were being created
    # to the point of intolerability"*. `Berete` is a commoner token than any patronymic and
    # the same deduplication is the only thing stopping us minting it twice. The rule this
    # sits under — § *Name items keep their three strings* — forbids STRIPPING one from a
    # batch; it does not say the fourth kind should go out unguarded.
    "given": "given name",
}

#: The live day batch. The earlier `wikidata-garborg.qs` and `-hop2.qs` were retired
#: on 2026-08-24: their creations are recorded in `reports/garborg-qids.tsv` and
#: re-running them would mint duplicates, which
#: `test_no_two_batches_create_the_same_person` caught.
BATCHES = ["reports/wikidata-garborg-day.txt"]


def people_in_batches():
    ids = set()
    for rel in BATCHES:
        path = ROOT / rel
        if path.exists():
            ids |= set(re.findall(r'P2600\t"(\d+)"',
                                  path.read_text(encoding="utf-8")))
    return ids


def ledger():
    """The people who ALREADY hold a QID -- the only ones a `LAST` statement can name."""
    out = {}
    path = ROOT / "reports" / "garborg-qids.tsv"
    with open(path, encoding="utf-8") as f:
        f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # garborg-qids.tsv stores wd:Qn (2026-11-29)
        for row in csv.DictReader(f, delimiter="	"):
            if (row.get("qid") or "").startswith("Q") and (row.get("geni_id") or "").isdigit():
                out[row["geni_id"]] = row["qid"]
    return out


#: The property a name item of each usage hangs off the PERSON by.
#: `P5056` is *patronym or matronym* -- one property for both, which is why `matronymic` hangs
#: off the person by the same one.
PROP_FOR = {"given": "P735", "family": "P734", "patronymic": "P5056",
            "matronymic": "P5056"}

#: `P144` *based on* — on a NAME item it points at the name the patronymic derives from, which
#: is a different claim from the `P144` on a PERSON's `P5056`, where it names the father.
#: Both are correct and both are emitted by this file, in their own places.
BASED_ON = "P144"
#: `P2976` *patronym or matronym for this name*, on the GIVEN name, pointing at each patronymic
#: built from it (Rasmus -> Rasmusdotter): the reverse of the patronymic item's `P144`.
#: Emma, 2026-10-03, new items and a backfill of every pair already on Wikidata.
PATRONYM_FOR = "P2976"

#: **Stop a live pass after this many chunks fail in a row.**
#:
#: Measured 2026-09-07, run 246: all 137 chunks of the description check 429ed, then both chunks
#: of the `P144` check. Pacing and retrying `live_name_items._get` is the fix for the cause, but
#: it turns a fast total failure into a slow one -- 137 chunks each retrying through a
#: (2, 5, 15, 45) ladder is over two hours of runner time for nothing.
#:
#: So a pass that is plainly being refused stops, exactly as the edit runner stops after five
#: refusals in a row: that is a throttled account or a changed API rather than a bad chunk, and
#: grinding through the rest costs time and answers nothing. The items are HELD either way --
#: § *`LookupUnavailable`* -- so stopping early loses nothing but the waiting.
GIVE_UP_AFTER = 5

#: The User-Agent every request from this file carries. Wikimedia answers an empty one with a
#: bare 403, so it is a constant rather than an environment lookup that can be missing on a
#: runner. Same shape as `live_name_items`' own default.
AGENT = "genimerge name items (emma@order.life)"

#: `P460` *said to be the same as* — between two spellings of one patronymic.
SAME_AS = "P460"

#: The female patronymic endings, for telling `Eriksdotter` from `Eriksson`. A gendered pair is
#: `P5278` *surname for other gender* and not this.
FEMALE_SUFFIXES = ("datter", "dotter", "dottir", "dóttir", "dttr", "dtr")

#: `P1705` *native label* and `P282` *writing system*, the two near-universal properties on an
#: existing patronymic item that this file used to leave off deliberately. See the header.
NATIVE_LABEL = "P1705"
WRITING_SYSTEM = "P282"

#: The finer `P31` classes on `Q69821896` *Björnsson*, the item ruled to be the target shape.
MASCULINE_PATRONYMIC = "Q130444148"   # masculine patronymic
FEMININE_PATRONYMIC = "Q130444179"    # feminine patronymic
SON_NAME = "Q10673705"                # son name
DAUGHTER_NAME = "Q10476255"           # daughter name

#: ⛔ **THE MASCULINE ENDINGS ARE LISTED RATHER THAN INFERRED FROM `_suffix_sex`.** That
#: helper answers `M` for anything that is not a `-datter`, which is a fallback for choosing a
#: pronoun and not a reading of the form -- it would assert *masculine patronymic* on
#: `Nemanjić`, `Ivanovich` and every Slavic token in the corpus. `CLAUDE.md` § *PARSE
#: PATRONYMICS BY FORM. Never parse a name positionally* is the same objection.
MALE_SUFFIXES = ("sson", "son", "ssen", "sen", "søn", "ssøn", "sohn", "zoon")

#: ⛔ **`Q10673705` *son name* IS NARROWER THAN *masculine patronymic* AND THE TWO ARE NOT
#: INTERCHANGEABLE.** Its definition is *"surname containing a given name and the word son"*, so
#: it is a claim about the STRING, not about the bearer. `-sen` is a contraction of `søn` and is
#: not the word, so it is deliberately absent here while remaining in `MALE_SUFFIXES`: a token
#: gets *masculine patronymic* on the strength of its ending and *son name* only when the word is
#: actually in it. Under-claiming here costs a statement somebody else can add; over-claiming
#: writes something false onto a shared item.
SON_WORD_SUFFIXES = ("sson", "son", "søn", "ssøn", "zoon")

#: Writing systems, by the script the token is actually written in. Every id was resolved against
#: Wikidata rather than recalled -- `CLAUDE.md` § *Always write the English label next to a
#: property or item ID. Never guess an ID*, which earned its place here: `Q9202`, guessed at while
#: assembling this list, is the Statue of Liberty.
#:
#: A token whose script is not one of these gets NO `P282` rather than a guessed one, on the same
#: reasoning as the CJK gate a few lines down: partial is worse than absent.
SCRIPTS = (
    ("LATIN", "Q8229"),       # Latin script
    ("CYRILLIC", "Q8209"),    # Cyrillic script
    ("GREEK", "Q8216"),       # Greek alphabet
    ("CJK", "Q8201"),         # Chinese characters
    ("HANGUL", "Q8222"),      # Hangul
    ("ARABIC", "Q1828555"),   # Arabic script
    ("HEBREW", "Q33513"),     # Hebrew alphabet
)


def _writing_system(token):
    """The `P282` value for the script `token` is written in, or `None` if it is mixed or unknown.

    Read off the Unicode name of each letter, which is what `unicodedata` already gives -- the
    same approach the CJK gate uses, and it avoids a hand-written codepoint range.
    ⛔ `CLAUDE.md` § *Write a Han range as ASCII escapes* records what a hand-rolled range
    cost: the literal form ate the Hangul block and lost 5,338 Korean people.

    A token mixing scripts returns `None`. `CLAUDE.md` § *A MIXED-SCRIPT LABEL IS NOT A CAMPAIGN*
    says those are not ours to chase, and a name item claiming one writing system for a string
    that uses two would be false besides.
    """
    seen = set()
    for ch in token:
        if not ch.isalpha():
            continue
        try:
            name = unicodedata.name(ch)
        except ValueError:
            return None
        for prefix, qid in SCRIPTS:
            if name.startswith(prefix):
                seen.add(qid)
                break
        else:
            return None
    return seen.pop() if len(seen) == 1 else None


def _finer_classes(token, kind):
    """The extra `P31` values for a patronymic or matronymic token, in a fixed order.

    Empty for anything whose ending says nothing, which is the point: see `MALE_SUFFIXES`.
    """
    if kind not in ("patronymic", "matronymic"):
        return []
    low = token.casefold()
    out = []
    #: *masculine/feminine patronymic* is about a PATRONYMIC. A matronymic is not one, so it takes
    #: the son/daughter class and not this pair.
    if kind == "patronymic":
        if any(low.endswith(s) for s in FEMALE_SUFFIXES):
            out.append(FEMININE_PATRONYMIC)
        elif any(low.endswith(s) for s in MALE_SUFFIXES):
            out.append(MASCULINE_PATRONYMIC)
    if any(low.endswith(s) for s in FEMALE_SUFFIXES):
        out.append(DAUGHTER_NAME)
    elif any(low.endswith(s) for s in SON_WORD_SUFFIXES):
        out.append(SON_NAME)
    #: Its culture, Emma's model on `Q141562457` (2026-09-27): `Erici` is `P31` *Latin
    #: patronymic*, `Ersson` *Scandinavian patronymic*. See `namemodel.LATIN_PATRONYMIC_ROLE`.
    if kind == "patronymic" and patronymic_culture(token):
        out.append(patronymic_culture(token))
    return out


def _suffix_sex(token):
    low = token.casefold()
    return "F" if any(low.endswith(s) for s in FEMALE_SUFFIXES) else "M"


def _stem_key(token):
    """The patronymic's stem, folded for case, the genitive `s` and diacritics.

    `Jonsson` and `Jónsson` are one stem; `Jonsdatter` and `Jonasdatter` are two, which is the
    distinction this exists to keep.
    """
    m = PATRONYMIC_PARTS.match(token)
    raw = (m.group(1) if m else token).casefold().rstrip("s")
    return "".join(c for c in unicodedata.normalize("NFD", raw)
                   if not unicodedata.combining(c))

PATRONYMIC_PLAN = ROOT / "reports" / "patronymic-items-to-create.tsv"


def based_on_targets():
    """`{folded token: [given-name item, ...]}` — the `P144` sources of each patronymic.

    Read from `reports/patronymic-items-to-create.tsv`, which `scripts/build-patronymic-items.py`
    writes. That file makes the one string comparison the design permits — the token's stem
    against the given names of the fathers who actually bear it in our tree — and drops a name
    whose label resolves to several items (`p144_ambiguous`) or to none (`p144_unknown`) instead
    of picking. So everything here is already adjudicated; this is a lookup, not a decision.

    **Missing is loud.** A patronymic created without its derivation is not a smaller item, it is
    an item that can never resolve a bearer — so a plan file that is absent says so rather than
    quietly minting bare items, which is exactly what happened for every patronymic this
    generator made before 2026-09-05.
    """
    out = {}
    if not PATRONYMIC_PLAN.exists():
        print(f"⛔ {PATRONYMIC_PLAN.name} is missing -- created patronymics will carry no "
              f"P144 based on, and nothing can then resolve a bearer to them")
        return out
    with open(PATRONYMIC_PLAN, encoding="utf-8") as fh:
        fh = (ln.replace("wd:Q", "Q") for ln in fh)  # patronymic-items-to-create.tsv stores wd:Qn, lists item by item (2026-11-29); no token or name holds wd:Q
        for row in csv.DictReader(fh, delimiter="\t"):
            token = (row.get("token") or "").strip()
            # Space-separated in the plan, and de-duplicated here: the same statement twice in
            # one CREATE block is what `tests/test_p2600_batches.py` calls a repeated statement.
            qids = [q for q in (row.get("p144_targets") or "").split() if q.startswith("Q")]
            if token and qids:
                out[token.casefold()] = list(dict.fromkeys(qids))
    return out


def matronymic_tokens():
    """The folded tokens the plan classes MATRONYMIC — attested by a mother and by no father.

    **Ruled 2026-09-07: reclassify as matronymic**, with `Q1076664` *matronymic* supplied by hand.
    `namemodel.classify_fields` cannot make this call: it reads the token, and `Mariasdotter`
    looks exactly like `Jonsdotter`. What separates them is *whose* given name attests the stem,
    which is a corpus-wide fact and therefore the plan file's job — the same division that makes
    `based_on_targets` a lookup rather than a decision.

    So the usage stays `patronymic` for every lookup keyed on `(token, usage)`, and only the
    item's own `P31` and description change. `P5056` is *patronym or matronym*, one property for
    both, so nothing on the PERSON moves.
    """
    out = set()
    if not PATRONYMIC_PLAN.exists():
        return out
    with open(PATRONYMIC_PLAN, encoding="utf-8") as fh:
        fh = (ln.replace("wd:Q", "Q") for ln in fh)  # patronymic-items-to-create.tsv stores wd:Qn, lists item by item (2026-11-29); no token or name holds wd:Q
        for row in csv.DictReader(fh, delimiter="\t"):
            if (row.get("usage") or "").strip() == "matronymic":
                out.add((row.get("token") or "").strip().casefold())
    return out


def withdrawn_targets():
    """`{folded token: [given-name item, ...]}` — `P144` values the OLD source rule produced.

    **Reported 2026-09-07** on `Q141336969` *Johansson* and `Q141290188` *Johansdotter*, live
    with `P144` *based on* `Q58785388` *Junna*: neither is based on that Junna.
    `Junna` is the farm name in `Juho Niilonpoika Junna`; the source walk read every word of the
    father's label until `namemodel.given_name_run` scoped it to his given names.

    Those two items are ours — `reports/created-name-items.tsv` — and § *We can correct stuff we
    added* is the standing rule for them. **The removal names a value we can positively identify as
    ours and withdrawn**, from the plan's `p144_withdrawn` column, which is the difference
    between the two walks computed in the same run. Anything else on the item, including a value
    added by hand, is untouched: "not in today's plan" is not grounds to remove a statement.
    """
    out = {}
    if not PATRONYMIC_PLAN.exists():
        return out
    with open(PATRONYMIC_PLAN, encoding="utf-8") as fh:
        fh = (ln.replace("wd:Q", "Q") for ln in fh)  # patronymic-items-to-create.tsv stores wd:Qn, lists item by item (2026-11-29); no token or name holds wd:Q
        for row in csv.DictReader(fh, delimiter="\t"):
            token = (row.get("token") or "").strip()
            qids = [q for q in (row.get("p144_withdrawn") or "").split() if q.startswith("Q")]
            if token and qids:
                out[token.casefold()] = list(dict.fromkeys(qids))
    return out


def live_values():
    """`(qid, property) -> {values}` from `reports/garborg-live-values.tsv`.

    That file is a LIVE read of the account's items and is refreshed by the same run that builds the
    batch, so it is the freshest thing on disk -- fresher than the offline store download and
    fresher than `created-name-items.tsv`.
    """
    out = collections.defaultdict(set)
    path = ROOT / "reports" / "garborg-live-values.tsv"
    if not path.exists():
        return out
    with open(path, encoding="utf-8") as fh:
        fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # the table stores wd:Qn (2026-11-29)
        r = csv.reader(fh, delimiter="\t")
        next(r, None)
        for row in r:
            if len(row) >= 3 and row[0].startswith("Q"):
                out[(row[0], row[1])].add(row[2].strip())
    return out


EDIT_UNIVERSE = ROOT / "out" / "wikidata" / "edit-universe.json"


def editable_sets():
    """`(people, name_items)` this run may EDIT, and records `name_items` for the gates.

    Ruled 2026-09-24: *"the logic should simply never create any statements affecting them"*,
    and *a name item a universe person bears is editable*. `have` is the whole ledger -- the
    Jan-1 entry points, the Izumo and Tanba rosters -- so linking every bearer in it and
    describing every name item in the plan generated edits the locality gate then deleted, 189
    name items a day. People are the universe plus one step, as the composer wrote them; name
    items are the `P735`/`P734`/`P5056` values those people carry. Written back into
    `edit-universe.json` as `name_items`, so `refuse_non_local` and `check-batch-locality.py`
    allow exactly what this generated. No universe file means nothing existing is edited.
    """
    import json
    if not EDIT_UNIVERSE.exists():
        return set(), set()
    data = {_k: [_x.removeprefix("wd:") for _x in _v] if isinstance(_v, list) else _v for _k, _v in (json.loads(EDIT_UNIVERSE.read_text(encoding="utf-8"))).items()}  # edit-universe.json stores wd:Qn (2026-11-29)
    people = set(data.get("universe") or ()) | set(data.get("one_step") or ())
    names = {v for (q, p), vals in live_values().items()
             if q in people and p in ("P735", "P734", "P5056")
             for v in vals if v.startswith("Q")}
    data["name_items"] = sorted(names)
    EDIT_UNIVERSE.write_text(json.dumps({k: ["wd:" + x if str(x)[:1] == "Q" else x for x in v] if isinstance(v, list) else v
                                         for k, v in data.items()}), encoding="utf-8")  # written back as wd:Qn
    return people, names


RING_TOKENS = ROOT / "reports" / "name-tokens-needed.tsv"


def ring_tokens():
    """`{(token, usage)}` the day's ring is about to create people for, else an empty set.

    Written by `build-garborg-day.py --compose`, which runs first. Absent means no
    prioritisation and the old bearer-count order alone -- never an error, because this file is
    an optimisation and a missing one must not stop names being made.
    """
    out = set()
    if not RING_TOKENS.exists():
        return out
    with RING_TOKENS.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row.get("token"):
                out.add((row["token"], row["usage"]))
    return out


ATTESTATION = ROOT / "reports" / "given-name-attestation.tsv"

_attested: dict[str, bool] | None = None


def first_given_attested(token):
    """False when the corpus never uses `token` as a FIRST given name but does as a family name.

    See `scripts/census-given-name-attestation.py` for the measurement and for the two rules
    that were tried and refuted before this one. **A missing census file means every token
    passes** -- it must not silently start refusing names because a derived file was not built.
    """
    global _attested
    if _attested is None:
        _attested = {}
        if ATTESTATION.exists():
            with ATTESTATION.open(encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle, delimiter="\t"):
                    _attested[row["token"]] = not (
                        row["first_given"] == "0" and row["family"] != "0")
        else:
            print(f"WARNING: {ATTESTATION.name} absent -- the never-a-given-name check is off "
                  f"for this run; build it with scripts/census-given-name-attestation.py")
    return _attested.get(token, True)


def reuse_from_bearers(fields, have, live):
    """`(token, usage) -> qid` the token's OWN bearers already point at on Wikidata.

    **This is the source that catches what the other three miss, and the case that named it is
    `Kristiansen`.** On 2026-09-04 the batch emitted a `CREATE` for it while THREE of its four
    bearers already carried `P5056` -> `Q141267893`; QuickStatements refused the duplicate on the
    `patronymic` description, exactly as designed. But a refused `CREATE` is not free:
    every following line in that block resolves `LAST`, so all four `P5056` statements, their
    `P144` qualifiers and their `P2600` sources died with it -- "No last item available", six
    rows lost per refusal.

    The offline store is a download that predates the item, `created-name-items.tsv` is 19 rows,
    and the live `wbsearchentities` needs a network the runner may not have. The bearers' own
    statements need nothing: the answer was already sitting in a file this run had just written.

    **Attribution has to be unambiguous or nothing is reused.** A person with two given names and
    one `P735` cannot tell you WHICH token that item is, so a bearer counts only when they carry
    exactly one token of the usage and exactly one value for its property. A chained patronymic
    (three `P5056`) is therefore skipped rather than guessed, which is `CLAUDE.md`
    § *One name item per USAGE* holding: an ambiguity is left, never resolved by a coin flip.
    """
    by_token = collections.defaultdict(list)
    for geni_id, person in fields.items():
        qid = have.get(geni_id)
        if not qid:
            continue
        toks = [(t, "family" if u == "married" else u)
                for t, u, _ in classify_fields(**person)]
        counts = collections.Counter(u for _, u in toks)
        for token, usage in toks:
            if usage in PROP_FOR and counts[usage] == 1:
                by_token[(token, usage)].append(qid)
    out = {}
    for (token, usage), qids in by_token.items():
        prop = PROP_FOR[usage]
        seen = [live[(q, prop)] for q in qids if len(live.get((q, prop)) or ()) == 1]
        if seen and len(set.union(*seen)) == 1:
            out[(token, usage)] = next(iter(seen[0]))
    return out


_CJK_TABLE = None


def _cjk_readings(token):
    """`(ja, zh, ko)` for one name token, or `(None, None, None)`.

    `label_in` belongs to `build-garborg-day.py` and STAYS there. § *A GUARD IN ONE EMITTER IS
    NOT A GUARD* cuts both ways: a second transliterator here would be a second answer to one
    question, and the whole point of this change is that there is one source. Loaded by path
    because the filename is not importable as a module.

    Read once. A failure to load is not fatal -- the name items are correct without CJK, and
    refusing to emit them because a transliteration table would not open is the tail wagging
    the dog.
    """
    global _CJK_TABLE
    if _CJK_TABLE is None:
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "garborg_day", str(ROOT / "scripts" / "build-garborg-day.py"))
            day = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(day)
            _CJK_TABLE = (day.label_in, day.translit())
        except Exception as exc:                      # noqa: BLE001 -- see the docstring
            print(f"# CJK readings unavailable ({exc}); name items emit without them")
            _CJK_TABLE = (None, None)
    label_in, table = _CJK_TABLE
    if label_in is None:
        return None, None, None
    try:
        return label_in(token, table)
    except Exception:                                 # noqa: BLE001
        return None, None, None


def _twin_holding(label, description, ours):
    """The QID of another item already holding this exact `en` label+description, or `""`.

    Wikidata enforces uniqueness on the pair, so an add that collides can only fail. Asking
    first turns a guaranteed-failed row into a duplicate-item finding.

    `wbsearchentities` is the only cheap way to ask -- there is no index on the pair itself.
    It matches aliases as well as labels, so the label is compared exactly afterwards: a search
    for `Olsen` returns a great many people called Olsen and none of them is the name item.

    A failure returns `""`, meaning *emit the description and let QuickStatements decide*. That
    is the old behaviour, and it is the right way to fail -- a lookup outage must not silently
    stop descriptions being added.
    """
    try:
        data = api_get({"action": "wbsearchentities", "format": "json", "language": "en",
                        "uselang": "en", "type": "item", "limit": "20",
                        "search": label}, AGENT)
    except Exception:                                          # noqa: BLE001
        return ""
    for hit in (data.get("search") or []):
        qid = hit.get("id") or ""
        if not qid or qid == ours:
            continue
        if (hit.get("label") or "") != label:
            continue
        if (hit.get("description") or "") == description:
            return qid
    return ""


def main():
    ids = people_in_batches()
    have = ledger()
    editable_people, editable_names = editable_sets()

    # **The father for a patronymic's `P144` comes from a WIDER map than the ledger.**
    # Reported 2026-09-02: patronymics were not getting the names they derive from, which is
    # essential to the specified algorithm. The ledger is ~1,179 rows;
    # 518,855 Geni ids carry a `P2600` on Wikidata. Looking only in the ledger meant `P144`
    # fired only where the father had been made by hand.
    #
    # The correspondence union is deliberately NOT consulted: it is 568,535 wide and includes
    # positional-walk-inferred pairs measured at 2.8-4.8% error, and a wrong `P144` asserts that this
    # patronymic derives from THAT man -- a false claim about a named person, not a mis-ranking.
    any_item = {}
    _p2600 = ROOT / "out" / "wikidata" / "p2600-all.tsv"
    if _p2600.exists():
        with open(_p2600, encoding="utf-8") as _f:
            _f = (ln.replace("wd:", "") for ln in _f)  # p2600-all.tsv may store wd:Qn (2026-11-29)
            for _row in csv.reader(_f, delimiter="	"):
                if len(_row) >= 2 and _row[0].startswith("Q") and _row[1].strip().isdigit():
                    any_item.setdefault(_row[1].strip(), _row[0])

    def father_item(dad):
        return (have.get(dad) or any_item.get(dad)) if dad else None
    print(f"{len(ids)} people across {len(BATCHES)} Garborg batches, "
          f"{len(have)} already holding a QID")
    # The token scan covers BOTH populations: the people being created (so the item
    # exists by the time they are linked on a later day) and the people who already
    # hold a QID (so they are linked in this very run).
    ids = ids | set(have)

    # **The GEDCOM name FIELDS, not the rendered label.** Caught 2026-08-24: the
    # name model re-parsing a display string; this file was still doing it after the
    # model was fixed, which mattered more here than anywhere else. It gates every
    # other batch, so a wrong list means items nobody needs get created and ones
    # that are needed: nicknames stopped needing an item at all (`P1449` takes text)
    # and married surnames started needing one.
    fields = {}
    with open(ROOT / "reports" / "display-names.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["geni_id"] in ids and row["geni_id"] not in fields:
                fields[row["geni_id"]] = {k: row.get(k, "") for k in
                                          ("givn", "surn", "nick", "marnm")}

    labels_of, father_of, sex_of, aka_of, given_of, cjk_of = {}, {}, {}, {}, {}, {}
    children_of = {}
    # **The family pass runs FIRST so the father's LABEL can be loaded in the same
    # sweep as everyone else's.** `namemodel.patronymic_or_surname` needs the father's
    # NAME, not his QID: without it every `-sen`/`-son`/`-datter` token falls through
    # to `"patronymic"`, which is how `Fersen` -- a Baltic-German family name -- was
    # created twice as an item whose `P31` reads `Q110874` *patronymic*
    # (`Q141223488`, and `Q141223718` merged into it), ruled 2026-08-30 as both completely
    # erroneous. `reports/audit-q141223488.md` is the audit.
    with open(ROOT / "reports" / "derived-family.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["geni_id"] in ids:
                # ` | ` is the repo's multi-value separator and the strip is load-bearing.
                first = [x.strip() for x in (row.get("father") or "").split("|") if x.strip()]
                if first:
                    father_of[row["geni_id"]] = first[0]
                # The children, for the no-father test (`namemodel.patronymic_or_surname`,
                # Emma 2026-10-07): a token the children carry too is a family name.
                kids = [x.strip() for x in (row.get("children") or "").split("|") if x.strip()]
                if kids:
                    children_of[row["geni_id"]] = kids
    # The fathers are wanted for their labels alone and are NOT added to `ids`, which
    # decides who gets an item.
    wanted_labels = ids | set(father_of.values()) | {k for v in children_of.values() for k in v}
    with open(ROOT / "reports" / "derived-labels.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["geni_id"] in wanted_labels:
                labels_of[row["geni_id"]] = row.get("label_en") or row.get("label_mul") or ""
                cjk_of[row["geni_id"]] = row.get("cjk_names") or ""
                # **Every OTHER spelling the person is recorded under**, for the patronymic
                # test only. A father is routinely written in Latin where his son's patronymic
                # is vernacular -- `Olaus Petri Niurenius` against `Olofsson` -- and the
                # vernacular form is sitting in his own aliases. See
                # `namemodel.patronymic_or_surname`.
                aka_of[row["geni_id"]] = " ".join(
                    (row.get(c) or "").replace(" | ", " ")
                    for c in ("alias_names", "further_latin_names"))
                # **The GIVEN name alone, for the Latin genitive test.** The first token of
                # each recorded form: `Olaus Petri Niurenius` gives `Olaus`, and his alias
                # `Olaus Persson` and `nick` `Olof Persson` add nothing and `Olof`. Matching
                # any token of the label instead let a Cypriot `-is` surname confirm itself --
                # see `namemodel.latin_patronymic`.
                firsts = [row.get("label_en") or "", row.get("label_mul") or ""]
                firsts += (row.get("alias_names") or "").split(" | ")
                given_of[row["geni_id"]] = " ".join(
                    dict.fromkeys(w.split()[0] for w in firsts if w.split()))
    with open(ROOT / "reports" / "derived-facts.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["geni_id"] in ids:
                sex_of[row["geni_id"]] = row.get("sex", "")

    # `classify_fields(**person)` reads `father_name` and `father_aka`, so both have to be in
    # the dict. The father's OWN `givn` and `nick` are the other half of `father_aka` and are
    # only there when he is himself in the batch -- `nick` is where Geni keeps the vernacular
    # form of a Latinised name, which is exactly what the test needs.
    from namemodel import expand_abbreviated_fields, sinosphere_person
    # ⛔ No name items minted for a Sinosphere person (decided 2026-10-06; `namemodel.sinosphere_person`):
    # `Agata`, `No`, `Mikoto` and `Enn` were all minted or linked from this scan.
    for geni_id in [g for g in fields if sinosphere_person(fields[g], cjk_of.get(g, ""))]:
        del fields[geni_id]
    for geni_id in list(fields):
        # `Alvsdtr.` and `Rasmusdtr.` were created as patronymic items from the raw field.
        fields[geni_id] = expand_abbreviated_fields(fields[geni_id], geni_id)
    for geni_id, person in fields.items():
        dad = father_of.get(geni_id)
        person["father_name"] = labels_of.get(dad, "") if dad else ""
        dad_fields = fields.get(dad) or {} if dad else {}
        person["father_aka"] = " ".join(x for x in (
            aka_of.get(dad, "") if dad else "",
            dad_fields.get("givn", ""), dad_fields.get("nick", "")) if x)
        person["children_names"] = " ".join(labels_of.get(k, "") for k in children_of.get(geni_id, ()))
        person["father_given"] = " ".join(dict.fromkeys(
            (given_of.get(dad, "") if dad else "").split()
            + (dad_fields.get("givn", "") or "").split()
            + (dad_fields.get("nick", "") or "").split()[:1]))

    plan = load_plan()
    need = collections.Counter()
    ambiguous = collections.Counter()
    linked = collections.Counter()
    live_rescues = []
    bearer_rescues = []
    unavailable = []
    never_first = collections.Counter()
    non_latin = collections.Counter()
    bearer_reuse = reuse_from_bearers(fields, have, live_values())
    if bearer_reuse:
        print(f"{len(bearer_reuse)} token(s) are already pointed at by their own bearers")
    for person in fields.values():
        for token, usage, _ordinal in classify_fields(**person):
            # A nickname is monolingual text on the person's own item, so it needs no
            # name item and must not be proposed as one.
            if usage == "nickname":
                continue
            # **A particle and an unknown-name marker are never items.** `CLAUDE.md`
            # § *A parenthesised token in `SURN`/`_MARNM`*: `de`, `von`, `af` belong in the
            # `mul` label, and `(anonyma)` is an NN marker. `CLASS_FOR` has no entry for
            # either, so one reaching the emit loop is a `KeyError` -- which is how this was
            # found, rather than by a wrong item being created.
            if usage in ("particle", "unknown"):
                continue
            # **⛔ A TOKEN THE CORPUS NEVER USES AS A FIRST GIVEN NAME IS NOT A GIVEN NAME.**
            # Reported 2026-09-07 on `Q141352791` -- an item labelled `Garborg`, `P31` *given
            # name*, minted by this generator for two people, where `Garborg` is plainly not a
            # given name. Geni files both with `GIVN` = `Arne Garborg` / `Siri Garborg`
            # and an EMPTY `SURN`, so the second token was read positionally as a middle name;
            # neither bearer has a Garborg parent, and our own plan holds `Garborg` as `family`
            # with `Q30250555`.
            #
            # **Not the dominance ratio deleted on 2026-08-15.** That adjudicated between
            # two real usages -- *"If something is a surname and a given name, then it gets a
            # surname and a given name object"* -- and is untouched. This asks whether there is
            # a given-name usage at all, and answers it categorically: **zero** first-given
            # occurrences, against at least one as a family name. `Maria` 31,129/50, `Johan`
            # 25,273/14, `Waldemar` 101/0 are all first given names somewhere and are not
            # touched; `Garborg` is 0/285.
            #
            # `census-given-name-attestation.py` is the file and carries the two rules that
            # were refuted on the way here. Held rather than dropped, so it prints.
            if usage == "given" and not first_given_attested(token):
                never_first[token] += 1
                continue
            # A married surname is a family name like any other -- same item kind, same
            # lookup -- it just reaches the person by a different field.
            usage = "family" if usage == "married" else usage
            qid, action = plan.get((token, usage), ("", "not in the plan"))
            # **Ask the store before creating anything.** A token missing from the plan used
            # to fall straight through to `need`, and `Ronneberg` is exactly that: not in
            # `name-item-plan.csv`, already `Q37504456` on Wikidata, created by hand once and
            # merged away by another editor. Five of the ten name items ever created by hand
            # went the same way -- Tunheim, Ronneberg, Bø, Heigre, Nyvold.
            if not qid:
                qid = store_name_item(token, usage)
                if qid:
                    action = "link (already on Wikidata)"
            # **Then ask Wikidata LIVE, because both offline sources are snapshots.** Ruled
            # 2026-09-01: name objects are reused by default, and defaulting to creation is the
            # dangerous choice.
            #
            # `store_name_item` reads the offline download plus the 18-row
            # `created-name-items.tsv`. An item created since the download is invisible to
            # both, and `CREATE` never checks -- it mints a new one every time. Measured live
            # on 2026-09-01 against the three tokens this batch was about to create: `Voster`
            # was already `Q141244184`, `Olofsson` already `Q23645132`, and `Jonsson` already
            # existed THREE times. The batch would have made a fourth.
            #
            # Only an exact label match with the right `P31`, and SEVERAL qualifying items
            # means no answer -- that ambiguity is § *One name item per USAGE* and is a hand call.
            # **Then the bearers' OWN statements, before any network call.** See
            # `reuse_from_bearers`: this is the source that caught `Kristiansen`, and it costs
            # nothing because the file it reads was refreshed by this same run.
            if not qid:
                qid = bearer_reuse.get((token, usage), "")
                if qid:
                    action = "link (the bearers already point at it)"
                    bearer_rescues.append((token, usage, qid))
            if not qid:
                # **A lookup that could not RUN holds the token; it never falls through to
                # CREATE.** `live_existing_item` used to swallow every exception and return
                # `""`, which is the same value as "nothing exists" and sends the token
                # straight to creation -- so a 429, a timeout or a blocked proxy minted a
                # duplicate of something already on Wikidata, on the one path whose entire
                # job is to prevent that. Five have already been merged away by another editor.
                try:
                    qid = live_existing_item(token, usage)
                except LookupUnavailable as exc:
                    unavailable.append((token, usage, str(exc)))
                    continue
                if qid:
                    action = "link (found live on Wikidata)"
                    live_rescues.append((token, usage, qid))
            if qid:
                linked[(token, usage)] += 1
            elif "AMBIG" in action.upper():
                ambiguous[(token, usage)] += 1
            elif not _extended_latin(token):
                # ⛔ Never minted (OBender12 on the talk page, 2026-10-08: `鄭`, `西園寺` went out
                # as `en` labels). The commit gate strips a non-Latin `Len`/`Lmul`, so a CREATE
                # here would make an item with no label at all; such a name already has its item
                # in its own language, to be found by hand, not created.
                non_latin[(token, usage)] += 1
            else:
                need[(token, usage)] += 1

    # **Held, not created**, and reported loudly: a silent hold looks like a token that had
    # nothing to do, which is the failure this whole block exists against.
    if unavailable:
        print(f"⛔ {len(unavailable)} token(s) HELD -- the duplicate check could not run, so "
              f"creating them would risk a duplicate. They go out on a later day.")
        for token, usage, why in unavailable[:10]:
            print(f"   {token:<20} {usage:<12} {why[:70]}")

    print(f"{len(linked)} tokens already have an item and are linked, not created")
    if non_latin:
        print(f"{len(non_latin)} token(s) not in Latin script, never created: "
              + ", ".join(sorted(t for t, _ in non_latin)))
    print(f"{len(need)} need creating, {len(ambiguous)} are ambiguous and are not")
    if never_first:
        top = ", ".join(f"{tok} ({n})" for tok, n in never_first.most_common(6))
        print(f"{len(never_first)} token(s) held: never a first given name in the corpus but "
              f"attested as a family name -- {top}")
    if bearer_rescues:
        print(f"{len(bearer_rescues)} token(s) RESCUED by the bearers' own statements -- "
              f"these would have been created a second time:")
        for token, usage, q in sorted(set(bearer_rescues)):
            print(f"   {token:<20} {usage:<12} {q}")
    if live_rescues:
        print(f"{len(live_rescues)} token(s) RESCUED by the live check -- these would "
              f"have been created a second time:")
        for token, usage, qid in live_rescues:
            print(f"   {token:<20} {usage:<12} already {qid}")

    lines = [
        "# Name items the Garborg batches need, AND the statements that use them.",
        "#",
        "# Each CREATE is followed by `Qperson  Pprop  LAST` for every bearer who",
        "# ALREADY holds a QID -- LAST is exactly how you point at what was just",
        "# created. A person this run is also CREATING cannot be linked here, because",
        "# LAST would then name the person; they wait for the next run.",
        "#",
        "# A patronymic is its own item even where the spelling exists as a given",
        "# name: CLAUDE.md, one name item per USAGE. Q141152710 Aadnesson is",
        "# the pattern -- labels and P31.",
        "#",
        "# A created PATRONYMIC also carries P144 based on: the given names it derives",
        "# from, one value for every such name the fathers who bear it actually carry.",
        "# That is what the resolution algorithm reads -- a person gets P5056 when their",
        "# father's P735 item is among these values -- so an item minted without them",
        "# can never resolve anybody. reports/patronymic-items-to-create.tsv resolves",
        "# them, and leaves out any given name whose label is ambiguous or has no item.",
        "",
    ]
    # **⛔ WHAT THE RING IS ABOUT TO CREATE COMES FIRST.** Reported 2026-09-07: individuals are
    # supposed to be created already carrying name links, and that was not happening reliably.
    #
    # This script's bearers are people who ALREADY hold a QID, so a token needed by somebody
    # being created today was invisible to it and, ranked by bearer count, lost to tokens borne
    # by hundreds of long-standing ledger people. Measured on one batch: of the 56 people
    # created, **107 of their 184 name statements had no item to link to** and exactly **1**
    # could link every token.
    #
    # `build-garborg-day.py --compose` runs first (`build-daily-batch.STEPS`) and writes what
    # its ring needs. Those tokens sort above everything else; within each group the old
    # bearer-count order stands. **This does not make today's links appear** -- a person and a
    # name item minted in one batch cannot point at each other -- it makes tomorrow's land.
    needed = ring_tokens()
    if needed:
        print(f"{len(needed)} token(s) the ring is about to need are ranked first")
    ranked = sorted(need.items(),
                    key=lambda kv: (0 if kv[0] in needed else 1, -kv[1], kv[0]))
    held_back = ranked[NAME_ITEMS_PER_RUN:]
    linked_now = 0
    based_on = based_on_targets()
    based_on_now, no_based_on = 0, []
    matronymics = matronymic_tokens()
    for (token, usage), bearers in ranked[:NAME_ITEMS_PER_RUN]:
        # The classifier says `patronymic` for every `-son`/`-datter` token; the plan says which
        # of them a MOTHER attests and no father does. Only the item's own class and description
        # move — `P5056` *patronym or matronym* covers both on the person.
        kind = ("matronymic" if usage == "patronymic"
                and token.casefold() in matronymics else usage)
        lines.append(f"# {token} -- {kind}, {bearers} bearer(s) in the batches")
        lines.append("CREATE")
        lines.append(f'LAST\tLen\t"{token}"')
        lines.append(f'LAST\tLmul\t"{token}"')
        # ⛔ **THE CJK READINGS GO ON THE NAME ITEM, AND THE NAME ITEM IS THE RIGHT PLACE
        # FOR THEM.** Ruled 2026-09-14: *"Given names and surnames should have our
        # standardized cjk-izations attached to them. imo they should even be the source of
        # it in the logic. update the old ones to this form and new ones are always gonna be
        # created in this manner"*.
        #
        # It lines up exactly: `reports/garborg-name-transliterations.tsv` is keyed on the
        # TOKEN, and a name item IS a token. Until now the two lived apart -- the table fed
        # PERSON labels through `label_in` while the name items got `Len` and `Lmul` and
        # nothing else, so the same string was cjk-ised for a person and left bare on the
        # item that names the string. One source, one reading.
        #
        # § *The gate is `ja` + `zh` + `ko`. CJK INCLUDES KOREAN* -- `label_in` returns all
        # three or none, and partial is worse than absent, so a token the table cannot read
        # gets no CJK rather than half a label.
        ja, zh, ko = _cjk_readings(token)
        if ja:
            for _code, _value in (("ja", ja), ("zh", zh), ("ko", ko)):
                lines.append(f'LAST\tL{_code}\t"{_value}"')
        # **A PATRONYMIC carries a description, and it is the one exception to the hard rule.**
        # Ruled 2026-09-01: all patronymics get the description `patronymic` so that they
        # deduplicate properly, because duplicate patronymics were being created to the point
        # of intolerability.
        #
        # `CLAUDE.md` § *NO descriptions and NO edit summaries* is categorical and this
        # overrides it for this one case, because the description is precisely what makes
        # WIKIDATA ITSELF refuse the duplicate. A label and description must be unique together
        # per language, so two undescribed `Olsdatter` items are both legal, while a second
        # `Olsdatter` + `patronymic` is REFUSED at creation.
        #
        # That is the same uniqueness constraint § *NO descriptions* warns can BLOCK a creation
        # -- by far the worst trap. Here it is turned round and pointed at the problem:
        # the trap becomes the mechanism.
        if kind in DESCRIPTION_FOR:
            lines.append(f'LAST\tDen\t"{DESCRIPTION_FOR[kind]}"')
        lines.append(f"LAST\t{INSTANCE_OF}\t{CLASS_FOR[kind]}")
        # ⛔ **THE REST OF THE ONTOLOGY, ruled 2026-09-17 against `Q69821896` Bjornsson.**
        # The header carries the target shape and why the old minimalism was backwards. Each of
        # these is derived from the token itself; `P407` is the one that cannot be, and is absent.
        for _finer in _finer_classes(token, kind):
            lines.append(f"LAST	{INSTANCE_OF}	{_finer}")
        # `P1705` native label is the item's own `mul` label as a monolingual value -- the same
        # string, which is why it is safe on every kind of name item and not only patronymics.
        lines.append(f'LAST	{NATIVE_LABEL}	mul:"{token}"')
        _ws = _writing_system(token)
        if _ws:
            lines.append(f"LAST	{WRITING_SYSTEM}	{_ws}")
        # **The derivation, on the item itself.** Ruled 2026-09-05: add the source names to the
        # patronymic items this file makes. `P144` *based on* here points at the GIVEN NAME the
        # patronymic comes from -- every one the attesting fathers carry, multi-valued -- and it
        # is what the resolution algorithm reads: a bearer resolves when their father's `P735`
        # item is among these values. An item minted without them is inert forever.
        if usage == "patronymic":
            for target in based_on.get(token.casefold(), ()):
                lines.append(f"LAST\t{BASED_ON}\t{target}")
                # And the other direction, on the given name (Emma, 2026-10-03): `P2976`
                # *patronym or matronym for this name*. `LAST` is a valid value here because
                # the given-name item already exists.
                lines.append(f"{target}\t{PATRONYM_FOR}\tLAST")
                based_on_now += 1
            if not based_on.get(token.casefold()):
                no_based_on.append(token)
        # **The statements that use it, in the same run.** The name model is run with
        # this ONE token pointed at `LAST` and every other token left at its real QID,
        # so only the statement about the item just created comes back carrying `LAST`,
        # and it lands under that item's own `CREATE`.
        #
        # A person with several created names therefore gets one line in each of those
        # blocks, and those lines are TEXTUALLY IDENTICAL while meaning different things:
        # `Q141168787 P734 LAST` appears under *Tunheim*, *Bring* and *Iverson*. That is
        # correct and `tests/test_p2600_batches.py` had to learn it -- it already knew
        # `LAST` as a SUBJECT is scoped to its block and did not know the same of `LAST`
        # as a value.
        for geni_id, qid in sorted(have.items()):
            if qid not in editable_people:
                continue
            person = fields.get(geni_id)
            if not person:
                continue
            if not any(t == token and (u if u != "married" else "family") == usage
                       for t, u, _o in classify_fields(**person)):
                continue
            local = dict(plan)
            local[(token, usage)] = ("LAST", "created immediately above")
            if usage == "family":
                local[(token, "married")] = ("LAST", "created immediately above")
            dad = father_of.get(geni_id)
            try:
                sts, _notes = statements_for(
                    labels_of.get(geni_id, ""), local, geni_id,
                    father_qid=father_item(dad),
                    fields=person, sex=sex_of.get(geni_id, ""),
                    father_name=person.get("father_name", ""),
                    father_aka=person.get("father_aka", ""),
                    father_given=person.get("father_given", ""),
                    children_names=person.get("children_names", ""))
            except Exception as exc:                                   # noqa: BLE001
                lines.append(f"#   {qid}: the name model failed -- {exc}")
                continue
            for prop, value, quals in sts:
                if value != "LAST":
                    continue
                # ⛔ THE QUALIFIER VALUES ARE NOT RAW. A `P1545` series ordinal is a string and
                # QuickStatements needs it quoted; emitting `2` here broke the parse of the
                # entire daily batch and stopped the auto/manual split running at all.
                tail = "".join(f"\t{qp}\t{qualifier_value(qp, qv)}" for qp, qv in quals)
                lines.append(f'{qid}\t{prop}\tLAST{tail}\tS2600\t"{geni_id}"')
                linked_now += 1
        lines.append("")

    if held_back:
        lines.append(f"# {len(held_back)} more name items are needed and wait for a later")
        lines.append(f"# run -- {NAME_ITEMS_PER_RUN} a day is the cap, not a limit of the data:")
        for (token, usage), n in held_back[:12]:
            lines.append(f"#   {token} ({usage}), {n} bearer(s)")
        if len(held_back) > 12:
            lines.append(f"#   ... and {len(held_back) - 12} more")
        lines.append("")

    if ambiguous:
        lines.append("# NOT created -- the plan says these already resolve to more than")
        lines.append("# one item, and creating another is the Maria failure that would")
        lines.append("# have made a tenth. Picked by hand; the person's sex decides.")
        for (token, usage), bearers in sorted(ambiguous.items()):
            lines.append(f"#   {token} ({usage}), {bearers} bearer(s)")

    # A comment above every line, the same post-pass the day batch uses. Set 2026-08-26:
    # every line carries a comment above it saying what change is happening.
    # `name_of` turns a QID back into the person it belongs to, so a link reads as a
    # sentence rather than as two numbers.
    # ---- descriptions on name items that ALREADY exist -----------------------------
    #
    # **Asked for 2026-09-02:** the generated QuickStatements add these descriptions to the
    # patronymics and family names.
    #
    # The block above puts a description on every name item it CREATES, because label plus
    # description must be unique per language and that is what makes Wikidata refuse a second
    # `Olsdatter`. Items created before that rule went in have no description, so the guard does
    # not protect them -- and they are the ones most likely to be duplicated, being the ones
    # already in use.
    #
    # **A description is only ADDED, never replaced.** If the item already says something, that
    # is somebody's editorial choice and `CLAUDE.md` § *The purpose is to ADD to Wikidata, not
    # to correct it* governs.
    #
    # **This is name items only.** Descriptions on PEOPLE are the categorical ban, and confusing
    # the two cost a scare on 2026-09-02 when I deleted this mechanism over a description another
    # editor had put on a person.
    described = []
    collisions = []
    want = {}
    for (token, usage), (existing, _action) in plan.items():
        q = (existing or "").strip()
        if q.startswith("Q") and usage in DESCRIPTION_FOR and q in editable_names:
            want.setdefault(q, (token, usage))
    if want:
        ids = sorted(want)
        print("")
        print(f"checking {len(ids):,} existing name items for a missing description")
        missing, consecutive = 0, 0
        for k in range(0, len(ids), 50):
            chunk = ids[k:k + 50]
            try:
                data = api_get({"action": "wbgetentities", "format": "json",
                                "props": "descriptions", "languages": "en",
                                "ids": "|".join(chunk)}, AGENT)
            except Exception as exc:                                   # noqa: BLE001
                print(f"   chunk at {k} failed ({exc}); those items are left alone")
                consecutive += 1
                if consecutive >= GIVE_UP_AFTER:
                    print(f"   {consecutive} chunks failed in a row -- stopping this pass "
                          f"rather than retrying {len(ids) - k - 50:,} more items")
                    break
                continue
            consecutive = 0
            for q, ent in (data.get("entities") or {}).items():
                if "missing" in ent or q not in want:
                    continue
                if (ent.get("descriptions") or {}).get("en"):
                    continue
                token, usage = want[q]
                # ⛔ **A LABEL+DESCRIPTION PAIR ALREADY IN USE MEANS THIS IS A DUPLICATE.**
                #
                # Emma photographed a QuickStatements run refusing these over and over:
                # *"Item [[Q1556775]] already has label 'Sigtryggsson' associated with
                # language code en, using the same description text."* At least 79 in one
                # batch -- Sigtryggsson, Östensson, Naharro, Križić, Olsen.
                #
                # The item genuinely has no description, so the old test said ADD ONE. But
                # label plus description must be unique per language, and that uniqueness is
                # the entire mechanism § *NO descriptions ... the exception is NAME ITEMS*
                # relies on. The add could never succeed: every one of those rows was a
                # guaranteed failure, shipped in a batch.
                #
                # **And the refusal is worth more than the description was.** It says a name
                # item for this string ALREADY EXISTS under another QID, so the two are
                # duplicates and the bearers belong on the established one. A discovery, so
                # it is written out rather than thrown away.
                twin = _twin_holding(token, DESCRIPTION_FOR[usage], q)
                if twin:
                    collisions.append((token, usage, q, twin))
                    continue
                missing += 1
                described.append(f'{q}	Den	"{DESCRIPTION_FOR[usage]}"')
        if described:
            lines.append("")
            lines.append("# " + "=" * 70)
            lines.append("# DESCRIPTIONS on name items that already exist and have none.")
            lines.append("# Label + description must be unique per language, so this is what")
            lines.append("# makes Wikidata refuse a duplicate of a name item already in use.")
            lines.append("# Name items only -- never people.")
            lines.append("# " + "=" * 70)
            lines.extend(described)
        print(f"   {missing:,} of them have no English description; "
              f"{len(ids) - missing:,} already do")
        if collisions:
            out = ROOT / "reports" / "duplicate-name-items-found.tsv"
            with out.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write("token\tusage\tours\talready_holds_the_pair\n")
                for token, usage, ours, twin in sorted(collisions):
                    fh.write(f"{token}\t{usage}\twd:{ours}\twd:{twin}\n")  # wd:Qn (2026-11-29)
            print(f"   {len(collisions):,} are DUPLICATES of an existing name item -- the "
                  f"description was refused, not emitted; see {out.name}")

    # ---- P144 based on, on patronymic items that ALREADY EXIST ---------------------
    #
    # **Ruled 2026-09-05:** the based-on names on patronymics come every time, and go back
    # onto the items already made.
    #
    # The `CREATE` blocks above carry `P144` from today. Every patronymic item minted before
    # 2026-09-05 has none -- including the 38 in `reports/created-name-items.tsv` -- so the
    # identity test the resolution algorithm runs (father's `P735` among the item's `P144`
    # values) fails on all of them. This is the backfill, and it runs every day, so an item
    # that gains an attesting father tomorrow gains the value the day after.
    #
    # **Two sources, because neither knows the other.** The plan holds patronymic tokens whose
    # item already existed on Wikidata; `created-name-items.tsv` holds the ones we made, which
    # the plan cannot know about -- it is built from a download that predates them.
    #
    # **A value already on the item is not re-sent.** QuickStatements would treat it as the
    # same statement, but a batch that says nothing is a batch anyone can read in seconds, and
    # `CLAUDE.md` § *Duplication is deliberate here* means never proposing one by accident.
    backfill = {}
    #: The patronymic items THIS repo created, by QID. A removal is only ever proposed on one of
    #: these -- § *The purpose is to ADD to Wikidata, not to correct it* holds for everybody
    #: else's, and *we can correct stuff we added* is scoped to ours by its own words.
    ours = {}
    for (token, usage), (existing, _action) in plan.items():
        if usage == "patronymic" and (existing or "").strip().startswith("Q"):
            targets = based_on.get(token.casefold())
            if targets:
                backfill.setdefault(existing.strip(), (token, targets))
    created_file = ROOT / "reports" / "created-name-items.tsv"
    if created_file.exists():
        with open(created_file, encoding="utf-8") as fh:
            fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # created-name-items.tsv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(fh, delimiter="\t"):
                if row.get("kind") != "patronymic":
                    continue
                qid = (row.get("qid") or "").strip()
                label_here = (row.get("label") or "")
                targets = based_on.get(label_here.casefold())
                if qid.startswith("Q"):
                    ours[qid] = label_here
                if qid.startswith("Q") and targets:
                    backfill.setdefault(qid, (label_here, targets))
    # Only a name item a universe person bears is edited -- see `editable_sets`.
    backfill = {q: v for q, v in backfill.items() if q in editable_names}
    if backfill:
        ids = sorted(backfill)
        print("")
        print(f"checking {len(ids):,} existing patronymic items for P144 based on and P460")
        claims_of, held, consecutive = {}, 0, 0
        for k in range(0, len(ids), 50):
            chunk = ids[k:k + 50]
            try:
                data = api_get({"action": "wbgetentities", "format": "json",
                                "props": "claims", "ids": "|".join(chunk)}, AGENT)
            except Exception as exc:                                   # noqa: BLE001
                # **Held, never emitted blind.** Without the live read there is no way to tell
                # a value the item already carries from one it lacks, and the whole point of
                # the check is not to propose what is already there.
                held += len(chunk)
                print(f"   chunk at {k} could not be read ({exc}); those items are held")
                consecutive += 1
                if consecutive >= GIVE_UP_AFTER:
                    held += max(0, len(ids) - k - 50)
                    print(f"   {consecutive} chunks failed in a row -- stopping this pass; "
                          f"{held:,} item(s) held in total")
                    break
                continue
            consecutive = 0
            for qid, ent in (data.get("entities") or {}).items():
                if "missing" in ent or qid not in backfill:
                    continue
                claims = ent.get("claims") or {}
                claims_of[qid] = {
                    prop: {st["mainsnak"].get("datavalue", {}).get("value", {}).get("id")
                           for st in claims.get(prop, [])}
                    for prop in (BASED_ON, SAME_AS, INSTANCE_OF)}
        added = [f"{qid}\t{BASED_ON}\t{target}"
                 for qid in ids if qid in claims_of
                 for target in backfill[qid][1]
                 if target not in claims_of[qid][BASED_ON]]
        if added:
            lines.append("")
            lines.append("# " + "=" * 70)
            lines.append("# P144 BASED ON, on patronymic items that already exist and lack it.")
            lines.append("# The given names each patronymic derives from, which is what the")
            lines.append("# resolution rule reads: a bearer gets P5056 when their father's")
            lines.append("# P735 item is among these values. Patronymics only -- never people.")
            lines.append("# " + "=" * 70)
            lines.extend(added)

        # ---- P2976 on the given names, the reverse of every patronymic's P144 (2026-10-03) ----
        # The given names each patronymic is based on: what it holds live plus what this run adds.
        pairs = sorted({(target, qid) for qid in ids if qid in claims_of
                        for target in (claims_of[qid][BASED_ON] | set(backfill[qid][1]))
                        if target})
        givens = sorted({t for t, _q in pairs})
        p2976_of = {}
        for k in range(0, len(givens), 50):
            try:
                data = api_get({"action": "wbgetentities", "format": "json", "props": "claims",
                                "ids": "|".join(givens[k:k + 50])}, AGENT)
            except Exception as exc:                                   # noqa: BLE001
                print(f"   P2976: given names at {k} could not be read ({exc}); held")
                continue
            for qid, ent in (data.get("entities") or {}).items():
                if "missing" not in ent:
                    p2976_of[qid] = {st["mainsnak"].get("datavalue", {}).get("value", {}).get("id")
                                     for st in (ent.get("claims") or {}).get(PATRONYM_FOR, [])}
        reverse = [f"{g}\t{PATRONYM_FOR}\t{q}" for g, q in pairs
                   if g in p2976_of and q not in p2976_of[g]]
        if reverse:
            lines.append("")
            lines.append("# P2976 patronym or matronym for this name, on the given names: the")
            lines.append("# reverse of each patronymic item's P144 (Rasmus -> Rasmusdotter).")
            lines.extend(reverse)
        print(f"P2976 on given names: {len(reverse)} reverse link(s) of {len(pairs)} pair(s)")
        print(f"   {len(added):,} P144 statement(s) to add"
              + (f"; {held:,} item(s) held, the live read failed" if held else ""))

        # ---- P31 culture class, on the patronymic items WE made ---------------------
        #
        # Emma's model on `Q141562457` (2026-09-27): a patronymic item is `P31` its culture as
        # well as `Q110874`. The `CREATE` blocks carry it from 2026-10-02 (`_finer_classes`);
        # this adds it to the ones made before, ours only, and only where it is not live.
        classed = [f"{qid}	{INSTANCE_OF}	{patronymic_culture(ours[qid])}"
                   for qid in ids if qid in claims_of and qid in ours
                   and patronymic_culture(ours[qid])
                   and patronymic_culture(ours[qid]) not in claims_of[qid][INSTANCE_OF]]
        if classed:
            lines.append("")
            lines.append("# P31 culture class (Latin / Scandinavian patronymic) on patronymic")
            lines.append("# items this repo created. Emma's model on Q141562457.")
            lines.extend(classed)
        print(f"   {len(classed):,} P31 culture class(es) to add")

        # ---- P144 REMOVALS: the values the old source rule put on items we made ------
        #
        # See `withdrawn_targets` for the ruling and the mechanism. Three conditions, all
        # required: the item is one we created, the value is on it live, and the plan names
        # that value as withdrawn by the given-name scoping. A value added by hand is in
        # none of the withdrawn lists, so it cannot be reached from here.
        withdrawn = withdrawn_targets()
        removals = [f"-{qid}\t{BASED_ON}\t{value}"
                    for qid in ids if qid in claims_of and qid in ours
                    for value in sorted(withdrawn.get(ours[qid].casefold(), ()))
                    if value in claims_of[qid][BASED_ON]]
        if removals:
            lines.append("")
            lines.append("# " + "=" * 70)
            lines.append("# P144 BASED ON, REMOVED. Reported 2026-09-07 on Q141336969 and")
            lines.append("# Q141290188: neither is based on Junna. The source")
            lines.append("# walk read every word of the father's label, so a farm name could")
            lines.append("# attest a patronymic; namemodel.given_name_run scopes it to his")
            lines.append("# given names. Items this repo created, values it put there.")
            lines.append("# " + "=" * 70)
            lines.extend(removals)
        print(f"   {len(removals):,} P144 statement(s) to remove")

        # ---- P460 said to be the same as -------------------------------------------
        #
        # **Ruled 2026-09-05**, after `Olofsson` `Q141244186` and `Olai` `Q141313056` were
        # linked by hand, both ways: the said-to-be-the-same-as link goes on many of these.
        # One patronymic is written several ways -- `Jonsen`, `Jonson`,
        # `Jonsson`; `Pedersen`, `Pederson`, `Pedersson` -- and each spelling has its own item
        # by § *One name item per USAGE*, so the items need saying to be the same.
        #
        # **The pair has to be ATTESTED, not spelled alike.** Two items are linked only when
        # they share a `P144` source -- the same given-name item, from the fathers in our own
        # tree -- AND have the same stem AND the same gendered suffix. Shared source alone
        # proposed `Jonsdatter` <-> `Johansdotter` and `Jonsdatter` <-> `Jonasdatter`, which
        # are different names that overlap because one father was recorded under both; the
        # stem test removes all three. The gender test keeps `Eriksson` off `Eriksdotter`,
        # which is `P5278` *surname for other gender* and a different claim.
        #
        # **Diacritics fold in the stem test only.** `Jónsson` <-> `Jonsson` is the pair it
        # buys, and `CLAUDE.md` § *A diacritic makes a different name* is about not MERGING
        # two name items or creating the wrong one -- this creates nothing and merges nothing,
        # it says the two are said to be the same, which is what the property is for.
        # Falsified by a ruling that the Icelandic spelling should stand alone.
        #
        # An item created TODAY gets its P460 tomorrow, once the ledger refresh has seen it.
        # That is the ordinary carry-forward, not a gap.
        pairs = []
        for a, b in itertools.combinations([q for q in ids if q in claims_of], 2):
            ta, tb = backfill[a][0], backfill[b][0]
            if _suffix_sex(ta) != _suffix_sex(tb):
                continue
            if _stem_key(ta) != _stem_key(tb):
                continue
            if not (set(backfill[a][1]) & set(backfill[b][1])):
                continue
            for x, y in ((a, b), (b, a)):
                if y not in claims_of[x][SAME_AS]:
                    pairs.append(f"{x}\t{SAME_AS}\t{y}")
        if pairs:
            lines.append("")
            lines.append("# " + "=" * 70)
            lines.append("# P460 SAID TO BE THE SAME AS, between spellings of one patronymic.")
            lines.append("# Both ways, as written by hand on Olofsson and Olai. Only")
            lines.append("# where the two items share a P144 source, a stem and a gendered")
            lines.append("# suffix -- a shared source alone matches Jonsdatter to Johansdotter.")
            lines.append("# " + "=" * 70)
            lines.extend(pairs)
        print(f"   {len(pairs):,} P460 statement(s) to add")

    qid_to_geni = {q: g for g, q in have.items()}
    lines = annotate(lines, lambda t: labels_of.get(qid_to_geni.get(t, t), ""))

    out = ROOT / "reports" / "wikidata-garborg-name-items.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"\nwrote {out.relative_to(ROOT)}: {lines.count('CREATE')} name items "
          f"(cap {NAME_ITEMS_PER_RUN}, {len(held_back)} carried to a later run), "
          f"{linked_now} statements linking an EXISTING person to one, in the same run")
    print(f"{based_on_now} P144 based on statement(s) on the patronymics created, "
          f"from {len(based_on):,} tokens with a resolved derivation")
    if no_based_on:
        # Loud, because a patronymic without its derivation is inert: nothing can ever
        # resolve a bearer to it. It is still created -- the item is what the algorithm
        # needs first -- but the gap is named rather than left to be inferred from a count.
        print(f"   {len(no_based_on)} created WITHOUT a P144: "
              + ", ".join(sorted(no_based_on)))
    for (token, usage), n in sorted(need.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  create  {token:<20} {usage:<12} {n}")
    for (token, usage), n in sorted(ambiguous.items()):
        print(f"  AMBIG   {token:<20} {usage:<12} {n}")


if __name__ == "__main__":
    main()
