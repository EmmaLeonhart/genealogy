# Small synoptic tree for Cometan: his Ancestry tree + the FamilySearch exports + the saved Geni pages, merged around
# the paths from him to his relatives who have Wikidata items. Read-only on every source (local files only).
# Matching is structural, never by name alone: Ancestry and FamilySearch are joined from Cometan outward (father to
# father, mother to mother, child to child of an already-joined pair); a Geni profile joins a person only when one of
# its Geni relatives also joins that person's relative.
# Writes reports/cometan/synoptic/cometan-synoptic.ged and research/cometan/synoptic/paths.md.
# Run: python scripts/cometan_synoptic.py
import collections, glob, html, os, re, sqlite3, unicodedata

DL = "targets/brandon-reese-taylor"
OUT = "reports/cometan/synoptic"
ANC_ME, FS_ME = "@I392130812432@", "PJ9Y-N11"
# Wikidata relatives (QID, Ancestry name prefix, Ancestry birth-year text) and the link that ties each to Wikidata.
TARGETS = [
    ("Q5567529", "Leo Baxendale", "Joseph Leo Baxendale", "1930", "tree record links his Wikipedia article; birth day agrees"),
    ("Q121760108", "Martin Baxendale", "Martin G Baxendale", "1952", "son of Leo on Wikidata"),
    ("Q767459", "William Clayton", "William Clayton", "1814", "birth and death days agree"),
    ("Q9002343", "Heber C. Kimball", "Heber Chase Kimball", "1801", "birth and death days agree; FS KWNP-GNM on Wikidata"),
    ("Q4719736", "Alexander Neibaur (father of Harriet)", "Harriet Ellen Neibaur", "1871", "birth and death days agree (Alexander)"),
    ("Q76131226", "Mary Powell (open match)", "Mary Powell", "1724", "medium: husband agrees, dates in the tree broken"),
    ("Q76080129", "Jasper Moon", "Jasper Moon", "1881", "whole immediate family agrees; Geni 6000000108014529960"),
    ("Q7795501", "Sir Thomas de Strickland", "Sir Thomas DeStrickland", "1369", "wife agrees"),
]

def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r'["()\[\].,]', " ", s)
    s = re.sub(r"\b(sir|lady|lord|rev|dr|mr|mrs|de|of|the|jr|sr|junior|senior)\b", " ", s)
    return s.split()

def surname_key(w):
    w = w.rstrip("e")
    return w[:5]

def names_ok(a, b):
    """given names share a first word (or one is an initial), and surnames agree on their first letters."""
    A, B = norm(a), norm(b)
    if not A or not B:
        return False
    sa, sb = surname_key(A[-1]), surname_key(B[-1])
    if sa != sb and not (sa[:3] == sb[:3]):
        return False
    ga, gb = A[:-1] or [""], B[:-1] or [""]
    return any(x == y or (len(x) == 1 and y.startswith(x)) or (len(y) == 1 and x.startswith(y))
               for x in ga for y in gb if x and y) or (ga == [""] or gb == [""])

def years_ok(a, b, tol=5):
    # older dates are estimates ("bef. 1610", "abt 1555"): allow 10 years before 1700
    if a and b and min(a, b) < 1700: tol = max(tol, 10)
    return not a or not b or abs(a - b) <= tol

def year(s):
    m = re.search(r"\b(\d{3,4})\b", s or "")
    return int(m.group(1)) if m else None

# ---------- Ancestry ----------
anc = {}  # id -> dict(name, sex, by, dy, bt, dt, fams, famc)
fam = {}
cur = typ = ev = None
for line in open(f"{DL}/Cometan's Family Tree.ged", encoding="utf-8-sig", errors="replace"):
    line = line.rstrip("\n")
    m = re.match(r"0 (@[^@]+@) (INDI|FAM)", line)
    if m:
        cur, typ = m.groups(); ev = None
        (anc if typ == "INDI" else fam)[cur] = ({"name": "", "sex": "", "bt": "", "dt": "", "bp": "", "dp": ""}
                                                 if typ == "INDI"
                                                 else {"H": None, "W": None, "C": []})
        continue
    if line.startswith("0 "):
        cur = None; continue
    if not cur:
        continue
    if typ == "INDI":
        p = anc[cur]
        if line.startswith("1 NAME") and not p["name"]:
            p["name"] = " ".join(line[7:].replace("/", " ").split())
        elif line.startswith("1 SEX"):
            p["sex"] = line[6:].strip()
        if line.startswith("1 "):
            ev = line[2:6]
        if line.startswith("2 DATE"):
            if ev == "BIRT" and not p["bt"]: p["bt"] = line[7:]
            if ev == "DEAT" and not p["dt"]: p["dt"] = line[7:]
        if line.startswith("2 PLAC"):
            if ev == "BIRT" and not p["bp"]: p["bp"] = line[7:].strip()
            if ev == "DEAT" and not p["dp"]: p["dp"] = line[7:].strip()
    else:
        m = re.match(r"1 (HUSB|WIFE|CHIL) (@[^@]+@)", line)
        if m:
            k, v = m.groups()
            if k == "CHIL": fam[cur]["C"].append(v)
            else: fam[cur][k[0]] = v
A_par = collections.defaultdict(lambda: {"F": None, "M": None}); A_ch = collections.defaultdict(set)
A_sp = collections.defaultdict(set)
for f in fam.values():
    for c in f["C"]:
        if f["H"]: A_par[c]["F"] = A_par[c]["F"] or f["H"]; A_ch[f["H"]].add(c)
        if f["W"]: A_par[c]["M"] = A_par[c]["M"] or f["W"]; A_ch[f["W"]].add(c)
    if f["H"] and f["W"]:
        A_sp[f["H"]].add(f["W"]); A_sp[f["W"]].add(f["H"])

# The Woodplumpton Moons follow FamilySearch's line, not Ancestry's (Emma, 2026-11-28; searched that day,
# inochi-no-michikyo research/cometan/familysearch-search-2026-11-28.md). Ancestry makes Robert (1715, LZLW-GHS) the son
# of Richard (1711-1744, 2HK1-KBJ), born four years before him; FamilySearch makes them brothers, sons of John Moone
# (1677-1758, LZL4-WXT) and Isabell Warwick, and John the grandson of Robert Moone 94WX-XF2, already on the Lancashire
# Moone line. Ancestry instead reached that line through John Moone Junior (1590), whom FamilySearch does not have.
def set_parent(child, role, new):
    old = A_par[child][role]
    if old: A_ch[old].discard(child)
    A_par[child][role] = new
    if new: A_ch[new].add(child)
set_parent("@I392309342887@", "F", "@I392309341219@")   # Robert Moon (1715): father John Moone (1677-1758)
set_parent("@I392309342887@", "M", "@I392309341264@")   # Robert Moon (1715): mother Isabel Worsick (Isabell Warwick)
set_parent("@I392309325611@", "F", "@I392166240874@")   # Robert Moone (1642-1685): father Robert Moone 94WX-XF2

# ---------- FamilySearch exports (union by FS ID) ----------
fs = {}
F_par = collections.defaultdict(lambda: {"F": None, "M": None}); F_ch = collections.defaultdict(set)
F_sp = collections.defaultdict(set); F_files = collections.defaultdict(set)
for path in sorted(glob.glob(f"{DL}/*.rmtree")):
    base = os.path.basename(path)
    c = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    ids = dict(c.execute("select rmID, fsID from FamilySearchTable"))
    sex = dict(c.execute("select PersonID, Sex from PersonTable"))
    for oid, g, s, by, dy in c.execute("select OwnerID, Given, Surname, BirthYear, DeathYear from NameTable where IsPrimary=1"):
        f_ = ids.get(oid)
        if not f_: continue
        p = fs.setdefault(f_, {"name": f"{g or ''} {s or ''}".strip(), "by": by or None, "dy": dy or None,
                               "sex": {0: "M", 1: "F"}.get(sex.get(oid), "")})
        p["by"] = p["by"] or by or None; p["dy"] = p["dy"] or dy or None
        F_files[f_].add(base)
    for fid, fa, mo in c.execute("select FamilyID, FatherID, MotherID from FamilyTable"):
        fa, mo = ids.get(fa), ids.get(mo)
        if fa and mo: F_sp[fa].add(mo); F_sp[mo].add(fa)
        for (ch,) in c.execute("select ChildID from ChildTable where FamilyID=?", (fid,)):
            ch = ids.get(ch)
            if not ch: continue
            if fa: F_par[ch]["F"] = F_par[ch]["F"] or fa; F_ch[fa].add(ch)
            if mo: F_par[ch]["M"] = F_par[ch]["M"] or mo; F_ch[mo].add(ch)

# ---------- Geni saved pages ----------
geni = {}   # geni id -> dict(name, by, dy)
G_rel = collections.defaultdict(list)  # geni id -> [(relation, geni id)]
for path in sorted(glob.glob(f"{DL}/Geni - *.html")):
    s = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r'<link rel="canonical" href="https://www\.geni\.com/people/[^/]+/(\d+)"', s) or \
        re.search(r"geni\.com/people/[^/\"]+/(\d{10,})\?through", s)
    title = os.path.basename(path)[len("Geni - "):-len(".html")]
    rows = re.findall(r'<span itemprop="name"[^>]*>\s*(.*?)\s*</span>\s*<span itemprop="birthDate"[^>]*>\s*(.*?)\s*</span>'
                      r'\s*<span itemprop="deathDate"[^>]*>\s*(.*?)\s*</span>.*?data-profile-id="(\d+)".*?'
                      r'<div class="quiet">(.*?)</div>', s, re.S)
    if " is related to " in title or not rows:
        continue
    mid = re.search(r"through=(\d{10,})", s)
    main = re.search(r'data-onclick-bound="openIFSLightbox\(\'(\d+)\'\)', s)
    gid = main.group(1) if main else (mid.group(1) if mid else None)
    tm = re.match(r"(.*?) \((.*?)\)", title)
    yrs = re.findall(r"\d{4}", tm.group(2)) if tm else []
    geni[gid] = {"name": html.unescape(tm.group(1) if tm else title), "by": int(yrs[0]) if yrs else None,
                 "dy": int(yrs[1]) if len(yrs) > 1 else None, "page": os.path.basename(path)}
    for nm, b, d, rid, rel in rows:
        if rid == gid: continue
        geni.setdefault(rid, {"name": html.unescape(nm), "by": year(b.replace("u", "")), "dy": year(d.replace("u", "")),
                              "page": None})
        G_rel[gid].append((rel.strip(), rid))

# ---------- Geni GEDCOM downloads (Forest, Ancestors, Descendants exports), keyed on the Geni id ----------
# Geni's own exports use the profile id as the xref (@I6000000...@), so every person in them joins the same way a
# saved page's main profile does: by name and year, with at least one Geni relative agreeing (Emma, 2026-11-27: "we
# use, of course, the [Geni] downloads. We don't go to the [Geni] site").
for path in sorted(glob.glob(f"{DL}/*.ged")):
    if os.path.basename(path) == "Cometan's Family Tree.ged":
        continue
    head = open(path, encoding="utf-8-sig", errors="replace").read(400)
    if "SOUR Geni" not in head:
        continue
    base = os.path.basename(path)
    gp, gf, cur, typ, ev = {}, {}, None, None, None
    for line in open(path, encoding="utf-8-sig", errors="replace"):
        line = line.rstrip("\n")
        m = re.match(r"0 @([IF])(\d+)@ (INDI|FAM)", line)
        if m:
            typ, cur = m.group(1), m.group(2); ev = None
            if typ == "I": gp[cur] = {"name": "", "sex": "", "by": None, "dy": None, "famc": [], "fams": []}
            else: gf[cur] = {"H": None, "W": None, "C": []}
            continue
        if line.startswith("0 "):
            cur = None; continue
        if not cur:
            continue
        if typ == "I":
            p = gp[cur]
            if line.startswith("1 NAME") and not p["name"]:
                p["name"] = " ".join(line[7:].replace("/", " ").split())
            elif line.startswith("1 SEX"): p["sex"] = line[6:].strip()
            elif line.startswith("1 FAMC"): p["famc"].append(line[9:-1])
            elif line.startswith("1 FAMS"): p["fams"].append(line[9:-1])
            if line.startswith("1 "): ev = line[2:6]
            if line.startswith("2 DATE"):
                if ev == "BIRT" and not p["by"]: p["by"] = year(line[7:])
                if ev == "DEAT" and not p["dy"]: p["dy"] = year(line[7:])
        else:
            m = re.match(r"1 (HUSB|WIFE|CHIL) @I(\d+)@", line)
            if m:
                k, v = m.groups()
                if k == "CHIL": gf[cur]["C"].append(v)
                else: gf[cur][k[0]] = v
    for gid, p in gp.items():
        g = geni.setdefault(gid, {"name": p["name"], "by": p["by"], "dy": p["dy"], "page": None})
        g["page"] = g["page"] or base
        g["by"] = g["by"] or p["by"]; g["dy"] = g["dy"] or p["dy"]
        have = set(G_rel[gid])
        rels = []
        for f in p["famc"]:
            f = gf.get(f) or {}
            if f.get("H"): rels.append(("father", f["H"]))
            if f.get("W"): rels.append(("mother", f["W"]))
        for f in p["fams"]:
            f = gf.get(f) or {}
            sp = f.get("W") if f.get("H") == gid else f.get("H")
            if sp: rels.append(("wife" if f.get("H") == gid else "husband", sp))
            for c in f.get("C", []):
                rels.append(("daughter" if gp.get(c, {}).get("sex") == "F" else "son", c))
        G_rel[gid] += [r for r in rels if r not in have and r[1] in gp]

# ---------- join Ancestry <-> FamilySearch from Cometan outward ----------
a2f, f2a, how = {ANC_ME: FS_ME}, {FS_ME: ANC_ME}, {ANC_ME: "seed (Cometan)"}
def try_join(a, f, why):
    if a in a2f or f in f2a or not a or not f: return False
    pa, pf = anc[a], fs[f]
    if not names_ok(pa["name"], pf["name"]) or not years_ok(year(pa["bt"]), pf["by"], 6):
        return False
    a2f[a], f2a[f], how[a] = f, a, why
    return True
# Joins the walk would make wrongly, set before it runs so it cannot (a hand dict below only fills gaps). Each one read
# on FamilySearch, with the evidence in reports/cometan/synoptic/familysearch-parent-additions.tsv.
FS_CORRECTED = {
    # John Prescott b. 7 Dec 1881, d. 1959, son of Joseph Prescott LTGH-QG6: LD1S-34H (1881-1959). The walk took his
    # infant brother GM7R-K3S (28 Dec 1878-22 Feb 1879), who could not have married Elizabeth Ann Kellett. (2026-12-16)
    "@I392217254474@": "LD1S-34H",
    # Robert Moon, husband of Ellen Dickinson and father of Henry 1764: 99SB-LLQ (1735-1785). The tree carries the
    # June 1722 christening of his elder brother of the same name, GLKX-F33, which the walk matched (2026-12-16).
    "@I392217615034@": "99SB-LLQ",
}
for a, f in FS_CORRECTED.items():
    a2f[a], f2a[f], how[a] = f, a, "corrected by hand on FamilySearch evidence, 2026-12-16"
def walk(seeds):
    """From each joined seed outward: father to father, mother to mother, child to child, spouse to spouse."""
    q = collections.deque(seeds)
    while q:
        a = q.popleft(); f = a2f[a]
        for role in "FM":
            pa, pf = A_par[a][role], F_par[f][role]
            if try_join(pa, pf, f"{'father' if role == 'F' else 'mother'} of {anc[a]['name']}"): q.append(pa)
        for ca in sorted(A_ch[a], key=str):
            for cf in sorted(F_ch[f], key=str):
                if try_join(ca, cf, f"child of {anc[a]['name']}"): q.append(ca); break
        for sa in sorted(A_sp[a], key=str):
            for sf in sorted(F_sp[f], key=str):
                if try_join(sa, sf, f"spouse of {anc[a]['name']}"): q.append(sa); break
walk([ANC_ME])

# FamilySearch ids found by searching FamilySearch's tree for the chain people the exports did not reach (Emma,
# 2026-11-28: "once you've found them, then like set it up so that they're in the thing"). Matched on name, dates,
# parents and spouse; "probable" ones have no parents on FamilySearch and are matched on spouse, place and dates.
# Evidence per person: inochi-no-michikyo research/cometan/familysearch-search-2026-11-28.md.
FS_FOUND = {
    "@I392234895255@": "LRJF-RD5",  # Thomas Moon 1783-1841
    "@I392234810306@": "KWVM-PRG",  # Matthias Moon 1775-1839
    "@I392234820512@": "LHVH-5J8",  # Hannah Moon 1802-1877 (w. Heber C. Kimball)
    "@I392234807558@": "KWJX-S4D",  # Lydia Moon 1811-1868
    "@I392234819538@": "KWC2-QJ6",  # John Thomas Moon 1844-1910
    "@I392320581730@": "K4L6-6WT",  # Ellen Higginson 1746-1769 (probable)
    "@I392316280907@": "KD1M-X8N",  # Ambrose Fox 1769-1844 (probable)
    "@I392309342956@": "LZFV-RN8",  # Richard Moon of Jamaica 1735-c1799
    "@I392309342887@": "LZLW-GHS",  # Robert Moon 1715-1778
    "@I392309341929@": "2HK1-KBJ",  # Richard Moon 1711-1744 (Robert's brother on FamilySearch)
    "@I392309341219@": "LZL4-WXT",  # John Moone 1677-1758
    "@I392309325611@": "LDGL-WGP",  # Robert Moone 1642-1685 (Ancestry: 1636-1691)
    "@I392220174137@": "LVVV-XKL",  # Cecilia Strickland b. c1415
    "@I392220170046@": "GHBD-G7K",  # Richard Redman 1450-1495 (FamilySearch duplicate: G1GQ-HC1)
    "@I392220167622@": "GQC6-NRQ",  # James Redman of Thornton 1480-1525
    "@I392220167122@": "GL47-JCB",  # William Redman c1510-1561
    "@I392220161128@": "L1J8-KDZ",  # Anne Redmayne c1560
    "@I392220152307@": "GLT2-6F8",  # Marye Clapham (Mary Foxcrofte) 1590-1632
    "@I392220120299@": "L5LS-NZ2",  # Richard Clapham 1622-1676
    "@I392160445674@": "K8MJ-DMP",  # Margaret Clapham 1666-1714 (probable: "Margaret", wife of Oswald Airey)
    "@I392160445600@": "KZ81-FZ1",  # Charles Airey 1707-1781
    "@I392160445541@": "L5FS-DCJ",  # William Airey 1735-1820
    "@I392160445367@": "L4QD-988",  # Elizabeth Airey 1760-1834 (probable)
}
for a, f in FS_FOUND.items():
    if a not in a2f and f not in f2a:
        a2f[a], f2a[f], how[a] = f, a, "found on FamilySearch, 2026-11-28"
# The parental debt (Emma, 2026-12-15: "create them on familysearch with the browser ... so they can go into the
# pipeline"): each child's FamilySearch page was read in the browser, and these parents were already there, in the
# right slot of the right child. Held back for her: Elizabeth Gascoigne (FamilySearch "Ellen" G1ZN-486), Anne Cockin
# (FamilySearch "Agnes" 991W-B25), and the Warbricks (FamilySearch gives James other parents).
FS_FOUND_1215 = {
    "@I392351986300@": "M2N1-XY1",  # William Jones, father of Oliver Jones G2R1-JXW
    "@I392351986311@": "ML3B-9PP",  # Eleanor Lewis, mother of Oliver Jones
    "@I392160444572@": "GJB3-M6Q",  # Hugh McKerney 1789-1863, father of Hugh G7JD-NKN
    "@I392160444536@": "GRJ8-4Z9",  # Mary (McKerney) 1809-1872, mother of Hugh G7JD-NKN
    "@I392220479724@": "GC6R-1BD",  # Bertha Elizabeth Foden, mother of Geoffrey Thomas Whewell GC6R-F19
    "@I392220487321@": "GKVC-X1G",  # Robert Hardacre 1831-1892, father of Richard GKBJ-WMF
    "@I392220487324@": "GKVZ-QF5",  # Grace Hodgkinson 1832-1877, mother of Richard GKBJ-WMF
    "@I392220167629@": "GQC6-FPJ",  # Margaret Cowan 1480-1584, mother of William Redman GL47-JCB
    "@I392220161745@": "M4TY-85T",  # George Foxcrofte 1565, father of Mary GLT2-6F8
    "@I392234807000@": "KWZD-3X9",  # Henry Moon 1819-1894, father of John Thomas Moon KWC2-QJ6
    "@I392234810329@": "KWVM-PRL",  # Alice Plumb 1779-1841, mother of Lydia KWJX-S4D and Hannah LHVH-5J8
    "@I392234820093@": "LC58-LLB",  # Hannah Kerfoot 1737-1801, mother of Matthias KWVM-PRG and Thomas LRJF-RD5
    "@I392160445640@": "KHWS-SCC",  # Oswald Airey 1672-1720 (the tree's 1699 cannot be: son Charles b. 1702)
    "@I392160445620@": "KF21-54V",  # Ann Willan 1707, mother of William Airey L5FS-DCJ
    "@I392220152301@": "L5LS-LGG",  # William Clapham 1578, father of Richard L5LS-NZ2
    "@I392219742690@": "MK89-5BX",  # Nathan Whitehead 1725, father of Nathan LH8D-RZ5
    "@I392160445383@": "991W-B2X",  # Allan Oscliff, father of Alice Osliff LJ1K-KCD
    "@I392309352499@": "LZL4-W59",  # Elizabeth Caterall 1715, mother of Richard Moon of Jamaica LZFV-RN8
    "@I392165739157@": "MWB4-F9J",  # Adam Heaton 1817, father of Margaret M642-7K4
    "@I392165739160@": "KCC3-84Y",  # Ann Ryding 1817, mother of Margaret M642-7K4
    "@I392219737459@": "K67J-FWN",  # Timothy Serjeantson 1758-1845, father of Isaac MHPH-HLV
    "@I392160445354@": "L4QD-MKT",  # Henry Cowperthwaite Jr 1766-1833, father of George MKDZ-5VG
    "@I392320581725@": "K8R4-C71",  # Henry Fox 1742, husband of Ellen Higinson; made Ambrose KD1M-X8N's father 12-15
    "@I392316280912@": "K6MJ-69F",  # Alice Robinson 1774, wife of Ambrose Fox KD1M-X8N
    "@I392160445593@": "KZSR-P3Y",  # Alice Thistlethwaite 1735-1770; made Elizabeth L4QD-988's mother 12-15
    "@I392219746137@": "K858-1SV",  # William Martin 1734, m. 1759; made Esther KZBC-7YX's father 12-15
    "@I392219746138@": "KHVN-MVQ",  # Mary Allinson (Alinson) 1738 Dacre; made Esther KZBC-7YX's mother 12-15
    "@I392220479717@": "PJB9-66N",  # Albert Whewell 1910-1995, CREATED on FamilySearch 12-15 as father of Geoffrey GC6R-F19
    "@I392220175677@": "LY2S-9K5",  # Sir Thomas Strickland 1380-1455, father of Cecilia LVVV-XKL
    "@I392220175678@": "LH6Y-PD7",  # Lady Mabel de Bethom (Mabel Beetham) 1380-1460, mother of Cecilia LVVV-XKL
    "@I392309338609@": "LHYM-4SH",  # Ellen 1635-Jun 1709 Woodplumpton; made John Moone LZL4-WXT's mother 12-15
}
for a, f in FS_FOUND_1215.items():
    if a not in a2f and f not in f2a:
        a2f[a], f2a[f], how[a] = f, a, "found on FamilySearch, 2026-12-15 (parental debt)"
# Judged one by one, 2026-12-15 (the session's verdicts, under her written principles, never a looser rule in code):
# parents of joined children that the name or year check refused, but are the same person -- a spelling or language
# form of one name (Europe is one namosphere), an unnamed record against a named one in the same slot, or before 1900
# the same name with the same children and a different year. The rest of reports/cometan/synoptic/unjoined-parents.tsv
# names different people: disputed parentage, both kept. Anne Cockin/"Agnes" and the Warbricks stay hers to decide.
FS_JUDGED = {
    "@I392166240899@": "LVLG-4S5",  # Jenet Raby c1584 = Janet Rabye 1578, mother of Alice Porter LX28-M63
    "@I392241424731@": "GNZT-SSC",  # Ann Crook 1864 = "Ann" 1865, mother of five Warbrick children
    "@I392740657793@": "P37R-C5J",  # Richard Leach = "Rici." (Ricardus) Leach 1592, father of Anne MY8J-Q1R
    "@I392220853345@": "G288-QHS",  # Richard Leach c1582 = "Rici." Leach 1592, father of Elizabeth LR3S-7SS
    "@I392350182645@": "GSBJ-G5Y",  # Ann Haworth 1681 = Anne Haworth 1681, mother of Anne Ramsbottom 97PN-QJJ
    "@I392352018747@": "G66J-CNM",  # Ellinor S = "Ellinor" 1635, mother of George Sarginson KLGJ-NM5
    "@I392219086746@": "G8SQ-W46",  # James Dilworth I 1500 = James Dillworth 1500, father of James 9X6F-CQT
    "@I392248066693@": "LRGF-MFC",  # Ann Stringfellow 1670 = "Anne" 1670, mother of James KZS2-TZ9
    "@I392219051933@": "K8SH-ZVN",  # Henry Barns c1755 = "Henrico" Barns, father of Mary KH38-SP7
    "@I392150453954@": "KCCL-8V9",  # Elizabeth Holmes c1755 = "Eliz." Holmes, mother of Mary Barns KH38-SP7
    "@I392352996105@": "M6WF-YJB",  # Elizabeth Riding 1802 = Elizabeth Ryding 1802, mother of Robert Gee GH1H-FC1
    "@I392352018998@": "M4R2-RY2",  # George Sergerson 1607 = George Sargerson 1610, father of Thomas M4R2-RTX
    "@I392150457542@": "KHP5-DZ1",  # Samuel Cottam 1801 / 1791: the same five children on both sides
    "@I392194052132@": "9H45-YQR",  # Margaret Greson 1678 / 1654, mother of Alice Porter LTHN-6LZ
    "@I392220931803@": "PS6D-YTP",  # John Walker 1769 / 1762, father of Ann Walker GKVZ-74M
    "@I392219744754@": "G3SS-Q9X",  # Mary Todd c1730 / 1720, mother of Timothy Sarginson K67J-FWN
}
for a, f in FS_JUDGED.items():
    if a not in a2f and f not in f2a:
        a2f[a], f2a[f], how[a] = f, a, "judged the same person, 2026-12-15 (unjoined-parents.tsv)"
# Read on FamilySearch, 2026-12-15: the joined child's own page names this parent, whom the exports did not have
# (reports/cometan/synoptic/familysearch-parent-reads.tsv); each judged the same person as the tree's (married name
# against maiden name, a spelling, unnamed against named; the Dickinsons' surnames are swapped on FamilySearch). Four
# that name a different mother are left apart: Grace Reed, Margaret Ellen Roscoe, Mary Wilding, Ruth Waterhouse; and
# Hannah Kerfoot's FamilySearch parents (James Kerfoot 1695, Ann Marsden) are not the tree's (Edward Kerfoot c1723).
FS_READ = {
    "@I392215914071@": "PJ16-7N1",  # Elizabeth Lily Turner 22 Sep 1913 Higher Walton-5 Feb 1996 (created 2026-12-16 as child of Joseph Turner GNFX-F44 and Elizabeth Alice Farnworth G3Z7-RTC; no match)
    "@I392168483422@": "PJGL-5WG",  # George Bolton 9 Jun 1923-19 Sep 1990, spouse of Monica Ann Warbrick P79B-7NN (read 2026-12-16)
    "@I392222106366@": "GHD8-CTM",  # Margarita Prescott 30 Nov 1923-27 Jun 2014, child of Henry Prescott LD1S-3CX and Alice Eccles LK5F-WD9 (read 2026-12-16)
    "@I392215914879@": "PJGV-1ZJ",  # Stephen Conway 7 Jan 1924-22 Mar 1999, spouse of Elizabeth Warbrick P79B-BNF (read 2026-12-16)
    "@I392222032536@": "LR4F-4SL",  # Victor Michael Bankos 28 Sep 1924-15 Aug 1995, spouse of Mary McMellon G5NC-6WG (read 2026-12-16)
    "@I392222042199@": "PJ1K-C2S",  # Mary Prescott 20 Jun 1926 Whittle-le-Woods-16 Aug 2008 (created 2026-12-16 as child of Henry Prescott LD1S-3CX and Alice Eccles LK5F-WD9; no match in Add Child with dates and birthplace)
    "@I392222042328@": "PJ1L-1TN",  # Frank Davies 15 Mar 1924 Salford-13 Jul 2012 (created 2026-12-17 as spouse of Mary Prescott PJ1K-C2S; no match in Add Spouse with dates and Salford)
    "@I392168482682@": "PJGL-QDC",  # Raymond Turner 1931-2001, child of Jane Turner GHYT-73V (read 2026-12-17)
    "@I392168482757@": "PJGL-YR5",  # Richard Kevin Cottam 1936-2010, child of Richard Cottam GHY5-W8F and Jane Turner GHYT-73V (read 2026-12-17)
    "@I392222033857@": "P8N1-T88",  # Michael Francis Bankos 1946-1991, child of Victor Bankos LR4F-4SL and Mary McMellon G5NC-6WG (read 2026-12-17)
    "@I392222033650@": "PJ1G-SLM",  # Anthony Victor Bankos 17 Sep 1950 Allentown-23 Jan 2014 (created 2026-12-17 as child of Victor Bankos LR4F-4SL and Mary McMellon G5NC-6WG; no match in Add Child with dates and Allentown)
    "@I392222033741@": "PSV5-P18",  # Margaret Rose Bankos 1956-2002, child of Victor Bankos LR4F-4SL and Mary McMellon G5NC-6WG (read 2026-12-17)
    "@I392220491252@": "K4LL-M8J",  # William Knight chr 22 Feb 1674 Stonebreaks-21 Jul 1757, husband of Alice (read 2026-12-17)
    "@I392220491179@": "K483-7QW",  # John Knight b 1 Dec 1702 (chr 1 Feb 1703 Saddleworth)-8 Aug 1792, child of William K4LL-M8J (read 2026-12-17)
    "@I392220546427@": "PJ1G-ZFD",  # William Knight d 6 Nov 1731 Stonebreaks (created 2026-12-17 as child of William K4LL-M8J and Alice MQQR-MWR; no match in Add Child with death date and Saddleworth)
    "@I392220491227@": "KF5P-CFG",  # Mary Taylor 1712-28 Jul 1780, wife of John Knight K483-7QW (FS 1713-1780, m. 23 May 1734) (read 2026-12-17)
    "@I392220546562@": "LV5P-HQ2",  # William Knight 1733-14 Dec 1791 Stonebreaks, child of John K483-7QW (FS 1734-1791) (read 2026-12-17)
    "@I392220546563@": "K64N-MM3",  # George Knight 21 Sep 1735-1 Apr 1804, child of John K483-7QW (FS 1735-1804) (read 2026-12-17)
    "@I392220546564@": "93FF-QW6",  # John Knight 3 Jul 1737-12 Feb 1752, child of John K483-7QW (FS 1737) (read 2026-12-17)
    "@I392220546589@": "MNTQ-N93",  # Joseph Knight 6 May 1739, child of John K483-7QW (FS 1739) (read 2026-12-17)
    "@I392220546565@": "K8T9-R7N",  # Sarah Knight 6 Feb 1741-27 Jan 1744, child of John K483-7QW (FS 1741) (read 2026-12-17)
    "@I392220546567@": "MNRY-P4L",  # Mary Knight 18 Feb 1743-27 Jan 1744, child of John K483-7QW (FS 1742-1744, Old Style year) (read 2026-12-17)
    "@I392220546571@": "KHL3-FVY",  # Alice Knight 17 Dec 1746-23 Apr 1828, child of John K483-7QW (FS 1746) (read 2026-12-17)
    "@I392220546575@": "K4RQ-NL6",  # Samuel Knight 2 Oct 1748-14 Feb 1758, child of John K483-7QW (FS 1748) (read 2026-12-17)
    "@I392220546581@": "K8HJ-416",  # James Knight 26 Oct 1750-26 Jan 1752, child of John K483-7QW (FS 1750) (read 2026-12-17)
    "@I392220546568@": "PJ1G-FT5",  # Benjamin Knight 6 Nov 1744 Saddleworth-abt 1828 (created 2026-12-17 as child of John K483-7QW and Mary Taylor KF5P-CFG; no match in Add Child with birth date and Saddleworth)
    "@I392220491132@": "MNTV-X8D",  # Anna Knight 25 Feb 1753-2 Apr 1788 (FS Ann Knight chr 25 Feb 1753 Saddleworth, found by Add Child and linked to John K483-7QW and Mary Taylor 2026-12-17)
    "@I392220546586@": "MNTS-JCM",  # Martha Knight 7-31 May 1755 (FS chr 7 May 1755 Saddleworth, found by Add Child and linked to John K483-7QW and Mary Taylor 2026-12-17)
    "@I392220491288@": "GLJZ-C7M",  # John Taylor chr 7 Apr 1678 Saddleworth-15 Jul 1749, father of Mary Taylor KF5P-CFG (FS also gives birth 1690; merge candidate L44D-JXN John Taylor 1678, listed as his brother) (read 2026-12-17)
    "@I392220491322@": "LXQT-DBK",  # Esther Lawton abt 1670-22 Apr 1763, mother of Mary Taylor KF5P-CFG (FS 1670-1762) (read 2026-12-17)
    "@I392220700098@": "MXPJ-JDM",  # Joseph Wrigley 1755 Dobcross-21 Jun 1825 (FS "Joseph Wigley" 1755 Saddleworth-21 Jun 1825 New House, spouse Anna Knight MXPJ-JDV d. 1788) (read 2026-12-17)
    "@I392220491302@": "LHCC-PD1",  # Abraham Taylor 22 Jul 1657, father of John Taylor GLJZ-C7M (FS Abraham Taylor Jr 1657-1698, m. Miriam Wheawall 4 Aug 1677 Saddleworth) (read 2026-12-17)
    "@I392220491348@": "LH2L-5CV",  # Miriam Wheawall abt 1657-abt 1774, mother of John Taylor GLJZ-C7M (FS 1657-1774) (read 2026-12-17)
    "@I392220546360@": "FRHR-W5N",  # Sarah Taylor 1708-abt 1802, child of John Taylor GLJZ-C7M and Esther Lawton LXQT-DBK (FS 1708; merge candidate Sally Taylor GLYL-39G d. 1802 in the same family) (read 2026-12-17)
    "@I392220546352@": "LXQT-DDQ",  # James Taylor abt 1712, child of John Taylor GLJZ-C7M and Esther Lawton LXQT-DBK (FS 1712) (read 2026-12-17)
    "@I392220546358@": "KZBS-V9B",  # Alice Taylor Feb 1722-1764, child of John Taylor GLJZ-C7M and Esther Lawton LXQT-DBK (FS 1721, Old Style) (read 2026-12-17)
    "@I392220546164@": "LHCC-P3C",  # Nicolas Taylor 1679-22 Feb 1681, child of Abraham Taylor LHCC-PD1 and Miriam Wheawall LH2L-5CV (FS 1679-1681) (read 2026-12-17)
    "@I392220546166@": "KH2Z-JSF",  # George Taylor chr 19 Feb 1681, child of Abraham Taylor LHCC-PD1 and Miriam Wheawall LH2L-5CV (FS 1681) (read 2026-12-17)
    "@I392220680857@": "MGDL-9XR",  # Robert John Coldwell 9 Mar 1655-3 Mar 1735 = FS Robert Coldwell 9 Mar 1654 Attercliffe-3 Mar 1735 (exact days; 1654/55 Old Style) (tree search, 2026-12-17)
    "@I392220680849@": "PWY6-Y3P",  # John Coldwell Sep 1605-16 Mar 1672 Austonley = FS John Coldwell 1605-1672, father of Robert MGDL-9XR, son of Thomas Coldwell G3BP-BJV (tree father Thomas) (2026-12-17)
    "@I392220680851@": "PVMS-RLL",  # Sarah Staniforth bef 24 Sep 1609 Breadsall (created 2026-12-17 as spouse of John Coldwell PWY6-Y3P; no match in Add Spouse with 1609 and Breadsall)
    "@I392220680856@": "PVMS-CVQ",  # Sara Coldwell Mar 1634 Almondbury (created 2026-12-17 as child of John Coldwell PWY6-Y3P and Sarah Staniforth PVMS-RLL; no match in Add Child with Mar 1634 and Almondbury)
    "@I392220680854@": "PVMS-2WX",  # Grace Coldwell 1633-16 Jun 1633 Field End, Austonley (created 2026-12-17 as child of John Coldwell PWY6-Y3P and Sarah Staniforth PVMS-RLL; no match in Add Child with dates and Austonley)
    "@I392220680023@": "MDD1-N8Y",  # Dinah Coldwell abt 1637 Barnsley = FS Dinah Coldwell, wife of Guilielmus Wimpenny MDD1-N86 (the tree's Willim Wimpenie); found by Add Child and linked to John PWY6-Y3P and Sarah PVMS-RLL 2026-12-17; merge candidate M5KH-TVV (chr 18 Mar 1636/37 St Mary Barnsley)
    "@I392220680020@": "MDD1-N86",  # Willim Wimpenie bp 6 Apr 1628 Almondbury = FS Guilielmus Wimpenny, spouse of Dinah Coldwell MDD1-N8Y (read 2026-12-17)
    "@I392220680852@": "PVM3-9BF",  # John Coldwell 25 Mar 1638 Austonley (created 2026-12-17 as child of John Coldwell PWY6-Y3P and Sarah Staniforth PVMS-RLL; no match in Add Child with date and Austonley; the tree gives him the same Geni id as Robert John MGDL-9XR)
    "@I392220699857@": "KN81-C39",  # William Pabodie 13 Dec 1619 St Albans-13 Dec 1707 = FS 24 Nov 1620 St Albans-13 Dec 1707, m. Elizabeth Alden 9H1F-QKD 1644 Duxbury (tree search, 2026-12-17)
    "@I392220699876@": "L7HZ-Q7D",  # John Pabodie 4 Oct 1645-17 Nov 1669, child of William KN81-C39 (FS 1645-1669) (read 2026-12-17)
    "@I392220699868@": "LZ4D-VRG",  # Mary Pabodie 7 Aug 1648-aft 1727, child of William KN81-C39 (FS 1648-1727) (read 2026-12-17)
    "@I392220699871@": "LJLK-KCK",  # Mercy Pabodie 2 Jan 1649-bef 1728, child of William KN81-C39 (FS 1649-1728) (read 2026-12-17)
    "@I392220699678@": "LHLG-7MY",  # Lydia Pabodie-Grinnell 3 Apr 1667-13 Jul 1748, child of William KN81-C39 (FS 1667-1748) (read 2026-12-17)
    "@I392220699677@": "LBZZ-ZQP",  # Daniel Grinnell 1664-17 Jan 1739, husband of Lydia Pabodie LHLG-7MY (FS 1668-1740, m. 1683 Plymouth; eight children in common) (read 2026-12-17)
    "@I392220699680@": "L22J-KZC",  # Mary Grinnell 1684-9 Jun 1755, child of Daniel LBZZ-ZQP and Lydia LHLG-7MY (FS 1684-1755) (read 2026-12-17)
    "@I392220699696@": "LHZY-Q77",  # Elizabeth Grinnell 1687-25 Jan 1747, child of Daniel and Lydia (FS 1687-1748, Old Style) (read 2026-12-17)
    "@I392220699700@": "LZBG-KJV",  # Priscilla Grinnell 1689-12 Jan 1770, child of Daniel and Lydia (FS 1689-1770) (read 2026-12-17)
    "@I392220699681@": "LT52-L8B",  # Lydia Grinnell-Clark 3 Apr 1693-Nov 1728, child of Daniel and Lydia (FS 1693-1726: death two years apart) (read 2026-12-17)
    "@I392220699698@": "LKCZ-4LZ",  # Rebecca Grinnell-Doud 1695-6 Oct 1762, child of Daniel and Lydia (FS 1695-1762) (read 2026-12-17)
    "@I392220699699@": "LR9D-5LP",  # Sarah Grinnell 1698-9 Jun 1775, child of Daniel and Lydia (FS 1698-1775) (read 2026-12-17)
    "@I392220699877@": "LR9F-6Z6",  # George Grinnell 12 Apr 1702-18 Dec 1759, child of Daniel and Lydia (FS 1702-1759) (read 2026-12-17)
    "@I392220699682@": "LZBG-KV2",  # Jemima Grinnell-Chalker 26 Jan 1704-3 Feb 1762, child of Daniel and Lydia (FS 1705-1762, Old Style) (read 2026-12-17)
    "@I392220877648@": "MST4-YDL",  # John Stopford 7 Mar 1675 Ashton under Lyne-Apr 1766 = FS John Stopford chr 7 Mar 1675 St Michael Ashton under Lyne, son of William MST4-Y6J (tree search, 2026-12-17)
    "@I392220877649@": "KHKS-9CS",  # Rowland Stopford abt 1700 Ashton under Lyne = FS Rowland Stopford abt 1697 Ashton-1731, m. Mary Williamson KC9Q-5SY 1722 (the only Rowland Stopford of Ashton then; FS had no parents for him; linked to John MST4-YDL 2026-12-17)
    "@I392220680203@": "LZBG-KJJ",  # Theophilus Redfield 31 May 1682-14 Feb 1759 New Haven = FS Theophilus Redfield Sr, same dates, wife Priscilla Grinnell LZBG-KJV (tree search, 2026-12-17)
    "@I392220680769@": "L6YS-VB3",  # James Redfield = FS James Redfield 1646-1723, father of Theophilus (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680770@": "LZLM-Q5W",  # Elizabeth Howe = FS Elizabeth Howe 1645-1695, mother of Theophilus (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680215@": "LZG3-GG2",  # Daniel Redfield 1707-1758 (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680231@": "M98W-PFC",  # Elizabeth Redfield 1709-1773 (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680233@": "M2PW-1JC",  # Richard Redfield 1711-1771 = FS Captain Richard Redfield (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680223@": "LZGW-3FL",  # Ebenezer Redfield 1713-1766 = FS Captain Ebenezer Redfield (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680235@": "KHQP-5NP",  # Lydia Redfield 1715-1784 (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680222@": "27K9-VK8",  # Theophilus Redfield 1718-1770 = FS Theophilis Redfield Jr (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220566294@": "L7LK-78G",  # Priscilla Redfield b. 20 Jul 1720 = FS Priscilla Redfield 1720-1791 (the tree's death 12 Jan 1770 is her mother's) (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680219@": "LHL5-ZG2",  # Peleg Redfield 1723-1760 = FS Captain Peleg Redfield (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680212@": "LZGK-8KD",  # George Redfield 1725-1812 (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680226@": "2HK1-FTY",  # William Redfield 1727-1813 = FS Captain William Redfield (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680228@": "LZNJ-6K1",  # Josiah Redfield 1730-1802 (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680214@": "2HK1-FP5",  # Jane Redfield 1733-1762 = FS Irene "Jane" Redfield (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220680216@": "LCXR-RMT",  # James Redfield 1735-1788 = FS Captain James Redfield (family of Theophilus LZBG-KJJ, read 2026-12-17)
    "@I392220566603@": "MT9Q-5VH",  # Gilbert Wimpeny c1690 Upperthong = FS Gilbert Wimpenny, father of Martin MT9Q-5VM (read 2026-12-17)
    "@I392220566624@": "4Y8H-QPQ",  # Hanna Rowbottom 1690 Almondbury, wife of Gilbert = FS unnamed wife "?" of Gilbert MT9Q-5VH (unnamed against named is one person; read 2026-12-17)
    "@I392220566551@": "MT9Q-5VM",  # Martin Wimpenny 1733-1781 = FS Martin Wimpenny chr 21 Jul 1733 Almondbury, son of Gilbert MT9Q-5VH (tree search, 2026-12-17)
    "@I392220653408@": "GS2H-C4W",  # Joshua Wimpenny 3 Jul 1709 Almondbury = FS Joshua Wimpenny b. Jul 1709 Almondbury, m. Rebecca Crosland 1748; parentage disputed: tree Gilbert and Hanna, FS William Wimpenny MT92-P3V and Susanna Armitage MDD1-NHB, both kept (tree search, 2026-12-17)
    "@I392222107885@": "MNTN-GQV",  # Benjamin Wrigley abt 1725 Stonebreaks = FS Benjamin Wigley b. 1710, father of Joseph MXPJ-JDM (same name in the father slot; the year gap is weak pre-1900; read 2026-12-17)
    "@I392220877557@": "LC8R-7F6",  # Thomas Stopford 28 Mar 1710 Hooley Hill-Aug 1781 = FS Thomas Stopford b. 28 Mar 1710 Hooley Hill-1793 (exact birth; FS father John K64F-VSR, the tree's John MST4-YDL: a FS duplicate pair, merge candidate) (family of Thomas LC8R-7F6, read 2026-12-17)
    "@I392220877558@": "MSY8-NJT",  # Mary Prestwich 1715-abt 1794, wife of Thomas = FS Mary Haughton 1723-1794 (same husband, same children, same death year: one woman, the surname disputed) (family of Thomas LC8R-7F6, read 2026-12-17)
    "@I392220877663@": "KHSB-CQL",  # Hannah Stopford 1760 (family of Thomas LC8R-7F6, read 2026-12-17)
    "@I392220877650@": "LHDJ-ZGG",  # Rebecca Stopford abt 1750-Jan 1851 (family of Thomas LC8R-7F6, read 2026-12-17)
    "@I392220877659@": "MSTM-R96",  # Martha (Mary) Stopford abt 1748 (family of Thomas LC8R-7F6, read 2026-12-17)
    "@I392220491020@": "L7LK-SGV",  # Joseph Bradley Jr 3 Jan 1742-6 Nov 1803 Guilford = FS same dates, mother Priscilla Redfield L7LK-78G as in the tree (family of Joseph Bradley Jr L7LK-SGV, read 2026-12-17)
    "@I392220566290@": "K64B-TBF",  # Joseph Bradley Sr 5 Nov 1709-27 Sep 1799 Guilford = FS Joseph Bradley Sr 1709-1799, m. Priscilla Redfield 1740 (family of Joseph Bradley Jr L7LK-SGV, read 2026-12-17)
    "@I392220491029@": "K4PQ-K8T",  # Sarah Hill 1743-1771, wife of Joseph Jr = FS Sarah Hill 1746-1771, m. 1764 (family of Joseph Bradley Jr L7LK-SGV, read 2026-12-17)
    "@I392220566364@": "KH4X-W1Q",  # Sarah Bradley 1765-1799 (family of Joseph Bradley Jr L7LK-SGV, read 2026-12-17)
    "@I392220566370@": "KZPR-4WV",  # William Bradley 1766-1843 (family of Joseph Bradley Jr L7LK-SGV, read 2026-12-17)
    "@I392220566382@": "K89F-QHZ",  # Samuell Bradley 1769-1775 (family of Joseph Bradley Jr L7LK-SGV, read 2026-12-17)
    "@I392220566358@": "K875-4FR",  # Mary Bradley abt 1771 Guilford (family of Joseph Bradley Jr L7LK-SGV, read 2026-12-17)
    "@I392217249674@": "K2VB-4GX",  # Mary Bradley 1771-27 Dec 1844 Bolton = FS Mary Bradley b. abt 1768 Hey, Lancs, d. 27 Dec 1844 Bolton, m. Thomas Taylor 9WT9-NX5 1792 (exact death; FS, like Geni, makes her a child of the Connecticut couple: doubtful, left for Emma) (family of Joseph Bradley Jr L7LK-SGV, read 2026-12-17)
    "@I392153153888@": "MCQG-PBH",  # Thomas Fenton 5 Aug 1744-2 Aug 1821 = FS Thomas Fenton b. abt Aug 1744 Blackburn-4 Aug 1821, m. Mary Cookson 1769 Bispham (family of Thomas Fenton MCQG-PBH, read 2026-12-17)
    "@I392153153893@": "LWCX-TMG",  # Mary Cookson 26 Oct 1746-25 Feb 1821 = FS Mary Cookson 1746-1821 (family of Thomas Fenton MCQG-PBH, read 2026-12-17)
    "@I392220910823@": "MTFM-XT4",  # John Fenton 1720-Sep 1768 Darwen = FS John Fenton 1720-1802, father of Thomas (same name and birth year in the slot) (family of Thomas Fenton MCQG-PBH, read 2026-12-17)
    "@I392220910825@": "MTFM-XY3",  # Ann Aspden 6 Dec 1719-13 Sep 1803 = FS Ann Aspden 1719-1803 (family of Thomas Fenton MCQG-PBH, read 2026-12-17)
    "@I392220910745@": "KHS2-SYM",  # Abraham Finton 29 Mar 1772-25 Jan 1817 Bispham = FS Abraham Fenton 1772-1817 (family of Thomas Fenton MCQG-PBH, read 2026-12-17)
    "@I392220910746@": "MCQG-PYK",  # John Fenton 1770-1843 Bispham = FS John Fenton 1767 (name in the slot; year gap weak pre-1900) (family of Thomas Fenton MCQG-PBH, read 2026-12-17)
    "@I392221064599@": "MC31-DVP",  # Mary Fenton (no dates) = FS Mary Fenton 1789 (family of Thomas Fenton MCQG-PBH, read 2026-12-17)
    "@I392153149047@": "MC31-22Z",  # Nanny Fenton 18 Feb 1787 Marton = FS Nanny Fenton chr 18 Feb 1787, child of a bare Thomas Fenton MC31-22P (merge candidate with MCQG-PBH) (family of Thomas Fenton MCQG-PBH, read 2026-12-17)
    "@I392244752061@": "KG79-PTT",  # Mathew Parkinson 1747-Jun 1800 Caton = FS Matthew Parkinson b. 28 Sep 1747 Caton-Jun 1800 Caton, m. Catherine Drinkall 1770 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392244752086@": "LC7P-LM4",  # Catharine Drinkall 1754-1826 = FS Catherine Drinkall 1754-1826 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392244752097@": "L5Z7-FJ8",  # Francis Parkinson 1699-1749 Caton = FS Francis Parkinson, father of Matthew (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392244752100@": "LWPP-6MG",  # Margret Carr 12 Feb 1710 = FS Margret Carr 1711 (old-style year), mother of Matthew (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392220490105@": "LBMM-TF7",  # Mathew Parkinson 1792-Jan 1865 Walton le Dale = FS Matthew Parkinson 1792, child of Matthew and Catherine (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392153153456@": "LRMG-GDT",  # William Wilkinson abt 1751 Garstang, son of Henry and Mary Lucas = FS William Wilkinson 1751 Garstang, same parents, m. Jennet Jenkinson 1773 (FS duplicate: LHVM-KWG, merge candidate; read 2026-12-17)
    "@I392153153476@": "LRMG-PMS",  # Henry Wilkinson 7 Apr 1725 Pilling = FS Henry Wilkinson 1728-1769, father of William LRMG-GDT (family agreement; year gap weak pre-1900; read 2026-12-17)
    "@I392153153490@": "47H2-XZT",  # Mary Lucas 1 Oct 1722-1753 = FS Mary Lucas 1728, mother of William LRMG-GDT (family agreement; FS duplicate G54Q-YPM 1728-1755; read 2026-12-17)
    "@I392153152696@": "MJ4D-JL2",  # Margaret Moorby Dec 1760-Jan 1827 Giggleswick = FS Margaret Moorby 1761-1827 (old style), m. Thomas Hardacre 1782 (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392153149713@": "G7LG-MPQ",  # Thomas Hardacre 1761-2 Jul 1822 Kirkby Malham = FS Thomas Hardacre b. 20 Apr 1761 Kirkby Malham-2 Jul 1822 (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392153191605@": "K6HC-CBJ",  # Thomas Moorby 1725-Nov 1803 Giggleswick = FS Thomas Moorby 1725, father of Margaret (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392220575213@": "MJWF-3SL",  # Sarah Hardacre 1783-25 Jul 1845 Long Preston (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392222107856@": "G7V5-BKF",  # John Cayton Hardacre 1788-Sep 1857 = FS John Hardacre 1788-1857 (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392222107857@": "MJWX-7FY",  # Thomas Hardacre 1789 Long Preston (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392220490331@": "L6LK-ZLS",  # William Hardacre 1797-Jul 1871 Newsholme (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392222107851@": "MJWN-RCM",  # Jane Hardacre 1786 Long Preston = FS Jane Hardacre 1786 (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392222107849@": "MJWD-VZX",  # Margaret Hardacre 1794 Long Preston = FS Margaret Hardacre 1794 (family of Margaret Moorby MJ4D-JL2, read 2026-12-17)
    "@I392165029485@": "M5GC-Y4W",  # John Lister 1761-Aug 1835 Rothwell = FS John Lister chr 6 Sep 1761 Rothwell-1827 Lead, parents John KHTF-SJQ and Ellen Alton L157-RYM as in the tree; FS has his marriage and children under a second, thin record K64J-J4X (abt 1767, m. Mary Smith 1792 Rothwell): merge candidate (family of John Lister, read 2026-12-17)
    "@I392165029509@": "KHTF-SJQ",  # John Lister 21 Dec 1730-2 Aug 1807 Rothwell = FS John Lister 1730-1807, m. Ellen Alton 1758 (family of John Lister, read 2026-12-17)
    "@I392165029512@": "L157-RYM",  # Ellen Alton 1732-26 Jan 1786 = FS Ellen Alton 1732 (family of John Lister, read 2026-12-17)
    "@I392165029487@": "K6HF-G93",  # Mary Smith 1761-Jan 1821 Leeds = FS Mary Smith 1771, wife of John Lister K64J-J4X (m. 22 Jul 1792 Rothwell) (family of John Lister, read 2026-12-17)
    "@I392220879627@": "KCXS-G1G",  # Ellen Lister 17 Feb 1793 Rothwell = FS Ellen Lister 1793 (under K64J-J4X) (family of John Lister, read 2026-12-17)
    "@I392220879629@": "K8GV-5S8",  # Mary Lister 8 Dec 1797-1798 = FS Mary Lister 1798 (under K64J-J4X) (family of John Lister, read 2026-12-17)
    "@I392165028784@": "KDB5-P15",  # Thomas Lister 22 Feb 1800-Apr 1858 = FS Thomas Lister 1800 (under K64J-J4X) (family of John Lister, read 2026-12-17)
    "@I392220879623@": "KHQN-DR6",  # John Lister 24 Jun 1804-Apr 1875 = FS John Lister 1802 (under K64J-J4X; name in the slot, year gap weak) (family of John Lister, read 2026-12-17)
    "@I392165028771@": "GL4W-YPR",  # Samuel Leach 25 Aug 1825-Oct 1887 Ashton-under-Lyne = FS Samuel Leach chr 10 Dec 1826 Oldham, wife Maria Jane Leicester and all eight children as in the tree; parentage disputed (tree Joseph Leach and Mary, FS Isaac Leech MSG4-QTF and Jane Lees KHS3-37H) (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392165028777@": "94CK-KP5",  # Maria Jane Lister 1826 Rothwell = FS Maria Jane Leicester 1826, wife of Samuel (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392220646589@": "94CK-KP4",  # Mary Leach 1851 Oldham (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392165028320@": "9749-V1Y",  # Ann Leach Taylor Apr 1854 Oldham = FS Ann Leach 1853 (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392220646592@": "9749-R2T",  # Martha Leach 1856 = FS Martha Leach 1855 (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392220646585@": "9V5Z-1WY",  # Joseph Leach 1858 = FS Joseph Leach 1857 (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392220646591@": "GCHK-S58",  # James Leach 20 Feb 1860 Oldham (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392220646587@": "GCHM-LXG",  # Mary Ann Leach 1863 = FS Mary Ann Leach 1862 (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392220646581@": "GCHV-YJN",  # Samuel Leach 1865 (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392220646584@": "G28M-QMZ",  # Eda Leach 1868 = FS Ada Leach 1868 (family of Samuel Leach GL4W-YPR, read 2026-12-17)
    "@I392220571050@": "M41Q-M9N",  # Mary Orrell 3 Apr 1803 Mawdesley = FS Mary Orrell b. 3 Apr 1803, child of a bare Richard Orrell M41Q-MSS (merge candidate with LTTM-H9N) (family of Richard Orrell LTTM-H9N, read 2026-12-17)
    "@I392199935496@": "LTTM-H9N",  # Richard Orrell 1771-7 Feb 1854 Mawdesley = FS Richard Orrell 1771, m. Alice Baybut (family of Richard Orrell LTTM-H9N, read 2026-12-17)
    "@I392199935474@": "LTTM-8ZX",  # Alice Baybut 20 Apr 1773-30 Oct 1853 Croston = FS Alice Baybut 1773 (family of Richard Orrell LTTM-H9N, read 2026-12-17)
    "@I392165532040@": "PF5B-3QT",  # John Taylor 1816-abt 1875 Chadderton = FS John Taylor chr 14 Apr 1816 Oldham, b. Chadderton, d. 1879 Hollinwood, m. Ann Taylor 1839 Middleton; found through Eliza's exact birth (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392165532046@": "PF5B-KVM",  # Ann Taylor abt 1817-abt 1897 = FS Ann Taylor 1815, wife of John (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392220636698@": "PNS3-JYM",  # Abraham Taylor abt 1841 Oldham = FS Abraham Taylor 1840-1851 (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392220636438@": "PF51-F8C",  # Thomas Taylor 1844 Oldham (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392165531957@": "PF51-T21",  # Eliza Taylor 14 Jan 1848-Jan 1914 Oldham = FS Eliza Taylor b. 14 Jan 1848 Prestwich (exact) (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392220636442@": "PFRM-4PF",  # Sarah Ann Taylor 1850 = FS Sarah Ann Taylor 1849 (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392220636444@": "K2P2-VKL",  # Betty Taylor 1854 = FS Betty Taylor 1851-1906 (name in the slot) (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392220636450@": "PF51-BXC",  # Hannah Taylor 1856 (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392220636447@": "L4XL-MJR",  # Moses Taylor 1854-1925 = FS Moses Taylor 1857 (family of John Taylor PF5B-3QT, read 2026-12-17)
    "@I392220703725@": "LKDV-8S9",  # Watson Hardacre Nov 1818-1887 Colne = FS Watson Hardacre 1818-1887 (family of William Hardacre L6LK-ZLS and Susan Hey L6LK-89H, read 2026-12-17)
    "@I392221388128@": "9KZH-2G9",  # Nancy Wilkinson, wife of Watson = FS Nancy Wilkinson 1822 (family of William Hardacre L6LK-ZLS and Susan Hey L6LK-89H, read 2026-12-17)
    "@I392220703727@": "LKDV-8JC",  # James Hardacre Mar 1821-1900 Colne = FS James Hardacre 1821-1900 (FS also has a bare James 1821 M5Z2-8SY: merge candidate) (family of William Hardacre L6LK-ZLS and Susan Hey L6LK-89H, read 2026-12-17)
    "@I392153148895@": "9X3W-XJW",  # Thomas Lund 25 Apr 1824-13 Sep 1904 Marton = FS Thomas Lund b. 1824 Marton, m. Jane Wilkinson 21 Nov 1847 Marton (not GML8-BNL, the Kirkham man Geni merged him with) (family of Thomas Lund 9X3W-XJW, read 2026-12-17)
    "@I392153148902@": "9X3W-XJH",  # Jane Wilkinson 14 Aug 1823 Marton = FS Jane Wilkinson 1825, wife of Thomas (family of Thomas Lund 9X3W-XJW, read 2026-12-17)
    "@I392312262811@": "9X3W-XRN",  # Margaret Lund 1850 Marton = FS Margaret Lund 1849 (family of Thomas Lund 9X3W-XJW, read 2026-12-17)
    "@I392220703730@": "LHW3-X5V",  # Alice Hardacre Aug 1824-Mar 1884 Colne = FS Alice Hardacre 1821-1884, on Susan Hey's list (death year exact, birth three years off) (family of William Hardacre L6LK-ZLS and Susan Hey L6LK-89H, read 2026-12-17)
    "@I392222108296@": "GP3L-TLR",  # John Hargreaves 2 Mar 1824-Dec 1888 Yate Bank = FS John Hargreaves b. 1824 Pickup Bank (beside Yate Bank), m. Mary Ann Appleby 1846 Chorley; his Geni profile is merged with John Hardacre 1826-1871 G5KS-Q3H, a different man (family of John Hargreaves GP3L-TLR, read 2026-12-17)
    "@I392221679952@": "GP3L-FYC",  # Mary Ann Hargreaves 1826-26 Dec 1897 Great Marton = FS Mary Ann Appleby 1826, wife of John (family of John Hargreaves GP3L-TLR, read 2026-12-17)
    "@I392222108298@": "M6HQ-Q4W",  # Alice Hargreaves 25 Oct 1847 Chorley = FS Alice Hargreaves 1847-1890 (family of John Hargreaves GP3L-TLR, read 2026-12-17)
    "@I392222108302@": "M4RL-XHZ",  # Ann Hargreaves abt 1854-Dec 1935 Preston = FS Ann Hargreaves 1853 (her Geni profile is merged with Mary Ann Hardeker LC89-4N9) (family of John Hargreaves GP3L-TLR, read 2026-12-17)
    "@I392222108299@": "M4TQ-D76",  # Joseph Hargreaves 1 Mar 1860-Dec 1875 Preston = FS Joseph Hargreaves 1860 (family of John Hargreaves GP3L-TLR, read 2026-12-17)
    "@I392222108300@": "M4PJ-MW2",  # John Hargreaves 7 Mar 1863-23 Apr 1951 Preston = FS John Hargreaves 1863 (his Geni profile is merged with John Hardacre 1862 2793-21H) (family of John Hargreaves GP3L-TLR, read 2026-12-17)
    "@I392238108314@": "LB19-M17",  # George White 28 Nov 1826-6 Nov 1860 Hilmarton = FS George Downs White, exact birth and death, m. Mary Rivers 1846 Bremhill (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392238108693@": "KWJN-7PB",  # Mary Rivers 4 May 1828-5 Feb 1897 = FS Mary Rivers 1827-1897 (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392238108666@": "L9PH-L5K",  # Lucy White abt 1805-4 Mar 1868 of Bremhill = FS Lucy Noyce White 1805-1876 (death year differs; the name in the slot) (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392238108598@": "LRY3-TQ6",  # Broome Driver 17 Apr 1803-13 Feb 1854 Bremhill = FS Broome Driver 1803-1854; the tree makes him George's father, FS his stepfather (Lucy m. Broome 1828), with Richard Downs PC6Y-591 the preferred father: parentage disputed, both kept (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392234892266@": "LYH5-F17",  # Thomas Henry White 25 Nov 1846-26 Feb 1913 = FS Thomas Henry White 1846-1913 (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392238108703@": "KWJG-5TB",  # Emily White 7 Apr 1850-Apr 1850 = FS Emily White 1850-1850 (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392238108700@": "KWJN-757",  # Amelia White 18 Nov 1853-30 Apr 1940 = FS Amelia White 1853-1940 (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392238108698@": "KWJN-7KX",  # George Ofred Joseph White 1857-1877 = FS George Alfred Joseph White 1857-1877 (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392238108696@": "2CNX-JHC",  # Ernest Authenia White 29 May 1859-26 Dec 1930 = FS Earnest Authenia White 1859-1930 (family of George Downs White LB19-M17, read 2026-12-17)
    "@I392165531962@": "LVHX-5P1",  # Thomas Burgess 1829-Oct 1901 Warford = FS Thomas Burgess abt 1828-27 Oct 1901 Lindow, parents Thomas and Martha Beswick, wives Hannah Mottram and Rachel Mottram (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392165532058@": "LVHK-VSJ",  # Thomas Burgess 1806 Great Warford = FS Thomas Burgess 1806 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392165532061@": "9WC3-FNL",  # Martha Beswick 1802-28 Apr 1835 Knutsford = FS Martha Beswick 1802-1835 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392165531981@": "LVHX-5R2",  # Hannah Mottram abt 1834-May 1893 = FS Hannah Mottram 1836-1893 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392221213468@": "LVHX-5YY",  # Rachel Burgess abt 1855 = FS Rachel Mottram 1853-1938, second wife (the tree has her married name) (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392165531939@": "LVHG-L1D",  # Peter Burgess Sep 1855-Oct 1916 = FS Peter Burgess 1855-1916 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392220636319@": "LVHG-G83",  # Joseph Burgess abt 1857 = FS Joseph Burgess 1857 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392220636321@": "LVHG-GRQ",  # Hannah Burgess 1860 = FS Hannah Burgess 1859 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392220636312@": "LVHG-PN4",  # Mary Ann Burgess 18 Mar 1862-17 Dec 1943 = FS Mary Ann Burgess 1862-1943 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392220636314@": "LVHG-P24",  # Sarah Burgess abt 1864-Apr 1888 = FS Sarah Burgess 1864-1888 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392220636315@": "MV87-SZ2",  # Thomas Burgess 1866 = FS Thomas Edward Burgess 1867 (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392220636318@": "LVHG-59B",  # Harriet Burgess abt 1870-Jan 1926 = FS Harriet Burgess 1870 (the tree has a second Harriet abt 1870, left) (family of Thomas Burgess LVHX-5P1, read 2026-12-17)
    "@I392311331221@": "M874-XKX",  # John Hart Oct 1830 Chorley = FS John Hart m. Sarah Standing 17 Apr 1854 Chorley (a bare marriage record; their first child is 1855) (family of John Hart and Sarah Standing, read 2026-12-17)
    "@I392311331655@": "M874-XKB",  # Sarah Standing 1832-Mar 1913 Wheelton = FS Sarah Standing, bride of 17 Apr 1854 Chorley (family of John Hart and Sarah Standing, read 2026-12-17)
    "@I392296347303@": "M4ND-JBM",  # Thomas Hart 19 Oct 1800 Standish = FS Thomas Hart b. 19 Oct 1800 Blackrod (exact), m. Mary Haslam 1829 Standish, d. 1864 (family of John Hart and Sarah Standing, read 2026-12-17)
    "@I392296347363@": "LWRP-G36",  # Mary Haslam 5 Jul 1806-abt 1854 Chorley = FS Mary Haslam 1800, wife of Thomas (birth year differs; the name in the slot) (family of John Hart and Sarah Standing, read 2026-12-17)
    "@I392217246168@": "MSGK-HTV",  # Benjamin Wimpenny abt 1801-24 Jun 1857 Oldham = FS Ben Wimpenny chr 1 Dec 1799 Oldham, m. Alice Wrigley 1821 Prestwich (family of Ben Wimpenny MSGK-HTV, read 2026-12-17)
    "@I392217247820@": "MSGK-HT1",  # Alice Wrigley abt 1800-11 Sep 1867 Oldham = FS Alice Wrigley 1800-1867 (family of Ben Wimpenny MSGK-HTV, read 2026-12-17)
    "@I392217250415@": "967S-Z55",  # Benjamin Wimpenny abt 1833 Oldham = FS Ben Whimpenny 1833 (family of Ben Wimpenny MSGK-HTV, read 2026-12-17)
    "@I392217250416@": "GF55-4S8",  # John Wimpenny abt 1835 Oldham = FS John Wimpenny 1835 (family of Ben Wimpenny MSGK-HTV, read 2026-12-17)
    "@I392217244823@": "MSPN-CF9",  # Nanny Wimpenny 7 Jan 1822-Jul 1901 Oldham = FS Nanny Wimpenny b. 7 Jan 1822 (exact), chr Greenacres, Oldham; FS gives her no husband, so James Taylor stays unjoined (family of Ben Wimpenny MSGK-HTV, read 2026-12-17)
    "@I392220730551@": "K2PM-BGJ",  # Gilbert Wimpenny 1786-1844 = FS Gilbert Wimpenny K2PM-BGJ, chr 25 Dec 1786 Holmfirth, father John Wimpenny K2PM-BGL, mother unnamed K2PM-BG5 (= Hannah Wortley by the NN rule). Not under the John Wimpenny MT9V-1V5 we are joined to: FamilySearch holds several thin Wimpenny records, and it flags its own duplicate Gilbert MT9D-1C5 (read 2026-12-19)
    "@I392220879622@": "LCJJ-SBJ",  # Sarah Lister = FS Sarah Lister LCJJ-SBJ, b. 22 Mar 1787 and CHRISTENED 29 Apr 1787 at Rothwell, which is the date our own tree carries as her birth, buried 13 Sep 1853 at Rothwell against our death Sep 1853 there. Her FamilySearch parents are John Lister KHTF-SJQ 1730-1807 and Mary Chadwick LZ2H-W44, married 1773 at Sherburn in Elmet, NOT the couple our tree gives her: a parentage dispute, recorded (read 2026-12-19)
    "@I392220879625@": "KCSJ-QLY",  # Samuel Lister 1784 Rothwell = FS Samuel Lister KCSJ-QLY 1784, Sarah's brother in the same FamilySearch family. Same parentage dispute (read 2026-12-19)
    "@I392220879626@": "KZ2P-48D",  # William Alton Lister 15 Feb 1790 Rothwell = FS William Alton Lister KZ2P-48D 1790, Sarah's brother. The middle name Alton is distinctive and matches exactly in the same parish in the same year. Same parentage dispute (read 2026-12-19)
    "@I392220879628@": "M5GR-QT1",  # Rachel Lister 22 Oct 1795 Rothwell - Oct 1867 Ashton under Lyne = FS Rachel Lister M5GR-QT1, birth 22 OCT 1795 to the day and christened 5 NOV 1795 at Rothwell, York, her family's own parish, to a John Lister M5GR-QYL and a Mary M5GR-QB3. Those parents are dateless register stubs, not our couple, but the parish, the exact date and both parents' names agree and the record comes from the Yorkshire Bishop's Transcripts, so our own 22 Oct 1795 almost certainly derives from this christening (read 2026-12-19)
    "@I392217244787@": "GGFD-LJ6",  # James Taylor b. 1822 Oldham, husband of Nanny Wimpenny, = FS James Taylor GGFD-LJ6 b. 1817, whose marriage to Nancy Winepenny 9WTW-9H6 is given as 6 Feb 1842 at Oldham, the exact date and place our own GEDCOM carries for this couple. Found through his daughter Mary Alice, not by searching him: the earlier candidate GMST-JM1, a childless man whose father was of Colne, is NOT him (read 2026-12-19)
    "@I392217245229@": "9WTW-945",  # Mary Alice Taylor abt 1849 Oldham = FS Mary Alice Taylor 9WTW-945 b. 1849 Oldham, the one match, listed as a child of James Taylor GGFD-LJ6 and Nancy Winepenny (read 2026-12-19)
    "@I392217245228@": "GGF6-3TP",  # Ben Taylor abt 1846, christened 10 May 1846 at St Mary, Oldham, = FS Ben Taylor GGF6-3TP b. 1846, a child of the same couple. Same name, same year, same parents (read 2026-12-19)
    "@I392220566565@": "MD43-WQV",  # Hannah Brooks 1735 Almondbury, wife of Martin Wimpenny, = FS Hannah Brook MD43-WQV b. abt 1738 of Almondbury, Yorkshire, the one match, whose husband is given as Martin Wimpeny MD43-WQ7. So Martin is on FamilySearch twice: MT9Q-5VM, ours, christened 21 Jul 1733 Almondbury with his father Gilbert MT9Q-5VH and no wife, and MD43-WQ7 b. 1738 carrying the wife. A merge candidate (read 2026-12-19)
    "@I392311331653@": "KV1D-QCQ",  # Mary Hart 1855-1924 Chorley = FS Mary Hart KV1D-QCQ, chr 4 Feb 1855 at St George, Chorley, the church where her parents John Hart M874-XKX and Sarah Standing M874-XKB married on 17 Apr 1854. The other candidate LRLZ-MBN was born in St Louis and died in Philadelphia (read 2026-12-19)
    "@I392217250420@": "GF53-P2K",  # Alice Wimpenny abt 1848 Oldham, our record a child in the 1851 census, = FS Alice Hebblethwaite GF53-P2K 1848-1894, the eighth child of Ben Wimpenny MSGK-HTV and Alice Wrigley MSGK-HT1, listed under her married surname. Same parents, same birth year; no form needed, she was on the page (read 2026-12-19)
    "@I392220730559@": "MSPY-HJC",  # Samuel Wimpenny 1806-1865 Towleach, Oldham = FS Samuel Winpenny MSPY-HJC, chr 21 Dec 1806 St Mary, Oldham, the same church as four of his siblings. A second candidate MC4Z-9B5 carries no dates at all, only a wife Anna Whitehead MC4Z-91W, and may be a second copy of him (read 2026-12-19)
    "@I392220730550@": "MSPW-5D1",  # Fanny Wimpenny 1798-1868 Oldham = FS Fanny Winpenny MSPW-5D1, chr 11 Mar 1798 St Mary, Oldham, the one match (read 2026-12-19)
    "@I392220730556@": "MSPP-FH6",  # Joseph Wimpenny abt 1802-1822 Oldham = FS Joseph Winpenny MSPP-FH6, b. 1801, d. 1822 Prestwich cum Oldham, Lancaster: same death year and place. The other candidate, MVXX-BFP b. abt 1802 Yorkshire with a wife Nancy Orange, is not him, since ours died at twenty (read 2026-12-19)
    "@I392220730557@": "MSLQ-18G",  # Mally Wimpenny 1794 = FS Mally Winpenny MSLQ-18G, chr 5 Jan 1794 St Mary, Oldham, the one match (read 2026-12-19)
    "@I392220730558@": "MSPN-MYP",  # Nancy Wimpenny 1795 = FS Nancy Winpenny MSPN-MYP, chr 20 Dec 1795 St Mary, Oldham, the one match (read 2026-12-19)
    "@I392220730548@": "MTMG-YKF",  # Edmund Wimpenny 1789-1844 = FS Edmund Wimpenny MTMG-YKF, b. 1789 Almondbury, Yorkshire, wife Sarah Kaye MTMG-Y2M. FamilySearch offered two Edmunds, both married to a Sarah Kaye (the other K2KW-ZM1 with Sarah Kaye K2KW-Z99 and no dates): one man in two records, joined to the one carrying the year and place (read 2026-12-19)
    "@I392220730560@": "MT9B-TPV",  # Sarah Wimpenny 1788-1879 = FS Sarah Wimpenny MT9B-TPV, chr 12 Jul 1788 Holmfirth, Yorkshire, the one match (read 2026-12-19)
    "@I392220730555@": "27VZ-NHJ",  # Jonas Wimpenny abt 1792-1855 = FS Jonas Winpenny 27VZ-NHJ, chr 19 Feb 1792 St Mary's, Oldham, Lancashire, the one match (read 2026-12-19)
    "@I392220679886@": "MT3D-YTN",  # George Wimpenny 1761-1830 = FS George Wimpeny MT3D-YTN, chr 31 Oct 1761 Almondbury, York, the parish where his father Martin MT9Q-5VM was christened in 1733. FamilySearch offered five Georges for this slot and the other four are dateless records with unnamed spouses (MT9K-RL9, MT9B-T55 and two more), so they are thin copies, not rival candidates (read 2026-12-19)
    "@I392220679885@": "MTM1-6XC",  # Edmund Wimpenny 1759-1763 = FS Edmund Wimpeny MTM1-6XC, chr 25 May 1759 Almondbury, York, the one match (read 2026-12-19)
    "@I392220679887@": "MT9X-825",  # Elizabeth Wimpenny 1764 = FS Elizabeth Wimpeny MT9X-825, chr 23 Apr 1764 Almondbury, York, the one match (read 2026-12-19)
    "@I392217250417@": "G323-H1Q",  # Wrigley Wimpenny abt 1844 Oldham = FS Wrigley Wimpenny 1843, son of Ben MSGK-HTV (family of Wrigley Wimpenny G323-H1Q, read 2026-12-17)
    "@I392221987691@": "967M-TRS",  # Ellen Jane Wimpenny abt 1848 Manchester = FS Ellen Jane Wimpenny 1847-1928, wife of Wrigley (family of Wrigley Wimpenny G323-H1Q, read 2026-12-17)
    "@I392221987693@": "G32S-Y6V",  # Louisa Wimpenny 27 Feb 1891 = FS Louisa Wimpenny 1891 (family of Wrigley Wimpenny G323-H1Q, read 2026-12-17)
    "@I392217244239@": "9CBF-DNX",  # Emily Ann Burgess 2 Oct 1876-1883 = FS Emily Ann Burgess 1877-1883, child of Peter Burgess LVHG-L1D and Eliza Taylor (family of Peter Burgess LVHG-L1D, read 2026-12-18)
    "@I392217239191@": "LYH3-Z8T",  # Thomas Burgess abt 1879 = FS Thomas Burgess 1878, same parents (family of Peter Burgess LVHG-L1D, read 2026-12-18)
    "@I392217239193@": "9HW7-YRH",  # Clara Burgess abt 1882-Apr 1951 = FS Clara Burgess 1881, same parents (family of Peter Burgess LVHG-L1D, read 2026-12-18)
    "@I392217239197@": "LYH3-GTT",  # John Burgess abt 1884 = FS John Burgess 1883, same parents (family of Peter Burgess LVHG-L1D, read 2026-12-18)
    "@I392217239199@": "LYH3-G6J",  # William Burgess abt 1889 = FS William Burgess 1889, same parents (family of Peter Burgess LVHG-L1D, read 2026-12-18)
    "@I392165028314@": "K285-GPM",  # James T Taylor Jul 1852-Oct 1911 Oldham = FS James Taylor K285-GPM, the one husband of Ann Leach 9749-V1Y (marriage 1 Jan 1872 Oldham; FS gives him no dates and no children) (family of Ann Leach 9749-V1Y, read 2026-12-18)
    # The twelve children of James T Taylor K285-GPM and Ann Leach 9749-V1Y are not missing from FamilySearch: that
    # couple is duplicated there. K285-GPM + Ann Leach carry the 1 Jan 1872 Oldham marriage and no children at all,
    # while James Taylor PS7L-NYW + Ann Wood Mather MQD5-9J5 carry no marriage and nine children, seven of whom match
    # ours by name and year in the same town. Joined to that side (read 2026-12-19). The mothers disagree, Leach
    # against Wood Mather, and that is the open question; the children's identity does not depend on it.
    "@I392220645669@": "MBH5-3HG",  # Alice Taylor abt 1875 = FS Alice Taylor 1875
    "@I392220646411@": "PS7L-CRD",  # Maria Taylor 1879 = FS Maria Taylor 1879
    "@I392220646412@": "967S-Y51",  # William Taylor 1881 = FS William Taylor 1880
    "@I392220645672@": "PS7L-Q8W",  # Nancy Taylor 29 Mar 1882-26 Aug 1940 = FS Nancy Taylor 1883; FamilySearch's own duplicate search proposed this record when the creation form was filled in
    "@I392220646364@": "PS7L-NBK",  # Samuel Taylor abt 1885 = FS Samuel Taylor 1885
    "@I392220645670@": "PS7L-VJH",  # Eliza Taylor 1887 = FS Eliza Taylor 1887-1938
    "@I392220646365@": "PS7L-ND5",  # Ella Taylor abt 1890 = FS Ella Taylor 1890
    "@I392220491257@": "MQQR-MWR",  # Alice Knight d. 7 Jan 1756 = FS Mrs. Alice Knight 1683-1737, wife of William Knight K4LL-M8J with the same two sons John K483-7QW and William PJ1G-ZFD (death year differs; spouse and both children match) (family of William Knight K4LL-M8J, read 2026-12-18)
    "@I392220546356@": "LXQT-DN1",  # Esther Taylor 1716-1760 Crowshaw Bent Saddleworth = FS Esther Taylor 1714-1757, the one Esther among the six children of John Taylor GLJZ-C7M and Esther Lawton LXQT-DBK (family of John Taylor GLJZ-C7M, read 2026-12-18)
    "@I392220566327@": "KNSH-QF8",  # Samuel *1 Bradley Sr 29 Apr 1751-22 Dec 1794 = FS Samuel Bradley 1751-1794, same parents (years exact) (family of Joseph Bradley Sr K64B-TBF, read 2026-12-18)
    "@I392220566309@": "LH7H-PW8",  # Beriah *1 Bradley 5 May 1754-18 Jan 1776 = FS Beriah Bradley 1754-1776, same parents (years exact) (family of Joseph Bradley Sr K64B-TBF, read 2026-12-18)
    "@I392220566300@": "KX51-13B",  # Barnet ^1 Bradley 5 Feb 1757-24 May 1761 = FS Barnet Bradley 1757-1761, same parents (years exact) (family of Joseph Bradley Sr K64B-TBF, read 2026-12-18)
    "@I392220566312@": "LH7H-PFR", # James ^1 Bradley 2 May 1759-27 Apr 1832 = FS James Bradley 1759-1834, same parents (birth exact; death two years apart) (family of Joseph Bradley Sr K64B-TBF, read 2026-12-18)
    "@I392220566302@": "K8Y1-K62",  # Nancy *1 Bradley 1763-21 Jun 1776 = FS Nancy Bradley 1763-1776, in Joseph Bradley Sr K64B-TBF and Priscilla Redfield L7LK-78G's family of ten, years exact (read 2026-12-19)
    "@I392220566305@": "L7LK-3B5",  # Mercy *1 Bradley 5 Jul 1763-21 Jun 1776 = FS Mercy Bradley 1765, the one Mercy among the same ten children; pre-1900, the name outweighs the two-year gap (read 2026-12-19)
    "@I392220566297@": "LWFN-KYN",  # Bani 2nd *1 Bradley 7 Oct 1748-14 Sep 1776 = FS Benjamin Bradley 1746-1776. Held 2026-12-18 as "Bani vs Benjamin", reversed 2026-12-19 on the slot count: both families have exactly ten children, the other nine match outright, and this is the one left on each side, same death year (read 2026-12-19)
    "@I392220566299@": "LH71-BX8",  # Priscilla *1 Bradley 7 Nov 1743-6 May 1784 Guilford = FS Priscilla Bradley 1743-1784, child of Joseph Bradley Sr K64B-TBF and Priscilla Redfield L7LK-78G (years exact) (family of Joseph Bradley Sr K64B-TBF, read 2026-12-18)
    "@I392220566315@": "KLH1-QGN",  # Phineas *1 Bradley 12 Feb 1746-6 Jun 1768 Guilford = FS Phineas Bradley 1745-1768, same parents (death year exact) (family of Joseph Bradley Sr K64B-TBF, read 2026-12-18)
    "@I392217250804@": "MT9V-1KH",  # Hannah Wortley 1763-1829 Almondbury = FS Hannah Wortley 1763-1829, wife of John Wimpenny MT9V-1V5 (family of Hannah Wortley MT9V-1KH, read 2026-12-17)
    "@I392217250799@": "MT9V-1V5",  # John Wimpenny 1764-1831, husband of Hannah = FS John Wimpenny, husband of Hannah Wortley (family of Hannah Wortley MT9V-1KH, read 2026-12-17)
    "@I392220730561@": "MT9V-1V7",  # John Wimpenny 1786-1848 = FS John Wortley 1784, child of John Wimpenny and Hannah Wortley (name in the slot; likely born before the marriage under his mother's surname) (family of Hannah Wortley MT9V-1KH, read 2026-12-17)
    "@I392220908014@": "9J7M-G8J",  # Thomas Parkinson 1771-May 1841 Caton = FS Thomas Parkinson 1771 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392220908018@": "9J7M-G8L",  # John Parkinson 1773-1775 Caton = FS John Parkinson 1773 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392220908022@": "LHK7-ZH1",  # Francis Parkinson May 1776-Jul 1844 = FS Francis Parkinson 1776 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392220908021@": "LC7P-L4Z",  # Betty Parkinson 1778-abt 1832 = FS Betty Parkinson 1778 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392220908017@": "9J7M-GDP",  # John Parkinson 1781 = FS John Parkinson 1781 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392220908020@": "LC7P-LDL",  # Margaret Parkinson 1786 = FS Margaret Parkinson 1786 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392220908016@": "K8CS-XSD",  # Richard Parkinson 1789-6 Mar 1873 = FS Richard Parkinson 1789-1849 (birth year exact; the deaths disagree) (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392220908012@": "KG79-PT5",  # Jenny Parkinson 1791 = FS Jenny Parkinson 1791 (family of Matthew Parkinson KG79-PTT, read 2026-12-17)
    "@I392221781192@": "L2G3-B64",  # Henry Smith = FS Henry Smith 1754, father of Thomas (family of Thomas Smith L6LK-DRT, read 2026-12-17)
    "@I392221781194@": "L2G3-BK2",  # Anne Smith = FS Anne Smith 1753, mother of Thomas (family of Thomas Smith L6LK-DRT, read 2026-12-17)
    "@I392220551110@": "L6LK-8T1",  # James Hey 1760-16 May 1836 Rochdale = FS James Hey b. 19 Feb 1765 Haworth-16 May 1836 Milnrow (exact death, same parents and wife) (family of James Hey L6LK-8T1, read 2026-12-17)
    "@I392220551114@": "L6LK-DQG",  # Alice Turner 20 Sep 1762-Jul 1841 Colne = FS Alice Turner 1766, m. James 1788 Colne (family of James Hey L6LK-8T1, read 2026-12-17)
    "@I392220564707@": "LKPQ-DKC",  # John Hey 1736-27 Feb 1816 = FS John Hey 1736-1816 (family of James Hey L6LK-8T1, read 2026-12-17)
    "@I392220564710@": "LKPQ-DRR",  # Sarah Webster 1733-20 Oct 1824 = FS Sarah Webster 1733-1824 (family of James Hey L6LK-8T1, read 2026-12-17)
    "@I392220490342@": "L6LK-89H",  # Susan Hey 1792-Jul 1870 Haworth = FS Susan Hey 1792-1870 (family of James Hey L6LK-8T1, read 2026-12-17)
    "@I392220551121@": "GD8Y-M3W",  # Sarah "Sally" Hey 14 Sep 1794 Haworth = FS Sally Hey 1794 (family of James Hey L6LK-8T1, read 2026-12-17)
    "@I392220491281@": "MNTF-LCP",  # William Knight 1653-10 Aug 1699 (tree birthplace Lynn MA, read as the tree's error) = FS William Knight of Saddleworth, father of William K4LL-M8J, Ann KHYQ-BWP and John KZGF-SPW as in the tree (family agreement, 2026-12-17; reverses the 03:0x hold)
    "@I392220491373@": "MHTL-HD4",  # Sarah 1655-16 Dec 1725, wife of William Knight MNTF-LCP = FS Mrs. William Knight (unnamed against named is one person) (2026-12-17)
    "@I392220525075@": "KHYQ-BWP",  # Ann Knight 15 Dec 1678-15 Nov 1687 Saddleworth = FS chr 15 Dec 1678 Saddleworth, child of William MNTF-LCP (tree search, 2026-12-17)
    "@I392220525076@": "KZGF-SPW",  # John Knight 3 Nov 1689 Saddleworth = FS John Knight 1689, child of William MNTF-LCP (read 2026-12-17)
    "@I392221679321@": "GK6Z-3S2",  # Francis McMellon 25 May 1920, child of Francis McMellon GSLL-9JF (read 2026-12-16)
    "@I392222031707@": "G5NC-XC9",  # Monica McMellon 13 Jun 1921, child of Francis McMellon GSLL-9JF (read 2026-12-16)
    "@I392222032266@": "G5NC-6WG",  # Mary McMellon 25 Aug 1922, child of Francis McMellon GSLL-9JF (read 2026-12-16)
    "@I392222031385@": "G5NC-CCB",  # Anthony McMellon 30 Jul 1923, child of Francis McMellon GSLL-9JF (read 2026-12-16)
    "@I392222031920@": "G5NZ-J5M",  # Anne McMellon 11 Mar 1925, child of Francis McMellon GSLL-9JF (read 2026-12-16)
    "@I392222030897@": "G5NC-XZQ",  # Leo McMellon 14 Mar 1926, child of Francis McMellon GSLL-9JF (read 2026-12-16)
    "@I392222031608@": "G5NC-LDW",  # Bernard McMellon 21 Feb 1929, child of Francis McMellon GSLL-9JF (read 2026-12-16)
    "@I392222034059@": "G5NZ-L3F",  # Agnes McMellon 20 Aug 1930, child of Francis McMellon GSLL-9JF (read 2026-12-16)
    "@I392153194634@": "GNFX-CGH",  # Edward Turner 7 Jan 1911, child of Joseph Turner GNFX-F44 (read 2026-12-16)
    "@I392222106888@": "PJ1D-MH9",  # Martha Ann Tuson Jan 1908-Jan 1965 Chorley (created 2026-12-16 as wife of Henry Prescott GF34-FM3; no match as Tuson or Lancaster)
    "@I392220239406@": "PM4V-QRW",  # John Samuel Bacon 9 Sep 1898 Horwich-11 Oct 1981 (FS b. 1899 Horwich), same parents (read 2026-12-16)
    "@I392220372955@": "PMQ2-QZ1",  # Frederick Bacon 1863 = Frederick William Bacon (FS 1861), father of John Samuel Bacon PM4V-QRW (read 2026-12-16)
    "@I392220372968@": "PMQL-3MR",  # Lucy Brownhill 20 Oct 1861 (FS 1862-1912), mother of John Samuel Bacon PM4V-QRW (read 2026-12-16)
    "@I392202224901@": "PJ4L-YK6",  # John Thomas Arrowsmith 20 Apr 1897 Leagram-25 Jan 1962 = John Arrowsmith b. 1898 Leagram (1901 census), same parents (read 2026-12-16)
    "@I392202224982@": "L5TB-SF5",  # John Arrowsmith abt 1862 (FS 1862), father of John Thomas Arrowsmith PJ4L-YK6 (m. 15 May 1895 Chipping; read 2026-12-16)
    "@I392202225002@": "PJ4G-D43",  # Sarah Agnes Cross 16 Apr 1874 (FS 1875), mother of John Thomas Arrowsmith PJ4L-YK6 (read 2026-12-16)
    "@I392309591921@": "GNDB-2DX",  # John Hardacre 1892-9 Dec 1917 Walton-le-Dale = John Hunter Hardacre b. 17 Jun 1892 d. 1917 France; FS father Richard 1869 GFPS-QR9, tree father Richard 1847 9H5W-373 (disputed; read 2026-12-16)
    "@I392309591701@": "GNDB-BBD",  # Martha 1869-11 Dec 1928 = Martha Hunter 1869-1928, mother of John Hunter Hardacre GNDB-2DX (read 2026-12-16)
    "@I392220550918@": "GPCD-2ZZ",  # Grace Hardacre 15 Aug 1886, child of John Hardacre GKBJ-FDP (read 2026-12-16)
    "@I392220550920@": "GPC6-5GR",  # Mary Jane Hardacre 24 Feb 1888, child of John Hardacre GKBJ-FDP (read 2026-12-16)
    "@I392220550923@": "GPCD-KW4",  # Bridget Broadhurst Hardacre 26 Oct 1891, child of John Hardacre GKBJ-FDP (read 2026-12-16)
    "@I392220550926@": "GPC6-ZT2",  # Richard Lucas Hardacre 9 Jan 1894, child of John Hardacre GKBJ-FDP (read 2026-12-16)
    "@I392220550928@": "GPCD-15K",  # Robert Hardacre 16 Jan 1898, child of John Hardacre GKBJ-FDP (read 2026-12-16)
    "@I392220550929@": "GPCD-V3Z",  # Thomas William Hardacre 18 Dec 1899, child of John Hardacre GKBJ-FDP (read 2026-12-16)
    "@I392331233888@": "PJ1C-NPS",  # Henry Warbrick 9 Nov 1885-10 Jan 1886 Clayton-le-Woods (created 2026-12-16 as child of William Warbrick GTXM-KB2 and Elizabeth Ellen Lancaster GQRR-PWM; no match)
    "@I392171171406@": "PJGV-1CX",  # Thomas Warbrick 29 Mar 1917-2 May 1944, child of John James Warbrick PJGK-F79 (read 2026-12-16)
    "@I392171171205@": "PJGK-F79",  # John James Warbrick 23 Jun 1884-17 Nov 1953 (FS 1880-1953, no sources), child of William Warbrick GTXM-KB2; same parents, death year and son Thomas d. 1944 (read 2026-12-16)
    "@I392217253429@": "GQRR-G7R",  # Isobel Warbrick 20 Apr 1891 = Isabella Warbrick 1891, child of William Warbrick GTXM-KB2 (read 2026-12-16)
    "@I392351994167@": "PJ14-L9F",  # Alice McKerney 24 May-17 Jun 1874 Carnforth (created 2026-12-16 as child of Hugh McKerney G7JD-NKN and Alice Sarginson 9JPL-6BW; no match)
    "@I392219729810@": "PJ14-4N2",  # Thomas McKerney 19 Jan 1883-25 Nov 1884 Preston (created 2026-12-16 as child of Hugh McKerney G7JD-NKN and Alice Sarginson 9JPL-6BW; no match)
    "@I392325282825@": "MX8L-2BJ",  # Mary Kenyon 1837-Aug 1864 (FS 1837-1863), first wife of William Parkinson L42C-XLK (m. 25 Mar 1861 Chorley; read 2026-12-16)
    "@I392220631793@": "MF7L-YT2",  # Alice Jane Parkinson 11 Oct 1863-Oct 1863, child of William Parkinson L42C-XLK and Mary Kenyon MX8L-2BJ (read 2026-12-16)
    "@I392220631794@": "LX37-RL5",  # John Thomas Parkinson Jan 1862, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392220631796@": "L428-Y93",  # Joseph Parkinson 28 Sep 1865, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392220630997@": "LYDM-FB7",  # Jane Ann Parkinson 21 Feb 1867, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392220630998@": "L42C-XLV",  # James Parkinson 10 Aug 1868, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392220631795@": "L429-BGS",  # William Parkinson 17 Aug 1870, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392220631000@": "L42Q-9VC",  # Robert Parkinson 29 Jan 1872, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392308506080@": "96DR-SG6",  # Eliza Alice Parkinson 31 Jan 1875, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392220631002@": "96DR-ST9",  # Margaret Parkinson 25 Feb 1877, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392220631003@": "L42W-VR4",  # George Parkinson 26 Jan 1882, child of William Parkinson L42C-XLK (read 2026-12-16)
    "@I392221987143@": "G35W-C3V",  # Elizabeth Ann Kellett 27 Oct 1879-2 Apr 1969, wife of John Prescott LD1S-34H (m. 1907 Chorley; read 2026-12-16)
    "@I392222106886@": "GQMY-MFW",  # Margaret Prescott 28 Aug 1908-2 Feb 1991, child of John Prescott LD1S-34H and Elizabeth Ann Kellett (read 2026-12-16)
    "@I392221987144@": "GF34-FM3",  # Henry Prescott 3 Oct 1913-6 Mar 1985, child of John Prescott LD1S-34H and Elizabeth Ann Kellett (read 2026-12-16)
    "@I392217261657@": "LD1S-3NR",  # Theresa Prescott 14 Dec 1899-2 Mar 1976 = Teresa Prescott 1899-1976, child of Joseph Prescott LTGH-QG6 (read 2026-12-16)
    "@I392165740309@": "L42C-XLK",  # William Parkinson 11 Nov 1841-23 Nov 1923 Chorley (FS 1840), father of Ellen Parkinson 96DR-SBC (read 2026-12-16)
    "@I392165740313@": "L42C-XL2",  # Rosannah Heald 3 Nov 1842 (FS 1842-1910), mother of Ellen Parkinson 96DR-SBC (m. 17 Apr 1865 Chorley; read 2026-12-16)
    "@I392220633740@": "LB4C-JZ9",  # Edward Stringfellow Oct 1902, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392220633743@": "LB4C-LWS",  # Margaret Stringfellow 1905, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392220633742@": "LB4C-LGR",  # Annie Stringfellow 25 Aug 1906, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392220633745@": "PHK5-WMJ",  # Harold Stringfellow Jan 1908, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392220630292@": "PHKR-MMD",  # William Stringfellow 1911, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392220630130@": "GR79-ZDQ",  # Alice Stringfellow 10 Feb 1913, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392220630131@": "PQDM-RJ1",  # Mary Stringfellow 28 Jul 1914, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392220633737@": "PHKR-LTT",  # John Stringfellow Jul 1918, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392285401911@": "PHKT-9PJ",  # Jennie Stringfellow Oct 1920, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392220633739@": "PHKR-4M6",  # Edna M Stringfellow Apr 1922, child of Alfred Stringfellow LH5J-27L (read 2026-12-16)
    "@I392165740292@": "96DR-SBC",  # Ellen Parkinson 28 Jan 1879 Coppull-Sep 1953, wife of Alfred Stringfellow LH5J-27L (m. 26 Jun 1902 Coppull; read 2026-12-16)
    "@I392221777349@": "GSPK-4NH",  # Alice Longton abt 1877 Wheelton = GSPK-4NH b. 1877 Wheelton; FamilySearch parents James Longton LRZR-82W and Margaret Tinsley K8QZ-M2M, tree mother Margaret Prescott G94S-D19: mother disputed (read 2026-12-16)
    "@I392221011881@": "9H5W-3V5",  # William Henry Hardacre 8 May 1870, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011882@": "9H5W-Q4D",  # John Thomas Hardacre 4 May 1871, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011200@": "9H5W-3NB",  # Margaret A Hardacre 1873, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011202@": "9H5W-3N2",  # Lucy Hardacre 1874, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011205@": "G5V1-236",  # James Hardacre 5 May 1876, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011207@": "9H5W-3F6",  # Elizabeth Ellen Hardacre 9 July 1877, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011209@": "9H5W-3NC",  # Jane Hardacre 21 Oct 1879, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011208@": "G5V1-KJH",  # Mary Hardacre 1879, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011214@": "9H5W-3F5",  # Isabella Hardacre 22 Nov 1882, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011211@": "9H5W-3V7",  # Sarah Hardacre 1882, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011879@": "9H5W-3JN",  # Richard Hardacre 17 May 1885, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011885@": "9H5W-3FQ",  # Catherine Hardacre 27 Jul 1887, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011216@": "9H5W-3VF",  # William Hardacre 1887, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392221011217@": "G5V1-XCZ",  # Richard Hardacre 28 Feb 1889, child of Richard Hardacre 9H5W-373 (read 2026-12-16)
    "@I392455794158@": "GS9J-65K",  # Alice Midghall 11 Jul 1891 (FS 1892), child of Richard Midghall LBN9-TR2 and Margaret McKerney L5GJ-TFX (read 2026-12-16)
    "@I392455794159@": "L5GJ-G3B",  # Ernest Raymond Midghall 1 Jan 1894, child of Richard Midghall LBN9-TR2 and Margaret McKerney L5GJ-TFX (read 2026-12-16)
    "@I392455794160@": "GHFD-KL9",  # Frederick Midghall 10 Nov 1895 (FS 1896), child of Richard Midghall LBN9-TR2 and Margaret McKerney L5GJ-TFX (read 2026-12-16)
    "@I392455794162@": "L1TJ-P5Z",  # Hugh Midghall 20 Dec 1898 (FS 1899), child of Richard Midghall LBN9-TR2 and Margaret McKerney L5GJ-TFX (read 2026-12-16)
    "@I392455794161@": "L1TV-N2T",  # Richard Midghall 7 Apr 1900, child of Richard Midghall LBN9-TR2 and Margaret McKerney L5GJ-TFX (read 2026-12-16)
    "@I392160444422@": "L1TJ-KRG",  # Margaret Midghall 21 Dec 1901 (FS 1902), child of Richard Midghall LBN9-TR2 and Margaret McKerney L5GJ-TFX (read 2026-12-16)
    "@I392455795510@": "LBN9-TP4",  # Florence Midghall 12 Jan 1903 (FS 1905), child of Richard Midghall LBN9-TR2 and Margaret McKerney L5GJ-TFX (read 2026-12-16)
    "@I392320070161@": "GHFD-KKD",  # Marion Christina Midghall 21 Jul 1905, child of Richard Midghall LBN9-TR2 and Margaret McKerney L5GJ-TFX (read 2026-12-16)
    "@I392160444696@": "LBN9-TR2",  # Richard Midghall 3 Aug 1864-1929 (FS 1872-1929), husband of Margaret McKerney L5GJ-TFX; birth year disputed (read 2026-12-16)
    "@I392220943650@": "GNDZ-MJK",  # Edmund Turner Oct 1863 Samlesbury-19 Apr 1938 (FS 1864-17 Apr 1938 Preston), son of Ann Turner G2QF-HS2 (read 2026-12-16)
    "@I392153194575@": "PJ1S-K7S",  # Mary Farnworth 16 Nov 1885-19 Apr 1886 Preston (created 2026-12-16 as child of Edward Farnworth G3ZW-M58 and Elizabeth G3Z7-YMH; no match)
    "@I392153194571@": "G3ZW-SX9",  # William Farnworth 18 Nov 1889, child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392153194572@": "G3Z7-BJ7",  # John Farnworth 1 Jan 1891, child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392153194574@": "G3Z7-L99",  # Edward Farnworth 28 Dec 1892 (FS 1893), child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392291442452@": "G3Z7-2FM",  # Mary Ann Farnworth 23 Mar 1895, child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392153194577@": "G3Z7-L94",  # Ellen Farnworth 6 Aug 1897 = Nellie Farnworth 1898, child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392153194578@": "G3ZW-7G6",  # Margaret Farnworth 9 Aug 1899, child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392202224335@": "GDRS-3LB",  # Winifred Farnworth 15 May 1902 = Winnifede Farnworth 1902, child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392202224384@": "GDRS-FVV",  # Thomas Farnworth 29 Sep 1904 (FS 1905), child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392202224367@": "GDRS-7TF",  # Hilda Farnworth 10 Apr 1907, child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392220431422@": "GDRS-8DZ",  # Joseph Farnworth 3 Jan 1909, child of Edward Farnworth G3ZW-M58 and Elizabeth Holden G3Z7-YMH (read 2026-12-16)
    "@I392153194570@": "G3ZW-M58",  # Edward Farnworth 4 Oct 1860-29 Jan 1943 Preston, father of Elizabeth Alice Farnworth G3Z7-RTC (read 2026-12-16)
    "@I392150449004@": "G3Z7-YMH",  # Elizabeth Holden 24 Mar 1867-22 Apr 1949 = Elizabeth (FS 1864), mother of Elizabeth Alice Farnworth G3Z7-RTC; birth year differs (read 2026-12-16)
    "@I392554732106@": "PJ1S-59Q",  # John Hardacre 19 May 1857 Walton-le-Dale (created 2026-12-16 as child of Robert Hardacre GKVC-X1G and Grace Hodgkinson GKVZ-QF5; no match; a later John 1865 GKBJ-FDP suggests he died young)
    "@I392312266979@": "GKVZ-7S4",  # Elizabeth Hardacre 1853 = Elizabeth Hodgkinson 1852-1909, wife of James Reed GKVC-LX4 and mother of Grace Reed GC62-1M9; on FamilySearch already the daughter of Robert Hardacre GKVC-X1G and Grace Hodgkinson, born before their 1853 marriage (read 2026-12-16)
    "@I392220551579@": "PJ1S-66W",  # Ann Hardacre 1 Apr 1852-13 Apr 1853 Walton-le-Dale (created 2026-12-16 as child of Richard Hardacre GKVZ-SXD and Ann Walker GKVZ-74M; no match)
    "@I392219731437@": "PJ19-3VT",  # Mary McKerney 1852 Enniskillen-13 Jun 1887 Preston (created 2026-12-16 as child of Hugh McKerney GJB3-M6Q and Mary GRJ8-4Z9; no match under McKerney or as wife of Thomas Platt)
    "@I392220676717@": "LHTZ-QYG",  # William Berry 1844 Billinge-Mar 1879 = William Berry 1847 Bickerstaffe (no death on FS); the only William of Henry Berry LZ4L-PPV and Jane Stringfellow on both sides; birth year disputed (read 2026-12-16)
    "@I392220489237@": "K85B-6FT",  # William Parkinson 1823, child of Mathew Parkinson L6LK-D6C and Mary Smith MLGW-8BN (read 2026-12-16)
    "@I392220489241@": "L6LR-F3G",  # James Parkinson 1829-Apr 1910, child of Mathew Parkinson L6LK-D6C (FS 1829-1910; read 2026-12-16)
    "@I392220489243@": "L6LR-FWC",  # Joseph Parkinson 1834 (FS 1835), child of Mathew Parkinson L6LK-D6C (read 2026-12-16)
    "@I392220879876@": "9491-BKY",  # Robert Smith 12 Feb 1805-12 Sep 1869 Colne, child of Thomas Smith L6LK-DRT and Margaret Turner L6LK-69Z (FS 1805-1869; read 2026-12-16)
    "@I392153931069@": "L6LK-DRT",  # Thomas Smith Mar 1778-19 Jan 1866 Colne (FS 1782-1862), father of Mary Smith MLGW-8BN; dates differ (read 2026-12-16)
    "@I392153931081@": "L6LK-69Z",  # Margret "Peggy" Turner Apr 1778-21 Jan 1855 (FS 1780-1830), mother of Mary Smith MLGW-8BN (m. 1799 Colne); death differs by 25 years (read 2026-12-16)
    "@I392220664849@": "27J4-F4T",  # John Hailwood b. 23 Jan 1757, father of Richard Hailwood L237-HD6 (m. 1775; read 2026-12-16)
    "@I392220664850@": "27J4-F4B",  # Elizabeth 1755-1811, mother of Richard Hailwood L237-HD6 (read 2026-12-16)
    "@I392165740392@": "MQZD-D8Q",  # William Stopford 1755, father of Margaret Stopford L237-ZDF (her second parent set on FamilySearch; read 2026-12-16)
    "@I392165740407@": "MQZD-D8D",  # Esther Ellison 1755-abt 1811 = Esther, wife of William Stopford, mother of Margaret Stopford L237-ZDF (read 2026-12-16)
    "@I392220664853@": "L237-6Z9",  # John Hailwood 24 Mar 1806 (FS 1805), child of Richard Hailwood L237-HD6 (read 2026-12-16)
    "@I392220664855@": "KVBC-JMK",  # Alice Hailwood 18 Mar 1810, child of Richard Hailwood L237-HD6 (read 2026-12-16)
    "@I392220664857@": "KCV7-RB7",  # Hester Hailwood 1812 = Esther Hailwood 1812-1892, child of Richard Hailwood L237-HD6 (read 2026-12-16)
    "@I392220664859@": "M6HV-Z8K",  # Edward Hailwood Abt. 1818, child of Richard Hailwood L237-HD6 (read 2026-12-16)
    "@I392220664860@": "L237-JF6",  # Margaret Hailwood 16 Jun 1827, child of Richard Hailwood L237-HD6 (read 2026-12-16)
    "@I392165740367@": "L237-HD6",  # Richard Hailwood 8 Nov 1778-14 Feb 1857, father of William Halewood M4JM-QRV (read 2026-12-16)
    "@I392165740368@": "L237-ZDF",  # Margaret Stopford Feb 1781-28 Dec 1850, mother of William Halewood M4JM-QRV (1781-1850; read 2026-12-16)
    "@I392220570932@": "M4NM-11G",  # Samuel Mosscrop 1785-Apr 1857 = Samuel Moscrop, father of Mary Mosscrop KZ52-CPL (read 2026-12-16)
    "@I392165740380@": "M4N9-MM4",  # Ann Baxendale 1785 = Ann Baxondale (FS 1789), mother of Mary Mosscrop KZ52-CPL (m. 15 Jul 1810; read 2026-12-16)
    "@I392153189949@": "L6LK-D6C",  # Mathew Parkinson 1792-Jan 1865 (FS 1797-1865), father of Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392153189940@": "MLGW-8BN",  # Mary Ellen Smith 17 Dec 1800-26 Feb 1870 = Mary Smith 1800-1870, mother of Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220660181@": "9H57-NGD",  # Richard Turner 13 Jun 1876, child of Richard Turner LLC2-7SF and Jane Fowler (read 2026-12-16)
    "@I392287264120@": "9H57-LFF",  # James Turner 24 Oct 1878, child of Richard Turner LLC2-7SF and Jane Fowler (read 2026-12-16)
    "@I392220660182@": "9H57-L6N",  # John Turner 26 Jul 1880, child of Richard Turner LLC2-7SF and Jane Fowler (read 2026-12-16)
    "@I392220660183@": "9H57-LXH",  # Henry Turner 1 Sep 1882, child of Richard Turner LLC2-7SF and Jane Fowler (read 2026-12-16)
    "@I392153196394@": "LLC2-7SF",  # Richard Turner 16 Jan 1846-18 Jul 1911 Walton-le-Dale, father of Joseph Turner GNFX-F44 (read 2026-12-16)
    "@I392221674252@": "9H57-LFT",  # Jane Fowler 25 Jun 1846, mother of Joseph Turner GNFX-F44 (m. 8 Oct 1870; read 2026-12-16)
    "@I392220483269@": "LC89-4N9",  # Mary Ann Hardeker 1852, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220489249@": "GNF6-9XT",  # Richard Hardacre 11 Apr 1853, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220483467@": "LC89-HS6",  # James Hardacre 26 Mar 1855, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220483469@": "LC89-HCQ",  # Matthew Hardacre 20 Mar 1857, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392160446025@": "LC89-HDT",  # Jane Hardacre 6 Dec 1858, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220483271@": "LC89-H2Y",  # William Hardeker 1861, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220483470@": "2793-21H",  # John Hardacre 9 Dec 1862, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220483471@": "LC89-HY9",  # Agnes Hardacre 15 Jul 1865 (FS 1866), child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220483472@": "LC89-C96",  # Margaret Hardacre 23 Jan 1868, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220483474@": "LC89-CW5",  # Elizabeth Ellen Hardacre 1870, child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220483475@": "LC89-C85",  # Thomas Hardacre 1873 (FS 1872), child of John Hardacre G5KS-Q3H and Agnes Parkinson LC89-4HM (read 2026-12-16)
    "@I392220631477@": "M6HD-2WJ",  # Richard Hailwood 1836, child of William Hailwood M4JM-QRV (read 2026-12-16)
    "@I392220631344@": "KHVG-1ZT",  # Esther Hailwood Abt. 1839 (FS 1837), child of William Hailwood M4JM-QRV (read 2026-12-16)
    "@I392220631345@": "M4B4-GFJ",  # Ellen Hailwood abt 1848 (FS 1847), child of William Hailwood M4JM-QRV (read 2026-12-16)
    "@I392220631346@": "M6HK-Y31",  # William Hailwood Jun 1850, child of William Hailwood M4JM-QRV (read 2026-12-16)
    "@I392220631407@": "M4Y1-RPP",  # John Hailwood 1854 (FS 1853), child of William Hailwood M4JM-QRV (read 2026-12-16)
    "@I392165740340@": "M4JM-QRV",  # William Hailwood 1808-17 Mar 1888 = William Halewood 1809-1888, father of Margaret Hailwood LH5F-YQY (read 2026-12-16)
    "@I392165740357@": "KZ52-CPL",  # Mary Mosscrop 31 Mar 1811-3 Sep 1880, mother of Margaret Hailwood LH5F-YQY (read 2026-12-16)
    "@I392165740299@": "LH5F-YQY",  # Margaret Hailwood b. 29 Jan 1842, wife of Edward Stringfellow LH5F-YST (m. 1869 Charnock Richard; read 2026-12-16)
    "@I392220631479@": "PH2M-XG2",  # Elizabeth Ann Stringfellow 18 Jan 1870, child of Edward Stringfellow LH5F-YST (read 2026-12-16)
    "@I392220630353@": "LH5F-YQB",  # William Henry Stringfellow 14 Oct 1871, child of Edward Stringfellow LH5F-YST (read 2026-12-16)
    "@I392220630407@": "GNFJ-44G",  # James Stringfellow 13 Jun 1874, child of Edward Stringfellow LH5F-YST (read 2026-12-16)
    "@I392220630354@": "LH5F-Y7M",  # Mary Jane Stringfellow 30 Sep 1877, child of Edward Stringfellow LH5F-YST (read 2026-12-16)
    "@I392165740258@": "LH5J-27L",  # Alfred Stringfellow 9 Jun 1879, child of Edward Stringfellow LH5F-YST (read 2026-12-16)
    "@I392220630355@": "LH5J-2WD",  # Edward Stringfellow 27 May 1883 (FS 1884), child of Edward Stringfellow LH5F-YST (read 2026-12-16)
    "@I392153149124@": "G5KS-Q3H",  # John Hardacre b. 4 Jun 1826 = G5KS-Q3H (b. 1824), husband of Agnes Parkinson LC89-4HM with the same 11 children as the tree; LKDV-HC7 (b. 4 Jun 1826, d. 1871 Chorley, no family) is likely the same man: merge candidate (read 2026-12-16)
    "@I392153149187@": "LC89-4HM",  # Agnes Parkinson b. 9 Oct 1831 (FS 1825), d. 8 Jan 1885 (FS Mar quarter 1885, Chorley), wife of John Hardacre G5KS-Q3H (read 2026-12-16)
    "@I392220675994@": "LHG2-NVF",  # Noah Amos Stringfellow b. 26 Jan 1847 Wrightington = Noah Stringfellow LHG2-NVF (same date and place; FamilySearch parents William Stringfellow LBYY-CK1 and Elizabeth Benson, not James and Elizabeth Turner: disputed; read 2026-12-16)
    "@I392220675989@": "LH5F-YSP",  # Thomas Stringfellow 24 Nov 1834-1894 = Thomas Eastwood Stringfellow 1834-1894, child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220676006@": "LHT2-S4H",  # James Stringfellow 15 Feb 1836-1890, child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220675985@": "LH5N-WD4",  # Sarah Ann Stringfellow 26 Apr 1838-1891, child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392165740266@": "LH5F-YST",  # Edward Stringfellow 8 Dec 1840, child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220675978@": "LH5F-YSB",  # Alice Stringfellow 19 Aug 1844 (FS 1843), child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220675999@": "LHRR-J29",  # Elizabeth Stringfellow Dec 1845 (FS 1846), child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220675984@": "GMT5-LXJ",  # John Stringfellow 23 Jun 1849 (FS 1848), child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220675987@": "LH5J-L2Q",  # Richard Stringfellow Jan 1851 (FS 1850), child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220675988@": "LH5F-Y3S",  # Alfred Stringfellow Oct 1852 (FS 1853), child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220676004@": "LH5J-LL9",  # Jane Stringfellow Dec 1855-1894, child of James Stringfellow LZ4L-5BJ and Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220943635@": "G2QF-HS2",  # Ann (abt 1843), wife of James Hardacre GNNX-1S5 = Ann Turner 1843-1918, his only wife on FamilySearch, m. 26 Jan 1867 (read 2026-12-16)
    "@I392220943636@": "GNDC-Y4C",  # Alice Hardacre abt 1868, child of James Hardacre GNNX-1S5 (read 2026-12-16)
    "@I392220943638@": "GFPS-QR9",  # Richard Hardacre abt 1869, child of James Hardacre GNNX-1S5 (read 2026-12-16)
    "@I392220943639@": "GNDC-LYV",  # Elizabeth Jane Hardacre abt 1870 = Elizabeth 1869, child of James Hardacre GNNX-1S5 (read 2026-12-16)
    "@I392220943641@": "GNDC-25N",  # Jane Hardacre abt 1872, child of James Hardacre GNNX-1S5 (read 2026-12-16)
    "@I392220943645@": "GNDC-X8V",  # Margaret Hardacre April 1877, child of James Hardacre GNNX-1S5 (read 2026-12-16)
    "@I392220943647@": "GNDC-YHH",  # William Henry Hardacre 1881 (FS 1880), child of James Hardacre GNNX-1S5 (read 2026-12-16)
    "@I392221010429@": "GPZ4-2TJ",  # Joseph H Hardacre 2 May 1884 (FS 1883), child of James Hardacre GNNX-1S5 (read 2026-12-16)
    "@I392221009919@": "G2QF-CBF",  # Thomas George Hardacre 12 Mar 1888, child of James Hardacre GNNX-1S5 (read 2026-12-16)
    "@I392220908217@": "PJB1-DZC",  # Ann Brierley abt 1831 Walton-le-Dale - Oct 1885 (created 2026-12-16 as child of William Brierley 9KC4-4C1 and Alice Walmsley; no match)
    "@I392220908214@": "PJBB-KRR",  # Edward Brierley 1833 Brindle - 28 Mar 1873 (created 2026-12-16; no match)
    "@I392220908216@": "PJB1-NG6",  # John Albert Brierley 15 Jul 1840 Walton-le-Dale (created 2026-12-16; no match; the tree's death "abt 1818" is before his birth and was left off)
    "@I392220908222@": "PJBB-T1X",  # Thomas Brierley Jul 1824 Pleasington - 9 Mar 1852 (created 2026-12-16 as child of William Brierley 9KC4-4C1 and Alice Walmsley; no match)
    "@I392220908215@": "PJBB-LS4",  # Nancy Brierley 1830 - 1884 (created 2026-12-16 as child of William Brierley 9KC4-4C1 and Alice Walmsley; the one offer, G1DV-3TY, was buried 1850 at Bury)
    "@I392220675329@": "PJBB-LDL",  # Sarah Turner 1829-1895 Wrightington (created 2026-12-16 as child of Thomas Turner PC8H-5JM and Ann Seddon; no match)
    "@I392220675327@": "GBTX-65B",  # John Turner b. 1833 Wrightington (the only one born there that year; m. Dorothy Brack; attached 2026-12-16)
    "@I392220675333@": "PJB1-C6F",  # Ann Turner 1822 Wrightington (created 2026-12-16 as child of Thomas Turner PC8H-5JM and Ann Seddon; the one offer, M4RV-XX9, was an infant b. and d. 1 Oct 1821 at Preston)
    "@I392220675330@": "K2K7-3V3",  # Ruth Turner chr. 6 Apr 1825 Eccleston (found by the Add Child form, attached 2026-12-16)
    "@I392220632976@": "PC8H-5JM",  # Thomas Turner 1786, husband of Ann Seddon PC84-34K (read 2026-12-16)
    "@I392220908220@": "GZWP-H1D",  # Joseph Brierley 03 SEP 1827, child of William Brierley 9KC4-4C1 (read 2026-12-16)
    "@I392220908219@": "GZWG-RXQ",  # James Brierley 25 Jun 1835, child of William Brierley 9KC4-4C1 (read 2026-12-16)
    "@I392220908221@": "GZWP-CFD",  # Sarah Brierley 26 JAN 1838, child of William Brierley 9KC4-4C1 (read 2026-12-16)
    "@I392222058997@": "GZWP-M4B",  # Matthew Brierley 14 NOV 1845, child of William Brierley 9KC4-4C1 (read 2026-12-16)
    "@I392220676720@": "M1MF-RY7",  # Mary Berry 1829, child of Henry Berry LZ4L-PPV (read 2026-12-16)
    "@I392220676719@": "LHTZ-Q5J",  # Ellen Berry 1831, child of Henry Berry LZ4L-PPV (read 2026-12-16)
    "@I392220676718@": "LZ4L-591",  # Robert Berry 1836, child of Henry Berry LZ4L-PPV (read 2026-12-16)
    "@I392220676714@": "LHTZ-QT4",  # elizabeth berry 1843, child of Henry Berry LZ4L-PPV (read 2026-12-16)
    "@I392220676716@": "M6D3-ZX3",  # Henry Berry 1845, child of Henry Berry LZ4L-PPV (read 2026-12-16)
    "@I392220676721@": "LHTZ-QB4",  # Richard Berry 1850, child of Henry Berry LZ4L-PPV (read 2026-12-16)
    "@I392220675324@": "M4B9-Q23",  # Alice Turner b. 1 Jan 1807 (found by the Add Child form, attached to Thomas Turner PC8H-5JM and Ann Seddon, 2026-12-16)
    "@I392220675337@": "PJBB-43K",  # Mary Turner 1809 Wrightington (created 2026-12-16 as child of Thomas Turner and Ann Seddon; no match with date and place)
    "@I392220675336@": "PJBB-PFQ",  # Jane Turner 1813 Wrightington (created 2026-12-16, same)
    "@I392220675334@": "PJBB-8M8",  # Peter Turner 1818 Wrightington (created 2026-12-16, same)
    "@I392220675335@": "M4BS-Y68",  # Thomas Turner b. 28 May 1815, chr. Eccleston by Chorley 25 Jun 1815, under a bare Thomas Turner M4BS-Y6P and Ann M4BS-YX7 (read 2026-12-16)
    "@I392220662745@": "M46Q-SJ9",  # James Seddon 7 May 1783, child of Robert Seddon G2PC-86Y (read 2026-12-16)
    "@I392220662746@": "G2PC-W4J",  # John Seddon 28 Oct 1788, child of Robert Seddon G2PC-86Y (read 2026-12-16)
    "@I392220662747@": "G4JY-S2F",  # Margaret Seddon 20 Jul 1790, child of Robert Seddon G2PC-86Y (read 2026-12-16)
    "@I392220662761@": "M4H2-TJ1",  # Martha Seddon 18 Mar 1792, child of Robert Seddon G2PC-86Y (read 2026-12-16)
    "@I392220662785@": "G2PH-182",  # Matthew Seddon 13 Jun 1794, child of Robert Seddon G2PC-86Y (read 2026-12-16)
    "@I392220632982@": "G2PC-86Y",  # Robert Seddon chr. 29 Jul 1739 All Saints Wigan, d. 1811, father of Ann Seddon PC84-34K (read 2026-12-16)
    "@I392220632984@": "K45T-WZB",  # Margaret Barker (tree, b. 11 Nov 1749) = Margaret Bulloch b. 1761 on FamilySearch, wife of Robert Seddon (m. 1782) and mother of Ann 1787: same husband and daughter, surname and year disputed (read 2026-12-16)
    "@I392220736349@": "M41V-Z63",  # Peter Sergent b. 9 Jul 1812 (found by the Add Child form; attached to Edward Serjeant M6HY-FFM and Mary Smith, 2026-12-16)
    "@I392220632978@": "PC84-34K",  # Ann Seddon 1787-1868 (tree 15 Mar 1787), mother of Elizabeth Turner LZ4L-RWV (read 2026-12-16)
    "@I392220908207@": "KHR5-BLD",  # Ann Walmsley b. 18 Mar 1811 Mellor, same date; FamilySearch parents John Walmsley K4V5-DY3 and Ann KZXC-KQP (a bare copy); parentage disputed (read 2026-12-16)
    "@I392220908212@": "GVD6-LD2",  # John Walmsley chr. 22 Jan 1815 Blackburn, same date; FamilySearch parents John Walmsley MQVH-2YD and Ann Smith GM33-12V: parentage disputed (read 2026-12-16)
    "@I392220676536@": "KHTN-H92",  # James Whittle 1766, child of Henry Whittle L4CV-RW3 (read 2026-12-16)
    "@I392220676537@": "M4YY-K5D",  # Betty Whittle 1767, child of Henry Whittle L4CV-RW3 (read 2026-12-16)
    "@I392220676539@": "M4BS-RLZ",  # Thomas Whittle 1769, child of Henry Whittle L4CV-RW3 (read 2026-12-16)
    "@I392220676540@": "M4Y1-1HV",  # Catherine Whittle 1774, child of Henry Whittle L4CV-RW3 (read 2026-12-16)
    "@I392220676544@": "M4B4-TB3",  # Jane Whittle 1783, child of Henry Whittle L4CV-RW3 (read 2026-12-16)
    "@I392220676545@": "M4B9-RQG",  # William Whittle 1785, child of Henry Whittle L4CV-RW3 (read 2026-12-16)
    "@I392220676542@": "M4YY-Q8H",  # Henry Whittle 1779 (FamilySearch has Henry 1777 and 1779; the exact year; read 2026-12-16)
    "@I392220676712@": "LZ4L-PPV",  # Henry Berry 1808-1891, m. Jane Stringfellow LZ4L-PGR 1829 (read 2026-12-16)
    "@I392220632906@": "LZ4L-RWV",  # Elizabeth Turner 1812 (tree 23 Jun 1811), m. James Stringfellow LZ4L-5BJ 1833 (read 2026-12-16)
    "@I392220908361@": "LRNQ-TVV",  # Peter Brierley b. 8 Mar 1795 School Lane, d. abt Dec 1859 (found by FamilySearch's Add form; attached to Thomas Brierley M4JD-TMT and Ann Turner, 2026-12-16)
    "@I392220908356@": "KZ82-35B",  # John Brierley b. 5 May 1802 Walton-le-Dale, same date (under Thomas Brierley 29SH-5H3, a copy of M4JD-TMT; read 2026-12-16)
    "@I392220908355@": "M4K8-2ZJ",  # Samuel Brierley b. 17 Apr 1804, same date (under Thomas Brierley M4K8-28M; read 2026-12-16)
    "@I392220908206@": "MQ11-TSG",  # Betty Walmsley b. 2 Sep 1798, same date both sides; parents disputed: tree John Walmsley and Ann Marsden, FamilySearch Thomas John Walmsley M42K-NDC and Ann Dewhurst M3DX-5T3 (read 2026-12-16)
    "@I392220676113@": "L4CV-RW3",  # Henry Whittle 1734-1808 (tree 1737), father of Elizabeth Whittle LZ4L-PZL (read 2026-12-16)
    "@I392220676114@": "KK96-6G8",  # Jane Astley 1740-1804 (tree 1744), m. Wrightington 1765 (read 2026-12-16)
    "@I392166146985@": "KD9X-W4J",  # William Lee = William Leigh 1797-1867 (tree b. Oct 1792), m. Elizabeth Mackrell Leyland 1820 (read 2026-12-16 on Martha GPCY-7WD)
    "@I392166146987@": "KZKH-H68",  # Elizabeth Mackarell = Elizabeth Mackrell 1801-1877 (read 2026-12-16)
    "@I392241508183@": "GPCY-HFZ",  # Helen Lee 19 Dec 1834, child of William Leigh KD9X-W4J (read 2026-12-16)
    "@I392241508087@": "L2YC-NMX",  # Ann Lee 31 May 1837, child of William Leigh KD9X-W4J (read 2026-12-16)
    "@I392241508957@": "GPCT-SWS",  # Robert Lee 1824, child of William Leigh KD9X-W4J (read 2026-12-16)
    "@I392241507994@": "GPCB-XFC",  # William Lee 1845, child of William Leigh KD9X-W4J (read 2026-12-16)
    "@I392220078437@": "MHC1-1NM",  # Henry Cowperthwaite 25 Oct 1791, child of Henry Cowperthwaite L4QD-MKT (read 2026-12-16)
    "@I392220078436@": "MHZM-7WQ",  # Elizabeth Cowperthwaite 5 Sep 1793, child of Henry Cowperthwaite L4QD-MKT (read 2026-12-16)
    "@I392220078435@": "MHZQ-GNW",  # Thomas Airey Cowperthwaite 24 Jul 1797, child of Henry Cowperthwaite L4QD-MKT (read 2026-12-16)
    "@I392220078434@": "L4QD-MJ1",  # Margaret Cowperthwaite 28 Feb 1799, child of Henry Cowperthwaite L4QD-MKT (read 2026-12-16)
    "@I392403391565@": "MHZ4-68W",  # Agnes Cowperthwaite Aug 1803, child of Henry Cowperthwaite L4QD-MKT (read 2026-12-16)
    "@I392220675964@": "LH5N-W4Y",  # Ellen Stringfellow 1800, child of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392220675969@": "LYYY-195",  # Ellen Stringfellow 1805, child of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392220675970@": "LZ4L-PGR",  # Jane Stringfellow May 1807, child of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392220675973@": "LY15-5ZQ",  # Elizabeth Stringfellow 27 Mar 1809, child of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392220632916@": "LZ4L-5BJ",  # James Stringfellow 27 Mar 1809, child of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392220675975@": "LH5N-WCS",  # Henry Stringfellow 15 Nov 1811, child of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392296669136@": "LWH9-7NW",  # William Stringfellow 14 Nov 1818, child of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392296669500@": "LWH9-W7B",  # Thomas Stringfellow 10 Jun 1821, child of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392220078433@": "G3F4-KPP",  # Ann Cowperthwaite 1787 = Anne Nancy (read 2026-12-16)
    "@I392220675966@": "LH5N-WH3",  # Catherine Stringfellow 1802 = Catharine (read 2026-12-16)
    "@I392220632932@": "LZ4L-PZL",  # Elizabeth Whittle 1781-1837, wife of James Stringfellow G3DK-2LX (read 2026-12-16)
    "@I392220661144@": "M4C9-CDV",  # John Baldwin 9 Nov 1787, child of William Baldwin K88S-82Q (read 2026-12-16)
    "@I392220661146@": "M483-YNY",  # William Baldwin 1792-1793 (read 2026-12-16)
    "@I392220661138@": "M46F-3J3",  # Sarah Baldwin 5 May 1794 = Sally Baldwin 1794 (read 2026-12-16)
    "@I392220908204@": "K16M-HMF",  # John Walmsley, father of Alice Walmsley 9KC4-4ZF (attached 2026-12-16)
    "@I392220908205@": "K16M-H4Q",  # Ann Marsden 1776 (attached 2026-12-16)
    "@I392220908363@": "LRF9-X1G",  # Thomas Brierley 6 Oct 1779, child of Thomas Brierley M4JD-TMT (read 2026-12-16)
    "@I392220908364@": "LRF1-8NX",  # Sarah Brierley 08 JAN 1782, child of Thomas Brierley M4JD-TMT (read 2026-12-16)
    "@I392220908359@": "LRF1-DZS",  # James Brierley 01 SEP 1784, child of Thomas Brierley M4JD-TMT (read 2026-12-16)
    "@I392220908362@": "LRF1-XFV",  # John Brierley 13 JUN 1786, child of Thomas Brierley M4JD-TMT (read 2026-12-16)
    "@I392220908365@": "LRFR-GBM",  # Richard Brierley 25 Oct 1788, child of Thomas Brierley M4JD-TMT (read 2026-12-16)
    "@I392220908366@": "LRF1-XSG",  # Sally Brierley 07 DEC 1789, child of Thomas Brierley M4JD-TMT (read 2026-12-16)
    "@I392220908357@": "M671-N6T",  # Richard Brierley 25 Oct 1792, child of Thomas Brierley M4JD-TMT (read 2026-12-16)
    "@I392220672991@": "LWH9-7N4",  # James Stringfellow 1777-1777, child of James Stringfellow L7WV-L1T (read 2026-12-16; died 1777 both sides)
    "@I392220632927@": "G3DK-2LX",  # James Stringfellow 8 Nov 1778, child of James Stringfellow L7WV-L1T (read 2026-12-16)
    "@I392234743918@": "LCTJ-FCD",  # Jane Latham 31 Jan 1762, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392234745382@": "KL6L-D6N",  # Robert Moon 3 Oct 1784, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392235626630@": "GCW4-1HQ",  # Alice Moon 24 Sep 1786, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392235626632@": "LZDJ-467",  # Henry Moon 4 Jan 1789, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392235626633@": "GLTR-DMJ",  # Mary Moon 3 Feb 1799, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392235626634@": "LHVR-CKX",  # Peter Moon 19 Jul 1801, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392235626635@": "PMK7-YDY",  # John Moon 06 Mar 1791, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392235626636@": "LD5J-ZCK",  # Elizabeth Moon 8 Sep 1793, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392235634756@": "LZ5F-SDW",  # Thomas Moon 17 Apr 1796, family of Henry Moon M6W6-BMZ (read 2026-12-16)
    "@I392221986662@": "LZKM-T17",  # Ellen Dicconson = Ellen Dickinson 1738-1809 (read 2026-12-16)
    "@I392234743857@": "M6W6-BMZ",  # Henry Moon 1764-1802 (read 2026-12-16)
    "@I392160445434@": "991W-B25",  # Anne Cockin = "Agnes", wife of Allan Oscliff 991W-B2X (read 2026-12-16)
    "@I392220661131@": "K88S-82Q",  # William Baldwin, father of Ellen Baldwin KD3V-Y3L (read 2026-12-16; FS b. 1766, Ancestry 1748)
    "@I392220661133@": "KZ6J-7QP",  # Sally Prince (read 2026-12-16)
    "@I392220908352@": "M4JD-TMT",  # Thomas Brierley 1753-1820, father of William Brierley 9KC4-4C1 (read 2026-12-16)
    "@I392199935162@": "M6HY-FFM",  # Edward Serjeant, father of Sarah Sergeant KDQM-THT (attached 2026-12-16)
    "@I392199935090@": "M6HY-FF6",  # Mary Smith (attached 2026-12-16)
    "@I392391266802@": "PJBT-HVZ",  # George Mason, father of Thomas Waddington Mason MK8S-X2V (created 2026-12-16)
    "@I392308416733@": "PJBT-8TH",  # Stringfellow (1635), father of Thomas Stringfellow L1WD-Z35 (created 2026-12-16)
    "@I392309567861@": "K4PF-SH3",  # James Dobson, father of Elizabeth Dobson L6Y3-Q9Z (attached 2026-12-16)
    "@I392352018671@": "MHPW-XMP",  # John Maugham, father of Mary Maugham 9WJ9-GPW (attached 2026-12-16)
    "@I392352018679@": "MHPW-X9Z",  # Annas Broune (attached 2026-12-16)
    "@I392244651898@": "PJBR-26G",  # Francis Joseph Cutler, father of Wilfred Gerard Cutler GTDG-R55 (created 2026-12-16)
    "@I392244651954@": "GTDG-BFN",  # Ellen "Helen" Nixon, named only "Nixon" on FamilySearch (read 2026-12-16)
    "@I392241417866@": "PJBT-DDS",  # Ralph Nicholas Brindle, father of Mary Brindle GTX3-W7B (created 2026-12-16)
    "@I392460786123@": "M6WX-J3W",  # John Lancaster, father of John Lancaster P7S7-51D (attached 2026-12-16)
    "@I392460795443@": "M6WX-J3V",  # Ann Grime (attached 2026-12-16)
    "@I392556125860@": "L56X-G9J",  # Robert Gee, father of John Gee GH1H-VXG (attached 2026-12-16)
    "@I392238037507@": "KD17-9JY",  # Edward Smith, father of Ellen Smith LW6T-WLS (attached 2026-12-16)
    "@I392238037588@": "K8MG-B85",  # Ellen (attached 2026-12-16)
    "@I392359901112@": "PJBR-D3D",  # Thomas Fish, father of John Fish LW6T-WVX (created 2026-12-16)
    "@I392359901128@": "PJBT-K6J",  # Catherine (created 2026-12-16)
    "@I392220548271@": "KCVQ-27J",  # Jane Knowles, mother of Ann and Mary Morris (attached 2026-12-16)
    "@I392296703352@": "M41H-83F",  # Henry Rutter, father of Elizabeth Rutter LZXV-W2T (attached 2026-12-16)
    "@I392307843384@": "M41H-83R",  # Elizth Baxtonden (attached 2026-12-16)
    "@I392320619058@": "M6SV-X7Z",  # Ralph Morris, father of James Morris PW76-N6W (attached 2026-12-16)
    "@I392321370475@": "M6SV-XWM",  # Mary Ellison (attached 2026-12-16)
    "@I392320056514@": "LDYK-GK1",  # John Charles Hope, father of William Hope M642-7V2 (attached 2026-12-16)
    "@I392336884797@": "LDYX-LZ4",  # Elizabeth Mutch (attached 2026-12-16)
    "@I392153199217@": "K81V-RMQ",  # George Eccles, father of William Eccles P647-3MN (attached 2026-12-15)
    "@I392153199235@": "M647-TRB",  # Mary Rycroft (attached 2026-12-15)
    "@I392153195257@": "KHSF-5G1",  # Elizabeth Taylor, mother of William Eccles P7HL-PYZ (attached 2026-12-15)
    "@I392356093585@": "KC4Q-R8T",  # John Lund, father of Thomas Lund GCZW-VCY (attached 2026-12-15)
    "@I392356093601@": "K4BD-SL1",  # Catherine Mawdesley = Catherine (attached 2026-12-15)
    "@I392153148947@": "KCYB-7PX",  # James Orrell, father of Richard Orrell K264-SPP (attached 2026-12-15)
    "@I392153148976@": "KDQM-THT",  # Sarah Sergeant (attached 2026-12-15)
    "@I392241423001@": "M6WN-1FS",  # John Baxendale, father of Robert Baxendale PHKG-LDC (attached 2026-12-15)
    "@I392241422781@": "GPCY-7WD",  # Martha Lee = Martha Leigh (attached 2026-12-15)
    "@I392297826778@": "K8JP-1Y4",  # Thomas Swarbrick, father of Mary Swarbrick G43C-1L6 (attached 2026-12-15)
    "@I392297826781@": "M6W2-4PD",  # Nancy Ann Smith (attached 2026-12-15)
    "@I392219053441@": "K86N-K6C",  # William Barrow, father of Richard Barrow K4R1-QZ2 (attached 2026-12-15)
    "@I392219053760@": "KCCY-NB7",  # Mary Rigby (attached 2026-12-15)
    "@I392352996113@": "M4F1-6C4",  # John Riding, father of Mary Ann Riding KCZ4-PY8 (attached 2026-12-15)
    "@I392352996115@": "M67K-337",  # Elizabeth Heaton (attached 2026-12-15)
    "@I392153189902@": "9KC4-4C1",  # William Brierley, father of Ellen Brierley G8J3-12P (attached 2026-12-15)
    "@I392153189925@": "9KC4-4ZF",  # Alice Walmsley (attached 2026-12-15)
    "@I392220488534@": "G3PY-X9S",  # Joseph Woodruffe, father of John Woodruff LY3M-NWH (attached 2026-12-15)
    "@I392153189871@": "KD3V-Y3L",  # Ellen Baldwin (attached 2026-12-15)
    "@I392316280721@": "KCJ7-KY2",  # Nicholas Rigby, father of Alice Rigby K67V-8XX (attached on FamilySearch 2026-12-15)
    "@I392316280723@": "K8SW-BY3",  # Catherine Smith, Nicholas's wife on FamilySearch
    "@I392358447973@": "PJB5-1G6",  # William Tootell, father of Alice Tootell GGLY-L8L (created on FamilySearch 2026-12-15)
    "@I392358447975@": "PJB5-C8G",  # Ellen, his wife (created 2026-12-15)
    "@I392165747973@": "M6C8-67R",  # John Osliff, father of Allan Osliff 991W-B2X (attached 2026-12-15)
    "@I392165747987@": "M6C8-6W4",  # Jane Edmundson (attached 2026-12-15)
    "@I392150452432@": "LT94-B4C",  # Thomas Kirkham = Thomas Kirkham 1779, father of Ann Kirkham L1PB-3MR (re-read)
    "@I392217635967@": "LT94-YVB",  # Jane Yates = Jane 1788, mother of Ann Kirkham L1PB-3MR (re-read)
    "@I392220652207@": "K8HQ-75T",  # Thomas Smith = Thomas Smith 1840, father of Barbara Smith GC63-47Z (re-read)
    "@I392220652208@": "KCDL-V5X",  # Ellen Smith = Ellen Ashworth 1843, mother of Barbara Smith GC63-47Z (re-read)
    "@I392312247963@": "M41W-3W3",  # Henry Tattersall = Henry Tattersall 1785, father of Eleanor Tattersall LH58-6QY (re-read)
    "@I392312247964@": "LH58-6W7",  # Alice = Alice Woodruff 1785, mother of Eleanor Tattersall LH58-6QY (re-read)
    "@I392261354437@": "GV4W-8MM",  # William Moulding = William Moulding 1784, father of Grace Moulding L2P1-BCY (re-read)
    "@I392261354457@": "MH4R-RZN",  # Ellen Moss = Ellen Moss 1786, mother of Grace Moulding L2P1-BCY (re-read)
    "@I392308541636@": "LWCD-7KD",  # Thomas Robinson = Thomas Robinson 1805, father of Hugh Robinson L5X5-LY5 (re-read)
    "@I392308541637@": "LCX8-4H2",  # Mary Riding = Mary Riding 1806, mother of Hugh Robinson L5X5-LY5 (re-read)
    "@I392239901536@": "LV68-YTD",  # James Massam = James Massam 1850, father of James Massam LV68-198 (re-read)
    "@I392239901644@": "2CNB-S7Q",  # Elizabeth Barton = Elizabeth Barton 1858, mother of James Massam LV68-198 (re-read)
    "@I392426324301@": "KCQJ-243",  # Adam Howarth = Adam Howarth 1809, father of Jane Howarth LX71-PYR (re-read)
    "@I392426324321@": "KHBW-4YF",  # Alice Caldwell = Alice Caldwell 1811, mother of Jane Howarth LX71-PYR (re-read)
    "@I392295275708@": "K8SQ-HC4",  # Thomas Bamber = Thomas Bamber 1820, father of Mark Ambrose Bamber LKRG-F5Q (re-read)
    "@I392295275709@": "LKRG-8F6",  # Ann Holmes = Ann Holmes 1822, mother of Mark Ambrose Bamber LKRG-F5Q (re-read)
    "@I392244696578@": "PJ75-Y1J",  # George Woodcock = George Woodcock 1829, father of Mary Alice Woodcock GMGB-B2W (re-read)
    "@I392244696590@": "GMG1-ZM4",  # Margaret Trafford = Margaret Trafford 1832, mother of Mary Alice Woodcock GMGB-B2W (re-read)
    "@I392257232339@": "PSCX-TGZ",  # John Baldwin = John Baldwin 1809, father of Mary Baldwin GK1G-KXX (re-read)
    "@I392257232340@": "PSC6-1R7",  # Betty Baldwin = Elizabeth Worden 1813, mother of Mary Baldwin GK1G-KXX (re-read)
    "@I392291592458@": "KZR8-524",  # John Brierley = John Brierley 1759, father of Matthew Brierley LRNQ-PR4 (re-read)
    "@I392291592459@": "KDQ3-2R2",  # Elizabeth Parkinson = Elizabeth Parkinson 1763, mother of Matthew Brierley LRNQ-PR4 (re-read)
    "@I392290630044@": "L2JR-56V",  # William Draper = William Draper 1797, father of William Draper LT8Z-5VX (re-read)
    "@I392290630300@": "M4BQ-DFH",  # Jane Draper = Jenny Draper 1795, mother of William Draper LT8Z-5VX (re-read)
    "@I392256807994@": "LFZD-29X",  # John Gardner = John Gardner 1851, father of Agnes Gardner G8QV-19N
    "@I392256807997@": "G8QV-Y2Z",  # Elizabeth Gardner = Elizabeth Seed 1854, mother of Agnes Gardner G8QV-19N
    "@I392295270161@": "M4F1-CQ6",  # James Dickinson = James Yates 1818, father of Alice Jane Dickinson LDHS-WF1
    "@I392295270189@": "KLZ4-7HZ",  # Jane Yates = Jane Dickinson 1819, mother of Alice Jane Dickinson LDHS-WF1
    "@I392221852190@": "L2M6-FSP",  # William Kerfoot = William Kerfoot 1868, father of Beatrice Kerfoot LTGQ-33P
    "@I392221852192@": "L21W-VTT",  # Ann Walmsley = Ann Walmsley 1870, mother of Beatrice Kerfoot LTGQ-33P
    "@I392350179953@": "KGM7-4WX",  # John Marsden = John Marsden 1841, father of Benjamin George Marsden LHRL-R9B
    "@I392350179954@": "LW3Q-FH5",  # Mary Ann Marsden = Mary Ann Rostron 1844, mother of Benjamin George Marsden LHRL-R9B
    "@I392353657285@": "LCDD-K67",  # William Turner = William Turner 1803, father of Catherine Turner KHLN-L1S
    "@I392353657305@": "9H5W-3KP",  # Lucy Goodshaw = Lucy Goodshaw 1810, mother of Catherine Turner KHLN-L1S
    "@I392260776842@": "PJGL-VVF",  # Henry Prescot = Henry Prescot 1776, father of David Prescott L1PB-QVL
    "@I392221777328@": "M4NK-LMY",  # Ann Whittle = Ann Whittle 1787, mother of David Prescott L1PB-QVL
    "@I392234648569@": "M6WL-GHJ",  # Jeremiah Rosbottom = Jeremiah Rosbottom 1777, father of Dorothy Rosbottom LD4R-MHN
    "@I392234648576@": "M6WL-GC9",  # Winifred Whittle = Winefred Whittle 1783, mother of Dorothy Rosbottom LD4R-MHN
    "@I392150451172@": "GPCT-NV5",  # Isabella Lee = Isabella Leigh 1846-1892, mother of Elizabeth Ellen Lancaster GQRR-PWM (PJGG-733 merged into GPCT-NV5 2026-12-17)
    "@I392220853346@": "49VR-X51",  # Ellena Holland = Ellena Holland 1593, mother of Elizabeth Leach LR3S-7SS
    "@I392393380011@": "G3JM-6FD",  # Michael Gray = Michael Gray 1819, father of Ellen Gray LH28-XTJ
    "@I392393428206@": "G3JM-YBL",  # Ann Prince = Ann Prince 1823, mother of Ellen Gray LH28-XTJ
    "@I392220632964@": "KHGQ-TXJ",  # John Roper = John Roper 1734, father of Ellen Roper LCCJ-LZW
    "@I392220675591@": "LVN9-X7M",  # Elizabeth Parker = Elizabeth 1730, mother of Ellen Roper LCCJ-LZW
    "@I392350181183@": "L42C-J3B",  # Thomas Harrison = Thomas Harrison 1870, father of Fanny Harrison LTZ3-1VZ
    "@I392350181184@": "M1SG-S7H",  # Dorothy B Harrison = Dorothy Boardman Greenwood 1875, mother of Fanny Harrison LTZ3-1VZ
    "@I392222032302@": "G7J8-2GM",  # William McMellon = William McMellon 1860, father of Francis McMellon GSLL-9JF
    "@I392222034557@": "G7J8-L5T",  # Annie Cotton = Ann Cotton 1857, mother of Francis McMellon GSLL-9JF
    "@I392241423568@": "GNFX-WXL",  # Richard Dickinson = Richard Dickinson 1874, father of Gertrude Dickinson G5PW-VYW
    "@I392241423570@": "PHK6-C6J",  # Teresa Dickinson = Theresa Newsham 1873, mother of Gertrude Dickinson G5PW-VYW
    "@I392312266976@": "GKVC-LX4",  # James Reed = James Reed 1854, father of Grace Reed GC62-1M9
    "@I392286299001@": "GNDS-CV3",  # James Livesey = James Livesey 1858, father of James Livesey GXDJ-6X1
    "@I392286299052@": "GNDS-QGS",  # Cicely Jane Waring = Cecily Jane Waring 1861, mother of James Livesey GXDJ-6X1
    "@I392153194633@": "GNFX-F44",  # Joseph Turner = Joseph Turner 1885, father of Jane Turner GHYT-73V
    "@I392150440184@": "G3Z7-RTC",  # Elizabeth Alice Farnworth = Elizabeth Alice Farnworth 1887, mother of Jane Turner GHYT-73V
    "@I392351991053@": "MNFV-TJ1",  # Richard Gaulter = Richard Gaulter 1830, father of John Gaulter MH97-LLR
    "@I392299316825@": "M45P-5PL",  # Thomas Clark = Thomas Clark 1862, father of John James Clark PH8B-BVM
    "@I392299316826@": "PH8B-9XP",  # Mary Dewhurst = Mary Dewhurst 1868, mother of John James Clark PH8B-BVM
    "@I392290630097@": "MHMS-535",  # Lawrence Turner = Lawrence Turner 1790, father of John Turner MHMS-53S
    "@I392290630117@": "MHMS-5QZ",  # Margaret "Peggy" BAMBER (Turner) = Margaret Bamber 1797, mother of John Turner MHMS-53S
    "@I392239865896@": "GQT7-WTF",  # Roger Roscoe = Roger Roscoe 1848, father of Margaret Ellen Roscoe G4J7-Q5Y
    "@I392220562547@": "K6HV-643",  # James Turner = James Turner 1733, father of Margaret Turner GFVD-BKT
    "@I392220562551@": "KC1G-RG3",  # Isabel Walmsley = Isabel Walmsley 1737, mother of Margaret Turner GFVD-BKT
    "@I392359853725@": "M41Q-TK3",  # James Wilding = James Wilding, father of Mary Wilding LCCS-ZCR
    "@I392350180176@": "PQGX-TTP",  # William Jas Morris = William James Morris 1858, father of Nellie Morris G7Q8-YKC
    "@I392350180177@": "21RP-XQT",  # Jane Ann Morris = Jane Ann Gillett 1859, mother of Nellie Morris G7Q8-YKC
    "@I392309232810@": "GMZH-VMF",  # Rowland Cornay of Roseacre = Rowland Cornall 1671, father of Richard Cornish M4YY-RVQ
    "@I392353699665@": "MH7T-WCF",  # Rosamond Welsh\Walsh, 8thGGM = Rosamond Welsh 1674, mother of Richard Cornish M4YY-RVQ
    "@I392220490653@": "LT24-SH9",  # Thomas Balshaw = Thomas Balshaw 1866, father of Thomas Balshaw GC6G-T8R
    "@I392220490659@": "LYVY-65T",  # Alice Mills = Alice Mills 1862, mother of Thomas Balshaw GC6G-T8R
    "@I392244651954@": "GTDG-BFN",  # Ellen "Helen" Nixon = Nixon, mother of Wilfred Gerard Cutler GTDG-R55
}
for a, f in FS_READ.items():
    if a not in a2f and f not in f2a:
        a2f[a], f2a[f], how[a] = f, a, "read on the child's FamilySearch page, 2026-12-15"
# The walk goes on from the hand-found and judged people too (2026-12-15): they were joined after it had ended, so
# their parents, children and spouses were never tried (Richard Hardacre 1810 and four more, same name and year).
walk([a for a in {**FS_FOUND, **FS_FOUND_1215, **FS_JUDGED, **FS_READ} if a2f.get(a) in fs])

# ---------- join Geni profiles to joined people (needs a relative to agree) ----------
REL = {"father": "F", "mother": "M", "son": "C", "daughter": "C", "husband": "S", "wife": "S"}
a2g, g_how = {}, {}
def a_rel(a, k):
    if k in "FM": return {A_par[a][k]} - {None}
    if k == "C": return A_ch[a]
    return A_sp[a]
for gid, g in geni.items():
    if not g.get("page"): continue
    for a, p in anc.items():
        if a in a2g or not names_ok(p["name"], g["name"]) or not years_ok(year(p["bt"]), g["by"], 3): continue
        agree = [(rel, rid) for rel, rid in G_rel[gid] if REL.get(rel) and any(
            names_ok(anc[x]["name"], geni[rid]["name"]) and years_ok(year(anc[x]["bt"]), geni[rid]["by"], 5)
            for x in a_rel(a, REL[rel]))]
        if agree:
            a2g[a] = gid; g_how[a] = f"Geni page {g['page']}; agrees on " + ", ".join(f"{r} {geni[i]['name']}" for r, i in agree)
            for rel, rid in agree:  # the agreeing relatives get their Geni IDs too
                for x in a_rel(a, REL[rel]):
                    if x not in a2g and names_ok(anc[x]["name"], geni[rid]["name"]):
                        a2g[x] = rid; g_how[x] = f"listed as {rel} on Geni page {g['page']}"
            break
# Geni IDs Emma matched by hand (identifications.md, the Moon male line), attached only where the FS ID agrees.
HAND = {"LDY2-VHZ": "6000000144077151851", "94WX-XF2": "6000000144075705834", "LZYQ-7HR": "6000000188561986824",
        "L63B-TX2": "6000000006150455340", "L7YT-3LC": "6000000025156748366"}
for f_, gid in HAND.items():
    if f_ in f2a and f2a[f_] not in a2g:
        a2g[f2a[f_]] = gid; g_how[f2a[f_]] = "identifications.md (Emma), via the FS ID"

# ---------- paths ----------
def find(prefix, y):
    c = [i for i, p in anc.items() if p["name"].startswith(prefix) and y in p["bt"]]
    return c[0] if c else None
def anc_up(x):
    d = {x: 0}; q = [x]
    while q:
        y = q.pop()
        for p in A_par[y].values():
            if p and (p not in d or d[p] > d[y] + 1): d[p] = d[y] + 1; q.append(p)
    return d
mine = anc_up(ANC_ME)
def chain_down(a, t):
    prev = {a: None}; q = collections.deque([a])
    while q:
        x = q.popleft()
        if x == t: break
        for c in A_ch[x]:
            if c not in prev: prev[c] = x; q.append(c)
    if t not in prev: return None
    p, x = [], t
    while x: p.append(x); x = prev[x]
    return p[::-1]
def path_to(t):
    best = None
    for via in [t] + sorted(A_sp[t]):
        up = anc_up(via)
        for a in up:
            if a in mine:
                k = (mine[a] + up[a], a, via)
                if best is None or k < best: best = k
    if not best: return None
    _, top, via = best
    left = chain_down(top, ANC_ME)[::-1]          # Cometan ... top
    right = chain_down(top, via)[1:]               # below top ... via
    return left + right + ([t] if via != t else [])

def edge_src(x, y):
    """how the step x-y is supported: FS when FamilySearch links the two joined people the same way."""
    s = ["Ancestry"]
    fx, fy = a2f.get(x), a2f.get(y)
    if fx and fy and (fy in F_ch[fx] or fx in F_ch[fy] or fy in F_sp[fx]): s.append("FamilySearch")
    gx, gy = a2g.get(x), a2g.get(y)
    if gx and gy and any(r == gy for _, r in G_rel.get(gx, [])) or gx and gy and any(r == gx for _, r in G_rel.get(gy, [])):
        s.append("Geni")
    return s

def label(i):
    p = anc[i]
    yrs = "-".join(v for v in (str(year(p["bt"]) or ""), str(year(p["dt"]) or "")) if v) or "?"
    return f"{p['name']} ({yrs})"

os.makedirs(OUT, exist_ok=True)
keep, md = set(), []
md.append("# Cometan: small synoptic tree, paths to relatives on Wikidata\n")
md.append("Built by `scripts/cometan_synoptic.py` from local files only: his Ancestry tree "
          "(`targets/brandon-reese-taylor/Cometan's Family Tree.ged`), the five FamilySearch exports (`*.rmtree`), and the saved Geni "
          "pages (`Geni - *.html`). Ancestry and FamilySearch people are joined structurally from Cometan (PJ9Y-N11) outward; "
          "a Geni profile joins only where one of its Geni relatives also joins. The tree is "
          "`reports/cometan/synoptic/cometan-synoptic.ged`.\n")
md.append(f"Joined: {len(a2f)} Ancestry people to FamilySearch; {len(a2g)} to Geni.\n")
md.append("Each step says which sources link the two people: **FS** = FamilySearch links them (both are joined and "
          "parent/child or spouse there), **Geni** = a saved Geni page links them, otherwise Ancestry only.\n")
summary = []
for qid, label_, pre, y, why in TARGETS:
    t = find(pre, y)
    if not t:
        md.append(f"\n## {label_} ({qid})\n\nNot found in the Ancestry tree.\n"); continue
    p = path_to(t)
    if not p:
        md.append(f"\n## {label_} ({qid})\n\nNo path from Cometan in the Ancestry tree.\n"); continue
    keep |= set(p)
    md.append(f"\n## {label_} ({qid})\n\nWikidata link: {why}.\n")
    md.append("| # | Person | FamilySearch | Geni | Step from the line above |")
    md.append("|---|---|---|---|---|")
    weak = 0
    for k, i in enumerate(p):
        step = "" if k == 0 else " + ".join(edge_src(p[k - 1], i))
        if k and step == "Ancestry": weak += 1
        md.append(f"| {k} | {label(i)} | {a2f.get(i, '')} | {a2g.get(i, '')} | {step} |")
    summary.append((label_, qid, len(p) - 1, weak))
md.insert(4, "\n## Summary\n\n| Relative | Wikidata | Steps | Steps on Ancestry only |\n|---|---|---|---|\n" +
          "\n".join(f"| {a} | {b} | {c} | {d} |" for a, b, c, d in summary) + "\n")

# GEDCOM of the path people, with every source ID
xid = {i: f"@P{n}@" for n, i in enumerate(sorted(keep), 1)}
g = ["0 HEAD", "1 SOUR cometan_synoptic.py", "1 GEDC", "2 VERS 5.5.1", "1 CHAR UTF-8"]
for i in sorted(keep):
    p = anc[i]
    g += [f"0 {xid[i]} INDI", f"1 NAME {p['name']}"]
    if p["sex"]: g.append(f"1 SEX {p['sex']}")
    if p["bt"]: g += ["1 BIRT", f"2 DATE {p['bt']}"]
    if p["dt"]: g += ["1 DEAT", f"2 DATE {p['dt']}"]
    g.append(f"1 REFN {i}"); g.append("2 TYPE Ancestry")
    if i in a2f: g += [f"1 _FSFTID {a2f[i]}", f"2 NOTE joined: {how[i]}"]
    if i in a2g: g += [f"1 _GENI {a2g[i]}", f"2 NOTE {g_how[i]}"]
fams = {}
for i in keep:
    for role in "FM":
        par = A_par[i][role]
        if par in keep:
            key = (A_par[i]["F"] if A_par[i]["F"] in keep else None, A_par[i]["M"] if A_par[i]["M"] in keep else None)
            fams.setdefault(key, set()).add(i)
for i in keep:
    for s_ in A_sp[i]:
        if s_ in keep:
            key = (i, s_) if anc[i]["sex"] == "M" else (s_, i)
            fams.setdefault(key, set())
for n, ((h, w), kids) in enumerate(sorted(fams.items(), key=str), 1):
    g.append(f"0 @F{n}@ FAM")
    if h: g.append(f"1 HUSB {xid[h]}")
    if w: g.append(f"1 WIFE {xid[w]}")
    g += [f"1 CHIL {xid[c]}" for c in sorted(kids)]
g.append("0 TRLR")
open(f"{OUT}/cometan-synoptic.ged", "w", encoding="utf-8", newline="\n").write("\n".join(g) + "\n")
open(f"{OUT}/paths.md", "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")
print(f"joined FS {len(a2f)}, Geni {len(a2g)}; {len(keep)} people on the paths")
for s in summary: print(s)
