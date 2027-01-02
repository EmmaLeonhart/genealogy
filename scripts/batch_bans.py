#!/usr/bin/env python3
"""One place that answers *is this person banned, and why* -- asked BEFORE anyone is picked.

Emma, 2026-12-22 (research/pipeline-reform.md, § *What it should do* 1): *"the first thing is
dropping all the banned stuff ... It was supposed to drop anything banned. As like between 3 and 4,
and that got written down and never implemented."*

**What was wrong.** Every ban in the old pipeline ran at the end, on finished QuickStatements
*lines*, in `compose-published-batch.py`: `still_to_do()` drops what Wikidata already holds,
`no_names()` drops name items, `familysearch_required()` drops a `CREATE` with no `P2889`, and
`build-garborg-day.py` drops any line naming an excluded id. So the day's 50 picks were made from
people who could not be added, and the batch came out far smaller than the pick: **70 picked and 20
published on 2026-12-21.** This module is the same question asked of a *person*, early, so the
picks are all people who can actually be added.

**What counts as banned, with the rule behind each:**

`do-not-edit`
    `research/data/wikidata-do-not-edit.tsv` in the private inochi-no-michikyo repo: items no
    session may edit until the date beside them (52 items until 2027-01-19). Emma, 2026-12-20:
    *"make it so that for 30 days these people are not edited ... I don't want you to make it go
    forever"*. The block lapses by itself, so the date is read and compared, never assumed.
    ⛔ That file is in a **private** repo and this one is public, so CI cannot read it. The path is
    taken from `WIKIDATA_DO_NOT_EDIT` or, failing that, a local copy at
    `reports/wikidata-do-not-edit.tsv`, and when neither exists the ban **fails closed**: it is
    reported as unavailable rather than silently counting nobody.

`cjk-clan-block`
    `reports/cjk-clan-block-qids.txt`, 177 items.

`kluge-universe-block`
    `KLUGE_UNIVERSE_BLOCK` in `build-garborg-day.py`, three items.

`kluge-entity-resolution-asia` -- **retired here, at her word**
    Five items: 稚武彦命, 播磨稲日大郎姫, 物部伊莒弗, 太媛 and `Q10940685` Ame no Hohi. Emma,
    2026-12-22 (§ 12): the step that removes Tanba lines *"was a brake from when I once had
    something run that I didn't want to run ... And that thing in the Tomba stuff needs to be done
    away with."* It has to go because she has made the Tanba and Izumo clans entry points (§ 11),
    and **Ame no Hohi is the doorway**: `build-garborg-day.py`'s own comment calls him *"the
    ancestor the Izumo line descends from, so he is the doorway the Kitajima people would be
    reached through."* Blocking him blocks all 111 Izumo entry points from spreading at all.
    Kept in the file as a named, empty set so nobody restores it by accident.

This module only answers the question. It does not pick, write or send anything, and nothing here
edits Wikidata.
"""
from __future__ import annotations

import csv
import datetime
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: `build-garborg-day.py` 4423. Three items kept out of the universe.
KLUGE_UNIVERSE_BLOCK = ("Q19657284", "Q12598947", "Q141198548")

#: ⛔ Retired 2027-01-01 at her word (§ 12). Was the five Asian items listed in the docstring; it
#: blocked Ame no Hohi, through whom every Izumo entry point reaches the tree. Empty, and named, so
#: that a future session sees it was removed on purpose rather than lost.
KLUGE_ENTITY_RESOLUTION_ASIA: tuple[str, ...] = ()

CJK_CLAN_BLOCK = ROOT / "reports" / "cjk-clan-block-qids.txt"

#: Where the dated list may be found, in order. The private repo sits beside this one locally.
DO_NOT_EDIT_PATHS = (
    Path(os.environ["WIKIDATA_DO_NOT_EDIT"]) if os.environ.get("WIKIDATA_DO_NOT_EDIT") else None,
    ROOT / "reports" / "wikidata-do-not-edit.tsv",
    ROOT.parent / "research" / "data" / "wikidata-do-not-edit.tsv",
)


def _bare(qid: str) -> str:
    """`Q123` from `Q123`, `wd:Q123` or a stray space. The namespace rule keeps `wd:` in storage."""
    q = (qid or "").strip()
    return q[3:] if q.startswith("wd:") else q


def do_not_edit(today: datetime.date | None = None) -> tuple[dict[str, str], str]:
    """`{qid: until}` for every item still blocked today, and the path it was read from.

    Fails closed: when no copy of the file can be found the second value says so, and a caller that
    is building a batch must stop rather than treat the ban as empty.
    """
    today = today or datetime.date.today()
    for path in DO_NOT_EDIT_PATHS:
        if path and path.exists():
            out: dict[str, str] = {}
            with path.open(encoding="utf-8") as fh:
                for row in csv.reader(fh, delimiter="\t"):
                    if not row or row[0].lstrip().startswith("#"):
                        continue
                    qid = _bare(row[0])
                    if not qid.startswith("Q"):
                        continue
                    until = (row[1].strip() if len(row) > 1 else "")
                    try:
                        if until and datetime.date.fromisoformat(until) <= today:
                            continue          # the block has lapsed by itself
                    except ValueError:
                        pass                  # an unreadable date is treated as still blocking
                    out[qid] = until
            return out, str(path)
    return {}, ""


def cjk_clan_block() -> set[str]:
    if not CJK_CLAN_BLOCK.exists():
        return set()
    return {_bare(l) for l in CJK_CLAN_BLOCK.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.lstrip().startswith("#")}


class Bans:
    """The whole ban set, read once, asked per person."""

    def __init__(self, today: datetime.date | None = None) -> None:
        self.dated, self.dated_path = do_not_edit(today)
        self.cjk = cjk_clan_block()
        self.kluge = {_bare(q) for q in KLUGE_UNIVERSE_BLOCK}
        self.available = bool(self.dated_path)

    def reason(self, qid: str) -> str | None:
        """Why this person may not be touched, or None."""
        q = _bare(qid)
        if q in self.dated:
            until = self.dated[q] or "an unreadable date"
            return f"on the do-not-edit list until {until}"
        if q in self.cjk:
            return "on the CJK clan block list"
        if q in self.kluge:
            return "in KLUGE_UNIVERSE_BLOCK"
        return None

    def split(self, qids):
        """`(allowed, {qid: reason})` -- the call the picker makes between steps 3 and 4."""
        allowed, blocked = [], {}
        for q in qids:
            why = self.reason(q)
            if why:
                blocked[q] = why
            else:
                allowed.append(q)
        return allowed, blocked


def main() -> None:
    b = Bans()
    print(f"do-not-edit list: {len(b.dated)} items still blocked today"
          f"{'' if b.available else '  !! NO COPY FOUND -- a batch must not be built'}")
    if b.available:
        print(f"  read from {b.dated_path}")
    print(f"CJK clan block:   {len(b.cjk)} items")
    print(f"universe block:   {len(b.kluge)} items")
    print(f"entity-resolution-asia: {len(KLUGE_ENTITY_RESOLUTION_ASIA)} items (retired 2027-01-01 at her word)")
    ep = ROOT / "reports" / "entry-points-reform.tsv"
    if ep.exists():
        with ep.open(encoding="utf-8") as fh:
            qids = [r["qid"] for r in csv.DictReader(fh, delimiter="\t")]
        allowed, blocked = b.split(qids)
        print(f"\nagainst the {len(qids)} entry points: {len(allowed)} allowed, {len(blocked)} banned")
        for q, why in list(blocked.items())[:10]:
            print(f"  {q}: {why}")


if __name__ == "__main__":
    main()
