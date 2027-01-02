#!/usr/bin/env python3
"""Pick the day's people: the two ancestor rings first, then fill to fifty. Never more than fifty.

This is the third piece of the pipeline reform Emma ordered on 2027-01-01 (*"The pipeline needs to
be completely burned down and rebuilt"*), built from `research/pipeline-reform.md` § *What it
should do* rather than from the old code, as she asked: *"We really can and should just mow most of
the code down and rewrite."*

**It is not called Garborg Day** (§ 5). Her name for it: *"I would call it daily batch, yes"*.

**The cap (§ 2).** *"I do not believe that any more than 50 people ever should be made by the
pipeline ... More than that tends to cause issues ... because it gets too much attention."* Fifty is
a hard stop here, counted over the whole pick rather than per ring.

**The rings (§ 3).** *"up to 10 ancestors of all the things made by that one specific session, and
up to 10 ancestors of all of the of like Cometon and his step parents and me every single day ...
That would make it so that like we'd have like 70 or something like that, but it would end up being
essentially capped down to like 30 actual random ones."* So: ring A ten, ring B ten, and the rest
of the fifty from the entry points' own ring.

**The order inside a ring (§ 3).** *"if there are 10 available ancestors on each of them, then
there are 10 ancestors made in order of most recently born to least recently born ... if somebody
doesn't have a date of birth, then our rule is simple. They are born 30 years before their eldest
child. Although that's not a recorded thing. That's just in order to make ... the ordering actually
function."* So an undated person is ordered by `eldest child's birth year - 30`, applied as deeply
as it needs to be, and **the guessed year is never written to Wikidata** -- it exists only to sort.

**Overlap.** *"there's going to be some overlap in the ancestor rings"* -- a person counts once.

**The bans come first (§ 1).** `batch_bans.Bans` is asked before anybody is picked, which is the
whole point of that module; if the dated list cannot be found the pick refuses to run.

**The FamilySearch gate (§ 11).** Entry points with no `P2889` start nothing, so the fill reads only
rows of `reports/entry-points-reform.tsv` where `has_p2889` is `yes`.

⛔ **What this does not invent.** Ring A is *"all the things made by that one specific session"* --
the disconnected-wikidata-people session's creations. That roster is not in this repo, so ring A is
empty unless `--session-creations` names a file of Geni ids, and the run says so rather than
quietly filling ring A with something else. Cometan's step-parents are likewise not identified here;
ring B is seeded with Emma and Cometan, and the run reports that the step-parents are missing. Her
rule on guessing stands: nothing is put in a ring because it looked close enough.

Run: python scripts/daily_batch_pick.py            (prints the pick, writes nothing to Wikidata)
     python scripts/daily_batch_pick.py --out reports/daily-batch-pick.tsv
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import gzip
import random
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch_bans import Bans                                    # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
FAMILY = REPORTS / "derived-family.csv"
FACTS = REPORTS / "derived-facts.csv"
ENTRY_POINTS = REPORTS / "entry-points-reform.tsv"
#: Requirement 10, "I want it to spread through my edits": the items both her accounts have touched since
#: December 2026, written by `scripts/recent_edits.py`. Without it the pick can only grow from the entry
#: points, which is how it "could turn into a thing that just kind of stops doing anything".
LEDGER = REPORTS / "recent-edited-items.tsv"

DAILY_CAP = 50
RING_CAP = 10
#: ⛔ How many links the fill walks out from a seed (requirement 6). One step reaches a seed's immediate
#: family and stops; three reaches the cousins and in-laws a clan is made of. Raising it costs work, not
#: correctness: every candidate still has to be creatable and unbanned.
GROWTH_STEPS = 3
#: The most people the walk will visit before it stops. The synoptic tree holds 1.9 million people with a
#: parent, so a walk from every seed with no ceiling is a walk over the whole tree.
WALK_CAP = 400_000

#: The authority tables live in the order.life repo, which sits beside this one. Both are public.
#: `tree-individuals.tsv.gz` maps a record's key to the UUID of the PERSON, so two records of one
#: person share a UUID; `individuals.tsv` carries that person's Wikidata id.
#: ⛔ WHERE THE AUTHORITY TABLES ARE. They live in the order.life repo, beside this one on Emma's machine.
#: In Actions that repo is checked out INSIDE the workspace, so `ROOT.parent` is wrong there and the path
#: is taken from `AUTHORITY_DIR` instead. Both repos are public; the tables are not secret.
AUTHORITY_DIR = Path(os.environ.get("AUTHORITY_DIR") or (ROOT.parent / "order.life" / "authority"))
AUTHORITY_TREE = AUTHORITY_DIR / "tree-individuals.tsv.gz"
AUTHORITY_PEOPLE = AUTHORITY_DIR / "individuals.tsv"

#: Read live off their Wikidata items on 2027-01-01, not guessed: `P2600` on `Q140568870` and
#: `Q142094657`. Ring B is "Cometon and his step parents and me".
EMMA_GENI = "6000000087535357291"
COMETAN_GENI = "6000000124984115974"

csv.field_size_limit(10 ** 8)


def load_parents() -> tuple[dict[str, tuple[str, str]], set[str], dict[str, str], dict[str, list[str]]]:
    """The parent links, everyone who already has an item, `qid -> geni_id`, and every kind of relative.

    The derived CSVs are the indexed form of the tree and the only thing that may be swept:
    `genealogy/CLAUDE.md`, *"Use the derived CSVs ... or a single named file"*, never the corpus.

    ⛔ **The `qid` column is why this returns two things.** The first run of this picker took ten
    people and six of them already had items -- Cometan's father `Q142391974`, Emma's grandmother
    `Q141223907` and four more. A person who already exists cannot be created, so picking them is
    the exact waste § 1 is about: *"It was supposed to drop anything banned. As like between 3 and
    4."* They are dropped before the pick, not after it.
    """
    out: dict[str, tuple[str, str]] = {}
    have_item: set[str] = set()
    by_qid: dict[str, str] = {}
    relatives: dict[str, list[str]] = {}
    with FAMILY.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            gid = (row.get("geni_id") or "").strip()
            qid = (row.get("qid") or "").strip()
            if qid:
                have_item.add(gid)
                by_qid.setdefault(qid if qid.startswith("wd:") else "wd:" + qid, gid)
            f = (row.get("father") or "").strip()
            m = (row.get("mother") or "").strip()
            if f or m:
                out[gid] = (f, m)
            # § 4: "Everyone else is simply a relative; no managing which kind" -- so the fill reads
            # every kind of link and does not sort them into children, spouses and parents the way
            # the old pick did. The multi-value columns separate with " | ", spaces included.
            kin: list[str] = [x for x in (f, m) if x]
            for col in ("spouses", "children"):
                cell = (row.get(col) or "").strip()
                if cell:
                    kin += [v.strip() for v in cell.split(" | ") if v.strip()]
            if kin:
                relatives[gid] = kin
    return out, have_item, by_qid, relatives


def already_a_person_on_wikidata(wanted: set[str] | None = None) -> tuple[set[str], bool, dict[str, list[str]]]:
    """Every record key whose PERSON already has a Wikidata item, through the authority UUID.

    ⛔ **Why the `qid` column is not enough.** The first run of this picker chose `FSG31Z4QT`, which
    is the FamilySearch-side record of one of Emma's own direct ancestors (`emma_ancestry @S7@`).
    That record carries no `qid`, so it read as a new person -- but it shares authority UUID
    `d7279ecd-b692-4064-9a0a-343c73a78f06` with Geni `6000000177921459078`, and that person's
    authority row already names **`wd:Q141224882`**. Creating it would have made a second item for an
    ancestor who has had one all along, which is the duplicate-record defect measured on 2027-01-01
    (9,436 people held as 31,492 records, 91% of them a Geni record beside a FamilySearch one)
    arriving in the pipeline.

    Returns the keys and whether the authority tables were found; a caller must refuse to pick if
    they were not, because a missing table here means creating duplicates.
    """
    if not (AUTHORITY_TREE.exists() and AUTHORITY_PEOPLE.exists()):
        return set(), False, {}
    with_item: set[str] = set()
    with AUTHORITY_PEOPLE.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if (row.get("wikidata") or "").strip():
                with_item.add((row.get("uuid") or "").strip())
    keys: set[str] = set()
    # ⛔ AND THE SAME PASS ANSWERS *WHICH RECORDS IS THIS PERSON*, BY UUID. That is the keying the
    # authority system exists for: one person, one UUID, every record of them underneath it -- Geni-keyed
    # and FamilySearch-keyed alike. Resolving an entry point by its Geni id alone left 17 of the 477 gated
    # ones walking nowhere on 2027-01-01; resolving it by its FamilySearch id instead was the same mistake
    # with a different column.
    owned: dict[str, list[str]] = {}
    with gzip.open(AUTHORITY_TREE, "rt", encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and parts[0]:
                if parts[2] in with_item:
                    keys.add(parts[0])
                if wanted and parts[2] in wanted:
                    owned.setdefault(parts[2], []).append(parts[0])
    return keys, True, owned


def creatable() -> set[str]:
    """The Geni-keyed records whose PERSON has a FamilySearch id, so they can actually be created.

    ⛔ A FAMILYSEARCH ID IS NECESSARY FOR EVERY SINGLE CREATION (Emma, 2026-12-06): "Everything needs a
    FamilySearch ID"; a Geni id or a GEDCOM line is not enough. The old pipeline enforced that at the end,
    in `compose-published-batch.py`, which is why the first emission of the rebuilt pick turned fifty
    people into eighteen -- 32 of them had no FamilySearch id and were never creatable. Her requirement 1
    puts the drops BEFORE the pick, so the fifty are fifty.

    A record keyed `FS…` carries the id in its key. For a Geni-keyed record the id belongs to the person,
    not the record, so it is read off the authority row -- which is the keying working: the FamilySearch
    side of the same person supplies what the Geni side lacks.
    """
    out: set[str] = set()
    if not AUTHORITY_PEOPLE.exists():
        return out
    with AUTHORITY_PEOPLE.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            if not (row.get("familysearch") or "").strip():
                continue
            for one in (row.get("geni") or "").split("|"):
                one = one.strip()
                if one:
                    out.add(one)
    return out


def load_birth_years() -> dict[str, int]:
    out: dict[str, int] = {}
    with FACTS.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            y = (row.get("birth_date_year") or "").strip()
            if y:
                try:
                    out[(row.get("geni_id") or "").strip()] = int(y)
                except ValueError:
                    pass
    return out


def ancestors(seeds, parents, limit=20000) -> list[str]:
    """Everyone above these people, nearest first, without the seeds themselves."""
    seen, out, frontier = set(seeds), [], list(seeds)
    while frontier and len(out) < limit:
        nxt = []
        for person in frontier:
            for p in parents.get(person, ("", "")):
                if p and p not in seen:
                    seen.add(p)
                    out.append(p)
                    nxt.append(p)
        frontier = nxt
    return out


class Sorter:
    """Her ordering rule: most recently born first, an undated person 30 years before their eldest child."""

    def __init__(self, years: dict[str, int], parents: dict[str, tuple[str, str]]):
        self.years = years
        self.children: dict[str, list[str]] = {}
        for child, (f, m) in parents.items():
            for p in (f, m):
                if p:
                    self.children.setdefault(p, []).append(child)
        self._cache: dict[str, int | None] = {}

    def year(self, person: str, depth: int = 0) -> int | None:
        """The birth year to sort on. Never written anywhere: it only makes the ordering function."""
        if person in self.years:
            return self.years[person]
        if person in self._cache:
            return self._cache[person]
        if depth > 12:                      # a cycle or a very deep guess chain; leave it undated
            return None
        self._cache[person] = None          # guards the cycles the tree is known to hold
        kids = [self.year(k, depth + 1) for k in self.children.get(person, [])]
        kids = [k for k in kids if k is not None]
        got = (min(kids) - 30) if kids else None
        self._cache[person] = got
        return got

    def order(self, people):
        """Most recently born first; an undated person sorts last, in a stable order."""
        return sorted(people, key=lambda p: (self.year(p) is None, -(self.year(p) or 0), p))


def entry_point_geni_ids(bans: Bans) -> tuple[list[str], int, int, dict[str, str], dict[str, str]]:
    """The entry points that pass her gate and are not banned, with each one's FamilySearch id.

    The id is carried because **the tree can be walked from it**. Keying the walk on the Geni id
    alone left 17 gated entry points contributing nobody, and 8 of those 17 were in the tree under
    their FamilySearch key. Emma, 2027-01-01: *"why the fuck can't they? What the fuck is this thing
    is it doing key retardation?"* -- and this repo's own reform list has had *"FamilySearch as the
    main id (since 2026-10-19) -- still keyed on Geni ids"* open since October.
    """
    if not ENTRY_POINTS.exists():
        sys.exit(f"missing {ENTRY_POINTS}: run scripts/build_entry_points.py --verify first")
    gated, ungated, fs_of, uuid_of = [], 0, {}, {}
    with ENTRY_POINTS.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if (r.get("has_p2889") or "").strip() == "yes":
                gated.append(r["qid"])
                fs_of[r["qid"]] = (r.get("fs_id") or "").strip()
                uuid_of[r["qid"]] = (r.get("uuid") or "").strip()
            else:
                ungated += 1
    allowed, blocked = bans.split(gated)
    return allowed, ungated, len(blocked), fs_of, uuid_of


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--session-creations", metavar="FILE",
                    help="a file of Geni ids the disconnected-wikidata-people session created (ring A)")
    ap.add_argument("--out", metavar="FILE", help="write the pick as a TSV")
    args = ap.parse_args()

    bans = Bans()
    if not bans.available:
        sys.exit("the do-not-edit list could not be found: refusing to pick anybody (batch_bans fails closed)")
    print(f"bans: {len(bans.dated)} dated, {len(bans.cjk)} CJK clan, {len(bans.kluge)} universe block")

    print("reading the indexed family table ...")
    gated, ungated, ep_banned, fs_of, uuid_of = entry_point_geni_ids(bans)
    parents, have_item, by_qid, relatives = load_parents()
    by_uuid, authority_found, owned = already_a_person_on_wikidata(
        {u for u in uuid_of.values() if u})
    if not authority_found:
        sys.exit(f"missing {AUTHORITY_TREE} or {AUTHORITY_PEOPLE}: refusing to pick, because without "
                 "the authority tables a record that duplicates an existing person reads as new")
    have_item |= by_uuid
    with_fs = creatable()
    print(f"  {len(with_fs):,} Geni-keyed records whose person has a FamilySearch id (an FS-keyed record "
          f"carries one in its key)")
    years = load_birth_years()
    print(f"  {len(parents):,} people with a parent, {len(years):,} with a birth year, "
          f"{len(have_item):,} already on Wikidata (of them {len(by_uuid):,} found only through "
          f"the authority UUID, whose records carry no qid of their own)")
    sorter = Sorter(years, parents)

    ring_a_seeds: list[str] = []
    if args.session_creations:
        p = Path(args.session_creations)
        ring_a_seeds = [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    else:
        print("  !! ring A is empty: no --session-creations file, and the roster of what the "
              "disconnected-wikidata-people session created is not in this repo")

    ring_b_seeds = [EMMA_GENI, COMETAN_GENI]
    print("  !! ring B is seeded with Emma and Cometan only: his step-parents are not identified here")

    picked: list[tuple[str, str]] = []
    taken: set[str] = set()

    for name, seeds in (("ring A (the session's creations)", ring_a_seeds),
                        ("ring B (Cometan, his step-parents, Emma)", ring_b_seeds)):
        if not seeds:
            print(f"  {name}: 0 (no seeds)")
            continue
        above = [p for p in ancestors(seeds, parents) if p not in taken]
        cands = [p for p in above if p not in have_item]
        exists = len(above) - len(cands)
        # A ring person with no FamilySearch id cannot be created either (Emma, 2026-12-06), so the ring is
        # gated the same way the fill is -- before the pick, not after it.
        no_fs = [p for p in cands if not (p.startswith("FS") or p in with_fs)]
        cands = [p for p in cands if p.startswith("FS") or p in with_fs]
        allowed, blocked = bans.split(cands)
        chosen = sorter.order(allowed)[:RING_CAP]
        for p in chosen:
            taken.add(p)
            picked.append((p, name))
        print(f"  {name}: {len(chosen)} picked of {len(above):,} above the seeds "
              f"({exists:,} already on Wikidata, {len(no_fs):,} with no FamilySearch id, "
              f"{len(blocked)} banned)")

    print(f"  entry points passing her FamilySearch gate: {len(gated)} "
          f"({ungated} start nothing for want of an id, {ep_banned} banned)")

    # ---- the fill (§ 3: the rest of the fifty; § 4: they are simply relatives) ----------------
    # Her words, § 3: the two rings "would end up being essentially capped down to like 30 actual
    # random ones" from the entry points. § 4: "we don't have to micromanage like whether making it
    # a descendant or an ancestor or something like that, or a spouse or whatever" -- so every kind
    # of link counts the same and the old child-then-spouse-then-parent ladder is gone.
    room = DAILY_CAP - len(picked)
    # Requirement 10: her December edits are seeds beside the entry points. 9,838 of the 36,970 items she
    # touched have a record in the synoptic tree, and those records have 66,508 relatives in it -- an order
    # of magnitude more surface area than the entry points give on their own.
    edited_seeds: list[str] = []
    if LEDGER.exists():
        with LEDGER.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                k = by_qid.get((r.get("qid") or "").strip())
                if k:
                    edited_seeds.append(k)
    seeds, unmapped, by_fs = [], 0, 0
    by_uuid_key = 0
    for q in gated:
        # The UUID first: it names every record of the person, whichever side of the tree they sit on.
        mine = [k for k in owned.get(uuid_of.get(q, ""), ()) if k in relatives]
        if mine:
            seeds.extend(mine)
            by_uuid_key += 1
            continue
        if q in by_qid:
            seeds.append(by_qid[q])
            continue
        # § *FamilySearch as the main id*: the tree keys a FamilySearch-derived record
        # `FS<id without the dash>`, so an entry point with no Geni id is still reachable.
        fid = fs_of.get(q, "")
        key = "FS" + fid.replace("-", "") if fid else ""
        if key and key in relatives:
            seeds.append(key)
            by_fs += 1
        else:
            unmapped += 1
    pool: list[str] = []
    seen_pool: set[str] = set()
    # Where each candidate came from is recorded, so the written pick does not claim an entry point for
    # someone who was reached through one of her edits.
    origin: dict[str, str] = {}
    entry_seeds = set(seeds)
    # ⛔ REQUIREMENT 6: THE BATCH GROWS FROM THE ENTRY POINTS, AND "WHOLE CLANS ARE ENTRY POINTS".
    #
    # This was one step out for its first week, and one step cannot reach a clan. A clan is reached by
    # walking THROUGH the people in it who already have items: they are not candidates -- they exist --
    # but they are the only bridge to the cousins, in-laws and grandchildren beyond them who do not. A
    # one-step pool can only ever offer the seed's immediate family, so the same surface is offered every
    # day until it is exhausted and then the pool thins, which is exactly what "it spreads through her
    # edits" is not.
    #
    # So the walk traverses every relative regardless of whether they have an item, and COLLECTS only
    # those who do not have one and can be created (requirement: a FamilySearch id, checked before the
    # pick rather than after it). `GROWTH_STEPS` bounds it and `WALK_CAP` bounds the work: the synoptic
    # tree has 1.9 million people with a parent, so an unbounded walk from 11,837 seeds is the whole tree.
    #
    # The step each person was found at is recorded, because the written pick must not claim an entry
    # point's own child when the person is actually four links away through three existing items.
    frontier = [(s, 0) for s in seeds + edited_seeds]
    seen_walk: set[str] = set(s for s, _ in frontier)
    step_of: dict[str, int] = {}
    while frontier and len(seen_walk) < WALK_CAP:
        person, step = frontier.pop()
        if step >= GROWTH_STEPS:
            continue
        for kin in relatives.get(person, ()):
            if not kin or kin in seen_walk:
                continue
            seen_walk.add(kin)
            # Walk on through them whether or not they are a candidate -- an existing item is a bridge.
            frontier.append((kin, step + 1))
            if (kin not in taken and kin not in have_item
                    and (kin.startswith("FS") or kin in with_fs)):
                seen_pool.add(kin)
                pool.append(kin)
                step_of[kin] = step + 1
                root = person if person in entry_seeds or person in set(edited_seeds) else ""
                origin[kin] = ("an entry point" if (root in entry_seeds or person in entry_seeds)
                               else "her December edits")
    allowed, blocked = bans.split(pool)
    # Random, as the old pick was, but seeded on the date so a run is reproducible on the day and a
    # second run the same day does not pick a different fifty.
    rng = random.Random(datetime.date.today().isoformat())
    rng.shuffle(allowed)
    fill = allowed[:room]
    for person in fill:
        taken.add(person)
        steps = step_of.get(person)
        how = f"{steps} step{'s' if steps != 1 else ''} from" if steps else "from"
        picked.append((person, f"fill ({how} {origin.get(person, 'a seed')})"))
    print(f"  seeds for the fill: {len(seeds):,} from the entry points, {len(edited_seeds):,} from her "
          f"December edits")
    spread = collections.Counter(step_of.get(x, 0) for x in allowed)
    print(f"  the walk visited {len(seen_walk):,} people to {GROWTH_STEPS} steps; candidates by step: "
          + ", ".join(f"{s}: {n:,}" for s, n in sorted(spread.items()) if s))
    print(f"  fill: {len(fill)} of {len(allowed):,} candidates within {GROWTH_STEPS} steps "
          f"({len(blocked)} banned; {by_uuid_key} entry points reached by their authority UUID, "
          f"{by_fs} by a FamilySearch key the UUID does not yet cover, {unmapped} by none)")

    print(f"\n  picked {len(picked)} of the {DAILY_CAP} cap")
    if args.out:
        out = Path(args.out)
        with out.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, delimiter="\t")
            w.writerow(["geni_id", "ring", "sort_year"])
            for p, ring in picked:
                w.writerow([p, ring, sorter.year(p) if sorter.year(p) is not None else ""])
        print(f"  written to {out}")


if __name__ == "__main__":
    main()
