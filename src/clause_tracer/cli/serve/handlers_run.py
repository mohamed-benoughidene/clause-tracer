"""The run handlers: start, resume and Re-run (S12A-M3-T8).

Input:   the context of the request and its params.
Output:  `{"started": true}` once the run thread is started.
Effects: starts one run thread, which writes the review's steps.
"""

from collections.abc import Mapping

from clause_tracer.cli.commands import (
    _detector_for,
    _require_ai_client,
    prepare_send,
    sent_steps_for,
)
from clause_tracer.cli.engine import Engine, run_auto_delete
from clause_tracer.cli.env import CancelSwitch
from clause_tracer.cli.new_clause import recheck_new_clauses
from clause_tracer.cli.practice import refuse_practice
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.rerun import rerun_in
from clause_tracer.cli.rewrite import recheck_suggestions
from clause_tracer.cli.runner import check_steps, run_sent_review, run_steps
from clause_tracer.cli.serve.errors import ReviewRunning
from clause_tracer.cli.serve.handlers_draft import _parties
from clause_tracer.cli.serve.params import need_review_id
from clause_tracer.cli.serve.session import Context
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.cli.words import plain_words
from clause_tracer.core import (
    MatchOutcome,
    Playbook,
    PrivacyMode,
    ReviewId,
    ReviewNotFoundError,
    ReviewRow,
    ReviewStatus,
)
from clause_tracer.core.status_moves import PRIVATE_MODE_STATUSES

_RESUME_STATUSES = (ReviewStatus.INTERRUPTED, ReviewStatus.FAILED)


def _row(engine: Engine, review_id: ReviewId) -> ReviewRow:
    row = engine.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    return row


def _gate(context: Context, engine: Engine, row: ReviewRow) -> None:
    refuse_practice(row.review_id)
    steps = sent_steps_for(context.env, engine, row)
    _require_ai_client(context.env, engine, steps)


def _refuse_while_running(context: Context, review_id: ReviewId) -> None:
    """Refuse a second request for the review that runs now, before its status check."""

    session = context.session
    thread = session.run_thread
    if thread is not None and thread.is_alive() and session.run_review == review_id:
        raise ReviewRunning(review_id)


def _work(context: Context, review_id: ReviewId) -> object:
    """The run thread's work: run the sent review and report its status."""

    def work(engine: Engine, flag: CancelSwitch) -> ReviewStatus:
        row = _row(engine, review_id)
        steps = sent_steps_for(context.env, engine, row)
        _require_ai_client(context.env, engine, steps)
        check_steps(steps, engine.deps)
        engine.store.set_status(review_id, ReviewStatus.RUNNING, context.env.clock.now())
        result = run_sent_review(review_id, steps, engine.deps, flag)
        deleted = run_auto_delete(engine.store, engine.settings, context.env.clock, engine.logger)
        context.session.note_auto_deleted(deleted)
        return result.status

    return work


def _rerun_work(context: Context, review_id: ReviewId, planned: Mapping[str, object]) -> object:
    """The run thread's work for Re-run: the run, then the carried checks."""

    def work(engine: Engine, flag: CancelSwitch) -> ReviewStatus:
        row = _row(engine, review_id)
        steps = sent_steps_for(context.env, engine, row)
        _require_ai_client(context.env, engine, steps)
        check_steps(steps, engine.deps)
        engine.store.set_status(review_id, ReviewStatus.RUNNING, context.env.clock.now())
        result = run_sent_review(review_id, steps, engine.deps, flag)
        if result.status is ReviewStatus.READY_TO_CHECK:
            playbook = planned["playbook"]
            parties = planned["parties"]
            assert isinstance(playbook, Playbook)
            assert isinstance(parties, tuple)
            outputs = run_steps(review_id, steps, engine.deps, flag)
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
                detector=_detector_for(context.env, engine, review_id),
                cancel=flag,
            )
            recheck_suggestions(
                review_id=review_id,
                outputs=outputs,
                playbook=playbook,
                matches=matches,
                parties=parties,
                deps=engine.deps,
                detector=_detector_for(context.env, engine, review_id),
                cancel=flag,
            )
        deleted = run_auto_delete(engine.store, engine.settings, context.env.clock, engine.logger)
        context.session.note_auto_deleted(deleted)
        return result.status

    return work


def start_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Send a confirmed Draft, on the run thread."""

    review_id = need_review_id(params)
    _refuse_while_running(context, review_id)
    engine = context.engine
    row = _row(engine, review_id)
    prepare_send(context.env, engine, row)
    _gate(context, engine, row)
    context.session.start_run(review_id, _work(context, review_id))  # type: ignore[arg-type]
    return {"started": True}


def resume_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Carry on an interrupted or failed review, on the run thread."""

    review_id = need_review_id(params)
    _refuse_while_running(context, review_id)
    engine = context.engine
    row = _row(engine, review_id)
    if row.status not in _RESUME_STATUSES:
        raise CommandRefused(
            "not_interrupted",
            {"id": review_id, "status": plain_words("status", row.status.value, {})},
        )
    _gate(context, engine, row)
    context.session.start_run(review_id, _work(context, review_id))  # type: ignore[arg-type]
    return {"started": True}


def set_private_mode(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Set the private mode of a Draft or an interrupted review. Nothing is sent or started."""

    review_id = need_review_id(params)
    _refuse_while_running(context, review_id)
    private_mode = params.get("private_mode")
    if private_mode not in ("on", "off"):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "private_mode"})
    refuse_practice(review_id)
    engine = context.engine
    row = _row(engine, review_id)
    if row.status not in PRIVATE_MODE_STATUSES:
        raise CommandRefused(
            "not_a_draft",
            {"id": review_id, "status": plain_words("status", row.status.value, {})},
        )
    engine.store.set_privacy_mode(review_id, PrivacyMode(private_mode), context.env.clock.now())
    return {"private_mode": private_mode}


def rerun_review(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Run a ready review again on the playbook as it is now, on the run thread."""

    review_id = need_review_id(params)
    _refuse_while_running(context, review_id)
    parties = _parties(params, review_id)
    engine = context.engine
    # Gate first: a refused Re-run must not reset the checks or save a snapshot.
    _gate(context, engine, _row(engine, review_id))
    planned = rerun_in(context.env, engine, review_id, parties)
    context.session.start_run(
        review_id,
        _rerun_work(context, review_id, planned),  # type: ignore[arg-type]
    )
    return {"started": True}
