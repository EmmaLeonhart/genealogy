"""One tiny relationships GEDCOM per saved Geni page, from `read-saved-pages.py`'s records.

    python scripts/build-tiny-families.py PAGES.json OUT_FOLDER

* The two versions of the family on a page are joined on the Geni id (see read-saved-pages.py).
* Father and mother come from a stated sex, never from the order of "Son of X and Y". Sex is any
  word any page uses for that person ("wife", "son", "Mother of"). A parent whose sex nothing
  states takes the slot the other parent leaves free, or a NOTE when both are unknown.
* A child gets only the page's person as parent: the page does not say which spouse is the other.
* Stepfamily, half-siblings and fiance(e)s have no family record that states them truthfully, so
  they are written as a NOTE on that relative, in the page's own words. Nobody is dropped.
  A step-parent is also married to the parent of the other sex, as Geni's own exports have it.
* Every person cites the page: `1 SOUR Geni profile geni:<page id>` (Emma, 2026-12-22).
* Card dates go in a NOTE, only for people who are dead or born before 1920: they have lost
  Geni's "about"/"before", so they must not compete with the exports' real dates.
"""
import collections
import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("tiny", HERE / "build-tiny-gedcoms.py")
tiny = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tiny)

MALE = {"son", "brother", "father", "husband", "half brother", "stepfather", "stepson", "ex-husband",
        "stepbrother", "adopted son", "adoptive father", "foster father", "foster son", "fiancé", "widower",
        "biological son", "biological father"}
FEMALE = {"daughter", "sister", "mother", "wife", "half sister", "stepmother", "stepdaughter", "ex-wife",
          "stepsister", "adopted daughter", "adoptive mother", "foster mother", "foster daughter", "fiancée",
          "widow", "biological daughter", "biological mother"}
PARENT = {"father", "mother", "parent", "biological father", "biological mother"}
CHILD = {"son", "daughter", "child", "biological son", "biological daughter"}
SIBLING = {"brother", "sister", "sibling"}
SPOUSE = {"husband", "wife", "spouse", "partner", "widow", "widower"}
EX = {"ex-husband", "ex-wife", "ex-spouse", "ex-partner"}
MARRIED = {"husband", "wife", "spouse", "widow", "widower", "ex-husband", "ex-wife", "ex-spouse"}


def sex_of(word):
    word = word.split("'s ")[-1]
    return "M" if word in MALE else "F" if word in FEMALE else None


def group(word):
    """The kind of relative, from the page's person's side; None is written as a NOTE."""
    if "'s " in word:
        return None
    for prefix, kind in (("adopt", "adopt"), ("foster ", "foster")):
        if word.startswith(prefix):
            last = word.split()[-1]
            return kind + ("-parent" if last in PARENT else "-child" if last in CHILD else "?")
    return ("parent" if word in PARENT else "child" if word in CHILD else "sibling" if word in SIBLING
            else "spouse" if word in SPOUSE | EX else None)


def flip(opener):
    """A text row is about the page's person ("Son of X"); turn it round to say what X is."""
    w = opener[:-3].strip() if opener.endswith(" of") else opener
    if w.split()[0] in ("adopted", "foster") and w.split()[-1] in CHILD:
        return w, ("adoptive" if w.startswith("adopt") else "foster") + " parent"
    if w in CHILD:
        return w, "parent"
    if w in PARENT:
        return w, "child"
    if w in SIBLING:
        return w, "sibling"
    if w.startswith("half "):
        return w, "half sibling"
    if w.startswith("ex-"):
        return w, "ex-partner" if w == "ex-partner" else "ex-spouse"
    if w in SPOUSE:
        return w, "partner" if w == "partner" else "spouse"
    return w, w


def main():
    recs = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    pages = collections.defaultdict(lambda: {"names": {}, "rel": {}, "dates": {}})
    votes = collections.defaultdict(collections.Counter)
    for r in recs:
        s = r["subject"]
        if not s or not (r["rows"] or r["cards"]):
            continue
        p = pages[s]
        p["names"].setdefault(s, r["h1"])
        for opener, who in r["rows"]:
            mine, theirs = flip(opener)
            if sex_of(mine):
                votes[s][sex_of(mine)] += 1
            for i, n in who:
                p["names"].setdefault(i, n)
                p["rel"].setdefault(i, theirs)
        for i, n, word, b, d in r["cards"]:
            p["names"].setdefault(i, n)
            p["rel"][i] = word                     # the card's word is the exact one
            if sex_of(word):
                votes[i][sex_of(word)] += 1
            p["dates"][i] = (b, d)
    sex = {i: next(iter(v)) for i, v in votes.items() if len(v) == 1}
    stats = collections.Counter(clash=sum(len(v) > 1 for v in votes.values()))
    for s, p in sorted(pages.items()):
        by, notes = collections.defaultdict(list), {}
        for i, word in p["rel"].items():
            if i == s:
                continue
            g = group(word)
            by[g].append(i) if g and "?" not in g else notes.__setitem__(i, word)
        fams = []

        def couple(ids, word):
            h = [i for i in ids if sex.get(i) == "M"]
            w = [i for i in ids if sex.get(i) == "F"]
            rest = [i for i in ids if i not in sex]
            if len(rest) == 1 and len(h) + len(w) == 1:   # one parent known: the other slot is theirs
                h, w = (h or rest), (w or rest)
            for i in ids:
                if i not in h[:1] + w[:1]:
                    notes[i] = p["rel"][i] if sex.get(i) else word
                    stats["parent in a note"] += 1
            return (h or [None])[0], (w or [None])[0]

        def own(**k):
            slot = "wife" if sex.get(s) == "F" else "husb"
            return dict({"husb": None, "wife": None, slot: s}, **k)

        if by["parent"] or by["sibling"]:
            h, w = couple(by["parent"], "parent")
            fams.append({"husb": h, "wife": w, "chil": [s] + by["sibling"]})
        # A stepmother is the father's wife: that marriage is the record of it, and the child is not in it.
        for i, word in p["rel"].items():
            if word in ("stepmother", "stepfather"):
                mate = [x for x in by["parent"] if sex.get(x) == ("M" if word == "stepmother" else "F")]
                if len(mate) == 1:
                    h, w = (mate[0], i) if word == "stepmother" else (i, mate[0])
                    fams.append({"husb": h, "wife": w, "chil": []})
        for kind, flag in (("adopt", "adopted"), ("foster", "fostered")):
            if by[kind + "-parent"]:
                h, w = couple(by[kind + "-parent"], kind + " parent")
                fams.append({"husb": h, "wife": w, "chil": [s], flag: True})
            if by[kind + "-child"]:
                fams.append(own(chil=by[kind + "-child"], **{flag: True}))
        if by["child"]:
            fams.append(own(chil=by["child"]))
        for i in by["spouse"]:
            word = p["rel"][i]
            wife_is_s = sex.get(s) == "F" or (sex.get(s) is None and sex.get(i) == "M")
            f = {"husb": i, "wife": s} if wife_is_s else {"husb": s, "wife": i}
            fams.append(dict(f, chil=[], marr=word in MARRIED, div=word in ("ex-husband", "ex-wife", "ex-spouse")))
        text = tiny.render("subject geni:%s" % s, p["names"], {i: sex[i] for i in p["names"] if i in sex}, fams,
                           "one tiny GEDCOM per saved Geni page, from its text list and photo cards together")
        text = text.replace("build-tiny-gedcoms.py", "build-tiny-families.py")

        def person(m):
            i = m.group(1)
            extra = ["1 SOUR Geni profile geni:%s" % s]
            if i in notes:
                extra.append("1 NOTE %s of geni:%s, as the page says" % (notes[i], s))
                stats["relation in a note"] += 1
            b, d = p["dates"].get(i, ("", ""))
            y = re.search(r"\d{3,4}", b)
            if (b or d) and (re.search(r"\d", d) or (y and int(y.group()) < 1920)):
                b, d = (x if re.search(r"\d", x) else "?" for x in (b, d))
                if (b, d) != ("?", "?"):
                    extra.append("1 NOTE card dates: born %s, died %s" % (b, d))
                    stats["dates"] += 1
            return m.group(0) + "\n" + "\n".join(extra)

        text = re.sub(r"^1 RFN geni:(\d+)$", person, text, flags=re.M)
        (out / ("family-%s.ged" % s)).write_text(text, encoding="utf-8", newline="\n")
        stats["files"] += 1
        stats["people"] += len(p["names"])
    print(dict(stats))


if __name__ == "__main__":
    main()
