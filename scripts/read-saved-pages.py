"""Read the immediate family off saved Geni profile pages, both versions of it.

    python scripts/read-saved-pages.py OUT.json FOLDER [FOLDER ...]

A saved profile page shows the family twice, and each version leaves something out:

    text list     every relative the page links; "Son of X and Y" never says which is the father
    photo cards   one relation word a person ("father"), birth and death dates; stops at 12 people

So both are read and joined on the Geni id. One JSON record a page: the subject (the id every
family link carries as `through=`), its name, the text rows and the cards. Nothing is decided here;
`build-tiny-families.py` turns the records into GEDCOMs. The pages themselves are never committed
(Emma, 2026-12-22): they are restored from history to a scratch folder and read there.
"""
import collections
import html
import json
import pathlib
import re
import sys
from concurrent.futures import ProcessPoolExecutor

LINK = re.compile(r'<a\b[^>]*?data-profile-id="(\d+)"[^>]*>(.*?)</a>', re.S)
CARD = re.compile(r'<li class="unit[^"]*media[^"]*".*?</li>', re.S)
ROW = re.compile(r"<tr[^>]*>\s*<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", re.S)


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def read(path):
    s = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    rec = {"file": pathlib.Path(path).as_posix(), "rows": [], "cards": [], "shown": None}
    a = s.find("photo_view_only line")
    if a < 0:
        a = s.find("text_view_only")
    t = s.find("<table", a) if a >= 0 else -1
    cards = s[a:t if t > 0 else a + 200000] if a >= 0 else ""
    for li in CARD.findall(cards):
        m = LINK.search(li)
        q = re.search(r'<div class="quiet">(.*?)</div>', li, re.S)
        if m and q:
            d = {k: clean(v) for k, v in re.findall(r'itemprop="(birthDate|deathDate)"[^>]*>(.*?)</span>', li, re.S)}
            full = re.search(r'itemprop="name"[^>]*>(.*?)</span>', li, re.S)   # the shown name is cut short
            rec["cards"].append([m.group(1), clean(full.group(1)) if full else clean(m.group(2)), clean(q.group(1)).lower(),
                                 d.get("birthDate", ""), d.get("deathDate", "")])
    if t > 0:
        for th, td in ROW.findall(s[t:s.find("</table>", t)]):
            who = [[i, clean(n)] for i, n in LINK.findall(td)]
            if who:
                rec["rows"].append([clean(th).lower(), who])
    fam = s[a:s.find("</table>", t)] if t > 0 else cards
    through = collections.Counter(re.findall(r"through=(\d+)", fam))
    stem = re.match(r"\d{5,}", pathlib.Path(path).name)
    rec["subject"] = through.most_common(1)[0][0] if through else (stem.group(0) if stem else None)
    m = re.search(r"Showing\s+(?:\d+\s+of\s+)?(\d+)\s+people", s)
    rec["shown"] = int(m.group(1)) if m else None
    h = re.search(r"<h1[^>]*>(.*?)</h1>", s, re.S)
    ti = re.search(r"<title>(.*?)</title>", s, re.S)
    rec["h1"], rec["title"] = clean(h.group(1)) if h else "", clean(ti.group(1)) if ti else ""
    return rec


def main():
    out, folders = sys.argv[1], sys.argv[2:]
    files = sorted(str(p) for d in folders for p in pathlib.Path(d).rglob("*")
                   if p.suffix.lower() in (".html", ".htm") and not any(x.endswith("_files") for x in p.parts))
    with ProcessPoolExecutor(6) as ex:
        recs = list(ex.map(read, files, chunksize=20))
    pathlib.Path(out).write_text(json.dumps(recs, ensure_ascii=False), encoding="utf-8")
    fam = [r for r in recs if r["rows"] or r["cards"]]
    print("pages %d, with a family %d, no subject %d" % (len(recs), len(fam), sum(not r["subject"] for r in recs)))


if __name__ == "__main__":
    main()
