"""The patronymic name items the algorithm needs, and the `P144` derivations that gate it.

    python scripts/build-patronymic-items.py

**The design of 2026-08-31**, dictated after the string-comparison version was built and found
wanting: a patronymic resolves by **item identity**, not by comparing strings per person.

    the patronymic resolves to a patronymic NAME ITEM
    that item records the given names it derives from   (its own P144 based on, MULTI-VALUED)
    the parent carries a given name OBJECT              (P735 -> an item)
    parent's P735 item among the P144 values?           -> emit P5056, P144 -> that parent

*"structurally this is a thing to be done but it requires well developed patronymic objects we
currently lack."* This builds the plan for those objects. It writes no QuickStatements: the
deliverable is the data, per `CLAUDE.md` § *"Analyse this" means build a CSV*, and an edit batch
nobody asked for is its own rule.

## The one string comparison, and where it lives

The constraint: it uses a string comparison exactly once. Here it is -- establishing which given
name a patronymic derives from -- and the comparison is made **against the fathers our tree
already names**, never by searching the store. Searching returns 553 candidates for `Olsdatter`
including `oala` and `oilbhe`; the father is one fixed person, which is the same boundary the
positional walk's name step runs on. After this file exists, no bearer is ever string-compared again.

## What each item carries

Measured live over all 631 patronymic items that exist, so the shape is copied not invented:
`P31` 100%, `P282` *writing system* 92%, `P1705` *native label* 81%, `P407` 59%, `P144` 19%,
`P5278` *surname for other gender* 15%.

  * `P31` *instance of* -> `Q110874` *patronymic*
  * `P1705` *native label* -- the token as written
  * `P144` *based on* -- every given-name item the fathers actually carry. **Multi-valued, by
    ruling:** 1,892 of 7,352 tokens are attested by more than one given name, and keeping only
    the commonest would make the 1,364 `Olsdatter`s whose father was `Ola` fail the identity test
    and receive no `P5056` at all.
  * `P5278` *surname for other gender* -- `Olsson` <-> `Olsdotter`, same stem, gendered suffix.

**`P407` *language of work or name* is emitted from the SUFFIX**, ruled 2026-09-01 when
shown the choice between omitting it and this. 59% of the existing items carry it.

The rule is the suffix and only the suffix -- `-sson`/`-sdotter` is `Q9027` *Swedish*,
`-sen`/`-datter` is `Q9043` *Norwegian*, `-son`/`-dotter` unsuffixed is left alone. **This is a
claim about the FORM, not about the person**: it says the token is a Swedish-shaped patronymic,
not that its bearer was Swedish, and it never reads the export, the region or a place name --
that would be the geography inference `CLAUDE.md` forbids. A token whose suffix matches neither
gets no `P407`, which is the honest answer rather than a default.

Writes `reports/patronymic-items-to-create.tsv`.
"""

import collections
import csv
import io
import gzip
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import namemodel as nm                                              # noqa: E402

LABELS = ROOT / "reports" / "derived-labels.csv"
FAMILY = ROOT / "reports" / "derived-family.csv"
NAME_ITEMS = ROOT / "out" / "wikidata" / "name-items-in-store.tsv.gz"
OUT = ROOT / "reports" / "patronymic-items-to-create.tsv"

csv.field_size_limit(1 << 30)

#: The gendered suffix pairs, for `P5278` *surname for other gender*. Norwegian/Danish first,
#: then Swedish. `-sen` and `-son` are both male; the female forms differ by country, so a stem
#: can pair with more than one and every pairing found is emitted.
GENDER_PAIRS = (("sen", "datter"), ("sen", "sdatter"), ("son", "datter"),
                ("son", "dotter"), ("sson", "sdotter"), ("son", "sdotter"))


def name_items():
    """`({given label -> qids}, {patronymic label -> qid})` from the store index."""
    given, pat = collections.defaultdict(set), {}
    with gzip.open(NAME_ITEMS, "rt", encoding="utf-8") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            r = dict(zip(head, line.rstrip("\n").split("\t")))
            kinds = (r.get("kind") or "").split("|")
            for lab in (r.get("labels") or "").split("|"):
                if not lab:
                    continue
                if "given" in kinds:
                    given[lab.casefold()].add(r["qid"])
                if "patronymic" in kinds:
                    pat.setdefault(lab.casefold(), r["qid"])
    return given, pat


#: `Q11879590` *female given name*, `Q8229` *Latin script*.
FEMALE_GIVEN = "Q11879590"
LATIN = "Q8229"
KINDS_CACHE = ROOT / "out" / "wikidata" / "cache" / "given-name-kinds.json"


def given_kinds(qids):
    """`{qid: (P31 class, P282 writing system)}`, fetched ONLY for the plural labels.

    **Scope this or it crawls the whole index.** The first version was handed every qid in
    `given` -- 225,457 items, thousands of requests -- when the question only concerns the 207
    labels that are actually plural. It was killed as a non-issue, and rightly, twice over:
    the fetch was unbounded, and the ambiguity is
    not one. A father is a man and these tokens are Latin, so the male Latin item is the answer.
    """
    import json
    from genimerge.wikidata import _http_fetch, require_agent
    cache = {_k.removeprefix("wd:"): [_v.removeprefix("wd:") for _v in _vs] for _k, _vs in (json.loads(KINDS_CACHE.read_text(encoding="utf-8"))).items()} if KINDS_CACHE.exists() else {}  # stored wd:Qn (2026-11-29)
    todo = sorted(q for q in qids if q not in cache)
    if todo:
        # **A blocked network leaves the label AMBIGUOUS; it never guesses and never dies.**
        # An unresolved plural label already has a safe answer here -- the caller drops it
        # rather than picking, which is `CLAUDE.md` § *One name item per USAGE*. Killing the
        # whole run instead meant the table could not be rebuilt at all anywhere the API is
        # unreachable, and the table is what the daily `P144` backfill reads.
        try:
            ua = {"User-Agent": require_agent()}
        except Exception as exc:                                       # noqa: BLE001
            print(f"no User-Agent ({exc}); {len(todo):,} plural labels stay ambiguous",
                  file=sys.stderr)
            todo = []
        for k in range(0, len(todo), 50):
            url = ("https://www.wikidata.org/w/api.php?action=wbgetentities&format=json"
                   "&props=claims&ids=" + "|".join(todo[k:k + 50]))
            try:
                fetched = json.loads(_http_fetch(url, headers=ua)).get("entities", {})
            except Exception as exc:                                   # noqa: BLE001
                print(f"chunk at {k} unreachable ({exc}); those labels stay ambiguous",
                      file=sys.stderr)
                continue
            for q, v in fetched.items():
                cl = v.get("claims", {}) or {}
                got = []
                for prop in ("P31", "P282"):
                    val = ""
                    for st in cl.get(prop, []):
                        dv = st["mainsnak"].get("datavalue", {}).get("value", {})
                        if isinstance(dv, dict) and dv.get("id"):
                            val = dv["id"]
                            break
                    got.append(val)
                cache[q] = got
            for q in todo[k:k + 50]:
                cache.setdefault(q, ["", ""])
        KINDS_CACHE.parent.mkdir(parents=True, exist_ok=True)
        KINDS_CACHE.write_text(json.dumps({("wd:" + _k if _k[:1] == "Q" else _k): [("wd:" + _v if str(_v)[:1] == "Q" else _v) for _v in _vs] for _k, _vs in cache.items()}), encoding="utf-8")  # stored wd:Qn (2026-11-29)
    return {q: tuple(v) for q, v in cache.items()}


#: `P407` *language of work or name* by SUFFIX. Ruled 2026-09-01: add it by suffix convention,
#: over omitting it entirely.
#:
#: `Q9027` *Swedish*, `Q9043` *Norwegian*. Danish `Q9035` is deliberately not used: `-sen` and
#: `-datter` are shared by Danish and Norwegian and nothing in the token separates them, so the
#: corpus's own centre of gravity decides and that is Norwegian. Longest suffix first, because
#: `-sson` and `-son` would otherwise both match.
LANGUAGE_BY_SUFFIX = [
    ("sdotter", "Q9027"), ("ssdotter", "Q9027"), ("sson", "Q9027"),
    ("sdatter", "Q9043"), ("ssen", "Q9043"), ("sen", "Q9043"),
]


def language_of(token):
    """`Q9027`/`Q9043` from the token's suffix, or `''` when it matches neither."""
    t = (token or "").casefold()
    for suffix, qid in sorted(LANGUAGE_BY_SUFFIX, key=lambda x: -len(x[0])):
        if t.endswith(suffix):
            return qid
    return ""


def main():
    label, father, mother = {}, {}, {}
    with io.open(LABELS, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            label[r["geni_id"]] = r.get("label_en") or r.get("label_mul") or ""
    with io.open(FAMILY, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            f = (r.get("father") or "").strip()
            if f:
                father[r["geni_id"]] = f
            m = (r.get("mother") or "").strip()
            if m:
                mother[r["geni_id"]] = m

    # ---- the ONE string comparison: which given names attest each patronymic ------------
    #
    # Against the father this tree already names, never against the store. The father is one
    # fixed person, so this confirms a position the structure chose rather than searching.
    sources = collections.defaultdict(collections.Counter)
    # **What the OLD rule accepted and this one does not.** Items we created before 2026-09-07
    # carry `P144` values sourced from the father's surname slot, and two were found live.
    # A removal must name a value we can positively identify as ours and withdrawn --
    # never merely "not in today's plan", which would take anything added by hand. Running
    # the unscoped walk beside the scoped one is what makes that identification exact, and it
    # maintains itself: the day a source stops being withdrawn the removal stops being emitted.
    withdrawn_names = collections.defaultdict(set)
    bearers = collections.Counter()
    for g, lab in label.items():
        dad = label.get(father.get(g, ""), "")
        if not dad:
            continue
        # The father's GIVEN name, which for a label is its first token -- `Olaus Petri
        # Niurenius` gives `Olaus`. The Latin genitive test confirms against that alone; see
        # `namemodel.latin_patronymic`.
        dad_given = dad.split()[0]
        for tok in lab.split():
            # **The Latin genitive is a patronymic form too**, and it needs its own branch:
            # `PATRONYMIC_PARTS` cannot split `Olai`, so the suffix machinery below would
            # drop it. Ruled 2026-09-05: `Olofsson` and `Olai` are one patronymic in two
            # languages. The source is the father's own given name, exactly as above.
            if not nm.PATRONYMIC.match(tok):
                src = nm.latin_patronymic_source(tok, dad_given)
                # **The bare Slavic `-ić` takes the same branch and for the same reason.**
                # `PATRONYMIC` cannot match it -- the form collides with `Eric`, `Henric`,
                # `Fredric` -- so the FATHER decides instead, exactly as he does for `Olai`.
                # 160 real ones the form alone was discarding: `Radoslavić` 23, `Nemanjić` 8,
                # `Ostojić` 6. Ruled 2026-09-15: *"we have to be doing modeling based upon the
                # family tree to figure out what is and is not a patronymic."*
                if not src:
                    src = nm.patronymic_by_father(tok, dad_given)
                if src:
                    bearers[tok.casefold()] += 1
                    sources[tok.casefold()][src] += 1
                continue
            if nm.patronymic_or_surname(tok, dad) != "patronymic":
                continue
            m = nm.PATRONYMIC_PARTS.match(tok)
            if not m:
                continue
            stem = m.group(1).casefold().rstrip("s")
            bearers[tok.casefold()] += 1
            # **Only the father's GIVEN names may attest**, ruled 2026-09-07 on `Junna`.
            # `namemodel.given_name_run` is the one place; reading every word of the label let a
            # farm name three positions along source a patronymic 4,512 people bear.
            words = dad.split()
            for scope, sink in ((nm.given_name_run(words), sources),
                                (words, withdrawn_names)):
                for w in scope:
                    if nm.PATRONYMIC.match(w):
                        continue
                    if nm._same_name(stem, w.casefold().rstrip("s")):
                        if sink is sources:
                            sink[tok.casefold()][w] += 1
                        else:
                            sink[tok.casefold()].add(w)
                        break

    # ---- the MOTHER walk: a token no father attests is a MATRONYMIC ---------------------
    #
    # **Ruled 2026-09-07: reclassify as matronymic**, with `Q1076664` *matronymic* supplied by
    # hand. The population that was shown -- `P144` values whose given-name item is
    # `Q11879590` *female given name* -- was the wrong one: `adriansdatter <- Adrian`,
    # `jonesdatter <- Jone`, `brynildsen <- Brynild` are male Norwegian and Old Norse names with
    # a wrong or unisex `P31` on Wikidata, and a source in the father walk IS the father's name
    # however Wikidata classes it.
    #
    # A matronymic derives from the MOTHER, and nothing walked the mother. `Mariasson` is the son of
    # *Maria*; the mother is the only parent who attests it.
    #
    # **Attested by a mother AND by no father.** A token both parents attest is an ordinary
    # patronymic that a mother happens to share a stem with -- `Jonsdotter` with a mother `Jona`
    # -- and the father is the derivation. Requiring the father side to be empty is what keeps
    # this to the 110 tokens where the mother is the only possible source.
    #
    # `patronymic_or_surname` asks whether the FATHER carries the same token, so it is a father
    # test by construction and is not applied here; the token's shape and the mother's given name are the
    # whole evidence. The Latin genitive stays on the father, which `name modelling.txt` models
    # as his.
    matro = collections.defaultdict(collections.Counter)
    for g, lab in label.items():
        mum = label.get(mother.get(g, ""), "")
        if not mum:
            continue
        for tok in lab.split():
            if not nm.PATRONYMIC.match(tok):
                continue
            m = nm.PATRONYMIC_PARTS.match(tok)
            if not m:
                continue
            stem = m.group(1).casefold().rstrip("s")
            key = tok.casefold()
            if key in sources:
                continue
            for w in nm.given_name_run(mum.split()):
                if nm.PATRONYMIC.match(w):
                    continue
                if nm._same_name(stem, w.casefold().rstrip("s")):
                    matro[key][w] += 1
                    break
    for tok, srcs in matro.items():
        sources[tok] = srcs
        # **Never overwrite a bearer count the father walk already made.** It counts everyone
        # carrying the token, matched or not, and a matronymic's bearers may well have fathers
        # -- the fathers simply do not attest the name. Overwriting understates the token and
        # then mis-ranks it and mis-picks its `P5278` partner.
        if not bearers[tok]:
            bearers[tok] = sum(srcs.values())
    print(f"{len(matro):,} matronymic tokens -- attested by a mother and by no father",
          file=sys.stderr)

    given, pat_items = name_items()
    plural = {q for tok, srcs in sources.items() for n in srcs
              for q in given.get(n.casefold(), ()) if len(given.get(n.casefold(), ())) > 1}
    kinds_of = given_kinds(plural)
    print("%s items behind a plural given-name label" % format(len(plural), ","), file=sys.stderr)
    sys.stderr.write(f"{len(sources):,} attested patronymic tokens; "
                     f"{len(given):,} given-name labels with an item\n")

    rows = []
    for tok, srcs in sorted(sources.items()):
        # `P144` targets. An exact label lookup -- case folds and NOTHING else, per the
        # diacritic rule: `Maria`/`María`/`Mária` are three names with three items.
        targets, ambiguous, unknown = [], [], []
        for name in sorted(srcs, key=lambda n: -srcs[n]):
            qids = given.get(name.casefold())
            if not qids:
                unknown.append(name)
                continue
            if len(qids) > 1:
                # **It was never really ambiguous.** The pairs are separated by SEX and by
                # SCRIPT, both of which we hold: `Carl` is male Q2529610 against female
                # Q140305809, `Johan` is Latin Q10989273 against Korean Q16256879 in Hangul,
                # `Olof` is male Swedish against female Icelandic. A father is a man and these
                # tokens are Latin. `CLAUDE.md` says the same of `Maria`: settled by the
                # person's sex, not by the string.
                kept = {q for q in qids
                        if kinds_of.get(q, ("", ""))[0] != FEMALE_GIVEN
                        and kinds_of.get(q, ("", ""))[1] in ("", LATIN)}
                if len(kept) == 1:
                    qids = kept
            if len(qids) == 1:
                targets.append((name, next(iter(qids))))
            else:
                ambiguous.append("%s(%d)" % (name, len(qids)))

        # **One QID at most once.** Two spellings of a name -- `Sjur` and `SJUR`, `Zachris` and
        # `zachris` -- fold to one label and so to one item, and the pair columns are positional,
        # so the de-duplication has to keep name and target in lockstep. 63 rows carried a
        # repeat. `build-garborg-name-items` already dropped them on read, so nothing wrong
        # shipped; this is the file that gets read being right as well.
        seen, unique = set(), []
        for name, qid in targets:
            if qid not in seen:
                seen.add(qid)
                unique.append((name, qid))
        targets = unique

        # `P5278` surname for other gender: same stem, the opposite gendered suffix.
        # **Pair off the STEM, not by swapping suffixes on the whole token.** Swapping produced
        # `olsdatter` -> `olssen` and `olsen` -> `oldatter`, neither of which is a word: the
        # genitive `s` belongs to the stem and the naive strip either doubled it or ate it.
        # `PATRONYMIC_PARTS` already splits the two, so build both gendered forms from the stem
        # and keep whichever the corpus actually attests.
        m = nm.PATRONYMIC_PARTS.match(tok)
        stem_raw = m.group(1) if m else ""
        pair = ""
        if stem_raw:
            # `PATRONYMIC_PARTS` splits the genitive `s` onto the stem for `olsdatter` and off
            # it for `olsen`, so the stem is not the same string in the two directions. Build
            # both spellings and let the corpus decide -- `olsen` -> `oldatter` is nobody's word,
            # `olsdatter` is.
            bases = {stem_raw, stem_raw + "s", stem_raw.rstrip("s")}
            male = {b + suf for b in bases for suf in ("en", "on", "son", "sen")}
            female = {b + suf for b in bases for suf in ("datter", "dotter", "dtr")}
            here = female if any(tok.endswith(x) for x in ("datter", "dotter")) else male
            other = (male if here is female else female)
            # **Most-borne wins, not alphabetical.** Sorting by string picked `oldatter` over
            # `olsdatter` for `olsen`, because a handful of people really are recorded that way
            # and `o-l-d` sorts before `o-l-s`. The pair should be the form the corpus actually
            # uses.
            cands = [c for c in other if c != tok and (c in pat_items or c in sources)]
            if cands:
                pair = max(cands, key=lambda c: (bearers.get(c, 0), c in pat_items))

        # The values the unscoped walk would have produced and this one does not -- the
        # removals, resolved through the same lookup so a name that never had an item cannot
        # become a `-Q…` line.
        withdrawn = []
        for name in sorted(withdrawn_names.get(tok, set()) - set(srcs)):
            qids = given.get(name.casefold())
            if qids and len(qids) == 1:
                q = next(iter(qids))
                if q not in {t for _, t in targets} and q not in withdrawn:
                    withdrawn.append(q)

        rows.append({
            "token": tok,
            "usage": "matronymic" if tok in matro else "patronymic",
            "bearers": bearers[tok],
            "existing_item": pat_items.get(tok, ""),
            "action": "link" if tok in pat_items else "create",
            "native_label": tok,
            "p144_targets": " ".join(q for _, q in targets),
            "p144_names": " ".join(n for n, _ in targets),
            "p144_ambiguous": " ".join(ambiguous),
            "p144_unknown": " ".join(unknown),
            "p144_withdrawn": " ".join(withdrawn),
            "p5278_pair": pair,
            "stem": stem_raw,
            # `P407` by suffix, ruled 2026-09-01. A claim about the token's FORM, never
            # about where its bearer lived.
            "p407": language_of(tok),
        })

    with io.open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, delimiter="\t", fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        # wd:Qn in the item columns, item by item: every stored Q carries its namespace (2026-11-29)
        tok = __import__("re").compile(r"(?<![\w:])(Q\d+)(?!\w)")
        w.writerows({k: (tok.sub(r"wd:\g<1>", str(v)) if k in ("existing_item", "p144_targets", "p144_withdrawn", "p407") and v else v)
                     for k, v in r.items()} for r in rows)

    have144 = sum(1 for r in rows if r["p144_targets"])
    amb = sum(1 for r in rows if not r["p144_targets"] and r["p144_ambiguous"])
    unk = sum(1 for r in rows if not r["p144_targets"] and not r["p144_ambiguous"])
    pairs = sum(1 for r in rows if r["p5278_pair"])
    wd = sum(len(r["p144_withdrawn"].split()) for r in rows)
    langs = collections.Counter(r["p407"] for r in rows if r["p407"])
    create = sum(1 for r in rows if r["action"] == "create")
    print(f"{len(rows):,} tokens attested by a parent in our tree "
          f"({len(rows) - len(matro):,} by a father, {len(matro):,} by a mother alone)")
    print(f"  {create:,} need an item created; {len(rows)-create:,} already have one")
    print(f"  {have144:,} have at least one unambiguous P144 target")
    print(f"  {amb:,} blocked ONLY by an ambiguous given name (several items share the label)")
    print(f"  {unk:,} have no given-name item for any attesting father")
    print(f"  {pairs:,} have a P5278 surname-for-other-gender partner")
    print(f"  {sum(1 for r in rows if r['usage'] == 'matronymic'):,} are MATRONYMIC "
          f"(Q1076664) -- attested by a mother and by no father")
    print(f"  {wd:,} P144 value(s) withdrawn by the given-name scoping, on "
          f"{sum(1 for r in rows if r['p144_withdrawn']):,} token(s)")
    print(f"  {sum(langs.values()):,} carry a P407 language from their suffix "
          f"({langs.get(chr(81)+chr(57)+chr(48)+chr(50)+chr(55), 0):,} Swedish, "
          f"{langs.get('Q9043', 0):,} Norwegian)")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
