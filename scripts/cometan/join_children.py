# Joins an already-joined Ancestry parent's children to the children read off the parent's FamilySearch page:
# same first name and birth years within 2, one-to-one. Prints the FS_READ lines for synoptic.py; writes nothing.
#   python scripts/cometan/join_children.py <ancestry parent id> "<Name year FSID>; ..."
import io, contextlib, runpy, re, sys
b = io.StringIO()
with contextlib.redirect_stdout(b):
    g = runpy.run_path("scripts/cometan/synoptic.py")
anc, a2f, year = g["anc"], g["a2f"], g["year"]
parent, page = sys.argv[1], sys.argv[2]
parent = g["f2a"].get(parent, parent)  # a FamilySearch id works too
fs = [re.match(r"\s*(.+?) (\d{4}) ([A-Z0-9]{4}-[A-Z0-9]{3})\s*$", x).groups() for x in page.split(";") if x.strip()]
used = set()
for c in sorted(g["A_ch"][parent], key=lambda c: year(anc[c].get("bt")) or 0):
    n, y = anc[c]["name"], year(anc[c].get("bt"))
    if c in a2f:
        continue
    hit = [f for f in fs if f[2] not in used and f[0].split()[0].lower() == n.split()[0].lower() and y and abs(int(f[1]) - y) <= 2]
    if len(hit) == 1:
        used.add(hit[0][2])
        print(f'    "{c}": "{hit[0][2]}",  # {n} {anc[c].get("bt")}, child of {anc[parent]["name"]} {a2f.get(parent)} (read {sys.argv[3] if len(sys.argv) > 3 else ""})')
    else:
        print(f"# no single match: {n} {anc[c].get('bt')} ({len(hit)} candidates)")
