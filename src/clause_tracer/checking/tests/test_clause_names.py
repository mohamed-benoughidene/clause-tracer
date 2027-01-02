"""Clause names that the AI writes in another form: the limits (S10B-M4-T1)."""

import pytest

from clause_tracer.checking.replies import bare_id, clause_id_with_part

KNOWN = frozenset({"2", "9", "10", "A", "6.2(a)", "S4.9", "1~2"})


@pytest.mark.parametrize(
    "item", ["9 and", "9abc", "9a and b", "An", "Annex", "Aa", "9.1", "19a", "9x1", "[99] 2"]
)
def test_a_word_or_a_number_after_a_clause_id_is_no_part(item: str) -> None:
    assert clause_id_with_part(item, KNOWN) == item


@pytest.mark.parametrize(
    ("item", "clause"),
    [("9 (b)", "9"), ("9xiv", "9"), ("6.2(a)(ii)", "6.2(a)"), ("S4.9b", "S4.9"), ("1~2a", "1~2")],
)
def test_a_lettered_part_reads_as_its_clause(item: str, clause: str) -> None:
    assert clause_id_with_part(item, KNOWN) == clause


@pytest.mark.parametrize(("item", "clause"), [("[2] 2", "2"), ("[6.2(a)] (a)", "6.2(a)")])
def test_an_id_in_brackets_that_is_repeated_is_read(item: str, clause: str) -> None:
    assert bare_id(item, KNOWN) == clause


@pytest.mark.parametrize("item", ["[2] (a)", "[2] Payment", "[9] 10"])
def test_other_text_after_the_brackets_keeps_the_id_unknown(item: str) -> None:
    assert bare_id(item, KNOWN) == item
