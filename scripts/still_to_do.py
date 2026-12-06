# Drops from a QuickStatements batch every line that Wikidata already shows done, so the published batch at
# genealogy.order.life holds only what is still to do (Emma, 2026-11-28: "many of the edits that were proposed on
# genealogy.order.life are things that have been already done"; "any done tasks removed"). Used by
# chain_quickstatements.py on the corrections and the reverse links before the batch is written. Read-only lookups.
#   add      Qa  Pp  Qb [Sx "v" ...]  done when Qa has Pp = Qb and, for each cited Sx "v", a reference carrying it
#   remove  -Qa  Pp  Qb              done when Qa has no Pp = Qb
#   term     Qa  Lxx|Dxx "text"       done when the label or description is already that text
#   CREATE block                      done when an item already carries the person's FamilySearch id (P2889),
#                                     or, with none, its Geni id (P2600), or its Knowledge Graph id (P2671)
# Anything else is kept as it is. A line whose item cannot be read is kept.
import json, re, time, urllib.parse, urllib.request

# ⛔ EVERY STORED Q CARRIES ITS NAMESPACE (Emma, 2026-11-29, via inochi-no-michikyo; "the call is no good" to a bare-Q
# exception for batch files). A batch file stores an item field as wd:Qn (-wd:Qn on a removal); the scripts work on
# bare lines, so a line is made bare on reading (bare) and namespaced on writing (wd). Only whole tab-separated fields
# are touched, never quoted text. QuickStatements gets the bare form only at the sending step (build-pages-site.py).
_BARE_FIELD = re.compile(r"-?Q\d+")
_WD_FIELD = re.compile(r"-?wd:Q\d+")


def wd(line):
    return "\t".join(f.replace("Q", "wd:Q", 1) if _BARE_FIELD.fullmatch(f) else f for f in line.split("\t"))


def bare(line):
    return "\t".join(f.replace("wd:", "", 1) if _WD_FIELD.fullmatch(f) else f for f in line.split("\t"))

UA = {"User-Agent": "genealogy-cometan-daily/1.0 (github.com/EmmaLeonhart/genealogy; read-only lookups)"}
API = "https://www.wikidata.org/w/api.php"


def _get(params):
    url = f"{API}?{urllib.parse.urlencode(params)}"
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60))


def fetch(qids):
    """qid -> entity (claims, labels, descriptions) for every qid that can be read; redirects followed."""
    out, qids = {}, sorted(set(qids))
    for k in range(0, len(qids), 50):
        chunk = qids[k:k + 50]
        r = None
        for wait in (0, 5, 20, 60):   # a read refused under load is read again, so a done line is not kept by mistake
            time.sleep(wait)
            try:
                r = _get({"action": "wbgetentities", "ids": "|".join(chunk), "props": "claims|labels|descriptions",
                          "redirects": "yes", "format": "json"})
                if "entities" in r:
                    break
            except Exception:
                r = None
        if not r or "entities" not in r:
            print(f"still_to_do: could not read {len(chunk)} items from {chunk[0]}; their lines are kept")
            continue
        ents = r.get("entities", {})
        for q in chunk:
            e = ents.get(q)
            if e is None:  # redirected: the API keys it by the target
                e = next((v for v in ents.values() if v.get("redirects", {}).get("from") == q), None)
            if e and "missing" not in e:
                out[q] = e
        time.sleep(1)
    return out


def by_familysearch(fs_id, prop="P2889"):
    try:
        r = _get({"action": "query", "list": "search", "srsearch": f'haswbstatement:"{prop}={fs_id}"', "srlimit": "1",
                  "format": "json"})
    except Exception:
        return None
    hits = r.get("query", {}).get("search", [])
    return hits[0]["title"] if hits else None


def by_label_description(label, description):
    try:
        r = _get({"action": "wbsearchentities", "search": label, "language": "en", "type": "item", "limit": "50",
                  "format": "json"})
    except Exception:
        return None
    return next((h["id"] for h in r.get("search", []) if h.get("label") == label
                 and h.get("description") == description), None)


def _claims(e, prop, value):
    return [c for c in e.get("claims", {}).get(prop, [])
            if c.get("mainsnak", {}).get("datavalue", {}).get("value", {}).get("id") == value]


def _cited(claim, sprop, sval):
    # QuickStatements writes a source as S2889; Wikidata keys the reference snak as P2889. Until 2026-11-30 this looked
    # up "S2889", found nothing, and so kept every cited line as not done (Emma, 2026-11-29: corrections "that have
    # really, really long been done").
    pprop = "P" + sprop[1:] if sprop.startswith("S") else sprop
    for r in claim.get("references", []):
        for s in r.get("snaks", {}).get(pprop, []):
            if s.get("datavalue", {}).get("value") == sval:
                return True
    return False


STMT = re.compile(r'^(-?)(Q\d+)\t(P\d+)\t(Q\d+)((?:\tS\d+\t"[^"]*")*)\s*$')
TERM = re.compile(r'^(Q\d+)\t([LD])([a-z-]+)\t"(.*)"\s*$')
VAL = re.compile(r'^(Q\d+)\t(P\d+)\t("[^"]*"|[+-]\d{4,}-\d\d-\d\dT00:00:00Z/\d+)((?:\t[PS]\d+\t"[^"]*")*)\s*$')
BACK = re.compile(r"^Q\d+\tP\d+\tLAST(?:\t.*)?\s*$")   # a block's back-link, with or without its sources
SRC = re.compile(r'\t(S\d+)\t"([^"]*)"')


def blocks(lines):
    """The batch cut into units: a CREATE with its LAST lines, or a single line."""
    out, cur = [], None
    for l in lines:
        if l == "CREATE":
            cur = [l]; out.append(cur)
        elif cur is not None and (l.startswith("LAST\t") or BACK.match(l)):   # a block's back-link stays with it
            cur.append(l)
        else:
            cur = None; out.append([l])
    return out


def still_to_do(lines):
    """(kept lines, number of lines dropped as done)."""
    units = blocks([bare(l) for l in lines if l.strip()])
    qids = set()
    for u in units:
        m = STMT.match(u[0]) or TERM.match(u[0]) or VAL.match(u[0])
        if m:
            qids.update(re.findall(r"Q\d+", u[0]))
    ent = fetch(qids)
    kept, dropped = [], 0
    for u in units:
        l = u[0]
        done = False
        if l == "CREATE":
            fs = next((m.group(1) for x in u for m in [re.search(r'P2889\t"([^"]+)"', x)] if m), None) or \
                 next((m.group(1) for x in u for m in [re.search(r'S2889\t"([^"]+)"', x)] if m), None)
            # A living person has no FamilySearch id: the block's Geni id, then its Google Knowledge Graph id, marks
            # it done instead, so the Cometan family's creations go out once (2026-12-05).
            key = ("P2889", fs) if fs else next(((p, m.group(1)) for p in ("P2600", "P2671") for x in u
                                                 for m in [re.search(p + r'	"([^"]+)"', x)] if m), None)
            if key:
                done = bool(by_familysearch(key[1], key[0]))
            else:   # no id at all: Wikidata allows one item per English label and description, so that pair is the key
                lab = next((m.group(1) for x in u for m in [re.search(r'^LAST	Len	"([^"]+)"', x)] if m), None)
                des = next((m.group(1) for x in u for m in [re.search(r'^LAST	Den	"([^"]+)"', x)] if m), None)
                done = bool(lab and des and by_label_description(lab, des))
            time.sleep(1)
        elif (m := STMT.match(l)):
            neg, a, p, b, refs = m.groups()
            if a in ent:
                hits = _claims(ent[a], p, b)
                if neg:
                    done = not hits
                else:
                    done = bool(hits) and all(any(_cited(c, s, v) for c in hits) for s, v in SRC.findall(refs))
        elif (m := VAL.match(l)):   # a string or a date value, with qualifiers and sources (the Moon backfill)
            a, p, val, rest = m.groups()
            if a in ent:
                if val.startswith('"'):
                    want = val[1:-1]
                    hits = [c for c in ent[a].get("claims", {}).get(p, [])
                            if c.get("mainsnak", {}).get("datavalue", {}).get("value") == want]
                else:
                    t, prec = val.split("/")
                    hits = [c for c in ent[a].get("claims", {}).get(p, [])
                            if (dv := c.get("mainsnak", {}).get("datavalue", {}).get("value") or {})
                            and isinstance(dv, dict) and dv.get("time") == t and str(dv.get("precision")) == prec]
                quals = re.findall(r'\t(P\d+)\t"([^"]*)"', rest)
                done = bool(hits) and all(
                    any(any(q.get("datavalue", {}).get("value") == v for q in (c.get("qualifiers") or {}).get(qp, []))
                        for c in hits) for qp, v in quals) and \
                    all(any(_cited(c, s, v) for c in hits) for s, v in SRC.findall(rest))
        elif (m := TERM.match(l)):
            q, kind, lang, text = m.groups()
            if q in ent:
                terms = ent[q].get("labels" if kind == "L" else "descriptions", {})
                done = terms.get(lang, {}).get("value") == text
        if done:
            dropped += len(u)
        else:
            kept += u
    return kept, dropped


if __name__ == "__main__":
    import sys
    lines = open(sys.argv[1], encoding="utf-8").read().splitlines()
    kept, dropped = still_to_do(lines)
    print(f"{len(lines)} lines, {dropped} already done, {len(kept)} still to do")
