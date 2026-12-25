"""The finder of cut boxes against the owner's table (S12C-M4-T3)."""

import tomllib
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.core import ClauseFix, ClauseFixKind
from clause_tracer.ingest import find_cut_boxes, read_pasted_text, split_clauses_with_fixes

TABLE = Path(__file__).parent / "tables" / "cut_boxes.toml"
CASES: list[dict[str, Any]] = tomllib.loads(TABLE.read_text(encoding="utf-8"))["case"]


def _contract(case: dict[str, Any]) -> str:
    """The two clauses under a heading with their own first number."""
    first = str(case["first"])
    return f"{first.split('.')[0]}. Term\n{first}\n{case['second']}\n"


@pytest.mark.parametrize("case", CASES, ids=[str(case["id"]) for case in CASES])
def test_the_owner_table(case: dict[str, Any]) -> None:
    document = read_pasted_text(_contract(case))
    clauses = split_clauses_with_fixes(document, ())

    found = find_cut_boxes(document, clauses)

    assert bool(found) is case["cut"]
    if not found:
        return
    (box,) = found
    assert document.text[box.offset :].strip() == case["rest"]


def test_the_fix_keeps_both_numbers_and_undo_puts_it_back() -> None:
    document = read_pasted_text(_contract(CASES[0]))
    before = split_clauses_with_fixes(document, ())
    (box,) = find_cut_boxes(document, before)
    assert box.words == "notice."
    move = ClauseFix(kind=ClauseFixKind.MOVE, offset=box.offset)

    fixed = split_clauses_with_fixes(document, (move,))

    assert document.text[fixed[1].span.start : fixed[1].span.end].strip().endswith("notice.")
    assert [(one.id, one.number) for one in fixed] == [(one.id, one.number) for one in before]
    assert find_cut_boxes(document, fixed) == ()
    undo = ClauseFix(kind=ClauseFixKind.UNDO, offset=box.offset)
    assert split_clauses_with_fixes(document, (move, undo)) == before


def test_a_move_that_fits_no_clause_raises() -> None:
    document = read_pasted_text(_contract(CASES[0]))
    clauses = split_clauses_with_fixes(document, ())
    at_a_start = ClauseFix(kind=ClauseFixKind.MOVE, offset=clauses[1].span.start)
    in_the_first = ClauseFix(kind=ClauseFixKind.MOVE, offset=clauses[0].span.start + 3)

    with pytest.raises(ValueError, match="not inside a clause"):
        split_clauses_with_fixes(document, (at_a_start,))
    with pytest.raises(ValueError, match="no clause before it"):
        split_clauses_with_fixes(document, (in_the_first,))
