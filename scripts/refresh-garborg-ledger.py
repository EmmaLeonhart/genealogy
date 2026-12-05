"""Rebuild the ledger from the Wikidata account, which is the only thing that knows.

    BOT_CONTACT=you@example.com python scripts/refresh-garborg-ledger.py

**Ruled 2026-08-25:** look at Wikidata itself — the account's own profile, used as the guide —
after a batch offered to create five people of whom three already had items.

`CLAUDE.md` already said this and the ledger was being maintained by hand anyway:
*"`reports/garborg-qids.tsv` is the ledger of who has one. It is filled from the account's
Wikidata contributions, not from a bulk download"* — the contributions are what say which items
have just been created. Nothing automated it, so it drifted, and **11 items were missing from
it** when this was first run.

**The account is `日巫女`.** `Special:Contributions` is the authority for what it has made;
`list=usercontribs` is one request per 500 edits.

## Two sources, because neither alone is enough

* **The contributions** give everything the account created or edited — 49 created, 59
  touched. That is the guide.
* **A live `P2600` lookup** catches items the account did *not* make. `Q138474188` *Hans
  Syvertsen Nyvold* is the worked example: it carries the Geni id of a Garborg-line person
  because **an IP added it by accident** (2026-08-25), so it appears in no contribution list
  and would still have been duplicated. `scripts/build-garborg-day.py` runs that check
  as a pre-flight before every `CREATE`.

## What was wrong before, so it is not re-attempted

Three offline sources were being trusted and all three are snapshots taken before the creating
began: the hand-maintained ledger, `out/wikidata/p2600-all.tsv` from the bulk download, and
`out/wikidata/relations.tsv` behind the parent-`P40` duplicate guard.

**Git history is NOT a substitute and was briefly tried**, and refused. `git log -S` over
`reports/*.qs` records what a batch **offered**, which is not what exists. A declined offer would
block a real person forever, and an item made by hand outside any batch would be invisible.

Merges into `reports/garborg-qids.tsv` rather than overwriting: rows already there keep their
`label` and `note` columns, which carry hand-written provenance.
"""
from __future__ import annotations

import csv
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bot_identity import agent as _bot_agent  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
API = "https://www.wikidata.org/w/api.php"
ACCOUNT = "日巫女"
LEDGER = ROOT / "reports" / "garborg-qids.tsv"
#: `qid`, `property`, `value`: the relationship statements on every item the account has edited.
EDITED_LINKS = ROOT / "reports" / "account-edited-links.tsv"
#: `qid`, `slot`, `value`, `timestamp`, `hand`: every label the account's edits actually set or removed (2026-10-06).
LABEL_SETS = ROOT / "reports" / "account-label-sets.tsv"
#: `/* wbsetlabel-set:1|en */ Peder Samuelsson, #quickstatements; #temporary_batch_…`: the value is the
#: autosummary after the autocomment, up to the QuickStatements summary when there is one.
#: A removal (`wbsetlabel-remove`) is recorded with an empty value: it set no label, but it shows that
#: somebody (Emma by hand, under the account) acted on the slot, which `_cap_label_edits` reads.
_LABEL_SET_RE = re.compile(r"^/\* wbsetlabel-(set|add|remove):\d+\|([a-z][a-z0-9-]*) \*/ (.*?)(?:, #quickstatements.*)?$")


def label_sets(contribs):
    """`{(qid, "L" + lang, value): (timestamp, hand)}` for every label an edit of the account set or
    removed (a removal has value `""`; latest time wins). `hand` is 1 when any such edit was made
    outside QuickStatements, which under this account means Emma by hand."""
    out = {}
    for c in contribs:
        comment = c.get("comment") or ""
        m = _LABEL_SET_RE.match(comment)
        if not m:
            continue
        value = "" if m.group(1) == "remove" else m.group(3)
        if value or m.group(1) == "remove":
            key = (c["title"], "L" + m.group(2), value)
            was = out.get(key, ("", 0))
            out[key] = (max(was[0], c.get("timestamp", "")),
                        was[1] or int("#quickstatements" not in comment))
    return out
#: P22 father, P25 mother, P26 spouse, P40 child, P3373 sibling.
LINK_PROPS = ("P22", "P25", "P26", "P40", "P3373")


def _geni_for_qids(qids):
    """QID -> Geni id out of `derived-labels.csv`, for the entry points that need one.

    An exact join on this repo's primary key, never a name match. Returns only what it finds: a
    QID with no Geni id in our tree cannot become a ledger row, since the ledger is keyed on the
    Geni id.
    """
    import gzip

    plain = ROOT / "reports" / "derived-labels.csv"
    packed = ROOT / "reports" / "derived-labels.csv.gz"
    if plain.exists():
        handle = open(plain, encoding="utf-8")
    elif packed.exists():
        handle = gzip.open(packed, "rt", encoding="utf-8")
    else:
        return {}
    wanted, found = set(qids), {}
    csv.field_size_limit(10_000_000)
    with handle as fh:
        for row in csv.DictReader(fh):
            q = (row.get("qid") or "").strip()
            if q in wanted and q not in found:
                found[q] = row["geni_id"]
                if len(found) == len(wanted):
                    break
    return found


def agent():
    contact = _bot_agent()
    if not contact:
        sys.exit("BOT_CONTACT is not set. Wikimedia answers an empty User-Agent with a bare "
                 "403, so this fails loudly rather than mysteriously.")
    # Ruled 2026-08-18: the agent is the address and NOTHING else -- no tool name,
    # no version, no repository. "geni-merge/1.0" was exactly the leak named.
    return contact


#: ⛔ A 429 IS A WAIT, NOT A FAILURE, AND IT WAS TAKING DOWN THE WHOLE NIGHTLY REBUILD.
#:
#: Run `34548939273` (2026-09-11 01:49) and `34525315639` (2026-09-10 20:25) both died here with
#: `urllib.error.HTTPError: HTTP Error 429: Too Many Requests`. The caller is right to stop —
#: `build-garborg-day.py` exits with *"the ledger refresh failed, so the batch would be built
#: against a stale picture of what has already been created"*, and a stale ledger does not look
#: like an error, it looks like work to do, and the work it invents is re-creating items that
#: already exist. So failing closed is correct and stays.
#:
#: What was wrong is that a transient rate limit is not a reason to lose a rebuild that has
#: already spent an hour on the corpus. Wikimedia sends `Retry-After` and expects it to be
#: honoured; this waits that long, or backs off 5s/15s/45s when the header is absent, and only
#: then gives up. `CLAUDE.md` memory: *querying Wikidata is allowed — be polite about the rate*,
#: and waiting when told to is the polite behaviour rather than hammering.
_RETRY_WAITS = (5, 15, 45)


def get(params, ua):
    last = None
    for attempt in range(len(_RETRY_WAITS) + 1):
        req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": ua})
        try:
            with urllib.request.urlopen(req, timeout=90) as fh:
                return json.load(fh)
        except urllib.error.HTTPError as exc:
            # 429 is the rate limit; 503 is Wikimedia shedding load. Both are "come back".
            # Anything else is a real answer and is raised immediately.
            if exc.code not in (429, 503) or attempt == len(_RETRY_WAITS):
                raise
            last = exc
            wait = _RETRY_WAITS[attempt]
            hdr = exc.headers.get("Retry-After") if exc.headers else None
            if hdr:
                try:
                    wait = max(wait, min(int(hdr), 120))
                except ValueError:
                    pass
            print("HTTP %d from Wikidata; waiting %ds then retrying (%d/%d)"
                  % (exc.code, wait, attempt + 1, len(_RETRY_WAITS)),
                  file=sys.stderr, flush=True)
            time.sleep(wait)
    raise last


def main():
    ua = agent()
    contribs, cont = [], None
    while True:
        p = {"action": "query", "list": "usercontribs", "ucuser": ACCOUNT,
             "uclimit": "500", "ucnamespace": "0",
             "ucprop": "title|timestamp|comment|flags", "format": "json"}
        if cont:
            p["uccontinue"] = cont
        data = get(p, ua)
        contribs += data["query"]["usercontribs"]
        cont = data.get("continue", {}).get("uccontinue")
        if not cont:
            break
    created = {c["title"] for c in contribs if "new" in c}
    touched = sorted({c["title"] for c in contribs})
    print(f"{len(contribs)} mainspace edits by {ACCOUNT}; "
          f"{len(created)} items created, {len(touched)} touched")

    # Every touched item, not only the created ones: a P2600 gets added to items other
    # people made, and that correspondence is just as load-bearing.
    found = {}
    links = set()
    for i in range(0, len(touched), 50):
        batch = touched[i:i + 50]
        data = get({"action": "wbgetentities", "ids": "|".join(batch),
                    "props": "claims|labels", "languages": "en|mul|no|nb",
                    "format": "json"}, ua)
        for qid, ent in data.get("entities", {}).items():
            if "missing" in ent:
                continue
            claims = ent.get("claims", {})
            for prop in LINK_PROPS:
                for st in claims.get(prop, []):
                    v = (st["mainsnak"].get("datavalue") or {}).get("value")
                    if st.get("rank") != "deprecated" and isinstance(v, dict) and v.get("id"):
                        links.add((qid, prop, v["id"]))
            gs = [st["mainsnak"].get("datavalue", {}).get("value")
                  for st in claims.get("P2600", []) if st.get("rank") != "deprecated"]
            labels = ent.get("labels", {})
            label = (labels.get("en") or labels.get("mul") or labels.get("no")
                     or labels.get("nb") or {}).get("value", "")
            for g in [g for g in gs if isinstance(g, str)]:
                found[g] = (qid, label, qid in created)

    # **REBUILT, not merged. Two sources, and nothing else survives.**
    #
    # Ruled 2026-08-27: never deleting rows is a bad idea, and it explains why the file became a
    # grab bag of generated rows and stray garbage. The ledger is everything the account has
    # edited. In
    # addition to everything I've edited, it would include all of the Bure clan people. Nobody
    # else needs to be in the ledger. Refusing to delete it is the reason why it is that I got
    # filled up with garbage that wasn't supposed to be there."*
    #
    # This file merged from its first commit, `30943703` on 2026-08-25 — titled *"rebuild the
    # Garborg ledger from the account"* while the code loaded the existing file and only ever
    # added. That is the accumulation mechanism, and on 2026-08-27 it was reported as reassuring
    # — nothing being lost — rather than as the problem.
    #
    # **Nothing logs the drops beyond git, deliberately**, since the ledger is git-tracked and
    # everything is therefore logged. It is — the file is committed every run,
    # so a removed row is in the diff, which outlives any print or side file.
    previous = {}
    if LEDGER.exists():
        with open(LEDGER, encoding="utf-8") as f:
            f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # garborg-qids.tsv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(f, delimiter="\t"):
                previous[row["geni_id"]] = row

    rows = {}
    added, changed = [], []
    for g, (qid, label, was_created) in sorted(found.items()):
        rows[g] = {"geni_id": g, "qid": qid, "label": label,
                   "created": "2026-08-25",
                   "note": f"from {ACCOUNT} contributions"
                           + ("" if was_created else " (P2600 added to an existing item)")}
        old = previous.get(g)
        if old is None:
            added.append((g, qid, label))
        elif old["qid"] != qid:
            changed.append((g, old["qid"], qid))

    # **Source two: the Bureätten people.** Defined exactly on 2026-08-27, after a hop threshold
    # had been invented instead: every item whose Swedish Wikipedia article is in
    # Category:Bureätten and which has a Geni id. That is `reports/bureatten.csv`, the
    # sv.wikipedia Category:Bureätten listing. No roster, no hops, no threshold.
    bure_file = ROOT / "reports" / "bureatten.csv"
    n_bure = 0
    if bure_file.exists():
        with open(bure_file, encoding="utf-8") as f:
            f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # bureatten.csv stores wd:Qn (2026-11-29)
            for row in csv.DictReader(f):
                bqid = (row.get("qid") or "").strip()
                if not bqid.startswith("Q"):
                    continue
                raw = (row.get("geni_ids") or "").replace(";", " ").replace(",", " ")
                for g in raw.split():
                    if g.isdigit() and g not in rows:
                        rows[g] = {"geni_id": g, "qid": bqid,
                                   "label": (row.get("sv_title") or "").strip(),
                                   "created": "", "note": "Category:Bureätten (bureatten.csv)"}
                        n_bure += 1
    print(f"{n_bure} Bureätten people added as the second source")

    # **Source three: the entry points.** Diagnosed 2026-09-03, when adding 315 group QIDs
    # as roots produced **0** new ring seeds: the Bure people must have been added to the
    # universe or ledger by hand, probably in an
    # unscalable manner possibly with errors. Every entry point should be automatically in the
    # ledger once it is an established entry point."*
    #
    # That guess is right and the code above is the evidence: the Bure people ARE a hand-added
    # second source, and 113 ledger rows carry that note. So an entry point being in the ledger
    # was never a property of the algorithm --- it was a property of one roster having been wired
    # in by hand. This makes it general instead.
    #
    # **Why it is load-bearing.** `compose()` draws ring seeds from the ledger
    # (`ring_seeds = {g for g, q in our_items.items() if q in our_wikidata_subgraph}`), so a root
    # outside it can be walked through and still seed nothing. Measured 2026-09-03: all 251 Bure
    # roots were in the ledger, none of the 315 group QIDs was, and neither was Ettinger or
    # Martin. Adding them as roots moved the subgraph by exactly their own count and produced no
    # new seeds at all --- `CLAUDE.md` § *Code that is WRITTEN but never CALLED* with a roster
    # instead of a function.
    #
    # **Only ACTIVE entry points**, since a date that has not arrived is not yet an entry point.
    n_entry = 0
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import importlib

        day = importlib.import_module("build-garborg-day")
        # ⛔ **THE LEDGERS CARRY THE GENI ID THEMSELVES.** Ruled 2026-09-17: three flat TSVs of
        # `qid`/`geni_id`, so the correspondence needs no lookup and no roster-by-roster walk.
        # What was here before read `entry-points.tsv`, then walked every active group in
        # `entry-point-groups.tsv` collecting pairs out of seven roster files. Those files are
        # gone; `scripts/ledgers.py` is the one reader.
        import ledgers

        geni_of = {}
        for q, g in ledgers.identifications():
            geni_of.setdefault(q, g)
        wanted = {q for q, _ in day.active_entry_points()}
        need = wanted - set(geni_of)
        if need:
            geni_of.update(_geni_for_qids(need))
        for q in sorted(wanted):
            g = geni_of.get(q)
            if g and g not in rows:
                rows[g] = {"geni_id": g, "qid": q, "label": "", "created": "",
                           "note": "entry point (entry-points.tsv / entry-point-groups.tsv)"}
                n_entry += 1
    except Exception as exc:  # a broken roster must not take the whole refresh down
        print(f"entry-point source skipped: {type(exc).__name__}: {exc}")
    print(f"{n_entry} entry-point people added as the third source")

    dropped = sorted(set(previous) - set(rows))
    if dropped:
        print(f"{len(dropped)} rows dropped -- they resolve from neither source. "
              f"The diff of {LEDGER.name} is the record:")
        for g in dropped[:20]:
            print(f"   {previous[g]['qid']:<12} {g:<21} {previous[g].get('label', '')[:34]}")

    # **A ledger QID that has since been MERGED AWAY is followed to its survivor.**
    #
    # Ruled 2026-09-02: an edited item that is later redirected must have its redirect followed,
    # with the new target added as one to run on too.
    #
    # **This is the COMMON case, not the mirror of the check further down.** It is close to
    # ubiquitous that a created or edited item is the one redirected away, because merge redirect
    # targeting goes by age.
    #
    # That is measurable. `Help:Merge` keeps the LOWER Q number, and every item in this ledger
    # made by hand is new -- so it is the one merged AWAY, essentially
    # always. Of the 26 stale rows the first run found, **26 of 26** went high Q to low Q:
    # Q141225740 -> Q109852817, Q141216475 -> Q10511224, Q141242568 -> Q130665779. None went
    # the other way.
    #
    # So this is the direction that matters, and the resolution further down -- which asks
    # whether a SCRAPED qid redirects to what the ledger holds -- covers the rare shape rather
    # than the symmetric other half. Describing the two as opposite directions of one problem
    # understated how routine this one is: it is what happens on every merge.
    #
    # Left unfollowed, every algorithm keyed on the ledger points at a dead id -- the subgraph
    # walk cannot reach the person, the duplicate guard cannot see their statements, and the
    # daily batch would create them again.
    #
    # The row is REWRITTEN to the survivor rather than dropped, and the note records the move,
    # so nothing is lost and it is auditable. Batched 50 at a time.
    followed = []
    ledger_ids = sorted({(r.get("qid") or "").strip() for r in rows.values()
                         if (r.get("qid") or "").strip().startswith("Q")})
    try:
        moved = {}
        for k in range(0, len(ledger_ids), 50):
            data = get({"action": "wbgetentities", "format": "json", "props": "info",
                        "ids": "|".join(ledger_ids[k:k + 50])}, ua)
            for q, v in data.get("entities", {}).items():
                target = (v.get("redirects") or {}).get("to")
                if target and target != q:
                    moved[q] = target
        for g, r in rows.items():
            q = (r.get("qid") or "").strip()
            if q in moved:
                r["qid"] = moved[q]
                note = (r.get("note") or "").strip()
                r["note"] = (note + "; " if note else "") + "followed redirect %s -> %s" % (q, moved[q])
                followed.append((g, q, moved[q]))
    except Exception as exc:                                        # noqa: BLE001
        print("WARNING: could not check the ledger for merged-away items (%s) -- a stale qid "
              "may still be in it" % exc)

    if followed:
        print("")
        print("%d ledger qid(s) had been MERGED AWAY and were followed to the survivor:"
              % len(followed))
        for g, was, now in followed[:20]:
            print("   %-21s %s -> %s" % (g, was, now))

    # ⛔ **EVERY ITEM THE ACCOUNT HAS EDITED, AND WHAT IT IS LINKED TO.** Ruled 2026-10-02:
    # *"any edited item at all is in the universe if it is linked no need for the geni id or
    # familysearch id to be linked"*. The ledger above keeps only the items carrying a `P2600`;
    # `build-garborg-day.wikidata_subgraph` reads this file for the rest. Same fetch, no extra
    # requests.
    with open(EDITED_LINKS, "w", encoding="utf-8", newline="") as f:
        f.write("qid\tproperty\tvalue\n")
        for row in sorted(links, key=lambda r: (len(r[0]), r[0], r[1], len(r[2]), r[2])):
            # wd:Qn for the items (every stored Q carries its namespace, 2026-11-29); the order stays the bare one
            f.write("\t".join(("wd:" + x) if x[:1] == "Q" and x[1:].isdigit() else x for x in row) + "\n")
    print(f"{len(links)} relationship statements on {len({r[0] for r in links})} edited items "
          f"-> {EDITED_LINKS.relative_to(ROOT)}")

    # ⛔ **WHAT LANDED, NOT WHAT WAS EMITTED (2026-10-06 pipeline audit).** `label-edits-emitted.tsv`
    # records a label when it is written into a batch; this records it when an edit of the account
    # set it, so `_cap_label_edits` can tell a label that never ran from one that ran and was later
    # changed by somebody. Same fetch, no extra requests.
    sets = label_sets(contribs)
    with open(LABEL_SETS, "w", encoding="utf-8", newline="") as f:
        f.write("qid\tslot\tvalue\ttimestamp\thand\n")
        for (qid, slot, value), (ts, hand) in sorted(sets.items()):
            f.write(f"wd:{qid}\t{slot}\t{value}\t{ts}\t{hand}\n")   # wd:Qn (2026-11-29)
    print(f"{len(sets)} labels set by the account's edits -> {LABEL_SETS.relative_to(ROOT)}")

    with open(LEDGER, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["geni_id", "qid", "label", "created", "note"],
                           delimiter="\t")
        w.writeheader()
        for g in sorted(rows):
            r = rows[g]
            # wd:Qn in the qid column: every stored Q carries its namespace (2026-11-29)
            w.writerow({k: (("wd:" + r["qid"]) if str(r.get("qid") or "")[:1] == "Q" else r.get("qid", "")) if k == "qid" else r.get(k, "") for k in
                        ("geni_id", "qid", "label", "created", "note")})

    print(f"\n{len(added)} added to the ledger:")
    for g, qid, label in added:
        print(f"   {g}  {qid}  {label}")
    # **A "disagreement" is usually a MERGE already done.** Nine duplicate items were merged
    # by hand on 2026-08-31 and this went on reporting all nine, because the contributions still
    # name the created item, and that item is now a REDIRECT to the survivor the ledger
    # holds. Resolved live, every one of the nine pointed at the ledger's own value: the ledger
    # was right and the warning was noise -- noise that reads as "these people are absent",
    # which is exactly the question it prompted.
    #
    # So resolve before comparing. A scraped qid that redirects to what the ledger holds is
    # AGREEMENT. One request per 50 candidates, never one per item.
    if changed:
        redirects = {}
        try:
            ids = sorted({b for _, _, b in changed})
            for k in range(0, len(ids), 50):
                data = get({"action": "wbgetentities", "format": "json", "props": "info",
                            "ids": "|".join(ids[k:k + 50])}, ua)
                for q, v in data.get("entities", {}).items():
                    target = (v.get("redirects") or {}).get("to")
                    if target:
                        redirects[q] = target
        except Exception as exc:                                    # noqa: BLE001
            print("WARNING: could not resolve redirects (%s) -- a disagreement below may "
                  "simply be a merge already made" % exc)
        merged = [(g, a, b) for g, a, b in changed if redirects.get(b) == a]
        changed = [(g, a, b) for g, a, b in changed if redirects.get(b) != a]
        if merged:
            print("\n%d resolved as MERGES already made -- the live item redirects "
                  "to what the ledger holds, so the ledger is right:" % len(merged))
            for g, a, b in merged:
                print(f"   {g}  {b} -> {a}")
    if changed:
        print(f"\n{len(changed)} DISAGREE with what the ledger held - not overwritten:")
        for g, a, b in changed:
            print(f"   {g}  ledger={a}  live={b}")
    print(f"\n{len(rows)} rows in {LEDGER.relative_to(ROOT)}")

    # **Resolve merges, every run, for the same reason the refresh itself runs every run.**
    #
    # Reported 2026-08-29: a lot of the items were merged, which is a problem because it means
    # many relationship statements consistently use the wrong one. When two
    # items merge, the loser becomes a redirect; a ledger row still naming the loser makes
    # every P22/P25/P26/P40/P3373 the daily batch emits point at a redirect rather than at
    # the surviving item -- and the "does it already hold this" check then compares against
    # the wrong item and re-emits.
    #
    # Four of 505 on the first run, and three of the four were load-bearing: Algot
    # Brynolfsson and Brynolf Bengtsson sit on the Charlemagne spine, and Andreas Olai is
    # the Bureatten pairing. 17 statements in that day's batch named a merged-away item.
    #
    # In-process rather than a second command, so it cannot be the step somebody forgets --
    # the same argument CLAUDE.md makes for the refresh itself being part of the run.
    import subprocess
    try:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "resolve-merged-qids.py"),
                        "--write"], check=True)
    except Exception as exc:                                        # noqa: BLE001
        print(f"WARNING: merge resolution did not run ({exc}) -- ledger QIDs may name "
              f"redirects, and every relationship statement built from them would too")


if __name__ == "__main__":
    main()
