"""scripts/name_kind_fixes.py: a P735 on a family-name item becomes a swap that keeps qualifiers and the reference."""
import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parent.parent / "scripts" / "name_kind_fixes.py"
_s = importlib.util.spec_from_file_location("name_kind_fixes", _p)
nkf = importlib.util.module_from_spec(_s)
_s.loader.exec_module(nkf)


def item(n):
    return {"snaktype": "value", "datavalue": {"type": "wikibase-entityid",
                                               "value": {"entity-type": "item", "numeric-id": n, "id": f"Q{n}"}}}


def string(s):
    return {"snaktype": "value", "datavalue": {"type": "string", "value": s}}


def claim(n, qualifiers=None, refs=None):
    c = {"mainsnak": item(n)}
    if qualifiers:
        c["qualifiers"] = {p: [s] for p, s in qualifiers}
        c["qualifiers-order"] = [p for p, _ in qualifiers]
    if refs:
        c["references"] = [{"snaks": {p: [s] for p, s in refs}, "snaks-order": [p for p, _ in refs]}]
    return c


def test_the_table_holds_joseph_only():
    assert nkf.table() == [("Q15297160", "Q471788")]


def test_a_swap_keeps_qualifiers_and_the_reference():
    e = {"Q1": {"claims": {"P735": [claim(15297160, [("P1545", string("2")), ("P3831", item(245025))],
                                          [("P248", item(139588481)), ("P14397", string("4446"))]),
                                    claim(42)]}}}
    lines, skipped = nkf.lines_for(e, "Q15297160", "Q471788")
    assert lines == ['Q1\tP735\tQ471788\tP1545\t"2"\tP3831\tQ245025\tS248\tQ139588481\tS14397\t"4446"',
                     "-Q1\tP735\tQ15297160"]
    assert skipped == []


def test_a_value_it_cannot_write_leaves_the_statement_alone():
    odd = {"snaktype": "value", "datavalue": {"type": "quantity", "value": {"amount": "+1"}}}
    e = {"Q2": {"claims": {"P735": [claim(15297160, [("P1114", odd)])]}}}
    lines, skipped = nkf.lines_for(e, "Q15297160", "Q471788")
    assert lines == [] and skipped == ["Q2"]
