"""Take a consistent snapshot of the live RootsMagic export and convert it to GEDCOM.

Usage:
    python scripts/rootsmagic-monitor/snapshot.py LIVE.rmtree OUT.ged

Copied from tomiko-tree (2026-12-18, Emma: the established protocol for a growing RootsMagic export);
only the paths became arguments.

A plain file copy of the live .rmtree can catch RootsMagic mid-write ("database disk image
is malformed", 2026-12-11 03:43), and the failed conversion then left an empty GEDCOM that
got committed. So: snapshot through SQLite's backup API (read-only on the live file),
convert into a temporary file, and replace output/tomiko-tree.ged only if the new GEDCOM
has at least as many people as the current one. Exits non-zero otherwise, leaving the
current GEDCOM untouched.
"""

import os
import re
import sqlite3
import subprocess
import sys

import tempfile
LIVE, OUT = sys.argv[1], sys.argv[2]
SNAP = os.path.join(tempfile.gettempdir(), "rootsmagic-snapshot.rmtree")
TMP = os.path.join(tempfile.gettempdir(), "rootsmagic-snapshot-new.ged")
CONVERTER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "new",
                         "rootsmagic-import", "rmtree_to_gedcom.py")


def people(path):
    if not os.path.exists(path):
        return 0
    n = 0
    with open(path, "rb") as f:
        for line in f:
            if re.match(rb"0 @[^@]+@ INDI", line):
                n += 1
    return n


def main():
    if os.path.exists(SNAP):
        os.remove(SNAP)
    src = sqlite3.connect(f"file:{os.path.abspath(LIVE)}?mode=ro", uri=True, timeout=120)
    dst = sqlite3.connect(SNAP)
    src.backup(dst)
    dst.close()
    src.close()
    r = subprocess.run([sys.executable, CONVERTER, SNAP, TMP])
    if r.returncode != 0:
        sys.exit(f"conversion failed ({r.returncode}); {OUT} left as it was")
    old, new = people(OUT), people(TMP)
    if new < old:
        sys.exit(f"new GEDCOM has fewer people ({new:,} < {old:,}); {OUT} left as it was")
    os.replace(TMP, OUT)
    print(f"{OUT}: {old:,} -> {new:,} people")


if __name__ == "__main__":
    main()
