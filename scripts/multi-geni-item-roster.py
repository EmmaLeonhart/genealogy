"""One Wikidata item, several Geni profiles — the roster, and where an export would land.

    python scripts/multi-geni-item-roster.py

**One Wikidata item, several Geni profiles.** This is the roster for that work.

The cause is how Geni behaves rather than an error: Geni profiles get isolated from the
main tree, nobody can edit an isolated profile, so people add a new one -- Geni cannot
differentiate between multiple contradictory facts on one profile. Zerubbabel is the
standing example.

**The algorithm deliberately does NOT need to know which id was merged.** It revolves
around provenance of entries: a separate directory is privileged over the others for this,
so the merged profile is not removed from the synoptic tree -- everything is simply linked
to the proper thing there. So the work is **exports into `exports/post-merge/`**, whose
records win by `sources._post_merge_last`, until the first-degree relatives of the affected
people are present. And: *"merged individuals cluster together so we will not need to run
an export on every one of them."*

**This script does the counting that decides where those exports go.** It answers three
things per item, all offline:

* **how many of its Geni profiles we actually hold** — an export refreshes people already
  in the tree, so an item whose profiles are all absent is not export work at all;
* **whether the profiles sit near each other in our tree** — measured as graph distance
  over parent/child/spouse edges, capped, because two profiles a few hops apart are one
  export and two profiles in different centuries are two;
* **how many first-degree relatives are missing**, which is the stopping condition.

**The named weakness is checked, not assumed:** the Wikidata mapping may give the wrong id
if an id has changed since. The `in_corpus` column is exactly that check — a `P2600` naming a profile
no export has ever seen is either a stale id or a region we have not sampled, and the two
look identical from here, so it is reported rather than resolved.

Reads `reports/correspondence-shapes.tsv`, `reports/derived-family.csv`,
`reports/derived-labels.csv`. Writes `reports/multi-geni-items.tsv`.
"""
from __future__ import annotations

import collections
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from genimerge.sources import POST_MERGE_DIR  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
csv.field_size_limit(1 << 30)
ROOT = Path(__file__).resolve().parent.parent

#: Far enough that one export's ball plausibly covers both, and no further. A `Forest`
#: export walks parents, children and spouses outward, so hops here are the same edges.
NEAR_HOPS = 4


def main():
    # --- the population -------------------------------------------------------------
    comps = collections.defaultdict(lambda: {"q": set(), "g": set(), "src": set()})
    with open(ROOT / "reports" / "correspondence-shapes.tsv", encoding="utf-8") as f:
        f = (( ln[3:] if ln.startswith("wd:Q") else ln).replace("\twd:Q", "\tQ").replace(",wd:Q", ",Q").replace(";wd:Q", ";Q").replace("|wd:Q", "|Q") for ln in f)  # correspondence-shapes.tsv stores wd:Qn (2026-11-29)
        for r in csv.DictReader(f, delimiter="\t"):
            if not r["kind"].startswith("one item"):
                continue
            c = comps[r["component_qids"]]
            c["q"].add(r["qid"])
            c["g"].add(r["geni_id"])
            c["src"] |= set(r["sources"].split(";"))
    print(f"{len(comps):,} items carrying several Geni profiles")

    # --- the tree -------------------------------------------------------------------
    adj = collections.defaultdict(set)
    everyone = set()
    with open(ROOT / "reports" / "derived-family.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            me = row["geni_id"]
            # **Membership is having your OWN row**, never being named in someone else's.
            # Building `everyone` from the adjacency instead made every relative a member
            # by construction, so the "missing first-degree relatives" count came out 0
            # for every item -- a number that could not have been anything else.
            everyone.add(me)
            for col in ("father", "mother", "spouses", "children"):
                for other in (row.get(col) or "").replace(",", ";").split(";"):
                    other = other.strip()
                    if other:
                        adj[me].add(other)
                        adj[other].add(me)
    print(f"{len(everyone):,} people in the merged tree")

    # **The stopping condition is about the PRIVILEGED directory, not the tree.**
    # Export until all first-degree relatives of merged individuals are present -- present
    # in `exports/post-merge/`, whose records win. A relative already in the tree
    # from a two-week-old export is exactly the stale snapshot the re-export exists to
    # replace, so counting them as present answers the wrong question.
    refreshed = set()
    post = ROOT / "exports" / POST_MERGE_DIR
    for ged in sorted(post.glob("*.ged")) if post.exists() else []:
        with open(ged, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("0 @I") and "INDI" in line:
                    refreshed.add(line[4:line.index("@", 4)])
    print(f"{len(refreshed):,} people covered by exports/{POST_MERGE_DIR}/")

    names = {}
    with open(ROOT / "reports" / "derived-labels.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            names[row["geni_id"]] = (row.get("label_en") or row.get("label_mul") or "")

    def hops(a, b, cap=NEAR_HOPS):
        """Graph distance a->b over family edges, or `''` beyond `cap`."""
        if a == b:
            return 0
        seen, frontier = {a}, [a]
        for d in range(1, cap + 1):
            nxt = []
            for node in frontier:
                for other in adj.get(node, ()):
                    if other == b:
                        return d
                    if other not in seen:
                        seen.add(other)
                        nxt.append(other)
            frontier = nxt
            if not frontier:
                break
        return ""

    rows = []
    for qids, c in comps.items():
        held = sorted(g for g in c["g"] if g in everyone)
        absent = sorted(g for g in c["g"] if g not in everyone)
        # Distance between the held profiles: min over pairs, since one export seeded
        # anywhere in the group covers the group if any pair is close.
        dists = [hops(a, b) for i, a in enumerate(held) for b in held[i + 1:]]
        near = [d for d in dists if d != ""]
        # The stopping condition, measured per held profile: a first-degree relative
        # is "present" only when the privileged directory covers them.
        kin = {k for g in held for k in adj.get(g, ())}
        missing_kin = len(kin - refreshed)
        rows.append({
            "qid": qids,
            "n_geni": len(c["g"]),
            "n_in_corpus": len(held),
            "n_absent": len(absent),
            "closest_hops": min(near) if near else "",
            "one_export_covers": "yes" if near and min(near) <= NEAR_HOPS else "no",
            "missing_first_degree": missing_kin,
            "first_degree_total": len({k for g in held for k in adj.get(g, ())}),
            "already_refreshed": "yes" if all(g in refreshed for g in held) and held
                                 else "no",
            "sources": ";".join(sorted(c["src"])),
            "geni_in_corpus": ";".join(held),
            "geni_absent": ";".join(absent),
            "names": " | ".join((names.get(g, "") or "?")[:34] for g in held),
        })

    rows.sort(key=lambda r: (-r["n_in_corpus"], r["closest_hops"] == "",
                             -r["missing_first_degree"]))
    dest = ROOT / "reports" / "multi-geni-items.tsv"
    with open(dest, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t")
        w.writeheader()
        # wd:Qn: every stored Q carries its namespace (2026-11-29)
        w.writerows({**r, "qid": ("wd:" + r["qid"]) if str(r.get("qid") or "")[:1] == "Q" else r.get("qid")} for r in rows)

    both = [r for r in rows if r["n_in_corpus"] >= 2]
    one = [r for r in rows if r["n_in_corpus"] == 1]
    none = [r for r in rows if r["n_in_corpus"] == 0]
    covered = [r for r in both if r["one_export_covers"] == "yes"]
    print(f"\nwrote {dest.relative_to(ROOT)}\n")
    print(f"  {len(both):>5}  items with TWO OR MORE of their profiles in our corpus")
    print(f"  {len(covered):>5}    ... of which one export reaches both "
          f"(<={NEAR_HOPS} hops apart)")
    print(f"  {len(one):>5}  items with exactly one profile held - the other is unsampled "
          f"or a stale id")
    print(f"  {len(none):>5}  items with no profile held - not export work")
    print(f"\n  {sum(r['missing_first_degree'] for r in both):,} first-degree relatives "
          f"missing across the actionable items")


if __name__ == "__main__":
    main()
