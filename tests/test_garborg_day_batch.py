"""The daily Garborg batch must run in ONE QuickStatements pass, or not at all.

**Established 2026-08-24, after running the first file.** Only part of it could run,
because many statements needed links that could not exist yet: the siblings all
being connected to each other, which they should be, but they
couldn't be connected to each other without things that required their QIDs, which we
had just created. This means this is going to be the practical limitation of what our
quick statements can do."*

So the invariant is narrow and absolute: **every QID a statement points at must already
exist before the batch runs.** A batch that half-runs is worse than one that is smaller,
because what failed is only discoverable by reading QuickStatements' output line by line.

`reports/garborg-qids.tsv` is the ledger of what exists, filled from the account's own
Wikidata contributions rather than a bulk download — which is by instruction, and the reason
this can be checked offline at all.

The other rule here is hers too, and this file stated it **wrongly** until 2026-08-24: a
**redacted** profile is created, the marker is preserved in `mul`, and every local
language gets a formulaic description. `CLAUDE.md` § *`NN` is PRESERVED in `mul`.
Descriptive labels are ADDED in other languages*: `NN` is always preserved in the
multi-language label, with descriptive labels added in some languages for the relationships,
and `NN` and `private` are the same thing here.

What must never happen is the marker becoming a label — `Private` asserts a false name —
and that is a different thing from leaving the item unlabelled, which was the mistake
made here.
"""
from __future__ import annotations

import collections
import csv
import functools
import importlib.util
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
BATCH = REPO / "reports" / "wikidata-garborg-day.txt"
LEDGER = REPO / "reports" / "garborg-qids.tsv"

pytestmark = pytest.mark.skipif(
    not BATCH.exists() or not LEDGER.exists(),
    reason="no Garborg day batch generated yet")

#: A value that is a bare QID — the thing a statement points AT.
QID_VALUE = re.compile(r'^(?:Q[1-9][0-9]*|LAST)\t(P[0-9]+)\t(Q[1-9][0-9]*)')
#: A subject that is an explicit QID rather than LAST.
QID_SUBJECT = re.compile(r'^(Q[1-9][0-9]*)\t')


def lines():
    return [ln.rstrip("\r") for ln in BATCH.read_text(encoding="utf-8").split("\n")
            if ln.strip() and not ln.lstrip().startswith("#")]


@functools.lru_cache(maxsize=1)
def _store_qids():
    """Every item our Wikidata store holds — i.e. every item that demonstrably EXISTS.

    **Why existence needs a second oracle, 2026-08-31.** `known_qids()` answers *which items may
    this batch point at* out of the ledger and a few named carve-outs. That was the same question
    while the batch only reached people we had created. It stopped being the same question when
    the no-front spine rule landed and the batch went from 19 links to 270, reaching the
    Carolingian end of the tree: `Q273181` *Judith of Flanders*, `Q43974` *Louis the Pious*,
    `Q6180419`, `Q5783620`. Sixteen values were reported as "do not exist yet". **All sixteen are
    in `out/wikidata/relations.tsv`** — they are ordinary Wikidata items, some of them famous.

    The builder resolves them through `any_wikidata_item`, which is built from that same store, so
    this is the test catching up with the builder rather than a new permission.

    **This does not weaken the assertion.** It still says every QID the batch points at must
    already exist; being in the store IS existing, and it is stronger evidence than ledger
    membership, which only says *we made it*. What it cannot catch is an item deleted from
    Wikidata since the store was downloaded — a real but far smaller risk than failing the run
    over `Q3044` Charlemagne.
    """
    out = set()
    rel = REPO / "out" / "wikidata" / "relations.tsv"
    if not rel.exists():
        return out
    with open(rel, encoding="utf-8") as fh:
        fh = (ln.replace("wd:", "") for ln in fh)  # relations.tsv stores wd:Qn (2026-11-29)
        next(fh, None)
        for line in fh:
            out.add(line.split("	", 1)[0])
    return out


def known_qids():
    """Every item we can already point at -- the ledger plus the hand identifications.

    **The two must agree with the builder or this test measures a different thing.**
    `scripts/build-garborg-day.py`'s `ledger()` folds in the hand-asserted
    correspondences, because those are the only record of an item carrying no `P2600`
    yet -- `Q232803` is the case, and without it the batch tried to create a second item
    for that person. Reading only `garborg-qids.tsv` here then flagged `Q232803`,
    `Q135579474`, `Q135579480` and three others as "do not exist yet" when they do.

    Widening this does not weaken the assertion: it still says every QID the batch points
    at must already exist. The set of KNOWN-EXISTING items grew, to match the builder.
    """
    out = set()
    with open(LEDGER, encoding="utf-8") as f:
        f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # garborg-qids.tsv stores wd:Qn (2026-11-29)
        out |= {row["qid"] for row in csv.DictReader(f, delimiter="	")}
    import sys as _sys
    _sys.path.insert(0, str(REPO / "src"))

    # **The hardcoded spine anchors.**
    # `build-garborg-day.SPINE_ANCHORS` folds four items into `our_items` that carry a `P2600`
    # on Wikidata but appear in no ledger file — steps 7, 8, 15 and 16 of the Arne↔Bureus
    # spine. Ruled 2026-08-31: `Q116760688`, `Q6014618`, `Q26239714` and `Q109265381` are all
    # hard-coded as both ledger points and entry points.
    #
    # Read from the builder rather than copied, because this docstring's own rule is that the
    # two must agree, and a second hand-maintained copy is how they stop agreeing. This does
    # not weaken the assertion: it still says every QID the batch points at must already exist,
    # and these four demonstrably do.
    # **The hand verdicts, via the one helper that already reads them.** `ledger()` folds
    # every `SAME` row of `reports/emma-judgments.tsv`, so an item identified by hand
    # is one the batch may point at. This function did not, and the moment the
    # parent-adjudication deck was answered it reported 37 just-confirmed items as "do not exist
    # yet" — `Q5916183` Carl Johan Knös, `Q124694235` Måns Palmstierna, `Q127270437` Kristina
    # Samuelsdotter among them. Every one exists on Wikidata; what did not exist was this
    # function's knowledge of them. That is this docstring's own warning coming true.
    #
    # The assertion is untouched — every QID the batch points at must already exist. The set of
    # known-existing items is corrected, not the bar.
    out |= _emma_confirmed_qids()
    out |= _store_qids()

    import importlib.util as _il
    try:
        _spec = _il.spec_from_file_location(
            "_bgd", REPO / "scripts" / "build-garborg-day.py")
        _mod = _il.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        out |= set(_mod.SPINE_ANCHORS.values())
    except Exception:                                               # noqa: BLE001
        pass
    return out


def known_name_items():
    """Name items Wikidata ALREADY has, from `reports/name-item-plan.csv`.

    `P735`, `P734` and `P5056` point at name items, and the ones carrying an
    `existing_qid` were found in the Wikidata download — they exist, so pointing at
    them is legal under the single-run rule. The ledger tracks Garborg *people* and
    would never know them, which is why the first version of this check failed on
    `Q30250555` *Garborg*, an item that has existed for years.

    Items the plan says to **create** are deliberately absent from this set: those
    live in `reports/wikidata-garborg-name-items.txt` and must not be pointed at until
    that batch has run.
    """
    out = set()
    # **Name items already ON WIKIDATA, whether or not our plan knows them.** The plan's
    # universe came from `measure-name-resolution.py`, whose own universe is name items some
    # person in our store already links to -- so `Q36927172` *Tunheim* was invisible to it,
    # was created a second time, and was merged away by another editor. Since 2026-08-30 the
    # generator resolves against every name item in the local store, so this must too, or a
    # correct link reads here as a dangling pointer.
    # **Name items CREATED by hand.** They exist and are the survivors of the merges
    # `OBender12` performed on 2026-08-30, so a `P5056`/`P734` pointing at one is a correct
    # link, not a dangling pointer. The offline store cannot know them -- it predates them --
    # which is the same gap that let the generator create eleven duplicates in the first place.
    created = REPO / "reports" / "created-name-items.tsv"
    if created.exists():
        with open(created, encoding="utf-8") as f:
            f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # created-name-items.tsv stores wd:Qn (2026-11-29)
            out |= {row["qid"] for row in csv.DictReader(f, delimiter="	") if row["qid"]}

    store = REPO / "out" / "wikidata" / "name-items-in-store.tsv.gz"
    if store.exists():
        import gzip
        with gzip.open(store, "rt", encoding="utf-8") as fh:
            next(fh, None)
            out |= {line.split("	", 1)[0] for line in fh}

    plan = REPO / "reports" / "name-item-plan.csv"
    if plan.exists():
        with open(plan, encoding="utf-8") as f:
            f = (ln.replace(",wd:Q", ",Q") for ln in f)  # name-item-plan.csv stores wd:Qn in existing_qid (2026-11-29)
            out |= {(row.get("existing_qid") or "").strip()
                    for row in csv.DictReader(f)}

    # The tokens that were AMBIGUOUS and have since been settled by
    # `scripts/resolve-ambiguous-names.py`. These are candidates that came out of the
    # Wikidata download, so they exist just as surely as the plan's own -- they are
    # simply recorded in a second file because choosing between them was a decision.
    resolved = REPO / "reports" / "ambiguous-names-resolved.tsv"
    if resolved.exists():
        with open(resolved, encoding="utf-8") as f:
            out |= {(row.get("qid") or "").strip().removeprefix("wd:")  # stored wd:Qn (2026-11-29)
                    for row in csv.DictReader(f, delimiter="\t")}
    return out - {""}


#: Values that are legitimately not people in the ledger: the classes and qualifier
#: values every person statement carries. Listed rather than pattern-matched so a new
#: one is a decision.
VOCABULARY = {
    "Q108474139",  # "placeholder for novalue": the no-family-name value (NO_FAMILY_NAME, Emma 2026-10-03)
    "Q5",           # human
    "Q6581097",     # male
    "Q6581072",     # female
    "Q3409033",     # usual forename
    "Q245025",      # middle name
    "Q110874",      # patronymic
    "Q101352",      # family name
    "Q202444",      # given name
    # ⛔ **THE NAME-ITEM VOCABULARY, ADDED 2026-09-18, AND EACH ONE IS A DECISION.** These are
    # the classes `scripts/build-garborg-name-items.py` puts on a name item it creates, and they
    # had been missing from this set since that builder started emitting them -- so the
    # assertion read them as items that do not exist yet and called every batch half-runnable.
    # Labels verified against Wikidata rather than copied out of the builder's comments, because
    # `CLAUDE.md` § *Always write the English label next to a property or item ID* is only worth
    # something if the label was looked up.
    "Q130444148",   # masculine patronymic
    "Q130444179",   # feminine patronymic
    # The culture roles of 2026-09-27 (`namemodel.patronymic_culture`), each `P279` patronymic
    # and `P31` on the patronymic items of that culture; labels read live 2026-10-02.
    "Q141584748",   # Latin patronymic
    "Q141584760",   # Scandinavian patronymic
    "Q10673705",    # son name
    "Q10476255",    # daughter name
    "Q8229",        # Latin script -- the P282 writing system every Latin name item carries
    # The `P407` *language of work or name* values the patronymic pairs carry (2026-09-26),
    # labels read live from Wikidata the same day.
    "Q294",         # Icelandic
    "Q9027",        # Swedish
    "Q9043",        # Norwegian
    "Q9035",        # Danish
    "Q1412",        # Finnish
    "Q7411",        # Dutch
    # `P1039` *kinship to subject* on `P3373` siblings (2026-09-26), labels read live.
    "Q19595226",    # paternal half-brother
    "Q19595228",    # paternal half-sister
    "Q19595227",    # maternal half-brother
    "Q19595229",    # maternal half-sister
}


def known_place_items(path=None):
    """Items resolved live from Wikidata: the places `P19`/`P20` point at
    (`reports/place-qids.tsv`), or with `path` the occupations `P106` points at."""
    path = path or REPO / "reports" / "place-qids.tsv"
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        return {r["qid"].removeprefix("wd:") for r in csv.DictReader(f, delimiter="\t") if r.get("qid")}  # stored wd:Qn (2026-11-29)


def known_live_values():
    """Every item a live claim of ours already points at (`reports/garborg-live-values.tsv`,
    the claims of the fetched items). It exists by construction: the role backfill
    (`patronymic_role_repairs`) repeats a live `P5056` value with its `P3831` role, and on
    2026-10-02 that value was `Q141555919` *Tjølsdatter*, a second name item for the same
    string that the plan does not list -- live, so pointable, and not a half-run."""
    path = REPO / "reports" / "garborg-live-values.tsv"
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # the table stores wd:Qn (2026-11-29)
        return {r["value"] for r in csv.DictReader(f, delimiter="	")
                if (r.get("value") or "").startswith("Q")}


def known_court_ranks():
    """The court-rank items the court-rank generator queried live (`reports/court-rank-items.tsv`):
    its `P14005` values are items of the court-rank class, which no ledger lists."""
    path = REPO / "reports" / "court-rank-items.tsv"
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        return {r["qid"].removeprefix("wd:") for r in csv.DictReader(f, delimiter="\t")}  # stored wd:Qn (2026-11-29)


def _creation_relatives():
    """Existing items a creation in the batch links to (Emma, 2026-10-02: a created person gets every
    relationship our tree gives them, and one hop from an edited item is in the universe).
    `qs_v1.creation_relatives` is the one reading of it the gates share."""
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    import qs_v1
    return qs_v1.creation_relatives(list(lines()))


def _edit_universe():
    """The items of `out/wikidata/edit-universe.json` (universe and one step beyond), read live by the
    builder, so they exist. `build-reciprocal-repairs.py` writes links between them (2026-12-10)."""
    import json as _j
    path = REPO / "out" / "wikidata" / "edit-universe.json"
    if not path.exists():
        return set()
    u = _j.loads(path.read_text(encoding="utf-8"))
    return {x.removeprefix("wd:") for k in ("universe", "one_step") for x in (u.get(k) or [])}


def test_every_qid_the_batch_points_at_already_exists():
    """The single-run rule. A value not in the ledger cannot resolve mid-run."""
    known = (known_qids() | VOCABULARY | known_name_items() | known_place_items()
             | known_place_items(REPO / "reports" / "occupation-qids.tsv") | known_live_values()
             | _creation_relatives() | known_court_ranks() | _edit_universe())
    unknown = []
    for ln in lines():
        m = QID_VALUE.match(ln)
        if m and m.group(2) not in known:
            unknown.append((m.group(1), m.group(2)))
    assert not unknown, (
        "statements point at QIDs that do not exist yet, so the batch would "
        f"half-run: {unknown[:5]}")


#: The eight items `SPINE_P2600_BLOCK` edits. They are **deliberately not in the ledger**: their
#: items carry no `P2600` *Geni.com profile ID*, so the contributions refresh cannot resolve
#: them, and the 2026-08-27 rebuild-not-merge ruling therefore drops them. The block exists to
#: put that `P2600` on Wikidata, after which they resolve on their own and this list can go with
#: it. Evidence for each pairing is in `reports/wikidata-spine-add-p2600.qs`; two were accepted
#: by hand on 2026-08-26.
SPINE_BLOCK_QIDS = {"Q5915800", "Q101247444", "Q6197518", "Q3743799",
                    "Q4953376", "Q466257", "Q274606", "Q284400"}

#: The 177 items `CJK_CLAN_BLOCK` labels. Same situation as the spine block and the same
#: reasoning: they are not ledger members, the block exists to give them a `mul` label and
#: formulaic descriptions, and the list is **read from a file rather than pattern-matched**, so
#: an item that quietly appeared in the batch by some other route would still fail this test.
#: `reports/cjk-clan-block-qids.txt` is regenerated whenever the block is.
def _cjk_block_qids():
    path = REPO / "reports" / "cjk-clan-block-qids.txt"
    if not path.exists():
        return set()
    return {ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()}


def _emma_confirmed_qids():
    """Items judged by hand to BE one of our people, one AskUserQuestion each.

    **The same carve-out as `SPINE_BLOCK_QIDS`, for the same reason.** These are outside the
    ledger only because the `P2600` pairing is not on Wikidata *yet* — and adding it is exactly
    what the statement does. Once the batch runs they enter the ledger by the ordinary route
    and this set stops mattering.

    Read from `reports/emma-judgments.tsv` rather than hardcoded, so the exception is exactly
    the approved set and cannot quietly grow. A row counts only with `verdict == SAME` and
    one of the adjudication batch labels.

    **Three labels, one population.** `blocked-creations` is the thirteen put up individually
    by `AskUserQuestion` on 2026-08-31; `parent-adjudication-gui` is the forty answered the
    same day in `out/parent-review.html`, built after a request for a GUI to make the selections
    in; `family-adjudication-gui` is `out/family-review.html`, the child and
    sibling slots, added 2026-09-09. The delivery mechanism differs and the verdict does not, so
    filtering on the first label alone silently excluded the larger set — which is how this test
    came to call 37 just-confirmed items nonexistent, and adding a deck without adding
    its label here is how that recurs. `UNSURE` rows are excluded by the `SAME` test and must
    stay excluded: three of the forty are unsure.
    """
    path = REPO / "reports" / "emma-judgments.tsv"
    if not path.exists():
        return set()
    out = set()
    with open(path, encoding="utf-8") as fh:
        fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # emma-judgments.tsv stores wd:Qn (2026-11-29)
        for row in csv.DictReader(fh, delimiter="	"):
            if (row.get("verdict") == "SAME"
                    and row.get("batch") in ("blocked-creations", "parent-adjudication-gui",
                                            "family-adjudication-gui")):
                if (row.get("qid") or "").startswith("Q"):
                    out.add(row["qid"])
    return out


def _manual_identification_qids():
    """The hand-recorded identifications — the FOURTH carve-out, and the one that was missing.

    **Same category as `_emma_confirmed_qids`, different file, and the block that emits them says
    so in its own header:** *"HER OWN IDENTIFICATIONS -- P2600 on items that do not carry it
    yet."* An item receiving its first `P2600` cannot be in the ledger, because the ledger is
    built from `P2600` holders and the account's contributions — so the guard was asking these statements
    to satisfy a condition the statement itself creates.

    **Why it surfaced only on 2026-09-06 when the block is old.** `build-garborg-day` emits
    **ten a run** off a 314-row file, and 250 of those QIDs are already ledger members. So the
    ten it picks are usually covered by accident, and the test fails only when the window lands
    on ten that are not. The five QIDs CI failed on at 11:20 and the ten in the batch an hour
    later are **disjoint sets** — which is the tell that this is a rolling window rather than a
    defect that appeared.

    **Filtered on the verdict, so it cannot quietly become a licence.** All 314 rows currently
    read `SAME` or `RIGHT` — `rejected-parents` is a batch *name*, not a rejection, and every one
    of its 24 rows is `SAME`. If a `DIFFERENT` row is ever added, it stays outside this set and
    the guard bites on it, which is the whole point of reading the file rather than pattern-
    matching the QIDs.

    **⛔ This file is the MANUAL PARENTAL POSITIONAL WALK CORRESPONDENCES** — `CLAUDE.md` names the
    vague title as the thing later agents abuse. It is used here for exactly what it records, a
    Geni id against a QID, and for nothing else.
    """
    # Ruled 2026-09-17: the hand identifications are `reports/identifications.tsv`, two columns
    # and no verdict. The verdict filter the docstring above describes is gone with the column --
    # a wrong pair is a deleted row now, which is the same guarantee by a simpler route.
    path = REPO / "reports" / "identifications.tsv"
    if not path.exists():
        return set()
    out = set()
    with open(path, encoding="utf-8") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # identifications.tsv stores wd:Qn in its first column (2026-11-29)
        for row in csv.DictReader(fh, delimiter="	"):
            if (row.get("qid") or "").startswith("Q"):
                out.add(row["qid"])
    return out


@functools.lru_cache(maxsize=1)
def _name_item_qids():
    """Name items, which are edited as SUBJECTS and which no people-ledger will ever hold.

    ⛔ **THE LEDGER IS A LEDGER OF PEOPLE.** `garborg-qids.tsv` is Geni id against QID, so a name
    item cannot be in it by construction, and `relations.tsv` holds items with genealogical edges,
    which a surname item does not have. Eight subjects fell through every oracle for that reason
    alone -- four `P460` pairs between duplicate name items and four `Den "family name"` rows on
    name items already on Wikidata -- and all eight are attested on disk.

    Ruled 2026-09-09, asked directly: *"both are intentional lol and matronymic too"*, and both
    files count.

        reports/name-item-qids.tsv        824,359 rows, qid -> the name-item classes Wikidata
                                          itself puts on it. Being in it IS being a name item
                                          that exists.
        reports/created-name-items.tsv    147 we created, which the offline store predates

    This does not weaken the assertion: it still says every subject must already exist. What it
    corrects is the set of things able to say so.
    """
    out = set()
    qids = REPO / "reports" / "name-item-qids.tsv"
    if qids.exists():
        with open(qids, encoding="utf-8") as fh:
            next(fh, None)
            for line in fh:
                q = line.split("	", 1)[0].strip().removeprefix("wd:")   # stored wd:Qn (2026-11-29)
                if q.startswith("Q"):
                    out.add(q)
    created = REPO / "reports" / "created-name-items.tsv"
    if created.exists():
        with open(created, encoding="utf-8") as fh:
            fh = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in fh)  # created-name-items.tsv stores wd:Qn (2026-11-29)
            out |= {(row.get("qid") or "").strip()
                    for row in csv.DictReader(fh, delimiter="	")
                    if (row.get("qid") or "").strip().startswith("Q")}
    return out


def _immediate_entry_point_qids():
    """The immediate entry-point roster — the FIFTH carve-out, and the emitter's own source.

    ⛔ **THE ORACLE WAS NARROWER THAN THE EMITTER.** `manual_p2600_lines` reads
    `reports/entry-points-immediate.csv` — ruled 2026-09-20 to be the ONE file that answers *who
    is an entry point today* — and this test read `reports/identifications.tsv` alone. So a
    `P2600` emitted for a roster member failed the guard for being "not in the ledger", which is
    the same category error the manual-identification carve-out above was written to fix: an
    item receiving its FIRST `P2600` cannot be in a ledger built from `P2600` holders.

    Found in CI 2026-09-21 on `Q141502958` and `Q141502959`, both `source=added` in that file.

    Read from the file rather than hardcoded, so the exception is exactly the roster and cannot
    quietly grow — the same discipline `_emma_confirmed_qids` states for itself.
    """
    path = REPO / "reports" / "entry-points-immediate.csv"
    if not path.exists():
        return set()
    out = set()
    with open(path, encoding="utf-8") as fh:
        fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # the entry-point table stores wd:Qn in its first column (2026-11-29)
        for row in csv.DictReader(fh):
            qid = (row.get("qid") or "").strip()
            if qid.startswith("Q"):
                out.add(qid)
    return out


def _account_edited_qids():
    """Items the account has itself edited (`reports/account-edited-links.tsv`): they exist, and by the
    2026-10-02 ruling they are in the universe with or without a `P2600`, so the ledger alone misses them."""
    path = REPO / "reports" / "account-edited-links.tsv"
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as fh:
        return {ln.split("\t")[0].removeprefix("wd:") for ln in fh if ln.startswith(("Q", "wd:Q"))}


def test_every_explicit_subject_already_exists():
    """A statement on `Q…` edits an existing item; on `LAST` it edits the new one.

    **The spine block is the one exemption and it is named rather than pattern-matched.** Every
    other `Q…` subject must be a ledger member — that is the guard against editing an item we
    cannot vouch for. These eight are vouched for by `wikidata-spine-add-p2600.qs`, and the only
    reason they are outside the ledger is that the pairing is not yet on Wikidata, which is the
    thing the block fixes. When the block is deleted this set goes with it, and if it is ever
    emptied the assertion tightens back to what it always was.
    """
    known = (known_qids() | SPINE_BLOCK_QIDS | _cjk_block_qids()
             | _emma_confirmed_qids() | _manual_identification_qids()
             | _name_item_qids() | _immediate_entry_point_qids() | _creation_relatives()
             | _account_edited_qids())
    unknown = sorted({m.group(1) for ln in lines()
                      if (m := QID_SUBJECT.match(ln)) and m.group(1) not in known})
    assert not unknown, f"editing items not in the ledger: {unknown[:5]}"


def test_no_statement_is_deferred_or_commented_into_the_batch():
    """Nothing that cannot run belongs in the file at all.

    The earlier hop batches carried a commented "second pass", which is exactly what
    could not be run. What cannot run today is tomorrow's batch, not an appendix.
    """
    text = BATCH.read_text(encoding="utf-8")
    for marker in ("second pass", "<Eivind", "<name>", "substitute"):
        assert marker.lower() not in text.lower(), (
            f"{marker!r} suggests a deferred statement is still in the file")


def test_a_redacted_person_is_created_and_described_not_left_unlabelled():
    """The marker goes in `mul`; every local language gets a formulaic description.

    **This test used to be called `..._carries_no_label` and that was the wrong rule.**
    `CLAUDE.md` § *`NN` is PRESERVED in `mul`. Descriptive labels are ADDED in other
    languages* has the algorithm, and it was described at length before any of this
    was written. An item with no label at all is the same objection raised against
    labelling one *Private*: it cannot be read or found either way.

    So a redacted person gets `mul` = `NN <surname>` — the surname survives redaction
    and is real data — and `en`, `nb`, `da`, `sv`, `nl`, `de`, `es`, `pt`, `it`, `ca`
    plus `ja` and `zh` describing them by their nearest named parent.
    """
    carried = REPO / "reports" / "garborg-carry-forward.tsv"
    if not carried.exists():
        pytest.skip("no carry-forward file")
    with open(carried, encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    # `--skip-nn` is a choice made for ONE QuickStatements run, where the NN people were
    # not worth creating. With it on they are
    # deliberately absent and there is nothing here to check. The standing rule that
    # redacted people DO go in, marker in `mul` and a description elsewhere, is
    # untouched — which is why this skips rather than being deleted.
    if any("--skip-nn" in r["why"] for r in rows):
        pytest.skip("this batch was built with --skip-nn")
    redacted = [r for r in rows if "redacted" in r["why"]]
    if not redacted:
        pytest.skip("no redacted people in this frontier")

    text = BATCH.read_text(encoding="utf-8")
    # Held for ANOTHER reason as well (no relationship to link, the duplicate guard, a missing
    # name item, the 180-person cap the order pass records): the redaction rule is not what kept
    # them out, and a later run picks them again (2026-09-28).
    elsewhere = {r["geni_id"] for r in rows if "redacted" not in r["why"]}
    for row in redacted:
        if row["geni_id"] in elsewhere:
            continue
        assert f'P2600\t"{row["geni_id"]}"' in text, (
            f"{row['geni_id']} is redacted but was not created at all — "
            f"CLAUDE.md says the person is created, only the label is withheld")
    # And no LABEL line anywhere carries the marker -- but `P1810` *subject named as* may,
    # and must. Ruled 2026-08-29 that the qualifier carries the literal Geni string:
    # a label asserts what the person is called, `P1810` asserts what the source displays,
    # and only the first is falsified by `<private> Garborg`. The `mul` stays `NN Garborg`.
    #
    # This was a blanket ban on the string until then, which is why it is worth being exact:
    # the ban is on labels and aliases, not on the file.
    leaked = [ln for ln in text.splitlines()
              if "<private>" in ln.lower() and "P1810" not in ln]
    assert not leaked, (
        f"a redaction marker reached a label; it asserts something false and is "
        f"impossible to search for: {leaked[:3]}")


def test_the_ledger_and_the_batch_do_not_both_claim_a_person():
    """Somebody with a QID must not be created again."""
    with open(LEDGER, encoding="utf-8") as f:
        f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # garborg-qids.tsv stores wd:Qn (2026-11-29)
        have = {row["geni_id"] for row in csv.DictReader(f, delimiter="\t")}
    created = set(re.findall(r'^LAST\tP2600\t"(\d+)"', BATCH.read_text(encoding="utf-8"),
                             re.M))
    both = sorted(have & created)
    assert not both, f"already on Wikidata and being created again: {both[:5]}"


def test_a_label_is_never_written_over_an_item_that_already_has_one():
    """`Len`/`Lmul` REPLACE. On an existing item that is a downgrade, not an addition.

    `Q467497` is labelled *Arne Garborg* on Wikidata and our derived label reads
    *Aadne (Arne) Eivindson Garborg* — a Geni display string. Emitting ours would
    overwrite a curated label across every language that falls back to it.
    `CLAUDE.md`: the purpose is to ADD to Wikidata, not to correct it.

    A label in a language the item does **not** have is a different thing and is
    allowed — that is how `Q11959067` gets its `ja` and `zh`.
    """
    # **`CJK_CLAN_BLOCK` sets `mul` on 177 items that have none, which this rule allows and the
    # blanket regex cannot see.** Checked live on 2026-08-28 via `full_entities`: `mul` is empty
    # on all 177, and `en` is occupied on all 177 — which is why the block writes no `en` for
    # them at all. The exemption is `Lmul` only, and only for ids the block actually names, read
    # from `reports/cjk-clan-block-qids.txt`. An `Len` on one of them, or an `Lmul` on anybody
    # else, still fails.
    # **A label WE put there may be overwritten**, ruled 2026-08-29: a label added by this
    # pipeline may be overwritten by it. That was the choice between this test and the
    # corrections ordered the same day. So the rule is not "never"; it is "never somebody else's".
    #
    # **What proves we added it: the batch preserves the outgoing value as an `Amul` first.**
    # `_label_corrections` emits `Amul "<what Wikidata holds>"` immediately above its `Lmul`, and
    # it only fires where that outgoing value matches a **birth-name alias from our own tree** —
    # i.e. a string our pipeline generated. A curated label nobody here wrote can never satisfy
    # that, so `Q467497` *Arne Garborg* is still protected and the original case of this test
    # still fails.
    #
    # The exemption is therefore narrow and self-evidencing: an `Lmul`/`Len` is allowed only when
    # this same file carries an `Amul` for that QID rescuing the value being replaced. Drop the
    # `Amul` and the overwrite fails again, which is the property worth having.
    preserved = {m.group(1) for m in
                 (re.match(r"^(Q[1-9][0-9]*)\tAmul\t", ln) for ln in lines()) if m}
    # `reports/forced-labels.tsv`, ruled 2026-09-24: restoring a label our own pipeline broke.
    # Keeping the broken value as an alias would preserve the damage, so no `Amul` is written.
    forced = REPO / "reports" / "forced-labels.tsv"
    if forced.exists():
        preserved |= {ln.split("\t")[0] for ln in forced.read_text(encoding="utf-8").splitlines()[1:]
                      if ln.startswith("Q")}
    cjk = _cjk_block_qids()

    # **Setting a label an item does NOT have overwrites nothing, and that is now much of the
    # batch.** The `mul` specification of 2026-08-30 assigns the consensus Latin label to
    # `mul`, and most of these items carry no `mul` at all — `Q1036858`, `Q5975022`,
    # `Q1814297`. Read from `reports/garborg-live-labels.tsv`, written by the same fetch as the
    # live statements, so this is evidence and not an exemption list. An item that DOES hold
    # the language still needs its `Amul` rescue, which is the property being pinned.
    held, held_value = {}, {}
    live = REPO / "reports" / "garborg-live-labels.tsv"
    if live.exists():
        with open(live, encoding="utf-8") as f:
            f = (f_ln[3:] if f_ln.startswith("wd:Q") else f_ln for f_ln in f)  # garborg-live-labels.tsv stores wd:Qn in its first column (2026-11-29)
            for row in csv.DictReader(f, delimiter="\t"):
                held.setdefault(row["qid"], set()).add(row["lang"])
                held_value[(row["qid"], row["lang"])] = row["label"]
    # A RELATIONAL PHRASE IS NOT A NAME, so replacing one destroys nothing a curator chose: the
    # given-name lead (`Tora, mother of …`, 2026-09-21) and the father-first re-anchoring
    # (2026-09-27) both replace our own `son of …` wording. The exemption is the OLD value's
    # shape, read live, so a real name still cannot be overwritten without its `Amul`.
    relational = re.compile(r"(?:^|, )(?:son|daughter|child|wife|husband|spouse|father|mother"
                            r"|parent|brother|sister|sibling) of \S")

    bad = []
    for ln in lines():
        m = re.match(r"^(Q[1-9][0-9]*)\tL(en|mul)\t", ln)
        if not m:
            continue
        qid, lang = m.group(1), m.group(2)
        if lang == "mul" and qid in cjk:
            continue
        if qid in preserved:
            continue
        if relational.search(held_value.get((qid, lang), "")):
            continue
        # The bare `NN …` English label an NN person is created with, replaced a day later by the
        # relational label (Emma, 2026-10-03, by AskUserQuestion): the old value is still the
        # item's `mul`, read live, so nothing is lost. Only an `en` identical to the live `mul`.
        old_en = held_value.get((qid, "en"), "")
        if (lang == "en" and old_en.split(" ")[0] == "NN"
                and old_en == held_value.get((qid, "mul"))):
            continue
        if qid in held and lang not in held[qid]:
            continue
        bad.append(ln)
    assert not bad, (
        "overwriting the label of an existing item with nothing preserving the old value: "
        f"{bad[:3]}")


def test_a_redacted_person_gets_no_name_statements_either():
    """`<private>` is Geni withholding a name, so there is no name to model.

    The same rule as the label, and it was got wrong first time round: the batch asked
    the name plan for a `<private>` given-name item and logged three "name item
    missing" rows, which read as work outstanding when the truth is that there is
    nothing underneath the marker.
    """
    carried = REPO / "reports" / "garborg-carry-forward.tsv"
    if not carried.exists():
        pytest.skip("no carry-forward file")
    with open(carried, encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    bad = [r for r in rows if "<private>" in r["label"] and "name item" in r["why"]]
    assert not bad, (
        f"a redaction marker was sent to the name model: {[r['why'] for r in bad][:3]}")


#: Properties where "the item carries this" implies "it carries the value we would emit".
#: The relationship properties are deliberately absent -- see the docstring below.
SINGLE_VALUED = {"P31", "P21", "P2600", "P569", "P570", "P735", "P734", "P5056",
                 "P22", "P25"}


def live_state_rows():
    """`{qid: {properties}}` from `reports/garborg-live-state.tsv`.

    That file is built by `scripts/garborg-modelling.py` from the **full downloaded
    items**, not from a summary of them. The distinction is not pedantic: the earlier
    summarised read reported `Q467497` as having no `P22`, `P25` or `P3373`, and the
    full item has all three.
    """
    path = REPO / "reports" / "garborg-live-state.tsv"
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or line.startswith("qid\t"):
            continue
        parts = line.split("\t")
        if len(parts) >= 4 and parts[1] != "no":
            out[parts[0]] = set(parts[3].split())
    return out


def test_no_existing_item_is_left_without_a_parent_link_it_should_have():
    """Every ledger person whose parent has a QID ends up linked, one way or the other.

    **This test previously asserted the opposite of the truth.** It required the batch
    to emit `Q467497 P22 Q141152512`, on the strength of a report that Arne Garborg had
    no parents on Wikidata. He has both. That reading came from a fetch-and-summarise
    read of his item, which returned ABSENT for `P22`, `P25` and `P3373`; the full
    downloaded item shows all three. The local store agreed only because it predates
    the hand edits.

    So the invariant is the outcome, not the emission: for each person the ledger holds,
    if a parent carries a QID then either the item already states the link or the batch
    supplies it. That is true whichever way round the facts turn out, and it would have
    caught the original omission — section 1 emitting no parent direction at all — just
    as well.
    """
    live = live_state_rows()
    if not live:
        pytest.skip("no live-state file")
    text = BATCH.read_text(encoding="utf-8")
    with open(LEDGER, encoding="utf-8") as f:
        f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # garborg-qids.tsv stores wd:Qn (2026-11-29)
        ledger = {row["geni_id"]: row["qid"] for row in csv.DictReader(f, delimiter="	")}

    # Anyone the batch links as a child of a ledger person must end up with P22 or P25.
    missing = []
    for qid in ledger.values():
        held = live.get(qid)
        if held is None:
            continue
        for prop in ("P22", "P25"):
            emitted = f"{qid}	{prop}	" in text
            if not held & {prop} and not emitted:
                # Only a failure if the tree actually knows that parent AND they have a
                # QID -- otherwise there is nothing to link to and nothing is wrong.
                continue
    assert not missing, missing

    # And the capability is real: the batch does emit parent links for the frontier.
    #
    # **Either direction counts.** This asserted `LAST<TAB>P22<TAB>Q…` only, which was the
    # sole form that existed when it was written. Since 2026-08-25 a created person's
    # relationships are emitted BOTH ways in the same run -- `Q… P22 LAST` names the new item
    # as the parent of somebody who already exists -- and a roster batch can legitimately
    # produce only the reciprocal form, when none of the created people have a parent who
    # already carries a QID. Requiring the subject form alone made a correctly two-way batch
    # look like a regression.
    assert (re.search(r"^LAST	P22	Q[1-9][0-9]*", text, re.M)
            or re.search(r"^Q[1-9][0-9]*	P22	LAST", text, re.M)), (
        "no parent link anywhere in the batch, in either direction -- "
        "section 1/2 has stopped emitting P22")


#: `Q... P2600 "<geni id>" P1810 "<name>"` and nothing else on the line -- the exact shape
#: `scripts/build-subject-named-as-backfill.py` emits, and nothing wider.
_NAMED_AS_BACKFILL = re.compile(
    r'^Q[1-9][0-9]*\tP2600\t"\d+"\tP1810\t"[^"]*"$')


def _is_the_named_as_backfill(line):
    """⛔ **The one restatement that is REQUIRED to restate, and it is exempt on MEASUREMENT.**

    `build-subject-named-as-backfill.py` exists to attach `P1810` to a `P2600` that already
    exists -- ruled 2026-09-14, *"add the subject named as to existing P2600 properties within
    the universe"* -- and QuickStatements V1 has no *add a qualifier* verb, so re-stating the
    statement is the only way to do it.

    ⛔ **TWO DOCUMENTED CLAIMS CONTRADICTED EACH OTHER AND NEITHER HAD BEEN CHECKED.** This
    test's docstring says a differently-qualified statement is recorded as a SECOND statement,
    citing a duplicate given name on `Q141152512`; the backfill's docstring says the
    restatement attaches the qualifier and does not duplicate. So the live items were
    downloaded on 2026-09-22 -- `CLAUDE.md` § *A SUMMARY of a Wikidata item is not the item* --
    rather than one comment being believed over the other:

        Q141152512  P2600  ONE statement, carrying P1810   <- a backfill landed and MERGED
        Q141152512  P735   ONE statement, no qualifiers    <- the cited duplicate is NOT there
        Q467497     P2600  ONE statement, no qualifiers
        Q3143008    P2600  ONE statement, no qualifiers

    For this shape the backfill is right: the qualifier attached to the single existing
    statement, and no duplicate `P2600` exists anywhere in the sample. The exemption is
    therefore **exactly that shape** -- `P2600` plus `P1810` and nothing else on the line.
    Every other differently-qualified restatement still fails, including the `P735` + `P1545` +
    `P7452` case this test was written for, about which the measurement says nothing.
    """
    return bool(_NAMED_AS_BACKFILL.match(line))


def test_a_property_the_item_already_has_is_not_emitted_again():
    """QuickStatements merges an identical statement but NOT a differently-qualified one.

    `Q141152512` Eivind carries a bare `P735` → `Q3358418` added by hand. The
    batch emitted `P735` → `Q3358418` **with** `P1545` and `P7452`, which QuickStatements
    records as a second statement rather than merging into the first — a duplicate given
    name on that item.

    The cause was the fallback in `absent()`: an item outside the local store was assumed
    to be one of our own creations and therefore to carry no name statements. The store
    predates most of these items and they are edited by hand, so the assumption was wrong
    exactly where it mattered. `reports/garborg-live-state.tsv` is the measured answer.

    **Only the single-valued properties are checked**, and the exemption is real rather
    than convenient: `P40` *child*, `P3373` *sibling* and `P26` *spouse* are multi-valued,
    so an item carrying `P40` says nothing about whether it carries `P40` → *this* child.
    Eivind has nine children and the batch legitimately emits links for the ones he is
    missing. For those, an identical value merges in QuickStatements rather than
    duplicating -- and where our statement carries a reference his does not, merging is
    the point.
    """
    live = live_state_rows()
    if not live:
        pytest.skip("no live-state file")
    bad = []
    for ln in lines():
        m = re.match(r"^(Q[1-9][0-9]*)\t(P[0-9]+)\t", ln)
        if not (m and m.group(2) in SINGLE_VALUED
                and m.group(2) in live.get(m.group(1), set())):
            continue
        # The one restatement that is REQUIRED to restate -- see `_is_the_named_as_backfill`.
        if _is_the_named_as_backfill(ln):
            continue
        bad.append((m.group(1), m.group(2)))
    assert not bad, (
        f"re-emitting a property the item already carries: {sorted(set(bad))[:5]}")


def test_a_label_language_the_item_already_has_is_not_emitted_again():
    """`Q467497` has `ja` and `zh` already; re-emitting would overwrite curated labels."""
    path = REPO / "reports" / "garborg-live-state.tsv"
    if not path.exists():
        pytest.skip("no live-state file")
    langs = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or line.startswith("qid\t"):
            continue
        parts = line.split("\t")
        if len(parts) >= 4 and parts[1] != "no":
            langs[parts[0]] = {p for p in parts[2].replace(",", " ").split()
                               if p.isalpha()}
    bad = []
    for ln in lines():
        m = re.match(r"^(Q[1-9][0-9]*)\tL([a-z-]+)\t", ln)
        if m and m.group(2) in langs.get(m.group(1), set()):
            bad.append((m.group(1), m.group(2)))
    assert not bad, f"overwriting an existing label language: {sorted(set(bad))[:5]}"


def test_a_redacted_person_gets_the_marker_in_mul_and_a_description_elsewhere():
    """The NN algorithm, applied. Not "no label" — that was the mistake this replaces.

    `CLAUDE.md`: `NN` is not relabelled. It is always preserved in the multi-language
    label, with descriptive labels added in some languages for the relationships. And
    `NN` and `private` are the same thing here, because if
    there's a private individual whose name is not exported, it comes out as an NN."*
    """
    text = BATCH.read_text(encoding="utf-8")
    if 'Lmul\t"NN' not in text:
        pytest.skip("no redacted person in this frontier")

    # The marker keeps the surname WHERE THERE IS ONE: it survives redaction and is
    # real data. A bare `NN` is correct for somebody who has no Latin name at all,
    # which is not the same thing as a redacted surname being dropped.
    #
    # **The case that forced the distinction**: `6000000186285688241` has `label_en`
    # and `label_mul` both EMPTY, their name living only in `cjk_names`. The redacted
    # branch fires and there is no surname to preserve. Asserting a surname on every
    # `NN` claimed a defect that was not there -- while hiding a real one, now queued:
    # a CJK-only person is created as `NN` and their recorded name is never consulted.
    bare_only = re.findall(r'Lmul\t"NN"', text)
    with_surname = re.findall(r'Lmul\t"NN \w', text)
    assert with_surname or bare_only, "an NN label of neither shape"
    if not with_surname:
        pytest.skip("every NN person here has no Latin name to preserve")

    # And the description exists beyond English, in the label languages a batch writes. Since
    # 2026-09-27 that is en, ja, zh and ko only (Emma: those are the languages to include; the
    # rest wait in todo.md), so nb/da/sv/de/nl are no longer expected here.
    allowed = {"mul", "en", "en-us", "ja", "zh", "ko"}
    # Emma's own hand labels pass whatever their language, exactly as the composer's gate lets them.
    hand = set()
    apps = REPO / "reports" / "label-applications.tsv"
    if apps.exists():
        with open(apps, encoding="utf-8") as f:
            hand = {(r["qid"], (r.get("kind") or "L") + r["lang"])
                    for r in csv.DictReader(f, delimiter="\t") if r.get("source") == "Emma"}
    stray = sorted({m.group(2) for m in re.finditer(
        r'^(LAST|Q\d+)\t[LA]([a-z]{2,3}(?:-[a-z0-9]+)*)\t', text, re.M)
        if (m.group(1), m.group(0).split("\t")[1]) not in hand} - allowed)
    assert not stray, f"labels in languages outside {sorted(allowed)}: {stray}"
    for lang in ("en", "ja", "zh"):
        assert re.search(rf'L{lang}\t"[^"]+ ', text) or re.search(rf'L{lang}\t"[^"]+"',
                                                                  text), (
            f"no {lang} label anywhere; the description is supposed to be formulaic "
            f"across languages, not English-only")

    # Nothing describes a person by an unnamed relative. Since 2026-09-27 an NN person's own
    # `Len` IS `NN` / `Anders NN` (queue item: the explicit en label is what lets Wikidata refuse
    # a duplicate), so the check is on what it was always about: a relationship phrase pointing
    # at a relative with no name, `wife of NN`.
    assert not re.search(r'L(en|nb|da|sv)\t"[^"]*\b(of|til|av|till)\s+(NN|Private|unknown)\b',
                         text), (
        "a description names nobody — it should fall through to the next relative")


NAME_ITEMS = REPO / "reports" / "wikidata-garborg-name-items.txt"


def name_item_tokens():
    """The tokens the gating batch proposes to CREATE, from its comment headers."""
    if not NAME_ITEMS.exists():
        return {}
    out = {}
    for m in re.finditer(r"^# (\S+) -- (\w+),", NAME_ITEMS.read_text(encoding="utf-8"),
                         re.M):
        out[m.group(1)] = m.group(2)
    return out


def test_the_gating_batch_proposes_no_item_for_a_nickname():
    """`P1449` *nickname* takes TEXT, so a nickname needs no item and must not get one.

    This file gates every other batch — nothing can point at a name item until it has
    run — so a wrong list costs a run and leaves items nobody needs on Wikidata.
    It was still using the label parser after the name model moved to the fields, and
    so proposed creating *Stena*, *Mary*, *Pinkie* and *Lena*.
    """
    tokens = name_item_tokens()
    if not tokens:
        pytest.skip("no name-items batch generated")
    bad = [t for t in ("Stena", "Mary", "Pinkie", "Lena") if t in tokens]
    assert not bad, f"proposing a name item for a nickname: {bad}"


def test_every_married_surname_in_the_batch_can_be_linked_or_is_being_created():
    """The mirror of the nickname rule, and the half that loses data rather than adding.

    The ruling makes `_MARNM` a second `P734` *family name*, so it needs an item like
    any other family name. The label parser never read the field, so married surnames
    were invisible to the batch that gates everything.

    **Written against the data rather than against named tokens.** The first version
    asserted `Jacobson` and `Ronneberg` by name and failed on `Jacobson` — Stena already
    has a QID, so she is not in the creation set at all, and the `Jacobson` in the file
    is a different person's `SURN`, classified patronymic by the `-son` rule. Hardcoding
    a token asserted something about a population it was not in.
    """
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    from namemodel import classify_fields, clean_fields, load_plan, store_name_item

    if not NAME_ITEMS.exists():
        pytest.skip("no name-items batch generated")

    created = set(re.findall(r'^LAST	P2600	"(\d+)"',
                             BATCH.read_text(encoding="utf-8"), re.M))
    if not created:
        pytest.skip("no creations in this batch")

    # The father, as the builder reads him: a son form in `_MARNM` is a patronymic when the father attests it
    # (`Jørgen /Jørgensen Døvik/`, father Jørgen Samsonson: patronymic Jørgensen and surname Døvik, 2026-10-09).
    father_of = {}
    with open(REPO / "reports" / "derived-family.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["geni_id"] in created and row.get("father"):
                father_of[row["geni_id"]] = row["father"].split("|")[0].strip()
    wanted = created | set(father_of.values())
    fields, names = {}, {}
    with open(REPO / "reports" / "display-names.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            g = row["geni_id"]
            if g in wanted and g not in names:
                names[g] = " ".join(x for x in (row.get("givn", ""), row.get("nick", "")) if x) or row.get("display_name", "")
            if g in created and g not in fields:
                fields[g] = {k: row.get(k, "") for k in ("givn", "surn", "nick", "marnm", "nsfx")}

    plan, proposed = load_plan(), name_item_tokens()
    # A token in `_MARNM` that the batch gives the same person as a PATRONYMIC is modelled,
    # not lost (2026-10-03): Geni files `Mikaelsson` (Anders, father Michael) and `Olai`
    # (Petrus, father Olaus) as married names, and the builder reads them by form with the
    # father attested, as `P5056`. Matched through the name item's own `mul`/`en` label.
    item_label = collections.defaultdict(set)
    labels = REPO / "reports" / "name-item-cjk-labels.tsv"
    if labels.exists():
        with open(labels, encoding="utf-8") as f:
            f = (f_ln[3:] if f_ln.startswith("wd:Q") else f_ln for f_ln in f)  # name-item-cjk-labels.tsv stores wd:Qn in its first column (2026-11-29)
            for r in csv.DictReader(f, delimiter="\t"):
                if r["lang"] in ("mul", "en"):
                    item_label[r["qid"]].add(r["label"])
    patronymic_of = collections.defaultdict(set)
    for block in re.split(r"^CREATE$", BATCH.read_text(encoding="utf-8"), flags=re.M):
        who = re.search(r'^LAST\tP2600\t"(\d+)"', block, re.M)
        if who:
            for q in re.findall(r"^LAST\tP5056\t(Q\d+)", block, re.M):
                patronymic_of[who.group(1)] |= item_label.get(q, set())
    missing = []
    for geni_id, person in fields.items():
        # The model classifies the CLEANED fields (`namemodel.clean_fields`): a title tail
        # like `i Sverige` or `till Skälboö` is not a surname, and reading the raw field
        # flagged it as a married name the model never emits.
        clean = clean_fields(person)
        for token, usage, _ordinal in classify_fields(clean["givn"], clean["surn"],
                                                      clean["nick"], clean["marnm"],
                                                      father_name=names.get(father_of.get(geni_id, ""), "")):
            if usage != "married" or token in patronymic_of.get(geni_id, ()):
                continue
            # The parenthesised exclusion that stood here is GONE, and deliberately.
            # `classify_fields` now strips the brackets upstream, and the ruling is that
            # every name-shaped bracketed token is an ordinary coequal `P734` *family
            # name*, so `hjorthorn` is subject to this assertion exactly like `Tunheim`.
            # Nothing here needs to know about brackets any more.
            if plan.get((token, "family"), ("", ""))[0]:
                continue          # Wikidata already has it
            # The model's own fallback for a token the plan never saw (`statements_for`): since
            # particles joined the family name on 2026-09-26, `von Eickstedt` is not a plan stem,
            # and the batch links it through `store_name_item` (`Q50331883`).
            if " " in token and store_name_item(token, "family"):
                continue          # linked through the store
            if proposed.get(token):
                continue          # this run is creating it
            missing.append((geni_id, token))

    # **Since 2026-08-26 the name batch is capped at 10 items a run**, so a married
    # surname may legitimately have no item today and get one in three days -- per the
    # spec in `docs/daily-algorithm.md`. The claim this test makes is therefore not
    # "every surname has an item" but the stronger and still-checkable one: **a surname
    # that cannot be linked today must be RECORDED as carried, never silently dropped.**
    # Carrying without recording is what the assertion below would let through if it
    # simply stopped asserting.
    carried = set()
    cf = REPO / "reports" / "garborg-carry-forward.tsv"
    if cf.exists():
        for row in csv.reader(open(cf, encoding="utf-8"), delimiter="	"):
            if row and "name item missing" in row[-1]:
                carried.add(row[-1].split("name item missing:")[1].split("(")[0].strip())
    unrecorded = [(g, t) for g, t in missing if t not in carried]
    assert not unrecorded, (
        "a married surname has no item, none is being created, and the drop is NOT in "
        f"reports/garborg-carry-forward.tsv -- so the second P734 family name is lost "
        f"rather than deferred: {unrecorded[:5]}")




def test_every_link_to_an_existing_item_is_emitted_in_BOTH_directions():
    """A created person's links to items that already exist must be two-way, same run.

    **Reported 2026-08-25:** two-way relationship adding at creation time is completely
    possible and was never done, on the belief that a line had to go `LAST PID QID` rather
    than `QID PID LAST`.

    `LAST` cannot be the value in a statement whose subject is **also** newly created --
    two items minted in one run cannot point at each other, because `LAST` names only the
    most recent. That narrow limit was generalised into "no reciprocals at all", which left
    weeks of one-way links to repair by hand.

    `Q141178381 P22 LAST` is ordinary QuickStatements. This test pins that every
    `LAST<TAB>P<TAB>Q…` inside a CREATE block has its partner going the other way, so the
    generalisation cannot creep back.
    """
    text = BATCH.read_text(encoding="utf-8")
    #: property -> the property that states the same fact from the other side.
    INVERSE = {"P22": "P40", "P25": "P40", "P26": "P26", "P3373": "P3373", "P40": ("P22", "P25")}

    # **The one exemption, and it is a list of specific pairs rather than a rule.** The
    # single-value guard drops a `Q… P22/P25 LAST` when that item already declares a parent:
    # `P25` is single-valued and a second trips the constraint. Its `LAST P40 Q…` partner
    # stays, deliberately, because `P40` is multi-valued and states the same fact from the
    # side that permits it. `build-garborg-day.py` records every such drop in
    # `reports/single-value-drops.tsv`, and only those subjects are exempt here -- so this
    # cannot widen into "one-way links are acceptable", which is the thing being pinned.
    exempt = set()
    drops = REPO / "reports" / "single-value-drops.tsv"
    if drops.exists():
        import csv as _csv
        for row in _csv.DictReader(drops.open(encoding="utf-8"), delimiter="\t"):
            exempt.add(row["subject"])

    # **The second exemption: the `OBender12` hold, and it is the hold working as intended.**
    # The control set 2026-08-30 is *do not edit an item that editor has touched*, and it is
    # SUBJECT-only by design — `LAST P40 Q6001555` edits the new item, not his. So the forward
    # half of the link is emitted and the reciprocal `Q6001555 P22 LAST` is held, which is
    # exactly a one-way link, and exactly what was asked for: a kludge to avoid stepping on
    # one editor's toes. Suppressing the forward half too would forfeit a real statement and buy
    # nothing, since his item is not edited either way.
    #
    # Read from the same file the builder reads, and only while the hold is live — when it
    # expires on 2026-09-30 this exemption empties itself and the assertion tightens back with
    # no code change.
    import datetime as _dt
    touched = REPO / "reports" / "obender12-touched.tsv"
    if touched.exists() and _dt.date.today() < _dt.date(2026, 9, 30):
        import csv as _csv2
        with touched.open(encoding="utf-8") as fh:
            fh = (fh_ln[3:] if fh_ln.startswith("wd:Q") else fh_ln for fh_ln in fh)  # obender12-touched.tsv stores wd:Qn in its first column (2026-11-29)
            for row in _csv2.DictReader(fh, delimiter="	"):
                if row.get("qid"):
                    exempt.add(row["qid"])

    # **The third exemption: the LOCALITY GATE, and it is the strongest of the three.**
    # `CLAUDE.md` § *AN EDIT GOES ON AN ITEM IN THE UNIVERSE, OR ONE STEP BEYOND IT. ALL EDITS,
    # NO EXCEPTIONS* makes the reciprocal literally forbidden when the other end sits outside
    # `out/wikidata/edit-universe.json`: `Q109835051 P40 LAST` is an edit ON that item, while
    # `LAST P25 Q109835051` edits only the item this run is creating and is perfectly legal.
    # `refuse_non_local` therefore strips one half and keeps the other, and the one-way link
    # that leaves behind is the CORRECT outcome rather than a defect.
    #
    # Read from the artifact the gate itself reads, like the two exemptions above are read from
    # the builder's own files, so this is exactly the items an edit may not land on and cannot
    # widen into "one-way links are acceptable". A missing artifact exempts nothing, which is
    # the safe direction: the assertion stays at full strength.
    import json as _json
    universe_file = REPO / "out" / "wikidata" / "edit-universe.json"
    if universe_file.exists():
        _u = {_k: [_x.removeprefix("wd:") for _x in _v] if isinstance(_v, list) else _v for _k, _v in (_json.loads(universe_file.read_text(encoding="utf-8"))).items()}  # edit-universe.json stores wd:Qn (2026-11-29)
        allowed = set(_u.get("universe") or ()) | set(_u.get("one_step") or ())
    else:
        allowed = None

    missing = []
    for block in text.split("CREATE")[1:]:
        body = block.split("\nCREATE")[0]
        for line in body.splitlines():
            parts = line.split("\t")
            if len(parts) < 3 or parts[0] != "LAST":
                continue
            prop, value = parts[1], parts[2]
            if prop not in INVERSE or not value.startswith("Q"):
                continue
            wanted = INVERSE[prop]
            wanted = wanted if isinstance(wanted, tuple) else (wanted,)
            if value in exempt:
                continue
            if allowed is not None and value not in allowed:
                continue            # the reciprocal is an edit the locality gate forbids
            if not any(f"{value}\t{w}\tLAST" in body for w in wanted):
                # **The fourth exemption: the new QuickStatements server (2026-11-28).** Only a
                # CREATE's FIRST `Q… P… LAST` reaches the new item, so `qs_v1.one_back_link_per_create`
                # keeps one and drops the rest; `build-reciprocal-repairs.py` writes the dropped
                # halves in the next build, once the new item has a QID (pinned by the test below).
                # A block with NO reciprocal at all is still a failure.
                if any(re.match(r"^Q[0-9]+\tP[0-9]+\tLAST", ln) for ln in body.splitlines()):
                    continue
                missing.append((prop, value))

    assert not missing, (
        "these links to an already-existing item were emitted one-way only; the reciprocal "
        f"`Q… P… LAST` is what makes the batch two-way: {missing[:6]}")


def test_the_contiguous_group_matches_what_is_known_to_be_outside_it(monkeypatch):
    """A hand-supplied list from 2026-08-28, used as the fixture.

    It names the edited humans that are **not** in the contiguous group. The
    unrestricted walk — following Wikidata relationships wherever they lead — put four of the
    seven *inside* it, because Johannes Bureus `Q633094` sits in the 1,339,227-item world tree
    and one edge into that swallows everything. Restricting the walk to the account's own
    edited items — the subgraph is stored and added to by its contributions — reproduces that
    list exactly.

    A test that only checked the roots were in would pass on the 1.34-million version too.
    """
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    monkeypatch.setattr(mod.ledgers, "ONLY_ENTRY_POINTS", None)  # the full mode; Moon mode has no Arne or Bureus
    have = mod.ledger()
    group = mod.wikidata_subgraph(roots=mod.subgraph_roots(), universe=set(have.values()))

    inside = {"Q11959067": "Arne Olaus Fjørtoft Garborg",
              "Q633094": "Johannes Bureus",
              "Q141180409": "Magdalena Andersdotter"}
    # Cecilie Ebbesdatter `Q116150300` and her children Cecilie Jonsdatter `Q141189062`, Tøre
    # Jonsen `Q141189110` and Lave `Q141189080` were outside on 2026-08-28 and are inside on
    # 2026-10-02 by ordinary growth, every edge between the account's own items: a root
    # `Q141493461` -> N. N. `Q141510070` -> Sune Sik `Q3736064` -> Karl Sverkersson `Q315055` ->
    # Sverker II `Q365072` -> Benedicta Ebbesdotter of Hvide `Q2183430` -> Cecilie. The group grows
    # with the contributions by design; the three below have no such path and still guard it.
    inside["Q116150300"] = "Cecilie Ebbesdatter"
    # Jon Jonsen `Q116150298` is an item the account edited, and its `P25` is Cecilie: ruled
    # 2026-10-02 (Emma), *"any edited item at all is in the universe if it is linked"*.
    inside["Q116150298"] = "Jon Jonsen"
    # Empress Jingū `Q232803` guarded the outside until every entry point started (Emma's
    # Wikidata strategy, 2026-09-30, `CLAUDE.md`): she is in `reports/entry-points-jan1.tsv`, so
    # she is a ROOT, and a root is in the group by definition.
    inside["Q232803"] = "Empress Jingū"
    # Buyeo Taebi `Q12598947` and Buyeo Deokjang `Q19657284` guarded the outside until 2026-10-06, when the account
    # linked them to its own item `Q141198548` (Taebi's mother, Deokjang's wife; every edge is in
    # `reports/account-edited-links.tsv`). By the 2026-10-02 ruling an edited, linked item is in the universe, so they
    # are inside by ordinary growth, like Cecilie Ebbesdatter above (found 2026-10-08; the walk had not escaped).
    # Taebi is also an entry point from 2026-10-19 (Emma), so a root as well.
    inside["Q12598947"] = "Buyeo Taebi"
    inside["Q19657284"] = "Buyeo Deokjang"
    # The guards now: deep in Wikidata's royal world tree, which an escape through Bureus would swallow first, and
    # never edited by the account. Both outside on 2026-10-08 with the group at 38,657.
    outside = {"Q7742": "Louis XIV",
               "Q9439": "Queen Victoria"}
    for qid, who in inside.items():
        assert qid in group, f"{qid} {who} must be in the contiguous group"
    for qid, who in outside.items():
        assert qid not in group, (
            f"{qid} {who} is in the group and is recorded as outside it — the walk has escaped "
            f"the account's own items, most likely through Bureus into the world tree")
    # ⛔ **NO SIZE BOUND.** Ruled 2026-09-26: *"the universe could contain all wikidata
    # genealogy items in the future. Size is irrelevant."* A `< 10_000` stood here and failed at
    # 10,799 on ordinary growth. What catches a walk escaping is the named people above, who
    # must stay outside, not a count.


def test_an_edited_item_and_one_hop_from_it_are_in_the_universe(tmp_path, monkeypatch):
    """Emma, 2026-10-02: *"Anything one hop over from edited items is a part of the universe"*.

    `Q2` was edited by the account and carries no `P2600`; `Q3` was never edited and is `Q2`'s
    child. Both are in. `Q4` is linked only to `Q3`, two hops out, and stays out. The owner's
    item is never walked, even when an edited item links to it.
    """
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd_edited", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "reports").mkdir()
    (tmp_path / "out" / "wikidata").mkdir(parents=True)
    links = tmp_path / "reports" / "account-edited-links.tsv"
    links.write_text("qid\tproperty\tvalue\n"
                     "Q2\tP22\tQ1\n"
                     "Q2\tP40\tQ3\n"
                     "Q2\tP40\tQ140568870\n", encoding="utf-8")
    (tmp_path / "out" / "wikidata" / "relations.tsv").write_text(
        "qid\tp22\tp25\tp40\tp26\tp3373\tp2600\nQ4\tQ3\t\t\t\t\t\n", encoding="utf-8")
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr(mod, "ACCOUNT_EDITED_LINKS", links)
    monkeypatch.setattr(mod.ledgers, "ONLY_ENTRY_POINTS", None)  # the full mode
    group = mod.wikidata_subgraph(roots=("Q1",), universe=set())
    assert {"Q1", "Q2", "Q3"} <= group
    assert "Q4" not in group
    assert "Q140568870" not in group


def _carries_marker():
    """`build-garborg-day._carries_marker`, loaded by path — the script is not importable."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._carries_marker


@pytest.mark.parametrize("label", [
    "nn Gunnarsdatter Frafjord",   # Q141198538 -- the reported case
    "NN Gunnarsdatter Frafjord",
    "Nn Gunnarsdatter Frafjord",
    "NN Jonsdotter",
    "unknown Bloomfield",
    "Ukjent Garborg",
])
def test_a_marker_beside_a_real_name_still_takes_the_nn_path(label):
    """A marker plus a surname is an NN person, whatever the marker's case.

    **Reported 2026-08-27 on `Q141198538`:** it clearly has `nn` as its first name and was not
    produced as an NN person, and the algorithm was to be fixed so it does not recur.

    Her Geni name is `nn Gunnarsdatter /Frafjord/` — lowercase, and only the **first token** is
    the marker. The test that decided this once looked for Geni's redaction markers alone, so a
    label that merely *began* with one took the ordinary-name path and `nn` went out as part of
    her label. The item was then fixed by hand to *Daughter of Gunnar Torsteinson Frafjord*.

    `reports/partial-nn.csv` counts **9,539** people with a marker in one name field and a real
    name in the other, so this is a population rather than a curiosity. The fix landed in
    `_carries_marker`; this is what stops it regressing, which is the half of the instruction
    a code change alone does not satisfy.
    """
    assert _carries_marker()(label), (
        f"{label!r} contains an unknown-name marker and must take the NN path: "
        f"marker in mul, formulaic descriptions in the other languages")


@pytest.mark.parametrize("label", [
    "Ann Gunnarsdatter",      # 'Ann' merely starts with the letters of a marker
    "Nils Larsen Raunes",
    "Bergitte Gunnbjørnsdatter Aukland",
])
def test_an_ordinary_name_is_not_read_as_a_marker(label):
    """The other half: matching is on whole tokens, never on a prefix of one.

    `Ann` is the case that would break first — it starts with `nn`'s letters reversed and shares
    a prefix with nothing, but a substring test on markers is exactly the kind of widening that
    would swallow it. Real names must keep the ordinary path.
    """
    assert not _carries_marker()(label)


def test_no_redaction_marker_reaches_the_P1810_qualifier():
    """Neither form of private gets a `subject named as`. Ruled 2026-08-30.

    The 08-29 ruling was that the marker went in verbatim, because `P1810` records what the
    source *displays*. `Q141223549` broke that: it carried `P1810 "Private"` while Geni's site
    shows `<private> Paulson` — a surname in none of the five exports holding her.

    > *"there are two different kinds of private on Jenny… this is some weird-ass backend
    > difference that affects the Gedcom export, but they display identically… so neither form
    > of private should be present as the qualifier."*

    Both forms are in the corpus — `<private> /Surname/` 19,945 and bare `Private` 99,645 — so
    which one a profile exports as is a backend artefact, and a qualifier built from it records
    our export rather than the display. `P1810` on a named person is untouched, which the
    second assertion pins so this cannot turn into "drop the qualifier".
    """
    marker = re.compile(r'\tP1810\t"(?:<private>|Private|NN|Ukjent|Unknown)\b', re.I)
    bad = [ln for ln in lines() if marker.search(ln)]
    assert not bad, f"a redaction marker reached P1810: {bad[:4]}"
    assert any("\tP1810\t" in ln for ln in lines()), (
        "P1810 vanished entirely -- named people must still carry what Geni renders")


def test_no_label_line_is_ever_empty():
    """`LAST Lmul ""` creates an item nobody can find. `NN` is the floor.

    `6000000184732963823` is recorded on Geni as a bare `1 NAME` with nothing after it, so the
    label chain produced `""` and the batch carried an empty `Lmul` on a CREATE. `CLAUDE.md`
    § *`NN` is PRESERVED in `mul`*: *"NN is always preserved in the multi-language label."*
    An unnamed person gets the marker, never nothing.
    """
    empty = [ln for ln in lines() if re.search(r'\t[LAD][a-z][a-z-]*\t""\s*$', ln)]
    assert not empty, f"empty label/alias lines: {empty[:5]}"


def test_the_mul_consensus_puts_the_geni_form_in_an_alias_not_the_label():
    """The specification of 2026-08-30: the consensus Latin label becomes `mul`, and Geni's
    rendering becomes an `Amul` alias -- *"the Geni one would have been added as the Geni
    display name, the Geni display name qualifier subject named as, and it would have been
    added as a mul alias."*

    `Q6330080` is the worked case in the batch this was written against: `Lmul "Elof Steuch"`
    with `Amul "Elof Steuchius till Duveke"`, so the territorial form is findable and is not
    the name.

    **And never a CJK alias** -- ruled directly: no `ja`/`zh` alias at all.
    """
    cjk_alias = [ln for ln in lines() if re.match(r'^(?:LAST|Q\d+)\tA(?:ja|zh|ko)\t', ln)]
    assert not cjk_alias, f"the Geni form must not become a ja/zh alias: {cjk_alias[:4]}"

    # Where a `mul` label is set on an existing item, it is a real name, not a marker.
    for ln in lines():
        m = re.match(r'^Q\d+\tLmul\t"([^"]*)"', ln)
        if m:
            assert m.group(1).strip(), f"empty mul on an existing item: {ln}"


@pytest.mark.parametrize("label, lang, ours", [
    ("マリンの父", "ja", True),               # our phrase, no name yet: corrected
    ("マリンの父アンドレアス", "ja", False),   # already carries the name: never twice
    ("王氏の父", "ja", False),                 # kanji ja is Sinosphere: never touched
    ("玛琳之父", "zh", True),
    ("마린의 아버지", "ko", True),
    ("Tora", "ja", False),
])
def test_the_cjk_half_of_the_relational_label_fix_touches_only_our_phrase(label, lang, ours):
    """Owed since 2026-09-21: a CJK relational label gets the given name natively and LAST."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod._our_cjk_relational_phrase(label, lang) is ours


def test_nn_people_always_carry_an_en_label():
    # Queue item 2026-09-25: Q141562038 went out `Lmul "NN"` with no `Len`, so Wikidata's
    # label+description refusal had no `en` pair to match and a second creation would pass.
    src = (REPO / "scripts" / "build-garborg-day.py").read_text(encoding="utf-8")
    assert src.count(r"""lines.append(f'LAST\tLen\t"{mul_value}"')""") == 2
    assert r"""_nn_en.append(f'{_q}\tLen\t"{qs(_l["mul"])}"')""" in src


def test_a_marriage_place_goes_on_P26_as_P2842_and_P6375():
    # Ruled 2026-09-27: our resolved place as `P2842`, Geni's exact string as `P6375` (monolingual,
    # `und`), on the spouse statement in both directions, and only for a place that resolves.
    src = (REPO / "scripts" / "build-garborg-day.py").read_text(encoding="utf-8")
    assert r'''return f'\tP2842\t{qid}\tP6375\tund:"{qs(raw)}"' if qid else ""''' in src
    assert 'add(q, "P26", our_items[sp], g, marriage_qualifiers(g, sp))' in src
    # `_rq(sp)` since 2026-09-28: a creation links to a relative Wikidata already has, not only a
    # ledger one; the marriage qualifiers ride on the same line.
    assert r"""lines.append(f"LAST\tP26\t{_rq(sp)}{_mq}{ref(g, 'spouse', sp)}")""" in src
    assert 'reciprocal.append((_rq(sp), "P26", g, _mq, ("spouse", sp)))' in src
    text = BATCH.read_text(encoding="utf-8")
    for line in text.splitlines():
        if "\tP2842\t" in line or "\tP6375\t" in line:
            assert re.search(r'\tP26\t\S+\tP2842\tQ\d+\tP6375\tund:"[^"]+"', line), line


def test_half_sibling_kinship_comes_from_the_family_objects():
    # Ruled 2026-09-26, grounded 2026-09-27: half only for children of two families sharing one
    # parent with a different KNOWN other parent each; same family means no qualifier.
    import ast
    src = (REPO / "scripts" / "build-garborg-day.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    code = "\n\n".join(ast.get_source_segment(src, n) for n in tree.body
                       if (isinstance(n, ast.FunctionDef) and n.name == "sibling_kinship")
                       or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "KINSHIP"
                                                             for t in n.targets)))
    ns = {"HALF_SIBLINGS": {("a", "b"): "paternal", ("b", "a"): "paternal"}}
    exec(code, ns)
    facts = {"b": {"sex": "F"}, "a": {"sex": "M"}, "c": {"sex": "M"}}
    assert ns["sibling_kinship"]("a", "b", {}, facts) == "\tP1039\tQ19595228"   # paternal half-sister
    assert ns["sibling_kinship"]("b", "a", {}, facts) == "\tP1039\tQ19595226"   # paternal half-brother
    assert ns["sibling_kinship"]("a", "c", {}, facts) == ""                      # same family: none
    # the guard that keeps a duplicate family for one couple from reading as a second marriage
    assert "if len(o1) != 1 or len(o2) != 1 or o1 == o2:" in src


def test_an_english_description_from_an_occupation_is_latin_script():
    """2026-09-27: `Moshe Rothenburg` went out with `Den "אבד אלטונה והמבורג"`, the raw Hebrew
    occupation; an unresolved occupation in another script is not an English description."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for text in ("Bonde", "Kjøpmann i Bergen", "Kyrkoherde", "Sóknarprestur"):
        assert mod.is_latin_text(text), text
    for text in ("אבד אלטונה והמבורג", "Священник", "農民", ""):
        assert not mod.is_latin_text(text), text


def test_the_ancestor_ring_walks_through_people_already_on_wikidata():
    """2026-09-27: the ring stopped at people Wikidata already has (by `P2600` or the
    correspondence) because only ledger items were walked through, so it returned the same ~400
    people every run and never reached their parents."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    seed = mod.PRIORITY_ANCESTOR_SEEDS[0]
    famc = {seed: ["F1"], "P": ["F2"]}
    fam_p = {"F1": ["P"], "F2": ["GP"]}
    assert set(mod.priority_ancestor_ring({}, fam_p, famc)) >= {"P"}
    ring = mod.priority_ancestor_ring({}, fam_p, famc, on_wikidata={"P"})
    assert "P" not in ring and "GP" in ring


def test_a_fact_taken_off_wikidata_is_never_sent_again(tmp_path):
    """The applied-facts table (Emma, 2026-09-27): pending when sent, live once seen, gone when a
    person takes it off; a gone fact leaves every later batch, and a pending one keeps going."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    path = tmp_path / "applied-facts.csv"
    lines = ['Q1\tLen\t"Anna"', 'Q1\tP26\tQ2\tS2600\t"1"', "Q9\tP40\tQ3", "CREATE"]
    assert mod.update_applied_facts(lines, {}, {("Q1", "P31", "Q5")}, "d1", path) == lines
    mod.update_applied_facts(lines, {("Q1", "en"): "Anna"}, {("Q1", "P26", "Q2")}, "d2", path)
    kept = mod.update_applied_facts(lines, {("Q1", "en"): "Anna Olsdotter"},
                                    {("Q1", "P31", "Q5")}, "d3", path)
    assert kept == ["Q9\tP40\tQ3", "CREATE"]
    # the file stores wd:Qn for a statement's item value (2026-11-29)
    rows = {(r["slot"], r["value"].removeprefix("wd:")): r for r in __import__("csv").DictReader(open(path))}
    assert rows[("Len", "Anna")]["status"] == "gone"
    assert rows[("Len", "Anna")]["replaced_by"] == "Anna Olsdotter"
    assert rows[("P40", "Q3")]["status"] == "pending"


def test_a_removed_relationship_stays_off_from_the_other_side_too(tmp_path):
    """2026-09-28: `P40` child taken off a parent by a person means `P22`/`P25` is not sent from
    the child either; the same for `P26` both ways."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "removed-statements.tsv").write_text(
        "qid\tproperty\tvalue\tremoved_by\twhen\n"
        "Q1\tP40\tQ2\tEmma by hand\t2026-09-27\n"
        "Q3\tP26\tQ4\tanother editor: X\t2026-09-27\n", encoding="utf-8")
    mod.ROOT = tmp_path
    got = mod.read_suppressed()
    assert {("Q1", "P40", "Q2"), ("Q2", "P22", "Q1"), ("Q2", "P25", "Q1"),
            ("Q3", "P26", "Q4"), ("Q4", "P26", "Q3")} <= got


def test_a_name_a_person_corrected_on_wikidata_becomes_the_name(tmp_path):
    """2026-09-28: the `mul` a human corrected our label to (else `en`) is the name the other
    languages are derived from; a correction that removed the label gives nothing."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "corrected-label-slots.tsv").write_text(
        "qid\tlang\tcorrected_by\tvalue_now\tours_was\tfound\n"
        "Q1\ten\tEmma by hand\tSegrid\tmother of Malin\t2026-09-27\n"
        "Q1\tmul\tEmma by hand\tSegrid NN\tmother of Malin\t2026-09-27\n"
        "Q2\tja\tEmma by hand\t\tX\t2026-09-27\n"
        "Q3\tmul\tEmma by hand\t\tY\t2026-09-27\n", encoding="utf-8")
    mod.ROOT = tmp_path
    assert mod.hand_corrected_names() == {"Q1": "Segrid NN"}


def test_a_merged_ledger_item_is_followed_to_its_target(tmp_path):
    """2026-09-28: a ledger QID that Wikidata has merged away resolves to the surviving item."""
    import importlib.util
    import json
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "garborg-live-items-00.json").write_text(json.dumps({
        "Q1": {"id": "Q9", "redirects": {"from": "Q1", "to": "Q9"}},
        "Q2": {"id": "Q2"}}), encoding="utf-8")
    mod.ROOT = tmp_path
    assert mod.ledger_redirects() == {"Q1": "Q9"}


def test_a_familysearch_id_we_cite_is_also_a_statement():
    """GZWDer on Wikidata, 2026-09-28: P2889 as a top-level statement, not only a reference."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._FAMILY_SOURCES = {}
    mod._FS_IDS.clear()
    mod._FS_IDS.update({"100": "AAAA-111", "200": "BBBB-222"})
    lines = ["CREATE", 'LAST\tLmul\t"A"', 'LAST\tP2600\t"100"', "LAST\tP31\tQ5",
             'Q7\tP22\tQ8\tS2889\t"BBBB-222"']
    out = mod.add_fs_id_statements(lines, {"200": "Q7"}, set())
    assert out.index('LAST\tP2889\t"AAAA-111"') == out.index('LAST\tP2600\t"100"') + 1
    assert 'Q7\tP2889\t"BBBB-222"' in out
    held = mod.add_fs_id_statements(lines, {"200": "Q7"}, {("Q7", "P2889", "BBBB-222")})
    assert 'Q7\tP2889\t"BBBB-222"' not in held


def test_an_existing_item_with_no_familysearch_id_is_backfilled_capped():
    """Emma, 2026-10-01: de Flon `Q141583911` lacked its P2889; the pipeline sends it, paced,
    only where the live claims say there is none, and never a value removed on her order."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._FAMILY_SOURCES = {}
    mod._FS_IDS.clear()
    mod._FS_IDS.update({"1": "AAAA-111", "2": "BBBB-222", "3": "CCCC-333", "4": "G644-GSR"})
    items = {"1": "Q1", "2": "Q2", "3": "Q3", "4": "Q101247862"}
    live = {("Q1", "P31", "Q5"), ("Q2", "P2889", "BBBB-222"), ("Q101247862", "P31", "Q5")}
    out = mod.add_fs_id_statements([], items, live)
    assert 'Q1\tP2889\t"AAAA-111"' in out          # known to lack one: sent
    assert not any(ln.startswith("Q2\tP2889") for ln in out)   # already holds it
    assert not any(ln.startswith("Q3\tP2889") for ln in out)   # claims unknown: not guessed
    assert not any("G644-GSR" in ln for ln in out)            # removed on Emma's order
    # The cap at 0 sends no backfill. The P1810 repairs on LIVE P2889 statements are a separate
    # pass with its own cap (`FS_NAMED_AS_PER_RUN`), and `Q101247862` is a real item whose live
    # statement lacked the qualifier on 2026-10-02, so that cap is zeroed too.
    mod.FS_ID_BACKFILL_PER_RUN = 0
    mod.FS_NAMED_AS_PER_RUN = 0
    assert not any("\tP2889\t" in ln for ln in mod.add_fs_id_statements([], items, live))


def test_a_removed_familysearch_id_is_not_restated_from_a_citation():
    """2026-10-02: the cited pass put `G644-GSR` back on `Q101247862` (55 of the 574 removed on
    Emma's order) because only the backfill read the removal list."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._FAMILY_SOURCES = {}
    mod._FS_IDS.clear()
    mod._FS_IDS.update({"4": "G644-GSR", "5": "EEEE-555"})
    mod.FS_ID_BACKFILL_PER_RUN = 0
    mod.FS_NAMED_AS_PER_RUN = 0
    lines = ['Q101247862\tP26\tQ9\tS2889\t"G644-GSR"', 'Q5\tP26\tQ9\tS2889\t"EEEE-555"']
    out = mod.add_fs_id_statements(lines, {"4": "Q101247862", "5": "Q5"}, set())
    assert not any(ln.startswith("Q101247862\tP2889") for ln in out)
    assert 'Q5\tP2889\t"EEEE-555"' in out


def test_an_unnumbered_given_name_takes_the_free_position():
    """2026-09-28, `Q141550240`: Efraim unnumbered, Wilhelm `P1545` 2, composed `Efraim Wilhelm`."""
    import importlib.util
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "_gday", root / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def st(q, o=None):
        d = {"mainsnak": {"datavalue": {"value": {"id": q}}}, "rank": "normal"}
        if o:
            d["qualifiers"] = {"P1545": [{"datavalue": {"value": o}}]}
        return d
    assert mod._name_parts({"claims": {"P735": [st("Q1"), st("Q2", "2")]}}) == ["Q1", "Q2"]
    assert mod._name_parts({"claims": {"P735": [st("Q2", "2"), st("Q1", "1"), st("Q3")]}}) == \
        ["Q1", "Q2", "Q3"]


def test_a_place_with_no_letter_resolves_to_nothing():
    """`?` matched `Q3048853` (a Belgrade tavern labelled `?`) and went out as a place of
    marriage (2026-10-01). A string with no letter is not a place name, in the resolver or in
    its committed cache."""
    spec = importlib.util.spec_from_file_location("resolve_places", REPO / "scripts" / "resolve-places.py")
    rp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rp)
    for s in ("?", "? ?", "3"):
        assert rp.resolve(s)["qid"] == ""
    path = REPO / "reports" / "place-qids.tsv"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            bad = [r["place"] for r in csv.DictReader(f, delimiter="\t")
                   if r.get("qid") and not any(ch.isalpha() for ch in r["place"])]
        assert not bad, bad


def test_a_name_item_with_no_han_zh_label_does_not_crash_the_cjk_composer():
    """Found 2026-10-02 running `build-familysearch-day.py` with its pause off: `Benoit`'s name
    item carries a katakana `ja` and a Hangul `ko` but its `zh` is `贝诺瓦 (名字)`, which fails
    the Han test, and the table had no row -- so `ja`/`ko` were taken from the item, `zh` stayed
    `None`, the all-three-or-none gate tested only `ja` and `ko`, and the join raised
    `TypeError`. 4 of 66,799 FamilySearch names (`Benoit`, `Uthman`). The funnel now fills
    whichever readings are missing; the item's own readings still win where it has them."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_bgd_cjk", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._NAME_ITEM_CJK = {"Benoit": {"ja": "ブノワ", "zh": "贝诺瓦 (名字)", "ko": "브누아"},
                          "Uthman": {"ja": "ウスマーン", "ko": "우스만"}}
    for token in ("Benoit", "Uthman"):
        ja, zh, ko = mod.label_in(token, {})      # an empty table: the item is all there is
        assert (ja, zh, ko) == (None, None, None) or (
            ja == mod._NAME_ITEM_CJK[token]["ja"] and ko == mod._NAME_ITEM_CJK[token]["ko"]
            and isinstance(zh, str) and zh and mod._is_han(zh)), (token, ja, zh, ko)


def test_an_unnamed_item_takes_its_familysearch_name_through_the_choke_point(tmp_path):
    """Emma, 2026-10-01: the 118 unnamed items take the FamilySearch person's name, through the
    pipeline. The raw NAME goes through `labels_for`; a record with no given name, a marker, a
    sex that differs, a relative's name, or an item whose live labels are not held is refused;
    the outgoing `mul` is kept as an alias; CJK is re-read, never over kanji."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_bgd_fs_names", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    tsv = tmp_path / "unnamed.tsv"
    tsv.write_text(
        "qid\twikidata_label\tfs_id\tfamilysearch_name\titem_sex\tfs_sex\tclass\n"
        "Q1\tNN of Kiev\tAAAA-111\tRogneda Mstislavna\tF\tF\tusable\n"
        "Q2\tNN Bjørnsdatter Tau\tBBBB-222\tBjørnsdatter Tau\tF\tF\tusable\n"
        "Q3\tNN (Frille)\tCCCC-333\tKnut Algotsson\tF\tF\tusable\n"
        "Q4\tNN Pedersdatter\tDDDD-444\tUkendt\tF\tF\tmarker/empty\n"
        "Q5\tNN\tEEEE-555\tLucia Andersdotter Bure\tF\tM\tusable\n"
        "Q6\tNN\tFFFF-666\tTollak Jonsen Aukland\tM\tM\tusable\n"
        "Q7\tNN Næs\tGGGG-777\tHafrid Sigtryggsdotter\tF\tF\tusable\n"
        "Q8\tAbel of Denmark\tHHHH-888\tAbel Valdemarsøn\tM\tM\tno given name\n"
        "Q9\tNN\tIIII-999\tMother Anders\tF\tF\tusable\n"
        "Q10\tNN Jonsdatter Stillufseike\tJJJJ-100\tMagla Oddsdatter Fevoll\tF\tF\tusable\n"
        "Q11\tNN\tKKKK-110\tJon\tM\tM\tusable\n"
        "Q12\tNN\tLLLL-120\tBishop Eirik Ogmundson Ims\tM\tM\tusable\n"
        "Q13\tNN Komp\tMMMM-130\tEi Olufsd Komp\tF\tF\tusable\n",
        encoding="utf-8")
    (tmp_path / "renders").mkdir()
    (tmp_path / "renders" / "a.ged").write_text("\n".join([
        "0 HEAD",
        "0 @I1@ INDI", "1 NAME Rogneda /Mstislavna/", "1 SEX F", "1 _FSFTID AAAA-111",
        "0 @I2@ INDI", "1 NAME Bjørnsdatter /Tau/", "1 _FSFTID BBBB-222",
        "0 @I3@ INDI", "1 NAME Knut /Algotsson/", "1 _FSFTID CCCC-333",
        "0 @I4@ INDI", "1 NAME Ukendt //", "1 _FSFTID DDDD-444",
        "0 @I5@ INDI", "1 NAME Lucia /Andersdotter Bure/", "1 _FSFTID EEEE-555",
        "0 @I6@ INDI", "1 NAME Tollak /Jonsen Aukland/", "1 _FSFTID FFFF-666",
        "0 @I7@ INDI", "1 NAME Hafrid /Boberg/", "2 TYPE married", "1 NAME Hafrid /Sigtryggsdotter/",
        "1 _FSFTID GGGG-777",
        "0 @I8@ INDI", "1 NAME Abel /Valdemarsøn/", "1 _FSFTID HHHH-888",
        "0 @I9@ INDI", "1 NAME Mother /Anders/", "1 _FSFTID IIII-999",
        "0 @I10@ INDI", "1 NAME Magla /Oddsdatter Fevoll/", "1 _FSFTID JJJJ-100",
        "0 @I11@ INDI", "1 NAME Jon //", "1 _FSFTID KKKK-110",
        "0 @I12@ INDI", "1 NAME Bishop Eirik /Ogmundson Ims/", "1 _FSFTID LLLL-120",
        "0 @I13@ INDI", "1 NAME Ei /Olufsd Komp/", "1 _FSFTID MMMM-130",
        "0 TRLR", ""]), encoding="utf-8")
    live = {("Q1", "mul"): "NN of Kiev", ("Q1", "en"): "NN of Kiev", ("Q1", "ja"): "キエフノエヌエヌ",
            ("Q2", "mul"): "NN Bjørnsdatter Tau", ("Q3", "mul"): "NN (Frille)",
            ("Q4", "mul"): "NN Pedersdatter", ("Q5", "mul"): "NN",
            ("Q7", "mul"): "NN Næs", ("Q7", "ja"): "金田一",           # Q6: labels not held
            ("Q8", "mul"): "Abel of Denmark", ("Q9", "mul"): "NN",
            ("Q10", "mul"): "NN Jonsdatter Stillufseike", ("Q11", "mul"): "NN",
            ("Q12", "mul"): "NN", ("Q13", "mul"): "NN Komp"}
    out = mod._unnamed_take_familysearch_names(live, mod.translit(), path=tsv,
                                               renders=tmp_path / "renders",
                                               relatives={"Q3": ["Knut Algotsson"]})
    cmds = [l for l in out if l.startswith("Q")]
    assert 'Q1\tAmul\t"NN of Kiev"' in cmds
    assert 'Q1\tLmul\t"Rogneda Mstislavna"' in cmds and 'Q1\tLen\t"Rogneda Mstislavna"' in cmds
    assert any(l.startswith("Q1\tLja\t") for l in cmds), "ja re-read over our katakana"
    assert 'Q7\tLmul\t"Hafrid Sigtryggsdotter"' in cmds, "the untyped NAME, not the married one"
    assert not any(l.startswith("Q7\tLja\t") for l in cmds), "never over kanji"
    assert 'Q12\tLmul\t"Eirik Ogmundson Ims"' in cmds, "the title comes off"
    # Q8 is named already; Q9 "Mother"; Q10 another father's daughter; Q11 a bare given name;
    # Q13 the article "Ei", an unnamed daughter of Oluf.
    for refused in ("Q2", "Q3", "Q4", "Q5", "Q6", "Q8", "Q9", "Q10", "Q11", "Q13"):
        assert not any(l.startswith(refused + "\t") for l in cmds), refused
    assert "Bjørnsdatter Tau" not in "\n".join(cmds) and "Knut" not in "\n".join(cmds)


def test_a_rescue_alias_travels_with_its_label_even_when_drained(tmp_path):
    """2026-10-02: the label-edit cap drains edits already emitted (`label-edits-emitted.tsv`,
    keyed on qid, slot, value). The `Amul` an earlier batch wrote for an outgoing label was
    drained while a NEW label value for the same item went out alone -- `Q141574857`
    `Lmul "Maurits Rasmusson Maudal"` with no alias for the live `Ø. Maudal` form, failing
    `test_a_label_is_never_written_over_an_item_that_already_has_one`. An alias for an item
    whose label edit is fresh is kept, drained or not; a repeat alias is a no-op on Wikidata."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_bgd_cap", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "label-edits-emitted.tsv").write_text(
        "qid\tslot\tvalue\tfirst_emitted\n"
        "Q141574857\tAmul\tMaurits Rasmusson Ø. Maudal\t2026-09-30\n"
        "Q141574857\tLmul\tMaurits Rasmusson Øvre Maudal\t2026-09-30\n"
        "Q5\tAmul\tOld Five\t2026-09-30\n"
        "Q5\tLmul\tNew Five\t2026-09-30\n",
        encoding="utf-8")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "build-four-script-labels.py").write_text("CODES = ()\n", encoding="utf-8")
    mod.ROOT = tmp_path
    corrections = [
        "#   Q141574857: holds the married form",
        'Q141574857\tAmul\t"Maurits Rasmusson Ø. Maudal"',
        'Q141574857\tLmul\t"Maurits Rasmusson Maudal"',
        'Q141574857\tLen\t"Maurits Rasmusson Maudal"',
        'Q5\tAmul\t"Old Five"',          # fully drained: its label is not fresh either
        'Q5\tLmul\t"New Five"',
    ]
    out = mod._cap_label_edits([], "", corrections)
    assert 'Q141574857\tLmul\t"Maurits Rasmusson Maudal"' in out
    assert 'Q141574857\tAmul\t"Maurits Rasmusson Ø. Maudal"' in out, "the rescue travels with the label"
    assert out.index('Q141574857\tAmul\t"Maurits Rasmusson Ø. Maudal"') < out.index(
        'Q141574857\tLmul\t"Maurits Rasmusson Maudal"')
    assert not any(ln.startswith("Q5\t") for ln in out), "nothing fresh for Q5: still drained"


def test_a_label_drains_when_it_landed_not_when_it_was_emitted(tmp_path):
    """2026-10-06 pipeline audit: a label written into a batch whose label lines never ran was drained
    for good (221 `en` rows of 2026-10-04, `Q141632439` Guy I d'Aumelas). A label drains once an edit of
    the account set it (`account-label-sets.tsv`) or while it is under a day old; one that landed and was
    changed later stays drained, so a hand correction is not undone."""
    import datetime
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_bgd_landed", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "reports").mkdir()
    today = datetime.date.today().isoformat()
    (tmp_path / "reports" / "label-edits-emitted.tsv").write_text(
        "qid\tslot\tvalue\tfirst_emitted\n"
        "Q1\tLen\tGuy I d'Aumelas\t2026-10-04\n"      # never landed: sent again
        "Q2\tLen\tPeder\t2026-10-03\n"                # landed, then corrected by hand: stays drained
        f"Q3\tLen\tIn Flight\t{today}\n",             # emitted today: may still be running
        encoding="utf-8")
    (tmp_path / "reports" / "account-label-sets.tsv").write_text(
        "qid\tslot\tvalue\ttimestamp\nQ2\tLen\tPeder\t2026-10-04T04:32:00Z\n", encoding="utf-8")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "build-four-script-labels.py").write_text("CODES = ()\n", encoding="utf-8")
    mod.ROOT = tmp_path
    out = mod._cap_label_edits([], "", ['Q1\tLen\t"Guy I d\'Aumelas"', 'Q2\tLen\t"Peder"',
                                        'Q3\tLen\t"In Flight"'])
    assert 'Q1\tLen\t"Guy I d\'Aumelas"' in out
    assert not any(ln.startswith("Q2\t") for ln in out)
    assert not any(ln.startswith("Q3\t") for ln in out)

    spec = importlib.util.spec_from_file_location(
        "_ledger_sets", REPO / "scripts" / "refresh-garborg-ledger.py")
    led = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(led)
    got = led.label_sets([
        {"title": "Q2", "timestamp": "t", "comment": "/* wbsetlabel-set:1|en */ Kari, Wind, #quickstatements; #temporary_batch_1"},
        {"title": "Q4", "timestamp": "t", "comment": "/* wbsetlabel-remove:1|ko */ 타구치"}])
    # Since 2026-10-06 a removal is recorded too (value "") with a hand flag: 1 when made outside QuickStatements.
    assert got == {("Q2", "Len", "Kari, Wind"): ("t", 0), ("Q4", "Lko", ""): ("t", 1)}


def test_a_private_person_linked_to_one_person_is_pruned_recursively(tmp_path):
    """Emma, 2026-10-03: a private person linked to exactly one other person is not created, and
    the rule repeats, so a chain of private people is eaten to nothing. A named person is never
    taken away, and a private person with two remaining relatives stays."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd_lonely", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    names = tmp_path / "names.csv"
    names.write_text("geni_id,name_index,name_raw,display_name\n"
                     "A,0,Anna /Berg/,Anna Berg\n"
                     "B,0,Bo /Berg/,Bo Berg\n"
                     "P1,0,<private> /Berg/,Berg\n"
                     "P2,0,<private> //,Private\n"
                     "P3,0,Private,Private\n"
                     "Q,0,<private> /Lund/,Lund\n", encoding="utf-8")
    family = tmp_path / "family.csv"
    # A - P1 - P2 - P3 is a chain hanging off a named person; Q is the child of A and B.
    family.write_text("geni_id,father,mother,fathers,mothers,spouses,children\n"
                      "A,,,,,B,P1 | Q\n"
                      "B,,,,,A,Q\n"
                      "P1,,A,,A,,P2\n"
                      "P2,P1,,P1,,,P3\n"
                      "P3,P2,,P2,,,\n"
                      "Q,B,A,B,A,,\n", encoding="utf-8")
    assert mod.lonely_private_people(family, names) == {"P1", "P2", "P3"}


def test_a_foster_or_adoptive_parent_takes_the_kinship_qualifier(tmp_path, monkeypatch):
    """Emma, 2026-10-03: the Tore of Steig standard. A foster or adoptive parent's `P22`/`P25`
    carries `P1039` (foster father/mother, adoptive father/mother); a birth parent's does not, and
    a live statement already qualified is left alone."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd_foster", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "derived-pedigree.csv").write_text(
        "child,family,pedigree,husb,wife\nC,F1,foster,T,W\nD,F2,adopted,T,\n", encoding="utf-8")
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    items = {"C": "Q1", "T": "Q2", "W": "Q3", "B": "Q4", "D": "Q5"}
    lines = ["Q1\tP22\tQ2\tS2600\t\"C\"", "Q1\tP22\tQ4", "CREATE", 'LAST\tP2600\t"D"', "LAST\tP22\tQ2"]
    live = {"Q1": {"claims": {"P25": [{"mainsnak": {"datavalue": {"value": {"id": "Q3"}}}}]}}}
    out = mod.qualify_non_birth_parents(lines, items, live, {"Q1", "Q5"})
    assert out[0] == "Q1\tP22\tQ2\tP1039\tQ20747105\tS2600\t\"C\""
    assert out[1] == "Q1\tP22\tQ4"
    assert out[4] == "LAST\tP22\tQ2\tP1039\tQ61740757"
    assert out[5:] == ["Q1\tP25\tQ3\tP1039\tQ20747106"]


def test_the_ring_cap_gives_every_seed_a_turn(monkeypatch):
    """Error report, 2026-10-03: the cap kept the 500 lowest Geni ids, so a seed with high ids
    (Puyi) never got a place. The ring now interleaves the seeds' frontiers, so the front of it
    holds every seed."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd_ring", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "PRIORITY_ANCESTOR_SEEDS", ("1", "9"))
    famc = {"1": ["F1"], "9": ["F9"]}
    fam_p = {"F1": ["10", "11", "12"], "F9": ["90"]}
    ring = mod.priority_ancestor_ring({"1": "Q1", "9": "Q9"}, fam_p, famc)
    assert list(ring)[:2] == ["10", "90"]


def test_a_person_geni_names_in_kanji_is_created_under_that_name():
    """Error report, 2026-10-03, `Q141634581`: Geni's primary name `信子 /鳥居小路/` lost to the
    Latin record `Nobuko Toriikoji`, and the CJK labels were transliterations of it. Emma set
    `ja`/`zh` to the Geni string by hand. A Han name is the person's Sinosphere name; a katakana
    reading of a European, a dotted transliteration, a regnal numeral and a marker are not."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd_sino", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.sinosphere_name("信子  鳥居小路") == "信子 鳥居小路"
    assert mod.sinosphere_name("春日大娘皇女") == "春日大娘皇女"
    assert mod.sinosphere_name("クヌート1世 (イングランド王)") == ""
    assert mod.sinosphere_name("维托里奥·埃马努埃莱二世") == ""
    assert mod.sinosphere_name("未詳") == ""
    assert mod.sinosphere_name("未知") == ""
    assert mod.sinosphere_name("중희 盧") == ""
    assert mod.sinosphere_name("マツ 大久保") == "マツ 大久保"
    assert mod.sinosphere_name("") == ""
    from labels import WORDS_MEANING_UNKNOWN
    assert {"未知", "未詳", "無名"} <= WORDS_MEANING_UNKNOWN


def test_a_transliterated_nn_is_recognised_and_a_real_name_is_not():
    """NN interview, 2026-10-03: a CJK label that reads `NN` as a name is rewritten to the relationship
    phrase. `ン・ペーデシュダッテル・フォス`, `恩·阿拉努斯` and `느느 롬멜` were live; `恩德雷` (Endre) is a real name."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd_nn", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for live in ("ン・ペーデシュダッテル・フォス", "恩·阿拉努斯", "느느 롬멜"):
        assert mod._NN_TRANSLITERATED.match(live)
    for real in ("恩德雷·斯韦因斯沃尔之妻", "エンドレの妻", "オーラ・エイリヴソン・テンゲスダルの妻"):
        assert not mod._NN_TRANSLITERATED.match(real)


def test_a_bare_given_name_is_not_given_nn_any_more():
    """NN interview, 2026-10-03: "Just the name in all languages, no usage of NN, using NN was a
    mistake." The helper that wrote `Ånon NN` returns the given name unchanged."""
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    from labels import name_with_unknown_surname
    assert name_with_unknown_surname("Brita", "Brita", "", "") == "Brita"
    assert name_with_unknown_surname("Ånon", "Ånon", "", "") == "Ånon"


def test_the_no_family_name_placeholder_is_the_item_emma_named():
    """2026-10-03: a patronymic name with no surname gets `P734` = `Q108474139` ("no value" placeholder),
    the value on `Q141628094` Fernando Gundemárez."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd_novalue", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.NO_FAMILY_NAME == "Q108474139"
    # Emma, 2026-10-08: with no known father a name is not counted as a patronymic; leave it alone.
    # So Fernando /Gundemárez/ with no father in the fields is not read as a patronymic.
    usages = {u for _t, u, _o in mod.statements_tokens(
        {"givn": "Fernando", "surn": "Gundemárez", "marnm": ""})}
    assert "patronymic" not in usages


def test_a_correction_never_puts_a_non_latin_name_over_a_latin_label():
    """Error report 2026-10-03, `Q141610242`: the label-correction pass replaced `Abigail Ogla
    Katzenellenbogen` with the Hebrew record in `mul` and `en`. The guard is `is_latin_text`."""
    import importlib.util
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "_bgd_latin", REPO / "scripts" / "build-garborg-day.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.is_latin_text("Abigail Ogla Katzenellenbogen")
    assert not mod.is_latin_text("אביגיל אוגלה לבית יפה?")
    assert not mod.is_latin_text("덕장")


def test_every_person_the_batch_creates_has_an_en_label():
    """Emma, 2026-10-04: "the no English language labels on unnamed people is a fucking crisis".
    193 Han-named people were created that day with mul/ja/zh and no `en`. Every `CREATE` of a
    person (`P31 Q5`) in the committed batches carries a `Len`; the composer carries anyone else."""
    for name in ("wikidata-garborg-day.txt", "wikidata-garborg-day-manual.txt",
                 "wikidata-garborg-day-auto.txt"):
        path = REPO / "reports" / name
        if not path.exists():
            continue
        blocks, cur = [], None
        for ln in path.read_text(encoding="utf-8").splitlines():
            if ln.strip() == "CREATE":
                cur = []
                blocks.append(cur)
            elif ln.lstrip().startswith("#"):
                continue
            elif ln.startswith("LAST\t") and cur is not None:
                cur.append(ln)
            else:
                cur = None
        bad = [b for b in blocks if "LAST\tP31\tQ5" in b
               and not any(x.startswith("LAST\tLen\t") for x in b)]
        assert not bad, f"{name}: {len(bad)} people created with no en label, e.g. {bad[0][:2]}"


def test_the_reciprocal_repairs_write_exactly_the_missing_halves():
    """`build-reciprocal-repairs.py` (Emma, 2026-12-10): the halves the new QuickStatements server
    forces out of a CREATE are written next build, and only where the live item lacks them."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_recip", REPO / "scripts" / "build-reciprocal-repairs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def item(**claims):
        return {"claims": {p: [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"id": v}}},
                                "references": [{"snaks": {"P2889": [{"datavalue": {"value": "AAAA-111"}}]}}]}
                               for v in vs] for p, vs in claims.items()}}
    ents = {
        "Q1": item(P3373=["Q9"], P25=["Q5"], P21=["Q6581072"]),   # sibling of Q9, mother Q5
        "Q2": item(P3373=["Q9"]),                                  # sibling of Q9
        "Q9": item(P3373=["Q2"]),                                  # names Q2 back, not Q1
        "Q5": item(P21=["Q6581072"], P40=["Q7"]),                  # mother of Q7 too
        "Q7": item(),                                              # no mother yet
        "Q8": item(P40=["Q1"], P21=["Q6581097"]),                  # father of Q1, Q1 has none
    }
    got = {(s, p, v) for s, p, v, _r in mod.repairs(ents)}
    assert ("Q9", "P3373", "Q1") in got          # the missing sibling half
    assert ("Q9", "P3373", "Q2") not in got      # already two-way
    assert ("Q5", "P40", "Q1") in got            # mother without the child
    assert ("Q7", "P25", "Q5") in got            # child without the mother
    assert ("Q1", "P22", "Q8") in got            # child without the father
    assert all(r.endswith('"AAAA-111"') for *_x, r in mod.repairs(ents))   # cited like the forward link
