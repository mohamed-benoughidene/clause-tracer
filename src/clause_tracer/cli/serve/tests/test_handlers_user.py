"""Tests for the user-choice handlers: label, note and tick (S12A-M4-T2)."""

import io
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ServeRefusal
from clause_tracer.cli.serve.handlers_user import (
    keep_review,
    mark_read,
    mark_warning_read,
    rename_review,
    set_label,
    set_note,
    settle_status,
    undo_label,
)
from clause_tracer.cli.serve.handlers_view import get_review_view
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.core import (
    CheckDecision,
    ClauseTypes,
    FixedClock,
    Level,
    Playbook,
    PositionCheck,
    PositionId,
    RawKind,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    WrittenBy,
)


@contextmanager
def _ready(tmp_path: Path) -> Iterator[tuple[Context, ReviewId]]:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session), review_id


def _positions(context: Context, review_id: ReviewId) -> tuple[PositionId, ...]:
    snapshots = context.engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
    playbook = decode(snapshots[-1].payload, Playbook, part="playbook_snapshot")
    return tuple(position.id for position in playbook.positions)


def _not_covered_count(context: Context, review_id: ReviewId) -> int:
    record = context.engine.store.load_latest_derived(review_id, "types")
    assert record is not None
    return len(decode(record.output, ClauseTypes, part="derived").items)


def _checks(context: Context, review_id: ReviewId) -> tuple[PositionCheck, ...]:
    return context.engine.store.load_position_checks(review_id)


def _check(context: Context, review_id: ReviewId, position_id: PositionId) -> PositionCheck:
    return next(one for one in _checks(context, review_id) if one.position_id == position_id)


def _label_all(context: Context, review_id: ReviewId, positions: tuple[PositionId, ...]) -> None:
    for position_id in positions:
        set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": str(position_id),
                "decision": "looks_right",
            },
        )


def test_set_label_saves_the_decision(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        result = set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": str(position_id),
                "decision": "looks_right",
            },
        )
        check = _check(context, review_id, position_id)

    assert result["checked"] == 1
    assert check.decision is CheckDecision.LOOKS_RIGHT


def test_changed_needs_your_label(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        params = {
            "review_id": str(review_id),
            "position_id": str(position_id),
            "decision": "changed",
        }
        with pytest.raises(Fault) as missing:
            set_label(context, params)
        with pytest.raises(Fault) as extra:
            set_label(context, {**params, "decision": "looks_right", "your_label": "preferred"})

    assert missing.value.context == {"field": "your_label"}
    assert extra.value.context == {"field": "your_label"}


def test_set_label_keeps_the_note(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        set_note(
            context,
            {"review_id": str(review_id), "position_id": str(position_id), "note": "Ask Sam."},
        )
        set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": str(position_id),
                "decision": "ask_about_it",
            },
        )
        check = _check(context, review_id, position_id)

    assert check.note is not None
    assert check.note.text == "Ask Sam."


def test_undo_marks_the_position_unchecked_and_keeps_the_note(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        set_note(
            context,
            {"review_id": str(review_id), "position_id": str(position_id), "note": "Ask Sam."},
        )
        set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": str(position_id),
                "decision": "changed",
                "your_label": "acceptable",
            },
        )
        undo_label(context, {"review_id": str(review_id), "position_id": str(position_id)})
        check = _check(context, review_id, position_id)

    assert check.decision is None
    assert check.your_label is None
    assert check.note is not None


def test_set_note_keeps_the_decision(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": str(position_id),
                "decision": "does_not_matter",
            },
        )
        set_note(
            context,
            {"review_id": str(review_id), "position_id": str(position_id), "note": "Fine."},
        )
        check = _check(context, review_id, position_id)

    assert check.decision is CheckDecision.DOES_NOT_MATTER


def test_note_is_written_by_the_user(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        set_note(
            context,
            {"review_id": str(review_id), "position_id": str(position_id), "note": "Fine."},
        )
        check = _check(context, review_id, position_id)

    assert check.note is not None
    assert check.note.written_by is WrittenBy.USER


def test_long_note_is_refused(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        with pytest.raises(Fault) as raised:
            set_note(
                context,
                {
                    "review_id": str(review_id),
                    "position_id": str(position_id),
                    "note": "a" * 2_001,
                },
            )

    assert raised.value.code == FRAMING_BAD_PARAMS


def test_note_null_removes_it(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        set_note(
            context,
            {"review_id": str(review_id), "position_id": str(position_id), "note": "Fine."},
        )
        set_note(
            context,
            {"review_id": str(review_id), "position_id": str(position_id), "note": None},
        )
        check = _check(context, review_id, position_id)

    assert check.note is None


def test_checking_the_last_position_with_the_tick_makes_the_review_done(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        positions = _positions(context, review_id)
        mark_read(context, {"review_id": str(review_id), "read": True})
        for position_id in positions[:-1]:
            result = set_label(
                context,
                {
                    "review_id": str(review_id),
                    "position_id": str(position_id),
                    "decision": "looks_right",
                },
            )
        assert result["status"] == "ready_to_check"
        result = set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": str(positions[-1]),
                "decision": "looks_right",
            },
        )

    assert result["status"] == "done"
    assert result["checked"] == result["total"] == len(positions)


def test_checking_the_last_position_without_the_tick_leaves_it_ready(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        positions = _positions(context, review_id)
        assert _not_covered_count(context, review_id) > 0
        _label_all(context, review_id, positions)
        result = settle_status(context.engine, context.env, review_id)

    assert result is ReviewStatus.READY_TO_CHECK


def test_the_tick_after_the_last_check_makes_it_done(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        _label_all(context, review_id, _positions(context, review_id))
        result = mark_read(context, {"review_id": str(review_id), "read": True})

    assert result["status"] == "done"


def test_undo_of_a_done_review_makes_it_ready_to_check(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        positions = _positions(context, review_id)
        mark_read(context, {"review_id": str(review_id), "read": True})
        _label_all(context, review_id, positions)
        result = undo_label(
            context, {"review_id": str(review_id), "position_id": str(positions[0])}
        )

    assert result["status"] == "ready_to_check"


def test_untick_of_a_done_review_makes_it_ready_to_check(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        mark_read(context, {"review_id": str(review_id), "read": True})
        _label_all(context, review_id, _positions(context, review_id))
        result = mark_read(context, {"review_id": str(review_id), "read": False})

    assert result["status"] == "ready_to_check"


def test_untick_restarts_the_auto_delete_clock(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        mark_read(context, {"review_id": str(review_id), "read": True})
        clock = context.env.clock
        assert isinstance(clock, FixedClock)
        clock.advance(timedelta(days=2))
        mark_read(context, {"review_id": str(review_id), "read": False})
        row = context.engine.store.load_review(review_id)

    assert row is not None
    assert row.last_change == context.env.clock.now()


def test_a_label_of_a_running_review_is_refused(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        context.engine.store.set_status(review_id, ReviewStatus.RUNNING, context.env.clock.now())
        with pytest.raises(ServeRefusal) as raised:
            set_label(
                context,
                {
                    "review_id": str(review_id),
                    "position_id": str(_positions(context, review_id)[0]),
                    "decision": "looks_right",
                },
            )

    assert raised.value.code == "not_ready_to_check"


def test_unknown_position_is_32602(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id), pytest.raises(Fault) as raised:
        set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": "no-such-position",
                "decision": "looks_right",
            },
        )

    assert raised.value.code == FRAMING_BAD_PARAMS
    assert raised.value.context == {"field": "position_id"}


def test_repeat_of_set_label_changes_nothing_more(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        params = {
            "review_id": str(review_id),
            "position_id": str(position_id),
            "decision": "looks_right",
        }
        set_label(context, params)
        first = _checks(context, review_id)
        set_label(context, params)
        second = _checks(context, review_id)

    assert first == second


def test_every_label_request_restarts_the_clock(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        first, second = _positions(context, review_id)[:2]
        set_label(
            context,
            {"review_id": str(review_id), "position_id": str(first), "decision": "looks_right"},
        )
        clock = context.env.clock
        assert isinstance(clock, FixedClock)
        clock.advance(timedelta(days=1))
        set_label(
            context,
            {"review_id": str(review_id), "position_id": str(second), "decision": "looks_right"},
        )
        row = context.engine.store.load_review(review_id)

    assert row is not None
    assert row.last_change == context.env.clock.now()


@pytest.mark.parametrize(
    "status",
    [
        ReviewStatus.RUNNING,
        ReviewStatus.INTERRUPTED,
        ReviewStatus.FAILED,
        ReviewStatus.READY_TO_CHECK,
    ],
)
def test_keep_it_restarts_the_clock_in_any_status(tmp_path: Path, status: ReviewStatus) -> None:
    with _ready(tmp_path) as (context, review_id):
        store = context.engine.store
        for step in dict.fromkeys((ReviewStatus.RUNNING, status)):
            store.set_status(review_id, step, context.env.clock.now())
        clock = context.env.clock
        assert isinstance(clock, FixedClock)
        clock.advance(timedelta(days=28))
        answer = keep_review(context, {"review_id": str(review_id)})
        row = store.load_review(review_id)

    assert answer == {"days": 30}
    assert row is not None
    assert (row.status, row.last_change) == (status, clock.now())


def test_keep_it_for_a_deleted_review_says_so(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, _review_id), pytest.raises(ReviewNotFoundError):
        keep_review(context, {"review_id": "0" * 32})


def test_a_level_name_that_is_not_a_level_is_32602(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id), pytest.raises(Fault) as raised:
        set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": str(_positions(context, review_id)[0]),
                "decision": "changed",
                "your_label": "blue",
            },
        )

    assert raised.value.code == FRAMING_BAD_PARAMS


def test_a_changed_label_saves_your_label(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        position_id = _positions(context, review_id)[0]
        set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": str(position_id),
                "decision": "changed",
                "your_label": "walk_away",
            },
        )
        check = _check(context, review_id, position_id)

    assert check.your_label is Level.WALK_AWAY


def test_a_rename_trims_the_name_and_refuses_a_blank_or_long_one(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        answer = rename_review(
            context, {"review_id": str(review_id), "name": " Atlas \n retainer "}
        )
        for bad in ("  ", "x" * 201):
            with pytest.raises(Fault) as raised:
                rename_review(context, {"review_id": str(review_id), "name": bad})
            assert raised.value.code == FRAMING_BAD_PARAMS
        row = context.engine.store.load_review(review_id)

    assert answer == {"name": "Atlas retainer"}
    assert row is not None and row.name == "Atlas retainer"


def test_a_read_mark_is_kept_once_and_changes_no_status(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id):
        document = {"warning": "unloaded_document", "name": "Master Agreement"}
        for params in (document, document, {"warning": "unedited_starter"}):
            assert mark_warning_read(context, {"review_id": str(review_id), **params}) == {}
        view: Any = get_review_view(context, {"review_id": str(review_id)})["view"]
        row = context.engine.store.load_review(review_id)

    assert view["read_first"]["read"] == [document, {"warning": "unedited_starter", "name": None}]
    assert row is not None and row.status is ReviewStatus.READY_TO_CHECK


@pytest.mark.parametrize(
    "params",
    [
        {"warning": "other"},
        {"warning": "unloaded_document"},
        {"warning": "hidden_text", "name": "x"},
    ],
)
def test_a_warning_that_does_not_fit_is_32602(tmp_path: Path, params: dict[str, object]) -> None:
    with _ready(tmp_path) as (context, review_id), pytest.raises(Fault) as raised:
        mark_warning_read(context, {"review_id": str(review_id), **params})

    assert raised.value.code == FRAMING_BAD_PARAMS
