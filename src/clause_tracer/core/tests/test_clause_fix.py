"""The clause fix shape and its kind (S12A-M1-T4)."""

import dataclasses

import pytest

from clause_tracer.core import ClauseFix, ClauseFixKind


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
    assert [member.value for member in ClauseFixKind] == ["join", "split"]
