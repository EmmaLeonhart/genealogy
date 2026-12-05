"""Name items: link the ones that exist, create the ones that do not.

Queue item 10, and the prerequisite for everything downstream. The name objects can be built
first and their labels established there, which leaves far fewer raw strings to transliterate
by hand. Label a **token** once in its name item and
every bearer inherits it; per-person work would be the same job multiplied by
bearer count.

**One item per USAGE, not per string.** `CLAUDE.md` § *"Jackson Jackson
Jackson"*: a token used as a given name, a surname **and** a patronymic is three
items that happen to share a spelling. Nothing here adjudicates between them —
that was the dominance ratio thrown out on 2026-08-15.

**Three usages, three item types:**

| usage | `P31` *instance of* the name item | a person links to it with |
| --- | --- | --- |
| given name | `Q202444` *given name* | `P735` *given name* |
| family name | `Q101352` *family name* | `P734` *family name* |
| patronymic | `Q110874` *patronymic* | **`P5056` *patronym or matronym*** |

**The last row was wrong until 2026-08-16** — it said `P735` + `P3831` *object of
statement has role*, the model `name modelling.txt` superseded. **Only the
documentation was wrong.** This script creates *name items*; it emits no person
statements at all, so `P735` never appeared in its output and the 13,320 planned
items did not need regenerating. That was reported as a blocker for several ticks
on the strength of reading this table rather than the JSON.

**`P144` *based on* means two different things and both are correct.** On a *name
item* it points at the name the patronymic derives from — the convention 119 of the
633 existing patronymic items follow, and what this script emits. On a *person's*
`P5056` statement it points at **the father as a person**, which is
`namelinks.py`'s job, not this one's.

**Nothing is created that already exists**, which is the failure mode that
damages Wikidata rather than wasting a run. **A name whose label is `ambiguous`
counts as existing** — several items share it, and the first run of this script
treated only `resolved` that way and would have created a tenth `Maria`. Those
are held for review; choosing among nine items is a judgement, and so is deciding
there are none. Two sources are checked:
`reports/name-resolution.csv` (labels matched offline against the downloaded
store, 15,831 resolved) and `reports/patronymic-items.csv` (**all 633** Wikidata
patronymic items).

**A created patronymic carries its derivation.** `P31` → `Q110874`, `P144` →
*based on* the name it derives from, and the derivation in the description too;
both are wanted. 119 of the 633 existing ones already do this, which is where
the shape comes from.

**Particles, ordinals and placeholders are excluded and counted.** `de`, `von`,
`van`, `y`, `la` are `SPFX` and not names; `I`/`II`/`III` in a given slot are
regnal numerals; `NN`, `???` are the placeholder vocabulary. Together they are
the loudest tokens in the corpus and none of them is a name.

Writes `reports/wikidata-name-items.json` and `reports/name-item-plan.csv`.

    py scripts/build-name-item-batch.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CLASSES = REPO / "reports" / "name-classes.csv"
RESOLUTION = REPO / "reports" / "name-resolution.csv"
PATRONYMICS = REPO / "reports" / "patronymic-items.csv"

from namemodel import PATRONYMIC, is_abbreviated_patronymic  # noqa: E402 - after sys.path
JSON_OUT = REPO / "reports" / "wikidata-name-items.json"
CSV_OUT = REPO / "reports" / "name-item-plan.csv"

csv.field_size_limit(10 ** 7)

GIVEN_NAME_ITEM, FAMILY_NAME_ITEM, PATRONYMIC_ITEM = "Q202444", "Q101352", "Q110874"
INSTANCE_OF, BASED_ON = "P31", "P144"

#: Reliable patronymic morphology. `-son`/`-sen` are deliberately absent: they
#: also end ordinary inherited surnames and a few real given names (`Jefferson`,
#: 30 bearers). `reports/name-classes.md` has the per-suffix measurement.
#: The suffixes that are patronymic on SOME bearers and an inherited surname on others, so
#: the token needs both items. `RELIABLE_PATRONYMIC` below is the stricter set where the
#: morphology alone settles it.
#: ⛔ THIS IS `namemodel.PATRONYMIC`, NOT A SECOND COPY OF IT. It was
#: `re.compile(r"(sen|son|sson)$")` until 2026-09-05, and by then the classifier had been
#: widened to the abbreviated and Slavic forms while this had not -- so the plan held
#: `(Olsdtr., family)` with no patronymic row, `classify_fields` asked for one, the lookup
#: missed, and those people got no name statement. **179 tokens over 2,429 bearers**: `sdtr`
#: 149, plus `wicz`, `ović` and `søn`.
#:
#: That is the same failure this very block already documents for `-sen`/`-son` -- a token the
#: classifier calls a patronymic with no patronymic item to point at -- recurring because the
#: fix was written as a private pattern instead of as the shared one. Two definitions of one
#: thing will drift again; one cannot.
#: `tests/test_namemodel.py::test_the_plan_covers_every_usage_the_classifier_asks_for` is the
#: guard, and it caught this.
PATRONYMIC_ALSO = PATRONYMIC

#: **Finnish joins the RELIABLE list, ruled 2026-09-15.** This is the set where the suffix alone
#: settles that a token is a patronymic -- `-son`/`-sen` are deliberately absent because they are
#: also inherited surnames. `-npoika` and `-ntytär` carry no such ambiguity: they are the Finnish
#: words for *son* and *daughter* attached to a genitive, and no Finnish family name takes that
#: shape. 45,187 occurrences in the corpus; see `namemodel.FINNISH_PATRONYMIC`.
RELIABLE_PATRONYMIC = ("sdottir", "sdóttir", "sdatter", "sdotter", "dottir",
                       "dóttir", "datter", "dotter", "ovich", "evich", "ovna",
                       "evna", "ivna", "ovych", "yevich",
                       "npoika", "ntytär", "ntytar")

PARTICLES = {"de", "di", "da", "del", "della", "des", "du", "van", "von", "der",
             "den", "ten", "ter", "la", "le", "y", "i", "of", "af", "av", "til",
             "zu", "dos", "das", "do", "el", "al", "ul", "bin", "bint", "ibn",
             "ap", "abu"}
ORDINALS = {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
            "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII"}
PLACEHOLDERS = {"nn", "n.n.", "n", "?", "??", "???", "????", "*", "**", "***",
                "unknown", "private", "<private>", "'", "-", "--", ".",
                # A bare quote character reached the batch as a name item on the
                # first run. Geni's nickname field puts quotes round a value and
                # the tokeniser split one off on its own.
                '"', "''", '""', "``", "--", "---"}

#: Below this many bearers a token is not worth an item of its own yet. Not a
#: confidence threshold — a workload one; the tail is 70% single-use strings.
#:
#: **Five is a ruled decision, 2026-08-18.** That is the whole reason for the value;
#: everything below is why the question was worth putting rather than assuming.
#:
#: A different number was recalled at first — that a name repeating over ten times
#: was the criterion, and that a written instruction should beat an off-the-cuff one.
#:
#: **There is no such instruction in writing.** All 27 session transcripts were
#: searched and none sets a repetition threshold. The 5 sitting here came from an
#: autonomous work-loop tick on 2026-08-15 with no mandate, and the only "10" in the
#: repo is a *descriptive* histogram row in `reports/name-item-download.md` —
#: Wikidata items counted by how often our people reference them — which is a
#: different quantity and is probably what was half-remembered. It was briefly raised
#: to 10 on the reasoning that a stated number should beat an unstated one; shown the
#: actual cost, the ruling came back 5.
#:
#: The cost is what decided it, and it was measured rather than argued: the 5..9
#: band is **8,560 names covering 55,075 name-uses**, and it is not junk —
#: `Ingebretsdatter`, `Birgersdotter`, `Iñiguez`, `van Voorne`. Those are Nordic
#: patronymics and Iberian surnames, created now rather than left to a later pass.
MIN_BEARERS = 5


def patronymic_marker(token: str) -> str:
    low = token.lower()
    for suffix in RELIABLE_PATRONYMIC:
        if low.endswith(suffix) and len(low) > len(suffix) + 1:
            return suffix
    return ""


def main() -> int:
    for path in (CLASSES, RESOLUTION, PATRONYMICS):
        if not path.exists():
            print(f"missing {path}", file=sys.stderr)
            return 1

    # What already exists, by name string.
    # **`ambiguous` means an item EXISTS, and must never become a creation.**
    # The first run of this script treated only `resolved` as existing and would
    # have created a tenth `Maria` given-name item on top of the nine Wikidata
    # already has, and duplicates are the one failure mode `CLAUDE.md` says
    # damages Wikidata rather than merely wasting a run. Ambiguous names are held
    # for review instead: choosing between nine items is a judgement, but so is
    # deciding there are none.
    resolved: dict[str, dict[str, str]] = {}
    ambiguous: dict[str, set] = {}
    for r in csv.DictReader(ln.replace("wd:Q", "Q") for ln in RESOLUTION.open(encoding="utf-8", newline="")):  # name-resolution.csv stores wd:Qn in qids (2026-11-29); no name holds wd:Q
        if r["verdict"] == "resolved" and r["qids"]:
            resolved.setdefault(r["name"], {})[r["kind"]] = r["qids"].split("|")[0].strip()
        elif r["verdict"].startswith("ambiguous"):
            ambiguous.setdefault(r["name"], set()).add(r["kind"])
    patro_items = {}
    for r in csv.DictReader(ln.replace("wd:Q", "Q") for ln in PATRONYMICS.open(encoding="utf-8", newline="")):  # stored wd:Qn (2026-11-29)
        for key in (r["label"], r["native_label"]):
            if key:
                patro_items[key.lower()] = r["qid"]
    print(f"{len(resolved):,} name strings already resolve to an item; "
          f"{len(patro_items):,} patronymic items exist")

    rows, edits = [], []
    counts: Counter = Counter()
    for r in csv.DictReader(CLASSES.open(encoding="utf-8", newline="")):
        token = r["token"]
        low = token.lower()
        if r["placeholder"] or low in PLACEHOLDERS:
            counts["excluded: placeholder"] += 1
            continue
        if low in PARTICLES or token in ORDINALS:
            counts["excluded: particle or ordinal"] += 1
            continue
        # ⛔ **AN ABBREVIATED PATRONYMIC NEVER BECOMES A NAME ITEM.** Ruled 2026-09-15:
        # *"Feminine patronymic abbreviations like "Olsdtr." really should at this point be only
        # present at all in the "subject named as" in the geni id."*
        #
        # **298 of them were planned here** -- `Olsdtr` 152 bearers, `Olsdtr.` 136, `Larsdtr.`,
        # `Hansdtr`, `Andersdtr` -- and 149 as `patronymic`, 108 as `given`, 41 as `family`. A
        # name item's label IS its identity and the item is permanent, so `Olsdtr` is a wrong
        # thing other people then link to. § *it's better to create no name object than a bad
        # one*; § *There's effectively zero cost for not creating one*.
        #
        # **The guard was put in `classify_fields` first and this script does not call it** --
        # it reads `namemodel.PATRONYMIC` directly and builds its own usages. That is
        # § *A GUARD IN ONE EMITTER IS NOT A GUARD* exactly, caught by re-running the plan and
        # finding all 298 still there. The predicate is imported, never restated.
        if is_abbreviated_patronymic(token):
            counts["excluded: abbreviated patronymic"] += 1
            continue

        marker = patronymic_marker(token)
        usages = []
        if marker:
            usages.append(("patronymic", PATRONYMIC_ITEM, int(r["bearers"])))
        else:
            if int(r["as_given"]):
                usages.append(("given", GIVEN_NAME_ITEM, int(r["as_given"])))
            if int(r["as_surname"]):
                usages.append(("family", FAMILY_NAME_ITEM, int(r["as_surname"])))
            # **A `-sen`/`-son` token needs a patronymic item AS WELL**, not instead.
            #
            # `RELIABLE_PATRONYMIC` leaves `-son`/`-sen` out on purpose, because they also end
            # inherited surnames -- `Jefferson`. That was read as *therefore not a patronymic*,
            # and the effect was that `classify_fields` asked for `(Gundersen, patronymic)`
            # while the plan held only `(Gundersen, given)` and `(Gundersen, family)`. The
            # lookup missed an item that exists and the person got **no name statement at
            # all**: 1,051 tokens over **31,259 bearers**.
            #
            # The token really is both, and `CLAUDE.md` § *One name item per USAGE* says what
            # to do about that -- something that is a surname and a given name gets a
            # surname object and a given name object, two completely different things.
            # The father test then decides, PER PERSON,
            # which of the two that person links to -- `namemodel.patronymic_or_surname`.
            # This file is token-level and cannot make that call: it has no fathers, and a
            # token's usage varies by bearer, which is the whole reason both items are needed.
            if PATRONYMIC_ALSO.search(token) and int(r["bearers"]):
                usages.append(("patronymic", PATRONYMIC_ITEM, int(r["bearers"])))

        for usage, type_qid, bearers in usages:
            if bearers < MIN_BEARERS:
                counts[f"below {MIN_BEARERS} bearers"] += 1
                continue
            if usage == "patronymic":
                existing = patro_items.get(low)
            else:
                existing = resolved.get(token, {}).get(
                    "given" if usage == "given" else "family")
            kind = "given" if usage == "given" else "family"
            is_ambiguous = (usage != "patronymic"
                            and kind in ambiguous.get(token, set()))
            action = ("link" if existing
                      else "AMBIGUOUS - review, do not create" if is_ambiguous
                      else "create")
            rows.append({"token": token, "usage": usage, "bearers": bearers,
                         "script": r["script"], "marker": marker,
                         "existing_qid": existing or "",
                         "action": action})
            if existing:
                counts[f"{usage}: link"] += 1
                continue
            if is_ambiguous:
                counts[f"{usage}: ambiguous, held"] += 1
                continue
            counts[f"{usage}: create"] += 1
            entry = {
                "id": f"name_item:{usage}:{token}",
                "type": "create_name_item",
                "source": "reports/name-classes.csv",
                "subject": {"qid": None},
                "requires": [],
                "labels": {"mul": token},
                "statements": [{"property": INSTANCE_OF, "value": type_qid,
                                "references": []}],
                "usage": usage,
                "bearers": bearers,
                "script": r["script"],
            }
            if usage == "patronymic":
                # The base name, if we can see it. `P144` is what 119 of the 633
                # existing patronymic items use; the description carries it too,
                # which is what the model calls for.
                base = re.sub(r"(s?d[oó]tt?ir|s?datter|s?dotter|ovich|evich|"
                              r"ovna|evna|ivna|ovych|yevich)$", "", token,
                              flags=re.I)
                entry["derived_from_text"] = base
                base_qid = resolved.get(base, {}).get("given")
                if base_qid:
                    entry["statements"].append(
                        {"property": BASED_ON, "value": base_qid, "references": []})
                entry["descriptions"] = {
                    "en": f"patronymic derived from {base}" if base else "patronymic"}
            edits.append(entry)

    rows.sort(key=lambda r: -r["bearers"])
    with CSV_OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        # wd:Qn in existing_qid: every stored Q carries its namespace (2026-11-29); the JSON keeps bare ids
        w.writerows({**r, "existing_qid": ("wd:" + r["existing_qid"]) if str(r.get("existing_qid") or "")[:1] == "Q" else r.get("existing_qid")} for r in rows)
    import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import qns  # wd:Qn (2026-11-29)
    JSON_OUT.write_text(json.dumps(qns.stored(edits), ensure_ascii=False, indent=1),
                        encoding="utf-8")

    print(f"\nwrote {CSV_OUT} ({len(rows):,} name items planned)")
    print(f"wrote {JSON_OUT} ({len(edits):,} to create)\n")
    for k, v in counts.most_common():
        print(f"  {v:>7,}  {k}")
    linked = sum(1 for r in rows if r["action"] == "link")
    print(f"\n  {linked:,} link an item that already exists, "
          f"{len(edits):,} create one")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
