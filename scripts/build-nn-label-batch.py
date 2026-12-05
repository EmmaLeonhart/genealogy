"""`NN` belongs in `mul` and nowhere else; the local languages describe the person.

**The model in full.** Where `NN` is on Wikidata and is not somebody's name, or is already the
multi-language label, it is preserved where it is. Where it is in somebody's name but not in
their multi-language label, it is moved there. Even as the local languages are changed to more
specific things, **no local language holds it**: it is the multi-language label only, and the
individual languages carry the more specific names.

Three states, and one of them needs work:

| state | action |
| --- | --- |
| `NN` already in `mul` | preserve — leave it |
| `NN` somewhere that is not a person's label | preserve — not ours |
| `NN` in a person's local-language label | **move it to `mul`, describe the local** |

**`mul` is where the marker lives.** Measured over the store rather than assumed:
`NN` sits in `en` on **1,549** of these 1,588 items and in `mul` on only **278**.
An earlier version of this script emitted `set_label` on `en` with
`"replaces": "NN"` and no `mul` edit at all, which would have erased the only copy
of the marker on 1,271 items.

**Every local language is cleared — fifteen of them, 2,273 labels.**

    en 1549 · nl 671 · cy 25 · be 6 · pl 4 · ru 3 · da 3 · ca 3
    uk 2 · de 2 · nb 1 · sv 1 · pt 1 · it 1 · es 1

A previous version kept `nl`'s 671 on the grounds that a Dutch label had not been
asked for. That was wrong twice over: it left `NN` in a local language, and it
treated "describe it in Dutch" as optional when the instruction is that **no local
language should have it**.

**Long-range relationships count** — grandparents, grandchildren and siblings. So the search
runs **child → parent → spouse** → sibling → grandparent → grandchild.

⛔ **CHILDREN FIRST, THEN PARENTS, THEN SPOUSE — ruled 2026-09-09, and it inverts what this
said.** The order was parent → spouse → child, and `Q141403481` came out **husband of Gölug**
when his daughter was right there: the right English is **`Andreas father of Malin`**. Malin's
own surname is **Andersdotter**, so the child's patronymic states the father's given name
outright, and a marriage says nothing about anybody's name.

⛔ **AND THE PROSE CARRIES THE NAME.** Where `mul` reads `<given> NN` — the given name known and
the surname missing — the given name goes in front of the clause. `father of Malin` throws away
the one thing the record does say.

**And the reach was measured on the synoptic tree, not on one store.** Using one source, either
the Wikidata side or the Geni side, rather than the synoptic tree, is a named failure, and
long-range relationships plausibly contribute far more than they are credited with. The method
was wrong and the check was owed. **The result, for this
population, is that the join adds almost nothing** — and the reason is worth
recording because it bounds the claim rather than settling it:

| | count |
| --- | ---: |
| NN items | 1,588 |
| …carrying a `P2600` Geni.com profile ID at all | **27** |
| …whose Geni profile is in our corpus | **4** |
| Wikidata relatives unnamed on Wikidata but named in Geni | **4** |

These are Wikidata-only people. That is a fact about *this* set, not a reason to
skip the synoptic check next time.

**Nothing emits `remove_label`, because a bot already does it.** The `NN` goes into the
multi-language label first, and the other languages are then overwritten with the descriptive
form. A bot already removes labels that duplicate the multi-language label, so this does not
need to stretch that far.

So the order is **`mul` first, then overwrite the locals**, and any local still
reading `NN` afterwards now *matches* `mul` and the bot clears it. `cy`, `be`, `pl`,
`ru` and `uk` therefore get no edit at all: Slavic and Welsh inflect the name after
the relationship word, so `сын X` with an undeclined X is ungrammatical, a mangled
label is worse than none, and the bot removes the marker without our help. Those
languages are the seven-language item's job, which builds hand-made tables.

`ja` and `zh` are deliberately not written either, for a different reason: the
phrase would come out `Gerard Spencerの娘`, mixing scripts, because the relative's
name has not been transliterated. `CLAUDE.md` § *Labels in seven languages* owns
that and does it agentically, name by name.

**Offline.** Everything is read from `wikidata/items/` through the store index.
**Nothing is executed** — this writes a reviewable batch.

Writes `reports/wikidata-nn-labels.json` and `reports/wikidata-nn-labels.csv`.

    py scripts/build-nn-label-batch.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from genimerge import wikistore  # noqa: E402

STORE = REPO / "wikidata" / "items"
INDEX = REPO / "out" / "wikidata" / "store-index.sqlite3"
SOURCE = REPO / "reports" / "wikidata-nn-items.csv"
OUT_JSON = REPO / "reports" / "wikidata-nn-labels.json"
OUT_CSV = REPO / "reports" / "wikidata-nn-labels.csv"

csv.field_size_limit(10_000_000)

FATHER, MOTHER, SPOUSE, CHILD, SIBLING, SEX = "P22", "P25", "P26", "P40", "P3373", "P21"
SEX_LETTER = {"Q6581097": "M", "Q6581072": "F"}

#: The marker itself. Narrow on purpose: `unknown` and `?` are somebody else's
#: editorial choice and are not ours to move or delete.
NN_LABEL = re.compile(r"^\s*N\.?\s?N\.?\s*$", re.I)

#: A `mul` label that is a GIVEN NAME plus the marker -- `Sigrid NN`, `Andreas NN`. The given
#: name is group 1, and it is the name the prose clause carries: ruled 2026-09-09 on
#: `Q141403481`, where the right English is `Andreas father of Malin` rather than
#: `father of Malin`.
#:
#: ⛔ **DELIBERATELY NOT `NN_LABEL` WITH SOMETHING IN FRONT.** `NN_LABEL` matches a BARE marker
#: and is what says *this person has no name at all*; the two populations get different labels
#: and conflating them would put a name on somebody who has none. A trailing marker only --
#: `NN Garborg` is the other half of the protocol, surname known and given name missing, and it
#: must not match here or the SURNAME would be emitted as though it were a given name.
#: ⛔ **`(\S.*?)`, NOT `(.+?)`.** With `.+?` the padding around a bare `  nn  ` backtracks into
#: a match whose group 1 is a SINGLE SPACE, so a fully unnamed person would be labelled
#: `" father of Malin"` — a leading space and a name from nowhere. Caught by the test that
#: asserts a bare marker yields no name.
GIVEN_WITH_MARKER = re.compile(r"^\s*(\S.*?)\s+N\.?\s?N\.?\s*$", re.I)

#: The MIRROR form: the marker leading a known SURNAME -- `NN Garborg`, `NN Andersson`. The
#: surname is group 1.
#:
#: `docs/rules/names.md` opens the protocol with it -- `mul NN Garborg`, *"marker + the surname,
#: which survives redaction"* -- and `Given NN` is described there as *"the mirror of
#: `NN Garborg`"*. Three forms, one branch: neither half known, the surname known, the given
#: name known. This exists so `needs_mul` can tell all three from an item that has no marker at
#: all, instead of only recognising the bare one and overwriting the other two.
SURNAME_WITH_MARKER = re.compile(r"^\s*N\.?\s?N\.?\s+(\S.*?)\s*$", re.I)

#: Rejects a *relative* as the thing to name somebody by. Wider than `NN_LABEL`,
#: because "mother of unknown" names nobody either.
UNUSABLE = re.compile(r"^\s*(NN|N\.?\s?N\.?|\?+|unknown|anonymous|"
                      r"unnamed|no name|private)\s*$", re.I)

#: **Relationship words by language, keyed by what the SUBJECT is to the relative,
#: then by the subject's sex.** Unknown sex takes the neutral form rather than a
#: guess — inventing a gender to make a label read better is exactly the kind of
#: unrequested normalisation this project refuses.
#:
#: Only Germanic and Romance languages are here, and only ones already holding an
#: `NN`. Both build the phrase with a preposition and leave the following name
#: untouched, so the relative's label drops in verbatim and nothing is declined.
#: Languages that inflect the name are handled by removal instead.
WORDS: dict[str, dict[str, object]] = {
    "en": {"of": "of",
           "child_of": {"M": "son", "F": "daughter", "": "child"},
           "spouse_of": {"M": "husband", "F": "wife", "": "spouse"},
           "parent_of": {"M": "father", "F": "mother", "": "parent"},
           "sibling_of": {"M": "brother", "F": "sister", "": "sibling"},
           "grandchild_of": {"M": "grandson", "F": "granddaughter",
                             "": "grandchild"},
           "grandparent_of": {"M": "grandfather", "F": "grandmother",
                              "": "grandparent"}},
    "nl": {"of": "van",
           "child_of": {"M": "zoon", "F": "dochter", "": "kind"},
           "spouse_of": {"M": "echtgenoot", "F": "echtgenote", "": "partner"},
           "parent_of": {"M": "vader", "F": "moeder", "": "ouder"},
           "sibling_of": {"M": "broer", "F": "zus", "": "broer of zus"},
           "grandchild_of": {"M": "kleinzoon", "F": "kleindochter",
                             "": "kleinkind"},
           "grandparent_of": {"M": "grootvader", "F": "grootmoeder",
                              "": "grootouder"}},
    "de": {"of": "von",
           "child_of": {"M": "Sohn", "F": "Tochter", "": "Kind"},
           "spouse_of": {"M": "Ehemann", "F": "Ehefrau", "": "Ehepartner"},
           "parent_of": {"M": "Vater", "F": "Mutter", "": "Elternteil"},
           "sibling_of": {"M": "Bruder", "F": "Schwester", "": "Geschwister"},
           "grandchild_of": {"M": "Enkel", "F": "Enkelin", "": "Enkelkind"},
           "grandparent_of": {"M": "Großvater", "F": "Großmutter",
                              "": "Großelternteil"}},
    # **Danish and Norwegian take a DIFFERENT preposition depending on the relation**,
    # so `of` may be a dict keyed by relation with a `""` default. Checked 2026-08-18
    # against the generated batch, which had `mor af Harald Kesja`: Danish is `mor til`,
    # and `af` marks origin rather than relation. Danish keeps `af` for the downward
    # relations -- `søn af`, `datter af`, `barnebarn af` -- and takes `til` for the rest.
    #
    # Norwegian is the SAME defect mirrored: a single `til` gave `sønn til`, where
    # Norwegian says `sønn av`. Swedish really does use `till` throughout, which is what
    # made one preposition per language look like it worked.
    "da": {"of": {"": "til", "child_of": "af", "grandchild_of": "af"},
           "child_of": {"M": "søn", "F": "datter", "": "barn"},
           "spouse_of": {"M": "ægtemand", "F": "hustru", "": "ægtefælle"},
           "parent_of": {"M": "far", "F": "mor", "": "forælder"},
           "sibling_of": {"M": "bror", "F": "søster", "": "søskende"},
           "grandchild_of": {"M": "barnebarn", "F": "barnebarn", "": "barnebarn"},
           "grandparent_of": {"M": "bedstefar", "F": "bedstemor",
                              "": "bedsteforælder"}},
    "sv": {"of": "till",
           "child_of": {"M": "son", "F": "dotter", "": "barn"},
           "spouse_of": {"M": "make", "F": "maka", "": "make eller maka"},
           "parent_of": {"M": "far", "F": "mor", "": "förälder"},
           "sibling_of": {"M": "bror", "F": "syster", "": "syskon"},
           "grandchild_of": {"M": "barnbarn", "F": "barnbarn", "": "barnbarn"},
           "grandparent_of": {"M": "morfar eller farfar",
                              "F": "mormor eller farmor",
                              "": "mor- eller farförälder"}},
    "nb": {"of": {"": "til", "child_of": "av", "grandchild_of": "av"},
           "child_of": {"M": "sønn", "F": "datter", "": "barn"},
           "spouse_of": {"M": "ektemann", "F": "hustru", "": "ektefelle"},
           "parent_of": {"M": "far", "F": "mor", "": "forelder"},
           "sibling_of": {"M": "bror", "F": "søster", "": "søsken"},
           "grandchild_of": {"M": "barnebarn", "F": "barnebarn", "": "barnebarn"},
           "grandparent_of": {"M": "bestefar", "F": "bestemor",
                              "": "besteforelder"}},
    # **French, added 2026-08-31**, having simply been missing rather than excluded. Slavic and
    # Welsh are out because they inflect the name after the relationship word, and French
    # does not --
    # `fille de Arne Garborg` leaves the name exactly as it stands, the same as Spanish and
    # Italian, which are both here.
    #
    # `de` elides before a vowel (`fils d'Arne`), which `_of` below handles rather than the
    # table, because the elision depends on the NAME and not on the relationship.
    "fr": {"of": "de",
           "child_of": {"M": "fils", "F": "fille", "": "enfant"},
           "spouse_of": {"M": "époux", "F": "épouse", "": "conjoint"},
           "parent_of": {"M": "père", "F": "mère", "": "parent"},
           "sibling_of": {"M": "frère", "F": "sœur", "": "frère ou sœur"},
           "grandchild_of": {"M": "petit-fils", "F": "petite-fille",
                             "": "petit-enfant"},
           "grandparent_of": {"M": "grand-père", "F": "grand-mère",
                              "": "grand-parent"}},
    "es": {"of": "de",
           "child_of": {"M": "hijo", "F": "hija", "": "hijo o hija"},
           "spouse_of": {"M": "esposo", "F": "esposa", "": "cónyuge"},
           "parent_of": {"M": "padre", "F": "madre", "": "progenitor"},
           "sibling_of": {"M": "hermano", "F": "hermana",
                          "": "hermano o hermana"},
           "grandchild_of": {"M": "nieto", "F": "nieta", "": "nieto o nieta"},
           "grandparent_of": {"M": "abuelo", "F": "abuela",
                              "": "abuelo o abuela"}},
    "pt": {"of": "de",
           "child_of": {"M": "filho", "F": "filha", "": "filho ou filha"},
           "spouse_of": {"M": "marido", "F": "esposa", "": "cônjuge"},
           "parent_of": {"M": "pai", "F": "mãe", "": "progenitor"},
           "sibling_of": {"M": "irmão", "F": "irmã", "": "irmão ou irmã"},
           "grandchild_of": {"M": "neto", "F": "neta", "": "neto ou neta"},
           "grandparent_of": {"M": "avô", "F": "avó", "": "avô ou avó"}},
    "it": {"of": "di",
           "child_of": {"M": "figlio", "F": "figlia", "": "figlio o figlia"},
           "spouse_of": {"M": "marito", "F": "moglie", "": "coniuge"},
           "parent_of": {"M": "padre", "F": "madre", "": "genitore"},
           "sibling_of": {"M": "fratello", "F": "sorella",
                          "": "fratello o sorella"},
           "grandchild_of": {"M": "nipote", "F": "nipote", "": "nipote"},
           "grandparent_of": {"M": "nonno", "F": "nonna", "": "nonno o nonna"}},
    "ca": {"of": "de",
           "child_of": {"M": "fill", "F": "filla", "": "fill o filla"},
           "spouse_of": {"M": "marit", "F": "esposa", "": "cònjuge"},
           "parent_of": {"M": "pare", "F": "mare", "": "progenitor"},
           "sibling_of": {"M": "germà", "F": "germana", "": "germà o germana"},
           "grandchild_of": {"M": "nét", "F": "néta", "": "nét o néta"},
           "grandparent_of": {"M": "avi", "F": "àvia", "": "avi o àvia"}},
}

#: `en` is written on every item, not only where it already held `NN`: it is the
#: language a reader is most likely to have, and an item whose only label is `NN`
#: in `mul` cannot be found. Other languages are touched only where they carry the
#: marker already.
ALWAYS = ("en",)



def _starts_with_vowel(name):
    """True when the first letter is a vowel, accents and all.

    **Written after getting it wrong once.** The first version tested
    `other[:1] in "AEIOUaeiouÀ-ÅÈ-ËÒ-Ö"`, which is a plain string: `À-Å` is three literal
    characters, not a range, so `É` failed and `fille de Éivind` came out unelided while
    `fils d'Arne` worked. Stripping the accent and testing the base letter has no ranges in it
    to get wrong.
    """
    import unicodedata
    if not name:
        return False
    base = unicodedata.normalize("NFD", name[0])[0]
    # **`Ø` and `Æ` do not decompose** -- they are letters in their own right rather
    # than accented forms, so NFD leaves them untouched and `de Øystein` came out unelided.
    # They are vowels, and Norwegian names are common in this corpus.
    return base in "AEIOUaeiou" or base in "ØøÆæ"

from namemodel import lead_with_given_name  # noqa: E402


def _join(word, joiner, other):
    """`"fille de Arne"` -- but `"fils d'Arne"`, because French elides `de` before a vowel.

    **Added with French, 2026-08-31.** The elision depends on the NAME rather than on the
    relationship, so it cannot live in the `WORDS` table beside `de`; every other language here
    joins with a plain space and is untouched. `h` is deliberately NOT treated as a vowel: French
    distinguishes aspirate from mute `h` and nothing in a Geni name says which, so `de Henri`
    stands rather than being guessed at.
    """
    if joiner == "de" and _starts_with_vowel(other):
        return f"{word} d'{other}"
    return f"{word} {joiner} {other}"



def known_given_name(row, labels):
    """The person's own given name, where the record holds one, else `""`.

    ⛔ **ONLY FROM A LABEL THAT IS A NAME.** The prose forms this script itself writes --
    `husband of Gölug`, `daughter of X` -- are descriptions, not names, and reading one back as
    a given name would put a relative's name on the wrong person, which `CLAUDE.md`
    § *A NAME FIELD THAT NAMES A RELATIVE IS NOT A NAME* records as a live defect elsewhere.
    So a label is only read when it already carries the marker: `Andreas NN` yields `Andreas`,
    and nothing else yields anything.

    The `geni_id` column is the other source and it is deliberately not used here: our own tree
    is where a given name would come from, and joining to it is a different job from this one.
    Only 27 of the 1,588 carry a `P2600` at all, so it would answer for almost none of them.
    """
    for value in labels.values():
        text = ((value or {}).get("value") or "").strip()
        match = GIVEN_WITH_MARKER.match(text)
        if match:
            return match.group(1).strip()
    return ""

def main() -> int:
    rows = list(csv.DictReader((ln[3:] if ln.startswith("wd:Q") else ln for ln in SOURCE.open(encoding="utf-8", newline=""))))  # stored wd:Qn (2026-11-29)
    qids = [r["qid"] for r in rows]
    print(f"{len(qids):,} items labelled NN", flush=True)

    def targets(entity: dict, prop: str) -> list[str]:
        out = []
        for claim in (entity.get("claims") or {}).get(prop, []):
            snak = claim.get("mainsnak") or {}
            if snak.get("snaktype") != "value":
                continue
            value = (snak.get("datavalue") or {}).get("value")
            if isinstance(value, dict) and value.get("id"):
                out.append(value["id"])
        return out

    with wikistore.StoreReader(STORE, INDEX) as reader:
        items = reader.entities(qids)

        # First hop: everyone directly related. Second hop: their parents and
        # children, which is where grandparents and grandchildren come from.
        first: set[str] = set()
        for q in qids:
            for prop in (FATHER, MOTHER, SPOUSE, CHILD, SIBLING):
                first |= set(targets(items.get(q, {}), prop))
        first -= set(qids)
        near = reader.entities(sorted(first))
        print(f"{len(near):,} direct relatives read", flush=True)

        second: set[str] = set()
        for q in sorted(first):
            for prop in (FATHER, MOTHER, CHILD):
                second |= set(targets(near.get(q, {}), prop))
        second -= set(qids) | first
        far = reader.entities(sorted(second))
        print(f"{len(far):,} second-hop relatives read", flush=True)

    def label_of(qid: str) -> str:
        entity = near.get(qid) or far.get(qid) or items.get(qid) or {}
        labels = entity.get("labels") or {}
        for lang in ("en", "mul"):
            if lang in labels:
                return (labels[lang] or {}).get("value", "") or ""
        return ""

    def named(qid: str) -> str:
        """The relative's name, or `''` if they have none worth naming anyone by."""
        text = label_of(qid)
        return "" if not text or UNUSABLE.match(text) else text

    def sex_of(ent: dict) -> str:
        for claim in (ent.get("claims") or {}).get(SEX, []):
            value = (claim.get("mainsnak", {}).get("datavalue") or {}).get("value", {})
            if isinstance(value, dict):
                return SEX_LETTER.get(value.get("id"), "")
        return ""

    def nearest(qid: str) -> tuple[str, str, str]:
        """`(relation, relative_qid, relative_name)` for the nearest named one.

        ⛔ **FATHER, MOTHER, SPOUSE, CHILD — ruled 2026-09-15, and it supersedes the
        2026-09-09 child-first order that stood here.** Written out by Emma as a list, with the
        reason attached:

            Father
            Mother
            Spouse
            Child

        > *"Reason is that child and spouse both can mean multiple people. Parents are the most
        > stable identifiers. Father is generally most stable"*

        **The superseded argument was not wrong, it was narrower.** 2026-09-09 put children
        first because `Q141403481` came out *husband of Gölug* when his daughter Malin was
        sitting there, and Malin's own surname **Andersdotter** states her father's given name
        outright. That is true of a patronymic child and it is the best case for the rule;
        `CLAUDE.md` § *Corrections outrank what they correct* settles which one is current.

        **The new reason is about CARDINALITY, which the old one never addressed.** A person has
        at most one father and one mother, and may have any number of children and spouses — so
        *father of Malin* identifies a man only if Malin is his only child, while *son of Anna*
        identifies its subject however many siblings he has. A description whose distinguishing
        term is itself ambiguous does not distinguish, and this emitter writes the label a
        reader sees before anything else.

        **Father before mother inside the parent step**, which `CLAUDE.md` § *A patronymic is
        `P5056` … with `P144` pointing at the father* already implies and which is Emma's
        first sentence on the issue: *"NN people with a mother and a father always get it from
        their father"*. `FATHER` was already ordered before `MOTHER` here; it is now the ruled
        behaviour rather than an accident of how the tuple was typed.

        This also ends a drift § *A GUARD IN ONE EMITTER IS NOT A GUARD* predicts: there are
        three emitters of these descriptions and they disagreed.
        `build-garborg-day.describe_all` has had parent -> spouse -> child since 2026-09-07 and
        `build-orderlife-batch._describe_from_relatives` likewise; only this one was inverted.
        All three now say the same thing.

        So: father, mother, spouse, child, sibling, then the long-range pair.
        """
        ent = items.get(qid, {})
        for key, candidates in (
            ("child_of", targets(ent, FATHER) + targets(ent, MOTHER)),
            ("spouse_of", targets(ent, SPOUSE)),
            ("parent_of", targets(ent, CHILD)),
            ("sibling_of", targets(ent, SIBLING)),
        ):
            for target in candidates:
                text = named(target)
                if text:
                    return key, target, text
        # **The long-range pass.** Two hops up is a grandparent,
        # two hops down a grandchild. Computed, because Wikidata has no
        # grandparent property.
        for key, up, down in (("grandchild_of", (FATHER, MOTHER), (FATHER, MOTHER)),
                              ("grandparent_of", (CHILD,), (CHILD,))):
            for step in (t for p in up for t in targets(ent, p)):
                for target in (t for p in down
                               for t in targets(near.get(step, {}), p)):
                    text = named(target)
                    if text:
                        return key, target, text
        return "", "", ""

    edits, out_rows = [], []
    preserved = described = unnameable = 0

    for row in rows:
        qid = row["qid"]
        ent = items.get(qid, {})
        sex = sex_of(ent)
        labels = ent.get("labels") or {}

        def value(lang: str) -> str:
            return ((labels.get(lang) or {}).get("value") or "").strip()

        relation, via, other = nearest(qid)
        if not relation:
            unnameable += 1

        # --- preserve: NN into `mul`, and it lands first -----------------------
        # ⛔ **ALL THREE MARKER FORMS COUNT AS ALREADY-PRESERVED, AND ONLY THE BARE ONE DID.**
        # `NN_LABEL` matches a bare marker, so `needs_mul` read `Andreas NN` and `NN Garborg` as
        # *no marker present* and emitted `mul = "NN"` over them -- flattening the known half of
        # somebody's name to nothing, as a `change` edit with `replaces` set.
        #
        # The spec has three forms and they are one branch: `NN Garborg` is marker plus the
        # surname *"which survives redaction"*, `Given NN` is *"the mirror of `NN Garborg`"*
        # with the halves swapped, and a bare `NN` is neither half known. Preserving the marker
        # cannot mean destroying the name it is attached to.
        #
        # **Latent rather than live when it was found**, and that was measured rather than
        # assumed: of the 1,588 items, 1,307 carry no `mul` at all, 278 are already a bare `NN`,
        # 3 read `?` or `unknown`, and **zero** carry either informative form. So this fixes a
        # trap rather than a live loss -- and the population is recomputed every run.
        already = value("mul")
        holds_marker = bool(NN_LABEL.match(already)
                            or GIVEN_WITH_MARKER.match(already)
                            or SURNAME_WITH_MARKER.match(already))
        needs_mul = not holds_marker

        # ⛔ **THE MARKER GOES IN THE SLOT THAT IS UNKNOWN, NOT ON ITS OWN.** A bare `NN` is the
        # form for a person NEITHER of whose halves is known, and writing it for somebody whose
        # given name we hold throws that name away -- which is exactly what happened on
        # `Q141403481`: the mul had to be set to `Andreas NN` BY HAND because this emitted a
        # bare marker and nothing else ever wrote the informative form.
        #
        # `docs/rules/names.md`: `mul NN Garborg` is *"marker + the surname, which survives
        # redaction"*, and `Given NN` is *"the mirror"* of it. So where a given name is on the
        # record, the marker takes the surname's place beside it.
        marker_form = "NN"
        given = known_given_name(row, labels)
        if given:
            marker_form = "%s NN" % given
        if needs_mul:
            preserved += 1
            edits.append({
                "id": f"nn_preserve:{qid}",
                "type": "set_label",
                "source": "move the NN marker into the multilingual label",
                "subject": {"qid": qid, "geni_id": row.get("geni_id") or None},
                "requires": [],
                "label": {"language": "mul", "value": marker_form},
                "kind": "add" if not value("mul") else "change",
                "replaces": value("mul"),
                "note": ("NN is nomen nescio and belongs in `mul` alone. Every "
                         "local-language copy is cleared below, so this has to "
                         "land first."),
            })
        depends = [f"nn_preserve:{qid}"] if needs_mul else []

        # --- clear every local language that holds NN --------------------------
        holders = sorted(
            lang for lang, val in labels.items()
            if lang != "mul" and NN_LABEL.match((val or {}).get("value") or "")
        )
        touched: set[str] = set()
        for lang in sorted(set(holders) | set(ALWAYS)):
            if lang == "mul":
                continue
            current = value(lang)
            holds_nn = bool(NN_LABEL.match(current))
            if current and not holds_nn:
                continue          # a real label here; not ours to touch
            words = WORDS.get(lang)
            if words and relation:
                described += 1
                touched.add(lang)
                table = words[relation]
                word = table.get(sex) or table[""]
                # `of` is a plain string for most languages and a per-relation dict for
                # the ones where the preposition depends on which way the relation runs.
                joiner = words["of"]
                if isinstance(joiner, dict):
                    joiner = joiner.get(relation, joiner[""])
                # ⛔ **THE PROSE CARRIES THE NAME WHERE THERE IS ONE.** Ruled 2026-09-09 on
                # `Q141403481`: the right English is **`Andreas father of Malin`**, not
                # `father of Malin`. His given name is KNOWN and only the surname is missing,
                # so a bare relationship clause throws away the one thing the record does say.
                #
                # `mul` is where that name lives — § *`mul` GETS THE MARKER; EVERY OTHER
                # LANGUAGE GETS PROSE* writes `Sigrid NN` there, given name plus the marker in
                # the slot that is unknown. Stripping the marker off it gives the given name
                # back, and a `mul` that is a bare `NN` gives nothing, which is the fully
                # unnamed person and leaves the clause alone.
                #
                # **Name FIRST is safe across this table and only this table.** All eleven
                # languages here are European and place an apposition ahead of the clause —
                # `Andreas father of Malin`, `Andreas Vater von Malin`. There is no CJK in
                # `WORDS`, so the Japanese word-order question this would otherwise raise
                # cannot arise: `…の父アンドレアス` puts the name last, and nothing here emits it.
                clause = _join(word, joiner, other)
                known = GIVEN_WITH_MARKER.match(value("mul") or "")
                if known:
                    # ⛔ **THE MODEL PUTS THE NAME IN, NOT THIS FILE.** Ruled 2026-09-21
                    # after the same rule was found missing from `describe_all` in
                    # `build-garborg-day` -- § *A GUARD IN ONE EMITTER IS NOT A GUARD*, so
                    # both emitters now call one function and cannot drift apart again. The
                    # separator moved with it: a comma, `Tora, mother of …`, replacing the
                    # bare space this line used to write.
                    clause = lead_with_given_name(known.group(1).strip(), clause, lang)
                edits.append({
                    "id": f"nn_label:{qid}:{lang}",
                    "type": "set_label",
                    "source": "relationship label from the nearest named relative",
                    "subject": {"qid": qid, "geni_id": row.get("geni_id") or None},
                    "requires": depends,
                    "label": {"language": lang,
                              "value": clause},
                    "replaces": current,
                    "kind": "change" if current else "add",
                    "via": {"qid": via, "relation": relation},
                })

        out_rows.append([qid, row.get("geni_id", ""), sex, relation, via, other,
                         "|".join(holders), "|".join(sorted(touched)),
                         "yes" if needs_mul else "already"])

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import qns  # wd:Qn (2026-11-29)
    OUT_JSON.write_text(json.dumps(qns.stored(edits), ensure_ascii=False, indent=2),
                        encoding="utf-8")
    with OUT_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["qid", "geni_id", "sex", "relation", "via_qid",
                         "via_name", "languages_holding_nn", "languages_changed",
                         "mul_needed"])
        # wd:Qn: every stored Q carries its namespace (2026-11-29)
        writer.writerows([("wd:" + v) if i in (0, 4) and str(v)[:1] == "Q" and str(v)[1:].isdigit() else v for i, v in enumerate(r)] for r in out_rows)

    print(f"\nwrote {OUT_JSON} ({len(edits):,} edits) and {OUT_CSV}")
    print(f"  {preserved:,} move NN into `mul`; the rest already had it there")
    print(f"  {described:,} descriptive labels across {len(WORDS)} languages")
    print("  no remove_label emitted: a bot clears locals that match `mul`")
    print(f"  {unnameable:,} have no named relative at any distance — `mul` only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
