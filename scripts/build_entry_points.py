#!/usr/bin/env python3
"""Build the one entry-point list the reformed daily batch grows from.

Emma, 2026-12-22 (research/pipeline-reform.md in the inochi-no-michikyo repo, § *What it should
do* 11), deciding the entry points: the Bure people, the Tanba clan, the Izumo clan, the Samaritan
High Priests, the Ethiopian emperors, herself and Cometan -- and *"Oh also Adam and Eve are entry
points"*. Out: the Japanese emperors (*"I would probably say the Japanese emperors shouldn't be
there"*) and the medieval nobles (*"I have no idea how those people even got into it"*). Undecided
and therefore not carried: the other 134 of the old lists (*"I don't know who the everybody else
is"*).

**Why this file exists at all.** The old pipeline read eight entry-point files, each with its own
rules and dates -- *"the entry points themselves are kind of a mess ... they are very chaotic"* --
and on top of them `ledgers.ONLY_ENTRY_POINTS` pinned everything to 20 Moon people, so only 165 of
26,997 ledger people were ever grown from. Emma, 2026-12-22, on the pipeline as a whole: *"most of
the pipeline really needs to be significantly overhauled ... We really can and should just mow
most of the code down and rewrite."* This is the first piece of that rewrite: one list, one rule.

**The FamilySearch gate is hers and it is strict.** *"Entry points require continuous familysearch
ids to work. If their item doesn't have a familysearch id on it then nothing goes through."* So
every row carries `has_p2889`, joined from `out/wikidata/p2889-all.tsv` (Wikidata's own roster of
FamilySearch ids, 63,610 of them), and the builder that reads this file starts nothing from a row
where it is `no`. The gate is written down rather than applied here, so that the count of who it
blocks stays visible: *"This effectively makes the universe extremely small again but in the name
of getting a specific identifier widely adopted"*.

⛔ **Emma's own item and Cometan's do not pass her gate, and that is her own doing.** `wd:Q140568870`
and `wd:Q142094657` carry no `P2889`. On her item the history names the edit:
`2026-12-29T20:03:36Z`, user `日巫女`, `wbremoveclaims-remove: [[Property:P2889]]: PFR5-LDS` -- a
single removal, not part of any batch. `genealogy/CLAUDE.md`: *"⛔ A CORRECTION ON WIKIDATA IS
EVIDENCE, NOT A GAP ... Never re-send a value somebody changed; take the correction back into our
data."* So the id is **not** re-added, here or anywhere, and her item starts nothing under her own
rule 11. Both are written into the list with `has_p2889 = no`, so the absence is a fact on the page
rather than a silent omission.

⛔ **And the gate is a live read, never the cached roster.** `out/wikidata/p2889-all.tsv` was
refreshed on 2026-12-29 at 06:52 and still asserts `PFR5-LDS` on her item and `PJ9Y-N11` on
Cometan's, both removed since. `refresh-p2600-all.py`'s own words are *"A roster is a live read or
nothing"*, and a cached roster is exactly how a removed value gets re-asserted. So `--verify` reads
`P2889` off Wikidata for every row and is how the file is built for real; the cached join is a
first pass that `--verify` then corrects.

Run: python scripts/build_entry_points.py --verify   (writes reports/entry-points-reform.tsv)
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "entry-points-reform.tsv"
#: The authority table: one UUID per individual, the primary key everything else hangs off.
#: ⛔ WHERE THE AUTHORITY TABLES ARE. They live in the order.life repo, beside this one on Emma's machine.
#: In Actions that repo is checked out INSIDE the workspace, so `ROOT.parent` is wrong there and the path
#: is taken from `AUTHORITY_DIR` instead. Both repos are public; the tables are not secret.
AUTHORITY_DIR = Path(os.environ.get("AUTHORITY_DIR") or (ROOT.parent / "order.life" / "authority"))
AUTHORITY = AUTHORITY_DIR / "individuals.tsv"
P2889_ALL = ROOT / "out" / "wikidata" / "p2889-all.tsv"

#: The four people she named one by one. Adam is Eve's `P26` on Wikidata, read from the item rather
#: than guessed; Cometan is Brandon Reece Taylorian.
NAMED = [
    ("wd:Q140568870", "Emma Leonhart", "emma"),
    ("wd:Q142094657", "Brandon Reece Taylorian (Cometan)", "cometan"),
    ("wd:Q70899", "Adam", "adam-and-eve"),
    ("wd:Q830183", "Eve", "adam-and-eve"),
]

#: Each roster she kept, and the column its QIDs are in. Every one of these files is already in the
#: repo; none is fetched.
ROSTERS = [
    ("bure", "bure-roster.tsv", "qid", "name"),
    ("tanba", "tanba-p2600-pairs.tsv", "qid", "roster_name"),
    ("izumo", "izumo-p2600-pairs.tsv", "qid", "name"),
    ("samaritan-high-priests", "samaritan-succession-list.tsv", "qid", "name"),
    ("ethiopian-emperors", "ethiopian-emperors.tsv", "qid", "label"),
]

#: Dropped at her word, and named here so that nobody restores them by accident.
DROPPED = {
    "japanese-emperors": 'Emma 2026-12-22: "I would probably say the Japanese emperors shouldn\'t be there"',
    "medieval-nobles": 'Emma 2026-12-22: "I have no idea how those people even got into it" (the 484 of entry-points-now.tsv)',
    "the-other-134": 'Emma 2026-12-22: "I don\'t know who the everybody else is" -- undecided, so not carried',
}


def p2889_qids() -> set[str]:
    """Every QID Wikidata gives a FamilySearch id, from the roster the pipeline already refreshes."""
    if not P2889_ALL.exists():
        sys.exit(f"missing {P2889_ALL}: run scripts/refresh-p2600-all.py --p2889 first")
    out = set()
    with P2889_ALL.open(encoding="utf-8") as fh:
        for row in csv.reader(fh, delimiter="\t"):
            if row and row[0].strip():
                out.add(row[0].strip() if row[0].startswith("wd:") else "wd:" + row[0].strip())
    return out


#: A named client, never Emma's name or address: the global rule on what goes to an outside service.
UA = {"User-Agent": "inochi-genealogy-entrypoints/1.0"}


def live_p2889(qids: list[str]) -> dict[str, str]:
    """`{qid: familysearch_id}` for the QIDs Wikidata carries a `P2889` on **right now**.

    The id itself is kept, not just the fact of it: the tree holds FamilySearch-derived records
    keyed `FS<id without the dash>`, and an entry point with no Geni id can still be walked from
    through that key. Emma, 2027-01-01, on 17 entry points reported as unwalkable: *"why the fuck
    can't they? What the fuck is this thing is it doing key retardation?"* -- it was: the lookup was
    Geni-keyed only, and 8 of the 17 were in the tree under their FamilySearch key all along.

    Reading Wikidata is always allowed; only editing is gated. 45 ids a call, which is what
    `wbgetentities` takes, with a pause between calls to stay polite.
    """
    have: dict[str, str] = {}
    bare = [q[3:] if q.startswith("wd:") else q for q in qids]
    for i in range(0, len(bare), 45):
        chunk = bare[i:i + 45]
        url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "wbgetentities", "ids": "|".join(chunk), "props": "claims", "format": "json"})
        req = urllib.request.Request(url, headers=UA)
        data = None
        # 1.5s between calls and one backoff: at 0.4s the API answered HTTP 429 after ten calls
        # (2027-01-01). 45 calls at this pace is about 70 seconds for the whole list.
        for attempt in (1, 2, 3):
            try:
                data = json.load(urllib.request.urlopen(req, timeout=90))
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 429 and attempt < 3:
                    wait = 20 * attempt
                    print(f"    HTTP 429 from the Wikidata API; waiting {wait}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
                sys.exit(f"wbgetentities failed on ids {i}-{i + len(chunk)}: HTTP {exc.code}")
            except Exception as exc:                  # noqa: BLE001 - report the code, never a paraphrase
                sys.exit(f"wbgetentities failed on ids {i}-{i + len(chunk)}: {exc!r}")
        for q, ent in (data.get("entities") or {}).items():
            claims = (ent or {}).get("claims") or {}
            for c in claims.get("P2889", []):
                dv = c.get("mainsnak", {}).get("datavalue")
                if dv:
                    have["wd:" + q] = str(dv["value"])
                    break
        print(f"    verified {min(i + 45, len(bare))}/{len(bare)}", end="\r", file=sys.stderr)
        time.sleep(1.5)
    print(" " * 40, end="\r", file=sys.stderr)
    return have


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true",
                    help="read P2889 off Wikidata for every row instead of trusting the cached roster")
    args = ap.parse_args()
    gated = p2889_qids()
    rows: dict[str, dict[str, str]] = {}

    def add(qid: str, label: str, group: str) -> None:
        qid = qid.strip()
        if not qid.startswith("wd:"):
            qid = "wd:" + qid
        # A person in two groups counts once: Emma, 2026-12-22, "there's going to be some overlap
        # in the ancestor rings" -- "a person counts once".
        if qid in rows:
            rows[qid]["group"] = rows[qid]["group"] + "|" + group
            return
        rows[qid] = {
            "qid": qid,
            "label": (label or "").strip(),
            "group": group,
            "has_p2889": "yes" if qid in gated else "no",
            "fs_id": "",
        }

    for group, fname, qcol, lcol in ROSTERS:
        path = REPORTS / fname
        if not path.exists():
            print(f"  !! {fname} is missing; {group} contributes nothing", file=sys.stderr)
            continue
        n = 0
        with path.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                q = (r.get(qcol) or "").strip()
                if q:
                    add(q, r.get(lcol) or "", group)
                    n += 1
        print(f"  {group:24} {n:5} rows from {fname}")

    for qid, label, group in NAMED:
        add(qid, label, group)
    print(f"  {'named individually':24} {len(NAMED):5} (Emma, Cometan, Adam, Eve)")

    if args.verify:
        print("  verifying the gate against Wikidata itself ...")
        have = live_p2889(list(rows))
        changed = 0
        for qid, r in rows.items():
            r["fs_id"] = have.get(qid, "")
            now = "yes" if qid in have else "no"
            if now != r["has_p2889"]:
                changed += 1
                if r["has_p2889"] == "yes":
                    print(f"    !! {qid} {r['label'][:40]}: the cached roster says it has a "
                          f"FamilySearch id and Wikidata does not")
            r["has_p2889"] = now
        print(f"  {changed} rows where the cached roster disagreed with Wikidata")
    else:
        print("  !! gate taken from the CACHED roster; run with --verify before trusting it")

    ordered = sorted(rows.values(), key=lambda r: (r["group"], int(r["qid"][4:]) if r["qid"][4:].isdigit() else 0))
    # ⛔ THE UUID IS THE PRIMARY KEY (Emma, 2026-12-30, `inochi-no-michikyo/wiki/glossary.md`, *the
    # authority control system*): "Our UUIDs are the primary key, and everything is keyed off of it", and
    # nothing "should never touch an item except while using the UUID of it". So an entry point is written
    # with its UUID; the external ids beside it are how it was resolved, not what it is. A person the
    # authority file does not hold is GIVEN a UUID by `order.life/authority/mint_missing.py` -- never
    # worked on by a Geni, FamilySearch or Wikidata number, which is the error the glossary records under
    # "What sessions have got wrong".
    auth: dict[str, str] = {}
    redirect: dict[str, str] = {}
    if AUTHORITY.exists():
        with AUTHORITY.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                tgt = (row.get("redirect") or "-").strip()
                if tgt and tgt != "-":
                    redirect[row["uuid"]] = tgt
                for col in ("wikidata", "familysearch"):
                    for one in (row.get(col) or "").split("|"):
                        one = one.strip()
                        if one:
                            auth.setdefault(one, row["uuid"])

    def canonical(u: str) -> str:
        """Follow the `redirect` column to the UUID the rest of the system is keyed on.

        A UUID can redirect to another, and 1,073 of the entry points' own UUIDs were made to redirect on
        2027-01-01, when minting gave people a second UUID beside the one `tree-individuals.tsv.gz`
        already held. The row's own UUID is not the key; the one at the end of its redirects is.
        """
        seen = {u}
        while u in redirect and redirect[u] not in seen:
            u = redirect[u]
            seen.add(u)
        return u
    no_uuid = 0
    for qid, r in rows.items():
        r["uuid"] = canonical(auth.get(qid) or auth.get(r.get("fs_id") or "", ""))
        if not r["uuid"]:
            no_uuid += 1
    if no_uuid:
        print(f"  !! {no_uuid} entry points have no UUID: mint one each with "
              f"order.life/authority/mint_missing.py reports/{OUT.name} --write")

    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["uuid", "qid", "label", "group", "has_p2889", "fs_id"], delimiter="\t")
        w.writeheader()
        w.writerows(ordered)

    passing = sum(1 for r in ordered if r["has_p2889"] == "yes")
    print(f"\n  {len(ordered)} entry points written to {OUT.relative_to(ROOT)}")
    print(f"  {passing} pass her FamilySearch gate; {len(ordered) - passing} start nothing until an id is added")
    for qid, label, _ in NAMED:
        st = rows[qid if qid.startswith('wd:') else 'wd:' + qid]["has_p2889"]
        if st == "no":
            print(f"    !! {qid} {label}: no P2889 on the item, so it starts nothing")
    for name, why in DROPPED.items():
        print(f"  dropped: {name} -- {why}")


if __name__ == "__main__":
    main()
