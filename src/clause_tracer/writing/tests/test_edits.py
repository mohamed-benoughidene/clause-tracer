"""Applying the edits of a rewrite reply (S11-M2-T1)."""

from hypothesis import assume, given
from hypothesis import strategies as st

from clause_tracer.writing.edits import (
    EditProblem,
    EditsApplied,
    EditsRefused,
    apply_edits,
    refusal_note,
)

CLAUSE = "Invoices will be paid within 60 days of the invoice date."


def test_one_edit_is_applied() -> None:
    assert apply_edits(CLAUSE, [("60 days", "30 days")]) == EditsApplied(
        text="Invoices will be paid within 30 days of the invoice date."
    )


def test_two_edits_are_applied_to_the_original() -> None:
    assert apply_edits("A B C", [("A", "X"), ("C", "Z")]) == EditsApplied(text="X B Z")
    assert apply_edits("A B C", [("C", "Z"), ("A", "X")]) == EditsApplied(text="X B Z")


def test_an_edit_does_not_see_another_edits_text() -> None:
    assert apply_edits("a b", [("a", "b"), ("b", "c")]) == EditsApplied(text="b c")


def test_a_new_text_may_be_empty() -> None:
    assert apply_edits("A B", [("B", "")]) == EditsApplied(text="A ")


def test_no_edits_is_refused() -> None:
    assert apply_edits(CLAUSE, []) == EditsRefused(problem=EditProblem.NO_EDITS, edit_number=0)


def test_empty_old_is_refused() -> None:
    assert apply_edits(CLAUSE, [("", "x")]) == EditsRefused(
        problem=EditProblem.EMPTY_OLD, edit_number=1
    )


def test_missing_old_is_refused() -> None:
    assert apply_edits(CLAUSE, [("90 days", "30 days")]) == EditsRefused(
        problem=EditProblem.NOT_FOUND, edit_number=1
    )


def test_second_edit_is_named() -> None:
    assert apply_edits(CLAUSE, [("60 days", "30 days"), ("90", "x")]) == EditsRefused(
        problem=EditProblem.NOT_FOUND, edit_number=2
    )


def test_matching_is_exact() -> None:
    assert apply_edits(CLAUSE, [("Days", "x")]) == EditsRefused(
        problem=EditProblem.NOT_FOUND, edit_number=1
    )


def test_old_found_twice_is_refused() -> None:
    assert apply_edits("12 months and 12 months", [("12", "6")]) == EditsRefused(
        problem=EditProblem.AMBIGUOUS, edit_number=1
    )


def test_old_found_overlapping_itself_is_refused() -> None:
    assert apply_edits("aaa", [("aa", "x")]) == EditsRefused(
        problem=EditProblem.AMBIGUOUS, edit_number=1
    )


def test_an_edit_cutting_a_placeholder_is_refused() -> None:
    clause = "The ⟦Person 1⟧ will pay."
    for edit in [
        ("Person 1⟧ will", "Agency will"),
        ("⟦Person 1", "x"),
        ("Person 1", "x"),
    ]:
        assert apply_edits(clause, [edit]) == EditsRefused(
            problem=EditProblem.CUTS_PLACEHOLDER, edit_number=1
        )


def test_an_edit_holding_a_whole_placeholder_is_applied() -> None:
    assert apply_edits("The ⟦Person 1⟧ will pay.", [("The ⟦Person 1⟧ will", "Agency will")]) == (
        EditsApplied(text="Agency will pay.")
    )
    assert apply_edits("⟦Person 1⟧ will pay.", [("⟦Person 1⟧", "The Agency")]) == EditsApplied(
        text="The Agency will pay."
    )


def test_a_new_text_may_hold_a_whole_placeholder() -> None:
    assert apply_edits("The ⟦Person 1⟧ will pay.", [("will pay", "owes ⟦Person 1⟧")]) == (
        EditsApplied(text="The ⟦Person 1⟧ owes ⟦Person 1⟧.")
    )


def test_a_stray_marker_is_refused() -> None:
    assert apply_edits("The ⟦Person 1⟧ will pay.", [("will", "⟦ will")]) == EditsRefused(
        problem=EditProblem.STRAY_MARKER, edit_number=0
    )


def test_overlapping_edits_are_refused() -> None:
    assert apply_edits("abcd", [("ab", "x"), ("bc", "y")]) == EditsRefused(
        problem=EditProblem.OVERLAP, edit_number=2
    )
    assert apply_edits("abcd", [("bc", "y"), ("ab", "x")]) == EditsRefused(
        problem=EditProblem.OVERLAP, edit_number=1
    )


def test_an_edit_that_changes_nothing_is_refused() -> None:
    assert apply_edits(CLAUSE, [("60", "60")]) == EditsRefused(
        problem=EditProblem.NO_CHANGE, edit_number=0
    )


def test_refusal_note() -> None:
    assert refusal_note(EditsRefused(problem=EditProblem.NOT_FOUND, edit_number=2)) == (
        "edit 2: not_found"
    )
    assert refusal_note(EditsRefused(problem=EditProblem.NO_EDITS, edit_number=0)) == "no_edits"


@given(text=st.text(min_size=1, max_size=200), data=st.data())
def test_a_unique_slice_replaced_by_itself_is_no_change(text: str, data: st.DataObject) -> None:
    start = data.draw(st.integers(min_value=0, max_value=len(text)))
    end = data.draw(st.integers(min_value=start, max_value=len(text)))
    piece = text[start:end]
    occurrences = sum(1 for index in range(len(text) + 1) if text.startswith(piece, index))
    assume(occurrences == 1)
    assert apply_edits(text, [(piece, piece)]) == EditsRefused(
        problem=EditProblem.NO_CHANGE, edit_number=0
    )
