"""The rewrite of one clause in `cli`, and the re-check of saved suggestions (S11-M3-T6).

`writing` holds the pure parts. This module holds the call: it aims the
rewrite at the affected positions, hides the names, asks the AI, gates the
new wording, checks its references and re-checks every position the clause
affects. There is no command for it yet: sending is closed, so the tests and
the owner's paid tool call these functions (Spec 4.6).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.requests import CallSettings as CheckingCallSettings
from clause_tracer.checking.sent_text import SentText
from clause_tracer.cli.ai_adapter import CallerAiClient
from clause_tracer.cli.names import hide_names
from clause_tracer.cli.rewrite_call import RewriteUnsure, request_rewrite
from clause_tracer.cli.rewrite_gate import GateNeedsConfirmation, gate_text
from clause_tracer.cli.rewrite_points import affected_positions, points_for, rewrite_text_of
from clause_tracer.cli.rewrite_recheck import RecheckDone, recheck_wording
from clause_tracer.cli.rewrite_references import reference_flags
from clause_tracer.cli.runner import RunDeps, step_ai_caller, step_call_settings
from clause_tracer.core import (
    CancelCheck,
    Clause,
    ClauseId,
    Document,
    Level,
    LinkMap,
    MatchOutcome,
    Party,
    PiiDetector,
    PlaceholderText,
    Playbook,
    Position,
    PositionId,
    ReviewId,
    SentTextRecord,
    Suggestion,
    SuggestionFlag,
    SuggestionLevel,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.links import map_links
from clause_tracer.privacy import restore_reply
from clause_tracer.writing import (
    RewritePoint,
    rewrite_scan_context,
    rewrite_slots,
)

SCHEMA_VERSION = 1
CALL_FLAGS: frozenset[SuggestionFlag] = frozenset(
    {SuggestionFlag.EDIT_NOT_APPLIED, SuggestionFlag.SCAN_FAILED}
)


class NotRewritable(StrEnum):
    """Why one clause cannot be rewritten now (Spec 4.6)."""

    CLAUSE_NOT_FOUND = "clause_not_found"
    HIDDEN_TEXT = "hidden_text"
    NOTHING_TO_AIM_AT = "nothing_to_aim_at"


@dataclass(frozen=True, slots=True, kw_only=True)
class SuggestionSaved:
    """The suggestion that was stored."""

    suggestion: Suggestion


@dataclass(frozen=True, slots=True, kw_only=True)
class NotAllowed:
    """The rewrite did not start, for the reason named."""

    reason: NotRewritable


def _clauses(value: object) -> tuple[Clause, ...]:
    if not isinstance(value, tuple) or not all(isinstance(item, Clause) for item in value):
        raise TypeError("the split step did not return clauses")
    return value


def _document(value: object) -> Document:
    if not isinstance(value, Document):
        raise TypeError("the read step did not return a document")
    return value


def _placeholder(value: object) -> PlaceholderText:
    if not isinstance(value, PlaceholderText):
        raise TypeError("the anonymise step did not return placeholder text")
    return value


def _sent(value: object) -> SentText:
    if not isinstance(value, SentTextRecord):
        raise TypeError("the sent_text step did not return its record")
    return SentText(
        text=value.text,
        to_placeholder=value.to_placeholder,
        to_placeholder_end=value.to_placeholder_end,
    )


def _link_map(
    outputs: Mapping[str, object], document: Document, clauses: Sequence[Clause]
) -> LinkMap:
    value = outputs.get("links")
    if isinstance(value, LinkMap):
        return value
    return map_links(document, tuple(clauses))


def _inside(span_start: int, span_end: int, clause: Clause) -> bool:
    return clause.span.start <= span_start and span_end <= clause.span.end


def _clause_numbers(
    clause: Clause, clauses: Sequence[Clause], link_map: LinkMap
) -> tuple[str, ...]:
    """The clause's own number, then the numbers its references point at, with no repeat."""

    by_id = {item.id: item for item in clauses}
    numbers: list[str] = []
    if clause.number:
        numbers.append(clause.number)
    for reference in link_map.references:
        target = reference.target
        if target is None or not _inside(reference.source.start, reference.source.end, clause):
            continue
        pointed = by_id.get(target)
        if pointed is not None and pointed.number:
            numbers.append(pointed.number)
    return tuple(dict.fromkeys(numbers))


def _positions_for(playbook: Playbook, affected: Sequence[PositionId]) -> tuple[Position, ...]:
    wanted = set(affected)
    return tuple(position for position in playbook.positions if position.id in wanted)


def _instruction_wording(instruction: str | None) -> Wording | None:
    if instruction is None:
        return None
    return Wording(text=instruction, written_by=WrittenBy.USER)


def _save(
    *,
    deps: RunDeps,
    review_id: ReviewId,
    clause_id: ClauseId,
    instruction: str | None,
    after: str,
    affected: tuple[PositionId, ...],
    levels: tuple[SuggestionLevel, ...],
    state: SuggestionState,
    flags: tuple[SuggestionFlag, ...],
) -> SuggestionSaved:
    suggestion = Suggestion(
        review_id=review_id,
        clause_id=clause_id,
        schema_version=SCHEMA_VERSION,
        instruction=_instruction_wording(instruction),
        after=Wording(text=after, written_by=WrittenBy.AI),
        affected=affected,
        levels=levels,
        state=state,
        flags=flags,
        changed_at=deps.clock.now(),
    )
    deps.store.save_suggestion(suggestion)
    return SuggestionSaved(suggestion=suggestion)


def rewrite_with_ai(
    *,
    review_id: ReviewId,
    clause_id: ClauseId,
    instruction: str | None,
    outputs: Mapping[str, object],
    playbook: Playbook,
    matches: MatchOutcome,
    levels: Mapping[PositionId, Level],
    parties: tuple[Party, ...],
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
) -> SuggestionSaved | NotAllowed | GateNeedsConfirmation:
    """Rewrite one clause with the AI, gate it, check it and re-check it.

    Input:   the review id; the clause; an optional instruction from the user;
             the outputs of the review (`read`, `split`, `anonymise`,
             `sent_text`, and `links` when it is there); the playbook; the
             match outcome; the current level of each position; the parties;
             the run dependencies; the detector; the cancel check.
    Output:  `SuggestionSaved` with the stored suggestion; `NotAllowed` when
             the clause is missing, has hidden text, or has nothing to aim at;
             `GateNeedsConfirmation` when a name that the user has not
             confirmed is in the instruction or the new wording.
    Raises:  the errors of the steps and of the AI call.
    Effects: AI calls, and one saved suggestion.
    """

    clauses = _clauses(outputs["split"])
    clause = next((item for item in clauses if item.id == clause_id), None)
    if clause is None:
        return NotAllowed(reason=NotRewritable.CLAUSE_NOT_FOUND)
    document = _document(outputs["read"])
    placeholder = _placeholder(outputs["anonymise"])
    sent = _sent(outputs["sent_text"])
    text = rewrite_text_of(clause, placeholder, sent)
    if text is None:
        return NotAllowed(reason=NotRewritable.HIDDEN_TEXT)

    gated_instruction: str | None = None
    if instruction is not None:
        gate = gate_text(text=instruction, outputs=outputs, parties=parties, detector=detector)
        if isinstance(gate, GateNeedsConfirmation):
            return gate
        gated_instruction = gate.text

    affected = affected_positions(matches, clause_id)
    hide = hide_names(outputs)
    points = tuple(
        RewritePoint(topic=hide(point.topic), preferred=hide(point.preferred))
        for point in points_for(playbook.positions, affected, dict(levels))
    )
    has_instruction = gated_instruction is not None and gated_instruction.strip() != ""
    if not points and not has_instruction:
        return NotAllowed(reason=NotRewritable.NOTHING_TO_AIM_AT)

    link_map = _link_map(outputs, document, clauses)
    positions = _positions_for(playbook, affected)
    context = rewrite_scan_context(
        clause_text=text,
        instruction=gated_instruction,
        positions=positions,
        defined_roles=tuple(term.term for term in link_map.terms),
        clause_numbers=_clause_numbers(clause, clauses, link_map),
    )
    slots = rewrite_slots(
        placeholder_rule=PLACEHOLDER_RULE,
        points=points,
        instruction=gated_instruction,
        clause_number=clause.number,
        clause_text=text,
    )
    call_settings = step_call_settings(deps, review_id, "rewrite")
    outcome = request_rewrite(
        ai=CallerAiClient(
            step_ai_caller(
                review_id=review_id,
                step="rewrite",
                deps=deps,
                cancel=cancel,
            )
        ),
        settings=CheckingCallSettings(
            model=call_settings.model, privacy_mode=call_settings.privacy_mode
        ),
        call_key=f"rewrite__{clause_id}",
        slots=slots,
        clause_text=text,
        context=context,
        detector=detector,
    )
    if isinstance(outcome, RewriteUnsure):
        return _save(
            deps=deps,
            review_id=review_id,
            clause_id=clause_id,
            instruction=gated_instruction,
            after=outcome.text,
            affected=affected,
            levels=(),
            state=SuggestionState.UNSURE,
            flags=(outcome.flag,),
        )

    restored = restore_reply(placeholder, document, outcome.text)
    new_gate = gate_text(text=restored, outputs=outputs, parties=parties, detector=detector)
    if isinstance(new_gate, GateNeedsConfirmation):
        return _save(
            deps=deps,
            review_id=review_id,
            clause_id=clause_id,
            instruction=gated_instruction,
            after=outcome.text,
            affected=affected,
            levels=(),
            state=SuggestionState.NOT_RECHECKED,
            flags=(),
        )

    flags = reference_flags(
        document=document, clauses=clauses, clause_id=clause_id, new_text=restored
    )
    levels_found: tuple[SuggestionLevel, ...] = ()
    if SuggestionFlag.CLAUSES_CHANGED not in flags:
        recheck = recheck_wording(
            review_id=review_id,
            playbook=playbook,
            affected=affected,
            after=outcome.text,
            caller_for=lambda step: step_ai_caller(
                review_id=review_id, step=step, deps=deps, cancel=cancel
            ),
            settings_for=lambda step: step_call_settings(deps, review_id, step),
            cancel=cancel,
        )
        if isinstance(recheck, RecheckDone):
            levels_found = tuple(
                SuggestionLevel(position_id=position_id, level=level)
                for position_id, level in recheck.levels
            )
    state = SuggestionState.UNSURE if flags else SuggestionState.CHECKED
    return _save(
        deps=deps,
        review_id=review_id,
        clause_id=clause_id,
        instruction=gated_instruction,
        after=outcome.text,
        affected=affected,
        levels=levels_found,
        state=state,
        flags=flags,
    )


def recheck_suggestions(
    *,
    review_id: ReviewId,
    outputs: Mapping[str, object],
    playbook: Playbook,
    matches: MatchOutcome,
    parties: tuple[Party, ...],
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
) -> int:
    """Re-check every saved suggestion of one review, in clause order.

    Input:   the review id; the outputs of the new run; the new playbook; its
             match outcome; the parties; the run dependencies; the detector;
             the cancel check.
    Output:  how many suggestions were saved.
    Raises:  the errors of the steps and of the AI call.
    Effects: AI calls, and a saved suggestion for each one.

    The flags of the call (`EDIT_NOT_APPLIED`, `SCAN_FAILED`) stay; the fresh
    reference flags are added. A new unconfirmed name in the wording makes the
    suggestion `NOT_RECHECKED`, with no levels.
    """

    clauses = _clauses(outputs["split"])
    document = _document(outputs["read"])
    placeholder = _placeholder(outputs["anonymise"])
    saved = 0
    for suggestion in deps.store.load_suggestions(review_id):
        clause = next((item for item in clauses if item.id == suggestion.clause_id), None)
        if clause is None:
            continue
        affected = affected_positions(matches, suggestion.clause_id)
        restored = restore_reply(placeholder, document, suggestion.after.text)
        gate = gate_text(text=restored, outputs=outputs, parties=parties, detector=detector)
        if isinstance(gate, GateNeedsConfirmation):
            deps.store.save_suggestion(
                replace(
                    suggestion,
                    affected=affected,
                    levels=(),
                    state=SuggestionState.NOT_RECHECKED,
                    flags=(),
                    changed_at=deps.clock.now(),
                )
            )
            saved += 1
            continue
        reference = reference_flags(
            document=document,
            clauses=clauses,
            clause_id=suggestion.clause_id,
            new_text=restored,
        )
        kept = tuple(flag for flag in suggestion.flags if flag in CALL_FLAGS)
        wanted = set(kept) | set(reference)
        flags = tuple(flag for flag in SuggestionFlag if flag in wanted)
        levels_found: tuple[SuggestionLevel, ...] = ()
        if SuggestionFlag.CLAUSES_CHANGED not in reference:
            recheck = recheck_wording(
                review_id=review_id,
                playbook=playbook,
                affected=affected,
                after=suggestion.after.text,
                caller_for=lambda step: step_ai_caller(
                    review_id=review_id, step=step, deps=deps, cancel=cancel
                ),
                settings_for=lambda step: step_call_settings(deps, review_id, step),
                cancel=cancel,
            )
            if isinstance(recheck, RecheckDone):
                levels_found = tuple(
                    SuggestionLevel(position_id=position_id, level=level)
                    for position_id, level in recheck.levels
                )
        deps.store.save_suggestion(
            replace(
                suggestion,
                affected=affected,
                levels=levels_found,
                state=SuggestionState.UNSURE if flags else SuggestionState.CHECKED,
                flags=flags,
                changed_at=deps.clock.now(),
            )
        )
        saved += 1
    return saved
