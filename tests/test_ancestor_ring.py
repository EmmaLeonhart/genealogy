"""The ancestor ring creates one person a run, lowest generation first, and only onto a child who has an item."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ancestor_ring", ROOT / "scripts" / "build-ancestor-ring.py")
ring = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ring)


def row(fs, child, spouse="", hold="", sex="M"):
    return dict(fs_id=fs, name="Test Person", sex=sex, birth="20 MAR 1784", death="ABT 1850", child_fs=child,
                spouse_fs=spouse, hold=hold)


def test_first_free_row_wins():
    rows = [row("A", "C1"), row("B", "C1", hold="check"), row("D", "none"), row("E", "C1", "A", sex="F"), row("F", "C1")]
    got, lines = ring.pick(rows, {"A": "wd:Q1", "C1": "wd:Q2"})
    assert got["fs_id"] == "E"
    assert lines.count("CREATE") == 1
    assert 'wd:Q2\tP25\tLAST\tS2889\t"E"' in lines and 'wd:Q1\tP26\tLAST\tS2889\t"E"' in lines
    assert not any("\tP570\t" in l for l in lines)   # "ABT" is not a date we can state


def test_dates():
    assert ring.date("20 MAR 1784") == "+1784-03-20T00:00:00Z/11"
    assert ring.date("1784") == "+1784-00-00T00:00:00Z/9"
    assert ring.date("ABT 1784") == ""


def test_nobody_left():
    assert ring.pick([row("A", "C1")], {"A": "wd:Q1", "C1": "wd:Q2"}) == (None, [])
