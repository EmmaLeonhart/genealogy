"""The rebuilt daily batch: the pick and the emission.

These guard the pipeline Emma asked for on 2026-12-22 (`research/pipeline-reform.md` in the private repo).
The old pipeline's equivalent rules were enforced at the very end, in `compose-published-batch.py`, which
is how a day's fifty people silently became eighteen on 2027-01-01; her requirement 1 is that everything
that disqualifies a person is applied BEFORE the pick, so these tests read the pick and the emitted file
and check the rules hold there.
"""
import csv
import re
from pathlib import Path

import pytest

R = Path(__file__).resolve().parents[1] / "reports"
PICK = R / "daily-batch-pick.tsv"
DAILY_CAP = 50


def _pick():
    if not PICK.exists():
        pytest.skip("no pick built")
    with PICK.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def _batches():
    return sorted(R.glob("daily-batch-20*.txt"))


def test_the_pick_never_exceeds_her_hard_cap():
    """⛔ "I do not believe that any more than 50 people ever should be made in a day" (Emma, 2026-12-22).

    A hard cap, not a target: the pick may be short because nothing else was available, never long.
    """
    rows = _pick()
    assert len(rows) <= DAILY_CAP, f"{len(rows)} people picked, over the cap of {DAILY_CAP}"


def test_nobody_is_picked_twice_in_one_day():
    rows = _pick()
    keys = [r["geni_id"] for r in rows]
    assert len(keys) == len(set(keys)), "a record key appears twice in one day's pick"


def test_every_pick_records_where_it_came_from():
    """A pick that cannot say which seed reached it cannot be checked against her rules at all.

    It also stops the fill claiming an entry point for somebody reached through her own edits, which is
    what the first version of the fill did.
    """
    for r in _pick():
        assert (r.get("ring") or "").strip(), f"{r['geni_id']} has no origin recorded"


@pytest.mark.parametrize("path", _batches() or [None])
def test_every_created_person_carries_a_familysearch_id(path):
    """⛔ A FAMILYSEARCH ID IS NECESSARY FOR EVERY SINGLE CREATION (Emma, 2026-12-06).

    "Everything needs a FamilySearch ID"; a Geni id or a GEDCOM line is not enough. Checked on the
    emitted file rather than in the generator, because the generator is not what runs on the day.
    """
    if path is None:
        pytest.skip("no batch emitted")
    blocks = [b for b in re.split(r"^CREATE$", path.read_text(encoding="utf-8"), flags=re.M)[1:]]
    assert blocks, f"{path.name} has no creations"
    missing = [i for i, b in enumerate(blocks) if "\tP2889\t" not in b]
    assert not missing, f"{len(missing)} creations in {path.name} with no P2889"


@pytest.mark.parametrize("path", _batches() or [None])
def test_no_label_is_ever_blanked(path):
    """⛔ A `mul` LABEL IS NEVER REMOVED OR BLANKED (Emma, 2026-12-20): "these people need you know their
    actual fucking mul labels in latin and not mass removal". `Lmul ""` is not a correction in any
    generator at any scale, so a batch line that writes an empty label is a defect.
    """
    if path is None:
        pytest.skip("no batch emitted")
    bad = [ln for ln in path.read_text(encoding="utf-8").splitlines()
           if re.search(r'\tL[a-z-]+\t""\s*$', ln)]
    assert not bad, f"{len(bad)} blanking lines in {path.name}: {bad[:3]}"


@pytest.mark.parametrize("path", _batches() or [None])
def test_every_creation_is_a_human(path):
    if path is None:
        pytest.skip("no batch emitted")
    blocks = re.split(r"^CREATE$", path.read_text(encoding="utf-8"), flags=re.M)[1:]
    missing = [i for i, b in enumerate(blocks) if "\tP31\tQ5" not in b]
    assert not missing, f"{len(missing)} creations in {path.name} that are not stated to be human"
