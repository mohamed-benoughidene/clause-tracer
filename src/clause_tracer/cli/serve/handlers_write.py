"""The writing handlers: clause rewrite, suggestions, message and report.

Input:   the context of the request and its params.
Output:  one result object for each handler.
Effects: AI calls for a rewrite, and saved suggestions or message state.
"""

import dataclasses
import json
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import clause_tracer.outputs
from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.ask_items import ask_items
from clause_tracer.cli.commands import (
    _detector_for,
    _latest_parties,
    ai_is_ready,
    require_ai,
    sent_steps_for,
)
from clause_tracer.cli.message_items import message_items
from clause_tracer.cli.message_names import first_names
from clause_tracer.cli.message_rewrite import (
    MessageNotAllowed,
    MessageRewriteFailed,
    MessageRewritten,
    rewrite_message_with_ai,
)
from clause_tracer.cli.message_state import (
    build_message_state,
    edit_message_text,
    labels_changed,
)
from clause_tracer.cli.new_clause import NewClauseSaved, edit_new_clause, write_new_clause
from clause_tracer.cli.practice import is_practice, refuse_practice
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.report_command import build_report_file
from clause_tracer.cli.review_parts import (
    ReviewParts,
    load_review_parts,
    match_outcome,
)
from clause_tracer.cli.rewrite import (
    NotAllowed,
    SuggestionSaved,
    check_wording,
    rewrite_with_ai,
    typed_suggestion,
)
from clause_tracer.cli.rewrite_gate import GateNeedsConfirmation
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.serve.errors import ReviewRunning, ServeRefusal
from clause_tracer.cli.serve.handlers_user import settle_status
from clause_tracer.cli.serve.params import need_review_id, need_str, optional_str
from clause_tracer.cli.serve.session import Context
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.core import (
    AiReply,
    AiRequest,
    ClauseId,
    Level,
    MatchOutcome,
    MessageState,
    ModelServiceError,
    Party,
    PositionId,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    SuggestionState,
    Tone,
    canonical_json_bytes,
)
from clause_tracer.outputs import (
    AskItem,
    AskKind,
    MessageTemplates,
    item_key,
    load_message_templates,
)

_MAX_INSTRUCTION = 1_000
_MAX_SUGGESTION = 20_000
_MAX_MESSAGE = 50_000
TEMPLATES_FILE = Path(clause_tracer.outputs.__file__).parent / "templates" / "message.toml"
_UNSET: object = object()
MessageRewriteOutcome = (
    MessageRewritten | MessageNotAllowed | MessageRewriteFailed | GateNeedsConfirmation
)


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


class _SavedOnlyClient:
    """Stands in for the AI service while the saved steps are read.

    A saved step needs no call. A step that is not saved any more would need one,
    so this refuses it: the review was changed since its last run, and a rewrite
    must not send it again (Spec 8.1).
    """

    def complete(self, request: AiRequest) -> AiReply:
        raise CommandRefused("review_outdated", {})


def _gather(context: Context, review_id: ReviewId) -> _Gathered:
    engine = context.engine
    # Always the refusing client, even when a live client is wired: a rewrite never sends a step.
    deps = dataclasses.replace(engine.deps, ai_client=_SavedOnlyClient())
    engine = dataclasses.replace(engine, deps=deps)
    store = engine.store
    row = store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    if row.status not in (ReviewStatus.READY_TO_CHECK, ReviewStatus.DONE):
        # Never run the sent steps (and their AI calls) for a review that is not ready.
        raise ServeRefusal(
            "not_ready_to_check", {"review_id": str(review_id), "status": row.status.value}
        )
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


def _confirmed(params: Mapping[str, object]) -> frozenset[str]:
    """The new personal items that the user confirmed, as typed."""

    value = params.get("confirmed", [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "confirmed"})
    return frozenset(value)


def _new_items(gate: GateNeedsConfirmation | None) -> list[dict[str, str]]:
    """Each new personal item with its kind, for the window that asks the user."""

    if gate is None:
        return []
    pairs = zip(gate.texts, gate.items, strict=True)
    kind_of = {text: item.kind.value for text, item in pairs}
    return [{"text": text, "kind": kind} for text, kind in kind_of.items()]


def _keep_pending(context: Context, result: SuggestionSaved) -> Mapping[str, object]:
    """Hold the checked suggestion until the user takes it, and answer with it."""

    context.session.pending_suggestion = result.suggestion
    return {
        "result": "rewritten",
        "suggestion": _to_json(result.suggestion),
        "new_items": _new_items(result.new_items),
    }


@contextmanager
def _cancellable(context: Context, review_id: ReviewId) -> Iterator[CancelFlag]:
    """A cancel flag that the `cancel` request of this review can set."""

    flag = CancelFlag()
    context.session.request_flag = flag
    context.session.request_review = review_id
    try:
        yield flag
    finally:
        context.session.request_flag = None
        context.session.request_review = None


def _refuse_while_running(context: Context, review_id: ReviewId) -> None:
    row = context.engine.store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    if row.status is ReviewStatus.RUNNING:
        raise ReviewRunning(review_id)


def rewrite_clause(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Rewrite one clause with the AI. Nothing is saved until `use_suggestion`."""

    review_id = need_review_id(params)
    clause_id = ClauseId(need_str(params, "clause_id"))
    instruction = optional_str(params, "instruction")
    if instruction is not None and len(instruction) > _MAX_INSTRUCTION:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "instruction"})
    confirmed = _confirmed(params)
    _refuse_while_running(context, review_id)
    refuse_practice(review_id)
    require_ai(context.env, context.engine)
    # The flag is held before the saved steps are read, so a cancel that comes early is not lost.
    with _cancellable(context, review_id) as flag:
        gathered = _gather(context, review_id)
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
            detector=_detector_for(context.env, context.engine, review_id),
            cancel=flag,
            confirmed=confirmed,
            save=False,
        )
    if isinstance(result, SuggestionSaved):
        return _keep_pending(context, result)
    context.session.pending_suggestion = None
    if isinstance(result, NotAllowed):
        return {"result": "not_allowed", "reason": result.reason.value}
    return {"result": "needs_confirmation", "new_items": _new_items(result)}


def edit_suggestion(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Check a wording that the user typed. Nothing is saved until `use_suggestion`.

    When the AI cannot be used, or its call fails, the wording is not re-checked.
    """

    review_id = need_review_id(params)
    clause_id = ClauseId(need_str(params, "clause_id"))
    text = need_str(params, "text")
    if text.strip() == "" or len(text) > _MAX_SUGGESTION:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "text"})
    confirmed = _confirmed(params)
    _refuse_while_running(context, review_id)
    with _cancellable(context, review_id) as flag:
        return _check_typed_wording(context, review_id, clause_id, text, confirmed, flag)


def _check_typed_wording(
    context: Context,
    review_id: ReviewId,
    clause_id: ClauseId,
    text: str,
    confirmed: frozenset[str],
    flag: CancelFlag,
) -> Mapping[str, object]:
    gathered = _gather(context, review_id)
    pending = context.session.pending_suggestion
    known = [
        one
        for one in (pending, *context.engine.store.load_suggestions(review_id))
        if one is not None and one.review_id == review_id and one.clause_id == clause_id
    ]
    typed = typed_suggestion(
        review_id=review_id,
        clause_id=clause_id,
        text=text,
        known=known,
        outputs=gathered.outputs,
        deps=context.engine.deps,
    )
    if isinstance(typed, NotAllowed):
        return {"result": "not_allowed", "reason": typed.reason.value}
    if typed.state is not SuggestionState.NOT_RECHECKED:
        return _keep_pending(context, SuggestionSaved(suggestion=typed))
    check = partial(
        check_wording,
        typed,
        outputs=gathered.outputs,
        playbook=gathered.parts.playbook,
        matches=gathered.matches,
        parties=gathered.parties,
        deps=context.engine.deps,
        detector=_detector_for(context.env, context.engine, review_id),
        cancel=flag,
        confirmed=confirmed,
    )
    try:
        can_ask = ai_is_ready(context.env, context.engine) and not is_practice(review_id)
        result = check(ask=can_ask)
    except ModelServiceError:
        # The user typed this wording, so a failed call must not lose it.
        result = check(ask=False)
    return _keep_pending(context, result)


def use_suggestion(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Save the suggestion that the last rewrite or edit of this clause made."""

    review_id = need_review_id(params)
    clause_id = ClauseId(need_str(params, "clause_id"))
    _refuse_while_running(context, review_id)
    pending = context.session.pending_suggestion
    is_this_one = (
        pending is not None and pending.review_id == review_id and pending.clause_id == clause_id
    )
    if pending is None or not is_this_one:
        raise ServeRefusal("suggestion_gone", {"review_id": str(review_id)})
    context.session.pending_suggestion = None
    taken = dataclasses.replace(pending, changed_at=context.env.clock.now())
    context.engine.store.save_suggestion(taken)
    settle_status(context.engine, context.env, review_id)
    return {"suggestion": _to_json(taken)}


def discard_suggestion(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Remove the saved suggestion of one clause; a missing one is not an error."""

    review_id = need_review_id(params)
    clause_id = ClauseId(need_str(params, "clause_id"))
    if context.engine.store.load_review(review_id) is None:
        raise ReviewNotFoundError({"review_id": review_id})
    context.engine.store.delete_suggestion(review_id, clause_id)
    return {}


def _keep_new_clause_pending(context: Context, result: NewClauseSaved) -> Mapping[str, object]:
    """Hold the checked new clause until the user takes it, and answer with it."""

    context.session.pending_new_clause = result.clause
    return {
        "result": "rewritten",
        "new_clause": _to_json(result.clause),
        "new_items": _new_items(result.new_items),
    }


def write_new_clause_request(
    context: Context, params: Mapping[str, object]
) -> Mapping[str, object]:
    """Write a new clause for a missing position with the AI. Nothing is saved until it is used."""

    review_id = need_review_id(params)
    position_id = PositionId(need_str(params, "position_id"))
    instruction = optional_str(params, "instruction")
    if instruction is not None and len(instruction) > _MAX_INSTRUCTION:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "instruction"})
    confirmed = _confirmed(params)
    _refuse_while_running(context, review_id)
    refuse_practice(review_id)
    require_ai(context.env, context.engine)
    with _cancellable(context, review_id) as flag:
        gathered = _gather(context, review_id)
        result = write_new_clause(
            review_id=review_id,
            position_id=position_id,
            instruction=instruction,
            outputs=gathered.outputs,
            playbook=gathered.parts.playbook,
            matches=gathered.matches,
            levels=gathered.levels,
            parties=gathered.parties,
            deps=context.engine.deps,
            detector=_detector_for(context.env, context.engine, review_id),
            cancel=flag,
            confirmed=confirmed,
            save=False,
        )
    if isinstance(result, NewClauseSaved):
        return _keep_new_clause_pending(context, result)
    context.session.pending_new_clause = None
    if isinstance(result, NotAllowed):
        return {"result": "not_allowed", "reason": result.reason.value}
    return {"result": "needs_confirmation", "new_items": _new_items(result)}


def edit_new_clause_request(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Check a new clause that the user typed. Nothing is saved until `use_new_clause`.

    When the AI cannot be used, or its call fails, the clause is kept as not re-checked.
    """

    review_id = need_review_id(params)
    position_id = PositionId(need_str(params, "position_id"))
    text = need_str(params, "text")
    if text.strip() == "" or len(text) > _MAX_SUGGESTION:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "text"})
    confirmed = _confirmed(params)
    _refuse_while_running(context, review_id)
    with _cancellable(context, review_id) as flag:
        gathered = _gather(context, review_id)
        detector = _detector_for(context.env, context.engine, review_id)
        can_ask = ai_is_ready(context.env, context.engine) and not is_practice(review_id)

        # The pending and the saved clauses of this position: unchanged AI wording stays AI's.
        pending = context.session.pending_new_clause
        known = tuple(
            one
            for one in (pending, *context.engine.store.load_new_clauses(review_id))
            if one is not None and one.position_id == position_id
        )

        def check(*, ask: bool) -> NewClauseSaved | NotAllowed | GateNeedsConfirmation:
            return edit_new_clause(
                review_id=review_id,
                position_id=position_id,
                text=text,
                outputs=gathered.outputs,
                playbook=gathered.parts.playbook,
                matches=gathered.matches,
                parties=gathered.parties,
                deps=context.engine.deps,
                detector=detector,
                cancel=flag,
                can_ask=ask,
                confirmed=confirmed,
                save=False,
                known=known,
            )

        try:
            result = check(ask=can_ask)
        except ModelServiceError:
            # The user typed this clause, so a failed call must not lose it.
            result = check(ask=False)
    if isinstance(result, NewClauseSaved):
        return _keep_new_clause_pending(context, result)
    context.session.pending_new_clause = None
    if isinstance(result, NotAllowed):
        return {"result": "not_allowed", "reason": result.reason.value}
    return {"result": "needs_confirmation", "new_items": _new_items(result)}


def use_new_clause(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Save the new clause that the last write or edit of this position made."""

    review_id = need_review_id(params)
    position_id = PositionId(need_str(params, "position_id"))
    _refuse_while_running(context, review_id)
    pending = context.session.pending_new_clause
    is_this_one = (
        pending is not None
        and pending.review_id == review_id
        and pending.position_id == position_id
    )
    if pending is None or not is_this_one:
        raise ServeRefusal("new_clause_gone", {"review_id": str(review_id)})
    context.session.pending_new_clause = None
    taken = dataclasses.replace(pending, changed_at=context.env.clock.now())
    context.engine.store.save_new_clause(taken)
    return {"new_clause": _to_json(taken)}


def discard_new_clause(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Remove the saved new clause of one position; a missing one is not an error."""

    review_id = need_review_id(params)
    position_id = PositionId(need_str(params, "position_id"))
    if context.engine.store.load_review(review_id) is None:
        raise ReviewNotFoundError({"review_id": review_id})
    context.engine.store.delete_new_clause(review_id, position_id)
    return {}


def _templates() -> MessageTemplates:
    return load_message_templates(TEMPLATES_FILE)


def _ready_parts(context: Context, review_id: ReviewId) -> ReviewParts:
    store = context.engine.store
    row = store.load_review(review_id)
    if row is None:
        raise ReviewNotFoundError({"review_id": review_id})
    if row.status not in (ReviewStatus.READY_TO_CHECK, ReviewStatus.DONE):
        raise ServeRefusal(
            "not_ready_to_check", {"review_id": str(review_id), "status": row.status.value}
        )
    parts = load_review_parts(store, review_id)
    if parts is None:
        raise ServeRefusal(
            "not_ready_to_check", {"review_id": str(review_id), "status": row.status.value}
        )
    return parts


def _checklist(
    context: Context, parts: ReviewParts
) -> tuple[tuple[AskItem, ...], tuple[AskItem, ...]]:
    store = context.engine.store
    label_items = ask_items(inputs=parts.inputs, labels=parts.labels, clauses=parts.clauses)
    items = message_items(
        label_items=label_items,
        suggestions=store.load_suggestions(parts.row.review_id),
        clauses=parts.clauses,
        text_of=lambda text: text,
        new_clauses=store.load_new_clauses(parts.row.review_id),
    )
    return label_items, items


def _ticks(params: Mapping[str, object]) -> frozenset[str] | None:
    value = params.get("ticks")
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(tick, str) for tick in value):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "ticks"})
    return frozenset(value)


def _tone(params: Mapping[str, object], fallback: Tone) -> Tone:
    value = params.get("tone")
    if value is None:
        return fallback
    if not isinstance(value, str):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "tone"})
    try:
        return Tone(value)
    except ValueError:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "tone"}) from None


def _message_json(state: MessageState) -> dict[str, object]:
    value = _to_json(state)
    assert isinstance(value, dict)
    value["ticks"] = value.pop("ticked")
    return value


def _state(
    context: Context,
    parts: ReviewParts,
    *,
    tone: Tone | None = None,
    ticks: frozenset[str] | None = None,
    to_name: str | None | object = _UNSET,
    from_name: str | None | object = _UNSET,
) -> tuple[MessageState, bool]:
    store = context.engine.store
    review_id = parts.row.review_id
    stored = store.load_message_state(review_id)
    _label_items, items = _checklist(context, parts)
    asked_change = any(
        (tone is not None, ticks is not None, to_name is not _UNSET, from_name is not _UNSET)
    )
    stale = stored is None or labels_changed(stored, items)
    if stored is not None and not asked_change:
        # No choice from the user: keep the saved text. A stale one is shown
        # with rebuilt True, and is not saved, until the user chooses.
        return stored, stale
    rebuilt = stale or asked_change
    # Only a new message gets the names of the contract. After that, an empty name is the user's.
    stored_to_name, stored_from_name = (
        (stored.to_name, stored.from_name)
        if stored is not None
        else first_names(store, review_id, _latest_parties(store, review_id))
    )
    chosen_to_name = to_name if isinstance(to_name, str) or to_name is None else stored_to_name
    chosen_from_name = (
        from_name if isinstance(from_name, str) or from_name is None else stored_from_name
    )
    try:
        state = build_message_state(
            review_id=review_id,
            items=items,
            ticked=ticks if ticks is not None else (frozenset(stored.ticked) if stored else None),
            tone=tone if tone is not None else (stored.tone if stored else Tone.FRIENDLY),
            to_name=chosen_to_name,
            from_name=chosen_from_name,
            contract_name=parts.row.name,
            templates=_templates(),
            now=context.env.clock.now(),
        )
    except ValueError:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "ticks"}) from None
    store.save_message_state(state)
    return state, rebuilt


def _listed_items(items: Sequence[AskItem]) -> list[dict[str, object]]:
    """The items the message can list: every suggestion, and the rest that are not preferred."""

    return [
        {
            "key": item_key(item),
            "kind": item.kind.value,
            "position_id": str(item.position_id),
            "clause_id": item.clause_id,
            "clause_number": item.clause_number,
            "document": item.document,
            "topic": item.topic,
            "level": item.level.value,
        }
        for item in items
        if item.kind is AskKind.SUGGESTION or item.level is not Level.PREFERRED
    ]


def _take_pending(context: Context) -> MessageState | None:
    """The rewritten message the user has not accepted yet; it is cleared here."""

    pending = context.session.pending_message
    context.session.pending_message = None
    return pending


def get_message(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """The saved message, or one built again when its labels changed."""

    review_id = need_review_id(params)
    parts = _ready_parts(context, review_id)
    _take_pending(context)
    stored = context.engine.store.load_message_state(review_id)
    fallback = stored.tone if stored is not None else Tone.FRIENDLY
    asked_tone = _tone(params, fallback) if params.get("tone") is not None else None
    state, rebuilt = _state(context, parts, tone=asked_tone)
    _label_items, items = _checklist(context, parts)
    return {
        "message": _message_json(state),
        "rebuilt": rebuilt and stored is not None,
        "items": _listed_items(items),
    }


def edit_message(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Save the text the user typed in the message box."""

    review_id = need_review_id(params)
    text = need_str(params, "text")
    if len(text) > _MAX_MESSAGE:
        raise Fault(FRAMING_BAD_PARAMS, {"field": "text"})
    parts = _ready_parts(context, review_id)
    pending = _take_pending(context)
    if pending is not None and pending.review_id == review_id and text == pending.text.text:
        # The user takes the rewritten text: only now is it saved, as the AI's wording.
        taken = dataclasses.replace(pending, changed_at=context.env.clock.now())
        context.engine.store.save_message_state(taken)
        _label_items, items = _checklist(context, parts)
        return {
            "message": _message_json(taken),
            "rebuilt": False,
            "items": _listed_items(items),
        }
    state, rebuilt = _state(context, parts)
    edited = edit_message_text(state, text, context.env.clock.now())
    context.engine.store.save_message_state(edited)
    _label_items, items = _checklist(context, parts)
    return {
        "message": _message_json(edited),
        "rebuilt": rebuilt,
        "items": _listed_items(items),
    }


def build_message(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Build the message by code from the stored state and the given choices."""

    review_id = need_review_id(params)
    parts = _ready_parts(context, review_id)
    _take_pending(context)
    stored = context.engine.store.load_message_state(review_id)
    fallback = stored.tone if stored is not None else Tone.FRIENDLY
    state, rebuilt = _state(
        context,
        parts,
        tone=_tone(params, fallback),
        ticks=_ticks(params),
        to_name=optional_str(params, "to_name") if "to_name" in params else _UNSET,
        from_name=optional_str(params, "from_name") if "from_name" in params else _UNSET,
    )
    _label_items, items = _checklist(context, parts)
    return {
        "message": _message_json(state),
        "rebuilt": rebuilt,
        "items": _listed_items(items),
    }


def rewrite_message(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Reword the message with the AI, when a client can be used."""

    review_id = need_review_id(params)
    row = context.engine.store.load_review(review_id)
    if row is not None and row.status is ReviewStatus.RUNNING:
        raise ReviewRunning(review_id)
    refuse_practice(review_id)
    require_ai(context.env, context.engine)
    with _cancellable(context, review_id) as flag:
        gathered = _gather(context, review_id)
        result = _rewrite_message_once(context, review_id, gathered, _confirmed(params), flag)
    if isinstance(result, MessageRewritten):
        context.session.pending_message = result.state
        return {"result": "rewritten", "before": result.before, "after": result.after}
    context.session.pending_message = None
    if isinstance(result, MessageNotAllowed):
        return {"result": "not_allowed", "reason": result.reason.value}
    if isinstance(result, MessageRewriteFailed):
        return {"result": "failed"}
    return {"result": "needs_confirmation", "new_items": _new_items(result)}


def _rewrite_message_once(
    context: Context,
    review_id: ReviewId,
    gathered: _Gathered,
    confirmed: frozenset[str],
    flag: CancelFlag,
) -> MessageRewriteOutcome:
    label_items, _items = _checklist(context, gathered.parts)
    state, _rebuilt = _state(context, gathered.parts)
    return rewrite_message_with_ai(
        review_id=review_id,
        label_items=label_items,
        suggestions=context.engine.store.load_suggestions(review_id),
        new_clauses=context.engine.store.load_new_clauses(review_id),
        ticked=frozenset(state.ticked),
        tone=state.tone,
        to_name=state.to_name,
        from_name=state.from_name,
        contract_name=gathered.parts.row.name,
        templates=_templates(),
        outputs=gathered.outputs,
        parties=gathered.parties,
        deps=context.engine.deps,
        detector=_detector_for(context.env, context.engine, review_id),
        cancel=flag,
        save=False,
        confirmed=confirmed,
    )


def _flag(params: Mapping[str, object], key: str) -> bool:
    value = params.get(key)
    if value is None:
        return False
    if not isinstance(value, bool):
        raise Fault(FRAMING_BAD_PARAMS, {"field": key})
    return value


def build_report(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    """Write the summary or full report of one review and return its path."""

    review_id = need_review_id(params)
    output_text = need_str(params, "output")
    output = Path(output_text)
    if not output.is_absolute():
        raise Fault(FRAMING_BAD_PARAMS, {"field": "output"})
    format_text = need_str(params, "format")
    if format_text not in ("summary", "full"):
        raise Fault(FRAMING_BAD_PARAMS, {"field": "format"})
    outcome = build_report_file(
        context.env,
        context.engine,
        review_id=review_id,
        output=output,
        force=_flag(params, "force"),
        include_notes=_flag(params, "include_notes"),
        full=format_text == "full",
    )
    return {"path": str(outcome.path), "notices": list(outcome.notices)}
