#!/usr/bin/env python3
"""Compare the birth and death years of each proposed FamilySearch identification with the Wikidata item's.

Why (2026-12-21): Emma asked whether wd:Q546611 Charles the Child already had two FamilySearch ids. He had none, but
the one-parent run proposed G6JF-SVL for him: Charles, born 876, died 877, a younger half-brother of the same name.
Same father, same given name, thirty years apart. The matcher compares names and parents and never a date.

A line is HELD when either year differs by more than LIMIT. An item or record with no year is not held by this.
    python scripts/check-p2889-dates.py FILE.qs [FILE.qs ...]        report only
    python scripts/check-p2889-dates.py --drop FILE.qs [...]          also take the held lines out of the files
Holds go to reports/p2889-date-conflicts.tsv. Reads Wikidata, sends nothing."""
import csv, json, pathlib, re, sys, time, urllib.request
ROOT = pathlib.Path(__file__).resolve().parent.parent
LIMIT = 15
drop = "--drop" in sys.argv
files = [pathlib.Path(a) for a in sys.argv[1:] if not a.startswith("--")]
lines = {f: [l.rstrip("\n") for l in open(f, encoding="utf-8") if l.strip()] for f in files}
want = {(l.split("\t")[0], l.split("\t")[2].strip('"')) for ls in lines.values() for l in ls}
fsids = {b for _, b in want}
ged = {}
for g in list((ROOT / "gedcom/familysearch").glob("*.ged")) + list((ROOT / "rootsmagic").glob("*.ged")):
    if fsids <= set(ged): break
    rec = {}; ev = None
    for l in open(g, encoding="utf-8", errors="replace"):
        if l.startswith("0 "): rec = {}; ev = None
        elif l.startswith("1 "):
            ev = {"BIRT": "b", "DEAT": "d"}.get(l[2:6])
            if l.startswith("1 _FSFTID"):
                i = l.split()[-1]
                if i in fsids: ged.setdefault(i, rec)
        elif ev and l.startswith("2 DATE") and ev not in rec:
            y = re.findall(r"\b(\d{3,4})\b", l)
            if y and "B.C" not in l.upper(): rec[ev] = int(y[-1])
qs = sorted({q for q, _ in want}); wd = {}
for i in range(0, len(qs), 50):
    u = "https://www.wikidata.org/w/api.php?action=wbgetentities&props=claims&format=json&ids=" + "%7C".join(qs[i:i + 50])
    d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "genealogy-reader/1.0"}), timeout=90))
    if "entities" not in d: sys.exit("Wikidata refused: " + json.dumps(d)[:200])   # never pass an unchecked line as clean
    for q, e in d["entities"].items():
        wd[q] = {k: [int(m.group(1)) for s in e.get("claims", {}).get(p, []) if s.get("rank") != "deprecated" for m in
                     [re.match(r"([+-]\d+)-", s["mainsnak"].get("datavalue", {}).get("value", {}).get("time", ""))]
                     if m and s["mainsnak"]["datavalue"]["value"].get("precision", 0) >= 9] for k, p in (("b", "P569"), ("d", "P570"))}
    time.sleep(3)
held, dated = {}, 0
for q, f in sorted(want):
    g, w = ged.get(f, {}), wd.get(q, {}); gaps = {k: min(abs(g[k] - y) for y in w[k]) for k in "bd" if g.get(k) and w.get(k)}
    dated += bool(gaps)
    if gaps and max(gaps.values()) > LIMIT: held[(q, f)] = (g, w, gaps)
print(f"{len(want)} identifications, {dated} with a year on both sides, {len(held)} held (over {LIMIT} years apart); records not found: {len(fsids - set(ged))}")
rows = []
for f, ls in lines.items():
    keep = []
    for l in ls:
        c = l.split("\t"); k = (c[0], c[2].strip('"'))
        if k in held:
            g, w, gaps = held[k]; name = c[4].strip('"') if len(c) > 4 else ""
            rows.append([f.name, "wd:" + k[0], k[1], name, g.get("b", ""), g.get("d", ""), w["b"], w["d"]]); print("HELD", *rows[-1], sep=" | ")
        else: keep.append(l)
    if drop: f.write_text("".join(l + "\n" for l in keep), encoding="utf-8", newline="\n")
with open(ROOT / "reports/p2889-date-conflicts.tsv", "w", encoding="utf-8", newline="") as o:
    w_ = csv.writer(o, delimiter="\t", lineterminator="\n"); w_.writerow("file item familysearch name fs_birth fs_death wd_birth wd_death".split()); w_.writerows(rows)
