"""Tests for the user state shapes: a suggestion and the saved message (stage 11, M1)."""

import dataclasses
from datetime import UTC, datetime

import pytest

from clause_tracer.core import (
    Level,
    MessageState,
    NewClause,
    NotCoveredRead,
    PositionId,
    Suggestion,
    SuggestionFlag,
    SuggestionLevel,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.core.tests.shapes_for_tests import (
    make_message_state,
    make_new_clause,
    make_not_covered_read,
    make_suggestion,
)

CHANGED_AT = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)


def _suggestion(**changes: object) -> Suggestion:
    return dataclasses.replace(make_suggestion("r1", "c1", CHANGED_AT), **changes)  # type: ignore[arg-type]


def _message(**changes: object) -> MessageState:
    return dataclasses.replace(make_message_state("r1", CHANGED_AT), **changes)  # type: ignore[arg-type]


def test_suggestion_builds() -> None:
    assert _suggestion().after.text == "Payment is due in 30 days."


def test_suggestion_without_instruction_builds() -> None:
    assert _suggestion(instruction=None).instruction is None


def test_instruction_by_ai_raises() -> None:
    with pytest.raises(ValueError, match="an instruction is written by the user"):
        _suggestion(instruction=Wording(text="Make it 30 days.", written_by=WrittenBy.AI))


def test_rewrite_by_code_raises() -> None:
    with pytest.raises(ValueError, match="a rewrite is written by the AI or the user"):
        _suggestion(after=Wording(text="Payment is due in 30 days.", written_by=WrittenBy.CODE))


def test_unsure_without_flags_raises() -> None:
    with pytest.raises(ValueError, match="an unsure suggestion names at least one flag"):
        _suggestion(state=SuggestionState.UNSURE, flags=())


def test_unsure_with_a_flag_builds() -> None:
    suggestion = _suggestion(state=SuggestionState.UNSURE, flags=(SuggestionFlag.TERM_DROPPED,))
    assert suggestion.flags == (SuggestionFlag.TERM_DROPPED,)


def test_flag_on_a_checked_suggestion_raises() -> None:
    with pytest.raises(ValueError, match="only an unsure suggestion has flags"):
        _suggestion(state=SuggestionState.CHECKED, flags=(SuggestionFlag.TERM_DROPPED,))


def test_flag_on_a_not_rechecked_suggestion_raises() -> None:
    with pytest.raises(ValueError, match="only an unsure suggestion has flags"):
        _suggestion(
            state=SuggestionState.NOT_RECHECKED,
            levels=(),
            flags=(SuggestionFlag.TERM_DROPPED,),
        )


def test_unsorted_affected_raises() -> None:
    with pytest.raises(ValueError, match="affected must be sorted, with no repeat"):
        _suggestion(affected=(PositionId("p2"), PositionId("p1")), levels=())


def test_repeated_affected_raises() -> None:
    with pytest.raises(ValueError, match="affected must be sorted, with no repeat"):
        _suggestion(affected=(PositionId("p1"), PositionId("p1")), levels=())


def test_levels_in_another_order_raise() -> None:
    with pytest.raises(ValueError, match="levels must name the affected positions in order"):
        _suggestion(
            affected=(PositionId("p1"), PositionId("p2")),
            levels=(
                SuggestionLevel(position_id=PositionId("p2"), level=Level.PREFERRED),
                SuggestionLevel(position_id=PositionId("p1"), level=Level.PREFERRED),
            ),
        )


def test_levels_on_a_not_rechecked_suggestion_raise() -> None:
    with pytest.raises(ValueError, match="a suggestion not re-checked has no levels"):
        _suggestion(state=SuggestionState.NOT_RECHECKED)


def test_a_suggestion_with_no_levels_builds() -> None:
    assert _suggestion(levels=()).levels == ()


def test_message_state_builds() -> None:
    assert _message().ticked == ("p1",)


def test_unsorted_ticks_raise() -> None:
    with pytest.raises(ValueError, match="ticked must be sorted, with no repeat"):
        _message(ticked=("p2", "p1"))


def test_repeated_tick_raises() -> None:
    with pytest.raises(ValueError, match="ticked must be sorted, with no repeat"):
        _message(ticked=("p1", "p1"))


def test_original_by_the_user_raises() -> None:
    with pytest.raises(ValueError, match="the original message is written by code"):
        _message(original=Wording(text="Hello.", written_by=WrittenBy.USER))


def test_short_digest_raises() -> None:
    with pytest.raises(ValueError, match="labels_digest must be 64 lower-case hex characters"):
        _message(labels_digest="0" * 63)


def test_upper_case_digest_raises() -> None:
    with pytest.raises(ValueError, match="labels_digest must be 64 lower-case hex characters"):
        _message(labels_digest="A" * 64)


def test_shapes_are_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        _suggestion().state = SuggestionState.UNSURE  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        _message().text = Wording(text="Bye.", written_by=WrittenBy.CODE)  # type: ignore[misc]


def _not_covered(**changes: object) -> NotCoveredRead:
    return dataclasses.replace(
        make_not_covered_read("r1", CHANGED_AT),
        **changes,  # type: ignore[arg-type]
    )


def test_not_covered_read_builds() -> None:
    assert _not_covered().count == 37


def test_zero_count_builds() -> None:
    assert _not_covered(count=0).count == 0


def test_negative_count_raises() -> None:
    with pytest.raises(ValueError, match="count must be 0 or more"):
        _not_covered(count=-1)


def test_not_covered_read_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        _not_covered().count = 1  # type: ignore[misc]


def _new_clause(**changes: object) -> NewClause:
    return dataclasses.replace(make_new_clause("r1", "p1", CHANGED_AT), **changes)  # type: ignore[arg-type]


def test_new_clause_builds() -> None:
    assert _new_clause().position_id == PositionId("p1")


def test_new_clause_instruction_must_be_written_by_the_user() -> None:
    with pytest.raises(ValueError):
        _new_clause(instruction=Wording(text="Add a term.", written_by=WrittenBy.AI))


def test_new_clause_is_not_written_by_code() -> None:
    with pytest.raises(ValueError):
        _new_clause(after=Wording(text="Payment is due.", written_by=WrittenBy.CODE))


def test_unsure_new_clause_names_a_flag() -> None:
    with pytest.raises(ValueError):
        _new_clause(state=SuggestionState.UNSURE, flags=())


def test_flag_on_a_checked_new_clause_raises() -> None:
    with pytest.raises(ValueError):
        _new_clause(flags=(SuggestionFlag.NOT_MISSING,))


def test_not_missing_is_a_flag_of_an_unsure_new_clause() -> None:
    clause = _new_clause(state=SuggestionState.UNSURE, flags=(SuggestionFlag.NOT_MISSING,))
    assert clause.flags == (SuggestionFlag.NOT_MISSING,)
    assert SuggestionFlag.NOT_MISSING.value == "not_missing"


def test_a_new_clause_not_rechecked_has_no_level() -> None:
    with pytest.raises(ValueError):
        _new_clause(state=SuggestionState.NOT_RECHECKED, level=Level.PREFERRED)
