"""scripts/build-gothic-labels-drip.py: 30 Gothic labels a run, never over a label already in Gothic script."""
import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parent.parent / "scripts" / "build-gothic-labels-drip.py"
_s = importlib.util.spec_from_file_location("gothic_drip", _p)
drip = importlib.util.module_from_spec(_s)
_s.loader.exec_module(drip)

G = "\U00010330\U00010331"  # two Gothic letters


def test_the_source_parses_one_entry_per_item():
    got = drip.items()
    assert len(got) > 30000
    assert len({q for q, _ in got}) == len(got)
    assert all("got" in w or "mul" in w for _, w in got[:100])
    assert all(q.startswith("wd:Q") for q, _ in got)


def test_a_run_stops_at_thirty_gothic_labels():
    batch = [(f"wd:Q{i}", {"got": G, "mul": f"Name{i}"}) for i in range(1, 51)]
    live = {f"wd:Q{i}": {"got": f"Name{i}"} for i in range(1, 51)}
    lines, looked = drip.choose(batch, live)
    assert sum("\tLgot\t" in ln for ln in lines) == 30
    assert sum("\tLmul\t" in ln for ln in lines) == 30
    assert looked == 30


def test_a_label_already_in_gothic_script_is_never_replaced():
    batch = [("wd:Q1", {"got": G}), ("wd:Q2", {"got": G})]
    live = {"wd:Q1": {"got": "\U00010332"}, "wd:Q2": {"got": "Latin copy"}}
    lines, looked = drip.choose(batch, live)
    assert lines == [f'wd:Q2\tLgot\t"{G}"'] and looked == 2


def test_mul_only_where_the_item_has_none_and_missing_items_are_skipped():
    batch = [("wd:Q1", {"got": G, "mul": "A"}), ("wd:Q2", {"got": G, "mul": "B"}), ("wd:Q3", {"got": G})]
    live = {"wd:Q1": {"mul": "already"}, "wd:Q2": {}}
    lines, _ = drip.choose(batch, live)
    assert lines == [f'wd:Q1\tLgot\t"{G}"', f'wd:Q2\tLgot\t"{G}"', 'wd:Q2\tLmul\t"B"']


# The `other` drip (Emma, 2026-12-05: "From the same repo drip feed in 30 other underrepresented language labels").
OTHER = drip.SETS["other"]


def _other(batch, live):
    return drip.choose(batch, live, langs=OTHER["langs"], extra=OTHER["extra"], keep=OTHER["keep"])


def test_the_other_source_holds_toki_pona_church_slavonic_and_tatar():
    got = drip.items(OTHER["source"])
    langs = {lang for _, w in got for lang in w}
    assert langs == {"tok", "cu", "tt"}
    assert all(q.startswith("wd:Q") for q, _ in got)


def test_toki_pona_only_where_the_item_has_none():
    batch = [("wd:Q1", {"tok": "jan A"}), ("wd:Q2", {"tok": "jan B"})]
    lines, looked = _other(batch, {"wd:Q1": {"tok": "jan Ante"}, "wd:Q2": {}})
    assert lines == ['wd:Q2\tLtok\t"jan B"'] and looked == 2


def test_cyrillic_labels_are_kept_and_latin_copies_replaced():
    batch = [("wd:Q1", {"cu": "Бадъ", "tt": "Бад"})]
    lines, _ = _other(batch, {"wd:Q1": {"cu": "Бадъ Портєръ", "tt": "Bud Porter"}})
    assert lines == ['wd:Q1\tLtt\t"Бад"']


def test_thirty_lines_a_run_and_an_item_is_never_split():
    batch = [(f"wd:Q{i}", {"tok": "jan", "cu": "А", "tt": "Б"}) for i in range(1, 20)]
    lines, looked = _other(batch, {f"wd:Q{i}": {} for i in range(1, 20)})
    assert len(lines) == 30 and looked == 10


# Emma's own item: her Korean and Gothic labels, only where missing (Emma, 2026-12-05).
def test_her_own_item_gets_only_the_labels_it_lacks():
    own = drip.OWN
    q = "wd:Q140568870"
    assert drip.own_lines(own, {q: {"ko": "엠마 레온하트", "_props": ("P4012",)}}) == [f'{q}\tLgot\t"{own[q]["got"]}"']
    assert drip.own_lines(own, {q: {"ko": "x", "got": "y", "_props": ("P4012",)}}) == []
    assert drip.own_lines(own, {q: {"ko": "x", "got": "y", "_props": ("P31",)}}) == [f'{q}\tP4012\t"2438602746"']
    assert drip.own_lines(own, {}) == []
