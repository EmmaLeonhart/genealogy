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
    full = {"ko": "x", "got": "y", "el": "x", "ru": "x", "uk": "x"}
    assert drip.own_lines(own, {q: {"ko": "엠마 레온하트", "_props": ("P4012",)}}) == [
        f'{q}\tL{k}\t"{own[q][k]}"' for k in ("got", "el", "ru", "uk")]
    assert drip.own_lines(own, {q: {**full, "_props": ("P4012",)}}) == []
    assert drip.own_lines(own, {q: {**full, "_props": ("P31",)}}) == [f'{q}\tP4012\t"2438602746"']
    # Emma, 2026-12-07: Wulfila's rules, with the o in Leonhart; and her name in Greek, Russian and Ukrainian.
    assert own[q]["got"] == "𐌰𐌹𐌼𐌼𐌰 𐌻𐌰𐌹𐍉𐌽𐌷𐌰𐍂𐍄"
    assert (own[q]["el"], own[q]["ru"], own[q]["uk"]) == ("Έμμα Λέονχαρτ", "Эмма Леонхарт", "Емма Леонгарт")
    assert drip.own_lines(own, {}) == []


def test_gothic_labels_are_letter_by_letter_from_the_items_own_name(tmp_path):
    # Emma, 2026-12-07: "we're more trying to transliterate than we are trying to transcribe"; the source's
    # pronunciation forms (Emma -> 𐌰𐌹𐌼𐌼𐌰) are not used.
    m = drip
    live = {"wd:Q1": {"mul": "Emma Leonhart"}, "wd:Q2": {"en": "Bud Porter"}, "wd:Q3": {"mul": "Louis XIV"}}
    out = m.letter_by_letter(['wd:Q1\tLgot\t"𐌰𐌹𐌼𐌼𐌰 𐌻𐌰𐌹𐌽𐌷𐌰𐍂𐍄"', 'wd:Q2\tLgot\t"x"', 'wd:Q3\tLgot\t"x"',
                              'wd:Q2\tLmul\t"Bud Porter"'], live)
    assert out == ['wd:Q1\tLgot\t"𐌴𐌼𐌼𐌰 𐌻𐌴𐍉𐌽𐌷𐌰𐍂𐍄"', 'wd:Q2\tLgot\t"𐌱𐌿𐌳 𐍀𐍉𐍂𐍄𐌴𐍂"', 'wd:Q2\tLmul\t"Bud Porter"']
    log = tmp_path / "log.tsv"
    log.write_text('2026-12-05\twd:Q2\tLgot\t"𐌱𐌿𐌳𐌳 𐍀𐌰𐌿𐍂𐍄𐌰𐌹𐍂"\n2026-12-05\twd:Q4\tLgot\t"old"\n', encoding="utf-8")
    live2 = {"wd:Q2": {"en": "Bud Porter", "got": "𐌱𐌿𐌳𐌳 𐍀𐌰𐌿𐍂𐍄𐌰𐌹𐍂"}, "wd:Q4": {"mul": "Ann", "got": "someone else's"}}
    assert m.relabel_emitted(log, live2) == ['wd:Q2\tLgot\t"𐌱𐌿𐌳 𐍀𐍉𐍂𐍄𐌴𐍂"']


def test_gothic_ck_v_w_y():
    # Emma, 2026-12-07: "I would make CK turn into KK, and V, W, and Y is probably not right to go that way."
    g = drip.gothic_letters
    assert g("Jack Dickson") == "𐌾𐌰𐌺𐌺 𐌳𐌹𐌺𐌺𐍃𐍉𐌽"
    assert g("William") == "𐍅𐌹𐌻𐌻𐌹𐌰𐌼"           # w: winja
    assert g("Vasilyev") == "𐌱𐌰𐍃𐌹𐌻𐌾𐌴𐌱"           # v as beta; y before a vowel as jer
    assert g("Lydia") == "𐌻𐌹𐌳𐌹𐌰"                 # y as a vowel: i


def test_labels_written_under_the_old_rules_are_recognised_and_rewritten():
    # Emma, 2026-12-07: "Yes, you should be correcting the labels."
    g = drip._gm.gothic
    assert g("Lydia Moon", legacy=True) == "𐌻𐍅𐌳𐌹𐌰 𐌼𐍉𐍉𐌽" != g("Lydia Moon")
    assert g("William Warbrick", legacy=True) == "𐍅𐌹𐌻𐌻𐌹𐌰𐌼 𐍅𐌰𐍂𐌱𐍂𐌹𐌺"
    src = (Path(__file__).resolve().parent.parent / "scripts" / "cometan" / "chain_quickstatements.py").read_text(encoding="utf-8")
    assert 'old == gothic(name, legacy=True)' in src


def test_wh_is_hwair():
    # Emma, 2026-12-07: "the WH is pretty much one of the most important things for the script to do".
    g = drip._gm.gothic
    assert g("White") == "𐍈𐌹𐍄𐌴" and g("Whittle", legacy=True) == "𐍅𐌷𐌹𐍄𐍄𐌻𐌴"
