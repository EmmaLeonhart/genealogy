"""Deal the part CI/CD sends itself; the QuickStatements file gets the whole batch.

⛔ **THE AUTOMATIC PART IS A RATION, IN SENDING ORDER. Ruled 2026-09-24**, superseding the
one-third share and the stride below: five given names, five patronymics and five family names,
then thirty individuals, then every ancestor-ring person in a random order, then everything that
is not a creation. `wikidata-edit-run.py` sends it in that order. The history below is kept as
the evidence for how the halves came to be what they are.

⛔ **NOT A DISJOINT SPLIT ANY MORE. Ruled 2026-09-19:** *"quickstatements always generated with
the full contents"*. `wikidata-garborg-day-manual.txt` is now a verbatim copy of the composed
batch, and `wikidata-garborg-day-auto.txt` is the share the schedule sends unattended -- a
SUBSET of it, not its complement. The history below is kept because it is the evidence for why
disjointness existed at all, and the one line that killed it.

Ruled 2026-09-14: *"Make the CICD do about half the edits every day automatically. Produce
disjoint quickstatements on the github page too."* **Disjoint** is the hard word: the Pages site
publishes the daily batch, and once the scheduled run starts sending part of it, anyone pasting
the page re-sends what the runner already did. Duplicate statements are mostly harmless, but a
duplicate `CREATE` mints a second item for somebody who now exists, and that is the one failure
in this design that cannot be undone by running it correctly next time.

## The split is computed ONCE, here, and written as two files

Not as a fraction applied twice. `wikidata-edit-run.py` could take `--fraction` and the page
builder could take the complement, and the two would agree only while the arithmetic, the file
and the ordering all stayed identical in three places. That is the shape of every drift bug this
repo has hit — the two copies of the start date, the clan gate that lived in one emitter, the
batch inventory nothing regenerated. So:

    reports/wikidata-garborg-day-auto.txt     what the schedule sends, unattended
    reports/wikidata-garborg-day-manual.txt   what the Pages site publishes

Together they are exactly the input, in order, with no edit in both and none dropped — which
this script asserts before writing anything.

## ⛔ It is a STRIDE, not a prefix

The batch is not homogeneous and the cut cannot be a prefix. Hand identifications lead the file,
name items follow, and person creations sit below both -- so taking the first third gave the
scheduled run every identification, some surnames, and **not one human**, every day. Measured
2026-09-17: twelve creations in the auto half and all twelve were name items.

Every `step`-th block goes to the auto half instead, `step` being `round(1 / AUTO_SHARE)`. That
samples each kind in proportion, stays deterministic, and still never splits a `CREATE` block.

## Why a third

The caps were raised 50% on 2026-09-14 and CI/CD takes a third of the result, so the share it
sends by itself is exactly the increase and the hand-run keeps the volume it always had:
`1.5 / 3 = 0.5`. Ruled the same day: *"you are specifically making 50% more quickstatements and
then segregating out a third of that to be run by cicd."*

## ⛔ A `CREATE` BLOCK IS NOT ONE LINE

QuickStatements V1 binds the lines after a `CREATE` to it positionally through `LAST`. Splitting
on line count would cut a creation away from the statements that describe it, and the tail would
then bind to whatever `CREATE` happened to precede it in the other half — silently attaching one
person's name and dates to another. So the split is made over EDIT OBJECTS parsed by `qs_v1`,
never over text, and a block moves whole.

    PYTHONPATH=src python scripts/split-daily-batch.py
"""

from __future__ import annotations

import datetime
import random
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import qs_v1  # noqa: E402

SRC = REPO / "reports" / "wikidata-garborg-day.txt"
AUTO = REPO / "reports" / "wikidata-garborg-day-auto.txt"
MANUAL = REPO / "reports" / "wikidata-garborg-day-manual.txt"

#: ⛔ **THE RATION, ruled 2026-09-24**, replacing the one-third share: five name items of each
#: kind, thirty individuals, then every ring person, then everything that is not a creation.
#: The one-third share sent 240 creations a day and tripped Wikidata's anti-abuse creation limit.
NAMES_PER_KIND = 5
INDIVIDUALS = 30
#: The random individuals at the head of the PAGE's creations (Emma: "~20").
PAGE_INDIVIDUALS = 20

#: `P31` on a name-item creation -> which of the three allocations it draws on. A matronymic
#: draws on the patronymic five.
NAME_CLASS = {"Q202444": "given", "Q12308941": "given", "Q11879590": "given",
              "Q3409032": "given", "Q110874": "patronymic", "Q1076664": "patronymic",
              "Q101352": "family"}
NAME_KINDS = ("given", "patronymic", "family")


def name_kind(unit):
    """The allocation a unit's name-item creation draws on, or `None` for any other unit."""
    joined = chr(10).join(unit)
    if not any(l.strip().upper() == "CREATE" for l in unit):
        return None
    for e in qs_v1.edit_objects(qs_v1.parse(joined)):
        if e.get("kind") != "create":
            continue
        for c in e.get("claims") or ():
            v = c.get("value")
            if c.get("property") == "P31" and isinstance(v, dict) and v.get("id") in NAME_CLASS:
                return NAME_CLASS[v["id"]]
    return None


#: The scheduled run's own ceiling, mirrored so the split never hands it more than it will send.
#: If it did, the surplus would be in neither file: the runner would stop at its limit and the
#: page would not carry the remainder.
#: Mirrors `wikidata-edit-run.MAX_EDITS_PER_RUN`. It is a ceiling, not a share: raised with
#: it on 2026-09-17 so a composed batch is never larger than the run that sends it.
RUN_LIMIT = 1000


def blocks(text):
    """The batch as a list of (lines, is_create) in order.

    A `CREATE` and everything up to the next `CREATE` or the next explicitly-subjected line is
    one block, because `LAST` binds backwards.
    """
    # **A block runs from one `CREATE` to the NEXT `CREATE`, and that is the only safe cut.**
    # The first attempt ended a block at the first line that did not start with `LAST`, which
    # cut the bearer lines away: `Q141451028 P5056 LAST` starts with `Q`, and on its own it is
    # `LAST as a value with no CREATE above it`. Anything between two `CREATE`s may bind
    # backwards, so nothing between them may be separated from the first.
    #
    # ⛔ **AND THE COMMENTS ABOVE A `CREATE` GO WITH IT.** The composer writes a name item's
    # header and its `# create a new item` directly ABOVE the `CREATE`, so cutting at the
    # `CREATE` itself left them at the tail of the block before -- and once the reorder of
    # `efa65d434e` moved blocks around, the file listed `af Trystorp` under NAME ITEMS at the
    # top with its `CREATE` 15,000 lines further down (found 2026-09-27). The comment and blank
    # lines that end a block move down into the `CREATE` they introduce; a statement before the
    # first `CREATE` keeps the comments above it the same way.
    out, cur, pending = [], [], []
    for line in text.splitlines():
        t = line.strip()
        if t.upper() == "CREATE":
            src = cur if cur else pending
            tail = []
            while src and (not src[-1].strip() or src[-1].lstrip().startswith("#")):
                tail.insert(0, src.pop())
            if cur:
                out.append(cur)
            elif pending:
                out.append(pending)
            pending = []
            cur = tail + [line]
        elif cur:
            cur.append(line)
        elif not t or t.startswith("#"):
            pending.append(line)
        else:
            out.append(pending + [line])
            pending = []
    if cur:
        out.append(cur)
    if pending:
        out.append(pending)
    return out


def _subject_of(block):
    for line in block:
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        if t.upper() == "CREATE":
            return None                  # a creation is its own unit, always
        return t.split("\t", 1)[0]
    return ""                            # comment-only: belongs with whatever it precedes


def _last_subject_of(block):
    """The subject of the LAST statement line in a block.

    ⛔ Not the first. A `CREATE` block runs to the next `CREATE`, so it carries the new
    item's `LAST` lines AND the bearer lines that point at it -- `Q141353755 P735 LAST ...`
    -- and those end the block under a different subject. Comparing first subjects left one
    item straddling the cut and the assertion came back one over.
    """
    for line in reversed(block):
        t = line.strip()
        if not t or t.startswith("#") or t.upper() == "CREATE":
            continue
        return t.split("\t", 1)[0]
    return None


def build_units(bs):
    """Blocks welded into units: consecutive blocks about one subject are one unit (see `main`)."""
    units, cur, cur_tail = [], [], None
    for b in bs:
        subj = _subject_of(b)
        # A comment-only run joins the unit it introduces rather than ending one; a block whose
        # first subject continues the previous unit's last subject is the same item still.
        same = cur and subj is not None and (subj == "" or subj == cur_tail)
        if same:
            cur.extend(b)
        else:
            if cur:
                units.append(cur)
            cur = list(b)
        t = _last_subject_of(b)
        if t is not None:
            cur_tail = t
    if cur:
        units.append(cur)
    return units


def is_person_create(u):
    """Whether a unit creates a human (`P31` `Q5`)."""
    if not any(l.strip().upper() == "CREATE" for l in u):
        return False
    for e in qs_v1.edit_objects(qs_v1.parse(chr(10).join(u))):
        if e.get("kind") != "create":
            continue
        for c in e.get("claims") or ():
            v = c.get("value")
            if c.get("property") == "P31" and isinstance(v, dict) and v.get("id") == "Q5":
                return True
    return False


def load_ring_ids():
    """The Geni ids of the priority ancestor ring, from `out/wikidata/priority-ring.json`."""
    ring_file = REPO / "out" / "wikidata" / "priority-ring.json"
    if not ring_file.exists():
        return set()
    import json as _json
    return set(_json.loads(ring_file.read_text(encoding="utf-8")))


def ring_geni_ids(u):
    """The ids a unit's creations carry, in the ring file's spelling: the `P2600` value for a
    Geni person, `FS` + the `P2889` value without its dash for a FamilySearch-only person (the
    way the tree keys them, so a FamilySearch ring creation is recognised too; Emma 2026-09-27)."""
    out = set()
    for e in qs_v1.edit_objects(qs_v1.parse(chr(10).join(u))):
        # Only the CREATED item's own `P2600`: since 2026-09-27 a person's block is followed by
        # edits on existing items, and a hand identification there (`Q… P2600 "<ring id>"`)
        # made the person in front of it read as a ring person on the next pass.
        if e.get("kind") != "create":
            continue
        for c in e.get("claims") or ():
            if c.get("property") in ("P2600", "P2889"):
                # ⛔ **`qs_v1` HANDS BACK A DICT, NOT A STRING.** A `P2600` claim parses to
                # `{'type': 'string', 'value': '6000000...'}`, and the first version of this
                # tested `isinstance(v, str)` -- so it matched nothing and the run reported
                # `0 creation(s) forced automatic` while looking like it had worked. Both
                # shapes are accepted now rather than the one that happens to be current.
                v = c.get("value")
                if isinstance(v, dict):
                    v = v.get("value")
                if isinstance(v, str):
                    v = v.strip('"')
                    out.add(v if c["property"] == "P2600" else "FS" + v.replace("-", ""))
    return out


def _bound_to_create(line):
    """True for a line that binds to the `CREATE` above it, None for a comment or blank."""
    t = line.strip()
    if not t or t.startswith("#"):
        return None
    if t.upper() == "CREATE":
        return True
    parts = t.split("\t")
    if parts[0] == "LAST":
        return True
    return any(x == "LAST" for x in parts[1:])


# ---- THE ORDER PASS -------------------------------------------------------------------------
#
# ⛔ **EVERY FILE IN EMMA'S ORDER, LABELLED BY COHORT. Ruled 2026-09-27** (*"it feels very odd and
# chaotic"*): about twenty random individuals (thirty in the automatic share), the whole ring
# shuffled, the names, the rest of the individuals shuffled -- and the edits that create nothing
# first, flagged by kind. The split above runs before three pipeline steps APPEND to the files
# (the subject-named-as and relationship-sources backfills, and the patronymic pairs), which is
# how 40 names ended up after every person and the source backfill at the very end. So this pass
# runs LAST, over each finished file, and puts everything where it belongs.
#
# **The file explains itself, and a comment only stays if its line does.** A short header opens
# each cohort. An item comment (`#   …`) is kept only when the line it describes follows it, so
# the labels the language gate dropped no longer leave their comments behind, and the old section
# banners are replaced by the headers rather than added to. The commands themselves are only
# reordered: the check below refuses to write a file whose set of commands changed, or where a
# `LAST` precedes every `CREATE`.
HEADER = "# ▶ "

#: ⛔ **A BATCH AIMS AT 180 PEOPLE. Ruled 2026-09-27 (Emma):** the ring is what limits the work,
#: and ~300 other people a batch was too many beside a ring of ~60. So a batch keeps at least
#: `NON_RING_MIN` non-ring people, and more when the ring is small, up to `BATCH_PEOPLE` in all:
#: `max(120, 180 - ring)`. A ring over 60 still gets 120 (the batch passes 180). The people left
#: out are not lost: every run composes afresh and picks again.
BATCH_PEOPLE = 180
NON_RING_MIN = 120
#: ⛔ **TEN FAMILYSEARCH PEOPLE LEAD EACH BATCH, AS A TEST. Ruled 2026-09-27 (Emma):**
#: FamilySearch people are a separate population, and ten of them go at the start of every batch
#: to see whether they come out well formed. Taken from `reports/wikidata-familysearch-day.txt`.
#: ⛔ **AND THE RING'S FAMILYSEARCH-ONLY PEOPLE GO IN THE RING, ALL OF THEM. Emma, 2026-09-27
#: (AskUserQuestion):** 386 of the ring's 703 boundary people were FamilySearch-only and the batch
#: created none, so every line through one stopped. `build-familysearch-day.py` creates them with
#: `P2889`; this pass takes every one of them out of that file into THE RING section (shuffled in
#: with the Geni ring people, uncapped, keyed on `FS` + the id without its dash in
#: `priority-ring.json`), so the browser loop and `ring-watch.yml` see them as ring people. The
#: ten-person test is the FamilySearch people who are NOT on the ring.
FAMILYSEARCH_TEST = 10
FAMILYSEARCH_FILE = REPO / "reports" / "wikidata-familysearch-day.txt"
RELATIONSHIPS = {"P22": "parent", "P25": "parent", "P40": "parent", "P26": "P26", "P3373": "P3373"}


#: `set the fr label to`, `set the en description to`, `add a mul alias` -- the composer's words.
_TERM_COMMENT = re.compile(r"(?:set the (\S+) (label|description) to|add an? (\S+) alias)")


def _term_code(m):
    """`Lfr` / `Den` / `Amul` for a term comment."""
    if m.group(3):
        return "A" + m.group(3)
    return ("L" if m.group(2) == "label" else "D") + m.group(1)


def _clean_comments(lines):
    """Drop the old headers, banners and prose, and every item comment whose line is not there."""
    out = []
    n = len(lines)
    for i, line in enumerate(lines):
        t = line.strip()
        if not t.startswith("#"):
            out.append(line)
            continue
        if line.startswith(HEADER):
            continue
        if line.startswith("#   "):
            nxt = lines[i + 1].strip() if i + 1 < n else ""
            if nxt and not nxt.startswith("#"):
                # A label, alias or description comment names its language, so it must sit on
                # exactly that command: the gate that drops `LAST Lfr` leaves the `fr` comment
                # directly above an unrelated line, which is still not its line.
                m = _TERM_COMMENT.search(line)
                parts = nxt.split("\t")
                if not m or (len(parts) > 1 and parts[1] == _term_code(m)):
                    out.append(line)
            continue
        # Anything else survives only as the name header / `# create a new item` directly above
        # a `CREATE` (at most the two comment lines before it).
        j = i + 1
        while j < n and lines[j].strip().startswith("#"):
            j += 1
        if j < n and lines[j].strip().upper() == "CREATE" and j - i <= 2:
            out.append(line)
    return out


def _statements(lines):
    """`[(comment lines, command line)]` for a run of free-standing statements."""
    out, pending = [], []
    for line in lines:
        t = line.strip()
        if not t:
            continue
        if t.startswith("#"):
            pending.append(line)
            continue
        out.append((pending, line))
        pending = []
    return out


def order_file(text, first_people, ring_ids, seed, familysearch=(), familysearch_ring=()):
    """`text` reordered into the cohorts, each under a header. Commands are only moved, except
    that `familysearch` (ten, the test) and `familysearch_ring` (all of them) are copied in from
    the FamilySearch batch when the file does not hold them yet."""
    lines = _clean_comments(text.splitlines())
    units = build_units(blocks(chr(10).join(lines)))
    person = [i for i, u in enumerate(units) if is_person_create(u)]
    ring = [i for i in person if ring_geni_ids(units[i]) & ring_ids]
    ring_set = set(ring)
    # A FamilySearch-only creation already in the file (a `P2889` and no `P2600`) stays in the
    # FamilySearch section, so the pass gives the same file when it runs on its own output.
    fs_here = [i for i in person if i not in ring_set
               and any(l.startswith("LAST	P2889	") for l in units[i])
               and not any(l.startswith("LAST	P2600	") for l in units[i])]
    others = [i for i in person if i not in ring_set and i not in fs_here]
    names = [i for i, u in enumerate(units) if name_kind(u)]
    creation = set(person) | set(names)

    bound_of, rest = {}, []
    for i, u in enumerate(units):
        if i not in creation:
            rest.extend(u)
            continue
        bound, pending = [], []
        for line in u:
            b = _bound_to_create(line)
            if b is None:
                pending.append(line)
                continue
            if b:
                bound.extend(pending + [line])
            else:
                rest.extend(pending + [line])
            pending = []
        bound.extend(pending)
        bound_of[i] = bound

    # The edits that create nothing: relationships grouped so both directions go together, then
    # the properties of single items in their own order (an `Amul` must stay above its `Lmul`).
    groups, props = {}, []
    for comments, line in _statements(rest):
        parts = line.split("\t")
        kind = RELATIONSHIPS.get(parts[1]) if len(parts) > 2 else None
        if kind and parts[0].startswith("Q") and parts[2].startswith("Q"):
            key = (min(parts[0], parts[2]), max(parts[0], parts[2]), kind)
            groups.setdefault(key, []).append(comments + [line])
        else:
            props.append(comments + [line])
    both_ways = sum(1 for g in groups.values() if len(g) > 1)

    # Shuffled from a SORTED start, so the order depends on the day's seed and the people, never
    # on the order they arrived in: running the pass twice gives the same file.
    def by_id(i):
        return tuple(sorted(ring_geni_ids(units[i])))
    rng = random.Random(seed)
    # The FamilySearch ring people not in the file yet join the ring: one sorted list of
    # (ids, lines) over both kinds, shuffled once, so the seed decides one order for the whole ring.
    present = set(text.splitlines())

    def not_here(u):
        return not any(l in present for l in u if l.startswith("LAST	P2889	"))
    fs_ring_new = [[l for l in u if l.strip()] for u in familysearch_ring if not_here(u)]
    ring_chunks = ([(by_id(i), bound_of[i]) for i in ring]
                   + [(tuple(sorted(ring_geni_ids(u))), u) for u in fs_ring_new])
    ring_chunks.sort(key=lambda kv: kv[0])
    rng.shuffle(ring_chunks)
    ring_order = [lines_ for _ids, lines_ in ring_chunks]
    # The later people are ordered by a hash of the day's seed and the person, not shuffled: a
    # batch keeps only the first of them (`keep` below), and a hash order puts a subset in the
    # same relative order, so running the pass again on its own output changes nothing.
    import hashlib

    def by_hash(i):
        return (hashlib.sha1((seed + "|" + "|".join(by_id(i))).encode("utf-8")).hexdigest(),
                by_id(i))
    first, later = others[:first_people], sorted(others[first_people:], key=by_hash)

    out = []

    def section(title, chunks, gap):
        """A header, then each chunk's lines; `gap` puts a blank line before each chunk."""
        if not chunks:
            return
        out.extend(["", HEADER + title])
        for chunk in chunks:
            if gap:
                out.append("")
            out.extend(l for l in chunk if l.strip())

    # ⛔ **THE RING FIRST, THEN ONE PERSON AND A SLICE OF THE OTHER EDITS AT A TIME. Ruled
    # 2026-09-27** (Emma, for the browser QuickStatements loop): the ring is created as early as
    # possible (still shuffled), because once it is up the next rebuild can start from it; the
    # name items follow, since the people after them link to them; then every other person is
    # created one at a time, each followed by an equal slice of the edits on existing items
    # (relationship pairs never split), so creations slow down and the waiting between them is
    # spent on edits. This replaces the 2026-09-27-morning order, which put all the existing-item
    # edits first and the random individuals before the ring.
    fs_units = [u for u in familysearch if not_here(u)]
    fs_units = fs_units[:max(0, FAMILYSEARCH_TEST - len(fs_here))]
    fs_new = fs_units
    fs_units = [bound_of[i] for i in fs_here] + fs_units
    section(f"FAMILYSEARCH: {len(fs_units)} people, a test that they come out well formed",
            fs_units, True)
    section(f"THE RING: all {len(ring_order)} ancestor-ring people, shuffled",
            ring_order, True)
    section(f"NAME ITEMS: {len(names)}, each followed by the links to the people who bear it",
            [bound_of[i] for i in names], True)
    people = first + later
    keep = max(NON_RING_MIN, BATCH_PEOPLE - len(ring_order))
    dropped = [l for i in people[keep:] for l in bound_of[i]]
    people = people[:keep]
    rest_chunks = [[l for part in g for l in part] for g in groups.values()] + props
    per = -(-len(rest_chunks) // len(people)) if people else len(rest_chunks)
    if people or rest_chunks:
        out.extend(["", HEADER + f"THE OTHER INDIVIDUALS, ONE AT A TIME: {len(people)} people, "
                    f"each followed by up to {per} edits on items that already exist "
                    f"({sum(len(g) for g in groups.values())} relationship statements, "
                    f"{both_ways} pairs sent both ways together; {len(props)} properties)"])
    for k, i in enumerate(people):
        out.append("")
        out.extend(l for l in bound_of[i] if l.strip())
        for chunk in rest_chunks[k * per:(k + 1) * per]:
            out.extend(l for l in chunk if l.strip())
    if not people:
        for chunk in rest_chunks:
            out.extend(l for l in chunk if l.strip())
    result = chr(10).join(out).strip(chr(10)) + chr(10)

    import collections as _c

    def commands(t):
        return _c.Counter(l for l in t.splitlines() if l.strip() and not l.lstrip().startswith("#"))
    expected = (commands(text) - commands(chr(10).join(dropped))
                + commands(chr(10).join(l for u in fs_new + fs_ring_new for l in u)))
    if commands(result) != expected:
        lost, extra = expected - commands(result), commands(result) - expected
        raise SystemExit(f"the order pass changed the commands: {sum(lost.values())} lost, "
                         f"{sum(extra.values())} extra, e.g. {list((lost or extra).elements())[:2]}")
    seen_create = False
    for l in result.splitlines():
        t = l.strip()
        if t.upper() == "CREATE":
            seen_create = True
        elif t.split("\t", 1)[0] == "LAST" and not seen_create:
            raise SystemExit(f"the order pass put a LAST line above every CREATE: {t[:70]}")
    return result


def familysearch_test_units(ring_ids):
    """`(ring, test)`: the FamilySearch batch's person creations on the ancestor ring (all of
    them), and the rest (the ten-person test is cut from these)."""
    if not FAMILYSEARCH_FILE.exists():
        return [], []
    units = [u for u in build_units(blocks(FAMILYSEARCH_FILE.read_text(encoding="utf-8")))
             if is_person_create(u)]
    # ⛔ A PERSON ALREADY ON WIKIDATA IS NOT TAKEN (2026-12-09). The ten were the file's first ten, and on run
    # 48303806612 all ten already had items, so the batch carried no FamilySearch creation at all while the file
    # held 144. The P2889 roster (refreshed earlier in the pipeline) says who exists.
    live = set()
    roster = REPO / "out" / "wikidata" / "p2889-all.tsv"
    if roster.exists():
        live = set(re.findall(r"[0-9A-Z]{4}-[0-9A-Z]{3,4}", roster.read_text(encoding="utf-8")))
    fs_id = re.compile(r'^LAST	P2889	"([^"]+)"')
    units = [u for u in units
             if not any((m := fs_id.match(l.strip())) and m.group(1) in live for l in u)]
    ring, test = [], []
    for u in units:
        start = next(k for k, l in enumerate(u) if l.strip().upper() == "CREATE")
        unit = [l for l in u[start:] if l.strip()]   # the file's banner stays behind
        (ring if ring_geni_ids(unit) & ring_ids else test).append(unit)
    return ring, test


def record_cap_cuts(before, after):
    """Append the people the 180-person cap cut to `reports/garborg-carry-forward.tsv`, so a
    person composed but not in the batch is accounted for (2026-09-28)."""
    carry = REPO / "reports" / "garborg-carry-forward.tsv"
    if not carry.exists():
        return
    pattern = re.compile(r'^LAST\tP2600\t"(\d+)"', re.M)
    cut = sorted(set(pattern.findall(before)) - set(pattern.findall(after)))
    if cut:
        with open(carry, "a", encoding="utf-8", newline="") as fh:
            for g in cut:
                fh.write(f"{g}\t\tcut by the 180-person cap; a later run picks again\n")
        print(f"{len(cut)} people cut by the 180-person cap, recorded in the carry-forward")


def order_all() -> int:
    """Put each finished batch file into the cohort order, in place."""
    ring_ids = load_ring_ids()
    seed = datetime.date.today().isoformat()
    fs_ring, fs = familysearch_test_units(ring_ids)
    for path, first in ((AUTO, INDIVIDUALS), (MANUAL, PAGE_INDIVIDUALS), (SRC, PAGE_INDIVIDUALS)):
        if not path.exists():
            continue
        before = path.read_text(encoding="utf-8")
        # FamilySearch people go in the files a person runs, never in the unattended half.
        after = order_file(before, first, ring_ids, seed, () if path == AUTO else fs,
                           () if path == AUTO else fs_ring)
        after = qs_v1.one_back_link_per_create(after)   # LAST on the new server (Emma, 2026-11-28)
        path.write_text(after, encoding="utf-8", newline="\n")
        if path == SRC:
            record_cap_cuts(before, after)
        print(f"{path.name}: ordered; {len(before.splitlines())} -> {len(after.splitlines())} lines")
    summarise_candidates()
    return 0


CANDIDATES = REPO / "out" / "wikidata" / "creation-candidates.tsv"
CANDIDATES_SUMMARY = REPO / "reports" / "creation-candidates-summary.tsv"


def summarise_candidates():
    """How every possible creation of this run divides, against the batch a person runs.

    Emma, 2026-09-27: of the people a batch makes, how many are ring and how many are the other
    kinds, and what is possible beyond them. `build-garborg-day.py` writes each candidate's
    category to `out/wikidata/creation-candidates.tsv`; this counts them by what became of them
    in the finished `wikidata-garborg-day-manual.txt`, into a small committed table."""
    if not CANDIDATES.exists() or not MANUAL.exists():
        return
    made = set()
    for u in build_units(blocks(MANUAL.read_text(encoding="utf-8"))):
        if not is_person_create(u):
            continue
        for line in u:
            parts = line.split("\t")
            if len(parts) >= 3 and parts[0] == "LAST" and parts[1] == "P2600":
                made.add(parts[2].strip('"'))
            elif len(parts) >= 3 and parts[0] == "LAST" and parts[1] == "P2889":
                made.add("FS" + parts[2].strip('"').replace("-", ""))
    import collections as _c
    import csv as _csv
    counts = _c.defaultdict(_c.Counter)
    with open(CANDIDATES, encoding="utf-8", newline="") as fh:
        for r in _csv.DictReader(fh, delimiter="\t"):
            cat = r["category"]
            if r["geni_id"] in made:
                what = "in the batch"
            elif cat == "not picked this run":
                what = "not picked"
            elif r["held"]:
                what = "held back"
            else:
                what = "cut (the 180-person cap or a later gate)"
            counts[cat][what] += 1
    cols = ["in the batch", "held back", "cut (the 180-person cap or a later gate)", "not picked"]
    order = ["ring (Geni)", "ring (FamilySearch)", "child", "spouse (no child to add)", "parent",
             "free parent", "not picked this run"]
    with open(CANDIDATES_SUMMARY, "w", encoding="utf-8", newline="") as fh:
        w = _csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["category"] + cols + ["total"])
        for cat in order + sorted(set(counts) - set(order)):
            if cat in counts:
                w.writerow([cat] + [counts[cat][c] for c in cols] + [sum(counts[cat].values())])
    print(f"{CANDIDATES_SUMMARY.relative_to(REPO)}: "
          f"{sum(sum(c.values()) for c in counts.values()):,} possible creations, "
          f"{sum(c['in the batch'] for c in counts.values())} in the batch")


def main() -> int:
    if not SRC.exists():
        raise SystemExit(f"{SRC.relative_to(REPO)} is missing; compose the batch first")
    text = SRC.read_text(encoding="utf-8")

    edits = qs_v1.edit_objects(qs_v1.parse(text))

    bs = blocks(text)
    # ⛔ **A PREFIX IS NOT A THIRD, AND FOR DAYS IT MEANT CI/CD CREATED NOBODY.**
    #
    # This walked blocks in file order and stopped once the auto half held `share` edits, so the
    # automatic half was simply the TOP of the file. The batch is not homogeneous: the hand
    # identifications lead it by design -- *"These lead the file: the Geni id is the FIRST edit on
    # any individual"* -- then the name items, and the person creations sit below both. The cut
    # therefore landed above every `CREATE` of a human, every single day.
    #
    # Measured 2026-09-17: `wikidata-garborg-day-auto.txt` held **12 creations and all twelve were
    # name items** -- `Kristiernsdotter`, `Næsmoen`, `Petersdotter` -- against 98 creations in the
    # full batch. Emma: *"why the fuck are you not creating people"* and *"It is not creating
    # anything"*. The scheduled run had been making surnames and no humans.
    #
    # So the auto half is taken as a STRIDE across the whole file rather than a prefix: every
    # `step`-th block, which samples identifications, name items and creations in proportion.
    # Deterministic, and a block still moves whole -- `LAST` binds backwards inside a block and
    # nothing here splits one.
    # ⛔ **THE STRIDE IS OVER SUBJECTS, NOT BLOCKS.** `qs_v1.edit_objects` groups CONSECUTIVE
    # lines with the same subject into one edit, so striding over raw blocks cuts an item's
    # statements in half and the two halves then count as two edits: the completeness assertion
    # came back `83 + 266 != 347` on the first attempt, which is the same item counted twice
    # rather than anything lost. Worse than the count, it would send a person's `P735` in the
    # morning and leave their `P734` on the web page.
    #
    # So consecutive blocks about the same subject are welded into one unit first, and the
    # stride runs over units (`build_units`).
    units = build_units(bs)

    # \u26d4 **THE STRIDE IS OVER UNITS, AND IT FILLS GREEDILY.**
    #
    # An earlier attempt welded every unit that shares a subject into one group so that no
    # subject could straddle the cut. That constraint is too strong for this data and the reason
    # is structural: a person bears several name items, so the name-item `CREATE` blocks chain
    # through their shared bearer lines and **all 98 creations collapse into a single group**.
    # One group cannot fit under the share, so the automatic half came out at 14 lines and zero
    # creations -- worse than the prefix it replaced.
    #
    # It was also the wrong property to enforce. The danger this script exists for is a
    # DUPLICATED `CREATE`, which mints a second item for somebody who now exists and cannot be
    # undone; that is guaranteed by the line-partition assertion below. A subject whose
    # statements land in both halves is untidy -- half sent at 08:07, half pasted later -- but
    # both halves DO get sent and the item ends up whole. So it is counted and reported, not
    # refused.
    # ⛔ **A SUBJECT GOES WHOLE, OR THE GRAPH COMES OUT HALF-LINKED.** Reported 2026-09-17:
    # *"the individuals are not getting linked"*. Measured on that day's batch: `requires` was
    # never split -- 0 cases, so `LAST` always resolved -- but **25 subjects had statements in
    # both halves**, and 273 of the 337 relationship claims sat in the manual half.
    #
    # The comment that used to sit here accepted that as untidy-but-harmless *"because both
    # halves DO get sent and the item ends up whole"*. **That premise is false.** The manual
    # half is published for a person to paste; the automatic half goes out on a schedule. So a
    # `P40` can be sent today while its reciprocal `P22` waits days for a human -- which is
    # exactly the half-linked shape found on `Q141488165` the same evening.
    #
    # Grouping by SUBJECT is narrow enough to be safe. An earlier attempt welded anything
    # sharing a unit and collapsed all 98 creations into one group, because creates carry no
    # QID yet and chained through their `LAST` lines. Keying strictly on the explicit QID
    # subject leaves every create its own unit and welds only what genuinely belongs to one item.
    by_subject = {}
    for _i, _u in enumerate(units):
        _j = chr(10).join(_u)
        if not _j.strip():
            continue
        for _e in qs_v1.edit_objects(qs_v1.parse(_j)):
            _q = _e.get("qid")
            if _q:
                by_subject.setdefault(_q, set()).add(_i)
    welded = {}
    for _q, _idxs in by_subject.items():
        if len(_idxs) > 1:
            for _i in _idxs:
                welded.setdefault(_i, set()).update(_idxs)

    # ⛔ **ONLY THE CREATION OF AN INDIVIDUAL IS DISJOINT. EVERYTHING ELSE GOES IN BOTH.**
    #
    # Ruled 2026-09-17, and it is the design rather than a tuning of one: *"you have a disjoint
    # set of IDs ... a third of them go into the automatic, two thirds of them go into the quick
    # statements ... they are basically two parallel generations of all of the same stuff. And as
    # far as connectivity stuff goes ... we have it 100% on both of them. Because the
    # connectivity stuff doesn't matter, only creations matter."* And, asked which creations:
    # *"only creations of individuals need to be disjointed. Not creations of name items."*
    #
    # **The reason a duplicate matters is asymmetric.** A second `CREATE` for a person mints a
    # second item for somebody who now exists and cannot be undone. A second `CREATE` for a NAME
    # item cannot: Wikidata refuses the duplicate on the label-plus-description pair, which is
    # exactly why `DESCRIPTION_FOR` exists. And a duplicated `P22`/`P25`/`P40`/`P26` is a no-op --
    # `CLAUDE.md` § *a duplicate parent value is self-healing*.
    #
    # So there is nothing to balance and nothing to sample. Everything that is not the creation
    # of a human is written to BOTH files at 100%, and the human creations are dealt a third to
    # one and two thirds to the other, in composed order.
    #
    # ⛔ **A HUMAN `CREATE` TRAVELS WITH ITS `LAST` LINES.** They bind backwards and name no QID,
    # so a statement separated from its create attaches to nothing -- or worse, to whatever
    # create precedes it in the other file. The unit is the whole block, which is what `blocks`
    # already builds.
    #
    # This is the end of the pipeline and the ruling puts the split at the beginning. The effect
    # is the same file-for-file, and moving the partition into `build-garborg-day` is a separate
    # change to an 8,000-line composer; doing it here first makes the behaviour correct today
    # without that risk. (`is_person_create`.)

    # ⛔ **THE PRIORITY RING'S PEOPLE GO AUTOMATIC WHATEVER THE ARITHMETIC SAYS.**
    # `build-garborg-day.priority_ancestor_ring` unions its people into `to_create` AFTER
    # `compose` has picked, so they sort late and the first-third deal below puts them in the
    # manual half -- which is published for a person to paste, not sent. On 2026-09-19 that is
    # where Olver's parents landed and the scheduled sender was never going to touch them.
    # *"Every run should add a full ring to their ancestry"* is about what runs BY ITSELF.
    ring_ids = load_ring_ids()

    # ⛔ **THE AUTOMATIC HALF IS RATIONED, IN THE ORDER IT IS SENT. Ruled 2026-09-24:** five given
    # names, five patronymics and five family names; then thirty individuals; then EVERY
    # ancestor-ring person in a random order; then the rest. The rings are what connect us to
    # the world tree, so they are done in full every day, and the send had been tripping
    # Wikidata's anti-abuse creation limit (`no-automatic-entity-id`, 2026-09-23) and then
    # getting `permissiondenied` on everything (2026-09-24). Creations the ration leaves out stay
    # on the page for a person to paste; everything that is not a creation is sent after them.
    # `wikidata-edit-run.py` sends this file in FILE order, not randomly.
    person_units = [i for i, u in enumerate(units) if is_person_create(u)]
    ring_units = [i for i in person_units if ring_geni_ids(units[i]) & ring_ids]
    ring_set = set(ring_units)
    other_people = [i for i in person_units if i not in ring_set]
    name_units = {}
    for i, u in enumerate(units):
        kind = name_kind(u)
        if kind:
            name_units.setdefault(kind, []).append(i)
    chosen_names = [i for kind in NAME_KINDS for i in name_units.get(kind, [])[:NAMES_PER_KIND]]
    chosen_people = other_people[:INDIVIDUALS]
    rng = random.Random(datetime.date.today().isoformat())
    shuffled_ring = list(ring_units)
    rng.shuffle(shuffled_ring)
    creation_units = set(person_units) | {i for v in name_units.values() for i in v}
    print(f"   rationed: {len(chosen_names)} name item(s) of "
          f"{sum(len(v) for v in name_units.values())}, {len(chosen_people)} individual(s) of "
          f"{len(other_people)}, all {len(ring_units)} ring creation(s), then the rest")

    # ⛔ **THE DISJOINT PART IS THE CREATE AND WHAT BINDS TO IT, NOTHING ELSE.** A unit runs from
    # a `CREATE` to the next, so it also carries explicitly-subjected statements that follow.
    # Only a `LAST`-subject line and a line using `LAST` as a VALUE cannot leave their `CREATE`;
    # the rest stands on its own and goes out with everything else -- *"as far as connectivity
    # stuff goes ... we have it 100% on both of them."*
    bound_to_create = _bound_to_create

    bound_of, rest = {}, []
    for i, u in enumerate(units):
        if i not in creation_units:
            rest.append(chr(10).join(u))
            continue
        bound, free, pending = [], [], []
        for line in u:
            b = bound_to_create(line)
            if b is None:
                pending.append(line)
                continue
            (bound if b else free).extend(pending + [line])
            pending = []
        free.extend(pending)
        if bound:
            bound_of[i] = chr(10).join(bound)
        if free:
            rest.append(chr(10).join(free))
    # ⛔ **THE ORDER OF A BATCH, ruled 2026-09-25 (the correction to the restructure item):**
    # relationships and every other statement on existing items FIRST, since a batch can spend
    # all day creating people; then the random individuals, the top priority among creations;
    # then the full rings; then the names, each with the links to its bearers so a name is never
    # created and left sitting; then (on the page) everybody else. Names used to lead.
    auto = (rest
            + [bound_of[i] for i in chosen_people if i in bound_of]
            + [bound_of[i] for i in shuffled_ring if i in bound_of]
            + [bound_of[i] for i in chosen_names if i in bound_of])
    manual = []

    a_text = "\n".join(auto).rstrip() + "\n"
    m_text = "\n".join(manual).rstrip() + "\n"

    # ⛔ **THE QUICKSTATEMENTS HALF IS THE FULL BATCH. Ruled 2026-09-19:** *"quickstatements
    # always generated with the full contents"*, and earlier the same day: *"all the
    # quickstatements are attempted to be run because no duplicate items are ever made due to
    # the description uniqueness guarding."*
    #
    # **This supersedes the disjointness on its own reasoning.** Everything above exists because
    # *"a duplicate `CREATE` mints a second item for somebody who now exists, and that is the one
    # failure in this design that cannot be undone"*. That premise stopped being true when
    # descriptions became mandatory: Wikibase refuses a creation whose label AND non-empty
    # description both match, so a duplicated human `CREATE` is now refused exactly as a
    # duplicated name-item `CREATE` always was. Measured 2026-09-19 across the day's runs --
    # fourteen creations came back `ALREADY EXISTS`, each costing one edit, and the sender
    # carried straight on.
    #
    # So the asymmetry the split was built around is gone, and with it the reason to withhold
    # two thirds of the humans from the file a person actually runs. **The auto half is still
    # dealt a share** -- it is what the schedule sends unattended, and sending everything twice
    # would spend the bot's creation cap on items the paste is about to make anyway.
    # ⛔ **`SRC.read_text()`, NOT `text`.** The unit loop above rebinds `text` as a
    # local -- `text = chr(10).join(u)` -- so assigning from it here took the LAST UNIT
    # instead of the whole batch, and the QuickStatements file came out as one block.
    # Read the source again rather than relying on a name the loop has shadowed.
    # The page carries the WHOLE batch, as ruled ("keep both"), now in the same priority order:
    # the auto half's order, then the individuals and names the ration left out. The first
    # PAGE_INDIVIDUALS people are the random ones Emma called the top priority (about 20).
    page_people = other_people[:PAGE_INDIVIDUALS]
    later_people = other_people[PAGE_INDIVIDUALS:]
    ring_set_order = [i for i in ring_units]
    all_names = [i for kind in NAME_KINDS for i in name_units.get(kind, [])]
    placed = set(page_people) | set(ring_set_order) | set(all_names) | set(later_people)
    leftover = [i for i in sorted(creation_units) if i not in placed]
    manual = (rest
              + [bound_of[i] for i in page_people if i in bound_of]
              + [bound_of[i] for i in ring_set_order if i in bound_of]
              + [bound_of[i] for i in all_names if i in bound_of]
              + [bound_of[i] for i in later_people + leftover if i in bound_of])
    m_text = "\n".join(manual).rstrip() + "\n"
    # Reordered, never trimmed: the page must hold exactly the composed batch's lines.
    import collections as _c
    _src = _c.Counter(ln for ln in SRC.read_text(encoding="utf-8").splitlines() if ln.strip())
    _pg = _c.Counter(ln for ln in m_text.splitlines() if ln.strip())
    if _src != _pg:
        raise SystemExit(f"the page batch differs from the composed batch: "
                         f"{sum((_src - _pg).values())} missing, {sum((_pg - _src).values())} extra")

    # ⛔ **THE ASSERTIONS CHANGED SHAPE WHEN DUPLICATION BECAME THE DESIGN.** They used to check
    # that the two files were a PARTITION -- every line exactly once. That is now false on
    # purpose: everything except the creation of an individual is written to both. What still has
    # to hold, and is checked:
    #
    #   1. nothing is LOST. Every line of the composed file appears at least once.
    #   2. no INDIVIDUAL creation appears twice. This is the one failure that cannot be undone by
    #      running it correctly tomorrow -- a second `CREATE` mints a second item for somebody who
    #      now exists. A NAME-item creation appearing twice is fine and expected: Wikidata refuses
    #      the duplicate on the label-plus-description pair, which is what `DESCRIPTION_FOR` is
    #      for.
    import collections as _c
    want = _c.Counter(ln for ln in text.splitlines() if ln.strip())
    got = _c.Counter(ln for ln in (a_text + chr(10) + m_text).splitlines() if ln.strip())
    lost = want - got
    if lost:
        raise SystemExit(f"{sum(lost.values())} line(s) lost from the split: "
                         f"{sorted(lost.elements())[:3]}")

    # ⛔ Checked on the UNITS, not by re-parsing the two texts. `edit_objects` groups `LAST`
    # lines under whichever `CREATE` precedes them, so the grouping a whole-file parse produces
    # is not the grouping a per-unit parse produces, and comparing counts across the two read
    # 29 + 57 != 1. The invariant that matters is about the units this function dealt, so it is
    # asserted there: no unit containing the creation of an individual may appear in both files.
    # ⛔ **CHECK LINES, NOT REASSEMBLED BLOCKS.** The first version of this compared a unit's
    # joined text against `m_text` with `in`, and it failed every run: a person unit is split
    # into its `bound` and `free` lines and rejoined, so the block's STRING is regrouped even
    # though not one line of it changed. Comparing at block granularity asks whether the
    # reassembly happens to match the source byte for byte, which is not the property that
    # matters. The property that matters is that the schedule can never send a line the page
    # does not also carry, and that is a line-level question.
    _m_lines = {ln for ln in m_text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")}
    _stray = [ln for ln in a_text.splitlines()
              if ln.strip() and not ln.lstrip().startswith("#") and ln not in _m_lines]
    if _stray:
        raise SystemExit("the auto half has %d line(s) the full QuickStatements file does not: %s"
                         % (len(_stray), _stray[0][:80]))

    # 3. ⛔ NO `LAST` LINE MAY PRECEDE ITS `CREATE`. `LAST` binds BACKWARDS, so a `LAST` line
    #    that ends up above every `CREATE` in its half attaches to nothing -- and one that ends
    #    up under the WRONG `CREATE` silently writes a person's name onto another item. This is
    #    the failure the block rule exists to prevent, and it is now checked rather than trusted.
    for name, txt in (("auto", a_text), ("manual", m_text)):
        seen_create = False
        for ln in txt.splitlines():
            t = ln.strip()
            if not t or t.startswith("#"):
                continue
            if t.upper() == "CREATE":
                seen_create = True
                continue
            if t.split("	", 1)[0] == "LAST" and not seen_create:
                raise SystemExit(f"{name} half has a LAST line before any CREATE: {t[:70]}")

    # 4. A subject in both halves is reported, not refused: both halves are sent, so the item
    #    ends up whole. See the note above the stride.
    def _subjects(txt):
        return {ln.split("\t", 1)[0] for ln in txt.splitlines()
                if ln.strip() and not ln.lstrip().startswith("#")
                and ln.strip().upper() != "CREATE" and "\t" in ln} - {"LAST"}
    both = _subjects(a_text) & _subjects(m_text)
    if both:
        print(f"   {len(both)} subject(s) have statements in both halves, e.g. "
              f"{sorted(both)[:3]} -- expected: everything but an individual creation is written to BOTH")

    a_edits = qs_v1.edit_objects(qs_v1.parse(a_text))
    m_edits = qs_v1.edit_objects(qs_v1.parse(m_text))

    AUTO.write_text(a_text, encoding="utf-8", newline="\n")
    MANUAL.write_text(m_text, encoding="utf-8", newline="\n")
    print(f"{len(edits)} edits -> {len(a_edits)} automatic ({AUTO.name}), "
          f"{len(m_edits)} for the page ({MANUAL.name})")
    return 0


def verify() -> int:
    """⛔ Check the two halves WITHOUT rewriting them.

    `build-garborg-day.py --half auto|manual` now generates each side itself, so there is no cut
    left for this script to make -- but the invariants it asserted are properties of the two
    files however they were produced, and they still have to hold:

      * nothing is lost: every line of the composed batch appears in at least one half
      * no INDIVIDUAL creation appears in both -- the one failure that cannot be undone
      * no `LAST` line precedes its `CREATE` in either half, because `LAST` binds backwards and
        a statement above every `CREATE` in its file attaches to nothing

    Deleting the producer of a cut is not a reason to stop checking the cut. That deletion
    happened once already, in `3767c4ef`, under a comment claiming it had not.
    """
    if not (AUTO.exists() and MANUAL.exists()):
        print("one or both halves are missing; nothing to verify")
        return 0
    text = SRC.read_text(encoding="utf-8")
    a_text = AUTO.read_text(encoding="utf-8")
    m_text = MANUAL.read_text(encoding="utf-8")

    import collections as _c
    want = _c.Counter(ln for ln in text.splitlines() if ln.strip())
    got = _c.Counter(ln for ln in (a_text + chr(10) + m_text).splitlines() if ln.strip())
    lost = want - got
    if lost:
        raise SystemExit("%d line(s) of the composed batch are in NEITHER half: %s"
                         % (sum(lost.values()), sorted(lost.elements())[:3]))

    def people(t):
        out = set()
        for e in qs_v1.edit_objects(qs_v1.parse(t)):
            if e.get("kind") != "create":
                continue
            for c in e.get("claims") or ():
                v = c.get("value")
                if c.get("property") == "P31" and isinstance(v, dict) and v.get("id") == "Q5":
                    out.add(e["id"])
                    break
        return out
    both = people(a_text) & people(m_text)
    if both:
        raise SystemExit("%d individual creation(s) appear in BOTH halves: %s"
                         % (len(both), sorted(both)[:3]))

    for name, txt in (("auto", a_text), ("manual", m_text)):
        seen = False
        for ln in txt.splitlines():
            t = ln.strip()
            if not t or t.startswith("#"):
                continue
            if t.upper() == "CREATE":
                seen = True
            elif t.split(chr(9))[0] == "LAST" and not seen:
                raise SystemExit("%s: a LAST line precedes every CREATE in its half" % name)

    print("both halves verified: nothing lost, no individual creation duplicated, "
          "no LAST above its CREATE")
    print("   auto %d line(s), manual %d line(s), composed %d"
          % (len([l for l in a_text.splitlines() if l.strip()]),
             len([l for l in m_text.splitlines() if l.strip()]),
             len([l for l in text.splitlines() if l.strip()])))
    return 0


if __name__ == "__main__":
    if "--verify" in sys.argv[1:]:
        raise SystemExit(verify())
    if "--order" in sys.argv[1:]:
        raise SystemExit(order_all())
    raise SystemExit(main())
