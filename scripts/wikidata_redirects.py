#!/usr/bin/env python3
"""Resolve merged (redirected) Wikidata items, so no batch ever names one.

⛔ WHY (Emma, 2026-12-21): "the pipeline appears to be adding properties with Q142391988 in them.
This is not Cometon's current Wikidata ID. It is a merge thing, and it has to, as a top priority
right now, you have to fix the pipeline so that it never tries to do this again, because it's
really annoying how it added the sibling links and such."

What happened: `Q142391988` was merged into `Q142094657` (Brandon Reece Taylorian). The LEDGER
already knew -- reports/garborg-qids.tsv carries "followed redirect Q142391988 -> Q142094657" --
but six P40 and P3373 lines in the published batch still used the dead id as their VALUE, because
they came from a frozen snapshot (reports/one-way-relations-cometan-creations-2026-12-18.tsv)
that nothing re-resolves.

So the guard does not live in any generator. It lives at the single point where the batch is
assembled, where every line from every source must pass through it.

A redirect is the same person, so the fix is to REWRITE to the target, never to blank or drop the
information -- the same reasoning as her rule that a wrong label is replaced, never blanked. The one
case that is dropped is a line that becomes self-referential after rewriting (a person made their
own sibling or child by a merge), which Wikidata would refuse anyway.
"""
import json
import pathlib
import time
import re
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / "reports" / "wikidata-redirects.tsv"
API = "https://www.wikidata.org/w/api.php"
UA = "inochi-no-michikyo/1.0 (genealogy; resolving merged items before any batch)"
QRE = re.compile(r"\b(?:wd:)?(Q\d+)\b")


def _load() -> dict[str, str]:
    out: dict[str, str] = {}
    if CACHE.exists():
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            c = line.split("\t")
            if len(c) >= 2 and c[0].startswith("Q"):
                out[c[0]] = c[1]
    return out


def fetch(qids, known=None, verbose=True) -> dict[str, str]:
    """{dead qid: live qid} for every redirect among `qids`. Cached on disk, append-only."""
    known = dict(known or _load())
    todo = sorted({q for q in qids if q not in known})
    found = {}
    # ⛔ THE LIMIT IS A BUDGET PER WINDOW, NOT A RATE. Measured 2026-12-21 on the label fetch and
    # again here: 1s, 2s and 2.5s all took HTTP 429 part-way through a long run. 4 seconds between
    # chunks of 50 held. A failed lookup must never pass silently as "not a redirect".
    for i in range(0, len(todo), 50):
        if i:
            time.sleep(4.0)
        chunk = todo[i:i + 50]
        url = API + "?" + urllib.parse.urlencode({
            "action": "wbgetentities", "ids": "|".join(chunk), "props": "info",
            "format": "json", "formatversion": "2"})
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}),
                                        timeout=60) as r:
                ents = json.load(r).get("entities", {})
        except Exception as exc:                       # a lookup failure must not silently pass
            if verbose:
                print(f"  redirect lookup failed on {chunk[0]}...: {exc}")
            continue
        for q in chunk:
            e = ents.get(q) or {}
            red = (e.get("redirects") or {}).get("to")
            known[q] = red or ""
            if red:
                found[q] = red
    if todo:
        with open(CACHE, "w", encoding="utf-8", newline="\n") as f:
            f.write("dead\tlive\n")
            for q in sorted(known, key=lambda x: int(x[1:])):
                f.write(f"{q}\t{known[q]}\n")
    return {q: t for q, t in known.items() if t}


def scrub(lines, verbose=True):
    """Rewrite every redirected Q in `lines` to its live target. Returns (lines, rewritten, dropped)."""
    qids = {m for line in lines for m in QRE.findall(line)}
    red = fetch(qids, verbose=verbose)
    if not red:
        return list(lines), 0, 0
    out, rewritten, dropped = [], 0, 0
    for line in lines:
        new = QRE.sub(lambda m: ("wd:" if m.group(0).startswith("wd:") else "") + red.get(m.group(1), m.group(1)), line)
        if new != line:
            rewritten += 1
            cols = new.split("\t")
            # a merge can make a person their own relative; Wikidata refuses that, so drop it here
            if len(cols) >= 3 and cols[0].replace("wd:", "") == cols[2].replace("wd:", ""):
                dropped += 1
                if verbose:
                    print(f"  dropped self-referential after merge: {line}")
                continue
            if verbose:
                print(f"  {line}  ->  {new}")
        out.append(new)
    return out, rewritten, dropped
