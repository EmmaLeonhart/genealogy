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
        if by is not None and yb is not None and abs(by - yb) > 3:
            continue
        rows.append((a, p.get("name"), p.get("bt") or "", p.get("dt") or "",
                     b, q.get("bt") or "", q.get("dt") or "", a2f[b]))
        break

with open("reports/cometan/synoptic/duplicate-copies.tsv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["ancestry", "name", "birth", "death", "joined_copy", "copy_birth", "copy_death", "familysearch"])
    w.writerows(sorted(rows, key=lambda r: r[1] or ""))
print(f"{len(rows)} Geni-only dead people are a second copy of someone already joined")
