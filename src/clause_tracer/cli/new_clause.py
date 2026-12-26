"""The new clause for one missing position: the AI writes it, code checks it (12d-M3-T3).

It follows `rewrite_with_ai`: the instruction and the new wording pass the name
gate, the AI call is retried once for a failed scan, and the clause is re-checked
against its one position. The records of the call are saved as `new_clause`; the
model is the one of the rewrite step (Spec 4.6, ADR 0011).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.prompts import load_prompt
from clause_tracer.checking.reply_parser import ReplyParsed, parse_reply
from clause_tracer.checking.requests import CallSettings as CheckingCallSettings
from clause_tracer.checking.requests import build_request
from clause_tracer.cli.ai_adapter import CallerAiClient
from clause_tracer.cli.names import hide_names
from clause_tracer.cli.rewrite import (
    NotAllowed,
    NotRewritable,
    _clauses,
    _document,
    _link_map,
    _placeholder,
)
from clause_tracer.cli.rewrite_gate import (
    GateClear,
    GateNeedsConfirmation,
    gate_text,
    with_placeholders,
)
from clause_tracer.cli.rewrite_points import points_for
from clause_tracer.cli.rewrite_recheck import RecheckDone, recheck_wording
from clause_tracer.cli.runner import RunDeps, step_ai_caller, step_call_settings
from clause_tracer.core import (
    CallInputs,
    CancelCheck,
    Level,
    MatchFound,
    MatchOutcome,
    MatchUnconfirmed,
    ModelReplyInvalidError,
    NewClause,
    Party,
    PiiDetector,
    Playbook,
    PositionId,
    ReviewId,
    ScanContext,
    SuggestionFlag,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.privacy import restore_reply
from clause_tracer.writing import PROMPT_FILES, RewritePoint, scan_note
from clause_tracer.writing.new_clause import (
    NewClauseReply,
    new_clause_scan_context,
    new_clause_slots,
    reference_problem,
)
from clause_tracer.writing.scan import scan_rewrite

SCHEMA_VERSION: Final[int] = 1
MAX_CALLS: Final[int] = 2
MAX_TOKENS: Final[int] = 2000  # [Assumption]: a new clause is one short paragraph
BROKEN_NOTE: Final[str] = "The reply was not readable JSON. Write it again."
REQUEST_STEP: Final[str] = "rewrite"  # its model and privacy mode
RECORD_STEP: Final[str] = "new_clause"  # the name of the saved records


@dataclass(frozen=True, slots=True, kw_only=True)
class NewClauseSaved:
    """The checked new clause, stored unless the caller asked for no save.

    `new_items` is set when a personal item in the new wording is not confirmed yet;
    the clause is then not re-checked.
    """

    clause: NewClause
    new_items: GateNeedsConfirmation | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Written:
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _Unsure:
    flag: SuggestionFlag
    text: str


def is_missing(matches: MatchOutcome, position_id: PositionId) -> bool:
    """True when no clause was found for the position (it is on the Missing list)."""

    return not any(
        item.position_id == position_id and isinstance(item.result, MatchFound | MatchUnconfirmed)
        for item in matches.matches
    )


def _reads_as_two_clauses(text: str) -> bool:
    return len(split_clauses(read_pasted_text(text))) != 1


def _request(
    *,
    ai: CallerAiClient,
    settings: CheckingCallSettings,
    call_key: str,
    slots: Mapping[str, str],
    context: ScanContext,
    detector: PiiDetector,
) -> _Written | _Unsure:
    """Ask for the new clause, and once more for a failed scan or an unreadable reply."""

    prompt = load_prompt("new_clause", 1, folder=PROMPT_FILES)
    note: str | None = None
    last = _Unsure(flag=SuggestionFlag.EDIT_NOT_APPLIED, text="")
    for _ in range(MAX_CALLS):
        request = build_request(
            prompt=prompt,
            slots=slots,
            inputs=CallInputs(call_key=call_key),
            model=NewClauseReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )
        try:
            reply = ai.complete(request)
        except ModelReplyInvalidError:
            note = BROKEN_NOTE
            continue
        parsed = parse_reply(NewClauseReply, reply.text)
        if not isinstance(parsed, ReplyParsed):
            note = BROKEN_NOTE
            continue
        text = parsed.value.text.strip()
        if reference_problem(text):
            return _Unsure(flag=SuggestionFlag.REFERENCE_UNKNOWN, text=text)
        if _reads_as_two_clauses(text):
            return _Unsure(flag=SuggestionFlag.CLAUSES_CHANGED, text=text)
        findings = scan_rewrite(text, context, detector)
        if findings:
            note = scan_note(findings)
            last = _Unsure(flag=SuggestionFlag.SCAN_FAILED, text=text)
            continue
        return _Written(text=text)
    return last


def write_new_clause(
    *,
    review_id: ReviewId,
    position_id: PositionId,
    instruction: str | None,
    outputs: Mapping[str, object],
    playbook: Playbook,
    matches: MatchOutcome,
    levels: Mapping[PositionId, Level],
    parties: tuple[Party, ...],
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
    confirmed: frozenset[str] = frozenset(),
    save: bool = True,
) -> NewClauseSaved | NotAllowed | GateNeedsConfirmation:
    """Write one new clause for a missing position, gate it, check it and re-check it.

    Input:   the review id; the missing position; an optional instruction from the
             user; the outputs of the review; the playbook; the match outcome; the
             current level of each position; the parties; the run dependencies;
             the detector; the cancel check; the new personal items that the user
             confirmed; whether to store it.
    Output:  `NewClauseSaved`; `NotAllowed` when the position was found
             (`NOT_MISSING_NOW`) or there is nothing to aim at; `GateNeedsConfirmation`
             when a name that the user has not confirmed is in the instruction.
    Raises:  ValueError for a position that is not in the playbook; the errors of
             the steps and of the AI call.
    Effects: AI calls, and one saved new clause when `save` is true.
    """

    position = next((item for item in playbook.positions if item.id == position_id), None)
    if position is None:
        raise ValueError("the new clause is for a position of the playbook")
    if not is_missing(matches, position_id):
        return NotAllowed(reason=NotRewritable.NOT_MISSING_NOW)

    gated_instruction: str | None = None
    if instruction is not None:
        gate = gate_text(
            text=instruction,
            outputs=outputs,
            parties=parties,
            detector=detector,
            confirmed=confirmed,
        )
        if isinstance(gate, GateNeedsConfirmation):
            return gate
        gated_instruction = gate.text
    hide = hide_names(outputs)
    points = tuple(
        RewritePoint(topic=hide(point.topic), preferred=hide(point.preferred))
        for point in points_for(playbook.positions, (position_id,), dict(levels))
    )
    has_instruction = gated_instruction is not None and gated_instruction.strip() != ""
    if not points and not has_instruction:
        return NotAllowed(reason=NotRewritable.NOTHING_TO_AIM_AT)

    document = _document(outputs["read"])
    clauses = _clauses(outputs["split"])
    placeholder = _placeholder(outputs["anonymise"])
    link_map = _link_map(outputs, document, clauses)
    slots = new_clause_slots(
        placeholder_rule=PLACEHOLDER_RULE,
        topic=hide(position.topic),
        points=points,
        defined_terms=tuple(hide(term.term) for term in link_map.terms),
        instruction=gated_instruction,
    )
    context = new_clause_scan_context(
        instruction=gated_instruction,
        positions=(position,),
        defined_roles=tuple(term.term for term in link_map.terms),
    )
    call_settings = step_call_settings(deps, review_id, REQUEST_STEP)
    written = _request(
        ai=CallerAiClient(
            step_ai_caller(
                review_id=review_id,
                step=REQUEST_STEP,
                deps=deps,
                cancel=cancel,
                saved_as=RECORD_STEP,
                prompt_steps=(RECORD_STEP,),
            )
        ),
        settings=CheckingCallSettings(
            model=call_settings.model, privacy_mode=call_settings.privacy_mode
        ),
        call_key=f"{RECORD_STEP}__{position_id}",
        slots=slots,
        context=context,
        detector=detector,
    )
    instruction_wording = (
        Wording(text=instruction, written_by=WrittenBy.USER)
        if instruction is not None and instruction.strip() != ""
        else None
    )
    if isinstance(written, _Unsure):
        clause = _saved_clause(
            review_id,
            position_id,
            instruction_wording,
            Wording(text=written.text, written_by=WrittenBy.AI),
            level=None,
            state=SuggestionState.UNSURE,
            flags=(written.flag,),
            changed_at=deps.clock.now(),
        )
        return _store(deps, clause, save=save)

    restored = restore_reply(placeholder, document, written.text)
    gate = gate_text(
        text=restored, outputs=outputs, parties=parties, detector=detector, confirmed=confirmed
    )
    if isinstance(gate, GateNeedsConfirmation):
        clause = _saved_clause(
            review_id,
            position_id,
            instruction_wording,
            Wording(text=written.text, written_by=WrittenBy.AI),
            level=None,
            state=SuggestionState.NOT_RECHECKED,
            flags=(),
            changed_at=deps.clock.now(),
        )
        return _store(deps, clause, save=save, new_items=gate)
    assert isinstance(gate, GateClear)
    recheck = recheck_wording(
        review_id=review_id,
        playbook=playbook,
        affected=(position_id,),
        after=with_placeholders(written.text, gate.added),
        caller_for=lambda step: step_ai_caller(
            review_id=review_id,
            step=step,
            deps=deps,
            cancel=cancel,
            saved_as=f"recheck_{step}",
        ),
        settings_for=lambda step: step_call_settings(deps, review_id, step),
        cancel=cancel,
    )
    level: Level | None = None
    if isinstance(recheck, RecheckDone) and recheck.levels:
        level = recheck.levels[0][1]
    clause = _saved_clause(
        review_id,
        position_id,
        instruction_wording,
        Wording(text=written.text, written_by=WrittenBy.AI),
        level=level,
        state=SuggestionState.CHECKED,
        flags=(),
        changed_at=deps.clock.now(),
    )
    return _store(deps, clause, save=save)


def _saved_clause(
    review_id: ReviewId,
    position_id: PositionId,
    instruction: Wording | None,
    after: Wording,
    *,
    level: Level | None,
    state: SuggestionState,
    flags: tuple[SuggestionFlag, ...],
    changed_at: datetime,
) -> NewClause:
    return NewClause(
        review_id=review_id,
        position_id=position_id,
        schema_version=SCHEMA_VERSION,
        instruction=instruction,
        after=after,
        level=level,
        state=state,
        flags=flags,
        changed_at=changed_at,
    )


def _store(
    deps: RunDeps,
    clause: NewClause,
    *,
    save: bool,
    new_items: GateNeedsConfirmation | None = None,
) -> NewClauseSaved:
    if save:
        deps.store.save_new_clause(clause)
    return NewClauseSaved(clause=clause, new_items=new_items)
