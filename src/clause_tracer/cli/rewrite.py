"""The rewrite of one clause in `cli`, and the re-check of saved suggestions (S11-M3-T6).

`writing` holds the pure parts. This module holds the call: it aims the
rewrite at the affected positions, hides the names, asks the AI, gates the
new wording, checks its references and re-checks every position the clause
affects. The engine's rewrite handlers and the owner's paid tool call these
functions (Spec 4.6).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.requests import CallSettings as CheckingCallSettings
from clause_tracer.checking.sent_text import SentText
from clause_tracer.cli.ai_adapter import CallerAiClient
from clause_tracer.cli.names import hide_names
from clause_tracer.cli.rewrite_call import RewriteUnsure, request_rewrite
from clause_tracer.cli.rewrite_gate import (
    GateClear,
    GateNeedsConfirmation,
    gate_text,
    with_items,
    with_placeholders,
)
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
    NOT_MISSING_NOW = "not_missing_now"
    NOTHING_USABLE = "nothing_usable"


@dataclass(frozen=True, slots=True, kw_only=True)
class SuggestionSaved:
    """The checked suggestion, stored unless the caller asked for no save.

    `new_items` are the personal details of the new wording that the user has not
    confirmed. With one or more, the suggestion is not re-checked.
    """

    suggestion: Suggestion
    new_items: GateNeedsConfirmation | None = None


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


def check_wording(
    suggestion: Suggestion,
    *,
    outputs: Mapping[str, object],
    playbook: Playbook,
    matches: MatchOutcome,
    parties: tuple[Party, ...],
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
    confirmed: frozenset[str] = frozenset(),
    ask: bool = True,
) -> SuggestionSaved:
    """Gate the wording of one suggestion, then re-check it. Nothing is saved.

    Input:   the suggestion, whose `after` is in placeholder form; the outputs of
             the review; the playbook; the match outcome; the parties; the run
             dependencies; the detector; the cancel check; the new personal items
             that the user confirmed; `ask`, false when the AI cannot be used.
    Output:  the suggestion with its fresh positions, levels, state and flags.
             It is `NOT_RECHECKED` with an unconfirmed item, or without `ask`.
    Raises:  the errors of the steps and of the AI call; TypeError for an output
             of the wrong shape.
    Effects: AI calls, when `ask` is true.

    The flags of the call (`EDIT_NOT_APPLIED`, `SCAN_FAILED`) stay; the fresh
    reference flags are added.
    """

    clauses = _clauses(outputs["split"])
    document = _document(outputs["read"])
    after = suggestion.after.text
    affected = affected_positions(matches, suggestion.clause_id)
    restored = restore_reply(_placeholder(outputs["anonymise"]), document, after)
    gate = gate_text(
        text=restored, outputs=outputs, parties=parties, detector=detector, confirmed=confirmed
    )
    needs_the_user = isinstance(gate, GateNeedsConfirmation)
    if needs_the_user or not ask:
        waiting = replace(
            suggestion,
            affected=affected,
            levels=(),
            state=SuggestionState.NOT_RECHECKED,
            flags=(),
            changed_at=deps.clock.now(),
        )
        return SuggestionSaved(
            suggestion=waiting,
            new_items=gate if isinstance(gate, GateNeedsConfirmation) else None,
        )
    assert isinstance(gate, GateClear)
    reference = reference_flags(
        document=document, clauses=clauses, clause_id=suggestion.clause_id, new_text=restored
    )
    wanted = {flag for flag in suggestion.flags if flag in CALL_FLAGS} | set(reference)
    flags = tuple(flag for flag in SuggestionFlag if flag in wanted)
    levels_found: tuple[SuggestionLevel, ...] = ()
    if SuggestionFlag.CLAUSES_CHANGED not in reference:
        recheck = recheck_wording(
            review_id=suggestion.review_id,
            playbook=playbook,
            affected=affected,
            after=with_placeholders(after, gate.added),
            caller_for=lambda step: step_ai_caller(
                review_id=suggestion.review_id,
                step=step,
                deps=deps,
                cancel=cancel,
                saved_as=f"recheck_{step}",
            ),
            settings_for=lambda step: step_call_settings(deps, suggestion.review_id, step),
            cancel=cancel,
        )
        if isinstance(recheck, RecheckDone):
            levels_found = tuple(
                SuggestionLevel(position_id=position_id, level=level)
                for position_id, level in recheck.levels
            )
    return SuggestionSaved(
        suggestion=replace(
            suggestion,
            affected=affected,
            levels=levels_found,
            state=SuggestionState.UNSURE if flags else SuggestionState.CHECKED,
            flags=flags,
            changed_at=deps.clock.now(),
        )
    )


def _as_in_contract(clause: Clause, document: Document, typed: str) -> str:
    """The typed wording with what the window does not show of the clause.

    That is its printed number, and the white space at its end. Without them the
    wording would not split into the same clauses.
    """

    raw = document.text[clause.span.start : clause.span.end]
    body = typed.strip()
    end = raw[len(raw.rstrip()) :]
    if clause.number is None:
        return body + end
    lead = re.match(rf"{re.escape(clause.number)}[.):]?\s+", raw)
    if lead is None:
        return body + end
    # The typed number counts only as it is printed: "4.5%" does not hold "4.", nor "1 month" "1.".
    printed = lead.group(0).rstrip()
    typed_has_number = re.match(rf"{re.escape(printed)}(?=\s|$)", body) is not None
    if typed_has_number:
        return body + end
    return lead.group(0) + body + end


def typed_suggestion(
    *,
    review_id: ReviewId,
    clause_id: ClauseId,
    text: str,
    known: Sequence[Suggestion],
    outputs: Mapping[str, object],
    deps: RunDeps,
) -> Suggestion | NotAllowed:
    """The suggestion for a wording that the user typed, not checked yet.

    Input:   the review id; the clause; the typed text, with the real names, with or
             without the clause number; the suggestions that the user could have
             left as they were; the outputs of the review; the run dependencies.
    Output:  one of `known` when the text is its text, so an AI wording that the
             user did not touch stays the AI's; else a wording of the user.
             `NotAllowed` for a missing clause or one with hidden text.
    Raises:  TypeError for an output of the wrong shape.
    Effects: none.
    """

    clause = next((item for item in _clauses(outputs["split"]) if item.id == clause_id), None)
    if clause is None:
        return NotAllowed(reason=NotRewritable.CLAUSE_NOT_FOUND)
    placeholder = _placeholder(outputs["anonymise"])
    if rewrite_text_of(clause, placeholder, _sent(outputs["sent_text"])) is None:
        return NotAllowed(reason=NotRewritable.HIDDEN_TEXT)
    document = _document(outputs["read"])
    whole = _as_in_contract(clause, document, text)
    for one in known:
        if restore_reply(placeholder, document, one.after.text) == whole:
            return one
    return Suggestion(
        review_id=review_id,
        clause_id=clause_id,
        schema_version=SCHEMA_VERSION,
        instruction=None,
        after=Wording(text=hide_names(outputs)(whole), written_by=WrittenBy.USER),
        affected=(),
        levels=(),
        state=SuggestionState.NOT_RECHECKED,
        flags=(),
        changed_at=deps.clock.now(),
    )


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
    confirmed: frozenset[str] = frozenset(),
    save: bool = True,
) -> SuggestionSaved | NotAllowed | GateNeedsConfirmation:
    """Rewrite one clause with the AI, gate it, check it and re-check it.

    Input:   the review id; the clause; an optional instruction from the user;
             the outputs of the review (`read`, `split`, `anonymise`,
             `sent_text`, and `links` when it is there); the playbook; the
             match outcome; the current level of each position; the parties;
             the run dependencies; the detector; the cancel check; the new
             personal items that the user confirmed; whether to store it.
    Output:  `SuggestionSaved` with the checked suggestion; `NotAllowed` when
             the clause is missing, has hidden text, or has nothing to aim at;
             `GateNeedsConfirmation` when a name that the user has not
             confirmed is in the instruction. In the new wording, such a name
             gives a suggestion that is not re-checked.
    Raises:  the errors of the steps and of the AI call.
    Effects: AI calls, and one saved suggestion when `save` is true.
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
    added: Mapping[str, str] = {}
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
        added = gate.added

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
                reuse=False,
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
    failed = isinstance(outcome, RewriteUnsure)
    written = Suggestion(
        review_id=review_id,
        clause_id=clause_id,
        schema_version=SCHEMA_VERSION,
        instruction=_instruction_wording(instruction),
        after=Wording(text=with_items(outcome.text, added), written_by=WrittenBy.AI),
        affected=affected,
        levels=(),
        state=SuggestionState.UNSURE if failed else SuggestionState.NOT_RECHECKED,
        flags=(outcome.flag,) if isinstance(outcome, RewriteUnsure) else (),
        changed_at=deps.clock.now(),
    )
    result = (
        SuggestionSaved(suggestion=written)
        if failed
        else check_wording(
            written,
            outputs=outputs,
            playbook=playbook,
            matches=matches,
            parties=parties,
            deps=deps,
            detector=detector,
            cancel=cancel,
            confirmed=confirmed,
        )
    )
    if save:
        deps.store.save_suggestion(result.suggestion)
    return result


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

    A new unconfirmed name in the wording makes the suggestion `NOT_RECHECKED`,
    with no levels.
    """

    clause_ids = {clause.id for clause in _clauses(outputs["split"])}
    saved = 0
    for suggestion in deps.store.load_suggestions(review_id):
        if suggestion.clause_id not in clause_ids:
            continue
        checked = check_wording(
            suggestion,
            outputs=outputs,
            playbook=playbook,
            matches=matches,
            parties=parties,
            deps=deps,
            detector=detector,
            cancel=cancel,
        )
        deps.store.save_suggestion(checked.suggestion)
        saved += 1
    return saved
