"""The writing handlers: clause rewrite, suggestion discard, message and report.

Input:   the context of the request and its params.
Output:  one result object for each handler.
Effects: AI calls for a rewrite, and saved suggestions or message state.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass

from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.commands import _detector_for, _latest_parties, require_ai, sent_steps_for
from clause_tracer.cli.review_parts import (
    ReviewParts,
    load_review_parts,
    match_outcome,
)
from clause_tracer.cli.rewrite import (
    NotAllowed,
    SuggestionSaved,
    recheck_suggestions,
    rewrite_with_ai,
)
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.serve.errors import ReviewRunning, ServeRefusal
from clause_tracer.cli.serve.handlers_user import settle_status
from clause_tracer.cli.serve.params import need_review_id, need_str, optional_str
from clause_tracer.cli.serve.session import Context
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.core import (
    ClauseId,
    Level,
    MatchOutcome,
    Party,
    PositionId,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    canonical_json_bytes,
)

_MAX_INSTRUCTION = 1_000


def _to_json(value: object) -> object:
    """One shape as its JSON value."""

    return json.loads(canonical_json_bytes(value))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Gathered:
    """The stored pieces that one rewrite reads."""

    outputs: Mapping[str, object]
    parts: ReviewParts
    matches: MatchOutcome
    levels: Mapping[PositionId, Level]
    parties: tuple[Party, ...]


def _gather(context: Context, review_id: ReviewId) -> _Gathered:
    engine = context.engine
    store = engine.store
    row = store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    steps = sent_steps_for(context.env, engine, row)
    outputs = run_steps(review_id, steps, engine.deps, context.env.new_cancel_flag())
    parts = load_review_parts(store, review_id)
    if parts is None:
        raise ServeRefusal(
            "not_ready_to_check", {"review_id": str(review_id), "status": row.status.value}
        )
    return _Gathered(
        outputs=outputs,
        parts=parts,
        matches=match_outcome(outputs),
        levels={label.position_id: label.level for label in parts.labels},
        parties=_latest_parties(store, review_id),
    )


def rewrite_clause(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Rewrite one clause with the AI, and save the checked suggestion."""

    review_id = need_review_id(params)
    clause_id = ClauseId(need_str(params, "clause_id"))
    instruction = optional_str(params, "instruction")
    if instruction is not None and len(instruction) > _MAX_INSTRUCTION:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "instruction"})
    store = context.engine.store
    row = store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    if row.status is ReviewStatus.RUNNING:
        raise ReviewRunning(review_id)
    require_ai(context.env, context.engine)
    gathered = _gather(context, review_id)
    detector = _detector_for(context.env, context.engine, review_id)
    flag = CancelFlag()
    context.session.request_flag = flag
    context.session.request_review = review_id
    try:
        result = rewrite_with_ai(
            review_id=review_id,
            clause_id=clause_id,
            instruction=instruction,
            outputs=gathered.outputs,
            playbook=gathered.parts.playbook,
            matches=gathered.matches,
            levels=gathered.levels,
            parties=gathered.parties,
            deps=context.engine.deps,
            detector=detector,
            cancel=flag,
        )
        if isinstance(result, SuggestionSaved):
            recheck_suggestions(
                review_id=review_id,
                outputs=gathered.outputs,
                playbook=gathered.parts.playbook,
                matches=gathered.matches,
                parties=gathered.parties,
                deps=context.engine.deps,
                detector=detector,
                cancel=flag,
            )
            settle_status(context.engine, context.env, review_id)
            return {"result": "saved", "suggestion": _to_json(result.suggestion)}
        if isinstance(result, NotAllowed):
            return {"result": "not_allowed", "reason": result.reason.value}
        return {"result": "needs_confirmation", "count": len(result.items)}
    finally:
        context.session.request_flag = None
        context.session.request_review = None


def discard_suggestion(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Remove the saved suggestion of one clause; a missing one is not an error."""

    review_id = need_review_id(params)
    clause_id = ClauseId(need_str(params, "clause_id"))
    if context.engine.store.load_review(review_id) is None:
        raise ReviewNotFoundError({"review_id": review_id})
    context.engine.store.delete_suggestion(review_id, clause_id)
    return {}
