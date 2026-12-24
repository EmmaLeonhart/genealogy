# Cometan's chains, the daily run (Emma, 2026-11-26: "we're intended to be like, essentially, a daily run of Comiton
# edits"; "there should be only one batch at all that's ever published"). Moved here from Emma's inochi-no-michikyo repo
# with his tree (targets/brandon-reese-taylor). Chains from his relatives on Wikidata down to Cometan (Q142094657): each
# day's ring creates the next person on each chain, linked to an item that already exists; living people are never
# created. Daily, by .github/workflows/cometan-daily.yml:
#   1. each chain's next person is looked up on Wikidata by FamilySearch id (haswbstatement:P2889); a hit goes into the
#      ledger reports/cometan/chain-qids.tsv, so the chain advances once a batch has been run, with no hand step;
#   2. the reverse links between people who both have items are written with Q numbers. LAST only on the new person's
#      own lines, plus ONE back-link as each creation block's last line: QuickStatements' new server moves LAST on every
#      command (inochi-no-michikyo research/last-explained.md), so only the first line naming another item gets it right;
#   3. reports/wikidata-cometan-day.txt = reports/wikidata-corrections.txt (on top) + the day's ring, no comment lines:
#      the one batch published at genealogy.order.life.
#   4. nobody is created without a FamilySearch or Geni id: the chain stops at such a person;
#   5. every statement but P31 cites the person's Geni (S2600) and FamilySearch (S2889) ids, as Garborg does.
#   PYTHONPATH= python scripts/cometan/chain_quickstatements.py
import collections, csv, datetime, os, re, runpy

G = runpy.run_path("scripts/cometan/synoptic.py")
anc, A_par, A_ch, A_sp = G["anc"], G["A_par"], G["A_ch"], G["A_sp"]
a2f, a2g, year, TARGETS, find, path_to = G["a2f"], G["a2g"], G["year"], G["TARGETS"], G["find"], G["path_to"]
ME = G["ANC_ME"]
COMETAN_QID = "Q142094657"
THIS_YEAR = datetime.date.today().year
OUT = "reports/cometan"
LEDGER = f"{OUT}/chain-qids.tsv"

qid_of = {}   # Ancestry id -> QID, for people who already have an item
if os.path.exists(LEDGER):
    for row in csv.DictReader(open(LEDGER, encoding="utf-8"), delimiter="\t"):
        if row.get("qid", "").removeprefix("wd:").startswith("Q"):
            qid_of[row["ancestry"]] = row["qid"].removeprefix("wd:")  # stored wd:Qn (2026-11-29)

import json, time, urllib.parse, urllib.request
UA = {"User-Agent": "genealogy-cometan-daily/1.0 (github.com/EmmaLeonhart/genealogy; read-only lookups)"}


def recent_creations():
    """FamilySearch id -> QID for the items the batch account created lately, read from its contributions, which show a
    new item at once (Wikidata's search index can lag behind a run; Emma, 2026-11-28: "I need to be able to do a run
    that actually builds on the moon stuff")."""
    out, qids = {}, []
    q = urllib.parse.urlencode({"action": "query", "list": "usercontribs", "ucuser": "日巫女", "ucshow": "new",
                                "ucnamespace": "0", "uclimit": "500", "ucprop": "title", "format": "json"})
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(f"https://www.wikidata.org/w/api.php?{q}", headers=UA), timeout=60))
        qids = [c["title"] for c in r.get("query", {}).get("usercontribs", [])]
    except Exception:
        return out
    for k in range(0, len(qids), 50):
        q = urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(qids[k:k + 50]), "props": "claims",
                                    "format": "json"})
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(f"https://www.wikidata.org/w/api.php?{q}", headers=UA), timeout=60))
        except Exception:
            continue
        for qid, e in r.get("entities", {}).items():
            for c in e.get("claims", {}).get("P2889", []):
                v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
                if v:
                    out.setdefault(v, set()).add(qid)
        time.sleep(1)
    return {fs: next(iter(s)) for fs, s in out.items() if len(s) == 1}

RECENT = recent_creations()


def wd_by_familysearch(fs_id):
    """The item carrying this FamilySearch id, if exactly one does: the account's own fresh creations first, then
    Wikidata's search."""
    if fs_id in RECENT:
        return RECENT[fs_id]
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": f"haswbstatement:P2889={fs_id}",
                                "srlimit": "2", "format": "json"})
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(f"https://www.wikidata.org/w/api.php?{q}", headers=UA), timeout=60))
    except Exception:
        return None
    hits = [h["title"] for h in r.get("query", {}).get("search", [])]
    return hits[0] if len(hits) == 1 else None


def living(i):
    p = anc[i]
    if p["dt"]:
        return False
    by = year(p["bt"])
    if by is None:
        # No dates at all: possibly living, unless a child was born over 100 years ago (William Martin, father of
        # Esther Martin b. 1760, was held as "living" by the parent ring on 2026-12-15).
        kids = [year(anc[c]["bt"]) for c in A_ch.get(i, ()) if c in anc]
        return not any(k is not None and k <= THIS_YEAR - 100 for k in kids)
    return by > THIS_YEAR - 100

def rel(x, y):
    """y's relation to x: father, mother, child or spouse."""
    if A_par[x]["F"] == y: return "father"
    if A_par[x]["M"] == y: return "mother"
    if y in A_ch[x]: return "child"
    if y in A_sp[x]: return "spouse"
    return "?"

PROP = {"father": "P22", "mother": "P25", "child": "P40", "spouse": "P26"}

def qs_date(s):
    y = year(s)
    return f"+{y:04d}-00-00T00:00:00Z/9" if y else None

# The standard description, as scripts/build-garborg-day.py's life_description writes it (Emma, 2026-11-28: "Give
# actual standardized descriptions"; 2026-09-19: "($DATE_OF_BIRTH - $DATE_OF_DEATH) should be the descriptions we make
# on individuals. Include the gedcom qualifiers"): `11 May 1783 Eccleston, Lancashire, England, United Kingdom - 17 Aug
# 1841 Zarahelma, ...`, `born circa 1415 Sizergh Castle, ...`, `died 1758`. Qualifiers written out (ABT and Ancestry's
# "Abt."/"About" -> circa), the raw place string, no relationship phrase, at most 240 characters.
MONTHS = {m.upper(): m for m in ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")}
QUAL = {"ABT": "circa", "ABOUT": "circa", "C": "circa", "CA": "circa", "CIRCA": "circa", "AFT": "Aft", "AFTER": "Aft",
        "BEF": "Bef", "BEFORE": "Bef", "EST": "Est", "CAL": "Cal", "BET": "Bet", "AND": "and", "FROM": "From", "TO": "to"}
def desc_date(s):
    s = re.sub(r"-00-00\b|-00\b", "", (s or "").replace(":", " "))          # Ancestry's "About:1510-00-00"
    s = re.sub(r"^[cC](?=\d)", "c ", s.strip())                              # "c1480"
    out = []
    for tok in s.split():
        t = tok.rstrip(".").upper()
        if t in ("UNKNOWN", "DECEASED"): return ""
        out.append(QUAL.get(t) or MONTHS.get(t[:3] if t[:3] in MONTHS and t.isalpha() else t) or tok)
    return " ".join(out)
PLACE_RELATION_RE = re.compile(r"[\s,;-]*(?:\?\s*)?\b(?:son|daughter|child|father|mother|wife|husband|spouse|brother|"
                               r"sister|widow|widower)\s+(?:of|av|til|till)\b.*$", re.I)
def life_description(p):
    def side(d, pl):
        pl = PLACE_RELATION_RE.split(" ".join((pl or "").split()), 1)[0].rstrip(" -,;?.")
        pl = ", ".join(x.strip() for x in pl.split(",") if x.strip())       # "Yorkshire, , England"
        return " ".join(x for x in (desc_date(d), pl) if x)
    born, died = side(p["bt"], p.get("bp")), side(p["dt"], p.get("dp"))
    out = f"{born} - {died}" if born and died else f"born {born}" if born else f"died {died}" if died else ""
    return out[:240].rstrip(" -,")

def ref(i):
    """The citation for a statement about i: its Geni id (S2600) and FamilySearch id (S2889), as the Garborg generator
    cites (scripts/build-garborg-day.py). External ids are what becomes the citation (2026-11-27)."""
    return (f'\tS2600\t"{a2g[i]}"' if i in a2g else "") + (f'\tS2889\t"{a2f[i]}"' if i in a2f else "")


# The main pipeline's label code, not a copy of it (Emma, 2026-11-29: "They all need their multi-language labels, their
# Japanese, Chinese, Korean labels"): build-garborg-day.py's label_in and its transliteration table, imported the way
# build-familysearch-day.py's garborg() does. Until 2026-11-29 this run wrote a bare Len and nothing else.
import importlib.util
_spec = importlib.util.spec_from_file_location("garborg_day", "scripts/build-garborg-day.py")
GD = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(GD)
TABLE = GD.translit()
_gspec = importlib.util.spec_from_file_location("gothic", "scripts/gothic.py")
_G = importlib.util.module_from_spec(_gspec)
_gspec.loader.exec_module(_G)
gothic = _G.gothic
# ⛔ NO GOTHIC LABELS (Emma, 2026-12-09: "Remove Gothic labels from the pipeline. They are way too consistently bad").
GOTHIC_LABELS = False
# P1810 on a Geni id is the name GENI gives that profile (2026-08-28), as the main pipeline writes it: display_name in
# reports/display-names.csv, through build-subject-named-as-backfill.py's own reader and its private/NN exclusion.
# Before 2026-12-05 this run wrote the Ancestry tree's name there; that name stays the fallback where the tree has no
# usable display name, and stays on P2889.
_sspec = importlib.util.spec_from_file_location("subject_named_as", "scripts/build-subject-named-as-backfill.py")
_SN = importlib.util.module_from_spec(_sspec)
_sspec.loader.exec_module(_SN)
if not _SN.DISPLAY.exists() and _SN.DISPLAY.with_suffix(".csv.gz").exists():
    import gzip, shutil as _sh   # the .gz is the tracked copy; the plain CSV is rebuilt in CI
    with gzip.open(_SN.DISPLAY.with_suffix(".csv.gz"), "rb") as _src, open(_SN.DISPLAY, "wb") as _dst:
        _sh.copyfileobj(_src, _dst)
GENI_DISPLAY = _SN.display_names()

def geni_named(gid, fallback):
    d = GENI_DISPLAY.get(str(gid or ""), "")
    return GD.qs(d) if d and not _SN.carries_marker(d) else fallback
LATIN_RE = re.compile(r"^[\x00-\x7FÀ-ɏḀ-ỿ'’ .,-]+$")

def label_lines(subject, name, have=None):
    """mul/en/ja/zh/ko/got label lines for a name, only into empty slots (`have`: the item's current labels). ja/zh/ko
    come from label_in, which gives nothing unless every token is in the table; mul is Latin-script only."""
    have = have or {}
    name = GD.qs(name)
    if not name:
        return []
    out = []
    if "mul" not in have and LATIN_RE.match(name):
        out.append(f'{subject}\tLmul\t"{name}"')
    if "en" not in have:
        out.append(f'{subject}\tLen\t"{name}"')
    for lang, v in zip(("ja", "zh", "ko"), GD.label_in(name, TABLE)):
        if v and lang not in have:
            out.append(f'{subject}\tL{lang}\t"{v}"')
    # Gothic, in the Gothic alphabet (Emma's yes of 2026-11-29: Gothic labels written to Wikidata, through this repo
    # only); only where the whole name transliterates.
    got = gothic(name)
    # An empty slot, or one still holding what the pre-2026-12-07 rules wrote (v and y as 𐍅, ck as one 𐌺), which is
    # rewritten (Emma, 2026-12-07: "Yes, you should be correcting the labels"). A Gothic label anybody else wrote stays.
    old = have.get("got", {}).get("value") if isinstance(have.get("got"), dict) else have.get("got")
    if GOTHIC_LABELS and got and ("got" not in have or (old != got and old == gothic(name, legacy=True))):
        out.append(f'{subject}\tLgot\t"{got}"')
    return out


def creation(i, link_prop, link_qid, comment, back_prop=None):
    p = anc[i]
    r = ref(i)
    assert r and i in a2f, f"{i} has no FamilySearch id: never created"
    lines = [f"# {comment}", "CREATE"] + label_lines("LAST", p["name"]) + ["LAST\tP31\tQ5"]
    desc = life_description(p)
    if desc:
        lines.append(f'LAST\tDen\t"{desc}"')
    if p["sex"] in ("M", "F"):
        lines.append(f"LAST\tP21\t{'Q6581097' if p['sex'] == 'M' else 'Q6581072'}{r}")
    for prop, s in (("P569", p["bt"]), ("P570", p["dt"])):
        d = qs_date(s)
        if d: lines.append(f"LAST\t{prop}\t{d}{r}")
    named = GD.qs(p["name"])   # P1810 subject named as on each id, as the main pipeline writes it
    if i in a2f: lines.append(f'LAST\tP2889\t"{a2f[i]}"' + (f'\tP1810\t"{named}"' if named else ""))
    if i in a2g:
        gnamed = geni_named(a2g[i], named)
        lines.append(f'LAST\tP2600\t"{a2g[i]}"' + (f'\tP1810\t"{gnamed}"' if gnamed else ""))
    if link_prop and link_qid:
        lines.append(f"LAST\t{link_prop}\t{link_qid}{r}")
    if back_prop and link_qid:
        # The back-link on the same day (Emma, 2026-11-28: "the creations of the day are then immediately followed by
        # the next day links them in. That's just kind of weird."). On the new server the FIRST line after a CREATE
        # that names another item still gets LAST right, so it is the block's last line and the next line is a CREATE.
        # The server drops that line's source (inochi-no-michikyo research/quickstatements-change-2026-11.md), so it is
        # written without one; the next build finds the link without its FamilySearch source and adds it by Q number.
        lines.append(f"{link_qid}\t{back_prop}\tLAST")
    return lines

# every relative with an item is known on every chain, and nobody is created twice
target_qid = {}
for qid, label_, pre, y, why in TARGETS:
    t = find(pre, y)
    if t:
        target_qid[t] = qid
created = set()
new_ledger, back = [], []

plan, batch = [], ["# Cometan chains, today's ring. Each item is created linked to an item that already exists,",
                   "# with its back-link as the block's last line; the next ring comes once these QIDs are in the ledger."]
for qid, label_, pre, y, why in TARGETS:
    t = find(pre, y)
    p = path_to(t) if t else None
    if not p:
        continue
    chain = p[::-1]                      # relative ... Cometan
    known = {chain[0]: qid, ME: COMETAN_QID}
    known.update({i: q for i, q in target_qid.items() if i in chain})
    known.update({i: q for i, q in qid_of.items() if i in chain})
    for i in chain:                      # the chain's next unknown person: created yet?
        if i not in known and i in a2f:
            q = wd_by_familysearch(a2f[i]); time.sleep(1)
            if q:
                known[i] = qid_of[i] = q
                new_ledger.append((i, q, anc[i]["name"]))
                continue
            break
    for k in range(1, len(chain)):       # reverse links between neighbours that both have items, Q numbers only
        a, b = chain[k - 1], chain[k]
        if a in known and b in known and known[a] != known[b]:
            r = rel(a, b)                # b's relation to a
            inv = {"father": "child", "mother": "child", "spouse": "spouse"}.get(r) or                   ({"M": "father", "F": "mother"}.get(anc[a]["sex"]) if r == "child" else None)
            src = ref(b) or ref(a)       # cited to the newer end's record, else the older's; never uncited
            if not src:
                continue
            if r in PROP: back.append(f"{known[a]}\t{PROP[r]}\t{known[b]}{src}")
            if inv in PROP: back.append(f"{known[b]}\t{PROP[inv]}\t{known[a]}{src}")
    stop = None
    for k, i in enumerate(chain):
        status = ("has item " + known[i]) if i in known else ("living: not created" if living(i) else
                  "to create" if i in a2f else "no FamilySearch id: not created")
        if status.startswith("living") and stop is None and i != ME:
            stop = k
        plan.append({"relative": label_, "relative_qid": qid, "step": k, "ancestry": i, "name": anc[i]["name"],
                     "born": year(anc[i]["bt"]) or "", "died": year(anc[i]["dt"]) or "",
                     "familysearch": a2f.get(i, ""), "geni": a2g.get(i, ""),
                     "relation_to_previous": "" if k == 0 else rel(chain[k - 1], i), "status": status})
    # ⛔ EVERY RUN ADDS EVERYONE IN THE CHAIN (Emma, 2026-12-02, via pc-manager: "Make sure each pipeline run adds
    # everyone in the chain"), up to the first living person or the first with no FamilySearch id; it was one person a
    # chain a run. A person next to one who already has an item is created linked to them. A person whose neighbour is
    # created in this same run is created with its ids and no link (LAST cannot name the item created before it); the
    # next run finds both by FamilySearch id and the reverse links above connect them.
    end = stop if stop is not None else len(chain) - 1
    for k in range(1, end + 1):
        i, prev = chain[k], chain[k - 1]
        if i in known or i in created:
            continue
        if living(i) or i not in a2f:
            break
        if prev in created:
            created.add(i)
            batch += creation(i, None, None, f"{label_} chain, step {k}: {anc[i]['name']}, created this run beside "
                                             f"{anc[prev]['name']}; linked next run")
            continue
        # Nobody is created without an external identifier (Emma, 2026-11-27, of Thomas Moon, Hannah Moon and others
        # created "with no external identifiers whatsoever": "It's kind of baffling that you are doing that."): a person
        # with neither a FamilySearch nor a Geni id is not created, and the chain waits there. And from 2026-12-06 a
        # FamilySearch id is required (Emma: "A FamilySearch ID is necessary for every single creation"; a Geni id
        # alone is not enough): the chain waits at a person with none until they are put on FamilySearch.
        if prev in known and not living(i) and i in a2f:
            r = rel(i, prev)             # prev's relation to i, stated on the new item i
            if r in PROP:
                created.add(i)
                batch += creation(i, PROP[r], known[prev], f"{label_} chain, step {k}: {anc[i]['name']}, "
                                                            f"{r} is {anc[prev]['name']} ({known[prev]})",
                                  PROP.get(rel(prev, i)))   # i's relation to prev, stated on prev
                continue
        break

# ⛔ NINE NEIGHBOURHOOD PEOPLE A RUN (Emma, 2026-12-02, via pc-manager: "plus 9 people who are connected within the
# same neighbourhood but are not in any chain"; George Cowperthwaite, FamilySearch MKDZ-5VG, 1796-1866, is the entry
# point). Outward from him through people who have items: each relative in his tree who is in no chain, dead, has a
# FamilySearch id and no item yet is created linked to the relative with an item beside them, nine a run.
NEIGHBOURHOOD, ENTRY_FS, LOOKUPS = 9, "MKDZ-5VG", 60
in_chain = {row["ancestry"] for row in plan}
have = {**target_qid, **qid_of}
entry = next((i for i, f in a2f.items() if f == ENTRY_FS), None)
if entry is not None and entry not in have:
    q_ = wd_by_familysearch(ENTRY_FS)
    if q_:
        have[entry] = qid_of[entry] = q_
made, looked, seen = 0, 0, set()
frontier = collections.deque([entry] if entry in have else [])
while frontier and made < NEIGHBOURHOOD and looked < LOOKUPS:
    j = frontier.popleft()
    if j in seen:
        continue
    seen.add(j)
    for i in sorted(({A_par[j]["F"], A_par[j]["M"]} | set(A_ch[j]) | set(A_sp[j])) - {None}, key=str):
        if i not in anc or i in seen or i == ME:
            continue
        if i in have:
            frontier.append(i)
            continue
        if i in in_chain or i in created or living(i) or i not in a2f:
            continue
        looked += 1
        q_ = wd_by_familysearch(a2f[i]); time.sleep(1)
        if q_:
            have[i] = qid_of[i] = q_
            new_ledger.append((i, q_, anc[i]["name"]))
            frontier.append(i)
            continue
        r_ = rel(i, j)                   # j's relation to i, stated on the new item i
        if r_ in PROP and made < NEIGHBOURHOOD:
            created.add(i)
            made += 1
            batch += creation(i, PROP[r_], have[j], f"neighbourhood of George Cowperthwaite: {anc[i]['name']}, "
                                                    f"{r_} is {anc[j]['name']} ({have[j]})", PROP.get(rel(j, i)))
print(f"neighbourhood: {made} creations, {looked} lookups, from "
      f"{'George Cowperthwaite' if entry in have else 'no entry point'}")

# ⛔ BOTH PARENTS, ALL AT ONCE: THE PARENT RING (Emma, 2026-12-15: "we are always supposed to be creating both parents
# at a time if there are two parents. And we have a bunch of 'parental debt' where one of two parents exists there. And
# that needs to be addressed immediately in one go"; "a 'ring' thing where these parents that exist in our data but were
# not added are added pretty much all at once. They are as essential as two-way linking"). The chains above walk one
# line, so each chain person got only the parent on the chain. Here every person with an item gets every parent our
# tree has: found on Wikidata by FamilySearch id, the two-way parent/child links are written; not found, the parent is
# created this run, linked both ways, with no cap. The rules for every creation hold: never the living, never without
# a FamilySearch id, never onto Cometan's item beyond cometan_ok. What cannot be created is listed in
# reports/cometan/parental-debt.tsv, so the debt stays visible. Two parents who both have items get P26 both ways.
debt = []
have.update(qid_of)
for x in sorted(list(have), key=str):
    if x not in anc or x == ME:
        continue
    for role in ("F", "M"):
        p = A_par[x][role]
        if p is None or p not in anc:
            continue
        up = "P22" if role == "F" else "P25"   # the parent, stated on the child
        if p in have:
            status = "has item " + have[p]
        elif p in created:
            status = "created this run"
        elif living(p):
            status = "living: not created"
        elif p not in a2f:
            status = "no FamilySearch id: not created"
        else:
            q_ = wd_by_familysearch(a2f[p]); time.sleep(1)
            if q_:
                have[p] = qid_of[p] = q_
                new_ledger.append((p, q_, anc[p]["name"]))
                status = "found " + q_
            else:
                created.add(p)
                batch += creation(p, "P40", have[x], f"parent ring: {anc[p]['name']}, "
                                                                f"{'father' if role == 'F' else 'mother'} of "
                                                                f"{anc[x]['name']} ({have[x]})", up)
                status = "created this run"
        if p in have:                    # the two-way links between items, Q numbers only
            src = ref(p) or ref(x)
            if src:
                back.append(f"{have[x]}\t{up}\t{have[p]}{src}")
                back.append(f"{have[p]}\tP40\t{have[x]}{src}")
        debt.append({"child": anc[x]["name"], "child_qid": "wd:" + have[x], "role": "father" if role == "F" else "mother",
                     "parent": anc[p]["name"], "born": year(anc[p]["bt"]) or "", "died": year(anc[p]["dt"]) or "",
                     "familysearch": a2f.get(p, ""), "geni": a2g.get(p, ""),
                     "status": status.replace("has item Q", "has item wd:Q").replace("found Q", "found wd:Q")})
    f_, m_ = A_par[x]["F"], A_par[x]["M"]
    if f_ in have and m_ in have and m_ in A_sp[f_]:
        src = ref(f_) or ref(m_)
        if src:
            back.append(f"{have[f_]}\tP26\t{have[m_]}{src}")
            back.append(f"{have[m_]}\tP26\t{have[f_]}{src}")
if debt:
    with open(f"{OUT}/parental-debt.tsv", "w", encoding="utf-8", newline="\n") as fh:
        w = csv.DictWriter(fh, fieldnames=list(debt[0]), delimiter="\t")
        w.writeheader(); w.writerows(debt)
print("parent ring: " + ", ".join(f"{k}: {v}" for k, v in collections.Counter(
    d["status"].split(" wd:")[0] for d in debt).items()))
# ⛔ COMETAN'S ITEM LINKS ONLY TO HIS PARENTS, HALF-SIBLINGS AND STEP-PARENTS (Emma, 2026-11-30): "Cometan's item
    # links to his parents and half siblings and step parents when they are added onto wikidata but no rando
    # relatives." Until then a chain that reached the living gap linked Cometan to its nearest dead ancestor with P1038
    # "relative" (William Warbrick, Q142338030, 2026-11-29 19:35 UTC): "totally not cool, a high risk to Cometan". That
    # rule is gone; the claim is removed by the line at the top of the batch (reports/wikidata-corrections.txt), and
    # cometan_ok() below lets only those relationships onto his item.

with open(f"{OUT}/chains.tsv", "w", encoding="utf-8", newline="\n") as fh:
    w = csv.DictWriter(fh, fieldnames=list(plan[0]), delimiter="\t")
    w.writeheader(); w.writerows({**p, "relative_qid": ("wd:" + p["relative_qid"]) if str(p.get("relative_qid") or "")[:1] == "Q" else p.get("relative_qid")} for p in plan)  # wd:Qn: every stored Q carries its namespace (2026-11-29)
if not os.path.exists(LEDGER):
    open(LEDGER, "w", encoding="utf-8", newline="\n").write("ancestry\tqid\tname\n")
with open(LEDGER, "a", encoding="utf-8", newline="\n") as fh:
    for row in new_ledger:
        fh.write("\t".join(["wd:" + row[1] if i == 1 and str(row[1])[:1] == "Q" else row[i] for i in range(len(row))]) + "\n")  # wd:Qn: every stored Q carries its namespace (2026-11-29)
back = list(dict.fromkeys(back))
# On Cometan's item only father, mother, sibling (his half-siblings) and stepparent statements (Emma, 2026-11-30: "his
# parents and half siblings and step parents ... but no rando relatives"); any other line with his item as subject is
# dropped, whatever produced it. A removal (-Q...) is not his item as subject and passes.
# And his ja, zh and ko labels, into empty slots only (Emma, 2026-12-05: "Add in proper foreign language labels to
# Cometan. He needs Chinese, Japanese, Korean just like everyone else ... statelessly just like my item using the
# external item state").
COMETAN_OK = ("P22", "P25", "P3373", "P3448", "Lja", "Lzh", "Lko")

def cometan_ok(line):
    f = line.split("\t")
    return f[0] != COMETAN_QID or (len(f) > 1 and f[1] in COMETAN_OK)

back = [l for l in back if cometan_ok(l)]

# ---- the backfill on the Moon items that already exist (Emma, 2026-11-29) ------------------------------------------
# "You need to backfill so much on the individuals that we created. They all need their multi-language labels, their
# Japanese, Chinese, Korean labels"; "the source, the named as, the subjects named as stuff"; "if there's [Geni] and
# family search stuff, we need to cite [Geni] and family search, and we need to have both of them as being identifiers
# on the person." For every item in the chain ledger and the Moon entry points: labels into empty slots, both ids
# where the tree knows them, P1810 on each id, and both ids as the source of every statement that has no source.
anc_of = {q: a for a, q in qid_of.items()}
moon = list(dict.fromkeys(list(qid_of.values()) + [
    r["qid"].removeprefix("wd:") for r in csv.DictReader(open("reports/entry-points-moon.tsv", encoding="utf-8"), delimiter="\t")
    if r.get("qid", "").removeprefix("wd:").startswith("Q") and (r.get("group") or "moon") == "moon"]))  # stored wd:Qn (2026-11-29); not the "world" entry points (2026-12-24)
CITED = ("P21", "P569", "P570", "P22", "P25", "P26", "P40", "P3373")

def wd_value(dv):
    v = (dv or {}).get("value")
    if isinstance(v, dict) and "id" in v:
        return v["id"]
    if isinstance(v, dict) and "time" in v:
        return f'{v["time"]}/{v["precision"]}'
    return None

backfill = []
# still_to_do's reader: it reads a refused chunk again after 5, 20 and 60 s (a plain read got HTTP 429 on 2026-11-30).
_fetch = runpy.run_path("scripts/still_to_do.py")["fetch"]
if True:
    ents = _fetch(moon)
    print(f"backfill: {len(ents)} of {len(moon)} Moon items read")
    for qid, e in ents.items():
        if "redirects" in e:
            continue
        labels, claims = e.get("labels", {}), e.get("claims", {})
        a = anc_of.get(qid)
        name = anc[a]["name"] if a else (labels.get("en") or labels.get("mul") or {}).get("value", "")
        backfill += label_lines(qid, name, labels)
        named = GD.qs(name)
        have_ids = {p: {c.get("mainsnak", {}).get("datavalue", {}).get("value"): c for c in claims.get(p, [])}
                    for p in ("P2600", "P2889")}
        want = {"P2600": a2g.get(a) if a else None, "P2889": a2f.get(a) if a else None}
        for p in ("P2600", "P2889"):
            for v, c in have_ids[p].items():      # P1810 on an id that has none
                nm = geni_named(v, named) if p == "P2600" else named
                if v and nm and "P1810" not in (c.get("qualifiers") or {}):
                    backfill.append(f'{qid}\t{p}\t"{v}"\tP1810\t"{nm}"')
            if want[p] and want[p] not in have_ids[p]:
                nm = geni_named(want[p], named) if p == "P2600" else named
                backfill.append(f'{qid}\t{p}\t"{want[p]}"' + (f'\tP1810\t"{nm}"' if nm else ""))
        gid = want["P2600"] or next((v for v in have_ids["P2600"] if v), None)
        fid = want["P2889"] or next((v for v in have_ids["P2889"] if v), None)
        src = (f'\tS2600\t"{gid}"' if gid else "") + (f'\tS2889\t"{fid}"' if fid else "")
        if src:
            for p in CITED:
                for c in claims.get(p, []):
                    v = wd_value(c.get("mainsnak", {}).get("datavalue"))
                    if v and not c.get("references"):
                        backfill.append(f"{qid}\t{p}\t{v}{src}")

# Emma's OpenAlex id went out once, in the batch of 2026-11-30 02:03 UTC, and is live (P10283 "A5136643567" on
# Q140568870, checked 2026-11-29 19:5x BCDT). The line is gone for good: it carried a source (S854), and "External
# identifiers do not have sources" (Emma, 2026-11-29); she ran it without one, so a filter that wants the source would
# have sent it back every day. Nothing here writes to her item again (the 2026-10-02 rule stands).
# Cometan's own CJK labels, stateless: his live item is read each run and only a missing ja/zh/ko is written, from the
# same reading everyone gets (label_in on his live en/mul label). Once pasted, the lines stop.
_cometan = _fetch([COMETAN_QID]).get(COMETAN_QID, {})
if _cometan and "redirects" not in _cometan:
    _cl = _cometan.get("labels", {})
    _cname = (_cl.get("en") or _cl.get("mul") or {}).get("value", "")
    backfill += [l for l in label_lines(COMETAN_QID, _cname, _cl) if l.split("\t")[1] in ("Lja", "Lzh", "Lko")]
backfill = list(dict.fromkeys(backfill))

ring = [l for l in batch if l.strip() and not l.lstrip().startswith("#")]
fix = "reports/wikidata-corrections.txt"
top = [l for l in open(fix, encoding="utf-8").read().splitlines() if l.strip()] if os.path.exists(fix) else []
# Only what is still to do goes out (Emma, 2026-11-28: "any done tasks removed"): every line is checked against
# Wikidata as it is now. A correction found done leaves reports/wikidata-corrections.txt for good.
_std = runpy.run_path("scripts/still_to_do.py")
still_to_do, wd = _std["still_to_do"], _std["wd"]   # wd: every stored Q namespaced on writing (2026-11-29)
top, top_done = still_to_do(top)
open(fix, "w", encoding="utf-8", newline="\n").write("".join(wd(l) + "\n" for l in top))
back, back_done = still_to_do(back)
backfill, backfill_done = still_to_do(backfill)
ring, ring_done = still_to_do(ring)
# The guard on Cometan's item, at the last moment: on his item only his parents, half-siblings and step-parents.
backfill = [l for l in backfill if cometan_ok(l)]
ring = [l for l in ring if cometan_ok(l)]
open("reports/wikidata-cometan-day.txt", "w", encoding="utf-8", newline="\n").write(
    "\n".join(wd(l) for l in top + backfill + back + ring) + "\n")
# The chain's part alone, for the main pipeline (2026-12-04: the chain step brought into the pipeline, which runs this
# script before compose-published-batch.py; the corrections are composed there, so they are not repeated here).
open(f"{OUT}/chain-ring.txt", "w", encoding="utf-8", newline="\n").write(
    "\n".join(wd(l) for l in backfill + back + ring) + "\n")
print(f"{len(backfill)} backfill lines on the {len(moon)} Moon items ({backfill_done} done)")
print(f"{len(plan)} chain rows; {len(new_ledger)} found on Wikidata today; {len(back)} reverse links still to do "
      f"({back_done} done); {sum(1 for l in ring if l == 'CREATE')} creations ({ring_done} lines already done); "
      f"{len(top)} correction lines on top ({top_done} done, removed)")
