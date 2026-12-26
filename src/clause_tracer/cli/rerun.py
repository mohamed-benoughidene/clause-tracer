"""The `rerun` command and the carry rules of Spec 6.3 (S8-M7-T4).

Re-run takes a new snapshot of the playbook as it is now, keeps each
check whose position still sets the same levels, resets the decision and
the label of a changed position (its note stays), and keeps an orphaned
check as it is. Nothing is deleted. When the review has two parties or
more, it asks which one is the user's before the snapshot, and saves the
choice. The names and addresses never change there (Spec 4.2).
"""

import dataclasses
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import TextIO

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.commands import (
    LogFaults,
    _detector_for,
    _latest_parties,
    run_sent,
    save_parties,
    save_why_notes,
    screen_text,
    sent_steps_for,
)
from clause_tracer.cli.engine import Engine, open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.new_clause import recheck_new_clauses
from clause_tracer.cli.practice import refuse_practice
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.rewrite import recheck_suggestions
from clause_tracer.cli.runner import check_steps, run_steps
from clause_tracer.cli.words import plain_words
from clause_tracer.core import (
    MatchOutcome,
    Party,
    Playbook,
    PositionCheck,
    PositionId,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewNotFoundError,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    positions_same_levels,
    without_why_notes,
)

RERUN_STATUSES: frozenset[ReviewStatus] = frozenset(
    {ReviewStatus.READY_TO_CHECK, ReviewStatus.DONE}
)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CarryResult:
    """What Re-run does with each check of a review."""

    kept: tuple[PositionCheck, ...]
    reset: tuple[PositionCheck, ...]
    orphaned: tuple[PositionCheck, ...]


def carry_checks(
    old: Playbook,
    new: Playbook,
    checks: Sequence[PositionCheck],
    now: datetime,
) -> CarryResult:
    """Sort each check into kept, reset or orphaned (Spec 6.3).

    A check is kept when its position sets the same levels in both
    versions. A check of a changed position is reset: its decision and
    its label go, and its note stays. A check whose position is no longer
    in the new playbook is orphaned and returned unchanged. A check that
    the old playbook cannot confirm is reset, never kept.
    """

    old_positions = {position.id: position for position in old.positions}
    new_positions = {position.id: position for position in new.positions}
    kept: list[PositionCheck] = []
    reset: list[PositionCheck] = []
    orphaned: list[PositionCheck] = []
    for check in checks:
        new_position = new_positions.get(check.position_id)
        if new_position is None:
            orphaned.append(check)
            continue
        old_position = old_positions.get(check.position_id)
        if old_position is not None and positions_same_levels(old_position, new_position):
            kept.append(check)
        else:
            reset.append(dataclasses.replace(check, decision=None, your_label=None, changed_at=now))
    return CarryResult(kept=tuple(kept), reset=tuple(reset), orphaned=tuple(orphaned))


def rerun(env: CliEnv, *, review_id: ReviewId) -> ExitCode:
    """Run a sent review again on the playbook as it is now."""

    with open_engine(env) as engine, LogFaults(engine.logger) as faults:
        faults.review_id = review_id
        planned = rerun_in(env, engine, review_id, parties=None)
        row = planned["row"]
        assert isinstance(row, ReviewRow)
        playbook = planned["playbook"]
        assert isinstance(playbook, Playbook)
        parties = planned["parties"]
        assert isinstance(parties, tuple)
        result = run_sent(env, engine, row)
        if result is ExitCode.OK:
            flag = env.new_cancel_flag()
            outputs = run_steps(review_id, sent_steps_for(env, engine, row), engine.deps, flag)
            matches = outputs["match"]
            if not isinstance(matches, MatchOutcome):
                raise TypeError("the match step did not return its outcome")
            recheck_new_clauses(
                review_id=review_id,
                playbook=playbook,
                matches=matches,
                outputs=outputs,
                parties=parties,
                deps=engine.deps,
                detector=_detector_for(env, engine, review_id),
                cancel=flag,
            )
            recheck_suggestions(
                review_id=review_id,
                outputs=outputs,
                playbook=playbook,
                matches=matches,
                parties=parties,
                deps=engine.deps,
                detector=_detector_for(env, engine, review_id),
                cancel=flag,
            )
        return result


def rerun_in(
    env: CliEnv,
    engine: Engine,
    review_id: ReviewId,
    parties: tuple[Party, ...] | None,
) -> Mapping[str, object]:
    """The plan part of Re-run: checks, party, snapshot, carry and plan lines.

    Input:   the engine, the review, and the parties the window gives (None
             asks the terminal, as the command does).
    Output:  the row, the playbook, the parties and the carried checks.
    Raises:  the refusals of `rerun`.
    Effects: saves the party choice and the snapshot, resets checks, prints.
    """

    refuse_practice(review_id)
    row = engine.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    if row.status not in RERUN_STATUSES:
        raise CommandRefused(
            "not_ready_to_rerun",
            {
                "id": review_id,
                "status": plain_words("status", row.status.value, {}),
            },
        )
    current = engine.store.load_playbook(row.playbook_id)
    if current is None:
        raise CommandRefused("playbook_deleted", {"id": review_id})
    check_steps(sent_steps_for(env, engine, row), engine.deps)
    now = env.clock.now()
    if parties is None:
        stored = _latest_parties(engine.store, review_id)
        party_changed = _ask_party(env, engine.store, review_id, stored, current.side, now)
        chosen = _latest_parties(engine.store, review_id)
    else:
        save_parties(env, engine, review_id, parties)
        chosen = parties
        party_changed = True
    previous = _latest_snapshot(engine.store, review_id)
    _save_snapshot(engine.store, review_id, current, now)
    save_why_notes(
        engine.store,
        review_id,
        current,
        send_why_notes=engine.settings.send_why_notes,
        now=now,
    )
    carried = carry_checks(previous, current, engine.store.load_position_checks(review_id), now)
    for check in carried.reset:
        engine.store.save_position_check(check)
    _print_plan(
        env.stdout,
        engine.store,
        review_id,
        current,
        previous,
        carried,
        party_kept=not party_changed,
    )
    return {"row": row, "playbook": current, "parties": chosen, "carried": carried}


def _ask_party(
    env: CliEnv,
    store: ReviewStore,
    review_id: ReviewId,
    parties: tuple[Party, ...],
    side: str,
    now: datetime,
) -> bool:
    """Ask which party is the user's, and save it when it moves. True when it moved."""

    if len(parties) < 2:
        return False
    if env.stdout_is_terminal:
        for number, party in enumerate(parties, start=1):
            _line(
                env.stdout,
                plain_words("party_row", None, {"row": number, "name": screen_text(party.name)}),
            )
    chosen = next((index for index, party in enumerate(parties) if party.yours), 0)
    answer = env.read_line(
        plain_words(
            "ask_which_party",
            None,
            {"side": side, "name": screen_text(parties[chosen].name)},
        )
    )
    if answer is None or not answer.strip():
        return False
    typed = answer.strip()
    is_a_party_number = typed.isascii() and typed.isdigit() and 1 <= int(typed) <= len(parties)
    if not is_a_party_number:
        raise CommandRefused(
            "bad_party_number",
            {"id": review_id, "row": typed, "count": len(parties)},
        )
    number = int(typed) - 1
    if number == chosen:
        return False
    moved = tuple(
        dataclasses.replace(party, yours=index == number) for index, party in enumerate(parties)
    )
    store.save_raw(
        RawRecord(
            record_id=new_record_id(),
            schema_version=1,
            review_id=review_id,
            kind=RawKind.PARTY_DETAILS,
            payload=encode(moved),
            saved_at=now,
        )
    )
    store.mark_changed(review_id, now)
    return True


def _latest_snapshot(store: ReviewStore, review_id: ReviewId) -> Playbook:
    snapshots = store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
    if not snapshots:
        raise ValueError("a sent review has a playbook snapshot")
    return decode(snapshots[-1].payload, Playbook, part="playbook_snapshot")


def _save_snapshot(
    store: ReviewStore, review_id: ReviewId, playbook: Playbook, now: datetime
) -> None:
    store.save_raw(
        RawRecord(
            record_id=new_record_id(),
            schema_version=1,
            review_id=review_id,
            kind=RawKind.PLAYBOOK_SNAPSHOT,
            # No step reads a note, so the review keeps none.
            payload=encode(without_why_notes(playbook)),
            saved_at=now,
        )
    )


def _print_plan(
    stream: TextIO,
    store: ReviewStore,
    review_id: ReviewId,
    current: Playbook,
    previous: Playbook,
    carried: CarryResult,
    *,
    party_kept: bool,
) -> None:
    if party_kept:
        _line(stream, plain_words("rerun_party_kept", None, {}))
    for check in carried.reset:
        topic = _topic(current, check.position_id)
        _line(stream, plain_words("rerun_reset", None, {"position": screen_text(topic)}))
    for check in carried.orphaned:
        topic = _topic(previous, check.position_id)
        _line(stream, plain_words("rerun_orphan", None, {"position": screen_text(topic)}))


def _topic(playbook: Playbook, position_id: PositionId) -> str:
    for position in playbook.positions:
        if position.id == position_id:
            return position.topic
    return str(position_id)


def _line(stream: TextIO, text: str) -> None:
    stream.write(text + "\n")
    stream.flush()
