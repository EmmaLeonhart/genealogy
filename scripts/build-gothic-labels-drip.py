"""Drip-feed 30 Gothic-script labels per pipeline run (Emma, 2026-12-05, via inochi-no-michikyo's queue: "Find the
Gothic labels wikidata project thing on my github and set up the genealogy repo to drip feed in 30 gothic labels every
run from it").

Source: the nine `output/quickstatements/got_names_*.txt` batches of EmmaLeonhart/wikidata-gothic-script-labels,
merged into this repo as the subtree `wikidata-gothic-script-labels/`. Each
batch line gives a person, family name or given name a Gothic-script label in place of the English name copied into
`got` by a 2020s bulk copy, plus a `mul` label where one is missing. None of those batches had been submitted.

Each run:
- reads the cursor `reports/gothic-labels-cursor.txt` (items already handled), takes the next items in file order;
- reads their live labels with ONE wbgetentities request (no retries: on any HTTP error, a 429 above all, nothing is
  written and the cursor stays, so the next run tries the same items);
- emits an item's `Lgot` only when its live `got` label is absent or still Latin script (the copied English). A
  label already in Gothic script, someone's own, is never replaced; `Lmul` only when the item has no `mul` label;
- stops at 30 `Lgot` lines, writes them to `reports/wikidata-gothic-labels.txt` (this run's batch, for Emma to paste;
  QuickStatements, never sent from here), appends them to `reports/gothic-labels-emitted.tsv` with the date, and
  advances the cursor past every item it looked at.

Every Q is stored wd:Qn (the namespace rule, 2026-11-29): the source, this batch and the log; strip it when pasting
(still_to_do.bare, or inochi-no-michikyo's scripts/qs_paste.py). This batch is its own file: genealogy.order.life's published batch stays the corrections and Cometan's chains only.
"""
import datetime
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PER_RUN = 30
LOOK_AT = 50  # one wbgetentities request; enough items that a few skips still leave 30
API = "https://www.wikidata.org/w/api.php"
AGENT = "genealogy-pipeline/1.0 (label drip; one request per run)"
GOTHIC = re.compile(r"[𐌰-𐍏]")
CYRILLIC = re.compile(r"[Ѐ-ӿԀ-ԯⷠ-ⷿꙀ-ꚟ]")


def keep_gothic(lang, cur):
    """A got label already in Gothic script is someone's own: never replaced."""
    return bool(cur) and bool(GOTHIC.search(cur))


def keep_other(lang, cur):
    """tok: added only where the item has none (Toki Pona is Latin script, so a copy cannot be told from a real one).
    cu, tt: the batch replaces an English name copied in Latin script; a label already in Cyrillic is kept."""
    if not cur:
        return False
    return True if lang == "tok" else bool(CYRILLIC.search(cur))


# Two drips, both from EmmaLeonhart/wikidata-gothic-script-labels: `gothic` (Emma, 2026-12-05: "drip feed in 30
# gothic labels every run") and `other` (Emma, 2026-12-05: "From the same repo drip feed in 30 other
# underrepresented language labels": its Toki Pona people, and its Old Church Slavonic and Tatar mass-copy repairs).
# The batches are read straight from the subtree (Emma, 2026-12-05: "merge in the gothic labels with subtree into
# genealogy.order.life"). It stores bare Qs, as its own repo does; they are namespaced wd: as they are read.
QS = REPO / "wikidata-gothic-script-labels" / "output" / "quickstatements"

SETS = {
    "gothic": dict(source=sorted(QS.glob("got_names_*.txt")), name="Gothic-script labels",
                   cursor=REPO / "reports" / "gothic-labels-cursor.txt",
                   out=REPO / "reports" / "wikidata-gothic-labels.txt",
                   log=REPO / "reports" / "gothic-labels-emitted.tsv",
                   langs=("got",), extra=("mul",), keep=keep_gothic,
                   # PLAIN (Emma, 2026-12-05: "drip feed 10 edits from the labels file every daily pipeline run";
                   # "You're supposed to overwrite the Gothic labels, and you're supposed to put on the multi-language
                   # label"): the next 10 lines of the source batch as written, whole items only, no live check, plus
                   # her own item's lines; compose-published-batch.py appends this file to the published batch, whose
                   # still_to_do check drops what is already live.
                   plain=True, per_run=10, letters=True,
                   note="Lgot letter by letter from the item's own mul/en label: overwrites; Lmul is put on."),
    "other": dict(source=[f for pre in ("tok_people", "cu_masscopy", "tt_masscopy") for f in sorted(QS.glob(pre + "_*.txt"))], name="Toki Pona, Old Church Slavonic and Tatar labels",
                  cursor=REPO / "reports" / "other-labels-cursor.txt",
                  out=REPO / "reports" / "wikidata-other-labels.txt",
                  log=REPO / "reports" / "other-labels-emitted.tsv",
                  langs=("tok", "cu", "tt"), extra=(), keep=keep_other,
                  note="tok only where the item has none; cu and tt only over a Latin-script copy."),
}
SOURCE = SETS["gothic"]["source"]

# Emma's own item (Emma, 2026-12-05: "Make the genealogy repo pipeline add my korean label and gothic label to my
# item"; her explicit word, the one exception to "her own item is never edited"). Written at the top of the Gothic
# batch every run, as written ("my items lines are supposed to be put in this thing", 2026-12-05); the published
# batch's still_to_do check drops a line already live (own_lines below is the older, missing-only form). got: the Gothic repo's to_gothic("Emma Leonhart", "en") (English-language
# people use English pronunciation there). ko: her item already carries 엠마 레온하트 (2026-12-05), which matches her
# ja label's reading of Leonhart (レオンハート), so it stays; the line is only a backstop should it ever go missing.
# got, from 2026-12-07: by Wulfila's rules for Greek and Latin names (Emma, 2026-12-07: "I would say Wulfila's rules
# for Greek and Latin names"; "there needs to be an O in Leonhart"): short e as 𐌰𐌹 (Ἔμμα), Leon as Greek Λέων with
# its long omega, 𐌻𐌰𐌹𐍉𐌽. Not the English-pronunciation 𐌰𐌹𐌼𐌼𐌰 𐌻𐌰𐌹𐌽𐌷𐌰𐍂𐍄 that dropped the o.
# el, ru, uk (Emma, 2026-12-07: "I want it to also have my name in ... Greek, Ukrainian, and Russian"): Έμμα Λέονχαρτ
# (h as χ, as Greek writes German names); Эмма Леонхарт; Емма Леонгарт (Ukrainian writes a foreign h as г).
OWN = {"wd:Q140568870": {"got": "𐌰𐌹𐌼𐌼𐌰 "
                                 "𐌻𐌰𐌹𐍉𐌽𐌷𐌰𐍂𐍄",
                         "el": "Έμμα Λέονχαρτ",
                         "ru": "Эмма Леонхарт",
                         "uk": "Емма Леонгарт",
                         # Her primary Korean name (order.life d617bdf824, "Emma's primary Korean name is 이명월"):
                         # replaces the wrong live 엠마 레온하트 (Emma, 2026-12-05: "it has the wrong Korean name").
                         "ko": "이명월",
                         # Her Semantic Scholar author id (Emma, 2026-12-05: "adding the Semantic Scholar author
                         # ID"; the profile lists her Sutra and RAN papers, wd:Q140568717 and wd:Q140568719).
                         # A statement, added only while the item has no P4012.
                         "P4012": "2438602746"}}
SETS["gothic"]["own"] = OWN


def own_lines(own, live):
    """Lines for `own` items whose live label in that language (or statement for that property) is missing.
    Never a replacement."""
    out = []
    for qid, want in own.items():
        have = live.get(qid)
        if have is None:
            continue
        for key, val in want.items():
            if key.startswith("P"):  # a statement: only while the item has none for that property
                if key not in have.get("_props", ()):
                    out.append(f'{qid}\t{key}\t"{val}"')
            elif not have.get(key):
                out.append(f'{qid}\tL{key}\t"{val}"')
    return out


def items(paths=SOURCE):
    """[(wd:qid, {lang: label})] in file order (the files in the order given), one entry per item."""
    order, by = [], {}
    lines = [ln for p in ([paths] if isinstance(paths, Path) else paths) for ln in p.read_text(encoding="utf-8").splitlines()]
    for line in lines:
        parts = line.split("\t")
        if len(parts) != 3 or not parts[1].startswith("L"):
            continue
        qid, lang, val = parts[0], parts[1][1:], parts[2].strip().strip('"')
        qid = qid if qid.startswith("wd:") else "wd:" + qid
        if qid not in by:
            by[qid] = {}
            order.append(qid)
        by[qid][lang] = val
    return [(q, by[q]) for q in order]


def choose(batch, live, per_run=PER_RUN, langs=("got",), extra=("mul",), keep=keep_gothic):
    """(lines, looked_at): the QuickStatements lines for this run and how many items were looked at.

    At most `per_run` lines in `langs` (an item's lines are never split across runs: an item that would pass the cap
    waits for the next run); `extra` languages (Gothic's mul) ride along only where the item has none. `live` is
    {qid: {lang: label}}; an item missing from it (deleted, merged) is skipped. Pure, so the tests need no network."""
    lines, main, looked = [], 0, 0
    for qid, want in batch:
        if main >= per_run:
            break
        have = live.get(qid)
        mine = [] if have is None else [l for l in langs if l in want and not keep(l, have.get(l, ""))]
        if main + len(mine) > per_run:
            break
        looked += 1
        if not mine:
            continue
        for l in mine:
            lines.append(f'{qid}\tL{l}\t"{want[l]}"')
        main += len(mine)
        for l in extra:
            if want.get(l) and not have.get(l):
                lines.append(f'{qid}\tL{l}\t"{want[l]}"')
    return lines, looked


def fetch(qids, languages="got|mul"):
    """Live labels, keyed wd:Qn like everything stored here; the namespace is stripped only for the request."""
    bare = [q.split(":", 1)[1] if q.startswith("wd:") else q for q in qids]
    url = API + "?" + urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(bare), "props": "labels|claims",
                                               "languages": languages, "format": "json", "maxlag": "5"})
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=60) as fh:
        data = json.loads(fh.read().decode("utf-8"))
    if "error" in data:
        raise RuntimeError(data["error"].get("code", "api error"))
    out = {}
    for q, e in (data.get("entities") or {}).items():
        if "missing" in e or e.get("redirects"):
            continue
        out["wd:" + q] = {k: v.get("value", "") for k, v in (e.get("labels") or {}).items()}
        out["wd:" + q]["_props"] = tuple(e.get("claims") or ())  # properties with statements (own-item P4012)
    return out


# ⛔ LETTER BY LETTER, NOT BY PRONUNCIATION (Emma, 2026-12-07): "we're more trying to transliterate than we are trying
# to transcribe"; "It probably should be letter by letter with like some variation. It definitely should not be ...
# aggressively phonetic to the point that it loses as much as it did. Like look at the rules for transliterating
# between Greek, Latin, and Cyrillic, because Gothic is essentially within that family." The source batches were
# written by the Gothic repo's English-pronunciation to_gothic (Emma -> 𐌰𐌹𐌼𐌼𐌰, Leonhart -> 𐌻𐌰𐌹𐌽𐌷𐌰𐍂𐍄 with the o
# lost), so their Lgot values are not used: each item's Gothic label is scripts/gothic.py's gothic() of its own live
# mul (else en) label, the transliteration every Cometan label uses. An item whose name does not come out wholly in
# Gothic letters gets no line. The source still decides which items, and in what order.
import importlib.util as _ilu
_gs = _ilu.spec_from_file_location("gothic_letters", REPO / "scripts" / "gothic.py")
_gm = _ilu.module_from_spec(_gs)
_gs.loader.exec_module(_gm)
gothic_letters = _gm.gothic


def latin_name(have):
    return (have or {}).get("mul") or (have or {}).get("en") or ""


def letter_by_letter(lines, live):
    """The batch's Lgot lines with their values rewritten from the item's live Latin label; dropped where there is
    none or it does not transliterate wholly. Other lines pass unchanged."""
    out = []
    for ln in lines:
        q, key, *_ = ln.split("	") + [""]
        if key == "Lgot":
            g = gothic_letters(latin_name(live.get(q)))
            if not g:
                continue
            ln = f'{q}	Lgot	"{g}"'
        out.append(ln)
    return out


def relabel_emitted(log, live, own=()):
    """Every Gothic label this drip already sent in the pronunciation form, written again letter by letter while the
    item still holds exactly what was sent (a label anybody changed since is theirs and left alone)."""
    sent = {}
    if log.exists():
        for row in log.read_text(encoding="utf-8").splitlines():
            f = row.split("	")
            if len(f) >= 4 and f[2] == "Lgot" and f[1] not in own:
                sent[f[1]] = f[3].strip('"')
    out = []
    for q, val in sent.items():
        have = live.get(q)
        if not have or have.get("got") != val:
            continue
        g = gothic_letters(latin_name(have))
        if g and g != val:
            out.append(f'{q}	Lgot	"{g}"')
    return out


def main(which="gothic") -> int:
    cfg = SETS[which]
    all_items = items(cfg["source"])
    done = int(cfg["cursor"].read_text().strip()) if cfg["cursor"].exists() else 0
    batch = all_items[done:done + LOOK_AT - len(cfg.get("own", {}))]  # wbgetentities takes 50 ids at most
    if not batch:
        print(f"{cfg['name']}: all {len(all_items)} items handled; nothing left to drip.")
        cfg["out"].write_text(f"# {cfg['name']}: the source is used up.\n", encoding="utf-8", newline="\n")
        return 0
    if cfg.get("plain"):
        # Her own item's lines every run, as written (still_to_do in the compose step drops a line already live).
        lines = [f'{q}\t{k}\t"{v}"' if k.startswith("P") else f'{q}\tL{k}\t"{v}"'
                 for q, want in cfg.get("own", {}).items() for k, v in want.items()]
        main_lines, looked = [], 0
        for qid, want in batch:
            item = [f'{qid}\tL{l}\t"{v}"' for l, v in want.items()]
            if len(main_lines) + len(item) > cfg["per_run"]:
                break
            main_lines += item
            looked += 1
        lines += main_lines
        if cfg.get("letters"):
            sent = []
            if cfg["log"].exists():
                sent = sorted({r.split("	")[1] for r in cfg["log"].read_text(encoding="utf-8").splitlines()
                               if len(r.split("	")) > 2 and r.split("	")[2] == "Lgot"} - set(cfg.get("own", {})))
            ids = list(dict.fromkeys([q for q, _ in batch[:looked]] + sent))
            try:
                live = {}
                for k in range(0, len(ids), 50):
                    live.update(fetch(ids[k:k + 50], "got|mul|en"))
            except Exception as exc:  # noqa: BLE001 -- any failure, maxlag or a 429 above all, stops this run's drip
                print(f"{cfg['name']}: Wikidata read failed ({exc}); nothing written, cursor stays at {done}.")
                return 0
            own_n = sum(len(w) for w in cfg.get("own", {}).values())
            lines = lines[:own_n] + relabel_emitted(cfg["log"], live, cfg.get("own", {})) + letter_by_letter(lines[own_n:], live)
    else:
        try:
            own = cfg.get("own", {})
            extra_langs = sorted({l for w in own.values() for l in w if not l.startswith("P")} - set(cfg["langs"] + cfg["extra"]))
            live = fetch([q for q, _ in batch] + list(own), "|".join(cfg["langs"] + cfg["extra"] + tuple(extra_langs)))
        except Exception as exc:  # noqa: BLE001 -- any failure, a 429 above all, stops this run's drip
            print(f"{cfg['name']}: Wikidata read failed ({exc}); nothing written, cursor stays at {done}.")
            return 0
        lines, looked = choose(batch, live, langs=cfg["langs"], extra=cfg["extra"], keep=cfg["keep"])
        lines = own_lines(own, live) + lines
    today = datetime.date.today().isoformat()
    head = [f"# {cfg['name']}, {today}: items {done + 1}-{done + looked} of {len(all_items)}",
            f"# from {QS.relative_to(REPO).as_posix()} (the wikidata-gothic-script-labels subtree).",
            f"# Paste into QuickStatements, stripping wd: first. {cfg['note']}", ""]
    cfg["out"].write_text("\n".join(head + lines) + "\n", encoding="utf-8", newline="\n")
    with cfg["log"].open("a", encoding="utf-8", newline="\n") as fh:
        for ln in lines:
            fh.write(f"{today}\t{ln}\n")
    cfg["cursor"].write_text(f"{done + looked}\n", encoding="utf-8", newline="\n")
    print(f"{cfg['name']}: {len(lines)} lines from {looked} items; cursor {done + looked}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "gothic"))
