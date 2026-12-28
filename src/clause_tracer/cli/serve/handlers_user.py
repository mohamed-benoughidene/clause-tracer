"""The user-choice handlers: label, note, tick, name and Read mark (S12A-M4-T2).

Input:   the context of the request and its params.
Output:  `{"status", "checked", "total"}` for a label, a note or the tick;
         `{"name"}` for a rename; `{"days"}` for "Keep it"; `{}` for a Read mark.
Effects: saves a position check or the not-covered record, and can move a
         review between Ready to check and Done.
"""

from collections.abc import Mapping
from datetime import datetime

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.engine import Engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.playbook_file import MAX_NAME_CHARS
from clause_tracer.cli.practice import open_practice
from clause_tracer.cli.serve.errors import ServeRefusal
from clause_tracer.cli.serve.params import need_review_id, need_str, optional_str
from clause_tracer.cli.serve.session import Context
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.core import (
    CheckDecision,
    ClauseTypes,
    Level,
    NotCoveredRead,
    Playbook,
    PositionCheck,
    PositionId,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    ReviewStore,
    WarningKind,
    WarningRead,
    Wording,
    WrittenBy,
    checked_count,
    is_review_done,
)

_READY_OR_DONE = (ReviewStatus.READY_TO_CHECK, ReviewStatus.DONE)
_MAX_NOTE = 2_000


def _row_status(store: ReviewStore, review_id: ReviewId) -> ReviewStatus:
    row = store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    return row.status


def _positions(store: ReviewStore, review_id: ReviewId) -> tuple[PositionId, ...]:
    snapshots = store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
    if not snapshots:
        return ()
    playbook = decode(snapshots[-1].payload, Playbook, part="playbook_snapshot")
    return tuple(position.id for position in playbook.positions)


def _not_covered_count(store: ReviewStore, review_id: ReviewId) -> int:
    record = store.load_latest_derived(review_id, "types")
    if record is None:
        return 0
    return len(decode(record.output, ClauseTypes, part="derived").items)


def settle_status(engine: Engine, env: CliEnv, review_id: ReviewId) -> ReviewStatus:
    """Move a review to Done or back, by the Done rule, and return its status."""

    store = engine.store
    row = store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    positions = _positions(store, review_id)
    done = is_review_done(
        positions,
        store.load_position_checks(review_id),
        _not_covered_count(store, review_id),
        store.load_not_covered_read(review_id),
    )
    status = row.status
    if status is ReviewStatus.READY_TO_CHECK and done:
        status = ReviewStatus.DONE
    elif status is ReviewStatus.DONE and not done:
        status = ReviewStatus.READY_TO_CHECK
    else:
        return status
    store.set_status(review_id, status, env.clock.now())
    return status


def _refuse_unless_ready(store: ReviewStore, review_id: ReviewId) -> None:
    status = _row_status(store, review_id)
    if status not in _READY_OR_DONE:
        raise ServeRefusal(
            "not_ready_to_check", {"review_id": str(review_id), "status": status.value}
        )


def _known_position(positions: tuple[PositionId, ...], params: Mapping[str, object]) -> PositionId:
    position_id = PositionId(need_str(params, "position_id"))
    if position_id not in positions:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "position_id"})
    return position_id


def _stored_check(
    store: ReviewStore, review_id: ReviewId, position_id: PositionId, now: datetime
) -> PositionCheck:
    for check in store.load_position_checks(review_id):
        if check.position_id == position_id:
            return check
    return PositionCheck(
        review_id=review_id,
        position_id=position_id,
        schema_version=1,
        decision=None,
        your_label=None,
        note=None,
        changed_at=now,
    )


def _result(
    store: ReviewStore, review_id: ReviewId, positions: tuple[PositionId, ...], status: ReviewStatus
) -> dict[str, object]:
    checks = store.load_position_checks(review_id)
    return {
        "status": status.value,
        "checked": checked_count(positions, checks),
        "total": len(positions),
    }


def _finish(
    context: Context, review_id: ReviewId, positions: tuple[PositionId, ...]
) -> dict[str, object]:
    status = settle_status(context.engine, context.env, review_id)
    return _result(context.engine.store, review_id, positions, status)


def set_label(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Save the user's decision on one position."""

    review_id = need_review_id(params)
    store = context.engine.store
    _refuse_unless_ready(store, review_id)
    positions = _positions(store, review_id)
    position_id = _known_position(positions, params)
    raw_decision = need_str(params, "decision")
    try:
        decision = CheckDecision(raw_decision)
    except ValueError:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "decision"}) from None
    raw_label = params.get("your_label")
    if decision is CheckDecision.CHANGED:
        if not isinstance(raw_label, str):
            raise Fault(FRAMING_BAD_PARAMS, {"field": "your_label"})
        try:
            your_label: Level | None = Level(raw_label)
        except ValueError:
            raise Fault(FRAMING_BAD_PARAMS, {"field": "your_label"}) from None
    elif raw_label is not None:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "your_label"})
    else:
        your_label = None
    now: datetime = context.env.clock.now()
    stored = _stored_check(store, review_id, position_id, now)
    store.save_position_check(
        PositionCheck(
            review_id=review_id,
            position_id=position_id,
            schema_version=stored.schema_version,
            decision=decision,
            your_label=your_label,
            note=stored.note,
            changed_at=now,
        )
    )
    return _finish(context, review_id, positions)


def undo_label(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Set one position back to unchecked, and keep its note."""

    review_id = need_review_id(params)
    store = context.engine.store
    _refuse_unless_ready(store, review_id)
    positions = _positions(store, review_id)
    position_id = _known_position(positions, params)
    now: datetime = context.env.clock.now()
    stored = _stored_check(store, review_id, position_id, now)
    store.save_position_check(
        PositionCheck(
            review_id=review_id,
            position_id=position_id,
            schema_version=stored.schema_version,
            decision=None,
            your_label=None,
            note=stored.note,
            changed_at=now,
        )
    )
    return _finish(context, review_id, positions)


def set_note(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Save the user's note on one position, or remove it, and keep the decision."""

    review_id = need_review_id(params)
    store = context.engine.store
    _refuse_unless_ready(store, review_id)
    positions = _positions(store, review_id)
    position_id = _known_position(positions, params)
    raw_note = params.get("note")
    if raw_note is not None and not isinstance(raw_note, str):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "note"})
    if isinstance(raw_note, str) and len(raw_note) > _MAX_NOTE:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "note"})
    note = None if raw_note is None else Wording(text=raw_note, written_by=WrittenBy.USER)
    now: datetime = context.env.clock.now()
    stored = _stored_check(store, review_id, position_id, now)
    store.save_position_check(
        PositionCheck(
            review_id=review_id,
            position_id=position_id,
            schema_version=stored.schema_version,
            decision=stored.decision,
            your_label=stored.your_label,
            note=note,
            changed_at=now,
        )
    )
    return _finish(context, review_id, positions)


def mark_read(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Set or clear the tick "I've read the not-covered parts"."""

    review_id = need_review_id(params)
    store = context.engine.store
    _refuse_unless_ready(store, review_id)
    positions = _positions(store, review_id)
    read = params.get("read")
    if not isinstance(read, bool):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "read"})
    now: datetime = context.env.clock.now()
    if read:
        store.save_not_covered_read(
            NotCoveredRead(
                review_id=review_id,
                schema_version=1,
                count=_not_covered_count(store, review_id),
                changed_at=now,
            )
        )
    else:
        store.delete_not_covered_read(review_id)
        store.mark_changed(review_id, now)
    return _finish(context, review_id, positions)


def rename_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Give one review a new name, in any status."""

    review_id = need_review_id(params)
    name = " ".join(need_str(params, "name").split())
    if name == "" or len(name) > MAX_NAME_CHARS:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "name"})
    context.engine.store.set_name(review_id, name, context.env.clock.now())
    return {"name": name}


def keep_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Restart the auto-delete clock of one review, in any status, and give the days it has now."""

    context.engine.store.mark_changed(need_review_id(params), context.env.clock.now())
    return {"days": context.engine.settings.auto_delete_days}


def load_warning_reads(store: ReviewStore, review_id: ReviewId) -> tuple[WarningRead, ...]:
    """Every warning that the user marked as read, in order."""

    return tuple(
        decode(record.payload, WarningRead, part="warning_read")
        for record in store.load_raw(review_id, RawKind.WARNING_READ)
    )


def mark_warning_read(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Keep the "Read" mark of one warning. A second mark saves nothing."""

    review_id = need_review_id(params)
    store = context.engine.store
    _refuse_unless_ready(store, review_id)
    try:
        read = WarningRead(
            kind=WarningKind(need_str(params, "warning")), name=optional_str(params, "name")
        )
    except ValueError:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "warning"}) from None
    if read in load_warning_reads(store, review_id):
        return {}
    now: datetime = context.env.clock.now()
    store.save_raw(
        RawRecord(
            record_id=new_record_id(),
            schema_version=1,
            review_id=review_id,
            kind=RawKind.WARNING_READ,
            payload=encode(read),
            saved_at=now,
        )
    )
    store.mark_changed(review_id, now)
    return {}


def open_practice_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """The practice review, made from its ready-made results the first time."""

    now = context.env.clock.now()
    return {"review_id": str(open_practice(context.engine.store, now, new_record_id))}
