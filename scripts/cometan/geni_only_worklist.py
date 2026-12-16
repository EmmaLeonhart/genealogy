# Worklist for the queue item "every dead person in Cometan's GEDCOM gets FamilySearch": the Ancestry people joined to
# Geni but not to FamilySearch, dead (a death date, or born before 1926), each with the joined relatives whose
# FamilySearch page is where to look for them (or add them). Writes reports/cometan/synoptic/geni-only-dead.tsv.
import runpy, io, contextlib, csv
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    g = runpy.run_path("scripts/cometan/synoptic.py")
a2f, a2g, anc, year = g["a2f"], g["a2g"], g["anc"], g["year"]
A_par, A_ch, A_sp = g["A_par"], g["A_ch"], g["A_sp"]
# People already decided and left unjoined (a disputed parentage, a parent held for her) are not worked again.
import re
decided = set()
for line in open("reports/cometan/synoptic/familysearch-parent-additions.tsv", encoding="utf-8"):
    f = line.rstrip("\n").split("\t")
    if len(f) > 5 and re.match(r"(left apart|not added|not joined)", f[5]):
        decided |= set(re.findall(r"@I\d+@", f[2]))
rows = []
for a in a2g:
    if a in decided:
        continue
    if a in a2f:
        continue
    p = anc[a]
    by = year(p.get("bt"))
    if not (p.get("dt") or (by is not None and by < 1926)):
        continue
    rel = []
    for r, x in (("father", A_par[a]["F"]), ("mother", A_par[a]["M"])):
        if x and x in a2f: rel.append(f"{r} {anc[x]['name']} {a2f[x]}")
    for x in sorted(A_sp[a], key=str):
        if x in a2f: rel.append(f"spouse {anc[x]['name']} {a2f[x]}")
    for x in sorted(A_ch[a], key=str):
        if x in a2f: rel.append(f"child {anc[x]['name']} {a2f[x]}")
    rows.append((0 if rel else 1, by or 0, a, p["name"], p.get("bt") or "", p.get("dt") or "", p.get("bp") or "", a2g[a], "; ".join(rel)))
rows.sort(key=lambda r: (r[0], r[1], r[2]))
with open("reports/cometan/synoptic/geni-only-dead.tsv", "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, delimiter="\t", lineterminator="\n")
    w.writerow(["ancestry", "name", "birth", "death", "birth_place", "geni", "joined_relatives_on_familysearch"])
    for r in rows: w.writerow(r[2:])
print(len(rows), "dead Geni-only;", sum(1 for r in rows if r[0] == 0), "with a relative joined to FamilySearch")
