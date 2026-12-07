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
