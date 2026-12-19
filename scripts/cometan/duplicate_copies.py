# Geni-only dead people in Cometan's tree who are a SECOND COPY of someone already joined to FamilySearch.
# Found by hand 2026-12-19 (Watson, James and Alice Hardacre, Thomas HARDACRE): their FamilySearch record is right,
# but synoptic.py skips the join because that FamilySearch id already belongs to another Ancestry person with the
# same name and dates. Joining them needs the two copies merged first, so they are not FamilySearch work at all.
# Writes reports/cometan/synoptic/duplicate-copies.tsv. Read-only.
import runpy, io, contextlib, csv, re, unicodedata

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    g = runpy.run_path("scripts/cometan/synoptic.py")
a2f, a2g, anc, year = g["a2f"], g["a2g"], g["anc"], g["year"]

def key(p):
    n = unicodedata.normalize("NFKD", (p.get("name") or "").lower())
    n = re.sub(r"[^a-z ]", " ", n)
    return tuple(sorted(w for w in n.split() if len(w) > 1))

joined = {}
for a in a2f:
    joined.setdefault(key(anc[a]), []).append(a)

rows = []
for a in a2g:
    if a in a2f:
        continue
    p = anc[a]
    by = year(p.get("bt"))
    if not (p.get("dt") or (by is not None and by < 1926)):
        continue
    for b in joined.get(key(p), []):
        q = anc[b]
        yb = year(q.get("bt"))
        if by is not None and yb is not None:
            if abs(by - yb) > 3:
                continue
            ev = "same name, births within 3 years"
        elif (p.get("dt") or "")[-4:] and (p.get("dt") or "")[-4:] == (q.get("dt") or "")[-4:]:
            ev = "same name and death year, one birth missing"
        else:
            ev = "name only, dates missing on one side: NOT established"
        rows.append((a, p.get("name"), p.get("bt") or "", p.get("dt") or "",
                     b, q.get("bt") or "", q.get("dt") or "", a2f[b], ev))
        break

with open("reports/cometan/synoptic/duplicate-copies.tsv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["ancestry", "name", "birth", "death", "joined_copy", "copy_birth", "copy_death", "familysearch", "evidence"])
    w.writerows(sorted(rows, key=lambda r: r[1] or ""))
good = [r for r in rows if not r[8].startswith("name only")]
print(f"{len(good)} established duplicates of someone already joined, "
      f"{len(rows) - len(good)} more on the name alone (dates missing on one side)")
