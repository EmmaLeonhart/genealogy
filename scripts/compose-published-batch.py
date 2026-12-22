# The one batch genealogy.order.life publishes (Emma, 2026-11-26: "there should be only one batch at all that's ever
# published"; 2026-11-28: Cometan brought into the pipeline as its one entry point, "the pipeline's otherwise
# identical"). Run by pipeline.yml after split-daily-batch.py --order:
#   reports/wikidata-corrections.txt (on top) + reports/wikidata-garborg-day-manual.txt (the day batch a person runs,
#   its FamilySearch people included by --order)  ->  reports/wikidata-published-batch.txt
# Every line is checked against Wikidata as it is now and dropped if already done (scripts/still_to_do.py; Emma,
# 2026-11-28: "any done tasks removed"); a correction found done leaves the corrections file for good.
#   PYTHONPATH= python scripts/compose-published-batch.py
import re
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "reports" / "wikidata-corrections.txt"
DAY = ROOT / "reports" / "wikidata-garborg-day-manual.txt"
OUT = ROOT / "reports" / "wikidata-published-batch.txt"

_std = runpy.run_path(str(ROOT / "scripts" / "still_to_do.py"))
still_to_do, bare, wd = _std["still_to_do"], _std["bare"], _std["wd"]


def read(p):
    return [bare(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith("#")] \
        if p.exists() else []


fix, fix_done = still_to_do(read(FIX))
FIX.write_text("".join(wd(l) + "\n" for l in fix), encoding="utf-8", newline="\n")

# ⛔ THE LABEL REPAIRS ARE GENERATED, NOT PASTED (Emma, 2026-12-19): "I want it to be a thing where the pipeline both
# produces specific fixes on these items to fix all their issues, and the pipeline generally fixes these issues as a
# rule, and you kind of didn't really do that." Before this, label defects were corrected by appending lines to
# wikidata-corrections.txt by hand, which repairs the instances somebody happened to look at and leaves the rest.
# scripts/build-label-repairs.py is the rule: it reads the live snapshot and emits a repair for every instance of
# every class it knows (empty mul, non-Latin mul, shouting mul, relational mul, transliterated NN in ja/zh/ko).
# It runs in pipeline.yml just before this step. The repairs sit with the corrections, above the day batch, and
# still_to_do drops any that Wikidata already holds.
# ⛔ AND THEY DO NOT GO IN THE BATCH. Emma, 2026-12-21: "We do not do mass label edits anymore."
# The 2026-12-19 note above is why this was built; her decision two days later is why it is gone.
# reports/wikidata-label-repairs.txt is no longer read, and pipeline.yml no longer writes it.
repairs = []

# ⛔ THE COMETAN ID FILES ARE READ, NOT JUST WRITTEN (Emma, 2026-12-19): "make sure that you've built stuff to
# actually integrate all these like new IDs into the pipeline, because I'm not sure." She was right: two files were
# produced by a session, committed, and read by nothing -- the FamilySearch ids joined for Cometan's relatives
# (reports/cometan-wikidata-familysearch.csv) and the statements that exist on one item but not its partner
# (reports/one-way-relations-cometan-creations-2026-12-18.tsv). scripts/build-cometan-id-statements.py turns them
# into lines and runs in pipeline.yml beside the label repairs; a reciprocal that would need the subject's sex to
# pick P22 or P25 is held there rather than guessed.
COMETAN = ROOT / "reports" / "wikidata-cometan-id-statements.txt"
cometan, cometan_done = still_to_do(read(COMETAN))
print(f"cometan id statements: {len(cometan)} lines ({cometan_done} already done)")
fix = fix + cometan

day, day_done = still_to_do(read(DAY))


def no_names(lines):
    """⛔ NO NAME ITEMS AND NO NAME LINKS (Emma, 2026-12-04): "I don't believe we should be creating any new names or
    surnames"; "don't link the names, because linking names gets attention I don't want." Drops every CREATE block
    that is not a person (P31 Q5): the family-name and given-name items. Drops every P734 (family name) and P735
    (given name) statement. The comments above a dropped CREATE go with it."""
    blocks, cur = [], []
    for l in lines:
        if l == "CREATE":
            blocks.append(cur)
            cur = [l]
        else:
            cur.append(l)
    blocks.append(cur)
    out, dropped = [], 0
    for b in blocks:
        if b and b[0] == "CREATE" and not any(l.split("\t")[1:3] == ["P31", "Q5"] for l in b if l.startswith("LAST\t")):
            dropped += 1
            # Only the name item's OWN lines go: the CREATE and every line naming LAST. Edits on existing items that
            # follow it in the file stay (2026-12-10: with no "other individuals" the order pass put all 122 of a
            # day's existing-item edits after the last name item, and dropping the whole block lost every one).
            b = [l for l in b if l != "CREATE" and not l.startswith("LAST\t") and l.split("\t")[2:3] != ["LAST"]]
        out.extend(l for l in b if l.split("\t")[1:2] not in (["P734"], ["P735"]))
    return out, dropped


day, n_names = no_names(day)
print(f"name items dropped: {n_names}")

# ⛔ THE CHAIN (2026-12-04, the Cometan run brought into the pipeline): reports/cometan/chain-ring.txt, written by the
# pipeline's chain step (scripts/cometan/chain_quickstatements.py), already checked against Wikidata there. It goes
# after the corrections and before the day batch; a chain creation whose FamilySearch or Geni id the day batch already
# creates is left out, so nobody is created twice.
CHAIN = ROOT / "reports" / "cometan" / "chain-ring.txt"


def ids_of(block):
    return {l.split("\t")[2] for l in block if l.startswith(("LAST\tP2889\t", "LAST\tP2600\t"))}


def blocks_of(lines):
    pre, bs = [], []
    for l in lines:
        if l == "CREATE":
            bs.append([l])
        elif bs:
            bs[-1].append(l)
        else:
            pre.append(l)
    return pre, bs


chain = read(CHAIN)
chain, _ = no_names(chain)
_, day_blocks = blocks_of(day)
day_ids = set().union(*(ids_of(b) for b in day_blocks)) if day_blocks else set()
pre, chain_blocks = blocks_of(chain)
kept = [b for b in chain_blocks if not (ids_of(b) & day_ids)]
chain = pre + [l for b in kept for l in b]
print(f"chain: {len(chain)} lines, {len(kept)} creations ({len(chain_blocks) - len(kept)} already in the day batch)")
day = chain + day

# ⛔ THE GOTHIC LABEL DRIP GOES INTO THIS BATCH (Emma, 2026-12-05, via pc-manager: "drip feed 10 edits from the labels
# file every daily pipeline run"): reports/wikidata-gothic-labels.txt, written by build-gothic-labels-drip.py just before
# this step: her own item's lines, then the next ten lines of the Gothic source batch as written. Appended last.
LABELS = ROOT / "reports" / "wikidata-gothic-labels.txt"
labels = read(LABELS)
labels, labels_done = still_to_do(labels)
print(f"gothic labels: {len(labels)} lines ({labels_done} already done)")
day = day + labels


def familysearch_required(lines):
    """⛔ NO PERSON IS CREATED WITHOUT A FAMILYSEARCH ID (Emma, 2026-12-06): "A FamilySearch ID is necessary for every
    single creation. Everything needs a FamilySearch ID"; a Geni id, a Knowledge Graph id or a GEDCOM line alone is not
    enough. A person's CREATE block (P31 Q5) with no `LAST P2889` line is dropped: the CREATE and every line naming
    LAST (its labels, statements and its back-link `Qn Pn LAST`). Lines in the block that name no LAST, edits on
    existing items that follow it, are kept."""
    out, dropped, cur = [], 0, None
    familysearch_required.wanted = []   # the dropped blocks' LAST lines, for reports/familysearch-wanted.tsv
    def flush(b):
        nonlocal dropped
        if b is None:
            return
        last = [l for l in b if l == "CREATE" or l.startswith("LAST\t") or l.split("\t")[2:3] == ["LAST"]]
        person =any(l.split("\t")[1:3] == ["P31", "Q5"] for l in last)
        if person and not any(l.startswith("LAST\tP2889\t") for l in last):
            dropped += 1
            familysearch_required.wanted.append(last)
            out.extend(l for l in b if l not in last)
        else:
            out.extend(b)
    for l in lines:
        if l == "CREATE":
            flush(cur)
            cur = [l]
        elif cur is None:
            out.append(l)
        else:
            cur.append(l)
    flush(cur)
    return out, dropped


day, n_no_fs = familysearch_required(day)
print(f"creations dropped for want of a FamilySearch id: {n_no_fs}")

# ⛔ AND THOSE PEOPLE ARE SOUGHT, NOT FORGOTTEN (Emma, 2026-12-07): "everything needs to have a family search ID, or
# else it doesn't actually get imported. However, things that we do not have on family search, but only have by
# [Geni], are going to be things that ... I want us to basically actively try to seek out"; the pipeline "gives all
# the people in the ring that do not have known family search IDs". reports/familysearch-wanted.tsv lists, every run,
# each person a batch would have created but for a FamilySearch id (the day batch's ring and the Cometan chain's
# creations alike) and each person a Cometan chain waits at for want of one (reports/cometan/chains.tsv). Private
# (NN) people are not sought: they are never created at all.
WANTED = ROOT / "reports" / "familysearch-wanted.tsv"


def wanted_rows(blocks, chain_plan):
    rows = {}
    for last in blocks:
        f = {l.split("\t")[1]: l.split("\t")[2] for l in last if l.startswith("LAST\t") and len(l.split("\t")) > 2}
        name = (f.get("Lmul") or f.get("Len") or "").strip('"')
        if name == "NN" or name.startswith("NN ") or "private" in name.lower():
            continue
        geni = f.get("P2600", "").strip('"')
        link = next((f"{p} {f[p]}" for p in ("P22", "P25", "P40", "P26", "P3373") if p in f), "")
        rows[geni or name] = ("creation ring", name, geni, f.get("Den", "").strip('"'), link)
    if chain_plan.exists():
        import csv
        for r in csv.DictReader(chain_plan.open(encoding="utf-8"), delimiter="\t"):
            if r.get("status", "").startswith("no FamilySearch") and not r.get("familysearch"):
                rows.setdefault(r.get("geni") or r.get("name"),
                                ("Cometan chain", r.get("name", ""), r.get("geni", ""),
                                 f"{r.get('born', '')}-{r.get('died', '')}",
                                 f"{r.get('relation_to_previous', '')} on the chain to {r.get('relative', '')}"))
    return sorted(rows.values())


_w = wanted_rows(familysearch_required.wanted, ROOT / "reports" / "cometan" / "chains.tsv")
WANTED.write_text("ring\tname\tgeni_id\tdescription\tlinks_to\n" + "".join("\t".join(r) + "\n" for r in _w),
                  encoding="utf-8", newline="\n")
print(f"{WANTED.name}: {len(_w)} people to find on FamilySearch")

NN_LABEL = re.compile(r'^LAST\tL(?:mul|en)\t"(?:NN|NN .*|.*<private>.*|Private.*)"$')


def no_private(lines):
    """⛔ NO PRIVATE PERSON IS CREATED (Emma, 2026-12-07, of Q142402004 and Q142401585, created `NN` from private Geni
    profiles: "block private individuals from being created. Is so annoying facing that"). A person CREATE block whose
    mul or en label is `NN`, `NN Surname`, `<private>` or `Private` is dropped with every line naming LAST; other lines
    in the block are kept."""
    out, dropped, cur = [], 0, None
    def flush(b):
        nonlocal dropped
        if b is None:
            return
        last = [l for l in b if l == "CREATE" or l.startswith("LAST\t") or l.split("\t")[2:3] == ["LAST"]]
        if any(NN_LABEL.match(l) for l in last):
            dropped += 1
            out.extend(l for l in b if l not in last)
        else:
            out.extend(b)
    for l in lines:
        if l == "CREATE":
            flush(cur)
            cur = [l]
        elif cur is None:
            out.append(l)
        else:
            cur.append(l)
    flush(cur)
    return out, dropped


day, n_private = no_private(day)
print(f"private (NN) creations dropped: {n_private}")

REL_LABEL = re.compile(r'^(Q\d+)\tL(en|ja|zh|ko)\t"(.*)"$')
REL_PHRASE = re.compile(r"^(daughter|son|wife|husband|mother|father|child|sister|brother|spouse) of |の(娘|息子|妻|夫|母|父|子)$|"
                        r"之(女|子|妻|夫|母|父)$|의 (딸|아들|아내|남편|어머니|아버지|자녀)$")


def no_relational_over_names(lines, fetch):
    """⛔ A RELATIONSHIP LABEL NEVER GOES ONTO A NAMED PERSON (Emma, 2026-12-07, of Q142393120: named Josephine Mary
    Blackledge by hand at 19:58 UTC, then relabelled "daughter of Joseph Vincent Blackledge" by a batch built at 14:43
    UTC, before her fix). Every relationship-phrase label line is checked against the item as it is now: when its mul
    label is no longer `NN`-shaped, the line is dropped."""
    qs = {m.group(1) for l in lines if (m := REL_LABEL.match(l)) and REL_PHRASE.search(m.group(3))}
    if not qs:
        return lines, 0
    ents = fetch(sorted(qs))
    named = set()
    for q in qs:
        mul = ents.get(q, {}).get("labels", {}).get("mul", {}).get("value", "")
        if q in ents and mul and mul != "NN" and not mul.startswith("NN "):
            named.add(q)
    out = [l for l in lines if not ((m := REL_LABEL.match(l)) and m.group(1) in named and REL_PHRASE.search(m.group(3)))]
    return out, len(lines) - len(out)


day, n_rel = no_relational_over_names(day, _std["fetch"])
fix, n_rel_fix = no_relational_over_names(fix, _std["fetch"])
print(f"relationship labels dropped over a live name: {n_rel + n_rel_fix}")
# ⛔ NO GOTHIC LABELS GO OUT (Emma, 2026-12-09: "Remove Gothic labels from the pipeline. They are way too
# consistently bad"). Every Gothic label, description or alias line is dropped here, whatever wrote it: the Gothic
# drip, the Cometan chain, the corrections file. Her own item's other lines (el, ru, uk, ko, P4012) are kept.
GOT_LINE = re.compile(r"^\S+	[LDA]got	")


def no_gothic(lines):
    out = [l for l in lines if not GOT_LINE.match(l)]
    return out, len(lines) - len(out)


fix, n_got_fix = no_gothic(fix)
day, n_got_day = no_gothic(day)
print(f"gothic lines dropped: {n_got_fix + n_got_day}")
# Every stored Q carries its namespace (wd and bare in still_to_do.py): written wd:Qn here, and build-pages-site.py
# strips it at the one sending step, when it renders the copyable text.
# ⛔ AND NO BATCH EVER BLANKS A LABEL. Found 2026-12-21 while fixing the merged-item defect: 58
# blank-label lines were sitting in the published batch, 49 of them Lmul "", written by
# scripts/remove-non-latin-mul.py. Emma, 2026-12-20: "these people need you know their actual
# fucking mul labels in latin and not mass removal". The generator is fixed, and this guard is here
# so the NEXT generator cannot do it either -- a blank label is a defect at any scale, from any
# source, and the composition is the one place every line must pass.
BLANK_LABEL = re.compile(r'^\S+\t[LDA][a-z-]+\t""$')
_blank = [l for l in (wd(l) for l in fix + day) if BLANK_LABEL.match(l)]
if _blank:
    print(f"BLANK LABEL LINES DROPPED: {len(_blank)}")
    for l in _blank[:6]:
        print(f"  {l}")
    _kept = set(_blank)
    fix = [l for l in fix if wd(l) not in _kept]
    day = [l for l in day if wd(l) not in _kept]

# ⛔ NO BATCH EVER NAMES A MERGED ITEM. Emma, 2026-12-21, after six P40/P3373 lines went out
# against Q142391988, which had been merged into Q142094657 (Brandon Reece Taylorian): "you have to
# fix the pipeline so that it never tries to do this again". The guard is HERE, not in any
# generator, because every line from every source -- the corrections file, the day batch, the
# Cometan chain, a frozen snapshot nobody re-resolves -- passes through this one point.
import runpy as _runpy
_redir = _runpy.run_path(str(ROOT / "scripts" / "wikidata_redirects.py"))
_all_lines, _rewritten, _dropped = _redir["scrub"]([wd(l) for l in fix + day])
print(f"merged items rewritten: {_rewritten}; self-referential lines dropped after merge: {_dropped}")
OUT.write_text("\n".join(_all_lines) + "\n", encoding="utf-8", newline="\n")
print(f"{OUT.name}: {len(fix)} correction lines ({fix_done} done, removed) + {len(day)} day-batch lines "
      f"({day_done} already done, dropped); {sum(1 for l in day if l == 'CREATE')} creations")
