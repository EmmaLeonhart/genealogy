"""Where in time the FamilySearch crawl is: birth years of the people each snapshot added.

Usage:
    python scripts/rootsmagic-monitor/frontier_timeline.py GEDCOM > REPORT.md

Copied from tomiko-tree (2026-12-18); only the paths became arguments.

Walks every committed version of output/tomiko-tree.ged (plus the working copy if it
differs) and, for each window between two snapshots, reports the birth years of the
people added (matched by FamilySearch ID): median, the middle 80%, and the earliest.
"""

import os
import subprocess
import sys
from statistics import median

sys.path.insert(0, os.path.dirname(__file__))
from gedcom_diff import parse, key, year  # noqa: E402

import tempfile
GED = sys.argv[1] if len(sys.argv) > 1 else ""
TMP = os.path.join(tempfile.gettempdir(), "rootsmagic-timeline-geds")


def snapshots():
    log = subprocess.run(["git", "log", "--reverse", "--format=%h %cd",
                          "--date=format:%m-%d %H:%M", "--", GED],
                         capture_output=True, text=True, check=True).stdout.split("\n")
    out = []
    for line in filter(None, log):
        sha, when = line.split(" ", 1)
        path = os.path.join(TMP, f"tl-{sha}.ged")
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(subprocess.run(["git", "show", f"{sha}:{GED}"],
                                       capture_output=True, check=True).stdout)
        out.append((when, path))
    return out


def pct(sorted_vals, p):
    return sorted_vals[min(len(sorted_vals) - 1, int(p * len(sorted_vals)))]


def main():
    os.makedirs(TMP, exist_ok=True)
    snaps = snapshots()
    print("# Where the crawl is in time\n")
    print("Birth years of the people each half-hour window added (by FamilySearch ID).\n")
    print("| Window ending | Added | Dated | Median birth | Middle 80% | Earliest |")
    print("|---|---:|---:|---:|---|---:|")
    prev_keys = None
    first_years = None
    for when, path in snaps:
        people, _ = parse(path)
        if not people:
            continue  # an empty GEDCOM committed by mistake (2026-12-11 03:43): skip it
        keys = {key(p): p for p in people.values()}
        if prev_keys is None:
            first_years = sorted(y for y in (year(p["birth"]) for p in people.values())
                                 if y is not None)
        else:
            added = [p for k, p in keys.items() if k not in prev_keys]
            ys = sorted(y for y in (year(p["birth"]) for p in added) if y is not None)
            if ys:
                print(f"| {when} | {len(added):,} | {len(ys):,} | {int(median(ys))} | "
                      f"{pct(ys, .1)}-{pct(ys, .9)} | {ys[0]} |")
            else:
                print(f"| {when} | {len(added):,} | 0 | - | - | - |")
        prev_keys = keys
    if first_years:
        print(f"\nFirst snapshot ({snaps[0][0]}): {len(first_years):,} dated people, "
              f"median birth {int(median(first_years))}, middle 80% "
              f"{pct(first_years, .1)}-{pct(first_years, .9)}.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
