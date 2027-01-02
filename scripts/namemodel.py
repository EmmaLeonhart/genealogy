"""Split a Norwegian name into the properties `name modelling.txt` asks for.

Ruled 2026-08-24 on the Garborg batches: the names are to be modelled properly, which
they were not. The batches carried labels and no `P735`, `P734` or `P5056` at all.

**The model, from `name modelling.txt`, not invented here:**

    P735  given name            first token, + P1545 ordinal 1
                                                + P7452 -> Q3409033 usual forename
    P735  given name            later tokens, + P1545 ordinal n
                                              + P3831 -> Q245025 middle name
    P5056 patronym or matronym  a -sen/-son/-datter token, its own property
                                and NOT a P735 with a qualifier
    P734  family name           the last token

`CLAUDE.md`: *"A middle name is a given name after the first that is NOT a
patronymic."* So the order of the tests matters — patronymic first, then position.

**Both fields, always — and that means READING the fields.** Until 2026-08-24 this
module took `label_en`, a rendered display string, and guessed by whitespace position.
It was caught in review: name objects are resolved from the fields, not by choosing which
name field to use as a source of the label. The GEDCOM fields are in
`reports/display-names.csv` — `givn`, `surn`, `nick`, `marnm` — and the label is a
separate output that happens to describe the same person.

What positional parsing got wrong, on four real people:

* `surn` is **recorded**; the parser inferred it as "the last token unless it looks
  patronymic". Agreeing by luck is not the same as reading it.
* `Stine "Stena" Eivindsdatter` → *Stena* came out a second given name carrying
  `P1545` *series ordinal* 2 and `P3831` → `Q245025` *middle name*. It is a nickname.
* `marnm` was never read at all, so Stena's *Jacobson* and Inger Marie's *Ronneberg*
  did not exist to the model.

**Ruled 2026-08-24.** A quoted token inside `givn` becomes `P1449`
*nickname*. A `_MARNM` becomes a **second** `P734` *family name*, emitted only where it
differs from `surn` and where `surn` is actually populated.

**Sex screens the ROLE, not the statement.** The first ruling was that sex is not a screen;
it was corrected on seeing a man carry `Q28418670` *married name*, since a married name on a
man ontologically means something more like an adopted surname, and should not carry the
married-name role. So a man still gets the second `P734`; it simply carries no
`P3831` role. Not `Q118383793` *adoptive name* either — in this material the second
surname is usually a **farm name** taken by residence, and `Q141169072` is the case:
*Ådne Olsen Grøtheim* became *Ådne Olsen Garborg* by moving to the Garborg farm.

**CJK stays out of scope and is a known hazard.** `CLAUDE.md` records `SURN` holding a
place name (`陳郡陽夏`) while `_MARNM` held the real clan name. Reading `surn` as a
surname is right for this material and is not established corpus-wide.

**Nothing is guessed.** A token's item comes from `reports/name-item-plan.csv`, which
carries `existing_qid` where Wikidata already has one and `create` where it does not.
A token the plan calls `AMBIGUOUS` is **emitted as a note and never as a statement** —
that is the `Maria` case, where nine items exist and only the person's sex separates
the two that matter.
"""
from __future__ import annotations

import csv
import re
import unicodedata
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: `CLAUDE.md` § Wikidata properties and items. Written out so a reader never meets
#: a bare Q-number.
GIVEN_NAME = "P735"          # given name
FAMILY_NAME = "P734"         # family name
PATRONYM = "P5056"           # patronym or matronym
SERIES_ORDINAL = "P1545"     # series ordinal


#: Qualifier properties whose value is a STRING and must therefore be quoted in QuickStatements.
#: `P1545` *series ordinal* is the only one the name model emits; everything else it qualifies
#: with is an item.
STRING_QUALIFIERS = (SERIES_ORDINAL,)


def qualifier_value(prop, value):
    """A qualifier value as QuickStatements needs it written.

    ⛔ **A GUARD IN ONE EMITTER IS NOT A GUARD, AND THIS IS THAT RULE'S OWN BUG.**
    `CLAUDE.md` says it in as many words -- *there are two emitters; rules live in `namemodel`* --
    and the quoting lived in only one of them. `build-garborg-day.py` wrote
    `P1545<TAB>"2"`; `build-garborg-name-items.py` wrote the qualifiers raw and produced

        Q141457280	P735	LAST	P1545	2	P3831	Q245025	S2600	"6000000007367715355"

    **One unquoted character broke the whole batch.** `qs_v1` refuses `2` as a value, so
    `qs_v1.parse` failed on the FILE, so `split-daily-batch.py` raised before writing anything --
    and the auto/manual split silently stopped updating, leaving the scheduled run sending a
    stale file. A parse error in one line of 3,482 took out the whole day's composition.

    Idempotent: a value already quoted is returned untouched, so a caller that used to quote can
    route through here without doubling up.
    """
    v = str(value)
    if prop not in STRING_QUALIFIERS:
        return v
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v
    return '"' + v + '"'

PREFERRED_REASON = "P7452"   # reason for preferred rank
USUAL_FORENAME = "Q3409033"  # usual forename
HAS_ROLE = "P3831"           # object of statement has role
MIDDLE_NAME = "Q245025"      # middle name
PATRONYMIC_CLASS = "Q110874"  # patronymic
NICKNAME = "P1449"           # nickname
BIRTH_NAME_ROLE = "Q2507958"   # birth name
MARRIED_NAME_ROLE = "Q28418670"  # married name

#: ⛔ **A PERSON WITH MORE THAN ONE PATRONYMIC CARRIES ITS CULTURE AS A ROLE.** Emma's hand
#: model on `Q141562457` *Johan Erici Ersson Spak* (2026-09-27): each `P5056` keeps `P144` the
#: father and adds `P3831` *object has role*, `Erici` -> `Q141584748` *Latin patronymic*,
#: `Ersson` -> `Q141584760` *Scandinavian patronymic*; both classes are `P279` `Q110874`, and
#: each patronymic item is `P31` both `Q110874` and its class. A form of any other culture
#: gets no role: no class item exists for it. See `patronymic_culture`.
#: Latin genitives that are ALSO vernacular given names (census 2026-09-25,
#: `reports/name-rule-census/latin_vernacular.csv`): only these read as a given name when they
#: stand among vernacular names in `GIVN`. Folded.
LATIN_FORMS_USED_AS_GIVEN = {"olai", "nicolai", "olavi"}

#: Contracted Scandinavian patronymic stems and the father's given names they come from.
CONTRACTED_PATRONYMIC_STEMS = {"er": {"erik", "eric", "erick", "erich", "ericu"}}

LATIN_PATRONYMIC_ROLE = "Q141584748"         # Latin patronymic
SCANDINAVIAN_PATRONYMIC_ROLE = "Q141584760"  # Scandinavian patronymic
SCANDINAVIAN_PATRONYMIC = re.compile(
    r".+?(sen|son|sson|søn|sønn|datter|dotter|d[oó]ttir|s(?:dtr|d|dr|dt|dtt|dttr))\.?$", re.I)

#: `-sen`, `-son`, `-sson`, `-datter`, `-sdatter`. On the Norwegian material the daughter
#: and son forms are the same thing — one category, not two.
#: **`dotter` is the Swedish form and was missing.** `datter` is Norwegian and Danish;
#: `-dotter` is Swedish and means the same thing. Leaving it out classified **60,085 people**
#: as carrying a family name -- `Johansdotter` 5,612 bearers, `Andersdotter` 5,472,
#: `Olofsdotter` 3,157, `Nilsdotter` 2,868 -- when every one is a patronymic.
#:
#: The disagreement was internal: `scripts/build-name-item-batch.py`'s `RELIABLE_PATRONYMIC`
#: has listed `dotter` and `sdotter` all along, so the plan builder and the classifier have
#: been reading the same token two different ways. Found because `PATRONYMIC_PARTS` below
#: included it and this did not, and the father test disagreed with itself on
#: `Jakobsdotter`.
#: **The diagnosis of the whole class of defect, 2026-09-04.** There is no standardised
#: representation of patronymics in this data, which is what drove the positional parsing —
#: and names should not be parsed positionally. The patronymic problem is fixed by parsing
#: patronymics: they are simple, and GEDCOM merely represents them badly. `x-son`, `x-sen`,
#: `bin x`, `ap x`, `ben x`, `bar x`, `fitz x`, `ferch x` — the forms are numerous and, for the
#: most part, extremely regular.
#:
#: **Measured over 5,416,925 name tokens**, which is what decides what is on this list:
#: `-son` 187,432 · `-sen` 162,015 · `-dotter` 106,075 · `-datter` 105,351 · `-dtr` 15,849 ·
#: `-søn` 2,072 · `-dóttir` 1,424 · `-ović` 961 · `-wicz` 873 · `-ovna/-evna` 198 ·
#: `-ovich/-evich` 186 · `-sønn` 118.
#:
#: **Three the census caught and this refuses**, because they are inherited surnames here rather
#: than live patronymics: `-es` 76,975 (`Jones`, `Alcides`), `-ez` 29,929 (`Ramirez`, `Perez`)
#: and `-ian` 9,800, which is mostly `Christian` and `Sebastian` — given names.
PATRONYMIC = re.compile(
    r".+?("
    r"sen|son|sson|søn|sønn|"                 # Scandinavian male
    r"datter|sdatter|dotter|sdotter|"          # Scandinavian female
    r"d[oó]ttir|"                              # Icelandic
    r"s(?:dtr|d|dr|dt|dtt|dttr)|"              # the abbreviations, genitive kept
    r"npoika|ntyt[äa]r|"                      # Finnish, genitive n -- see FINNISH_PATRONYMIC
    r"s?zoon|s?[dt]ochter|"                    # Dutch/German -- see DUTCH_PATRONYMIC
    r"[oe]vich|[oe]vna|[oe]vi[cć]|wicz|"       # Slavic -- see the note on -ević below
    # Added 2026-09-28 from the catalogue (`reports/patronymic-forms-catalogue.csv`): the French
    # spelling `-ovitch`/`-evitch` (`Alexandrovitch` 43) and `-slavich` (`Yaroslavich` 31); and the
    # Dutch abbreviation `-sz` (`Jansz` 98, `Jacobsz` 44, `Pietersz` 37), only after a consonant,
    # never after a vowel: Polish given names (`Tomasz`, `Łukasz`) and Hungarian, Polish and Yiddish
    # surnames (`Kárász`, `Kalisz`, `Klepfisz`) end the same way. `Cornelisz`, `Claesz` are missed.
    r"[oe]vitch|slavich|(?<=[bdfgkmnprtvw])sz"
    r")\.?$", re.I)

#: **A standalone token that makes the NEXT token a patronymic.** These are the named forms
#: that carry no suffix at all — the name is the father's, and a particle in
#: front says so. Measured: `ap` 6,702 · `verch` 1,881 · `ben` 1,558 · `bin` 1,477 · `ab` 1,261 ·
#: `ferch` 1,234 · `ibn` 865 · `bint` 465 · `bat` 342 · `bar` 315 · `ua`/`uí`/`ní`/`nic` 161.
#:
#: **`Mac`, `Mc`, `Fitz` and `O'` are deliberately NOT here**, though `fitz x` is on the list.
#: In this corpus they are ATTACHED and inherited — `MacKinnon`, `McIntosh`, `Fitzalan`,
#: `O'Neill`, 9,670 occurrences and not one of them a separate token. They are surnames by the
#: time they reach us; treating them as live patronymics would put a `P5056` on people whose
#: great-grandfather is the one it names. A SEPARATE `Fitz` token does occur (159, `Fitz Hugh`,
#: `fitz Richard`, catalogue of 2026-09-28) and is a particle like `ap`; the attached `Fitzalan` is not.
#: **The DAUGHTER forms alone**, which is a narrower question than `PATRONYMIC` and answers a
#: different one: *can this token possibly be a married name?* It cannot. A woman takes her
#: husband's name, and no husband is called `-dotter`.
#:
#: **`Q136376387` was raised on 2026-09-04 as the worked case, and its `mul` reads
#: `Ebba Kristina Siöblad`.** Ours read
#: `Ebba Kristina Carlsdotter`: her record is `Ebba Kristina /Siöblad/` with
#: `_MARNM Carlsdotter`, and § *The MARRIED name is the real name* flipped the `_MARNM` into
#: the primary label. But `Carlsdotter` is her PATRONYMIC -- her father is Carl -- mis-filed
#: in the married-name field, so the flip replaced a real surname with a daughter-of form and
#: then `ja`/`zh`/`ko` were transliterated from it.
#:
#: **`CLAUDE.md` already says the field cannot be trusted alone:** *"`_MARNM` is not reliably a
#: married name… 43% are the only surname on the record because `SURN` is empty, and the 25%
#: that differ are 53% male."* This is the part of that which is decidable by FORM, per
#: § *PARSE PATRONYMICS BY FORM*, and nothing else about `_MARNM` is touched.
#:
#: **Measured over `reports/display-names.csv`: 16,277 people carry a daughter-form `_MARNM`,
#: and on 2,483 of them it REPLACES a real `SURN` in the label** -- `Anna Rehnberg` becoming
#: `Anna Abrahamsdotter`, `Ranveg Lunde` becoming `Ranveg Mikkelsdatter`, `Brita Stina
#: Johansson` becoming `Brita Stina Larsdotter`. The other 13,794 have an empty `SURN`, so the
#: flip changed nothing and they are unaffected either way.
#:
#: **The male forms are deliberately NOT here.** A Swedish woman marrying a man called
#: `Petersson` does take `Petersson`, so `-son` in `_MARNM` is genuinely ambiguous and stays
#: with `patronymic_or_surname`, which has the father's name to go on. Only the daughter forms
#: are impossible.
#: **`-tytär` joins the daughter forms for the same reason `-datter` is here**: a woman takes her
#: husband's name and no husband is called *daughter of*, so the form is impossible as a married
#: name. `-poika` is deliberately absent, exactly as `-son` is -- a Finnish woman marrying a man
#: called `Juhonpoika` does take it.
DAUGHTER_PATRONYMIC = re.compile(
    r".+?(?:s(?:datter|dotter|d[oó]ttir|dtr|dt|dtt|dttr|dr|d)|ntyt[äa]r|s?[dt]ochter)\.?$", re.I)


#: ⛔ **AN ABBREVIATED PATRONYMIC IS NEVER A NAME OBJECT AND NEVER A LABEL.** Ruled 2026-09-15:
#: *"Feminine patronymic abbreviations like "Olsdtr." really should at this point be only present
#: at all in the "subject named as" in the geni id."*
#:
#: **`P1810` is the one place it belongs**, and it gets there on its own: `named_as()` takes
#: Geni's `display_name` verbatim, so the abbreviated form is preserved there without anything
#: having to allow it. Every OTHER destination -- the `mul` label, `P735`, `P734`, `P5056`, and
#: above all a created name ITEM -- takes the expanded form or nothing.
#:
#: **298 abbreviated tokens were planned as name items** when this was measured over
#: `reports/name-item-plan.csv`: `Olsdtr` with 152 bearers, `Olsdtr.` with 136, `Larsdtr.`,
#: `Hansdtr`, `Andersdtr`. A name item is permanent and its label IS its identity, so an item
#: called `Olsdtr` is a wrong thing that other people then link to. § *it's better to create no
#: name object than a bad one*, and § *There's effectively zero cost for not creating one*.
#:
#: **108 of them were classified `given` and 41 `family`**, which is worse than the abbreviation:
#: `Olsdtr` is not a given name in any register, so those rows were a parse failure wearing a
#: plausible label. Refusing the FORM at `classify_fields` kills all three usages at once.
#:
#: This is deliberately NOT `PATRONYMIC` or `DAUGHTER_PATRONYMIC`. Those answer *is this token a
#: patronymic* and must keep matching the abbreviations -- `patronymic_or_surname` and the
#: `_MARNM` rule both depend on it. This answers a different question: *may this exact string be
#: written down as a name*. One form, two questions, two predicates.
ABBREVIATED_PATRONYMIC = re.compile(r".+?s(?:dtr|dttr|dtt|dt|dr|d)\.?$", re.I)


def is_abbreviated_patronymic(token: str) -> bool:
    """True for `Olsdtr`, `Olsdtr.`, `Ormsd`, `Johansdr` -- an unexpanded patronymic.

    False for every full form: `Olsdatter`, `Olsdotter`, `Jónsdóttir`, `Olsen`, `Olsson`. The
    genitive `s` is required for the same reason `is_daughter_patronymic` requires it -- without
    it a bare `d` matches `Svend`, `Halvard` and `Hand`, which are given names.

    `scripts/census-abbreviated-patronymics.py` resolves these per person; this only says that
    the unresolved form may not be written down.
    """
    token = (token or "").strip()
    if not token:
        return False
    if FULL_FEMALE_PATRONYMIC.search(token):
        return False
    return bool(ABBREVIATED_PATRONYMIC.match(token))


#: The full forms, so an expanded token is never mistaken for an abbreviation of itself:
#: `Olsdatter` ends in `...sd` + `atter`, and a lazy abbreviation test would match the `sd`.
FULL_FEMALE_PATRONYMIC = re.compile(r"s(?:datter|dotter|d[oó]ttir|dochter)\.?$", re.I)


#: ⛔ **A FORM THE FATHER HAS TO DECIDE, AND THE TREE IS WHAT DECIDES IT.** Ruled 2026-09-15:
#: *"patronymics are actually extremely difficult to get wrong if you actually audit them ... we
#: have to be doing modeling based upon the family tree to figure out what is and is not a
#: patronymic, you just kind of never did it."*
#:
#: **Bare `-ić` cannot go in `PATRONYMIC`**, because `.+?i[cć]$` also matches `Eric` 1,864,
#: `Henric` 1,205, `Fredric` 748, `Ulric` 129 and `Frédéric` — given names, not patronymics.
#: That collision was used once as a reason to refuse the whole Slavic family, and **that was the
#: mistake**: the form is ambiguous, the FATHER is not. `Eric` is a patronymic only if the father
#: is `Er`, and he never is; `Nemanjić` is one because the father is `Nemanja`.
#:
#: **Measured over the corpus, with the stem required to BE the father's given name:** 282 real
#: Slavic patronymics, of which `PATRONYMIC` already caught 122 and **160 were missed** —
#: `Radoslavić` 23, `Nemanjić` 8, `Ostojić` 6, `Nikšić` 5, `Wojsławic` 5. Not one of `Eric`,
#: `Henric`, `Fredric` or `Ulric` passes, because no father attests them.
#:
#: **Greek `-ides` and Hungarian `-fi` are measured and stay out**, and now for a reason rather
#: than a worry: under the same father test Greek yields **3** (`Vlostides`, `Samborides`) and
#: Hungarian **0** — `Al-Thaqafi`, `Al-Hanafi` and `Ridolfi` are all correctly refused. A family
#: that the tree attests three times is § *A small component is IGNORED*.
FATHER_GATED_PATRONYMIC = re.compile(r".+?i[cć]$", re.I)

#: A Slavic patronymic drops the father's final vowel: `Nemanja` + `ić`, `Zavida` + `ović`.
_SLAVIC_FINAL_VOWEL = "aeiouáéíóúåäöæøеиоа"


def patronymic_by_father(token: str, father_given: str) -> str:
    """The father's given name a bare `-ić` derives from, or `""`.

    Returns the NAME rather than a boolean for the same reason `latin_patronymic_source` does:
    the caller needs the source to record what attested the patronymic, and truthiness still
    works for the callers that only ask whether it is one.

    The one test, and it is the tree rather than the form: strip the suffix, and the remainder
    must be the father's given name, allowing only a dropped final vowel (`Nemanja` -> `Nemanj`).
    Anything looser re-admits `Eric` against a father called `Erik`, which is the false positive
    this exists to refuse.
    """
    m = FATHER_GATED_PATRONYMIC.match(token or "")
    if not m or not father_given:
        return ""
    stem = token[:len(token) - 2].casefold()          # drop the final `ić`/`ic`
    if not stem:
        return ""
    for given in str(father_given).split():
        g = given.casefold()
        if g == stem:
            return given
        if len(g) > 1 and g[-1] in _SLAVIC_FINAL_VOWEL and g[:-1] == stem:
            return given
    return ""


#: **DUTCH, ruled 2026-09-15.** *"if there's only 13 and 77 of them, it's like there's under 100
#: total, do it."* — reversing an earlier decision to leave them out as too small, which is the
#: conservative-by-default habit that ruling is against.
#:
#: **90 occurrences: `-szoon`/`-zoon` 13 and `-sdochter`/`-dochter` 77** — `Janszoon`,
#: `Corneliszoon`, `Henrikzoon`, `Laureijszoon`; `Jansdochter`, `Simonstochter`, `Andreastochter`,
#: `Peterstochter`. The genitive `s` behaves as in Scandinavian (`Jan` + `s` + `zoon`), so both
#: the bare and the genitive form are accepted.
#:
#: **Both spellings, `-dochter` and `-tochter`.** The corpus carries the Dutch `d` and the German
#: `t` side by side — `Jansdochter` beside `Simonstochter`, `Andreastochter`, `Peterstochter` —
#: and refusing one would drop half of them. The bare word `Tochter` (31 occurrences) cannot
#: match: the stem before the suffix must be at least one character.
#:
#: **`dochter` is why the `dr` abbreviations must not default to `-datter`.** The abbreviation
#: census already refuses that: the `dr` family is largely Dutch (`Willemsdr`, `Cornelisdr`,
#: `Jansdr`), where the full form is *dochter*, and defaulting them to `datter` would turn a Dutch
#: woman into a Norwegian one. This is the other end of that rule.
DUTCH_PATRONYMIC = re.compile(r".+?s?(zoon|[dt]ochter)$", re.I)


def is_dutch_patronymic(token: str) -> bool:
    """True for `Janszoon`, `Jansdochter`, `Simonstochter`."""
    return bool(DUTCH_PATRONYMIC.match(token or ""))


def is_daughter_patronymic(token: str) -> bool:
    """True for `Carlsdotter`, `Ormsdatter`, `Vigfúsdóttir`, `Ljødelsdtr.`

    The genitive `s` is required, and `CLAUDE.md` § *An abbreviated patronymic is EXPANDED*
    records why: without it a bare `d` matches `Svend` 606, `Halvard` 322, `Hand` 92 and
    `Old` 19, which are given names whose stem happens to be attested with `datter`.
    """
    return bool(DAUGHTER_PATRONYMIC.match(token or ""))


#: **A GENERATION SUFFIX, and the two forms it is written in.** Ruled 2026-09-04, with
#: `Q106206114` as the worked example — Wikidata has him as `Elias Lagerheim den yngre`:
#:
#:     Lmul  Elias Lagerheim II
#:     Len   Elias Lagerheim Jr.
#:
#: `d.y.` is the Scandinavian form of *Junior*, so English takes `Jr.`; `II` and `I` are the
#: better `mul` forms; and the load-bearing half is that **the local-language version is not
#: used**. `d.y.` and `den yngre` are Swedish, `nuorempi` is Finnish — none of them belongs in a
#: language-neutral label or in an English one.
#:
#: **`mul` takes the Roman numeral because `mul` is language-neutral**, and the numeral says the
#: same thing in every language: the junior is the SECOND of the name, so `Jr.` is `II` and `Sr.`
#: is `I`. The ruling listed the numerals and the abbreviations in the opposite order; the
#: worked example is what settles it and it is unambiguous.
#:
#: **It also makes the CJK labels fall out for free.** `mul` reading `II` goes through
#: `labels.ordinal_readings` and becomes `2世` / `二世` / `2세` — the convention set by hand on
#: `Q141223436` — rather than the `ジュニア` that a transliteration of the Swedish would give. That
#: earlier answer is superseded by this one, and the table rows are left in place only as
#: a fallback for a label that still literally reads `Jr.`
#:
#: **Bare `de` is NOT here and never can be.** It is the particle, 102,336 occurrences, and
#: `CLAUDE.md` § *A TITLE IS NOT A NAME* records `d.e.` being matched onto it once already:
#: *"matching on a dot-stripped form put `d.e.` (369, Swedish den äldre) onto the particle de"*.
#: Every surface form here carries a dot, a space, or a letter `de` does not have.
#:
#: Counts are over `reports/derived-labels.csv` and `reports/garborg-live-labels.tsv`.
GENERATION_SUFFIX = {
    # junior — 3,359 occurrences
    "jr": ("II", "Jr."),          # 512 + 41
    "jr.": ("II", "Jr."),         # 1,742 + 37
    "d.y.": ("II", "Jr."),        # 643
    "d.y": ("II", "Jr."),         # 203
    "d. y.": ("II", "Jr."),       # 93
    "d y": ("II", "Jr."),         # 26
    "dy": ("II", "Jr."),          # 62
    "den yngre": ("II", "Jr."),   # 22 ours + 8 on Wikidata
    "the younger": ("II", "Jr."),  # 5 on Wikidata
    "nuorempi": ("II", "Jr."),    # 11 on Wikidata, Finnish
    # senior — 3,014 occurrences
    "sr": ("I", "Sr."),           # 561
    "sr.": ("I", "Sr."),          # 1,591 + 1
    "d.e.": ("I", "Sr."),         # 445 + 2
    "d.e": ("I", "Sr."),          # 181
    "d. e.": ("I", "Sr."),        # 83
    "d.ä.": ("I", "Sr."),         # 113 + 8
    "d.ä": ("I", "Sr."),
    "d. ä.": ("I", "Sr."),
    "dä": ("I", "Sr."),           # 39
    "den äldre": ("I", "Sr."),
    "den eldre": ("I", "Sr."),
    "the elder": ("I", "Sr."),
    "vanhempi": ("I", "Sr."),     # 1 on Wikidata, Finnish
}

#: **Which languages a suffix form belongs to.** Ruled 2026-09-05: the `d.y.` stays wherever
#: the languages that use it put it, and the suffixes we emit always go at the end.
#: So a `nb` label keeps `d.y.` where Norwegian puts it, and a language that does NOT use the
#: form is one of the inappropriate ones — those take the `mul` form, `Elias Lagerheim II`.
#:
#: **Keyed on the form, not on a flat list of languages**, because the two Scandinavian pairs
#: differ by one letter and mean the same thing in different places: `d.ä.`/`den äldre` are
#: Swedish and `d.e.`/`den eldre` are Norwegian and Danish. A single "Scandinavian keeps
#: everything" rule would leave a Swedish `den eldre` and a Norwegian `d.ä.` in place, each of
#: which is the other language's spelling.
#:
#: `nn` and `no` sit beside `nb` because Wikidata uses all three for Norwegian.
SUFFIX_LANGUAGES = {
    "d.y.": {"nb", "nn", "no", "da", "sv"}, "d.y": {"nb", "nn", "no", "da", "sv"},
    "d. y.": {"nb", "nn", "no", "da", "sv"}, "d y": {"nb", "nn", "no", "da", "sv"},
    "dy": {"nb", "nn", "no", "da", "sv"},
    "den yngre": {"nb", "nn", "no", "da", "sv"},
    "d.e.": {"nb", "nn", "no", "da"}, "d.e": {"nb", "nn", "no", "da"},
    "d. e.": {"nb", "nn", "no", "da"}, "den eldre": {"nb", "nn", "no", "da"},
    "d.ä.": {"sv"}, "d.ä": {"sv"}, "d. ä.": {"sv"}, "dä": {"sv"}, "den äldre": {"sv"},
    "nuorempi": {"fi"}, "vanhempi": {"fi"},
    "the younger": {"en"}, "the elder": {"en"},
    "jr": {"en"}, "jr.": {"en"}, "sr": {"en"}, "sr.": {"en"},
}


#: The written form each native language gets, per generation. Swedish writes the elder `d.ä.`;
#: Norwegian and Danish write `d.e.`; all five write the younger `d.y.`.
_NATIVE_FORM = {("II", "sv"): "d.y.", ("I", "sv"): "d.ä."}
_NATIVE_DEFAULT = {"II": "d.y.", "I": "d.e."}


def native_generation_labels(label: str, nsfx: str = "") -> dict:
    """`{language: label}` for each language that uses the person's generation suffix natively.

    Queued 2026-09-24: *"d.y. and d.e. should have labels made specifically for the languages
    that use them."* `mul` takes `II`/`I` and `en` takes `Jr.`/`Sr.`, so until now a Swedish,
    Norwegian or Danish reader saw the Roman numeral. `SUFFIX_LANGUAGES` already says which
    languages own each form; this writes the label for them, suffix LAST as everywhere else.

    Only the Scandinavian forms: `de` was named as a possible user and does not use them --
    German writes `d. J.` / `d. Ä.` (*der Jüngere*, *der Ältere*).
    """
    key = generation_suffix_key(nsfx) or generation_suffix_in_label(label)
    if not key or not label:
        return {}
    langs = SUFFIX_LANGUAGES.get(key, set()) - {"en", "fi"}
    if not langs:
        return {}
    numeral = GENERATION_SUFFIX[key][0]
    base = normalise_generation_suffix(label, "mul", nsfx)
    if base.endswith(" " + numeral):
        base = base[: -len(numeral) - 1]
    return {lang: f"{base} {_NATIVE_FORM.get((numeral, lang), _NATIVE_DEFAULT[numeral])}"
            for lang in sorted(langs)}


def suffix_is_native(label: str, language: str) -> bool:
    """Is every generation suffix in `label` one that `language` actually uses?

    `True` when there is no suffix at all, so a label this does not govern is never touched.
    """
    found = _SUFFIX_RE.findall(label or "")
    if not found:
        return True
    # **A region subtag inherits its base language.** Wikidata carries `en-ca` and `en-us`
    # beside `en`, and `Jr.` is native English in all three -- without this the two variants
    # were the only English labels being rewritten to `II`, which is the `mul` form and not
    # what English is meant to read. Measured: 2 of the 60 rewrites, both of them wrong.
    codes = {language, language.split("-")[0]}
    return all(codes & SUFFIX_LANGUAGES.get(f.casefold(), frozenset()) for f in found)


#: Longest first, so `d. y.` is matched before `d` could be, and `den yngre` before `den`.
_SUFFIX_RE = re.compile(
    r"(?<![\w.])(" + "|".join(
        re.escape(k) for k in sorted(GENERATION_SUFFIX, key=len, reverse=True)
    ) + r")(?![\w.])", re.I)


def generation_suffix_key(*values: str) -> str:
    """The `GENERATION_SUFFIX` key any of these `NSFX` values holds, else `""`.

    Geni files the suffix in the name-suffix field, and a person's suffix is a fact about the
    PERSON rather than about one of their name strings — which is how it went missing. See
    `normalise_generation_suffix`.
    """
    for value in values:
        key = " ".join((value or "").split()).casefold().strip(",")
        if key in GENERATION_SUFFIX:
            return key
    return ""


def generation_suffix_in_label(*labels: str) -> str:
    """The `GENERATION_SUFFIX` key any of these LABELS carries, else `""`.

    ⛔ **`generation_suffix_key` reads an `NSFX` FIELD and cannot see a suffix that only ever
    existed inside a label.** It matches the whole field, which is right for Geni's name-suffix
    slot and useless for `Detlof Heijkenskjöld den yngre`, a full label string.

    **`Q5797554` is the worked case, 2026-09-09.** Geni files him `NAME Detlof
    /Heijkenskjöld/` with no `NSFX` at all, so the suffix was known on the Wikidata side and
    nowhere else -- `wikidata_en` reads `Detlof Heijkenskjöld den yngre` and
    `matches_wikidata_en` reads `no`. Our derived label came out `Detlof Heijkenskjöld`, and the
    `ja`/`zh`/`ko` labels this pipeline then WROTE onto the item dropped the suffix with it.

    A generation suffix is a fact about the PERSON, not about one name string, and that does not
    stop being true because the only record of it is Wikidata's own label.

    `_SUFFIX_RE` is the same table, matched inside a string instead of over a whole field.
    """
    for label in labels:
        match = _SUFFIX_RE.search(label or "")
        if match:
            return match.group(1).casefold()
    return ""


def normalise_generation_suffix(label: str, style: str, nsfx: str = "") -> str:
    """Move a generation suffix to the END of the label, in its `mul` or `en` form.

    `style` is `"mul"` or `"en"`. See `GENERATION_SUFFIX` for where both forms come from.

    **`nsfx` is the person's own suffix field, and it is how the suffix survives a label built
    from a DIFFERENT name record.** Reported 2026-09-07 on `Q141242551` and `Q141219063`, two
    items both labelled *Lars Osmundsen Nese*: two clearly different people, with the
    `I`/`II`/`Sr`/`Jr`/`d.y.` suffixing not done properly.

    The younger has three name records — `Lars Osmundsen /Foss-Eikeland/ d. y.` carrying
    `NSFX` = `d. y.`, and `Lars Osmundsen /Foss-Eikeland/` with `_MARNM` = `Nese`. § *The
    MARRIED name is the real name* takes the label from the second, and the suffix is on the
    first, so it was dropped and the two men came out with identical labels. Reading the
    suffix off the person rather than off the string makes his `mul` read
    **`Lars Osmundsen Nese II`**.

    **234 people lose it this way**, 19 of whom already have an item. Only the person's own
    `NSFX` counts — matching a suffix anywhere in a rendered name instead gives 515 and sweeps
    in `Señor de Campofrío` and a `King` left behind by a title truncation.

    **THE SUFFIX GOES LAST. It is not rewritten where it stands.** Ruled 2026-09-05, on a first
    version that substituted in place and produced `Lars Jonson II Skrudland` where the answer is
    `Lars Jonson Skrudland Jr.` A regnal number may come after the first name; a generation
    suffix always goes at the end — `Sr`, `Jr`, `III` in English, and `I`, `II`, `III` in
    `mul`.

    So the two things are different and only one of them moves:

    - **A generation suffix** -- `d.y.`, `d.e.`, `den yngre`, `Jr.`, `Sr.` -- is a suffix, and
      belongs at the end whatever position Geni wrote it in. `Lars Jonson d.y. Skrudland`
      becomes `Lars Jonson Skrudland II` in `mul` and `Lars Jonson Skrudland Jr.` in `en`.
    - **A regnal ordinal** may sit after the given name and stays exactly where it is. Nothing
      here touches one: `GENERATION_SUFFIX` holds no bare Roman numeral, so `Abisha III ben
      Phinhas` is not a match and does not move. That is `name modelling.txt` § *edge cases*
      and `P7338` *regnal ordinal*, which is a different property from this entirely.

    **A label already carrying the target numeral does not gain a second one.** `Daniel Ström
    II, dy` is written with both; the `dy` is removed and the existing `II` is left in place
    rather than a second suffix being appended. The comma that introduced the suffix goes with
    it, so nothing is left reading `Welhaven, II`.
    """
    if not label:
        return label
    index = 0 if style == "mul" else 1
    targets = {v[0] for v in GENERATION_SUFFIX.values()} | {
        v[1] for v in GENERATION_SUFFIX.values()}
    if not _SUFFIX_RE.search(label):
        key = generation_suffix_key(nsfx)
        # Nothing to append, or the label already says it another way.
        if not key or any(token in targets for token in label.split()):
            return label
        return f"{label} {GENERATION_SUFFIX[key][index]}".strip()

    want = ""

    def take(match):
        nonlocal want
        # The LAST one wins, which matters only for a label carrying two; they mean the same
        # thing and one suffix is emitted either way.
        want = GENERATION_SUFFIX[match.group(1).casefold()][index]
        return " "

    out = _SUFFIX_RE.sub(take, label)
    # The comma that introduced the suffix goes with the suffix, not with the name before it.
    out = re.sub(r"\s*,\s*(?=\s|$)", " ", out)
    out = " ".join(out.split()).rstrip(",").strip()
    if not out:
        return label

    # **Across BOTH styles, because `II` and `Jr.` say the same thing.** A numeral already in the
    # label is what the person is called; the converted suffix is dropped rather than stacked
    # beside it, which is what left the `en` form reading `Daniel Ström II Jr.`
    if any(token in targets for token in out.split()):
        return out
    return f"{out} {want}".strip()


def married_is_primary(sex: str) -> bool:
    """Whether the MARRIED name is the label (`mul`/`en`) and the birth name the `Amul`.

    ⛔ **THE BIRTH NAME IS THE LABEL, FOR EVERYONE; THE MARRIED NAME IS AN ALIAS. Ruled 2026-10-01
    (Emma):** *"Birth names are the default, and multiple languages and married name is an alias.
    I am taking this with the full accountability that it's going to mass-change a very large
    amount of names."* She did not reverse this on 2026-09-25; what she reversed then was an earlier
    ruling of hers, and this file recorded it the wrong way round. It applies to new creations and
    is backfilled onto our established items (`_label_corrections`' birth-name ground).

    Superseded 2026-10-01: ⛔ **EVERYBODY GOES UNDER THE MARRIED NAME AGAIN. Reversed 2026-09-25**, on the queue item for
    `Q141492819`: *"reverse course on the undo of the married-name handling"*, with her own label
    given as `Marite Bergesdatter Talgje` -- her married surname. The 2026-09-21 switch below is
    undone; the no-backfill ruling of 2026-09-24 still stands, so nothing established is relabelled.
    A married label must still carry the person's given names -- `build-garborg-day.py` refuses the
    bare married surname that made `Q141492819` read `Talgje`.

    Superseded, kept for the reasoning: ⛔ **A WOMAN GOES UNDER HER MAIDEN NAME; A MAN UNDER HIS
    MARRIED NAME.** Ruled 2026-09-21:
    *"we are going to switch so that women are made under their maiden names, not under their
    married names, because women under their married names was a source of confusion. Men are
    still under their married names."* A man's married name is rare and *"usually means a name
    change occurred"* -- evidence of an event, which is why his side does not move.

    So only `F` flips to the maiden form. An unknown sex keeps the married form, the rule as it
    stood, because the ruling is about women and nothing says who an unknown is.
    """
    return False


def married_name_of(fields) -> str:
    """The `_MARNM` where it really is a married name, else `""`.

    A `_MARNM` every token of which is a daughter patronymic is the person's own patronymic in
    the wrong field -- see `DAUGHTER_PATRONYMIC`. It must not become the primary label, must
    not become a `P734` *family name* with the `Q28418670` *married name* role, and must not
    make a "married full name" alias.
    """
    married = " ".join((fields.get("marnm") or "").split())
    if not married:
        return ""
    if all(is_daughter_patronymic(t) for t in married.split()):
        return ""
    return married


PATRONYMIC_PARTICLE = frozenset({
    "ap", "ab", "ferch", "verch",              # Welsh
    "ben", "bin", "ibn", "bint", "bar", "bat",  # Semitic
    "ua", "uí", "ní", "nic",                   # Gaelic
    "mac", "ó",                                # Gaelic, added 2026-09-15
    "fitz",                                    # Norman, added 2026-09-28: 159 separate `Fitz Hugh`
})
#: **`mac` and `ó` were missing, and `mac` is the commonest Gaelic particle there is.** Ruled
#: 2026-09-14: *"I still think we do not have support for other languages like Semitic languages
#: and celtic languages and their patronymics."* Censused over `reports/display-names.csv`,
#: 1,856,260 people, counting only a token that IS the particle with another name token after
#: it: **`mac` 609, `ó` 95**.
#:
#: ⛔ **`abu` AND `abd` WERE ADDED IN THE SAME EDIT AND TAKEN STRAIGHT BACK OUT**, on 369 and 141
#: occurrences, because neither means *son of*:
#:
#:     abd   "servant of". `Abd Allah`, `Abd al-Rahman` are GIVEN names, theophoric ones.
#:           Classifying them patronymic renames the person after a father called Allah.
#:     abu   "father of". `Abu Bakr` is a teknonym — it names his SON. It points the opposite
#:           way down the line from every other particle here.
#:
#: Both were caught by running `classify_fields` on them rather than by reading the list: `Abd
#: Allah` in `GIVN` came back `patronymic`, which is plainly wrong on sight. A particle set is
#: the kind of thing that looks finished when it is merely plausible.
#:
#: **The test is the standalone token, which is what makes these safe.** `MacDonald` written as
#: one word is a surname and is untouched; `Mac Donald` as two tokens is the construction, and
#: the particle names the father. That is the same shape `ap` and `ben` already rely on, and it
#: is why 609 is the count rather than the tens of thousands of `Mac…` surnames in the corpus.
#:
#: `ó` carries its accent for the reason `uí` and `ní` do: bare `o` heads far too much.
#: **Unaccented `ni` and `ui` are NOT here, and the census is why.** Capitalised `Ni` heads
#: `Ni Choon`, a Chinese name, as often as it heads a Gaelic one; the accented forms are
#: unambiguous. It costs 17 occurrences and buys never renaming a Chinese person's father.
#:
#: **Case is NOT a discriminator for the Semitic particles**, which was checked rather than
#: assumed: `Ben Alan`, `Ben Zev`, `Nethanel Ben Yehiel` and `Yitzhak Ben Shmuel` are all
#: Hebrew *ben*, not the English given name — 168 capitalised against 1,346 lower, and reading
#: them settles it. `Bar` is the one with a real residue: `van Bar Opper-Lotharingen` is a place
#: in Lorraine, 10 occurrences of 185.

#: A token wholly inside brackets, as Geni writes an alternative or a house:
#: `Turesson (Bielke)`, `Weirman (Weyerman)`, `Levine (?)`.
PAREN = re.compile(r"^\((.+)\)$")

#: **Particles and honorifics go into the LABEL**, ruled 2026-08-26: they are parts of the
#: `mul` label, because they are integral parts of what the people are called. ⛔ **And since
#: 2026-09-26 a nobiliary particle is part of the FAMILY NAME item too** -- see
#: `NOBILIARY_PARTICLE` and `join_nobiliary`; `de Geer` is one name, not `Geer`. The nine bracketed ones are the whole bracketed population measured in
#: `reports/paren-tokens.md`; the unbracketed forms are far commoner -- bare `de` occurs
#: **125,328** times and bare `von` 60,951 -- and until now every one of them became a `P734`
#: *family name* lookup of its own.
PARTICLES = {
    "de", "d.", "du", "des", "del", "della", "di", "da", "das", "dos", "van", "von",
    "vander", "le", "la", "el", "af", "av", "ap", "ben", "ibn", "bin", "mac", "mc",
    "st.", "san", "santa", "dom", "don",
}

#: **Words meaning the name is not known.** They join `Private`/`NN`/`Ukjent`, which
#: `scripts/labels.py` owns -- `CLAUDE.md` § *`NN` is PRESERVED in `mul`*. Ruled 2026-08-26,
#: on `(anonyma)`, `(incognita)` and `(?)`: treat them as NN markers.
#:
#: **`ben` is in `PARTICLES`, not here.** It is the Samaritan patronymic particle --
#: `Abisha III ben Phinhas` -- so it belongs in the label and must never become a `P734`
#: *family name* item of its own, which is what it used to do.
UNKNOWN_MARKERS = {
    "?", "??", "???", "anonyma", "anonymus", "anonym", "incognita", "incognito",
    "okänd", "ukjent", "ukendt", "unknown", "n.n.", "nn", "no name", "namn okänt",
    # Added 2026-09-25 from the census of the marker narrowing (`reports/name-rule-census/`):
    # each stood in `GIVN` and became a given name once only real markers armed the rule.
    "unnamed", "dummy", "unbaptised", "unbaptized",
    # Added 2026-09-28 (queue error report on `Q141579674` "Ukjend NN", Emma): "unknown" in the
    # other languages Geni uses, each a placeholder for a missing name, never a name.
    "ukjend", "ukjende", "ukjendt", "unbekannt", "unbekannte", "not known", "tuntematon",
    "nieznany", "nieznana", "inconnu", "inconnue", "desconocido", "desconocida",
    "sconosciuto", "sconosciuta", "onbekend", "óþekktur", "óþekkt", "neznámý", "neznámá",
}

#: **A stillborn child is DESCRIBED, not named, and the description is not a name.**
#: Ruled 2026-08-30 on `Q141224141`: stop assigning names to a person who has no names at
#: all. Geni records him as
#: `En dödfödd son Bielke` -- Swedish for *a stillborn son* -- and the batch emitted
#: `P735` *given name* `En`, the indefinite article, carrying `P7452` *usual forename*.
#:
#: **This is stronger than `UNKNOWN_MARKERS` and that is the point.** A marker suppresses
#: its own token; a description marker suppresses the WHOLE given-name field, because the
#: words around it -- `En`, `son`, `barn`, `gossebarn` -- are the rest of one phrase rather
#: than names that happen to sit nearby. The ruling is the authority for going that far: the
#: person has no names at all.
#:
#: **Measured over `reports/display-names.csv`, 2026-08-31: 475 people.** `dødfød` 212,
#: `dødfødt` 208, `stillborn` 135, `dödfödd` 112, `dödfött` 19, `dødfødte` 1, `dödfödda` 1
#: (a `GIVN` can hold more than one form, so these sum past 475). The surname is untouched
#: and still becomes a `P734` *family name*, which is why `Bielke` survives.
#:
#: **The reading taken rather than asked** (`CLAUDE.md` § *Working the queue: GUESS*): a real
#: given name recorded beside a stillborn word would be dropped with it. It would be
#: falsified by a `GIVN` such as `Anna dödfödd`, and there is none -- the co-occurring tokens
#: measured are all structural (`son` 43, `barn` 17, `gossebarn` 15, `daughter` 14).
#: **Indonesian and Malay honorifics are not given names.** Measured 2026-09-25 in the census of
#: the marker narrowing (`reports/name-rule-census/marker.csv.gz`): once only a real marker armed
#: the suppression, these became `P735` given names -- `Raden` 435, `Ratu` 211, `Daeng` 186,
#: `Karaeng` 150, `Kyai` 118 ... in fields like `RADEN TUMENGGUNG COKRODIPURO`. Only the words
#: that are titles and never given names are here: `Raja`, `Sultan`, `Mas`, `Ayu` and `Andi` are
#: also borne as given names and are left out on purpose.
GIVN_TITLE_WORDS = frozenset({
    "raden", "ratu", "daeng", "karaeng", "kyai", "kiai", "nyai", "gusti", "tengku",
    "tubagus", "datu", "datuk", "opu", "puang", "teuku", "pangeran",
})

#: ⛔ **REGNAL NUMERALS UNDER A DYNASTY `SURN` ARE NAMED EXCEPTIONS, NOT A RULE.** Ruled 2026-09-25:
#: *"you are trying way too hard to create a generalized rule on a minuscule population ... It's
#: very easy to just figure this shit out with these individuals."* The initials ruling (a surname
#: means not regnal) misreads `Christian I /Oldenburg/` because Geni files the house in `SURN`.
#: `reports/regnal-numerals.tsv` lists every such record by its exact `GIVN` and `SURN`, each with
#: its evidence: a Wikidata item, or a birth before 1700 (`I`/`V`/`X` then are overwhelmingly
#: regnal, and `C`/`D`/`L`/`M` after 1800 are initials). Those keep the numeral.
_REGNAL = None


def regnal_exceptions():
    global _REGNAL
    if _REGNAL is None:
        _REGNAL = set()
        path = Path(__file__).resolve().parent.parent / "reports" / "regnal-numerals.tsv"
        if path.exists():
            with open(path, encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh, delimiter="\t"):
                    _REGNAL.add((row["givn"].strip(), row["surn"].strip()))
    return _REGNAL


#: **Real one-letter farm names**, which the lone-letter surname rule must not take: `Å` is a
#: Norwegian farm (`Ingvald /Å/`, `Knut Sjurson /Å/`), `Ö` its Swedish twin. Census 2026-09-25
#: (`reports/name-rule-census/lone_letter.csv`): 5 of 1,061, the only wrong ones. `Ø` is left
#: out: alone it is as often the `Øvre` abbreviation.
ONE_LETTER_FARMS = frozenset({"Å", "Ö"})

#: Locative prepositions that stand before a farm name in a name field and never name anyone.
LOCATIVE_WORDS = frozenset({"på"})

DESCRIPTION_MARKERS = {
    "dødfød", "dødfødt", "dødfødte", "dødfodt",
    "dödfödd", "dödfött", "dödfödda", "dodfodd",
    "stillborn", "stillbirth",
}


#: **A TITLE IS NOT A NAME, and Geni already says so -- in `NSFX`.** Reported 2026-09-03 on
#: `Q2183430` *Benedicta Ebbesdotter of Hvide*: an earlier QuickStatements batch treated
#: `Queen` and `Sweden` as names. It was live: the batch carried
#: `Q2183430 P735 Q20899047` -- given name **Queen**, as middle name 3 -- and
#: `Q2183430 P734 Q37437749` for **Sweden**.
#:
#: **The GEDCOM was correct the whole way.** The record reads
#: `1 NAME Bengta Ebbesdotter /Ebbesdatter Galen/` with `2 NSFX Queen of Sweden` -- the title
#: in the name-SUFFIX field, exactly where it belongs. `build-display-names.py` concatenates
#: every piece into `display_name`, `derive-labels.py` appends `nsfx` again building the
#: married-name alias, and the name model then parses that rendered string positionally. So a
#: field whose whole purpose is *this part is not a name* became two name items.
#:
#: **Measured over 1,856,150 name records: 86,947 carry an `NSFX`, and it holds two different
#: things.** 30,730 are a single token -- `II` 2,224, `I` 1,836, `Jr.` 1,693, `Sr.` 1,436,
#: `Graf` 464, `Knight` 274 -- where the regnal ordinals genuinely ARE part of the name
#: (`CLAUDE.md`: `P7338` *regnal ordinal* is a qualifier on the given name). **42,391 are a
#: multi-word phrase carrying a connective** -- `Pharaoh of Egypt` 107, `Queen of Egypt` 53,
#: `King of Assyria` 30, `i København` 35, `til Gullaug` 22 -- and not one of those is a name.
#:
#: **So only the phrase form is dropped here**, which is total precision on the population it
#: touches and leaves the single-token question where `name modelling.txt` puts it: *"for the
#: edge cases I am going to want you to tell me about the edge cases."* The 13,826 multi-word
#: values with no connective (`d. y.`, `Patrizio Napoletano`, `132, 91, 44, 9`) wait with them.
#:
#: This is the same mechanism as `DESCRIPTION_MARKERS` above and as
#: `build-garborg-day._drop_territorial`, which does it for the transliterated label and now
#: delegates here so the words live in one place.
TITLE_WORDS = {
    "queen", "king", "prince", "princess", "emperor", "empress", "duke", "duchess",
    "earl", "count", "countess", "baron", "baroness", "lord", "lady", "dame", "sir",
    "saint", "bishop", "archbishop", "pope", "tsar", "tsarina", "pharaoh", "consul",
    "drottning", "drotting", "dronning", "kung", "konge", "kong", "konung",
    "prins", "prinsessa", "prinsesse", "prinz", "prinzessin",
    "hertig", "hertug", "hertiginna", "herzog", "herzogin",
    "greve", "grevinna", "grevinde", "friherre", "friherrinna",
    "kejsare", "kejsarinna", "biskop", "ärkebiskop", "erkebiskop",
    "könig", "königin", "kaiser", "kaiserin", "graf", "gräfin", "markgraf", "markgräfin",
    "fürst", "furst", "jarl", "reine", "roi", "duc", "duchesse", "comte", "comtesse",
    "kuningas", "kuningatar", "maestre",
    # `heiress of`/`heir of` is a title tail like `lord of` (2026-10-17): `Katrine/Katharina Jonsdottir
    # av Sudreim, heiress of Manvik & Soerum` read `…・ヘイレッス` in CJK, the English word spelled out.
    "heiress", "heir",
}

#: What turns a title word into a title PHRASE, and what opens a territorial tail on its own.
#: `till Krageholm` is Swedish for *of Krageholm*, an estate -- `CLAUDE.md` records
#: `カール・フレドリク・パイパー・ティル・クラゲホルム` being caught and the item corrected by hand.
TITLE_CONNECTIVES = {"of", "von", "van", "de", "des", "der", "du", "di", "da",
                     "af", "av", "zu", "the"}
#: **English `of` is one of these IN THE NAME MODEL, and only there.** Measured over the
#: 1,295,226 labelled people: 16,165 carry a non-initial bare `of` with something after it,
#: and the tails are places without exception — `of Egypt` 324, `of Axum` 126, `of Armenia` 83,
#: `of Burgundy` 77, `of Denmark` 55, `of Sweden` 44, `of that Ilk` 58, `of Kinderton`,
#: `of Swinton`. **No family name in this corpus is introduced by English `of`**, so
#: `Guaimar II of Salerno` emitting `P734` *family name* `Salerno` is simply wrong.
#:
#: It stays out of `build-garborg-day._drop_territorial`, which trims the label before
#: transliteration — what `Anne of Denmark` should read in CJK is a question about her LABEL,
#: settled separately. This is only about what becomes a name item.
TERRITORIAL_OPENERS = {"till", "til", "i", "på", "paa", "of"}


#: **A single-token `NSFX` is a TITLE or an ORDINAL, and only the titles are dropped.**
#: Ruled 2026-09-04, between four readings of the 30,730 single-token suffixes:
#: *drop titles, keep ordinals*. So `Graf`, `Knight`, `Donna` and `Kt.` stop becoming `P735`
#: *given name* and `P734` *family name* items, while `II`, `I`, `Jr.`, `Sr.`, `d.y.` and the
#: CJK generation numerals stay in the name — the ordinals carry `P7338` *regnal ordinal* and
#: are part of what the person is called.
#:
#: **Built by reading the values with their counts, not by reasoning about what a title is.**
#: 5,204 distinct values; this list drops **7,917 occurrences, 25.8%**. What SURVIVES the
#: filter is the whole test and was read by eye: `II` 2,224 · `I` 1,836 · `Jr.` 1,693 ·
#: `Sr.` 1,436 · `III` 1,154 · 一 800 · `d.y.` 598 · `d.e.` 369 · `fils` 26 · `Filho` 17 ·
#: `Junior` 17 · `Senior` 14 · `younger` 13 — and then Norwegian farm surnames, `Ytteren` 26,
#: `Altermark` 26, `Skonseng` 17, `Sandnes` 16, `Sveen` 16, `Kjærulf` 15. **Those farms are
#: why this is a list and not a rule:** they are ordinary surnames sitting in the suffix
#: field, and anything that dropped what it did not recognise would have deleted them.
#:
#: **Two collisions were found by measuring and both would have been silent.** `i` casefolds
#: together with the Roman numeral `I`, which is 1,836 people — the trap `_drop_territorial`
#: already carries a comment about — so `i` is not on this list at all, for the 21 occurrences
#: it would have bought. And matching on a dot-stripped form put `d.e.` (369, Swedish *den
#: äldre*) onto the particle `de`. **Nothing is dot-stripped here**; every surface form the
#: corpus actually holds is listed instead.
#:
#: A token carrying no letter and no digit is also not a name — `*` 66, `♊` 45 (the Gemini
#: sign, a twin marker), `?` 22, `.` 19, `+` 18 — and `is_suffix_title` says so without
#: needing them enumerated.

#: nobility, rank and courtesy
_NOBILITY = (
    'baron', 'barone', 'barones', 'baronesa', 'baroness',
    'baronesse', 'baronet', 'baronica', 'boyar', 'bsse',
    'bsse.', 'bt.', 'burggraf', 'burggräfin', 'chevalier',
    'comte', 'comtesse', 'conde', 'condesa', 'conte',
    'contesa', 'count', 'countess', 'coya', 'dame',
    'don', 'dona', 'donna', 'doña', 'duc',
    'duca', 'duchess', 'duchesse', 'duke', 'duque',
    'duquesa', 'elector', 'erbkurprinz', 'erbprinz', 'erzherzog',
    'erzherzogin', 'exilarch', 'freifrau', 'freiherr', 'freiin',
    'friherre', 'friherrinna', 'furst', 'fürst', 'graaf',
    'graf', 'grafaitė', 'grafas', 'grafienė', 'grafin',
    'gravin', 'greve', 'grevinde', 'grevinna', 'grevinne',
    'grof', 'gräfin', 'gräfinne', 'gróf', 'herr',
    'herrin', 'herzog', 'herzogin', 'hrabia', 'inca',
    'infant', 'infanta', 'jarl', 'k.b.', 'kb',
    'kg', 'khatun', 'king', 'királyné', 'knight',
    'knt', 'knt.', 'knyaz', 'kníže', 'komtesse',
    'konge', 'koning', 'královna', 'książę', 'kt',
    'kt.', 'kung', 'kunigaikštienė', 'kunigaikštis', 'kunigaikštytė',
    'kurfürst', 'lady', 'landgraf', 'landgräfin', 'lensgreve',
    'lensgrevinde', 'lord', 'marchesa', 'marchese', 'markgraf',
    'markgräfin', 'marquesa', 'marquis', 'miles', 'nasi',
    'nobil', 'nobile', 'orkneyjarl', 'pangeran', 'pfalzgraf',
    'pfalzgräfin', 'podestà', 'prince', 'princess', 'princesse',
    'principessa', 'prins', 'prinsesse', 'prinz', 'prinzessin',
    'procer', 'queen', 'reichsfreiherr', 'reichsgraf', 'ridder',
    'ritter', 'seigneur', 'sir', 'княжна', 'князь',
    '殿下', '親王', '陛下',
)

#: clerical and religious
_CLERICAL = (
    'abade', 'abbess', 'archbishop', 'badessa', 'bischof',
    'bishop', 'biskop', 'canónigo', 'cardinal', 'cardinale',
    'clerigo', 'clérigo', 'erzbischof', 'frade', 'franciscano',
    'fray', 'frei', 'freira', 'hacohen', 'hakohen',
    'halevi', 'halevy', 'hy"d', 'irmã', 'kanonik',
    'kanoniker', 'katz', 'licenciado', 'monaca', 'monaco',
    'monja', 'monje', 'nonne', 'nun', 'padre',
    'pbro', 'pbro.', 'presbitero', 'presbítero', 'rabbi',
    'religiosa', 'religioso', 'rev', 'rev.', 's.j.',
    'sacerdote', 'saint', 'segal', 'sj', 'sogneprest',
    'sognepræst', 'sor', 'vescovo', 'הי"ד', 'הי״ד',
    'הכהן', 'הלוי', 'זצ"ל', 'ע"ה',
)

#: office, rank, profession and post-nominal
_OFFICE = (
    'alferez', 'alférez', 'bagermester', 'bonde', 'br',
    'cap.', 'capitan', 'capitán', 'capitão-mor', 'capt',
    'capt.', 'captain', 'conquistador', 'consul', 'csa',
    'd.d.', 'dd', 'dds', 'diputado', 'dr',
    'dr.', 'dup', 'eidsvollsmann', 'esq', 'esq.',
    'esquire', 'farmer', 'frs', 'general', 'generalmajor',
    'gent', 'gent.', 'godsejer', 'jp', 'kaptein',
    'kjøpmann', 'lic.', 'm.d.', 'major', 'md',
    'mp', 'mr', 'mr.', 'mrs', 'mrs.',
    'nauta', 'obe', 'oberst', 'ph.d', 'ph.d.',
    'phd', 'professor', 'ra', 'regidor', 'rno',
    'rso', 'rvo', 'sargento', 'senator', 'skipper',
    'statsminister', 'styrmann', 'usa',
)

#: a description of the person, never a name
_DESCRIPTION = (
    'b.l.', 'concubine', 'fictional', 'fictitious', 'heiress',
    'infant', 'legendary', 'mistress', 'o.ä', 'ogift',
    # `o.ä` 4 and `oä` 12 are the only two spellings the corpus holds of *oäkta*. Both are
    # listed rather than dot-stripped, for the reason `NAME_SUFFIX_TITLES` already carries:
    # stripping dots put `d.e.` (Swedish *den äldre*) onto the particle `de`.
    'oä',
    'solteira', 'stillborn', 'tv', 'tvill', 'tvill.',
    'tvilling', 'twin', 'u.b.', 'ug', 'ug.',
    'ugift', '殤',
)

#: the `_DESCRIPTION` group, casefolded, for the LABEL rule
_DESCRIPTION_MARKERS = frozenset(t.casefold() for t in _DESCRIPTION)

#: a dynasty or clan tag
_DYNASTY = (
    'bagratids', 'bjälboätten', 'folkungaätten', 'riurikaitis', 'rurikid',
    'rurykowicz', 'български', 'рюрикович', 'рюриковичи', 'чингизид',
)

#: a particle stranded in the suffix field
_PARTICLE = (
    'fon', 'og', 'pl.', 'v.', 'von',
    'фон',
)


NAME_SUFFIX_TITLES = frozenset(
    t.casefold() for group in (_NOBILITY, _CLERICAL, _OFFICE,
                               _DESCRIPTION, _DYNASTY, _PARTICLE)
    for t in group)

#: **`_PARTICLE` is deliberately absent here.** `Graf von Maltzahn` must lose `Graf` and keep
#: `von Maltzahn`: `von` is an integral part of what the people are called, ruled
#: 2026-08-26 — and `name_shape` already classifies it as a particle so it never becomes a
#: `P734` *family name* of its own. Stripping it from the front would renumber the name
#: instead of cleaning it.
_LEADING_TITLES = frozenset(
    t.casefold() for group in (_NOBILITY, _CLERICAL, _OFFICE, _DESCRIPTION, _DYNASTY)
    for t in group)


#: **Titles that may be stripped from the FRONT of a LABEL.** Hand-curated, not derived from
#: `_LEADING_TITLES`, and the difference is the whole point.
#:
#: **Ruled 2026-09-07:** most of the words being transliterated are not common, so they can be
#: handled far more manually than they were — and the highest priority is that titles do not end
#: up in `mul` labels or get transliterated.
#:
#: The size bears that out: **128 distinct tokens open a label across all 1,295,228 labelled
#: people**, so this is a list somebody reads rather than a rule somebody trusts. Counts are the
#: measured occurrences in that position.
#:
#: **⛔ THE EXCLUSIONS ARE THE REASON THIS IS A LIST.** Applying `_LEADING_TITLES` — which is
#: built for a name FIELD, where the context is different — turned
#: `Miles de Thouars seigneur de Pouzaugues` into `de Thouars seigneur de Pouzaugues`, deleting
#: a given name because *miles* is Latin for knight. Each of these is held out and why:
#:
#:   `miles` 49    a given name. Miles de Thouars, Miles Standish.
#:   `ra` 104      Egyptian, in an Egypt-heavy corpus. Not the Royal Academy postnominal.
#:   `bonde` 29    a major Swedish noble surname as well as Swedish for *farmer*.
#:   `saint` 25    `Saint-Germain` and its kin are surnames.
#:   `katz` 2      a very common surname, as are `segal`, `halevi`, `hakohen`.
#:   `infant` 134  ambiguous between the Iberian royal title and the description marker.
#:   `kg` `br` `dd` `md` `esq` `usa`   post-nominals, which do not open a name.
#:   `twin` `tvilling` `concubine` `mistress` `heiress` `fictitious`   descriptions, not
#:                 titles — § *A DESCRIPTION MARKER COMES OUT OF THE LABEL* owns those and
#:                 matches the person's own `NSFX` rather than a bare word list.
LABEL_LEADING_TITLES = frozenset("""
    pangeran count prince princess sir jarl king lady donna doña dona bishop rabbi duke
    marquesa rev conte sogneprest sognepræst queen fray graf countess baron marquis friherre
    freiherr freiin freifrau ritter sor biskop comte lord greve marchese marchesa ridder conde
    comtesse herr gräfin gravin duchess duca barone prins prinsesse prinz prinzessin dame
    baroness princesse principessa grevinna herzog herzogin presbítero pbro kung bischof frei
    frade irmã nonne nun abbess archbishop cardinal cardinale seigneur alferez alférez capitan
    capitán capt captain conquistador nobile infanta pfalzgraf landgraf markgraf burggraf
    lensgreve knyaz knight exilarch licenciado dr mr mrs esquire professor general major
    lagmann lagman margrave landgrave palsgrave mayor viscount vicomte marquess
    margravine archduke archduchess castellan chancellor
    senator consul gróf coya khatun nasi
""".split())


def _patronymic_key(token: str) -> str:
    """A token folded far enough that two SPELLINGS of one patronymic agree, and no further.

    `Gardson`/`Gardsson`, `Ericsen`/`Eriksen`, `Olson`/`Olsson`. Case and diacritics fold,
    doubled letters collapse, and `c` reads as `k` — nothing else. **Deliberately not
    `_skeleton`**, which deletes every vowel and would make `Johansson` agree with `Junnasson`;
    that is the failure `CLAUDE.md` records for `P144`, and the comparison here is closed
    (two adjacent tokens on one person) rather than a search, so it needs no such reach.
    """
    t = unicodedata.normalize("NFD", (token or "").casefold())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("c", "k")
    out = []
    for ch in t:
        if not out or out[-1] != ch:
            out.append(ch)
    return "".join(out)


def drop_doubled_particle(label: str, givn: str, surn: str) -> str:
    """`Grimus von von Rügen` -> `Grimus von Rügen`: a particle Geni filed on BOTH sides of the
    GIVN/SURN seam, said once.

    Queued 2026-09-21 on `6000000012966007622`, father of `Q660913` Kruto the Wend: his record is
    `GIVN Grimus von`, `SURN von Rügen`, and the concatenation says `von` twice. Measured
    2026-09-24: 684 labels still carry a doubled token at that seam -- `de de Moldrup`,
    `ap ap Cwrrig`, `Verch verch Tudwal` -- after `drop_repeated_patronymic` has taken the
    patronymic ones.

    **Only a PARTICLE, and the test is the case Geni filed it in.** `SURN`'s first token in lower
    case is a particle (`von`, `de`, `ap`, `verch`); a capitalised one is a name, and
    `Joseph Thomas Thomas` may be exactly what that person was called -- the same restraint
    `drop_repeated_patronymic` takes with a repeated given name. The SURN side's spelling is the
    one kept, since it is the particle's own field.
    """
    g, s_ = (givn or "").split(), (surn or "").split()
    if not g or not s_ or len(g) < 2:
        return label
    particle = s_[0]
    if not (particle.isalpha() and particle.islower()) or g[-1].casefold() != particle.casefold():
        return label
    toks = (label or "").split()
    for i in range(len(toks) - 1):
        if toks[i].casefold() == toks[i + 1].casefold() == particle.casefold():
            return " ".join(toks[:i] + [particle] + toks[i + 2:])
    return label


def drop_repeated_patronymic(label: str) -> str:
    """`label` with an adjacent repeat of one patronymic collapsed to a single token.

    **Reported 2026-09-07 on `Q141205942` and `Q141205937`:** both are replications of the
    patronymic. Two mechanisms produce it and both end here:

    * Geni writes the patronymic into `GIVN` **and** `SURN` -- `Tore Gardson /Gardsson/` --
      and `build-display-names.py` concatenates every piece. **3,786 name records repeat it
      exactly and 1,238 in another spelling** (`Oluf Ericsen Eriksen`, `Bjørn Bjørnson
      Biørnsen`).
    * the married-name flip puts `_MARNM` where the surname was, and the `_MARNM` is the same
      patronymic the `GIVN` already ends with. `Q6197518` is that: `Svantepolk Knutsson /Viby/`
      with `_MARNM Knutsson` rendered `Svantepolk Knutsson Knutsson Skarsholmsätten`.

    **Only where BOTH tokens are patronymics.** A repeated given name -- `Felipe Felipe
    Restrepo` -- is left alone: it may be exactly what the person was called, and collapsing it
    is a claim about them rather than about a concatenation.
    """
    toks = (label or "").split()
    out = []
    for tok in toks:
        if (out and PATRONYMIC.match(tok) and PATRONYMIC.match(out[-1])
                and _patronymic_key(tok) == _patronymic_key(out[-1])):
            # Keep the LONGER spelling: `Gardsson` over `Gardson`, since the genitive `s` is
            # the form the patronymic is built with and the short one is the elision.
            if len(tok) > len(out[-1]):
                out[-1] = tok
            continue
        out.append(tok)
    return " ".join(out)


def drop_clan_suffix(label: str, nsfx: str) -> str:
    """`label` with a Swedish *ätt* name out of its own `NSFX` removed. `Skarsholmsätten`.

    An *ätt* is a noble clan, and `_DYNASTY` already holds `bjälboätten` and `folkungaätten` as
    things that are not names. **53 distinct `-ätt` tokens occur, 237 times**, and a bare
    `-ätt$` rule would destroy `Lätt` (10), `Slätt`, `Nätt` and `Sprätt` — ordinary Swedish
    surnames. Only the DEFINITE form `-ätten` is the clan, and even that has one trap:
    `von Glanstätten` is a German territorial surname.

    **Matching the person's own `NSFX` removes the trap entirely** — measured, every clan token
    is in `nsfx` and `Glanstätten` only ever in `surn`/`marnm`. Same exactness as
    `drop_title_suffix`, and the same reason.

    `Q6197518` is the case: `Svantepolk Knutsson /Viby/ Skarsholmsätten`, where Wikidata's own
    label is `Svantepolk Knutsson`.
    """
    if not label or not nsfx:
        return label
    suffix = {t.strip("()[]{}.,").casefold() for t in nsfx.split()}
    toks = label.split()
    while len(toks) > 1:
        low = toks[-1].strip("()[]{}.,").casefold()
        if low in suffix and low.endswith("ätten"):
            toks.pop()
            continue
        break
    return " ".join(toks).strip() or label


#: A birth-name marker inside a name string. Ruled 2026-10-01 by AskUserQuestion ("Adopt it"):
#: lowercase `f.`, `født`, `född`, `geb.`, `née`/`nee`/`né` and `(born X)` introduce the BIRTH
#: surname; capital `F.` is a middle initial and is never matched. `f.d.` (före detta) marks a
#: former married name, matched separately. Lowercase `f.` and `née`/`nee`/`né` are matched
#: case-sensitively on purpose: `Ne` is a given name (`Ne Esel Asinus`, `Ne de Lesparre`).
_BIRTH_MARKER = re.compile(
    r"(?:^|\s)\(?(?:f\.|n[ée]e?|(?i:født|född|geb\.?|born))\s+([^()|,]+?)\)?\s*$")
_FORMER_MARKER = re.compile(r"(?:^|\s)f\.d\.\s+([^()|,]+?)\s*(?:,|$)")
#: A place after a birth marker ("Hans Lauritsen Krabbe f. Norge", born in Norway) is dropped.
_BIRTH_PLACE_WORDS = frozenset({
    "norge", "sverige", "danmark", "tyskland", "finland", "island", "england", "skottland",
    "amerika", "norway", "sweden", "denmark", "germany", "deutschland",
})


def split_birth_marker(name: str, given: str = "") -> tuple[str, list[str]]:
    """`(label, aliases)` for a name carrying a birth marker; `(name, [])` when it carries none.

    Ruled 2026-10-01 (Emma, "Adopt it"), under the birth-name rule of the same day: the label is
    the given names plus the surname after the marker, the form before the marker becomes an
    alias, and the marker word never reaches a label. `f.d. X` (före detta) adds `given X` as an
    alias only. A place after the marker is dropped. `given` is the record's own `GIVN` where
    known; otherwise every word of the leading part but its last is taken as the given names.
    """
    aliases: list[str] = []
    name = " ".join((name or "").split())
    fm = _FORMER_MARKER.search(name)
    if fm:
        before = name[:fm.start()].strip(" ,")
        g = given or " ".join(before.split()[:-1]) or before
        aliases.append(f"{g} {fm.group(1).strip()}".strip())
        name = (before + " " + name[fm.end():]).strip(" ,")
    m = _BIRTH_MARKER.search(name)
    if not m:
        return name, aliases
    before = name[:m.start()].strip(" ,(")
    after = m.group(1).strip()
    if not before:
        return name, aliases
    if after.split()[0].casefold() in _BIRTH_PLACE_WORDS:
        return before, aliases
    words = before.split()
    g = given or (" ".join(words[:-1]) if len(words) > 1 else before)
    label = f"{g} {after}".strip()
    # The leading part is the married form only when it holds more than the given names.
    if before not in (label, g):
        aliases.insert(0, before)
    return label, aliases


def drop_label_title(label: str) -> str:
    """`label` with a leading title and a trailing title phrase removed. For a LABEL.

    **`CLAUDE.md` § *A TITLE IS NOT A NAME* said the tail rule "does not touch the LABEL" and
    left what a label should read as an open question.** It was closed on 2026-09-07: titles
    must not end up in `mul` labels. This is that, and it is deliberately narrower than the
    name-field rules — `LABEL_LEADING_TITLES` is curated and `_LEADING_TITLES` is not.

    **The dangling fragment is why this is not two calls.** `drop_title_tail` truncates at the
    connective, so `Peter Venables MP, of Kinderton` became `Peter Venables MP,` and
    `Napoléon … Bonaparte 3rd prince de Canino` became `… Bonaparte 3rd` — a title and an
    orphaned ordinal left where the tail used to be. Trailing title tokens and the punctuation
    that introduced them go too.

    **Never to empty**, and never past the last surviving token: a label that is nothing but a
    title keeps it, exactly as `drop_leading_title` does, because an item labelled nothing is
    worse than one labelled oddly.
    """
    if not label:
        return label
    out = drop_title_tail(label)
    truncated = out != label
    toks = out.split()
    while len(toks) > 1 and toks[0].strip("()[]{}.,").casefold() in LABEL_LEADING_TITLES:
        toks.pop(0)
    # **The residue clean-up runs ONLY where the tail was actually truncated.** Run
    # unconditionally it took `Anna King` to `Anna` and `Sarah Bishop` to `Sarah` — the exact
    # surnames `drop_title_tail`'s connective rule exists to protect, destroyed by a bare word
    # list applied to a trailing token. What it is for is the fragment truncation leaves
    # behind: `Peter Venables MP, of Kinderton` -> `Peter Venables MP,`, and
    # `Napoléon … Bonaparte 3rd prince de Canino` -> `… Bonaparte 3rd`.
    while truncated and len(toks) > 1:
        last = toks[-1].strip("()[]{}.,").casefold()
        if last in LABEL_LEADING_TITLES or last in NAME_SUFFIX_TITLES or re.fullmatch(
                r"\d+(?:st|nd|rd|th)", last):
            toks.pop()
            continue
        break
    return " ".join(toks).strip().rstrip(",").strip() or label


#: The Scandinavian farm designations — `TERRITORIAL_OPENERS` without English `of`, which is
#: the same set `build-garborg-day.TERRITORIAL` carries for the transliterated label.
#: `of` is excluded because its tails are countries and duchies without exception, and it was
#: ruled on 2026-09-07 that `Judith of Flanders` becomes `Judith`.
FARM_OPENERS = TERRITORIAL_OPENERS - {"of"}


#: The lower-case particles that open a family name: `von Arnim`, `de Ponthieu`, `van Leuven`.
NOBILIARY_PARTICLES = {"von", "van", "zu", "de", "du", "des", "der", "da", "di", "af"}


def keep_own_surname(label: str, truncated: str, surn: str = "", marnm: str = "") -> str:
    """Put back a farm surname the title rule cut away, when it leaves a bare given name.

    **Ruled 2026-09-07 on `Q141352187`:** he was not given an appropriate name. A single given
    name is generally not acceptable and `Given NN` is strongly preferred — but he has a surname
    anyway. The item was hand-corrected to **`Ånon Byre`**; the batch had created him as
    **`Ånon`**.

    Geni records him `Ånon i /Byre/` — `GIVN` *Ånon i*, `SURN` **Byre** — so `Byre` is his
    surname in Geni's own fields, and Norwegian `i` is the farm designation that joins them.
    `drop_label_title` reads `i Byre` as a territorial tail and truncates, which is right for
    `Judith of Flanders` and wrong here: the place IS the family name.

    **The discriminator is the person's OWN `SURN`/`_MARNM`, never a word list** — the same
    exactness `drop_title_suffix` and `drop_description_suffix` use, and for the same reason.
    A tail that merely looks like a farm is dropped; one the record itself files as the
    surname is kept, without the preposition, which is the form written by hand.

    **Only when the truncation leaves ONE token.** `Ragnhild Toresdatter Håland i Gjesdal`
    still becomes `Ragnhild Toresdatter Håland`: she has a name either way, and the rescue is
    for the case where the label would otherwise be a bare given name.

    **Measured over the corpus: 19 labels move.** `Ånon Byre`, `Henrik Hebnes`, `Peder Mælum`,
    `Arne Tomb`, `Olav Tomb`, `Gyrid Øvrebø`, `Sigrid Frang`, `Børild Tjørn`, `Bjorn Grude`,
    `Louis Steyn`, four `Chiang`s. Reading them is what set the `av` exclusion:
    `Sigward i av Norge` files `av Norge` as its surname, which is a country, so a rescued tail
    that itself opens with a territorial word is refused.

    **`Marina til Jylland` -> `Marina Jylland` is the one to watch.** Jylland is a Danish
    region, so it is the `Judith of Flanders` shape the ruling excludes — but Geni files it in
    her `SURN`, and nothing in the data separates a farm from a region without a gazetteer,
    which is the inference this repo refuses everywhere else. The field is the evidence.
    """
    if not label or not truncated or truncated == label:
        return truncated
    if len(truncated.split()) != 1 or not label.startswith(truncated):
        return truncated
    parts = label[len(truncated):].strip().lstrip(",").strip().split()
    # **A NOBILIARY SURNAME AFTER A TITLE IS THE FAMILY NAME.** Found 2026-09-26 on
    # `Q141550395`, created as bare `Hemma` and corrected by hand to `Hemma von Öhningen`. Geni
    # files her `Hemma Countess of /von Öhningen/`: the title sits in `GIVN` and her own `SURN`
    # is the particle name, so the tail the title rule cuts ends with her family name. Kept when
    # the cut leaves one token and the tail ENDS with her own `SURN`/`_MARNM` opening with a
    # particle -- `Rosemarie Baroness von Arnim`, `Walram count von Jülich`, `Marie Comtesse de
    # Ponthieu`. `Judith of Flanders` is untouched: her record files no surname.
    tail = " ".join(parts)
    for own in (surn, marnm):
        own = " ".join((own or "").split()).rstrip(",")
        if (len(own.split()) > 1 and own.split()[0] in NOBILIARY_PARTICLES
                and tail.endswith(own) and tail != own):
            return f"{truncated} {own}"
    # ⛔ **A TAIL THAT ENDS ON THE PERSON'S OWN SURNAME KEEPS IT.** Error report 2026-10-03,
    # `Q141633473`: Geni files `Peder of Finland` in `GIVN` and `Samuelsson` in `_MARNM` with `SURN`
    # empty (the field is then his own name), so the title rule cut `of Finland Samuelsson` and he
    # was created as bare `Peder`. The territorial words go; the surname his record files stays.
    # Narrow on purpose (a specific issue is not a general rule): `SURN` empty, the `_MARNM` one
    # patronymic token, and the cut tail ends with it. A general "keep any trailing own surname"
    # measured 521 labels, many wrong (`King Ranald`, `Francesco Parma`).
    own = " ".join((marnm or "").split()).rstrip(",")
    if (not (surn or "").strip() and len(own.split()) == 1 and is_patronymic(own)
            and tail.endswith(" " + own)
            # `Konen til Ævar Ketilsson` is "the wife of": a relationship word is not a given name.
            and truncated.casefold() not in {"konen", "kona", "hustru", "enke", "wife", "widow",
                                             "mother", "daughter", "son", "datter", "dotter"}):
        return f"{truncated} {own}"
    if len(parts) < 2 or parts[0].casefold() not in FARM_OPENERS:
        return truncated
    rest = " ".join(parts[1:])
    if rest.split()[0].casefold() in TERRITORIAL_OPENERS | TITLE_CONNECTIVES:
        return truncated
    # **The field usually carries the preposition too, and an exact comparison misses it.**
    # `Arne /på Tomb/` files `SURN` = `på Tomb`, `Marina /til Jylland/` files `til Jylland`.
    # Geni is inconsistent about it — `Ånon`'s `SURN` is the bare `Byre` — and either spelling
    # is the same claim about the same person. **This is 9 of the 19**: matching the exact
    # string alone rescued only 10.
    def _bare(field):
        tokens = (field or "").split()
        if tokens and tokens[0].casefold() in FARM_OPENERS:
            tokens = tokens[1:]
        return " ".join(tokens)

    if rest not in (surn, marnm, _bare(surn), _bare(marnm)):
        return truncated
    # Geni files `SURN` as `Steyn,` for `6000000121567998946`, comma included. A trailing
    # comma is punctuation the field carries, not part of the surname, and `drop_label_title`
    # already ends with the same `rstrip` on its own output.
    return f"{truncated} {rest}".rstrip(",").strip()


def is_suffix_title(token: str) -> bool:
    """True when this `NSFX` token is a title rather than part of the name."""
    if not token:
        return False
    if not any(ch.isalnum() for ch in token):
        return True
    low = token.casefold()
    return low in NAME_SUFFIX_TITLES or token.strip("()[]{}").casefold() in NAME_SUFFIX_TITLES


def drop_leading_title(field: str) -> str:
    """A name field with its LEADING title tokens removed. `Graf von Maltzahn` -> `von Maltzahn`.

    **The other end from `drop_title_tail`, and it needs its own rule.** `Q110410743` carries
    `_MARNM` = `Graf von Maltzahn, Freiherr zu Wartenberg und Penzlin`, so the title comes
    FIRST and the name follows it; truncating from the title, as the tail rule does, would
    have emptied the field. It emitted `P734` *family name* `Q1158367` **Graf**.

    **Never to empty.** A field whose only token is a title keeps it — `Anna King` has `King`
    as her whole surname, and 17 people carry `King` as a suffix while far more carry it as a
    name. One token left is where this stops.
    """
    toks = (field or "").split()
    while len(toks) > 1 and toks[0].strip("()[]{}").casefold() in _LEADING_TITLES:
        toks.pop(0)
    return " ".join(toks)


def drop_leading_territorial(field: str) -> str:
    """`""` when a name FIELD opens with a territorial word — the whole field is a place.

    **A field may be emptied; a label may not.** `drop_title_tail` skips index 0 on purpose,
    because truncating a whole label leaves a person with no name at all. A `SURN` or `_MARNM`
    is different: `Q2705969` *Guaimar II of Salerno Gybbosus* carries `_MARNM` = `of Salerno`,
    which is entirely a territorial designation, and skipping its first token let `Salerno`
    through as a `P734` *family name*. Nobody's family name is `Salerno` here.

    Case decides `i` from `I` exactly as everywhere else, and a lone opener with nothing after
    it is a name token that happens to look like the preposition.
    """
    toks = (field or "").split()
    if len(toks) < 2:
        return field
    first = toks[0].strip(",")
    if first == "I":
        return field
    return "" if first.casefold() in TERRITORIAL_OPENERS else field


def drop_name_suffix(label: str, nsfx: str) -> str:
    """`label` with its whole `NSFX` removed. The suffix is never a name component.

    **Ruled 2026-09-04:** the name suffix is never involved, and nothing inside it is ever
    translated. The components are the father name, the middle name, the first name and the last
    name; `NSFX` is none of them.

    **This supersedes `drop_title_suffix`, which kept the ordinals in the name.** The 09-04
    ruling *drop titles, keep ordinals* is not contradicted: an ordinal stays available as
    `P7338` *regnal ordinal*, a QUALIFIER on the given name, and stays in the rendered label.
    What it stops being is a `P735` or `P734` of its own, which it never should have been —
    `II` is not a name.

    Removal is by exact trailing match against the person's own suffix, so nothing else can be
    taken, and never to empty.
    """
    if not label or not nsfx:
        return label
    toks = label.split()
    suffix = nsfx.split()
    while len(toks) > 1 and suffix and toks[-1] == suffix[-1]:
        toks.pop()
        suffix.pop()
    return " ".join(toks).strip() or label


def drop_title_suffix(label: str, nsfx: str) -> str:
    """`label` with the TITLE part of its own `NSFX` removed, and nothing else.

    **The exactness is the safety.** Only a trailing token that the person's OWN `NSFX` holds
    is considered, so `Anna King` keeps her surname while
    `Dániel IV Esterházy de Galántha Graf` loses the `Graf` Geni put in the suffix field. A
    word list applied to any trailing token would have taken `King`: 17 people carry it as a
    suffix and far more carry it as a surname.

    An ordinal in the suffix stays where it is — `Robert VII` keeps its `VII` — which is the
    half of the 2026-09-04 ruling that says *keep ordinals*.
    """
    if not label or not nsfx:
        return label
    toks = label.split()
    suffix = nsfx.split()
    while toks and suffix and toks[-1] == suffix[-1]:
        if not is_suffix_title(toks[-1]):
            break
        toks.pop()
        suffix.pop()
    return " ".join(toks).strip() or label


def drop_description_suffix(label: str, nsfx: str) -> str:
    """`label` with a DESCRIPTION marker out of its own `NSFX` removed. `ogift` and its kin.

    **Ruled 2026-09-07** on `Q141313961`, live as *Helena Maria Linnerhielm ogift*: `ogift` is
    a suffix that should never have been treated as part of the name, and it needs correcting on
    everyone whose label carries it. `ogift` is Swedish for *unmarried*.

    **The token was never a name statement and the machinery for that already existed.** It
    sits in `_DESCRIPTION`, whose own comment reads *"a description of the person, never a
    name"*, so `drop_title_suffix` has always kept it out of `P735` *given name* and `P734`
    *family name*. What nothing removed it from is the LABEL, because
    `build-display-names.py` concatenates `givn + surn + NSFX` into `display_name` and
    `derive-labels.py` takes that string whole. § *A TITLE IS NOT A NAME* says the tail rule
    *"does not touch the LABEL"* and leaves what a label should read as a separate question;
    this answers it for one class of token and for no other.

    **Scoped to `_DESCRIPTION`, deliberately.** `drop_title_suffix` would strip this label and
    also `Graf`, `Queen` and `Knight` from every label carrying one, which is a far larger
    change than the one asked for, and reverses an existing ruling rather than extending it. A
    title is a thing a person was; a description marker is an annotation about the record.

    **The person's OWN `NSFX`, never a bare word list** -- the same exactness that keeps
    `Anna King` her surname. 34 people carry `Twin` or `Infant` somewhere in a *name* field
    and are untouched here; only a token the profile itself files as a suffix is removed.

    **The comma that introduced the marker goes with it**, so `Josiah Wood I, twin` becomes
    `Josiah Wood I` and never `Josiah Wood I,` -- the rule
    `normalise_generation_suffix` already carries for the same reason.

    **Never to empty.** A label that is nothing but a marker keeps it: an item labelled
    nothing at all is worse than one labelled oddly, and `label_for` is the one place a label
    is emptied on purpose.
    """
    if not label or not nsfx:
        return label
    toks = label.split()
    suffix = nsfx.split()
    while toks and suffix and toks[-1] == suffix[-1]:
        if toks[-1].strip("()[]{}.,").casefold() not in _DESCRIPTION_MARKERS:
            break
        toks.pop()
        suffix.pop()
    out = " ".join(toks).strip().rstrip(",").strip()
    return out or label


def _drop_unpartnered_brackets(text: str) -> str:
    """`text` without bracket characters that have no partner (`Ålesdatter?)` -> `Ålesdatter?`)."""
    out, depth = [], 0
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            if depth == 0:
                continue
            depth -= 1
        out.append(ch)
    if depth:
        kept, remaining = [], depth
        for ch in reversed(out):
            if ch in "([" and remaining:
                remaining -= 1
                continue
            kept.append(ch)
        out = list(reversed(kept))
    return "".join(out)


def creation_label_debris(label: str, nsfx: str = "") -> tuple[str, str]:
    """`(label, alias)` for a NEW item: the label with source debris taken out.

    The error report from the audit of batch `8bb75afff` (2026-10-06): five creations went to
    `mul`/`en` carrying what Geni had in the name line and nothing removed. Every other rule in
    this module was in place; the creation block simply never ran these shapes through one.

    - `NN Guttormsdatter Ålesdatter?)` (Geni writes `NN Guttormsdatter / Ålesdatter?)`): an
      unpartnered bracket and an uncertainty `?`. The bracket goes, a `?` stuck to a word goes,
      and a token that is nothing but `?` is an unknown name, `NN`.
    - `Aude de Cornouailles Queen Consort of Brittany. France`: the whole tail is her `NSFX`.
      § *A TITLE IS NOT A NAME — Geni already said so in `NSFX`. Drop titles, keep ordinals.*
      So the person's OWN `NSFX` comes off the end unless it is an ordinal or a generation
      suffix (`Acfred … II` keeps `II`), by exact trailing match as in `drop_name_suffix`.
    - `Lars Dansson (Stolpe)`, `Acfred De Carcassone (de Montignac) II`: a bracketed part is
      another name for the person, not part of the label. It comes out of the label, and the
      form with the brackets opened (`Lars Dansson Stolpe`) is returned as the alias.
    - `Peder Svensson Gubbe, Gavelius`: a comma separates alternatives. The label is what
      comes before it, and the alias is the label with the first alternative swapped for the
      rest (`Peder Svensson Gavelius`). A comma before an ordinal or generation suffix
      (`Tore Underberge, III`, the recorded form) is not a separator and stays.

    **New items only.** `derived-labels.csv` is not changed: an established item's label is
    not touched by this. Never to empty: a label with no letter left is `NN`.
    """
    if not label:
        return label, ""
    text = " ".join(label.split())
    # The person's own NSFX, unless it is an ordinal or generation suffix.
    suffix = " ".join((nsfx or "").split())
    if suffix and not generation_suffix_key(suffix) and not all(
            is_numeral(t) for t in suffix.replace(",", " ").split()):
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)].rstrip(" ,")
    text = _drop_unpartnered_brackets(text)
    # `?` as a whole token is an unknown name; glued to a word it is an uncertainty mark.
    toks = ["NN" if re.fullmatch(r"\?+", t) else t.strip("?") or t for t in text.split()]
    toks = [t for i, t in enumerate(toks) if not (t == "NN" and i and toks[i - 1] == "NN")]
    text = " ".join(toks)
    alias = ""
    if re.search(r"\([^()]*\)|\[[^\[\]]*\]", text):
        alias = " ".join(re.sub(r"[()\[\]]", " ", text).split())
        text = " ".join(re.sub(r"\s*(\([^()]*\)|\[[^\[\]]*\])", " ", text).split())
    m = re.match(r"^(.*?)\s*,\s*(.+)$", text)
    if m:
        tail = m.group(2).strip()
        if not (generation_suffix_key(tail) or all(is_numeral(t) for t in tail.split())):
            head = m.group(1).strip()
            words = head.split()
            # Only a single capitalised word is an alternative name; `kasztelan kaliski` is
            # an office, and it simply goes.
            if not alias and len(words) > 1 and re.fullmatch(r"[^\W\d_a-z][^\W\d_]*", tail):
                alias = " ".join(words[:-1] + [tail])
            text = head
    if not re.search(r"[^\W\d_]", text):
        text = "NN"
    if alias == text:
        alias = ""
    return text, alias


def drop_title_tail(label: str) -> str:
    """`label` with a trailing title or territorial phrase removed. See `TITLE_WORDS`.

    A title word counts only when a connective follows it, which is what separates
    `Óláfr Guðrøðarson king of Man` from `Sarah Bishop`, `Anne Greve` and `Anna King` --
    real surnames that a bare word list would have destroyed. Measured over the 1,295,226
    labelled people: **10,619 truncate and 5,945 are left alone**, and reading the second
    list is what established that the connective is doing the work.

    Truncation is at the EARLIEST title word once ANY of them qualifies, so a stack ending
    in a qualifying phrase takes the whole stack -- `Prins, Hertig av Västergötland` goes as
    one. That was checked rather than assumed: **171 labels stack titles that way and every
    one is genuine**, with no `Anna King` among them.

    `I` is never a territorial opener: it is the Roman numeral one, and Norwegian `i` means
    *in*. Case decides, exactly as `build-garborg-day._drop_territorial` had it.
    """
    toks = (label or "").split()
    idx = None
    for i, t in enumerate(toks):
        if not i:
            continue
        stripped = t.strip(",")
        bare = _bare_word(t)
        # A territorial opener needs something after it: a trailing `i` with nothing following
        # is a name token that looks like the preposition, and truncating there deletes a real
        # name. Case is what separates Norwegian `i` (*in*) from the regnal `I`, and is never
        # folded -- `Reinoud I van Brederode` lost its whole name to that once.
        if bare in TERRITORIAL_OPENERS and i + 1 < len(toks):
            if stripped == "i" or (stripped != "I" and stripped.casefold() in TERRITORIAL_OPENERS):
                idx = i if idx is None else min(idx, i)
                break
        if bare in TITLE_WORDS:
            if idx is None:
                idx = i
            nxt = _bare_word(toks[i + 1]) if i + 1 < len(toks) else ""
            if nxt in TITLE_CONNECTIVES:
                break
    else:
        # No qualifying phrase: every title word seen was a bare one, so keep the name whole.
        return label
    return " ".join(toks[:idx]).strip() or label



#: ⛔ **ROMANCE PATRONYMICS ARE A CURATED SET, NOT A RULE, AND THE MEASUREMENT IS WHY.**
#: Ruled 2026-09-14 that Romance support was missing and *"they are the hardest and the most
#: dead"*. Measured 2026-09-15, and the instruction was right on both counts.
#:
#: The endings are common and they are not diagnostic. Over 1,856,260 people: **`-es` 50,863,
#: `-ez` 14,540, `-ian` 14,281**, `-iz` 1,412, `-oz` 479, `-az` 332. So the same three guards
#: the patronymic PAIRS needed were applied, and each one is load-bearing:
#:
#:     3,381  distinct Romance-ending tokens in the corpus
#:        93  after LOCALITY -- borne by somebody in the universe
#:        10  after THE FATHER -- the stem, with its nominative vowel restored, is a given
#:            name borne here: Fernandez -> Fernando, Alvarez -> Alvaro
#:         3  after THE RATIO
#:
#: **The ratio guard is the one this case needed and the pairs did not.** `Johannes` passes the
#: first two — it ends `-es`, and `Johann` is a given name here — and `Johannes` is **used as a
#: given name 10,742 times against once as a surname**. A rule that made it a patronymic would
#: rename ten thousand people after a father called Johann. So a token used as a given name more
#: often than as a surname is a given name, whatever it ends in.
#:
#:     alvarez     33 given / 296 surname   10%   patronymic
#:     fernandez   43 / 343                 11%   patronymic
#:     fernandes  135 / 185                 42%   patronymic
#:     hughes      39 / 43                  48%   REFUSED -- English, fossilised, and the same
#:                                                class as the Williamson the pairs rejected
#:     johannes 10742 / 1                  100%   REFUSED -- a given name
#:
#: **Three tokens is the honest answer**, and it is why this is a set and not a regex: the
#: universe is Scandinavian, so Iberian patronymics barely occur in it. A rule would carry all
#: the risk of `-es` for no more coverage than naming the three. Add to this list when a fourth
#: actually appears, with the same three tests run against it.
ROMANCE_PATRONYMIC = frozenset({"alvarez", "fernandez", "fernandes"})


def is_patronymic(token: str) -> bool:
    """True for a suffix form (`Jonsdatter`) or a joined particle form (`ben Phinhas`)."""
    if not token:
        return False
    if " " in token:
        return token.split(" ", 1)[0].casefold() in PATRONYMIC_PARTICLE
    if token.casefold() in ROMANCE_PATRONYMIC:
        return True
    return bool(PATRONYMIC.match(token))


#: A Latin GENITIVE ending, longest first. `Olai` is *of Olaus*, `Petri` *of Petrus*,
#: `Johannis` *of Johannes*, `Andreae` *of Andreas*, `Svenonis` *of Sveno*. Swedish and
#: Finnish clergy of the 16th to 18th centuries are named this way as a matter of course --
#: `Olaus Petri Niurenius`, `Nicolaus Olai Plantin`, `Johannes Benedicti`, `Petrus Martini`.
LATIN_GENITIVE_ENDINGS = ("onis", "ii", "is", "ae", "æ", "i")

#: The nominative endings a stem is put back into, to be checked against the father's own given
#: name: `petr` -> `petrus`, `johann` -> `johannes`, `jon` -> `jonas`, `sven` -> `sveno`,
#: `laurent` -> `laurentius`, and `samuel` -> `samuel` for the third declension, where the
#: nominative IS the stem.
LATIN_NOMINATIVE_ENDINGS = ("us", "ius", "es", "as", "os", "a", "o", "")

#: A Roman numeral, which `-i`/`-ii` otherwise matches: `VIII` reduced to a stem `vi` and was
#: confirmed 29 times before this was here.
ROMAN_NUMERAL = re.compile(r"^[ivxlcdm]+$", re.I)


def _fold(word: str) -> str:
    """Casefold, decompose and drop the diacritics, and spell `æ` out.

    `Andreæ` and `Andreae` are the same name written twice, and neither is `andrea`.
    """
    low = (word or "").casefold().replace("æ", "ae").replace("ø", "o")
    return "".join(c for c in unicodedata.normalize("NFD", low)
                   if not unicodedata.combining(c))


def latin_genitive_stems(token: str) -> list[str]:
    """Every nominative stem `token` could be the Latin genitive of, folded.

    `Petri` -> `petr` (Petrus), `Johannis` -> `johann` (Johannes), `Svenonis` -> `sven`
    (Sveno), `Andreae` -> `andre` (Andreas). More than one ending can match, so all are
    returned and the caller keeps whichever the father's own name confirms.
    """
    out, low = [], _fold(token)
    if " " in low or len(low) < 4 or ROMAN_NUMERAL.match(low):
        return out
    for end in LATIN_GENITIVE_ENDINGS:
        if low.endswith(_fold(end)) and len(low) - len(_fold(end)) >= 2:
            stem = low[: -len(_fold(end))]
            if stem not in out:
                out.append(stem)
    return out


def latin_patronymic(token: str, father_given: str) -> bool:
    """Whether `token` is a Latin genitive patronymic, CONFIRMED by the father's given name.

    **Ruled 2026-09-05**, after `Olofsson` and `Olai` were linked by hand and the model was
    still reading `Olai` as a family name: detect the form, then confirm it against the father's
    own given name, so `Petri` on an Italian is not swept up.

    **The confirmation reconstructs the NOMINATIVE and compares it as a string.** `Olai` ->
    `olaus`, and the father must be recorded `Olaus`. Nothing is folded but case and
    diacritics, and that strictness is the whole discriminator -- `_skeleton`, which
    `patronymic_or_surname` uses, is far too permissive here: it confirmed `Morris` from a
    father `Meir`, `Zachris` from `Zacharias`, `Kylili` from `Kylilis` and `Maakebzgi` from
    `MAKebzgi`, none of which is a Latin genitive of anything.

    **The father's GIVEN name, not his whole label**, for the same reason. Matching any token
    of the label let a Cypriot `-is` surname confirm its own inherited form.

    **A token the father carries himself is inherited, not derived**, and returns `False`: the
    son of `Olaus Petri` is `Olai`, never `Petri`, so a `Petri` whose father is also `Petri`
    is a family name that began as a patronymic a generation or more back. Same rule, and the
    same reasoning, as `patronymic_or_surname` applies to the `-son` forms.

    Measured over the corpus: **98,459 tokens match the shape** and this confirms **3,264**.
    """
    return bool(latin_patronymic_source(token, father_given))


def given_name_run(words):
    """The father's GIVEN names — the only position a patronymic source may come from.

    **Reported 2026-09-07** on `Q141336969` and `Q141290188` carrying `P144` *based on*
    `Q58785388` *Junna*: neither is based on that Junna, and the way patronymic sources were
    being defined was wrong.

    `Junna` is the farm name in `Juho Niilonpoika Junna`. The source walk read **every word** of
    the father's label, so a surname three positions along could attest a patronymic — while the
    Latin-genitive branch beside it already read `dad.split()[0]` and could not.

    **The fix is position, not a threshold, and the census is why.**
    `reports/patronymic-source-attestation.tsv` measures every (token, source) pair; both floors
    proposed for it are refuted there. A father-count floor at `>= 2` takes the whole derivation
    off **2,654 tokens**, because a token three people bear has at most three attesting fathers.
    A share floor drops mostly *good* pairs — `johnsen ← Johannes` (8 fathers), `henriksen ←
    Henrich` (38), `olsson ← Olaus` (4) are real spellings of one name, and dropping them is what
    the multi-valued ruling exists to prevent. Even the tightest blend leaves 168, and reading
    all 168 shows `knutsen ← Canuti` and `mortensen ← Martinus` among them.

    **This drops 64 pairs and 47 thin tokens lose their derivation**, and every flagged pair is
    in the 64: `johansson ← Junna`, `larsson ← Luur` (from `Anders Andersson Luur`),
    `bjørnsen ← Brun`, `andersen ← Aanderaa`, `jensen ← in`. A second group falls out for free —
    `jesenhausen ← Jesenhaus`, `ekmansson ← Ekman`, `lüttringhausen` — inherited German and
    Swedish surnames that `patronymic_or_surname` had let through and whose "source" was the same
    family name in the father's surname slot.

    The run stops at the father's own patronymic, which is what separates the given names from
    everything after them: `Juho Niilonpoika Junna` → `Juho`, `Anders Andersson Luur Läraktig` →
    `Anders`. A label with no patronymic in it gives up its **last** token instead, since that is
    the surname slot — `Christopher Andreas Brun` → `Christopher Andreas`. A single-token label
    is all given name.
    """
    out = []
    for w in words:
        if PATRONYMIC.match(w):
            break
        out.append(w)
    if len(out) == len(words) and len(words) > 1:
        out = list(words[:-1])
    return out or list(words[:1])


#: **The Latin given names and the vernacular forms the same man was recorded under**, folded.
#: Ruled 2026-09-24 (a hand-written table, nothing inferred): `Ericus Petri` is the son of a man
#: the tree records as `Per`, not `Petrus` -- clergy latinised their own names, not their
#: fathers' -- so matching the genitive only against a LATIN father left `Erici`, `Olai`, `Petri`
#: and `Olavi` classed as second given names, their bearers on `P735` and never `P5056`.
#: ⛔ **A PATRONYMIC REQUIRES THE FATHER. Ruled 2026-09-25**, reversing the father-free `-ae` rule of
#: 2026-09-24 (*"Jonæ is a patronymic thing"*): *"patronymics are supposed to require the father
#: ... if the father has the Latin derived name"*. `Jonæ` is a patronymic when the father is Jonas
#: or Jon, and `latin_patronymic` already tests exactly that, `-ae` stems included. The bypass that
#: skipped the father (`ae_patronymic`, with its `LATIN_AS_NAMES`) is deleted: it read the Tübingen
#: `Andreae` family (~62), Danish `Zachariae` and Romanian `Nicolae` as patronymics
#: (`reports/name-rule-census/ae.csv`).
LATIN_VERNACULAR = {
    "petrus": {"per", "pehr", "peder", "peter", "petter", "peer", "par"},
    "olaus": {"olof", "olov", "ole", "ola", "olav", "oluf", "olle"},
    "olavus": {"olav", "olof", "olov", "ole", "oluf"},
    "ericus": {"erik", "eric", "erick", "erich"},
    "andreas": {"anders", "andor"},
    "laurentius": {"lars", "lorens", "laurits", "lauritz"},
    "johannes": {"johan", "jon", "jons", "hans", "jens", "johann", "jan"},
    "nicolaus": {"nils", "niels", "nikolaus", "claus", "klaus"},
    "magnus": {"mans", "mogens"},
    "benedictus": {"bengt", "bent"},
    "martinus": {"marten", "morten", "martin"},
    "matthias": {"mats", "matts", "mattias", "mads"},
    "jacobus": {"jakob", "jacob", "jacop"},
    "paulus": {"pal", "poul", "paul"},
    "canutus": {"knut", "knud"},
    "georgius": {"goran", "joran", "jorgen", "jurgen", "orjan", "georg"},
    "gregorius": {"gregers", "greger"},
    "christophorus": {"kristoffer", "christoffer", "stoffer"},
    "michael": {"mikael", "michel", "mickel", "mikkel"},
    "thomas": {"tomas"},
    "sveno": {"sven", "svend"},
    "haquinus": {"hakan", "hakon"},
}


def patronymic_culture(token: str) -> str:
    """The `P3831` role naming a patronymic's culture, or `''` (see `LATIN_PATRONYMIC_ROLE`).

    Scandinavian by its suffix (`Ersson`, `Jonsdotter`, `Pedersdtr`); Latin when it is no
    vernacular form and ends in a Latin genitive (`Erici`, `Jonæ`, `Svenonis`). The caller has
    already established it IS a patronymic, with the father; this only names the culture.
    """
    if SCANDINAVIAN_PATRONYMIC.match(token or ""):
        return SCANDINAVIAN_PATRONYMIC_ROLE
    if token and not is_patronymic(token) and _fold(token).endswith(
            tuple(_fold(e) for e in LATIN_GENITIVE_ENDINGS)):
        return LATIN_PATRONYMIC_ROLE
    return ""


def latin_patronymic_source(token: str, father_given: str) -> str:
    """The father's given name `token` is the Latin genitive of, or `""`.

    The same test as `latin_patronymic` and the answer it found: `Olai` against a father
    recorded `Olaus Olof` returns `Olaus`, which is the name the patronymic derives from and
    so the `P144` *based on* target for the name item.
    """
    stems = latin_genitive_stems(token)
    if not stems or not father_given:
        return ""
    givens = {}
    for t in re.split(r"\s+", father_given.strip()):
        if t:
            givens.setdefault(_fold(t), t)
    if _fold(token) in givens:
        return ""
    for stem in stems:
        for end in LATIN_NOMINATIVE_ENDINGS:
            if stem + end in givens:
                return givens[stem + end]
    # The father recorded in the vernacular: `Petri` under a father `Per`. The source is the
    # name he is recorded by, so `P144` points where his own `P735` does.
    for stem in stems:
        for end in LATIN_NOMINATIVE_ENDINGS:
            for vernacular in LATIN_VERNACULAR.get(stem + end, ()):
                if vernacular in givens:
                    return givens[vernacular]
    return ""


#: ⛔ **A CONJUNCTION JOINS TWO HALVES OF ONE FAMILY NAME. IT DOES NOT SEPARATE TWO NAMES.**
#:
#: `Mangold von Thurgau und Nellenburg` split on whitespace and `und` became a `P734` *family
#: name* with 8 bearers. Refusing `und` as a name -- which `NOT_NAME_WORDS` now does -- stops the
#: junk item and does nothing for the person, who still ends up with `Thurgau` and `Nellenburg`
#: as two unrelated surnames instead of the one he has. § *PARSE PATRONYMICS BY FORM. Never
#: parse a name positionally* is the rule being broken, and it is broken in the SPLITTER.
#:
#: **Censused over `reports/display-names.csv`, 1,020,983 non-empty `SURN` fields: 10,741 are
#: conjunction-joined.** They are not noise and they are not errors:
#:
#:     167  Natt och Dag                      the Swedish noble house, *Night and Day*
#:      49  Oxenstierna af Korsholm och Wasa
#:      43  Durán y Chávez                    43  Reuß zu Weida
#:      40  Lillieheök af Gälared och Kolbäck  29  de Castilla y León
#:      22  Riedesel zu Eisenbach             20  von Thurn und Valsassina
#:      19  von Regenstein und Blankenburg    17  von und zu Daun
#:      15  Grant of Freuchie                 14  de Thoire et Villars
#:      14  Fernández de Córdoba y Enríquez de Ribera
#:
#: **The connector must have a name on BOTH sides.** That is what separates `Natt och Dag` from
#: a trailing `och` naming nobody, and it is the same letter-on-each-side shape the punctuation
#: rule uses for the hyphen and the apostrophe. A leading or trailing connector is left exactly
#: where it is, to be refused by `NOT_NAME_WORDS` as before.
#:
#: **This runs on `SURN` only.** `und` also occurs 9 times in `GIVN`, but a given-name field is
#: a list of given names and joining across it would fuse two real forenames. The compound is a
#: property of a family name.
#: `af`/`av` are here for the same reason `of` and `zu` are: in `Oxenstierna af Korsholm och
#: Wasa` (49) and `Lillieheök af Gälared och Kolbäck` (40) the territorial particle is INSIDE
#: the family name, not a prefix to be dropped off the front of it. They join only between two
#: names, so a two-token `af Sweden` is untouched and `af` stays the particle it is there.
SURN_CONNECTORS = frozenset("""
    und and et ou och og oder y e of zu af av
""".split())


def _unwrap_surn(field: str) -> str:
    """A `SURN` that is ENTIRELY one bracketed span, unwrapped; anything else unchanged.

    `(Ulf af Horsnäs)` is the family name `Ulf af Horsnäs` written in brackets. Split on
    whitespace first and it becomes `(Ulf`, `af`, `Horsnäs)` -- and `(Ulf` was a `P734` with 5
    bearers, Christer, Johan, Erik, Johan and Märta Gudmundsson of Horsnäs among them.
    3,471 of 1,020,983 `SURN` fields carry a bracket.

    **Only the whole-field case.** `Høeg (Banner)` and `Janse(n) van Rensburg` are a different
    question -- is the bracketed part a variant, a second family, or an optional letter -- and
    answering it here would be inventing a naming rule in the splitter. Left alone.
    """
    f = (field or "").strip()
    for opener, closer in (("(", ")"), ("[", "]")):
        if f.startswith(opener) and f.endswith(closer) and closer not in f[1:-1]:
            return f[1:-1].strip()
    return f


def join_compound_surname(tokens: list[str]) -> list[str]:
    """`['Natt', 'och', 'Dag']` -> `['Natt och Dag']` -- one family name, not two plus a word.

    Joins greedily, so `Korsholm och Wasa` and a chain like `A y B y C` each come out whole.
    """
    if len(tokens) < 3:
        return list(tokens)
    out: list[str] = []
    i = 0
    while i < len(tokens):
        j = i
        # extend while the NEXT token is a connector with something after it
        while (j + 2 < len(tokens) + 0
               and j + 1 < len(tokens)
               and tokens[j + 1].strip(".,").casefold() in SURN_CONNECTORS
               and j + 2 < len(tokens)):
            j += 2
        out.append(" ".join(tokens[i:j + 1]))
        i = j + 1
    return out


def join_particles(tokens: list[str]) -> list[str]:
    """`['ap', 'Thomas']` -> `['ap Thomas']`, so a particle patronymic is ONE token.

    **Why joining rather than a per-loop special case.** The particle and the father's name are
    one patronymic — `name modelling.txt` models `Abisha III ben Phinhas ben Yittzhaq` as one
    `P5056` *patronym or matronym* per link — and every classifier here walks tokens one at a
    time. Joining first means `classify` and `classify_fields` need no lookahead and cannot
    disagree about it.

    **It also stops `ben` being thrown away.** `ben` is in `PARTICLES`, so `name_shape` dropped
    it and left `Phinhas` to be read as an ordinary name; `CLAUDE.md` records that it *"must
    never become a `P734` family name of its own"*, which was true and left it as nothing at
    all. Joined, the pair is the patronymic the model always specified.

    A trailing particle with nothing after it is left alone — it names nobody.
    """
    out: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t.strip(".,").casefold() in PATRONYMIC_PARTICLE and i + 1 < len(tokens):
            # **The particle takes everything up to the NEXT particle, not one token.**
            # Ruled 2026-09-04: `bin Haji Muhammad` is a single patronymic. `Haji` is an
            # honorific and the father is `Haji Muhammad`, so stopping after one token names
            # the wrong man. Stopping at the next particle is what keeps the chain intact:
            # `ben Phinhas ben Yittzhaq ben Shalma` stays three links rather than collapsing
            # into one, which is `name modelling.txt`'s worked example.
            j = i + 1
            while j < len(tokens) and tokens[j].strip(".,").casefold() not in PATRONYMIC_PARTICLE:
                j += 1
            out.append(" ".join(tokens[i:j]))
            i = j
            continue
        out.append(t)
        i += 1
    return out



#: ⛔ **A NOBILIARY PARTICLE IS PART OF THE FAMILY NAME.** Ruled 2026-09-26, reversing the
#: 2026-08-26 reading that particles go into the label and never into an item: *"the particles
#: are part of the name."* So `de Geer` is the family name `de Geer`, not `Geer`, and
#: `van der Noot` is one name. The label always kept them; now the `P734` item does too.
NOBILIARY_PARTICLE = {"von", "van", "vander", "de", "d.", "du", "des", "del", "della", "der",
                      "den", "di", "da", "das", "dos", "af", "av", "zu", "zur", "ter", "ten",
                      "le", "la"}


def join_nobiliary(tokens: list[str]) -> list[str]:
    """`['van', 'der', 'Noot']` -> `['van der Noot']`: a run of particles joins the name after it.

    Used on the SURNAME fields only, where a particle opens the family name; in `GIVN` the same
    words are connectives and stay apart. A trailing particle with nothing after it is left alone.
    """
    out: list[str] = []
    i = 0
    while i < len(tokens):
        j = i
        while j < len(tokens) and tokens[j].strip(",").casefold() in NOBILIARY_PARTICLE:
            j += 1
        if j > i and j < len(tokens):
            out.append(" ".join(tokens[i:j + 1]))
            i = j + 1
            continue
        out.append(tokens[i])
        i += 1
    return out


_ABBREVIATED = None


def expand_abbreviated(text: str, geni_id: str) -> str:
    """`Guri Pedersdtr. Foss` -> `Guri Pedersdatter Foss`, per person, from the census.

    `reports/abbreviated-patronymics.csv` (`scripts/census-abbreviated-patronymics.py`) decides
    each person's `-dtr` as `-datter` or `-dotter` and records why. **The rule lives here so both
    emitters apply it** (CLAUDE.md § *A GUARD IN ONE EMITTER IS NOT A GUARD*). Until 2026-09-26
    only the label was expanded, so the name model still read `Tørresdtr.`: `Q141550288` got no
    `P5056` at all, and the name-item creator minted `Alvsdtr.` (`Q141456302`) and `Rasmusdtr.`
    (`Q141442244`) as patronymic items.
    """
    global _ABBREVIATED
    if _ABBREVIATED is None:
        _ABBREVIATED = {}
        path = ROOT / "reports" / "abbreviated-patronymics.csv"
        if path.exists():
            with open(path, encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    _ABBREVIATED.setdefault(row["geni_id"], []).append(
                        (row["token"].rstrip("."), row["expansion"]))
    # ⛔ **THE TOKEN IS A WHOLE WORD, NEVER A SUBSTRING.** A plain `str.replace` found the census
    # token `Christensd` inside the already-written `Christensdatter` of the same person and
    # left `Christensdatteratter` (`Q141493185`, 2026-09-27). No letter either side, trailing
    # period optional -- the same pattern `expand-gedcom-abbreviations.py` has always used.
    out = text or ""
    for token, expansion in _ABBREVIATED.get(geni_id, ()):
        pat = re.compile(r"(?<![^\W\d_])" + re.escape(token) + r"\.?(?![^\W\d_])")
        out = pat.sub(lambda _m: expansion, out)
    return " ".join(out.split())


def expand_abbreviated_fields(fields: dict, geni_id: str) -> dict:
    """The same expansion over a person's `givn`/`surn`/`marnm`, for the name model."""
    if not fields:
        return fields
    return {**fields, **{k: expand_abbreviated(fields[k], geni_id)
                         for k in ("givn", "surn", "marnm") if fields.get(k)}}

def _bare_word(token: str) -> str:
    """The token stripped of the punctuation Geni wraps these in.

    `(--stillborn--)` occurs 11 times and `(dødfødt)` 6, so a plain casefold misses both.
    """
    return re.sub(r"[^0-9A-Za-zÀ-ÿ]+", "", token).casefold()


def is_description(givn: str) -> bool:
    """True when this `GIVN` field is a description of a stillbirth rather than a name."""
    return any(_bare_word(t) in DESCRIPTION_MARKERS
               for t in re.split(r"\s+", (givn or "").strip()) if t)


#: **⛔ A NUMERAL IS NOT A NAME, IN ANY NOTATION.** Ruled 2026-09-13: *"why are you allowing any
#: numerals at all? None of them are names."* And the scope, ruled in the same breath: *"This
#: isn't even about what gets into labels. This is about what gets listed as a name and has an
#: object made about it."* So refusing one here removes a `P735`/`P734` name ITEM and touches no
#: label -- a regnal ordinal keeps its place in `mul` exactly as before, because that is decided
#: in `derive-labels.py` and not here.
#:
#: **The Roman form is drawn from the corpus rather than from the alphabet**, which matters: a
#: blanket *"every character is one of IVXLCDM"* refuses `di` (21,960), `Li` (1,047), `il`,
#: `im`, `ll` and `Liv` -- real particles and a real Chinese surname. Counted over every `.ged`,
#: the split is by case and by shape:
#:
#:     ordinals   I 33,450   II 31,776   III 15,436   IV 8,896   V 5,958   VI 3,543 ...
#:     initials   D 4,736    M 2,562     C 1,647      L 1,344
#:     words      di 21,960  i 3,498     il 1,208     Li 1,047  Liv 521
#:
#: `D`/`M`/`C`/`L` are single-letter INITIALS -- they never appear as ordinals in a name, and
#: 500/1000/100/50 are not numbers anyone is styled with. So the pattern is the ordinal
#: sequence itself, uppercase, built only from `I`/`V`/`X`, which admits `I` through `XXXIX` and
#: nothing else.
ROMAN_ORDINAL = re.compile(r"^X{0,3}(IX|IV|V?I{0,3})$")

#: The CJK numerals, and `世` -- the generation marker that pairs with them in `2世` / `二世`.
CJK_NUMERALS = set("〇一二三四五六七八九十百千万億零壱弐参拾世")


#: A middle initial: one letter, with or without its full stop. Never a marker; see
#: `classify_fields` § *AN INITIAL OR A NUMERAL IS NOT A MARKER*.
#: **LATIN letters only.** A single Han or Hangul character is a whole name -- `陳`, `李`, `김`
#: are family names, 184 single-character plan rows are mostly those -- and never an initial.
_MARKER_EXEMPT = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ]\.?$")


def is_numeral(token: str) -> bool:
    """True when the token is a number written in digits, Roman letters or CJK characters.

    **THE EMPTY-AFTER-STRIP HOLE, found 2026-09-14.** The strip set is there so `(3)` and `#1`
    read as the numbers they are. A token made ENTIRELY of those characters stripped to `""`,
    and `""` returned `False` -- *not a numeral* -- which every caller reads as *an ordinary
    name token, carry on*. Eighteen tokens escaped that way: `.` `..` `...` `-` `--` `(` `)`
    `,` `[` `]` `{` `}` `#` `(.)` `-.-` `()` `.,` `#.`

    `.` is the one that surfaced it, in a batch Emma read: a `CREATE` for a family name whose
    label is a full stop, six bearers pointed at it, Zerubbabel 3rd Exilarch among them. The
    2026-09-12 slash rule below was the same bug in a different character and caught `/` only
    because `/` is not in the strip set.

    `not_a_name` now refuses all eighteen before this is ever reached, so this branch is
    belt-and-braces -- but it is `is_numeral`'s own bug and other callers use it directly.
    """
    bare = (token or "").strip("().,-[]{}#")
    if not bare:
        return True                                  # nothing but punctuation
    if not any(ch.isalpha() for ch in bare):
        return True                                  # digits and punctuation only
    if ROMAN_ORDINAL.match(bare):
        return True                                  # I .. XXXIX, uppercase only
    # `2世` mixes a digit with the marker, so the digits are dropped before the test rather
    # than requiring every character to be in the CJK set.
    return all(ch in CJK_NUMERALS for ch in bare if not ch.isdigit())


#: **⛔ THE ONLY PUNCTUATION A NAME MAY CARRY IS A HYPHEN, FOR A DOUBLE-BARRELLED NAME.**
#: Ruled 2026-09-14: *"I thought we had specific logic against punctuation. The only valid
#: punctuation in a name at all is a dash for a doible barred name."* And on why it kept
#: shipping anyway: *"this area is too aggressively policed for any damage to still be on
#: wikidata ... I constantly told you that names were very heavily policed and over and over
#: again told you to change the fuckinh logic."*
#:
#: There WAS specific logic, and it was too narrow twice over. The note inside `name_shape`
#: below already claimed *"a stray `-`, `.` or `--` is caught by the same line"* -- false,
#: because `is_numeral` answered `False` for a token that stripped to nothing. And even working,
#: it only refused a token that was punctuation END TO END, so `Rd.`, `Mrs.`, `(Wife`, `"the`
#: and `[65]` passed as names on the strength of the letters sitting next to the junk.
#:
#: Measured over all 23,196 rows of `reports/name-item-plan.csv`: **854 tokens carry non-hyphen
#: punctuation and about a thousand `create` actions hang off them.** By class, every one of
#: which was going to get an item made about it:
#:
#:     .  316   Rd. (1,112 bearers)  NR. (839)  h. (393)  Mrs. (244)
#:     (  222   (Wife (287)  (ou (105)  (Istri (65)  (Kai (55)  (Bupati (44)
#:     '  196   d'Aragona (90)  d'Auvergne (88)  Ja'far (77)  -- and R' (179)  'el (74)
#:     )  180   )  (1)  (2)  (II)  (incognita)
#:     "   70   "the (189)  "der (146)  "le (97)
#:     []  52   [Versi (110)  [65] (57)  [Sigurdarson] (19)
#:     /   10   / (1,501 bearers)  N/A  vitad/Unknown
#:     :   10   1:  2:  Surname:
#:     #    8   #2 (125)  #1 (121)
#:     rest 35   ? , + & @ = ... and four INVISIBLE tokens of U+200E/U+200F alone
#:
#: **THE APOSTROPHE IS THE ONE PLACE THE RULE COLLIDES WITH REAL NAMES**, so it went to Emma
#: with those counts and was ruled the same day: *allow it INSIDE a word only*. A letter on both
#: sides keeps `d'Aragona`, `Ja'far`, `O'Brien`; leading or trailing refuses `R'`, `'el`, `ר'`
#: and `d´`. Same shape as the load-bearing apostrophe branch further down this file, which
#: already requires a letter on both sides before reading an apostrophe as a delimiter.
#:
#: **AND THE TOKEN IS NFC-NORMALISED FIRST, WHICH IS NOT A CARVE-OUT.** Seven tokens look
#: punctuated only because Geni wrote them decomposed -- `Ådneson`, `Håland`, `Strömberg`, `María`,
#: `Oñate`, `عَبْدُ` -- where the ring, diaeresis, acute or tilde is a separate combining
#: codepoint. Those are letters. Composing first is the correct classification, and it settles a
#: second defect nobody had named: the same surname was two different tokens, and so two
#: different name items, depending on how Geni happened to encode it.
#:
#: Scope is unchanged from the numeral rule above, and it is the reason this is safe to make
#: strict: refusing a token here removes a `P735`/`P734` name ITEM and touches no label.
#: `derive-labels.py` does not call this.
_APOSTROPHES = "'’ʼ´"


def not_a_name(token: str) -> bool:
    """True when the token carries punctuation a name may not carry.

    Everything is refused except letters, digits and combining marks; of punctuation only a
    hyphen or an apostrophe, and only with a LETTER ON EACH SIDE. Digits are left to
    `is_numeral`, which is a separate rule with its own reasoning -- this one must not start
    refusing `2世`.

    **THE SHAPE IS AN ALLOWLIST AND THAT IS DELIBERATE.** Ruled 2026-09-14: *"for name objects
    it’s better to create no name object than a bad one."* A denylist of known-bad characters
    is how this went wrong the first time -- `is_numeral`’s strip set named thirteen characters
    and `/` walked past it. A character nobody has thought about yet has to come out refused.

    The hyphen takes the same letter-on-each-side test as the apostrophe because the ruling is
    *"a dash for a doible barred name"* -- the dash is licensed by joining two names, not by
    being a dash. Six tokens in the plan are the other shape and all six are a double-barrelled
    surname that got cut in half: `Chavez-`, `Rodriguez-`, `Romo-`, `De-`, `Nord-` (15, 12, 9,
    6+6, 12 bearers). An item labelled `Chavez-` is worse than no item.
    """
    t = unicodedata.normalize("NFC", token or "").strip()
    if not t:
        return True
    # ⛔ **A SINGLE LATIN LETTER IS AN INITIAL, NOT A NAME, AND IT WAS MINTING ITEMS.**
    # Reported 2026-09-17 off the batch's own output: a `CREATE` for a `given name` item labelled
    # **`L`**, with `Len`/`Lmul`/`Lja`/`Lzh`/`Lko` all `"L"`, attached to `Hans L Stålbom` as
    # `P735` qualified `P3831` *middle name*. The comment above it read *"L -- given, 2 bearer(s)
    # in the batches"* -- two people share a middle initial, which is not two bearers of a name.
    #
    # The same hole produced `Q141488014`, created as a human labelled **`n`** with `ㄴ`, `恩` and
    # `ン` as its CJK readings: a single letter transliterated into three scripts, for a person
    # Geni records as `NN`. `not_a_name("n")` was False, so every guard in the repo passed it.
    #
    # ⛔ **`NN` IS NOT CAUGHT BY THIS AND MUST NOT BE.** `CLAUDE.md` § *`NN` is PRESERVED in
    # `mul`* is explicit, and this rule is length-one only. Nor does it touch CJK: a single Han
    # or kana character IS a name, and `CLAUDE.md` § *A middle initial keeps its Latin letter in
    # every language* keeps `L` as `L` wherever it legitimately appears **inside** a label. What
    # is refused is a single Latin letter standing alone AS one.
    # ⛔ **`L.` WITH THE PERIOD IS A LEGITIMATE NAME AND THE FIRST VERSION OF THIS REFUSED IT.**
    # Corrected 2026-09-17 within the hour: *"keep in mind 'L.' straight up is a legit wikidata
    # name you just fucked it up"*. The period is what makes it an abbreviated name rather than a
    # stray letter, and Wikidata models it as one. The rule stripped the period before testing,
    # so `L` and `L.` collapsed to the same token and both came back refused.
    #
    # So the test is length ONE, with nothing stripped: `L` is refused, `L.` passes.
    if len(t) == 1 and t.isascii() and t.isalpha():
        return True
    # And the period has to be LICENSED here, not merely tolerated: the allowlist below refuses
    # all punctuation except a hyphen or apostrophe between letters, so `L.` was already being
    # refused before the single-letter rule existed. One letter followed by a period is an
    # abbreviated name and Wikidata carries items for exactly that shape.
    #
    # ⛔ **AND THE LETTER HAS TO BE UPPERCASE.** `L.` is an initial; `h.` is an abbreviated
    # WORD, and the corpus is full of them -- Polish `h.` for *herbu* (`NN h. Nałęcz`), `kn.`,
    # `sv.`. The 2026-09-17 rule tested `isalpha` only, so every one of those passed as a name
    # for the same reason `L.` does, and the junk list in
    # `test_the_only_punctuation_in_a_name_is_a_hyphen` has named `h.` since 2026-09-14. An
    # initial is written uppercase and an abbreviated word is not, which is the whole of the
    # difference and costs nothing that the ruling was about.
    if (len(t) == 2 and t[1] == "." and t[0].isascii()
            and t[0].isalpha() and t[0].isupper()):
        return False
    # ⛔ **A TOKEN HERE CAN LEGITIMATELY BE SEVERAL WORDS, AND THIS RULE NEARLY KILLED THEM.**
    # `join_particles` has produced multi-word tokens since it was written -- `ben Phinhas`,
    # `bin Haji Muhammad`, `ap Thomas`, which is `name modelling.txt`'s own worked example --
    # and `join_compound_surname` now adds `Natt och Dag`. The first version of this rule walked
    # characters and refused the space, so every one of them came back `unknown`: the patronymic
    # chain the joiner exists to preserve, silently dropped. Caught 2026-09-14 the same hour it
    # shipped, by running the joiner's own examples through `classify_fields`.
    #
    # Each word is judged on its own and the whole is a name only if every part is. That keeps
    # the rule exactly as strict per word while letting a joined token through.
    parts = t.split()
    if len(parts) > 1:
        if all(part.casefold() in NOT_NAME_WORDS for part in parts):
            return True                              # `und und` names nobody
        # ⛔ **A CONNECTOR INSIDE A JOINED SURNAME IS NOT JUDGED AS A NAME, AND THE
        # SINGLE-LETTER RULE ABOVE ATE TWO OF THEM.** `join_compound_surname` makes
        # `Durán y Chávez` one token because it is one family name; this then split it back up
        # and asked whether `y` is a name. `y` is one ascii letter, so the 2026-09-17 rule said
        # no, and the whole surname came back `unknown` -- 43 bearers of `Durán y Chávez`, 29 of
        # `de Castilla y León`, and `e` does the same to the Portuguese and Italian forms.
        # The connector is the JOIN, not a part of the name, so it is skipped exactly as the
        # joiner treated it. Every other part is still judged in full.
        judged = [part for part in parts
                  if part.strip(".,").casefold() not in SURN_CONNECTORS]
        if not judged:
            return True                              # `y e` joins nothing to nothing
        return any(not_a_name(part) for part in judged)
    for i, ch in enumerate(t):
        # A COMBINING MARK IS PART OF THE LETTER IT SITS ON, and NFC does not always fold it in.
        # Latin and Cyrillic compose, so `A`+ring really does become `Å` -- but Arabic harakat
        # have no composed form at all, and `عَبْدُ` stayed five letters and four marks. Reading
        # those marks as punctuation refused a real Arabic given name, which is why the category
        # test is here as well as the normalisation: `Mn` non-spacing, `Mc` spacing, `Me`
        # enclosing. Found in this rule's own first test run, 2026-09-14.
        if ch.isalpha() or ch.isdigit()                 or unicodedata.category(ch) in ("Mn", "Mc", "Me"):
            continue
        if (ch == "-" or ch in _APOSTROPHES) and 0 < i < len(t) - 1                 and t[i - 1].isalpha() and t[i + 1].isalpha():
            continue
        return True
    return not any(ch.isalpha() for ch in t)


#: **⛔ A CONJUNCTION, AN ARTICLE AND AN ALIAS MARKER ARE NOT NAMES.** These are the leftovers
#: of a MULTI-TOKEN NAME SPLIT ON WHITESPACE -- `Mangold von Thurgau und Nellenburg` split into
#: pieces and `und` treated as one of them, which is § *PARSE PATRONYMICS BY FORM. Never parse a
#: name positionally* landing on a different field. The real fix is in whatever splits the
#: field; refusing the pieces here is the guard that holds while that is true, and it is free:
#: ruled 2026-09-14, *"There’s effectively zero cost for not creating a name object."*
#:
#: Every token below is a `create` in `reports/name-item-plan.csv` today, with its bearer count:
#:
#:     articles     los 233+77  the 173+133  las 83+21  el  la  le  lo  les  il  der die das
#:     conjunctions or 185+19   und 111+9    ou 106+12  and 66+29  et 28+6  og 17  och 5
#:     alias marks  dit 102+18  dite 43      aka 42     alias 17  born 10  known 8  nee 5
#:
#: ⛔ **`il` IS NOT HERE, AND THE CORPUS IS WHY.** It was, for about an hour on 2026-09-14, and
#: `test_the_roman_rule_is_the_ordinal_SEQUENCE_and_not_the_alphabet` caught it -- *"'il' lost
#: its name item"*. That test guards a count already recorded a few lines below `ROMAN_ORDINAL`:
#: `il` occurs **1,208** times as a real word in this corpus, beside `di` 21,960 and `Li` 1,047.
#: A word that is an article in one language is a name in another, and the corpus is the
#: arbiter, not the grammar. The same reasoning keeps `e` and `y` out of the refusals while
#: leaving them in `SURN_CONNECTORS`, where they are read POSITIONALLY -- between two names --
#: rather than refused wherever they appear.
#:
#: `los` and `las` belong in `PARTICLES` on the merits -- `de los Santos`, `de las Casas` -- but
#: they are NOT added there, because `PARTICLES` is read when labels are built and this rule is
#: about what gets an object made about it. Same scope as every other rule in this group.
#: The two title vocabularies folded once, because `name_shape` runs per token per person.
_TITLE_TOKENS = frozenset(t.casefold() for t in (set(_LEADING_TITLES) | set(NAME_SUFFIX_TITLES)))

NOT_NAME_WORDS = frozenset("""
    und and et ou och og oder eller or
    the der die das den dem el la le lo los las les
    aka alias dit dite genannt called known nee born
    of
""".split())


#: ⛔ **A PATRONYMIC IS CREATED IN A PAIR, AND THE PAIRING IS NOT MECHANICAL.** Ruled
#: 2026-09-14: *"We really should be always creating patronymics in pairs. Feminine and masculine
#: version in a pair in the quickstatements ... Bjornsdatter / Bjornsson would be made at the same
#: time. Honestly I am not 100% sure about all of this stuff. But I think the spelling equivalents
#: are just regional and there is a clear distinction there."*
#:
#: The regional distinction is real and was measured by LIFT over `reports/name-item-plan.csv`,
#: `P(female form | male form) / P(female form)`, which strips out `-sdatter` merely being the
#: commonest ending:
#:
#:     sen  -> sdatter  x1.13   Dano-Norwegian
#:     sson -> sdotter  x1.49   Swedish
#:     sson -> sdóttir  x2.49   Icelandic
#:
#: ⛔ **AND THE UNCERTAINTY WAS WARRANTED. Pairing every patronymic mints names nobody bore.**
#: Of 671 tokens missing a counterpart, mechanical pairing produces `Williamsdotter`,
#: `Jacksdotter`, `Watsdotter` — Anglo surnames that fossilised centuries ago — and
#: `Sachsdatter`, because **`Sachsen` is Saxony**. § *PARSE PATRONYMICS BY FORM* cannot save it:
#: the form `-son` is identical in Bergen and in Yorkshire and only the culture separates them.
#:
#: **Two guards, and both are needed.** Locality alone cuts 671 to 91 but still passes `Hessen`,
#: `Meissen` and `Nelson`, because people in our universe have German and English ancestry:
#:
#:     1. LOCALITY  the token is borne by somebody in the universe — the ledger, per
#:                  `CLAUDE.md` § *ONLY EVER EDIT THINGS IN THE UNIVERSE OR ONE STEP ADJACENT*
#:     2. THE FATHER the stem, after the genitive `s` comes off, is itself a GIVEN name borne
#:                  in the universe. `Rasmus` yes, `Sach` no, `Wil` no, `Mei` no.
#:
#: Together: **62 pairs**, every one a real Norwegian patronymic.
#:
#: ⛔ **THE GENITIVE `s` IS SHARED, NOT DOUBLED.** `Rasmussen` is `Rasmus` + `sen`, so the
#: counterpart is `Rasmusdatter` and never `Rasmussdatter`. 32 of the candidates had this fault.
#: ⛔ **FINNISH IS THE BIGGEST NON-SCANDINAVIAN PATRONYMIC IN THIS CORPUS BY AN ORDER OF
#: MAGNITUDE.** Ruled 2026-09-15, `queue.md` section *Implementing non-Scandinavian Patronymics*:
#: *"I keep on telling you to do this and you keep on not doing it ... it seems like you always
#: just kinda forget about it and don't do it because it is not urgent."*
#:
#: **Measured over 5,417,037 name tokens: `-poika` 22,632 and `-tytär` 22,555 — 45,187
#: occurrences, and `PATRONYMIC` matched none of them.** For scale, Icelandic `-dóttir` is 1,424
#: in the same corpus and has been modelled from the start. `Juhonpoika` 3,228, `Matinpoika`
#: 2,211, `Antinpoika` 1,816, `Juhontytär` 3,249, `Matintytär` 2,149.
#:
#: **It is the exact parallel of the Scandinavian rule, with `n` where Scandinavian has `s`.**
#: Finnish forms a patronymic from the father's given name in the GENITIVE plus `poika` (son) or
#: `tytär` (daughter): `Juho` -> `Juhon` + `poika`. So the genitive is required here for the same
#: reason § *is_daughter_patronymic* requires the `s`, and the measurement says it is safe:
#: **22,605 of 22,632 `-poika` tokens and 22,530 of 22,555 `-tytär` tokens carry the `n`, which
#: is 100% to the rounding.**
#:
#: **The 27 that do not are the bare words `Poika` (12), `poika` (5), `tytär` (12), `Tytär` (2)**
#: — Finnish for *son* and *daughter*, which is a relation word and not a name at all, the same
#: category `labels.py` already handles for `son`, `datter`, `daughter`, `barn` and `child`.
#: Requiring the `n` excludes them without a second rule.
#:
#: **402 stems carry BOTH forms**, so `patronymic_counterpart` works on them unchanged once the
#: pair is declared — and the genitive `n` is SHARED exactly as the genitive `s` is:
#: `Juhonpoika` -> `Juhontytär`, never `Juhonntytär`.
#:
#: **The other families were measured and are NOT here**, because the census is contaminated
#: rather than thin: Slavic `-ić` 8,179 unmatched is `Eric` 1,864, `Henric` 1,205 and `Fredric`
#: 748 — given names; Greek `-ides` 784 is `Benavides` 438 and `Benevides` 85, Spanish surnames;
#: Hungarian `-fi` 727 is `Al-Thaqafi` 130 and `Al-Hanafi` 62, Arabic nisbas, plus Italian
#: `Ridolfi`. Dutch `-szoon` (13) and `-sdochter` (77) are real and correct but three orders of
#: magnitude smaller, and `-sz` (825) is mostly `Tomasz`, `Wasz` and `Hersz`. Georgian, Turkish,
#: Greek `-opoulos`, Romanian and Ukrainian are all under 25 occurrences each. § *A small
#: component is IGNORED* and § *it's better to create no name object than a bad one*.
FINNISH_PATRONYMIC = re.compile(r".+?n(poika|tyt[äa]r)$", re.I)


def is_finnish_patronymic(token: str) -> bool:
    """True for `Juhonpoika`, `Matintytär`; False for the bare `poika` and `tytär`."""
    return bool(FINNISH_PATRONYMIC.match(token or ""))


PATRONYMIC_PAIR = {
    "sen": "sdatter", "søn": "sdatter", "sønn": "sdatter",
    "sson": "sdotter", "son": "sdotter",
    "sdatter": "sen", "sdotter": "sson", "sdóttir": "sson",
    # Finnish, genitive `n` shared the way the Scandinavian genitive `s` is.
    "npoika": "ntytär", "ntytär": "npoika", "ntytar": "npoika",
    # Dutch, genitive `s` shared exactly as the Scandinavian one is.
    "szoon": "sdochter", "sdochter": "szoon",
    "zoon": "dochter", "dochter": "zoon",
    "stochter": "szoon", "tochter": "zoon",
}


def patronymic_counterpart(token):
    """The opposite-sex form of a patronymic, in its own register, or `""`.

    Register-preserving: `-sen` pairs to `-sdatter`, `-sson` to `-sdotter`. The genitive `s` is
    shared rather than doubled. **This decides the STRING only** -- whether the pair should be
    created at all is the two guards above, and the caller applies them.
    """
    low = (token or "").casefold()
    for suf in sorted(PATRONYMIC_PAIR, key=len, reverse=True):
        if not low.endswith(suf):
            continue
        base = token[:len(token) - len(suf)]
        want = PATRONYMIC_PAIR[suf]
        if base.casefold().endswith("s") and want.startswith("s"):
            want = want[1:]                       # Rasmus + s|en -> Rasmus + datter
        return base + want
    return ""


def name_shape(token):
    """`(bare_token, usage_or_None)` -- brackets stripped, particles and markers named.

    The rulings of 2026-08-26, `CLAUDE.md` § *A parenthesised token in `SURN`/`_MARNM` is
    THREE different things*. A `usage` of `None` means "an ordinary name token, carry on";
    `particle` and `unknown` are terminal and never reach the name plan.

    The brackets are stripped whether or not the token is a particle, because
    `(de) Worms` and `de Worms` are the same name written twice.
    """
    m = PAREN.match(token)
    bare = m.group(1) if m else token
    # **Lower-case `no` is the Japanese genitive particle, never a given name** (2026-10-04,
    # `reports/given-name-no-links.csv`): `Otomo no Kui` and `Soga no Kuramaro` went out with
    # `P735` = `Q21148356` "No". Of 557 labels carrying the token, all are `X no Y` names or
    # phrases (`freira no Convento`, `no name`). Case-sensitive on purpose: `No` (노) is a
    # Korean surname, 77 labels.
    if bare == "no":
        return bare, "particle"
    low = bare.casefold()
    # **A TOKEN MADE ENTIRELY OF PUNCTUATION IS NOT A NAME.** Reported by Emma 2026-09-12 off
    # the QuickStatements themselves: *"I am just letting you know that this was in the
    # quickstatements. It is not a surname lol"*, above a `CREATE` for a family name whose
    # label was `/` -- with three real bearers pointed at it.
    #
    # Geni writes two spellings of one surname into a single field separated by a slash --
    # `Latimer / de Latimer`, `Van Kleef / von Cleves`, `bagrationi / Bagrationi` -- and
    # `classify_fields` splits `SURN` on whitespace, which is right for `de la Garza` and
    # leaves the separator standing as a token of its own. It is not a particle and not an
    # unknown-name marker, so it fell through to `family` and minted an item.
    #
    # `unknown` rather than a new usage: it is already terminal, every caller already skips
    # it, and the token genuinely names nobody. **Not a slash-specific rule** -- the test is
    # that the token contains no LETTER in any script, so a stray `-`, `.` or `--` is caught by
    # the same line, and a Han or Cyrillic name is not.
    #
    # **AND A BARE NUMBER IS NOT A NAME EITHER.** This read `isalnum` for one day, which let a
    # digit-only token through as a real name -- and the test shipped with it asserted `3` was a
    # name, so the defect was written down as intended behaviour. Emma, 2026-09-13, on the
    # standing complaint this belongs to: *"We are still generating non-name items as names such
    # as numbers"*, and `Special:Contributions/OBender12` is an editor correcting them by hand.
    #
    # The reasoning for allowing digits was that a REGNAL ORDINAL must not be stripped, and that
    # is a claim about `II` and `IV` -- which are letters and still pass -- not about a bare `3`
    # reaching `P734`. `isalpha` keeps every ordinal this repo actually emits, keeps CJK numerals
    # like `三` (Han, and alphabetic to Python), and refuses the digit strings.
    # ⛔ The punctuation rule, ruled 2026-09-14. `not_a_name` above carries the ruling, the
    # measurement and why the apostrophe and the combining marks are the only two exceptions.
    # It runs AFTER `PAREN` has stripped a matched pair, so `(de)` is still read as `de`.
    if not_a_name(bare):
        return bare, "unknown"
    # ⛔ **`på` IS A PREPOSITION, NOT A NAME.** `Torstein /på Heimnes/` means *Torstein at Heimnes*;
    # read raw, `på` came out a `P734` family name and the name-item batch created an item for it
    # twice (`Q141562005`, deleted by hand both times, 2026-09-25). The farm after it stays.
    if low in LOCATIVE_WORDS:
        return bare, "unknown"
    if is_numeral(bare):
        return bare, "unknown"
    # ⛔ An ABBREVIATED patronymic is refused here, ruled 2026-09-15 -- see
    # `is_abbreviated_patronymic` for the ruling and the 298 name items it was about to mint.
    # `unknown` rather than `patronymic`: the usage is not in doubt, but a token classified into
    # any nameable usage becomes a name object, and the abbreviation must not become one.
    if is_abbreviated_patronymic(bare):
        return bare, "unknown"
    # ⛔ **A TITLE IS NOT A NAME, AND THE LIST SAYING SO WAS NEVER READ FROM HERE.** `Count` is
    # in `_LEADING_TITLES` and in `NAME_SUFFIX_TITLES` -- 292 and 298 entries, both written for
    # this repo's own rule -- and `name_shape` consulted neither, so `Count` had 226 bearers
    # pointed at a `P735` given name. § *Code that is WRITTEN but never CALLED is not done*,
    # found 2026-09-14 off a batch Emma read. 113 title tokens and 3,555 bearers: `Pangeran`
    # (681), `Graf`, `Countess`, `Khatun`, `Saint`, `Rabbi`, `Stillborn`, `親王`, `Rurikid`.
    #
    # `HaLevi`, `HaKohen` and `Rurikid` read as family names to some eyes. They are in the title
    # vocabulary, which is this repo's standing judgement about them, and one vocabulary
    # answering one question is the point -- a second opinion here is how `Count` survived.
    # ⛔ **A PARTICLE STAYS A PARTICLE.** `PARTICLES` is consulted before both refusal lists,
    # not after. `von` is in `_LEADING_TITLES` -- reasonably, it is a nobiliary particle -- and
    # wiring that list in here reclassified it from `particle` to `unknown` across **125,328**
    # occurrences. Both are terminal and neither mints a name item, so nothing reached Wikidata;
    # but `particle` is what it IS, callers read the difference, and a refusal list quietly
    # eating the most common particle in the corpus is not a thing to leave standing. Caught by
    # diffing `name_shape` against `17a2d571~1` while doing the splitter, 2026-09-14.
    if low in PARTICLES:
        return bare, "particle"
    if low in _TITLE_TOKENS or low in NOT_NAME_WORDS:
        return bare, "unknown"
    # **⛔ ONE MARKER VOCABULARY, AND `scripts/labels` OWNS IT.** `CLAUDE.md` § *An obvious
    # unknown-word marker goes straight in* says a new marker is added to
    # `labels.WORDS_MEANING_UNKNOWN` and nothing else -- so this module keeping its own list
    # meant every marker added there since was invisible here. **28 of them**, including
    # `未知`, `佚名`, `unbekannt`, `onbekend`, `inconnu` and `某`, which was approved on
    # 2026-08-19 and which is the whole given name on 252 Han-only records.
    # Every one of those 252 was emitting `P735` given name `某` -- *a certain one*.
    if low in UNKNOWN_MARKERS or low in _unknown_markers():
        return bare, "unknown"
    if low in PARTICLES:
        return bare, "particle"
    return bare, None


def load_plan(path: Path | None = None) -> dict:
    """(token, usage) -> (existing_qid or '', action).

    `reports/ambiguous-names-resolved.tsv` is overlaid on top, where it has an answer.
    Those are the tokens the plan marks AMBIGUOUS and therefore refuses to emit;
    `scripts/resolve-ambiguous-names.py` settles them by the bearer's sex (the standing rule)
    and then by which candidate's `mul` label is the token itself, which is what
    separates the Russian `Мартин` from the Latin `Martin`. A token it cannot settle
    stays AMBIGUOUS and is still not emitted.
    """
    path = path or ROOT / "reports" / "name-item-plan.csv"
    out = {}
    with open(path, encoding="utf-8") as f:
        f = (ln.replace(",wd:Q", ",Q") for ln in f)  # name-item-plan.csv stores wd:Qn in existing_qid (2026-11-29)
        for row in csv.DictReader(f):
            # A lone Latin letter is never a family name (`N.` is Nordre/Nedre on a farm): a
            # stale plan row must not create one. See `classify_fields`, SURN loop.
            if (row["usage"] in ("family", "married") and _MARKER_EXEMPT.match(row["token"])
                    and row["token"] not in ONE_LETTER_FARMS):
                continue
            if row["token"] in LOCATIVE_WORDS:     # `på`, 2026-09-25: never an item
                continue
            qid, action = (row.get("existing_qid") or "").strip(), (row.get("action") or "").strip()
            # A family name links only by its exact English label and "family name" (Emma,
            # 2026-10-03, `family_item_fits`); a plan match made any other way becomes a creation.
            if row["usage"] in ("family", "married") and qid and not family_item_fits(qid, row["token"]):
                qid, action = "", "create"
            out[(row["token"], row["usage"])] = (qid, action)

    resolved = ROOT / "reports" / "ambiguous-names-resolved.tsv"
    if resolved.exists():
        with open(resolved, encoding="utf-8") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                qid = (row.get("qid") or "").strip().removeprefix("wd:")  # stored wd:Qn (2026-11-29)
                if qid:
                    out[(row["token"], "given")] = (qid, "link (ambiguity resolved)")

    # ⛔ **A LATIN TOKEN LINKED TO A NAME ITEM IN ANOTHER SCRIPT (2026-10-06).** `Daniel` went to
    # `Q53787734`, the Hebrew-script Daniel, because the label table the plan was resolved from has no
    # row for the Latin `Q14516546`, whose only label is `mul`; Karl went to Cyrillic Карл, Eva and
    # Louis to Greek-script items. `reports/wrong-script-name-links.tsv` names each case, judged one by
    # one, and replaces the link only while the plan still holds the wrong item.
    wrong = ROOT / "reports" / "wrong-script-name-links.tsv"
    if wrong.exists():
        with open(wrong, encoding="utf-8") as f:
            f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # wrong-script-name-links.tsv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(f, delimiter="\t"):
                key = (row["token"], row["usage"])
                if out.get(key, ("",))[0] == row["wrong_qid"]:
                    out[key] = (row["qid"], "link (wrong-script item replaced)")

    # **Does WIKIDATA have this name item -- not, does one of OUR people already link to one.**
    #
    # Reported 2026-08-29 on Tunheim: some of these names were merged into an existing item,
    # which indicated the existence check against our own data was wrong. It was, and it is
    # measurable: of the **10 hand-created name items**, `Tunheim`, `Ronneberg`, `Bø`,
    # `Heigre` and `Nyvold` were all merged away by other editors as duplicates. The five that
    # stood are patronymics and a farm name -- names that genuinely did not exist.
    #
    # The plan's `existing_qid` comes from `measure-name-resolution.py`, whose universe is
    # `reports/name-items.csv`: name items **some person in our own store already points at**,
    # 132,569 of them. `Q36927172` *Tunheim* is in our store and nobody in our corpus links to
    # it, so it was invisible and the plan said `create`.
    #
    # `out/wikidata/name-items-in-store.tsv.gz` is the other question asked directly --
    # **823,907** name items, every one on disk, built by `scripts/extract-name-items.py`.
    # Joined against the plan it turns **5,212 of 14,351 planned creations (36%) into links**.
    #
    # Kind is never collapsed, per `CLAUDE.md` § *One name item per USAGE*: a `Q202444` given
    # name sharing a label does not make a family-name creation a duplicate. Labels fold on
    # case only, per the `María`/`Mária`/`Marià` rule.
    # Only entries with no QID yet: a hand resolution and the ambiguity rulings still win.
    out.update(_store_name_items({k for k, (qid, _a) in out.items() if not qid}))
    return out


#: `P31` value -> the usage a person links to it with, for the store lookup below.
_NAME_ITEM_CLASS = {"Q101352": "family", "Q202444": "given", "Q12308941": "given",
                    "Q11879590": "given", "Q3409032": "given", "Q110874": "patronymic"}


_STORE_INDEX = None
#: `{(folded label, "family"): [qid, ...]}`: the store's other items under a label already indexed.
_STORE_FAMILY_ALT: dict = {}


def store_name_item(token, usage):
    """The QID of a name item Wikidata already has for `(token, usage)`, or `''`.

    **This must answer ANY token, not only one the plan holds.** The first version filtered to
    plan entries and `Ronneberg` walked straight past it -- it is not in
    `reports/name-item-plan.csv` at all, so `load_plan` returned nothing and the generator
    created a duplicate of `Q37504456` for the second time -- it had already been created once
    by hand, and another editor had already merged it away.

    Kind is never collapsed (`CLAUDE.md` § *One name item per USAGE*) and labels fold on case
    only (the `María`/`Mária`/`Marià` rule).
    """
    global _STORE_INDEX
    if _STORE_INDEX is None:
        _STORE_INDEX = _load_store_index()
    qid = _STORE_INDEX.get((token.casefold(), usage), "")
    # A family name links only by its exact English label and "family name" (Emma, 2026-10-03).
    # **Every item the store holds under the label is tried, not only the first.** `Mintz` has
    # two, `Q6871262` and `Q21492488`; the index kept the first, it did not fit, and the
    # generator proposed a new `Mintz` beside `Q21492488`, which does (audit of 5f983b80b).
    if usage in ("family", "married") and qid and not family_item_fits(qid, token):
        return next((alt for alt in _STORE_FAMILY_ALT.get((token.casefold(), usage), ())
                     if family_item_fits(alt, token)), "")
    return qid


_CREATED_INDEX = None


def created_name_item(token, usage):
    """The QID of a name item THIS account created for `(token, usage)`, or `''`.

    `reports/created-name-items.tsv` only, never the store: each of our labels is one item
    (refreshed through redirects), so there is no ambiguity to resolve. See `statements_for`.
    """
    global _CREATED_INDEX
    if _CREATED_INDEX is None:
        _CREATED_INDEX = {}
        created = ROOT / "reports" / "created-name-items.tsv"
        if created.exists():
            with open(created, encoding="utf-8") as fh:
                fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # created-name-items.tsv stores wd:Qn (2026-11-29)
                for row in csv.DictReader(fh, delimiter="\t"):
                    if row["label"] and row["qid"]:
                        _CREATED_INDEX.setdefault((row["label"].casefold(), row["kind"]),
                                                  row["qid"])
    return _CREATED_INDEX.get((token.casefold(), usage), "")


def _load_store_index():
    """`{(folded label, kind): qid}` — name items CREATED by hand, then the local store.

    **The hand creations come first, and leaving them out cost eleven duplicate items.** The
    store is the offline Wikidata download, so an item created *today* is not in it, and the
    Garborg ledger tracks people (keyed on `P2600`, which a name item does not have). A token
    created in one run was therefore invisible to the next, and `CREATE` always mints a new
    item rather than checking — so running the same regenerated file three times made three
    `Jonsdatter`s. Measured over the 581 creations: 29 name items, 18 distinct labels, **10
    labels created more than once**, all eleven duplicates merged away by another editor.

    Not only patronymics — `Gennäs`, `Morlanda` and `Sør-Reime` are family names.

    `scripts/refresh-created-name-items.py` writes the file and follows redirects, so a merged
    duplicate resolves to its survivor and the survivor is what a future run links to.
    """
    index = {}
    created = ROOT / "reports" / "created-name-items.tsv"
    if created.exists():
        with open(created, encoding="utf-8") as fh:
            fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # created-name-items.tsv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(fh, delimiter="\t"):
                if row["label"] and row["qid"]:
                    index[(row["label"].casefold(), row["kind"])] = row["qid"]
    else:
        print("WARNING: reports/created-name-items.tsv missing -- the generator cannot see "
              "name items already created and will propose them again. "
              "Run scripts/refresh-created-name-items.py", file=sys.stderr)

    import gzip
    path = ROOT / "out" / "wikidata" / "name-items-in-store.tsv.gz"
    if not path.exists():
        print(f"WARNING: {path.name} missing -- the name plan cannot see the name items "
              f"already on disk and will propose duplicates. "
              f"Run scripts/extract-name-items.py", file=sys.stderr)
        return index          # the hand creations still apply; do not discard them
    # `setdefault` below, so a label already created by hand is never overwritten by the
    # store's answer for the same label.
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) != 4:
                continue
            qid, kinds, _p31, labels = parts
            for kind in kinds.split("|"):
                for label in labels.split("|"):
                    key = (label.casefold(), kind)
                    if index.setdefault(key, qid) != qid and kind == "family":
                        _STORE_FAMILY_ALT.setdefault(key, []).append(qid)
    return index


#: ⛔ **A SURNAME LINKS TO AN EXISTING ITEM ONLY BY ITS ENGLISH LABEL AND "family name". Emma,
#: 2026-10-03:** *"we are not supposed to be smart about the surnames ... if it does not exist with
#: the text under the english language label with the description 'family name' then we create a
#: new item ... No text searching lol"*. The Norwegian farm name `Tu` had been linked to `Q709747`
#: (杜, en label "Du") because `Tu` is one of its labels in another language. Every other way of
#: matching a family name (labels in other languages, aliases, case folding) is refused.
FAMILY_DESCRIPTION = "family name"
_FAMILY_EN = None


def family_item_fits(qid, token):
    """True when `qid`'s `en` label is exactly `token` and its `en` description exactly
    "family name" (`out/wikidata/family-name-items-en.tsv.gz`), or it is a family-name item this
    account created with that label (`reports/created-name-items.tsv`, which carries the same
    label and description by construction)."""
    global _FAMILY_EN
    if _FAMILY_EN is None:
        _FAMILY_EN = {}
        path = ROOT / "out" / "wikidata" / "family-name-items-en.tsv.gz"
        if path.exists():
            import gzip
            with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh, delimiter="\t"):
                    _FAMILY_EN[row["qid"]] = (row["en_label"], row["en_description"])
    if _FAMILY_EN.get(qid) == (token, FAMILY_DESCRIPTION):
        return True
    return bool(qid) and created_name_item(token, "family") == qid


def _store_name_items(planned):
    """`{(token, usage): (qid, action)}` for plan entries the store can already satisfy."""
    return {(t, u): (store_name_item(t, u), "link (already on Wikidata)")
            for (t, u) in planned if store_name_item(t, u)}


#: A token Geni wrapped in quotes inside `GIVN` — `Stine "Stena" Eivindsdatter`.
#:
#: **The apostrophe branch is load-bearing and was nearly deleted.** `Jean d'O Seigneur d'O`
#: matched `'O Seigneur d'` and produced a `P1449` *nickname* of `O Seigneur d`, which looked
#: like grounds for dropping `'` as a delimiter altogether. Measured first, over
#: `reports/display-names.csv`: **963 apostrophe-delimited spans**, and most are genuine —
#: `Illugi svarte i Gilsbakki 'svarti'`, `Ivan II Ivanovich 'the Fair'`,
#: `Hanna Jørgine 'Gina'`, `Philip I 'The handsome'`. Geni really does use single quotes for
#: bynames, so removing the branch would have destroyed 900-odd real nicknames to fix a handful
#: of French names.
#:
#: **The actual discriminator, named 2026-08-29:** `d'` can be an escaped substring —
#: an apostrophe bound into a word is elision, not a delimiter. So a quoted span now requires:
#:
#: * the opening `'` at a word boundary — start of string or after whitespace. This rejects
#:   `d'O`, `O'Brien`, `l'Enfant`.
#: * the closing `'` preceded by a non-space and followed by whitespace or end. This rejects
#:   `Sultan 'Omar 'Ali Saifuddin`, where the transliterated ayn opens twice and closes never,
#:   and the span `'Omar '` is an artefact of pairing two openers.
#:
#: The double-quote and parenthesis branches are unchanged: they are unambiguous and carry the
#: other 23,005 matches.
QUOTED = re.compile(
    r'["“”](?P<token>[^"“”]+)["“”]'
    r"|(?<![^\s])'(?P<apos>[^'\n]*[^\s'])'(?![^\s])"
    r"|\((?P<paren>[^)]+)\)")


#: A `-sen`/`-son`/`-datter` token, split into stem and suffix.
PATRONYMIC_PARTS = re.compile(r"^(.+?)(sen|son|sson|datter|sdatter|dotter)$", re.I)


#: Spelling pairs that are the SAME Scandinavian name, applied before the skeleton is taken.
#: Each is a real variant seen in the corpus, not a general phonetic theory: `Mathias`/`Matts`,
#: `Niclas`/`Niklas`, `Christen`/`Kristen`, `Qvist`/`Kvist`, `Wilhelm`/`Vilhelm`.
#:
#: **`d`/`t` was added 2026-08-31 after measuring, not before.** It is the commonest remaining
#: alternation -- `Peder`/`Petter`, `Mads`/`Mats`, `Laurids`/`Laurits`, `Godskalk`/`Gotskalk` --
#: and it rescues **1,410** tokens wrongly classified as inherited surnames. The objection raised
#: was that folding it would also merge `Anders` with `Antti`, which are cognates and not one name.
#: Checked: it does not. Their skeletons are `andrs` and `ant`, which the fold leaves apart, and
#: 8 of 8 sampled rescues are genuine (`Pedersdatter` of `Petter Jacobsen Falch`, `Madsdotter` of
#: `Mats Nilsen Odder`). The worry was real and the measurement retired it.
_SPELLING = (("th", "t"), ("ph", "f"), ("ch", "k"), ("ck", "k"), ("qu", "kv"),
             ("c", "k"), ("w", "v"), ("z", "s"), ("j", "i"), ("d", "t"))


def _skeleton(word: str) -> str:
    """First letter plus the consonants, with the usual Scandinavian spellings folded.

    **Why a skeleton and not the letters.** A patronymic is built from the father's given name,
    and the two are spelled apart far more often than they are spelled alike: `Nielsdatter` from
    `Nils`, `Pettersdotter` from `Peter`, `Mattsdotter` from `Mathias`, `Olsdatter` from `Ole`.
    Comparing letters calls every one of those a surname. Dropping the vowels and folding `c/k`,
    `th/t` and doubled consonants makes them agree, and leaves `Jackson` against `Badgley` as far
    apart as it was.

    **This is NOT the fuzzy matching `CLAUDE.md` forbids, and the boundary is the candidate set.**
    That rule is about *searching* for a name across a population. Here the father is already
    fixed by the tree -- exactly one person -- and the comparison only asks whether this token was
    built from that one man's name. The same boundary the positional walk's name step runs on: position has
    chosen, the letters only confirm.
    """
    w = word.casefold()
    for a, b in _SPELLING:
        w = w.replace(a, b)
    out = [w[0]] if w else []
    # **`h` counts only in first position.** `Pehr` and `Per` are one name, as are
    # `Johannes`/`Joannes`, `Tohl`/`Thol`, `Brynhild`/`Brynild` and `Jens`/`Johannes`; an inner
    # `h` is a spelling, not a consonant that distinguishes anybody. It stays in first position
    # because there it is real -- `Hans`, `Halvor`, `Haakon` -- and dropping it there would make
    # every H-name collide with its vowel-initial neighbours. Measured before applying: 1,705
    # tokens rescued, 14 of 14 sampled genuine.
    out += [c for c in w[1:] if c not in "aeiouyáàâäåæéèêëíìîïóòôöøúùûüh"]
    # collapse doubles: `petter` -> `ptr`, not `pttr`
    folded = []
    for c in out:
        if not folded or folded[-1] != c:
            folded.append(c)
    return "".join(folded)


def _same_name(stem: str, given: str) -> bool:
    """Whether a patronymic stem and a father's given name are the same name.

    Anchored on the first letter and requiring a skeleton of at least two characters, so a stem
    that reduces to almost nothing cannot match everything: `Dison` -> `d` matches no father, and
    that is the point -- it is an inherited surname.

    **Equal, or equal but for a trailing `s`, and nothing looser.** The first version accepted a
    prefix either way and over-matched badly, which the plan file made visible: `Hansdatter` took
    `Heinrich` as a source (`hn` is a prefix of `hnrk`) and `Andersson` took `Andrew`
    (`andr` of `andrv`). Both are different names. The genitive `s` is the only real difference
    between a stem and its given name — `Anders` -> `Andersson`, `Petter` -> `Pettersdotter` —
    so allowing exactly that and nothing else separates `Anders`/`Andreas`, which agree, from
    `Anders`/`Andrew`, which do not.

    Casualties, and they look right: `Olav` and `Oluf` stop attesting `Olsdatter`. Their own
    patronymics are `Olavsen` and `Olufsen`; `Olsen` is son of `Ole` or `Ola`.
    """
    a, b = _skeleton(stem), _skeleton(given)
    if len(a) < 2 or len(b) < 2 or a[0] != b[0]:
        return False
    return a == b or a.rstrip("s") == b.rstrip("s")


def _father_attests(token: str, father_name: str, also_known_as: str = "") -> bool:
    """Whether a `-son`/`-sen` token's stem is the father's given name (in any recorded spelling).
    False without a father: an unattested son form is not assumed to be a patronymic."""
    m = PATRONYMIC_PARTS.match(token or "")
    if not (m and father_name):
        return False
    raw = m.group(1).casefold()
    for given in f"{father_name} {also_known_as or ''}".split():
        if is_patronymic(given):
            continue
        g = given.casefold()
        if g.rstrip("s") == raw.rstrip("s") or _same_name(raw, g):
            return True
    return False


def patronymic_or_surname(token: str, father_name: str, also_known_as: str = "",
                          children_names: str = "") -> str:
    """`"patronymic"` or `"family"` for a `-sen`/`-son` token, using the FATHER.

    **The test as first stated, 2026-08-26:** if the father has `-son` or `-sen` then it is a
    surname, and the same for other patronymic surnames.

    **The literal reading of that is 91% wrong** and measuring it is what caught it. In a
    patronymic-naming society the father almost always carries one too: `Einar Jonsen Vestad`
    has father `John Kristiansen Jevne`, and `Maria Christina Jakobsdotter` has father `Jakob
    Jakobsson`. Both are textbook patronymics, and "father has a `-sen`" is true of nearly
    everybody, so it discriminates nothing.

    **What discriminates is whether the father carries the SAME token.** Over the 286,536
    people who have such a token and a known father:

    | | tokens | share |
    | --- | ---: | ---: |
    | father has the same token -> inherited **surname** | 40,872 | 14% |
    | stem matches the father's **given** name -> **patronymic** | 213,898 | 75% |
    | neither -> undecided, kept as patronymic | 31,766 | 11% |

    `James Slawson` son of `James Slawson`, whose children are all `Slawson`, is the surname
    case. `John Kristiansen` son of `Kristian` is the patronymic case. The undecided 11% are
    mostly spelling variants -- `Jonsen`/`John`, `Jakobsdotter`/`Jacob` -- and they keep
    today's morphological answer rather than being guessed at the other way.

    Without a father this returns `"patronymic"`, which is the behaviour every existing caller
    already has.

    **`also_known_as` is EVERY OTHER SPELLING the father is recorded under, and it feeds the
    given-name half ONLY.** Reported 2026-09-05 on `Q141312682` *Zacharias Olai Plantin*:
    `Olofsson` came out as a surname. His father is `Olaus Petri Niurenius` — the
    Latin form Swedish clergy are recorded under — and `_skeleton("olof")` is `olf` against
    `_skeleton("olaus")` `ols`, so the stem matched nothing and a textbook patronymic came out
    as a `P734` *family name* with the *birth name* role. Geni held the answer the whole time:
    the same father's record carries `Olaus Persson` as an alias and `Olof Persson` in `nick`.

    **Only the given-name half, and the split is what makes it safe.** Run over the whole
    corpus, feeding the extra spellings to *both* halves moved **1,430 tokens family ->
    patronymic and 1,351 the other way**, and the second direction was wrong every time it was
    read: the father's aliases can carry a patronymic of his own spelled differently
    (`Ola Olsen Løland` also recorded `Olson`), and the *"father carries the same token, so it
    is inherited"* test then fires on a spelling rather than on the name he went by. Feeding
    them to the given-name test alone gives **1,480 family -> patronymic and 0 the other way**
    — monotone, in the direction that can only recognise a patronymic it was missing.

    The sample reads as one phenomenon, Latin and vernacular for one man: `Israel Olofsson` of
    `Olaus Andreæ Angermannus` (also `Olof Andersson`), `Brita Nilsdotter Plantin` of
    `Nicolaus Olai Plantin` (also `Nils`), `Kerstin Hansdotter Benedicti` of
    `Johannes Benedicti` (also `Hans`), `Cnut Sweynsson` of `Svend Haraldssøn` (also `Sweyn`).
    """
    if not father_name:
        # ⛔ **WITH NO FATHER, THE CHILDREN DECIDE. Emma, 2026-10-07:** a token the children carry
        # too is inherited, so a family name; children with patronymics of their own leave it a
        # patronymic. The father test above, read from the other generation, and no culture test.
        # The case: `Q141560760` Thomas Gibson Sr., no father in the tree, eight children all
        # `Gibson`, went out with `Gibson` as a Scandinavian patronymic (`Q141653876`).
        if token.casefold() in {t.casefold() for t in (children_names or "").split()}:
            return "family"
        return "patronymic"
    # ⛔ **THE BARE `-ić` IS DECIDED HERE AND NOWHERE ELSE.** `PATRONYMIC` cannot match it -- the
    # form collides with `Eric`, `Henric`, `Fredric` -- so `FATHER_GATED_PATRONYMIC` is answered
    # by the tree instead: the stem must BE the father's given name. 160 real Slavic patronymics
    # that the form alone was throwing away; see `patronymic_by_father`.
    if patronymic_by_father(token, father_name):
        return "patronymic"
    parts = [t for t in re.split(r"\s+", father_name.strip()) if t]
    fathers_patronymics = {t.casefold() for t in parts if is_patronymic(t)}
    if token.casefold() in fathers_patronymics:
        return "family"
    m = PATRONYMIC_PARTS.match(token)
    if not m:
        return "patronymic"
    raw = m.group(1).casefold()
    stem = raw.rstrip("s")
    # ⛔ **`Ersson` IS ERIK'S SON.** The Swedish contraction shares no stem with the father's
    # name, so 575 `Ersson`/`Ersdotter` children of an `Erik`/`Eric` read as an inherited
    # family name (`Q141562457`, Emma's Spak model, 2026-09-27). Named, not generalised.
    if stem in CONTRACTED_PATRONYMIC_STEMS and any(
            t.casefold().rstrip("s") in CONTRACTED_PATRONYMIC_STEMS[stem]
            for t in parts + (also_known_as or "").split()):
        return "patronymic"
    # The other spellings join the GIVEN names and nothing else -- see the docstring: they are
    # evidence about which name the father bore, never about which token he was called by.
    parts += [t for t in re.split(r"\s+", (also_known_as or "").strip()) if t]
    givens = [t.casefold() for t in parts if not is_patronymic(t)]
    for given in givens:
        g = given.rstrip("s")
        # `_same_name` gets the RAW stem: the genitive `s` is the whole difference it is built to
        # tolerate, and stripping it first is what let `Anders` match `Andrew`.
        if g == stem or _same_name(raw, given):
            return "patronymic"
    # **The stem matched nothing in the father's name, so this is NOT a patronymic.**
    #
    # Ruled 2026-08-31: a patronymic is not a middle name but a specific thing, generated
    # from the father's given name matching a substring of the token. Until then this line
    # returned `"patronymic"` -- the same value as the branch
    # above it -- so the whole loop was decorative and had been since the function was written.
    # `Kristiansen` with father `Kristian Olsen` and `Kristiansen` with father `Bartholomew
    # Smith` classified identically.
    #
    # **The case that proves it, and it cost a real edit.** `Q141205900` *Bertrand Olav Olsen
    # Vigdel*, father `John Jonassen Hegre`. `Olsen` is not John's patronymic -- John's own
    # patronymic is `Jonassen`, son of Jonas -- so the `P5056` we emitted asserted something
    # false. `Epìdosis` removed it on 2026-08-31 and merged the item away.
    #
    # **A morphological suffix is not attestation.** `-sen` on a token whose stem appears
    # nowhere in the father's name is an inherited surname that happens to end like a
    # patronymic, which is exactly the `Slawson` case one branch up seen without the father
    # carrying the token himself.
    #
    # ⛔ **SUPERSEDED BY EMMA'S BOTH-CONDITIONS RULE, 2026-10-05:** a patronymic is a surname only
    # when the root does not match the father's given name AND the father carries the same token.
    # The second half returned `"family"` above; a root that matches nothing alone is not enough.
    # The case that surfaced it: `Q141654774` Mons Osmundson Edland, father Omund Monsson (Omund is
    # a form of Osmund), went out with `Osmundson` as a `P734` family name. Vigdel's `Olsen` above
    # was the same shape: Olsen came from his biological father, not the adoptive one in the tree.
    return "patronymic"


def without_nickname(label, fields):
    """`Ingvold (Pinkie) Remmie` -> `Ingvold Remmie`. A nickname is not part of the label.

    **Raised 2026-08-27 on `Q141199868`**, which came out carrying brackets. Geni records her
    as `Ingvold (Pinkie) /Remmie/` and the brackets went straight into `mul` and `en`.
    `CLAUDE.md` § *A nickname alias carries the SURNAME*: quotes never go in a label.

    **Read off the FIELD, never off the rendered label.** Regexing the label matches the
    apostrophe in `Jean d'O Seigneur d'O` and mangles French names -- 27,211 labels match that
    way against **22,707** genuine nickname tokens in `GIVN` (16,742 parenthesised, 5,965
    quoted).

    **Only spans present in the label verbatim are removed**, so a married surname the `GIVN`
    knows nothing about survives: this deletes what it can find rather than rebuilding the name.
    That is also why a parenthesised *surname* token is safe -- `Katarina Magnusdotter
    (Aspenäs)` has its brackets in `SURN`, which this never reads.

    **Lives here because this is the module that models a name.** It sat in
    `build-garborg-day.py` and was applied at the point of emission, so `derived-labels.csv`
    kept the bracketed form and all 48 readers of `label_en`/`label_mul` saw it -- the same
    shape as the `P1449` drop, which `CLAUDE.md` records had to move here for the same reason.
    """
    if not label or not fields:
        return label
    out = label
    for m in QUOTED.finditer(fields.get("givn") or ""):
        if m.group(0) in out:
            out = out.replace(m.group(0), " ")
    return " ".join(out.split())


#: The per-language relationship table, loaded lazily so this module stays import-cheap and
#: stdlib-only. `build-nn-label-batch.py` owns the vocabulary -- ten languages, the right word
#: per sex and the right preposition per direction -- and it is read, never restated.
_RELATIONSHIP_WORDS: frozenset | None = None


def relationship_words() -> frozenset:
    """Every relationship noun the label table holds, in every language: `son`, `hustru`,
    `ektefelle`."""
    global _RELATIONSHIP_WORDS
    if _RELATIONSHIP_WORDS is None:
        import importlib.util
        path = Path(__file__).resolve().parent / "build-nn-label-batch.py"
        spec = importlib.util.spec_from_file_location("_nn_label_words", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        out = set()
        for words in module.WORDS.values():
            for group, forms in words.items():
                if group == "of" or not isinstance(forms, dict):
                    continue
                out |= {str(w).casefold() for w in forms.values() if w}
        _RELATIONSHIP_WORDS = frozenset(out)
    return _RELATIONSHIP_WORDS


def names_a_relative(field: str) -> bool:
    """True when a NAME FIELD is a sentence about somebody else, not this person's name.

    **Reported 2026-09-07 on `Q141352505`:** the NN people were getting the names of their
    relatives. She is recorded on Geni as `NN ektefelle Søren Jonson /Aukland/`, so her
    `GIVN` reads `NN ektefelle Søren Jonson` -- `ektefelle` is Norwegian for *spouse* and the
    rest is her HUSBAND. Parsed positionally that gives her his given name as `P735` and his
    patronymic as `P5056`.

    **The tell is structural: an unknown-name MARKER, then a relationship WORD.** Neither
    alone is enough -- `NN Aukland` is the legitimate marker-plus-surname shape and is
    untouched -- and together they cannot be a name.

    **⛔ IT LIVES HERE, IN THE MODEL, BECAUSE ONE EMITTER IS NOT ALL OF THEM.** It was added
    on 2026-09-07 to `build-garborg-day`'s `fields` loader, and `build-garborg-name-items.py`
    -- which builds its own `fields` straight from `display-names.csv` and emits
    `Q… P735 LAST` for every bearer of a token it creates -- never saw it. Reported 2026-09-09
    on `Q141353755`: names from the generated descriptions were still being added to NN people
    as given names, and the batch carried
    `Q141353755 P735 LAST … P3831 Q245025` for **Tollak**, her husband's given name.
    `classify_fields` is the one place every emitter goes through, so the guard belongs
    here and a future emitter is covered without being told.
    """
    tokens = (field or "").split()
    if len(tokens) < 2:
        return False
    markers = {m.casefold() for m in _unknown_markers()}
    low = [tok.casefold().strip(".,") for tok in tokens]
    # ⛔ **A MARRIED WOMAN'S HONORIFIC NAMES HER HUSBAND.** Found 2026-09-27 on `Q141574870`,
    # recorded as `Mrs. ANDERS /Vang/`: the relabel pass read `ANDERS` as her given name and
    # wrote `ANDERS, wife of Anders Vang`. `Mrs. ANDERS`, `Mrs Ole Jaatun`, `Fru Tore` are the
    # wife of Anders, Ole, Tore -- the same shape as `NN ektefelle Søren`, said with a title.
    if low[0] in MARRIED_HONORIFICS:
        return True
    return low[0] in markers and any(tok in relationship_words() for tok in low[1:])


#: Titles that put a woman under her HUSBAND's name: `Mrs. John Smith`, `Fru Tore`. Counted in
#: `display-names.csv` 2026-09-27: Mrs 341, Fru 86, Frau 10, Madame 6, Mme 4 opening a `GIVN`.
MARRIED_HONORIFICS = frozenset({"mrs", "mme", "madame", "fru", "frau"})


_MARKERS: frozenset | None = None


def _unknown_markers() -> frozenset:
    """`scripts/labels`' markers, lazily -- `NN`, `Private`, `Ukjent`, `unknown` and the rest."""
    global _MARKERS
    if _MARKERS is None:
        import importlib
        labels = importlib.import_module("labels")
        _MARKERS = frozenset(m.casefold()
                             for m in (labels.NARROW_MARKERS | labels.WORDS_MEANING_UNKNOWN))
    return _MARKERS


def _usage_of(token: str) -> str:
    """`classify_fields`' usage for one token, or `""` when it returns nothing for it."""
    got = classify_fields(token, "")
    return got[0][1] if got else ""



def own_given_name(fields) -> str:
    """The person's OWN given name, or `""` when the field does not carry one.

    **Three things are not a given name and all three reach `GIVN`**: nothing at all, a
    redaction marker (`NN`, `Private`, `Ukjent`), and a sentence about somebody else --
    `NN ektefelle Søren Jonson`, which `names_a_relative` already recognises. A marker is
    stripped rather than refused, because `NN Tora` and `Tora` are the same person's given
    name with the unknown half written out.
    """
    givn = " ".join((fields or {}).get("givn", "").split()) if fields else ""
    if not givn or names_a_relative(givn):
        return ""
    markers = _unknown_markers()
    # A token with no letter in it (`???`, `-`) is not a name either, and it reached labels as
    # `???, wife of Peder Bjornson Grude` (`Q141518711`, measured 2026-09-24).
    kept = [tok for tok in givn.split()
            if tok.casefold().strip(".,") not in markers and any(ch.isalpha() for ch in tok)
            and _usage_of(tok) != "unknown"]
    # **And a NAME starts with a capital** (or an uncased script). Lower-case `GIVN` is a note,
    # not a name: `konenes navn` (*the wife's name*) and `mm` both reached a `mul` label as
    # `konenes navn NN` in the 2026-09-24 dry run. A particle beside a real name is fine.
    if not any(not next(ch for ch in tok if ch.isalpha()).islower() for tok in kept):
        return ""
    # ⛔ **A PATRONYMIC ALONE IS NOT A GIVEN NAME.** The ruling is about a person whose FIRST
    # name is known. Measured 2026-09-24: of the 276 ledger items holding a relational label
    # and a `GIVN`, 29 hold only a patronymic (`Olavsdatter`, `Jonsdatter`), and
    # `Olavsdatter, daughter of Olav …` names her by her father twice. With a real given name beside it the patronymic stays: `Anna Olsdatter`.
    if kept and all(_usage_of(tok) == "patronymic" for tok in kept):
        return ""
    return " ".join(kept)


#: ⛔ **THE TWO ORDERS, AND THEY ARE OPPOSITE.** A European apposition goes AHEAD of the
#: clause -- `Tora, mother of Malin`, `Tora, Mutter von Malin` -- and the CJK apposition goes
#: AFTER the noun it qualifies: `マリンの母トーラ` is *Malin's mother Tora*, name LAST.
#: `build-nn-label-batch` spotted that in 2026-09-09 and could sidestep it because `WORDS`
#: carries no CJK; `describe_all` does emit CJK, so it meets the question for real. Ruled
#: 2026-09-21: the native order, not the European one copied across.
#:
#: The value is the joiner that sits between the clause and the trailing name. Japanese and
#: Chinese take none at all -- the apposition is bare -- and Korean takes a space.
_DESCRIBE_TRAILS = {"ja": "", "zh": "", "ko": " "}

#: The separator after a leading given name, for every language that puts the name first.
#: Ruled 2026-09-21: a comma. The `Tora NN` item wrote `Tora, mother of …` and that is the
#: form, which reverses the bare space ruled on 2026-09-09 and pinned by
#: `tests/test_nn_label_batch.py` -- that test moved with it rather than being left to fail.
_DESCRIBE_LEAD_SEP = ","


def lead_with_given_name(given: str, phrase: str, lang: str = "en") -> str:
    """`Tora, mother of Brita Danielsdotter Berg` -- the person's own name in front.

    ⛔ **A LABEL THAT IS ONLY A RELATION NAMES SOMEBODY ELSE.** Ruled 2026-09-21 as the
    biggest defect of the campaign: *"You still are producing wrong things where a person's
    first name is known, but their labels that they're given are relational."* The item then
    cannot be found and cannot be told apart from every other item labelled the same way, so
    it is useless rather than untidy -- § *A NAME FIELD THAT NAMES A RELATIVE IS NOT A NAME*.

    **The descriptive label was never wrong in itself** -- a person with no name at all has
    nothing else to be called, and `CLAUDE.md` § *The NN/Private label algorithm applies to
    EVERY unnamed person* asks for exactly it. The defect is narrower: the emitter reached for
    the phrase while holding a given name, and threw the name away.

    **It lives in the model because there are two emitters** -- § *A GUARD IN ONE EMITTER IS
    NOT A GUARD*. `describe_all` in `build-garborg-day` and the placeholder pass in
    `build-nn-label-batch` both assemble these phrases, and a third added later is covered
    without being told.

    ⛔ **IN CJK THE NAME GOES LAST**, because that is where an apposition goes in Japanese --
    see `_DESCRIBE_TRAILS`. The caller passes the name already rendered in the script it is
    going into; this never transliterates, and a Latin name handed in for a `ja` label would
    produce exactly the mixed-script label the 2026-09-03 `ソン・オフ・` ruling forbids.

    With no given name the phrase is returned untouched, which is the unnamed person's case
    and is correct.
    """
    given = " ".join((given or "").split())
    phrase = " ".join((phrase or "").split())
    if not given or not phrase:
        return phrase
    if lang in _DESCRIBE_TRAILS:
        # Idempotent at the tail, the same way the European branch is at the head.
        if phrase.casefold().endswith(given.casefold()):
            return phrase
        return f"{phrase}{_DESCRIBE_TRAILS[lang]}{given}"
    # Already leading with the name -- an emitter that was fixed first, or a phrase built by
    # hand. Idempotent rather than doubled, so this can be applied at more than one layer.
    if phrase.casefold().startswith(given.casefold()):
        return phrase
    return f"{given}{_DESCRIBE_LEAD_SEP} {phrase}"


#: ⛔ **A ROMAN NAME GETS NO NAME ITEMS AT ALL.** Ruled 2026-09-14: *"I would like us to just
#: never actually apply names and given names to Roman people since they always get undone, I
#: think due to the weird naming structure of them."*
#:
#: The structure is the reason and it is not a quirk: `Gaius Julius Caesar` is praenomen, nomen
#: and cognomen — a personal name, a CLAN name and a branch name — and none of the three is a
#: given name or a surname in the sense `P735` and `P734` mean. Editors undo them because they
#: are wrong, not because they are unwelcome.
#:
#: **The praenomen alone is not enough**, and `Marcus` is why: 116 people in the corpus are
#: called simply `Marcus`, and `Marcus Marcusson` and `Marcus Olofsson` are Scandinavian men.
#: The discriminator is the TRIA NOMINA shape — a praenomen followed by a nomen-shaped token.
#: Measured over `reports/display-names.csv`:
#:
#:     1,630  praenomen + a nomen-shaped token  -> Roman, no name items
#:       616  praenomen alone                   -> left alone
#:
#: The 1,630 are `Appius Claudius Pulcher`, `Sextus Julius Caesar`, `Lucius Calpurnius Piso`,
#: `Marcus Aemilius Lepidus`. The 616 are `Marcus`, `Gaius`, `Marcus Olofsson`.
#:
#: ⛔ Scope, as with every other rule in this group: it removes NAME ITEMS. The label is built
#: in `derive-labels.py`, which does not call this, so a Roman keeps the name he is displayed
#: under and loses only the `P735`/`P734` claims that were being reverted.
ROMAN_PRAENOMEN = frozenset("""
    gaius caius marcus lucius publius quintus titus aulus gnaeus cnaeus decimus servius
    tiberius appius manius spurius numerius sextus kaeso caeso mamercus vibius statius salvius
""".split())

#: A Roman nomen or cognomen ending. `-ius` is the gentilicial ending proper; the others are the
#: common cognomen shapes (`Pulcher` aside, which no ending catches).
ROMAN_NOMEN = re.compile(r"(ius|ianus|inus|ulus|illa|ina)$", re.I)


def is_roman_name(*fields) -> bool:
    """True for the tria nomina shape: a praenomen followed by a nomen-shaped token."""
    tokens = []
    for field in fields:
        tokens.extend((field or "").split())
    if not tokens:
        return False
    if tokens[0].casefold().strip("().,") not in ROMAN_PRAENOMEN:
        return False
    return any(ROMAN_NOMEN.search(t.strip("().,")) for t in tokens[1:])



#: ⛔ **AN ORDINAL OR A RELATIONSHIP WORD IS NOT A NAME, IN ANY NAME FIELD (OBender12 on the talk page, 2026-10-08:**
#: *"'NN', 'fra', '1st', 'wife', 'II' (and many others) are not family names"*). `NN` and `II` were already refused;
#: `1st` (an ordinal with a suffix), a bare `wife`/`father`, and a whole `wife of …`/`father of …` were not. The word
#: list is narrow and English on purpose: `Son` is a real surname (Harry Son) and stays a name.
RELATION_WORDS_EN = frozenset({"wife", "husband", "father", "mother", "daughter", "widow", "widower", "spouse"})
_ORDINAL_SUFFIX = re.compile(r"^\d+(?:st|nd|rd|th)\.?$", re.I)
_RELATION_PHRASE = re.compile(r"^(?:wife|husband|father|mother|daughter|son|widow|widower|spouse|child"
                              r"|brother|sister)\s+of\s+\S", re.I)


def not_a_name_word(token: str) -> bool:
    """True for an ordinal written with a suffix (`1st`) or a bare English relationship word (`wife`)."""
    t = (token or "").strip()
    return bool(_ORDINAL_SUFFIX.match(t)) or t.casefold().strip(".,") in RELATION_WORDS_EN

def classify_fields(givn: str, surn: str, nick: str = "",
                    marnm: str = "", father_name: str = "",
                    father_aka: str = "",
                    father_given: str = "",
                    children_names: str = "") -> list[tuple[str, str, int]]:
    """`(token, usage, ordinal)` from the GEDCOM name FIELDS.

    This is the one to call. `classify()` below takes a rendered label and survives
    only for callers that have nothing else; it guesses where this reads.

    Usages emitted:

    * `given`      — a `GIVN` token that is not quoted and not patronymic
    * `patronymic` — a `-sen`/`-son`/`-datter` token, **from either field**
    * `family`     — `SURN`, the birth family name
    * `married`    — `_MARNM`, only where it differs from `SURN`
    * `nickname`   — a quoted token inside `GIVN`, or the `NICK` field

    Ruled 2026-08-24 on the quoted case: it becomes `P1449` *nickname*, not a given name and
    not a middle name. `Stena` is what `Stine` was called, not her second forename.

    The married name carries no ordinal. Sex does not decide whether it is emitted --
    it decides only whether the `P3831` role says *married name*; see `statements_for`.
    """
    # **⛔ A FIELD THAT NAMES A RELATIVE IS EMPTIED BEFORE ANYTHING READS IT.** See
    # `names_a_relative`. Here rather than in a caller because there are several callers and
    # they have disagreed: the 2026-09-07 fix went into `build-garborg-day`'s loader alone, and
    # `build-garborg-name-items.py` went on emitting `Q141353755 P735 LAST` for **Tollak** --
    # her husband's given name -- until it was found on the live item two days later.
    # `nick` is left alone: a relative's name does not arrive quoted.
    givn = "" if names_a_relative(givn) else givn
    surn = "" if names_a_relative(surn) else surn
    marnm = "" if names_a_relative(marnm) else marnm

    # ⛔ A Roman name yields nothing. See `is_roman_name`: the tria nomina is not a given name
    # and a surname, and editors were undoing these as fast as they were emitted.
    if is_roman_name(givn, surn):
        return []

    out: list[tuple[str, str, int]] = []
    # **The Latin genitive test needs the father's GIVEN name and nothing else** -- see
    # `latin_patronymic`, where matching any token of his label let a Cypriot surname confirm
    # its own inherited form. A caller that has the field passes it; one that has only a label
    # falls back to its first token, which is the given name in every Latin clergy name this
    # governs (`Olaus Petri Niurenius`).
    if not father_given and father_name:
        father_given = father_name.split()[0]

    raw_givn = givn or ""
    # Three branches now -- double quote, apostrophe, parenthesis -- because the apostrophe
    # one had to be narrowed to exclude elision (`d'O`) without losing the 963 real bynames
    # Geni writes as `Illugi 'svarti'`. See `QUOTED`.
    nicknames = [m.group("token") or m.group("apos") or m.group("paren")
                 for m in QUOTED.finditer(raw_givn)]
    plain = QUOTED.sub(" ", raw_givn)
    # ⛔ **THE GERMAN CALL-NAME ASTERISK IS NOT PART OF THE NAME. 2026-09-28** (queue item):
    # `August Nikolai* Christfried` marks the name used day to day, and the kept `*` meant
    # `Nikolai*` could match no given-name item; 2,981 people in the corpus carry one. It is
    # stripped. The call-name fact has nowhere to go: `P7452` *usual forename* is no longer
    # emitted at all (ruled 2026-09-14).
    plain = re.sub(r"(?<=\w)\*(?=\s|$)", "", plain)

    # **A stillbirth description yields no given names at all.** `DESCRIPTION_MARKERS`
    # carries the reasoning; `Bielke` still reaches `SURN` below, so the person keeps a
    # family name and an `NN` label and loses only the words that were never names.
    # ⛔ **A MARKER ANYWHERE IN `GIVN` MEANS THE FIELD HOLDS NO GIVEN NAMES.** Reported
    # 2026-09-14 on `6000000007645527815` / `Q141451100`, whose `GIVN` is
    # `konenes navn ukjent` -- Norwegian for *the wife's name is unknown*. `ukjent` was refused
    # correctly and the other two tokens were emitted as `P735` given names, so the person was
    # given the forenames **`konenes`** and **`navn`**: *wives'* and *name*.
    #
    # The marker was removing its own token instead of condemning the field, which is the same
    # objection `is_description` already answers for stillbirth wording -- a field that says
    # *we do not know* is a sentence about the record, not a list of names.
    #
    # **It suppresses GIVEN names only, never the patronymic.** Measured over
    # `reports/display-names.csv`: 3,460 fields carry a marker beside other tokens, and in every
    # common one the other token is either a descriptive word -- `Unknown Wife` 41,
    # `Ukendt hustru` 13, `nn ektefelle` 11, `NN Female` 12, `Unknown Daughter` 11 -- or a real
    # patronymic: `NN Olsdatter` 18, `NN Pedersdatter` 17, `N.N. Nielsdatter` 11. Dropping the
    # whole field would throw those patronymics away, and they are the most useful thing on a
    # record whose given name is unknown.
    _givn_tokens = [t for t in re.split(r"\s+", plain.strip()) if t]
    # ⛔ **A PATRONYMIC IS NEVER THE UNKNOWN-GIVEN-NAME MARKER, AND AN ABBREVIATED ONE SHAPED
    # LIKE IT.** This suppression exists for `NN Olsdatter` — a record whose given name is
    # genuinely unrecorded — and it throws GIVEN names away while keeping the patronymic.
    #
    # `name_shape` returns `unknown` for the ABBREVIATED forms and `None` for the written-out
    # ones: `Nilsdtr.` and `Olsdtr` are unknown, `Nilsdatter` and `Olsdatter` are not. So a
    # perfectly ordinary `Guri Nilsdtr.` armed the marker rule, `Guri` was suppressed, and the
    # only token left was the patronymic — which left the caller with no given name at all.
    #
    # What that produced downstream is the reason this matters: `build-garborg-day` rebuilds a
    # married person's label as *given tokens + married surname*, so an empty given list
    # collapsed the label to the BARE FARM NAME. `Q141488174` was created as a human called
    # `Askvik` with an alias `Raunes`, when Geni records her as `Guri Nilsdtr. Askvik`.
    #
    # `is_patronymic` already accepts every abbreviated form — it is only `name_shape` that
    # calls them unknown — so excluding them here needs no new list to drift.
    # ⛔ **AN INITIAL OR A NUMERAL IS NOT A MARKER.** Measured 2026-09-24 over every name
    # record: a single letter or a Roman numeral in `GIVN` armed this rule and suppressed the
    # real given names beside it -- `Lars W` kept only `W`, `Robert VI` only `VI`, `Hugues I
    # d'Amboise` lost `Hugues` -- for **31,401 people**, 1,916 of them with an item. The token
    # itself stays `unknown`, so no initial or numeral is minted as a name; the given names
    # around it are simply no longer thrown away. `reports/middle-initials.csv` is the census.
    #
    # ⛔ **AND ONLY A REAL MARKER ARMS IT.** The same measurement's residue, 3,325 people, was
    # connector words and epithets doing the same thing -- `der` in `Heinrich VI der Gute`,
    # `dit` in `Robert VII dit Robin`, `Of` in `Johan Of Berg`. The rule exists for `NN Anna`
    # and `Unknown Smith`: a token saying the person's name is not known. So it fires on the
    # marker vocabulary, and every other `unknown` token is left out of the name without taking
    # the given names with it.
    _has_marker = any(name_shape(t)[1] == "unknown" and not is_patronymic(t)
                      and (name_shape(t)[0].casefold() in UNKNOWN_MARKERS
                           or name_shape(t)[0].casefold() in _unknown_markers())
                      for t in _givn_tokens)
    # ⛔ **`N N` AND `N. N.` ARE THE UNKNOWN-NAME MARKER WRITTEN AS TWO TOKENS**, and each half
    # alone read as an initial: `N N Asbjørnsdatter` made the second `N` a given name, 159 times
    # (census 2026-09-25). Two leading `N`s arm the rule like `NN` does.
    if len(_givn_tokens) >= 2 and all(re.fullmatch(r"[Nn]\.?", t) for t in _givn_tokens[:2]):
        _has_marker = True
    # ⛔ **AND A MARKER OF SEVERAL WORDS IS READ WHOLE. 2026-09-28** (`Q141570927` "Not Known
    # Almondsdatter", Emma's error report): the list holds `not known`, `no name`, `namn okänt`,
    # but it was matched a token at a time, so `Not` and `Known` each passed as a given name and
    # the description came out "Not, wife of …". The whole field is compared as well.
    _whole_givn = " ".join(_givn_tokens).casefold()
    if " " in _whole_givn and (_whole_givn in UNKNOWN_MARKERS
                               or _whole_givn in _unknown_markers()):
        _has_marker = True

    # ⛔ **A RELATIONSHIP PHRASE IS A DESCRIPTION, NOT A NAME.** `Wife of William /Lantham/`,
    # `Daughter of Nebridius`, `Søn 1 /Juul/`, `Barn nr 4`, `Kind 2`, `Name not known`: once only
    # real markers armed the rule, the leading word became a `given` name -- 1,841 relation words
    # and 104 `Name` in the census of 2026-09-25. A `GIVN` that OPENS on a relationship word
    # followed by a connector, a number or `nr`, or that says the name is `not known`, names
    # nobody and yields no given name, the same way a stillborn description does.
    _low = [t.casefold().rstrip(".,:") for t in _givn_tokens]
    _relation_phrase = bool(_low) and len(_low) > 1 and _low[0] in relationship_words() and (
        _low[1] in NOT_NAME_WORDS or _low[1] in ("of", "nr", "no", "til", "af", "av", "von")
        or _low[1].isdigit())
    if re.search(r"\bnot known\b", raw_givn or "", re.I):
        _relation_phrase = True

    # ⛔ **A SINGLE LETTER AFTER A GIVEN NAME IS AN INITIAL, WHATEVER THE LETTER.** Ruled
    # 2026-09-24: `Carl I. Berg` has an initial `I.`, not the ordinal one. A person with a
    # SURNAME is not a regnal name, so there a lone `I`/`V`/`X`/`L`/`C`/`D`/`M` is read as the
    # initial it is; with no surname (`Robert VI`, `Bengt I.`) it stays the numeral.
    # Multi-letter numerals (`II`, `IV`) are always numerals.
    # A surname opening on a particle (`d'Amboise`, `de Lorraine`) is a territorial style, and
    # there an undotted Roman letter is the ordinal: `Hugues I d'Amboise` is Hugh the First.
    # A letter that cannot be a numeral at all (`Lars W`) is an initial with or without one.
    _surn_first = ((surn or "").split() or [""])[0].casefold()
    _has_surname = bool(_surn_first)
    _styled = _surn_first in PARTICLES or _surn_first.startswith(("d'", "d’"))
    ordinal = 0
    # After a connector (`der Gute`, `dit Robin`, `genannt`, `the Younger`) the rest of `GIVN`
    # is an epithet or an alias, not a given name -- counted before these were kept, so that
    # keeping `Heinrich` does not mint `Gute` as a `P735`.
    _after_connector = False

    # ⛔ **A LATIN GENITIVE THAT OPENS `GIVN`, OR STANDS AMONG VERNACULAR NAMES, IS A GIVEN NAME.**
    # Census 2026-09-25 (`reports/name-rule-census/latin_vernacular.csv`): `Olai`, `Nicolai` and
    # `Olavi` are 19th-century Norwegian/Danish/Finnish GIVEN names, and a father named Ole/Niels
    # was enough to make them patronymics: `Nicolai Edvard /Nielsen/` (opens the field, 43 such)
    # and `Johan Nicolai Nilsson` (a vernacular first name, and the vernacular patronymic already
    # names the father, 29). The clergy form keeps its patronymic: a Latin first name
    # (`Nicolaus Iohannis Johansson`) or no vernacular patronymic (`Ericus Benedicti`).
    _first = (_givn_tokens or [""])[0]
    _first_latin = _fold(_first).endswith(("us", "as", "es")) or _fold(_first) in LATIN_VERNACULAR
    _vernacular_patronymic = any(is_patronymic(t) for t in _givn_tokens + (surn or "").split())

    # ⛔ **ONLY THE FORMS THE CENSUS NAMED.** The second branch was written for `Olai`, `Nicolai`
    # and `Olavi`, which ARE vernacular given names; it caught every Latin genitive behind a
    # vernacular first name, so `Johan Erici /Ersson Spak/` (`Q141562457`, Emma's Spak model,
    # 2026-09-27) lost `Erici` to a `P735`. `Erici`, `Petri`, `Johannis` are never given names.
    def _latin_is_given(position):
        return position == 0 or (_vernacular_patronymic and not _first_latin
                                 and _fold(_givn_tokens[position]) in LATIN_FORMS_USED_AS_GIVEN)

    for position, token in enumerate([] if (is_description(raw_givn) or _relation_phrase)
                                     else join_particles(_givn_tokens)):
        if name_shape(token)[0].casefold() in NOT_NAME_WORDS:
            _after_connector = True
        # An initial is a CAPITAL letter: `z` (Polish *of*), `e`/`y` (*and*), `o`, `h.` are words
        # and abbreviations, and read as initials they became given names -- 1,446 in the
        # census of 2026-09-25.
        if (position and _MARKER_EXEMPT.match(token) and token[:1].isupper()
                and not _has_marker):
            _roman = token.rstrip(".").upper() in "IVXLCDM"
            _regnal = _roman and ((raw_givn or "").strip(), (surn or "").strip()) in regnal_exceptions()
            if not _roman or (_has_surname and not _regnal
                              and (token.endswith(".") or not _styled)):
                ordinal += 1
                out.append((token, "given", ordinal))
                continue
        if token.casefold().strip(".,'’") in GIVN_TITLE_WORDS:
            out.append((token, "unknown", 0))
            continue
        # **`name_shape` runs on `GIVN` too.** It did not until 2026-08-31, so every marker
        # already in `UNKNOWN_MARKERS` became a `given` name when it sat in the given-name
        # field: `NN`, `Unknown`, `okänd` and `anonyma` each produced a `P735` proposal.
        # The set existed and the field simply never consulted it.
        token, shape = name_shape(token)
        # ⛔ **THE PATRONYMIC TEST COMES FIRST, OR AN ABBREVIATED ONE IS NEVER REACHED.**
        # `name_shape` calls `Nilsdtr.`, `Olsdtr` and `Govertsdtr.` unknown while passing
        # `Nilsdatter` and `Olsdatter` through, so this short-circuit emitted the abbreviated
        # forms as `unknown` and the `is_patronymic` branch below never saw them. The caller
        # keeps only `given` and `patronymic`, so the patronymic fell out of the label.
        #
        # A real marker -- `NN`, `Unknown`, `okänd` -- is not a patronymic, so it still takes
        # the branch below and nothing this guard was written for is weakened.
        if shape and not is_patronymic(token):
            out.append((token, shape, 0))
            continue
        if is_patronymic(token):
            out.append((token, patronymic_or_surname(token, father_name, father_aka,
                                                     children_names), 0))
        elif latin_patronymic(token, father_given) and not _latin_is_given(position):
            # `Nicolaus Iohannis Johansson`, `Magnus Jonæ Uhr`, `Georgius Andreae Troninus`:
            # the Latin genitive stands where a middle name would and is not one.
            out.append((token, "patronymic", 0))
        elif _after_connector:
            out.append((token, "unknown", 0))
        elif not_a_name_word(token):
            out.append((token, "unknown", 0))
        elif not _has_marker:
            ordinal += 1
            out.append((token, "given", ordinal))

    # `SURN` is data, not the last whitespace token of anything. It can still hold a
    # patronym -- `name modelling.txt`: *"We have to check in the given names and in
    # the surname whether it is a patronym"* -- so the same test runs on it.
    # ⛔ **THE FIELD IS READ AS A WHOLE BEFORE IT IS CUT UP.** Two passes, both added
    # 2026-09-14 for the defect that produced the `und` and `(Ulf` name items:
    #   * `_unwrap_surn` -- a field that is ENTIRELY one bracketed span is that span.
    #     `(Ulf af Horsnäs)` is a family name in brackets, not an open bracket followed by
    #     two words, and splitting it first produced the token `(Ulf` with 5 bearers.
    #   * `join_compound_surname` -- a connector with a name on each side joins them.
    # Only then whitespace-split and `join_particles`, which is unchanged.
    # ⛔ **ONE PARSER FOR EVERY SURNAME-TYPE FIELD (Emma, 2026-10-08):** *"married names are no more special ...
    # Married names should go through the same parsing logic."* `_MARNM` used to be split word by word, every
    # word its own married family name, so Geni's `/father of Hallvard/` gave the family names `father` and
    # `Hallvard`; `SURN` already kept the field whole. Both now go through this, and only the role differs.
    def _surname_field(field, married=False):
        part = []
        if _RELATION_PHRASE.match((field or "").strip()):
            return [((field or "").strip(), "unknown", 0)]   # `wife of Ole`, `father of Hallvard`
        surn_field = _unwrap_surn(field or "")
        surn_tokens = join_compound_surname(
            [t for t in re.split(r"\s+", surn_field.strip()) if t])
        # ⛔ **EVERYTHING LEFT IN THE SURNAME FIELD IS ONE SURNAME. Ruled 2026-09-27 (Emma), built
        # 2026-09-28:** parse by field and by form, never by position. Patronymics are taken out by
        # form; from the first token that is clearly not one, the rest of the field is ONE family
        # name, spaces and all (`Sør Kolnes`, `Stromer von Reichenbach`, `Lunde Eriksen`), not a
        # family name per word. Markers (`NN`, a lone farm letter) keep their own handling.
        _surn_parts = list(join_particles(join_nobiliary(surn_tokens)))
        _one_surname = None
        for _k, raw in enumerate(_surn_parts):
            if _one_surname is not None:
                _t, _sh = name_shape(raw)
                # A separator (`Latimer / de Latimer`) divides two spellings of the surname: the
                # one being gathered ends there, and what follows starts afresh.
                if _t in ("/", "|"):
                    part[part.index(None)] = (" ".join(_one_surname), "family", 0)
                    _one_surname = None
                    part.append((_t, _sh or "unknown", 0))
                    continue
                # A bracketed part (`Høeg (Banner)`) is a variant or a second family, a naming
                # question left open on purpose: it ends the surname being gathered and is read
                # on its own, as before.
                if raw.startswith("("):
                    part[part.index(None)] = (" ".join(_one_surname), "family", 0)
                    _one_surname = None
                else:
                    if _sh or (_MARKER_EXEMPT.match(_t) and _t not in ONE_LETTER_FARMS) or not_a_name_word(_t):
                        part.append((_t, _sh or "unknown", 0))
                    else:
                        _one_surname.append(_t)
                    continue
            token, shape = name_shape(raw)
            # ⛔ **A LONE LETTER IN A SURNAME FIELD IS NEVER A FAMILY NAME.** Reported 2026-09-24,
            # after the batch created `N.` as a family-name item twice and was killed by hand:
            # `Ingemund Olson /N. Eiane/`, married `N. Espedal`. In a farm name `N.` is Nordre or
            # Nedre, as `S.` is Søndre and `Ø.` Øvre -- a qualifier on the farm, not a name.
            if (_MARKER_EXEMPT.match(token) and token not in ONE_LETTER_FARMS) or not_a_name_word(token):
                part.append((token, "unknown", 0))
                continue
            if shape:
                part.append((token, shape, 0))
                continue
            # The one difference for `_MARNM`, from the 2026-09-28 patronymic mix-ups audit: in a
            # married-name field a daughter form is always her own patronymic, and a son form only when
            # her father attests it (`Jonas / / Hansson` son of Hans); otherwise it is a married surname
            # (a woman carrying `-son`/`-sen` is a surname). `Olai Plantin`'s Latin genitive likewise
            # needs the father.
            if married and is_patronymic(token):
                if (re.search(r"(?:datter|dotter|d[oó]ttir|dochter)\.?$", token, re.I)
                        or is_daughter_patronymic(token) or _father_attests(token, father_name, father_aka)):
                    part.append((token, "patronymic", 0))
                    continue
            elif is_patronymic(token) and patronymic_or_surname(
                    token, father_name, father_aka, children_names) == "patronymic":
                part.append((token, "patronymic", 0))
                continue
            if latin_patronymic(token, father_given):
                part.append((token, "patronymic", 0))
            else:
                _one_surname = [token]
                part.append(None)                      # the place the one surname goes
        if _one_surname is not None:
            part[part.index(None)] = (" ".join(_one_surname), "family", 0)
        return part

    out.extend(_surname_field(surn))

    married = " ".join((marnm or "").split())
    if married and married.casefold() != " ".join((surn or "").split()).casefold():
        for token, usage, ordinal in _surname_field(married, married=True):
            out.append((token, "married" if usage == "family" else usage, ordinal))

    # A description yields no nickname either. `(--stillborn--)` occurs 11 times and the
    # bracket makes `QUOTED` read it as a byname, so without this it survives the
    # suppression above and reaches Wikidata as an `Amul` alias instead of a `P735`.
    if is_description(raw_givn):
        nicknames = []
    for token in nicknames + [t for t in [" ".join((nick or "").split())] if t]:
        out.append((token, "nickname", 0))

    return out


def classify(label: str) -> list[tuple[str, str, int]]:
    """`(token, usage, ordinal)` for each token of a rendered LABEL.

    **Prefer `classify_fields`.** This guesses what that reads: it takes the last
    token as the family name and cannot see `_MARNM`, `NICK`, or which field a
    patronym came from. It is kept for callers holding only a display string — the
    relationship-label work, and any report keyed on `label_en`.

    `Ane Oline Jonsdatter Raugstad` ->
        (Ane, given, 1) (Oline, given, 2) (Jonsdatter, patronymic, 0)
        (Raugstad, family, 0)

    The last token is the family name **unless it is itself patronymic**, which is
    the ordinary Norwegian case one generation earlier: `Jon Samuelsen` has no family
    name at all and `Samuelsen` must not become one.
    """
    # Geni wraps a nickname in quotes -- `Stine "Stena" Eivindsdatter Garborg` -- and
    # sometimes in parentheses: `Ingvold (Pinkie) Remmie`. The punctuation is Geni's
    # formatting and the name inside it is real, so it is stripped and the token kept.
    # `CLAUDE.md` on Stena: the nickname was taken, not the quotes.
    cleaned = re.sub(r'[\"“”()]', " ", label or "")
    tokens = join_particles([t for t in re.split(r"\s+", cleaned.strip()) if t])
    if not tokens:
        return []

    # A single token is a GIVEN name, not a family name. `Amaterasu`, `Ninigi`,
    # `NN` -- a mononym is a forename, and calling it a surname would put a personal
    # name in `P734` and leave the person with no `P735` at all. A family name needs
    # something in front of it to be the family name OF.
    if len(tokens) == 1:
        return [(tokens[0], "patronymic" if is_patronymic(tokens[0]) else "given",
                 0 if is_patronymic(tokens[0]) else 1)]

    out: list[tuple[str, str, int]] = []
    last = tokens[-1]
    family = last if not is_patronymic(last) else None
    body = tokens[:-1] if family else tokens

    ordinal = 0
    for token in body:
        if is_patronymic(token):
            out.append((token, "patronymic", 0))
        else:
            ordinal += 1
            out.append((token, "given", ordinal))
    if family:
        out.append((family, "family", 0))
    return out


#: ⛔ **A HAPLOGROUP IS NOT A NAME.** Audit 2026-10-06: `Q141653950` Alba Autun went out with
#: `Amul "mtH1"`, her Geni `NICK`. Geni users write DNA haplogroups into `NICK` and `NSFX`
#: (`mtH1`, `mtDNA J1c7a`, `Y-DNA "R-BY100221"`, `I-BY185780`, `(Y-haplogroup R-Z209 - ...)`);
#: 31 name fields in `display-names.csv` on 2026-10-07. Case-sensitive on purpose: `Mtre.`
#: (maestre), `Mtskhetos` and `Mtz` (Martínez) are not haplogroups.
HAPLOGROUP = re.compile(
    r'\((?:Y|mt)-haplogr[^)]*\)'
    r'|\b(?:Y-?(?:DNA|Dna)|mtDNA)\b[\s:]*"?[A-Z][A-Za-z0-9-]*"?'
    r'|\bmt[A-Z][0-9a-z]*\b'
    r'|\b[A-Z]-(?:[A-Z]{1,3})?\d{2,}\b')


def strip_haplogroups(text):
    """`text` without any haplogroup designation, whitespace and dangling punctuation tidied."""
    if not text or not HAPLOGROUP.search(text):
        return text
    out = HAPLOGROUP.sub(" ", text)
    out = re.sub(r"\s*,\s*(?=,|$)", "", out)
    out = " ".join(out.split()).strip(" ,.;")
    return out


def clean_fields(fields):
    """The GEDCOM name fields as the model reads them: a description `GIVN` emptied, and the
    suffix, title tail, leading title and leading territorial designation cut from `GIVN`,
    `SURN` and `_MARNM`. `statements_for` classifies THIS, not the raw fields -- so anything
    checking what the model emits (`tests/test_garborg_day_batch.py`) must clean the same way,
    or `Olof Galle i Sverige`'s `Sverige` reads as a married surname the model never meant.
    """
    fields = dict(fields)
    for _f in ("nick", "nsfx"):
        if fields.get(_f):
            fields[_f] = strip_haplogroups(fields[_f])
    # **⛔ THE DROP CHAIN MUST NOT MANUFACTURE A NAME OUT OF "THERE IS NO NAME".**
    # `drop_leading_title` reads `Stillborn` as a title, so `Stillborn Son` arrived at
    # `classify_fields` as `Son` and `Stillborn daughter 1` as `daughter 1` -- and
    # `classify_fields` recognises the phrase WHOLE, through `is_description`, so it never
    # saw one. That produced `P735` given name *Son*, *daughter* and *1* on **296**
    # stillborn people. Ruled 2026-08-30: stop assigning names to a person who has no
    # names at all.
    #
    # It was invisible because `build-garborg-day` gated the whole name block on its own
    # `_has_given_name`, which reads the RAW field and so answered correctly. The guard
    # masked the defect instead of fixing it, and removing the guard is what surfaced it.
    if is_description(fields.get("givn", "")):
        fields["givn"] = ""
    for _f in ("givn", "surn", "marnm"):
        if fields.get(_f):
            if fields.get("nsfx"):
                fields[_f] = drop_name_suffix(fields[_f], fields["nsfx"])
            fields[_f] = drop_leading_territorial(
                drop_leading_title(drop_title_tail(fields[_f])))
    return fields


def statements_for(label, plan, geni_id, father_qid=None, fields=None,
                   sex="", father_name="", father_aka="", father_given="", children_names=""):
    """(statement lines, notes) for one person's name.

    Each line is `(property, value, qualifiers)` with qualifiers as
    `[(property, value), ...]`, ready for whatever emitter wants them.

    Pass `fields` -- a mapping with `givn`, `surn` and optionally `nick`, `marnm` --
    and the name is read from the GEDCOM fields. Without it the rendered `label` is
    parsed positionally, which is the old behaviour and is worse; see `classify`.

    `father_qid` is the `P144` *based on* target for a patronym -- `name
    modelling.txt` points it at **the person the link names**, not at a name item.
    Omitted when the father has no item yet rather than guessed.

    A `nickname` produces an **alias only** and no statement -- see the block that handles it
    for the 2026-08-29 ruling and why the drop lives here rather than in a caller.

    `sex` is `"M"` or `"F"` and decides one thing only: whether a `_MARNM` family name
    carries `P3831` -> `Q28418670` *married name*. On a man it does not -- see below.
    """
    lines, notes = [], []
    _culture = {}                      # line index -> patronymic culture role
    aliases = []
    given_count = 0

    # **A title never reaches the plan, whichever path builds the tokens.** `Queen of Sweden`
    # lives in Geni's `NSFX` and only becomes a name because the rendered label concatenates
    # it; `surn` picks up its tail the same way. Trimming both here rather than at the callers
    # is `CLAUDE.md` § *Code that is WRITTEN but never CALLED* -- there are two emitters and
    # they have disagreed before.
    # **The TITLE half of the suffix goes first, then the title PHRASE.** `NSFX` is where Geni
    # puts a title, and `build-display-names.py` concatenates it into the rendered name, so a
    # caller that has the field can say exactly which trailing token came from there.
    # `drop_title_tail` cannot: it sees one string with no field boundaries.
    if fields and fields.get("nsfx"):
        label = drop_name_suffix(label, fields["nsfx"])
    label = drop_title_tail(label)
    if fields:
        fields = clean_fields(fields)
        # **`father_name` is what turns a `-sen` token into the right kind of statement.**
        # The test: the same token as the father means an inherited surname (`P734`), a
        # stem matching the father's GIVEN name means a patronymic (`P5056`). Without it the
        # morphology alone decides, which is what every caller did until 2026-08-27 and is
        # still the answer when the father is unknown.
        tokens = classify_fields(fields.get("givn", ""), fields.get("surn", ""),
                                 fields.get("nick", ""), fields.get("marnm", ""),
                                 father_name=father_name, father_aka=father_aka,
                                 father_given=father_given, children_names=children_names)
    else:
        tokens = classify(label)

    given_count = sum(1 for _t, u, _o in tokens if u == "given")

    for token, usage, ordinal in tokens:
        # **A particle and an unknown marker never reach the name plan.** Ruled 2026-08-26:
        # a particle is an integral part of what the people are called and so belongs in
        # the LABEL, and a marker joins the `NN` population `scripts/labels.py` owns. Looking
        # either up would find nothing and file a spurious "not in the plan" note; emitting
        # either would mint an item for `de` or for `?`.
        if usage in ("particle", "unknown"):
            continue

        # **A nickname produces an ALIAS and no statement**, ruled 2026-08-29: nicknames
        # listed in English are unacceptable, so the nickname functionality is dropped and it
        # is `Lmul` against `Amul` instead.
        #
        # `P1449` is monolingual text, so it needs a language tag, and the one being emitted was
        # `en` -- declaring `Byre` and `Christophersdatter` to be English words. There is no
        # right tag available either: the nickname is Norwegian on a person whose label is
        # language-neutral `mul`, and guessing a language per person is the inference this repo
        # refuses everywhere else.
        #
        # **The drop belongs HERE, in the model, and not in the emitter.** It lived in
        # `build-garborg-day.py` from 2026-08-29 until 2026-08-30, so the model went on
        # producing `P1449` while nothing could ever emit it -- and `model-vs-reality.py`, which
        # reads the model, reported **66 people missing a nickname** that no batch would ever
        # add. A phantom gap is worse than a silent one: it reads as work.
        #
        # **The nickname is not lost and its classification is untouched.** The token is still
        # recognised, still kept out of the given names, and still reaches Wikidata through
        # `aliases_for` -- an `Amul` carrying the nickname form beside the `Lmul` carrying the
        # primary name, which is exactly the `Lmul`-against-`Amul` shape that was asked for.
        if usage == "nickname":
            aliases.append(token)
            continue

        # The married name is looked up as a family name -- it IS one, just a later
        # one -- so it shares Garborg's or Jacobson's item rather than needing a
        # separate "married" kind.
        lookup = "family" if usage == "married" else usage
        qid, action = plan.get((token, lookup), ("", "not in the plan"))
        # A token the plan has never seen can still have an item: `von Linné` is `Q111584388`,
        # and since particles joined the family name (2026-09-26) the plan's stems no longer
        # match those tokens at all. `store_name_item` reads our created items and the store.
        if not qid and action == "not in the plan" and " " in token:
            qid = store_name_item(token, lookup)
        # ⛔ **A LATIN PATRONYMIC OUTSIDE THE PLAN STILL FINDS THE ITEM WE CREATED FOR IT.**
        # Error report 2026-09-27, `Q141520180` *Olaus Jonæ Albogius*: `Jonæ` in `_MARNM` parses
        # as his patronymic and `Q141319008` *Jonæ* was created 2026-09-06, but the plan
        # (2026-09-17) has no `(Jonæ, patronymic)` row, so only `Jonsson` ever went out. 36 of
        # our items had that shape (`reports/latin-patronymic-in-married-name.csv`). Only our
        # OWN creations answer here, where each label is one item; the store keeps no
        # ambiguity guard, so a bare token is never resolved against it.
        if not qid and action == "not in the plan" and usage == "patronymic":
            qid = created_name_item(token, lookup)
        if not qid:
            notes.append(f"{token} ({usage}): {action or 'no item'}")
            continue

        if usage == "given":
            # **`P1545` *series ordinal* only where there is more than one given name.**
            # Reported 2026-08-25 as one reason the batches were being run only in part:
            # they consistently included unwanted things, a series ordinal of 1 on a person
            # with only one given name among them.
            #
            # It orders a person's several given names against each other. On somebody with
            # one, there is nothing to order and the qualifier asserts a sequence that does
            # not exist -- the same objection that already restricts `P7452` *reason for
            # preferred rank* to people who have a middle name.
            quals = [(SERIES_ORDINAL, str(ordinal))] if given_count > 1 else []
            # ⛔ **`P7452` -> `Q3409033` *usual forename* IS NO LONGER EMITTED AT ALL.**
            # Ruled 2026-09-14: *"Please stop adding this to the first name in the given names.
            # I do not think it is actually accurate most of the time. Leave it lying around do
            # not try to fix it do not assess anything related to the population affected just
            # drop this item of the pipeline."*
            #
            # So: dropped from the pipeline, and **nothing is corrected**. The instruction is
            # explicit on all three counts — stop emitting, leave what is already on Wikidata
            # where it is, and do not measure who is affected. It is not a defect being fixed,
            # it is a claim we are no longer willing to make: which of several given names a
            # person actually went by is not something the GEDCOM knows, and asserting it from
            # position is § *Never parse a name positionally* wearing a qualifier.
            #
            # The 2026-08-24 rule it replaces only narrowed it to people with a middle name.
            # That narrowing was right and still insufficient: having two given names does not
            # tell you which one was used either.
            #
            # `PREFERRED_REASON` and `USUAL_FORENAME` stay defined — `build-regnal-ordinals.py`
            # uses the same pair for a different and still-valid purpose, marking which regnal
            # name is preferred.
            if ordinal > 1:
                quals.append((HAS_ROLE, MIDDLE_NAME))
            lines.append((GIVEN_NAME, qid, quals))
        elif usage == "patronymic":
            quals = [("P144", father_qid)] if father_qid else []
            lines.append((PATRONYM, qid, quals))
            _culture[len(lines) - 1] = patronymic_culture(token)
        elif usage == "married":
            # Ruled 2026-08-24: a SECOND `P734`, qualified married against birth.
            # **`Q28418670` *married name* only on a woman**, ruled the same day: a married
            # name on a man ontologically means something more like an adopted surname, so
            # it should not carry the married-name role.
            #
            # And it gets **no role at all** rather than `Q118383793` *adoptive name*,
            # because in this material the second surname is usually a **farm name**
            # taken by residence, not by adoption or marriage. `Q141169072` is the
            # case: *Ådne Olsen Grøtheim* became *Ådne Olsen Garborg* by moving to the
            # Garborg farm. Calling that adoption asserts something false, and
            # `reports/garborg-name-transliterations.tsv` already marks Aabø, Fjørtoft,
            # Heigre and Raugstad as farm names. An unqualified `P734` says only that
            # he bore the name, which is all we know.
            if sex == "F":
                lines.append((FAMILY_NAME, qid, [(HAS_ROLE, MARRIED_NAME_ROLE)]))
            else:
                lines.append((FAMILY_NAME, qid, []))
        else:
            # Only qualify the birth family name when a married one sits beside it;
            # a lone surname needs no role and no hand-made item carries one.
            has_married = any(u == "married" for _t, u, _o in tokens)
            quals = [(HAS_ROLE, BIRTH_NAME_ROLE)] if has_married else []
            lines.append((FAMILY_NAME, qid, quals))

    # **One fact, one statement.** A token can sit in two FIELDS and still be one name:
    # `Hans Erikson` carries `Erikson` in both `GIVN` and `SURN`, so `classify_fields`
    # rightly returns it twice and this loop would emit the identical `P5056` twice.
    # `tests/test_p2600_batches.py::test_no_statement_is_repeated` is the invariant, and it
    # went red the moment the father fix changed which token today's batch reached.
    #
    # **This is NOT the duplication `CLAUDE.md` protects.** That rule is about values on
    # Wikidata that are duplicated deliberately to attract bot edits, and about not adding a
    # general de-duplication pass over the data. This drops a byte-identical repeat of one
    # statement inside one generated batch, which asserts nothing the first did not.
    # Leaving it in was the call made earlier today and the suite was right to refuse it.
    # The culture role goes on only where the person has more than one patronymic (the
    # Spak model, see `LATIN_PATRONYMIC_ROLE`): with one there is nothing to tell apart.
    if len({v for p, v, _q in lines if p == PATRONYM}) > 1:
        lines = [(p, v, q + [(HAS_ROLE, _culture[i])] if _culture.get(i) else q)
                 for i, (p, v, q) in enumerate(lines)]
    deduped, seen = [], set()
    for prop, value, quals in lines:
        key = (prop, value, tuple(quals))
        if key in seen:
            continue
        seen.add(key)
        deduped.append((prop, value, quals))
    return deduped, notes


def aliases_for(fields, surn="", marnm=""):
    """Alias strings for an item: the nicknames, and the married full name.

    Aliases were asked for alongside the second `P734` *family name*. A married
    surname makes the person findable under a name no statement spells out, which is
    what an alias is for.
    """
    out = []
    tokens = classify_fields(fields.get("givn", ""), fields.get("surn", ""),
                             strip_haplogroups(fields.get("nick", "")), fields.get("marnm", ""))
    surn = surn or fields.get("surn", "")
    marnm = marnm or fields.get("marnm", "")
    given = [t for t, u, _o in tokens if u == "given"]

    # **A nickname alias carries the SURNAME, or it finds nobody.** Reported 2026-08-26 on
    # `Q141189102`: the alias was `Sally` where it should have been `Sally Ekman`.
    # Her record is `GIVN 'Sigrid "Sally" Manilva'`, `SURN Tunheim`, `_MARNM Ekman`, and a
    # bare `Sally` is not a name anybody could look her up by.
    #
    # The surname used is the **married** one where there is one, because § *The MARRIED
    # name is the real name* makes that the form her primary label takes -- so the alias is
    # the same person's name with the nickname swapped in, not a different person's.
    #
    # `P1449` *nickname* keeps the BARE token, and must: `Sally` is the nickname. It is the
    # alias, whose job is retrieval, that needs the full form.
    # **Unless the nickname ALREADY carries the surname.** Geni's `nick` field is not always a
    # nickname: it frequently holds the person's whole name, often in an abbreviated spelling.
    # `Guri Pedersdatter Foss` has `nick` = `Guri Pedersdtr.Foss`, and appending her surname
    # produced the alias `Guri Pedersdtr.Foss Foss`.
    #
    # **18,759 of 139,080 nickname aliases had the surname doubled** -- 13% -- measured over
    # `reports/display-names.csv`. `Crocker Crocker`, `Rebecca Kaplan Kaplan`,
    # `Johannes Nilsson Nilsson`, `Thorbjørn Lekve Magelssen Magelssen`.
    #
    # The test is `endswith`, not "contains": a nickname that merely mentions the surname
    # somewhere still wants it appended in the ordinary position, and the reported case is
    # untouched -- `Sally` does not end with `Ekman`, so it still becomes `Sally Ekman`, which
    # is the whole point of the alias.
    # **The `NICK` FIELD is not a nickname and never takes the surname.** Reported
    # 2026-09-04 on `Carolina Gustafsdotter Wittfooth`: her surname was repeated twice in a
    # `mul` alias -- the item went out carrying
    # `Amul "Wittfoth Wittfooth"`. Her record is `NICK Karolina`, `NICK Wittfoth`,
    # `SURN Wittfooth`, `_MARNM Wittfooth`: the `NICK` holds an alternate SPELLING of the
    # surname, so appending the surname spells it twice.
    #
    # `classify_fields` gives both sources the usage `nickname` and this function could
    # not tell them apart. They are different things, and the census says so --
    # 152,447 name records carry a `NICK` and the field is overwhelmingly Geni's *also
    # known as*, an alternate NAME rather than a byname: `Sally Miller`,
    # `Bethiah Lathrop`, `Rebecca Kaplan`, `Thorbjørn Lekve Magelssen`,
    # `Ludvig II Änkyttäjä`, `Jägerhorn af Spurila`. Every one of those reads correctly
    # on its own and badly with a surname stapled on.
    #
    # **The reported `Sally` case is the OTHER source and is untouched.** `Q141189102` is
    # `GIVN 'Sigrid "Sally" Manilva'`, `SURN Tunheim`, `_MARNM Ekman` -- and her `nick`
    # column is EMPTY. `Sally` is a quoted token inside `GIVN`, which is a genuine byname
    # and is not findable bare, so it still becomes `Sally Ekman`; that is what
    # `CLAUDE.md` § *A nickname alias carries the SURNAME* is about and it still holds.
    #
    # The `endswith` guard stays on the quoted path. It was written for the doubling in
    # the `NICK` field -- 18,759 of 139,080 nickname aliases, 13% -- and matching on the
    # SOURCE rather than on the string catches the variant spellings it could not:
    # `Eccleston` against `Eggleston`, `Monradi` against `Monrad`, `Slason` against
    # `Slawson`. A similarity threshold would have been the other way to reach those, and
    # this repo does not have one.
    surname = " ".join((married_name_of({"marnm": marnm}) or surn or "").split())
    quoted = {(m.group("token") or m.group("apos") or m.group("paren")).strip()
              for m in QUOTED.finditer(fields.get("givn", "") or "")}
    for token, usage, _ordinal in tokens:
        if usage == "nickname":
            bare = token.strip()
            if bare not in quoted:
                full = bare
                # ⛔ **A BARE PATRONYMIC TAKES THE GIVEN NAMES; A TITLE IS NO ALIAS. 2026-09-28**
                # (the aliases audit, `reports/nickname-field-kinds.csv`): 3% of `NICK` fields
                # are a lone patronymic (`Trond Eriksen Lunde`, `NICK Eiriksson`), which went out
                # as the alias `Eiriksson`, a name nobody is looked up by (§ a bare surname is not
                # a name); it becomes `Trond Eiriksson`. And a `NICK` that is a title or an
                # epithet (`King of the Isle of Man and of Dublin`) is not a name at all
                # (§ A TITLE IS NOT A NAME), so it gives no alias.
                if drop_label_title(bare) != bare:
                    continue
                if " " not in bare and is_patronymic(bare) and given:
                    full = f"{' '.join(given)} {bare}"
            elif surname and bare.casefold().endswith(surname.casefold()):
                full = bare
            else:
                full = f"{bare} {surname}".strip()
            if full and full not in out:
                out.append(full)
    married = married_name_of(fields)
    if married and married.casefold() != " ".join(
            (fields.get("surn") or "").split()).casefold():
        if given:
            out.append(f"{' '.join(given)} {married}")

    # **The bracketed form itself is an alias**, ruled 2026-08-26: an `Amul` for the brackets.
    # The two `P734` *family name* statements are coequal and unqualified, so nothing in the
    # statements records how Geni actually writes the name; the alias does, and it is what
    # makes the person findable by what is on their profile page.
    for field in ("surn", "marnm"):
        raw = " ".join((fields.get(field) or "").split())
        if raw and any(PAREN.match(t) for t in raw.split()):
            # ⛔ **A BARE SURNAME IS NOT A NAME, AND `else raw` EMITTED ONE.** Reported
            # 2026-09-17 off the batch: a created item carrying `mul:"Øverland"` as an alias,
            # with no given name in front of it. § *A bare given name is not a label* is the same
            # rule from the other end -- a farm name alone identifies a farm, not a person -- and
            # § *No given name is not no name* says the answer is `NN`, never silence and never
            # the surname standing in for the whole person. `NN` is preserved in `mul` on purpose
            # so the gap shows.
            full = f"{' '.join(given) if given else 'NN'} {raw}".strip()
            if full not in out:
                out.append(full)
    return out


# ⛔ **A LABEL COMPOSED FROM THE NAME ITEMS, STRICTLY. Ruled 2026-09-27 by AskUserQuestion.** A
# person's label in a language is the labels their name items carry in that language, joined in
# name order (given names by `P1545`, patronymics, family names), and it is written only when EVERY
# part has one. Transliteration is phased out over time in favour of this; nothing is guessed. Two
# preconditions measured the same day: a part whose label is in the wrong script for the language
# counts as unlabelled (100 of 3,839 name items, `reports/name-item-labels-wrong-script.csv`: a zh
# label that is the Latin name reused), and the parts must cover the whole name, since many items
# hold only a `P735` (`Q102856512` would compose to just セミョン). Not yet wired: each language is
# switched over on its own once coverage allows (queue).
_HAN = "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
LABEL_SCRIPT = {
    "ja": re.compile("^[\u3040-\u30ff\u31f0-\u31ff" + _HAN + "\u30fb\uff65=\uff1d]+$"),
    "zh": re.compile("^[" + _HAN + "\u00b7\u2027\u30fb]+$"),
    "ko": re.compile("^[\uac00-\ud7a3\u1100-\u11ff\u3130-\u318f" + _HAN + r"\s-]+$"),
}
LABEL_JOIN = {"ja": "\u30fb", "zh": "\u00b7"}

#: \u26d4 **NO NAME STATEMENTS OR NAME ITEMS FOR A SINOSPHERE PERSON. Decided 2026-10-06** (queue item
#: "Japanese (Sinosphere) names are parsed wrong as a whole"; `name modelling.txt` \u00a7 SINOSPHERE NAMES).
#: The model reads names in Western order, so `Fujiwara no Otomaro` gave `P735` "No", `Abe no Funamori`
#: `P735` Abe (\u30a8\u30a4\u30d6), `\u8972\u9ac4\u547d` `P734` "Mikoto" (the honorific \u547d), `\u5b89` `P735` "Enn" (an Estonian name).
#: Measured live 2026-10-06: 22 of the 45 statements we sent onto Sinosphere items were wrong
#: (`reports/sinosphere-name-live-2026-10-06.csv`). A person is Sinosphere when Geni's CJK name is Han
#: script, or Han is in `GIVN`/`SURN`, or the Latin name has the particle `no`.
_SINO_DOT = re.compile("[\u00b7\u30fb\uac00-\ud7af]")
_SINO_PARENS = re.compile(r"[(\uff08][^)\uff09]*[)\uff09]|\d+\s*\u4e16")
_SINO_HAN = re.compile("[" + _HAN + "]")


def sinosphere_person(fields=None, cjk=""):
    """True when the pipeline must not model this person's name (see the comment above)."""
    form = (cjk or "").split(" | ")[0]
    if form and not _SINO_DOT.search(form) and _SINO_HAN.search(_SINO_PARENS.sub("", form)):
        return True
    fields = fields or {}
    text = " ".join(fields.get(k) or "" for k in ("givn", "surn"))
    # Lower-case `no` as a word of its own is the Japanese particle (`3e57ae1bc0`), wherever Geni put it.
    return bool(_SINO_HAN.search(text) or "no" in text.split())
#: A `ja` name-item label written only in hiragana (`\u307e\u308a\u3048` for Marie, 2026-09-28) is no reading of
#: a Western name, which is katakana; such a part counts as unlabelled.
_ONLY_HIRAGANA = re.compile("^[\u3040-\u309f\u30fc\u30fb]+$")


def compose_label(parts, lang, label_of, whole):
    """The `lang` label composed from the name items `parts` (QIDs in name order), or None.

    `label_of(qid, lang)` gives a name item's label in a language (None when it has none);
    `whole` is the person's full name in Latin letters (the derived label). None when a part has no
    label in `lang`, when one is in the wrong script, or when the parts' own `mul` (else `en`)
    labels do not account for every word of `whole`.
    """
    if not parts or not whole.strip():
        return None
    got = []
    for q in parts:
        text = (label_of(q, lang) or "").strip()
        script = LABEL_SCRIPT.get(lang)
        if not text or (script and not script.match(text)) or (
                lang == "ja" and _ONLY_HIRAGANA.match(text)):
            return None
        got.append(text)
    latin = " ".join((label_of(q, "mul") or label_of(q, "en") or "") for q in parts)
    # In ORDER, not as a bag of words (2026-09-28): `Øvre Bjørheim`, split by the old surname
    # reading into two items, composed `Bjørheim Øvre` and passed a sorted comparison.
    if latin.casefold().split() != whole.casefold().split():
        return None
    return LABEL_JOIN.get(lang, " ").join(got)


#: ⛔ **A SCHOLARLY TRANSLITERATION IS LATIN.** Reported by Emma, 2026-12-21: `Q4730963 Lmul "Aisha"`
#: "goes in every quickstatements run", and the live label it proposes to overwrite is `ʿĀʾiša`. Also
#: the item she opened that whole session with, `wd:Q141455100`
#: (*"This guy currently has the correct mul label lol. idk why he was fixed"*), whose label is
#: `Yosef ben Shlomo ibn ʿAwkal, Nasi, al-Romi`.
#:
#: The cause: `ʿ` U+02BF and `ʾ` U+02BE are MODIFIER LETTER LEFT/RIGHT HALF RING, category `Lm`, so
#: `isalpha()` is true and `unicodedata.name()` starts with "MODIFIER", not "LATIN". Every
#: `is_latin()` in this repo therefore called those labels non-Latin, the repair pass treated them as
#: a wrong script, and the batch proposed replacing a correct romanisation with a crude one every
#: single run -- which also meant `still_to_do` never saw the row go live, so it never retired
#: (§ AN APPLICATION IS APPLIED UNTIL IT IS LIVE).
#:
#: These characters carry the ʿayn and hamza of Arabic, Hebrew and Berber romanisation, the ʻokina of
#: Polynesian, and stress marks. They belong to no script. A modifier letter that DOES name a script
#: (MODIFIER LETTER SMALL GREEK ..., and the Cyrillic and Armenian ones) still disqualifies.
_SCRIPTS_IN_MODIFIER_NAMES = ("GREEK", "CYRILLIC", "HEBREW", "ARABIC", "ARMENIAN", "HAN",
                              "HIRAGANA", "KATAKANA", "HANGUL", "GEORGIAN", "DEVANAGARI")


def script_neutral_letter(ch):
    """True when `ch` is alphabetic but belongs to no script, so it cannot disqualify a label.

    The spacing modifier letters, U+02B0 to U+02FF, except the handful that name a script of their
    own. `ʾ ʿ ʻ ʼ ʽ ˈ ˌ` are the ones that actually turn up in transliterated names.
    """
    import unicodedata
    if not ("\u02b0" <= ch <= "\u02ff"):
        return False
    name = unicodedata.name(ch, "")
    return not any(s in name for s in _SCRIPTS_IN_MODIFIER_NAMES)


def latin_letters_only(text):
    """True when every script-bearing letter in `text` is Latin. Empty of letters: False.

    The one definition the whole repo should use. Diacritics survive NFD as combining marks, which
    are not `isalpha()`; script-neutral modifier letters are skipped by `script_neutral_letter`.
    """
    import unicodedata
    letters = [c for c in unicodedata.normalize("NFD", text)
               if c.isalpha() and not script_neutral_letter(c)]
    return bool(letters) and all(unicodedata.name(c, "").startswith("LATIN") for c in letters)


# ---------------------------------------------------------------------------------------------
# ⛔ `mul` IS CATEGORICALLY LATIN, AND THE GUARD LIVES HERE. Emma, 2026-09-21: "Mul is categorically
# only latin and any letter from any script should stop it from going through. Diacritics are okay
# though."
#
# It is here because of this repo's own rule, `docs/rules/names.md` § *A GUARD IN ONE EMITTER IS NOT
# A GUARD*: "There are two emitters; rules live in `namemodel`." On 2027-01-01 the audit found FOUR
# separate definitions of this guard and none of them here -- `build-agreeing-latin-labels.py`,
# `build-mul-labels.py`, `build-garborg-day.py` (as `is_latin_text`, for descriptions) and
# `daily_batch_emit.py`, the last written that same night by the session doing the audit. They did
# not agree: the newest tested `"LATIN" in unicodedata.name(ch)`, which passes FULLWIDTH LATIN
# letters (`ｆｕｌｌｗｉｄｔｈ`) because their character names merely contain the word, so a fullwidth
# name could have gone into a `mul` label that `build-mul-labels.py` would have refused.
#
# This is that refusal, copied from `build-mul-labels.py`, which `CLAUDE.md` names as the authority.
# The three older copies are left where they are: `build-garborg-day.py`'s belongs to the FROZEN
# description logic, which is not improved even when it could be. New emitters import this one.
# ---------------------------------------------------------------------------------------------
def is_latin(s: str) -> bool:
    """True when every LETTER in `s` is a Latin-script letter. Diacritics and punctuation pass.

    `unicodedata.normalize("NFD", ...)` splits a precomposed letter into its base and a combining
    mark; a combining mark is category `Mn` and so is not `isalpha()`, which is what makes `é`,
    `ø`, `æ` and `ß` pass while `Мономахиня`, `謝`, `이` and `ｆｕｌｌｗｉｄｔｈ` do not.
    """
    for ch in unicodedata.normalize("NFD", s):
        if ch.isalpha() and not unicodedata.name(ch, "").startswith("LATIN"):
            return False
    return True
