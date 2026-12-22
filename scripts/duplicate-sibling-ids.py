"""Siblings who share a given name under the same parents: candidate FamilySearch duplicates.

⛔ WHY (Emma, 2026-12-21): "a lot of the people with multiple family search IDs, the reason is
that they were merged, and that would be extremely obvious just checking on the site ... check the
wrong one to see if it redirects to the right one. But then, in the event it doesn't, check the
so-called right one to see if it redirects to the wrong one as well, to be sure."

Measured the same day: of six pairs refused as an unresolvable coin flip, FOUR were merges, found
by loading the id on ancestors.familysearch.org and watching it redirect. curl cannot see it: the
redirect is client-side, so the shell returns 200 for a dead id.

This prints the pairs, in the order a browser should check them. It decides nothing.
"""
import collections
import io
import pathlib
import sys

# Windows console is cp1252; these names are not.
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="\n")

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "rootsmagic-monitor"))
import gedcom_diff  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent


def given(name: str) -> str:
    n = (name or "").replace("/", " ").strip()
    return n.split()[0].strip(",.'\"").casefold() if n.split() else ""


def main() -> int:
    seen: dict[tuple[str, ...], list] = {}
    for path in sys.argv[1:]:
        people, fams = gedcom_diff.parse(path)
        kids_of = collections.defaultdict(list)
        for f in fams:
            key = (f.get("HUSB") or "?", f.get("WIFE") or "?")
            for c in f.get("CHIL", []):
                kids_of[key].append(c)
        for key, kids in kids_of.items():
            if key == ("?", "?"):
                continue
            by_name = collections.defaultdict(list)
            for k in kids:
                g = given(people.get(k, {}).get("name", ""))
                if g:
                    by_name[g].append(k)
            for g, group in by_name.items():
                if len(group) > 1:
                    # the father's and mother's own names, so the pair is readable
                    fa = people.get(key[0], {}).get("name", "?").replace("/", "")
                    mo = people.get(key[1], {}).get("name", "?").replace("/", "")
                    ids = [people.get(k, {}).get("fs", "") for k in group]
                    if len([i for i in ids if i]) < 2:
                        continue          # no pair of ids to check against each other
                    sig = tuple(sorted(i for i in ids if i))
                    seen.setdefault(sig, [g, fa, mo,
                                          [people.get(k, {}).get("name", "").replace("/", "") for k in group]])
    print(f"# {len(seen)} sibling groups share a given name under the same parents\n")
    print("Each is a candidate FamilySearch duplicate. Load the FIRST id on")
    print("https://ancestors.familysearch.org/en/<id>/ in a real browser: if it redirects, they are")
    print("one merged person. If it does not, load the other one the same way before concluding.\n")
    for sig, (g, fa, mo, names) in sorted(seen.items(), key=lambda kv: kv[1][1]):
        print(f"- **{g}** — {fa} × {mo}")
        for k, nm in zip(sig, sorted(names)):
            print(f"  - `{k}` {nm}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
