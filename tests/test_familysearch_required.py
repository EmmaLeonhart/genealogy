"""No person is created without a FamilySearch id (Emma, 2026-12-06: "A FamilySearch ID is necessary for every single
creation"). The gate is familysearch_required() in scripts/compose-published-batch.py, the step that writes the one
published batch; the script itself talks to Wikidata when run, so the function is lifted out of its source here."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _gate():
    src = (ROOT / "scripts" / "compose-published-batch.py").read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "familysearch_required")
    ns = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "gate", "exec"), ns)
    return ns["familysearch_required"]


def test_person_without_familysearch_id_is_dropped_with_its_back_link():
    gate = _gate()
    lines = ["CREATE", 'LAST\tLen\t"Kieran"', "LAST\tP31\tQ5", 'LAST\tP2600\t"6000000135524673050"',
             "LAST\tP22\tQ1", "Q1\tP40\tLAST", "Q7\tP569\t+1900-00-00T00:00:00Z/9"]
    out, dropped = gate(lines)
    assert dropped == 1
    assert out == ["Q7\tP569\t+1900-00-00T00:00:00Z/9"]   # the unrelated edit after the block stays


def test_person_with_familysearch_id_is_kept_whole():
    gate = _gate()
    lines = ["Q9\tP26\tQ8", "CREATE", 'LAST\tLen\t"Alice Cottam"', "LAST\tP31\tQ5", 'LAST\tP2889\t"GHY5-GRF"',
             "LAST\tP25\tQ2", "Q2\tP40\tLAST"]
    out, dropped = gate(lines)
    assert dropped == 0 and out == lines


def test_non_person_creation_is_not_this_gates_business():
    gate = _gate()
    lines = ["CREATE", 'LAST\tLen\t"Taylorian"', "LAST\tP31\tQ101352"]
    assert gate(lines) == (lines, 0)


def test_cometan_chain_waits_without_familysearch_id():
    src = (ROOT / "scripts" / "cometan" / "chain_quickstatements.py").read_text(encoding="utf-8")
    assert "if prev in known and not living(i) and i in a2f:" in src
    assert "(i in a2f or i in a2g)" not in src


def _lift(*names):
    """The named functions and module-level constants of compose-published-batch.py, without running the script."""
    src = (ROOT / "scripts" / "compose-published-batch.py").read_text(encoding="utf-8")
    body = [n for n in ast.parse(src).body
            if (isinstance(n, ast.FunctionDef) and n.name in names)
            or (isinstance(n, ast.Assign) and any(getattr(t, "id", None) in names for t in n.targets))]
    ns = {"re": __import__("re")}
    exec(compile(ast.Module(body=body, type_ignores=[]), "compose", "exec"), ns)
    return ns


def test_private_person_is_never_created():
    # Emma, 2026-12-07: "block private individuals from being created" (Q142402004, Q142401585 went out as NN).
    ns = _lift("NN_LABEL", "no_private")
    lines = ["CREATE", 'LAST\tLmul\t"NN"', 'LAST\tLen\t"NN"', "LAST\tP31\tQ5", 'LAST\tP2889\t"LV68-198"',
             "LAST\tP26\tQ142393238", "Q142393238\tP26\tLAST", "Q5\tP40\tQ6"]
    assert ns["no_private"](lines) == (["Q5\tP40\tQ6"], 1)
    named = ["CREATE", 'LAST\tLmul\t"James Massam"', "LAST\tP31\tQ5"]
    assert ns["no_private"](named) == (named, 0)


def test_relationship_label_is_dropped_when_the_item_is_now_named():
    # Q142393120: a stale batch put "daughter of Joseph Vincent Blackledge" over Emma's hand label.
    ns = _lift("REL_LABEL", "REL_PHRASE", "no_relational_over_names")
    ents = {"Q1": {"labels": {"mul": {"value": "Josephine Mary Blackledge"}}},
            "Q2": {"labels": {"mul": {"value": "NN"}}}}
    lines = ['Q1\tLen\t"daughter of Joseph Vincent Blackledge"', 'Q1\tLja\t"ジョーゼフ・ヴィンセント・ブラクレドゲの娘"',
             'Q2\tLen\t"son of Olof"', 'Q1\tLen\t"Josephine Mary Blackledge"']
    out, n = ns["no_relational_over_names"](lines, lambda qs: {q: ents[q] for q in qs if q in ents})
    assert n == 2 and out == ['Q2\tLen\t"son of Olof"', 'Q1\tLen\t"Josephine Mary Blackledge"']


def test_a_person_held_back_for_want_of_a_familysearch_id_is_listed_to_be_found(tmp_path):
    # Emma, 2026-12-07: people we have only from Geni are to be actively sought on FamilySearch, not just left out.
    gate = _gate()
    lines = ["CREATE", 'LAST\tLmul\t"Thomas Moon"', "LAST\tP31\tQ5", 'LAST\tDen\t"1783 - 1841"',
             'LAST\tP2600\t"6000000000000000001"', "LAST\tP22\tQ9", "Q9\tP40\tLAST",
             "CREATE", 'LAST\tLmul\t"NN"', "LAST\tP31\tQ5", 'LAST\tP2600\t"6000000000000000002"']
    out, dropped = gate(lines)
    assert dropped == 2 and len(gate.wanted) == 2
    ns = _lift("wanted_rows")
    plan = tmp_path / "chains.tsv"
    plan.write_text("relative\tname\tborn\tdied\tfamilysearch\tgeni\trelation_to_previous\tstatus\n"
                    "Leo Baxendale\tAnn Fox\t1831\t\t\t600\tmother\tno FamilySearch id: not created\n", encoding="utf-8")
    rows = ns["wanted_rows"](gate.wanted, plan)
    assert ("creation ring", "Thomas Moon", "6000000000000000001", "1783 - 1841", "P22 Q9") in rows
    assert any(r[0] == "Cometan chain" and r[1] == "Ann Fox" for r in rows)
    assert not any(r[1] == "NN" for r in rows)   # private people are never sought


def test_no_gothic_line_goes_out():
    # Emma, 2026-12-09: "Remove Gothic labels from the pipeline. They are way too consistently bad."
    ns = _lift("GOT_LINE", "no_gothic")
    lines = ['wd:Q1\tLgot\t"x"', 'Q2\tLgot\t"x"', 'LAST\tLgot\t"x"', 'Q3\tAgot\t"x"', 'Q4\tLel\t"Έμμα"',
             'Q5\tLmul\t"Got Gotland"', "Q6\tP31\tQ5"]
    assert ns["no_gothic"](lines) == (['Q4\tLel\t"Έμμα"', 'Q5\tLmul\t"Got Gotland"', "Q6\tP31\tQ5"], 4)
    src = (ROOT / "scripts" / "cometan" / "chain_quickstatements.py").read_text(encoding="utf-8")
    assert "GOTHIC_LABELS = False" in src
