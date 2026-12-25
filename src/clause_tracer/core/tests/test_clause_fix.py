"""The clause fix shape and its kind (S12A-M1-T4)."""

import dataclasses

import pytest

from clause_tracer.core import ClauseFix, ClauseFixKind, fixes_in_force


def test_join_builds() -> None:
    assert ClauseFix(kind=ClauseFixKind.JOIN, offset=120).offset == 120


def test_split_builds() -> None:
    assert ClauseFix(kind=ClauseFixKind.SPLIT, offset=45).kind is ClauseFixKind.SPLIT


def test_offset_zero_raises() -> None:
    with pytest.raises(ValueError, match="offset must be 1 or more"):
        ClauseFix(kind=ClauseFixKind.JOIN, offset=0)


def test_negative_offset_raises() -> None:
    with pytest.raises(ValueError, match="offset must be 1 or more"):
        ClauseFix(kind=ClauseFixKind.SPLIT, offset=-5)


def test_fix_is_frozen() -> None:
    fix = ClauseFix(kind=ClauseFixKind.JOIN, offset=1)
    with pytest.raises(dataclasses.FrozenInstanceError):
        fix.offset = 2  # type: ignore[misc]


def test_kind_values() -> None:
    assert [member.value for member in ClauseFixKind] == ["join", "split", "move", "undo"]


def _fix(kind: ClauseFixKind, offset: int) -> ClauseFix:
    return ClauseFix(kind=kind, offset=offset)


def test_undo_takes_back_the_last_fix() -> None:
    join = _fix(ClauseFixKind.JOIN, 5)
    split = _fix(ClauseFixKind.SPLIT, 9)

    assert fixes_in_force((join, split)) == (join, split)
    assert fixes_in_force((join, split, _fix(ClauseFixKind.UNDO, 9))) == (join,)
    both = (join, split, _fix(ClauseFixKind.UNDO, 9), _fix(ClauseFixKind.UNDO, 5))
    assert fixes_in_force(both) == ()


@pytest.mark.parametrize("offset", [5, 7])
def test_undo_of_another_fix_raises(offset: int) -> None:
    fixes = (_fix(ClauseFixKind.JOIN, 5), _fix(ClauseFixKind.SPLIT, 9))

    with pytest.raises(ValueError, match="does not match the last fix"):
        fixes_in_force((*fixes, _fix(ClauseFixKind.UNDO, offset)))


def test_undo_with_no_fix_raises() -> None:
    with pytest.raises(ValueError, match="does not match the last fix"):
        fixes_in_force((_fix(ClauseFixKind.UNDO, 5),))
