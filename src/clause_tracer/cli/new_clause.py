"""The new clause for one missing position: the AI writes it, or the user types it (12d-M3-T3, T4).

The AI path follows `rewrite_with_ai`: the instruction passes the name gate, the
call is retried once for a failed scan or an unreadable reply, and the clause is
re-checked against its one position. The typed path runs the same code checks and
the same gate, but it sends nothing to the AI. Its clause is re-checked only when
the AI can be used. The records of the AI call are saved as `new_clause`; the
model is the one of the rewrite step (Spec 4.6, ADR 0011).
"""

import dataclasses
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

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
    GateNeedsConfirmation,
    gate_text,
    with_items,
)
from clause_tracer.cli.rewrite_points import points_for
from clause_tracer.cli.rewrite_recheck import RecheckDone, recheck_wording
from clause_tracer.cli.runner import RunDeps, step_ai_caller, step_call_settings
from clause_tracer.core import (
    CallInputs,
    CancelCheck,
    Document,
    Level,
    MatchFound,
    MatchOutcome,
    MatchUnconfirmed,
    ModelReplyInvalidError,
    NewClause,
    Party,
    PiiDetector,
    PlaceholderText,
    Playbook,
    Position,
    PositionId,
    ReviewId,
    ScanContext,
    SuggestionFlag,
    SuggestionState,
    Wording,
    WrittenBy,
    counts_as_missing,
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
    """The new clause that was checked, stored unless the caller asked for no save.

    `new_items` is set when a personal item in the new wording is not confirmed yet;
    the clause is then kept as not re-checked.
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


PositionState = Literal["found", "missing", "failed"]


def _position_in(playbook: Playbook, position_id: PositionId) -> Position | None:
    return next((item for item in playbook.positions if item.id == position_id), None)


def _position_state(matches: MatchOutcome, position: Position) -> PositionState:
    """Whether the position was found, is missing, or could not be read (its call failed).

    Missing means `counts_as_missing` (the same rule as the Missing list): a `NothingFound`,
    or an unconfirmed match whose missing level is the worst the position can have. A failed
    call or a position with no result is not missing, so no clause is offered for it (Spec 5).
    """

    results = [item.result for item in matches.matches if item.position_id == position.id]
    counted_missing = [result for result in results if counts_as_missing(position, result)]
    found_match = any(isinstance(result, MatchFound) for result in results)
    unconfirmed = any(isinstance(result, MatchUnconfirmed) for result in results)
    if found_match or (unconfirmed and not counted_missing):
        return "found"
    if counted_missing:
        return "missing"
    return "failed"


def is_missing(matches: MatchOutcome, position: Position) -> bool:
    """True only when the match of the position counts as missing (`counts_as_missing`)."""

    return _position_state(matches, position) == "missing"


def _reads_as_two_clauses(text: str) -> bool:
    return len(split_clauses(read_pasted_text(text))) != 1


def _judge_text(
    text: str, context: ScanContext, detector: PiiDetector, *, scan: bool = True
) -> _Written | _Unsure:
    """The checks that code makes on a new clause text (Spec 4.6).

    A reference and a second clause are checked for any text. The scan of numbers and
    words runs on the AI's text only: a text the user typed is not scanned, because
    the user chose its words (12d-M3-T4).
    """

    if reference_problem(text):
        return _Unsure(flag=SuggestionFlag.REFERENCE_UNKNOWN, text=text)
    if _reads_as_two_clauses(text):
        return _Unsure(flag=SuggestionFlag.CLAUSES_CHANGED, text=text)
    if scan and scan_rewrite(text, context, detector):
        return _Unsure(flag=SuggestionFlag.SCAN_FAILED, text=text)
    return _Written(text=text)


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
        if reference_problem(text) or _reads_as_two_clauses(text):
            # No retry: the wording is refused as it is (Spec 4.6).
            return _judge_text(text, context, detector)
        findings = scan_rewrite(text, context, detector)
        if findings:
            note = scan_note(findings)
            last = _Unsure(flag=SuggestionFlag.SCAN_FAILED, text=text)
            continue
        return _Written(text=text)
    return last


def _new_clause(
    *,
    review_id: ReviewId,
    position_id: PositionId,
    instruction: Wording | None,
    after: Wording,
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


@dataclass(frozen=True, slots=True, kw_only=True)
class _Shared:
    """What the checks of a new clause read; one value for the AI and the typed path."""

    review_id: ReviewId
    position_id: PositionId
    playbook: Playbook
    outputs: Mapping[str, object]
    parties: tuple[Party, ...]
    deps: RunDeps
    detector: PiiDetector
    cancel: CancelCheck
    confirmed: frozenset[str]
    save: bool


def _finish(
    shared: _Shared,
    *,
    instruction: Wording | None,
    judged: _Written | _Unsure,
    writer: WrittenBy,
    gate_input: str,
    can_ask: bool,
) -> NewClauseSaved:
    """Gate, re-check and store a judged new clause. An unsure one is stored with no re-check.

    `gate_input` is the text with the real names (the AI reply restored, or the typed
    text); `writer` is who wrote the wording.
    """

    if isinstance(judged, _Unsure):
        clause = _new_clause(
            review_id=shared.review_id,
            position_id=shared.position_id,
            instruction=instruction,
            after=Wording(text=judged.text, written_by=writer),
            level=None,
            state=SuggestionState.UNSURE,
            flags=(judged.flag,),
            changed_at=shared.deps.clock.now(),
        )
        return _store(shared.deps, clause, save=shared.save)
    gate = gate_text(
        text=gate_input,
        outputs=shared.outputs,
        parties=shared.parties,
        detector=shared.detector,
        confirmed=shared.confirmed,
    )
    if isinstance(gate, GateNeedsConfirmation):
        clause = _new_clause(
            review_id=shared.review_id,
            position_id=shared.position_id,
            instruction=instruction,
            after=Wording(text=judged.text, written_by=writer),
            level=None,
            state=SuggestionState.NOT_RECHECKED,
            flags=(),
            changed_at=shared.deps.clock.now(),
        )
        return _store(shared.deps, clause, save=shared.save, new_items=gate)
    level: Level | None = None
    state = SuggestionState.NOT_RECHECKED
    if can_ask:
        recheck = recheck_wording(
            review_id=shared.review_id,
            playbook=shared.playbook,
            affected=(shared.position_id,),
            after=gate.text,
            caller_for=lambda step: step_ai_caller(
                review_id=shared.review_id,
                step=step,
                deps=shared.deps,
                cancel=shared.cancel,
                saved_as=f"recheck_{step}",
            ),
            settings_for=lambda step: step_call_settings(shared.deps, shared.review_id, step),
            cancel=shared.cancel,
        )
        if isinstance(recheck, RecheckDone) and recheck.levels:
            level = recheck.levels[0][1]
            state = SuggestionState.CHECKED
    clause = _new_clause(
        review_id=shared.review_id,
        position_id=shared.position_id,
        instruction=instruction,
        after=Wording(text=with_items(gate.text, gate.added), written_by=writer),
        level=level,
        state=state,
        flags=(),
        changed_at=shared.deps.clock.now(),
    )
    return _store(shared.deps, clause, save=shared.save)


def _position_or_refuse(
    playbook: Playbook, matches: MatchOutcome, position_id: PositionId
) -> NotAllowed | None:
    position = _position_in(playbook, position_id)
    if position is None:
        raise ValueError("the new clause is for a position of the playbook")
    if not is_missing(matches, position):
        return NotAllowed(reason=NotRewritable.NOT_MISSING_NOW)
    return None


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
    """Write one new clause for a missing position with the AI, then gate, check and store it.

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

    refused = _position_or_refuse(playbook, matches, position_id)
    if refused is not None:
        return refused
    position = next(item for item in playbook.positions if item.id == position_id)
    instruction_gate: str | None = None
    instruction_added: Mapping[str, str] = {}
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
        instruction_gate = gate.text
        instruction_added = gate.added
    hide = hide_names(outputs)
    points = tuple(
        RewritePoint(topic=hide(point.topic), preferred=hide(point.preferred))
        for point in points_for(playbook.positions, (position_id,), dict(levels))
    )
    has_instruction = instruction_gate is not None and instruction_gate.strip() != ""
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
        instruction=instruction_gate,
    )
    context = new_clause_scan_context(
        instruction=instruction_gate,
        positions=(position,),
        defined_roles=tuple(term.term for term in link_map.terms),
    )
    call_settings = step_call_settings(deps, review_id, REQUEST_STEP)
    judged = _request(
        ai=CallerAiClient(
            step_ai_caller(
                review_id=review_id,
                step=REQUEST_STEP,
                deps=deps,
                cancel=cancel,
                saved_as=RECORD_STEP,
                prompt_steps=(RECORD_STEP,),
                reuse=False,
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
    # The AI copies the placeholder of a confirmed instruction item; put the item back first.
    judged = dataclasses.replace(judged, text=with_items(judged.text, instruction_added))
    shared = _Shared(
        review_id=review_id,
        position_id=position_id,
        playbook=playbook,
        outputs=outputs,
        parties=parties,
        deps=deps,
        detector=detector,
        cancel=cancel,
        confirmed=confirmed,
        save=save,
    )
    instruction_wording = (
        Wording(text=instruction, written_by=WrittenBy.USER)
        if instruction is not None and instruction.strip() != ""
        else None
    )
    if isinstance(judged, _Unsure) and judged.text.strip() == "":
        # No usable text came back, and a new clause has no earlier text to keep (Spec 6.2).
        return NotAllowed(reason=NotRewritable.NOTHING_USABLE)
    if isinstance(judged, _Unsure):
        return _finish(
            shared,
            instruction=instruction_wording,
            judged=judged,
            writer=WrittenBy.AI,
            gate_input=judged.text,
            can_ask=True,
        )
    return _finish(
        shared,
        instruction=instruction_wording,
        judged=judged,
        writer=WrittenBy.AI,
        gate_input=restore_reply(placeholder, document, judged.text),
        can_ask=True,
    )


def _same_words(text: str) -> str:
    """The text as the user sees it: its white space joined."""

    return " ".join(text.split())


def _pending_ai_clause(
    text: str,
    known: Sequence[NewClause],
    *,
    review_id: ReviewId,
    position_id: PositionId,
    outputs: Mapping[str, object],
) -> NewClause | None:
    """The saved or pending AI clause of this position whose words are the typed text, if any."""

    document = _document(outputs["read"])
    placeholder = _placeholder(outputs["anonymise"])
    whole = _same_words(text)
    for clause in known:
        if clause.review_id != review_id or clause.position_id != position_id:
            continue
        if clause.after.written_by is not WrittenBy.AI:
            continue
        if _same_words(restore_reply(placeholder, document, clause.after.text)) == whole:
            return clause
    return None


def edit_new_clause(
    *,
    review_id: ReviewId,
    position_id: PositionId,
    text: str,
    outputs: Mapping[str, object],
    playbook: Playbook,
    matches: MatchOutcome,
    parties: tuple[Party, ...],
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
    can_ask: bool,
    confirmed: frozenset[str] = frozenset(),
    save: bool = True,
    known: Sequence[NewClause] = (),
) -> NewClauseSaved | NotAllowed | GateNeedsConfirmation:
    """Check a new clause the user typed. No AI call is made to write it.

    Input:   the review id; the missing position; the typed text; the outputs of
             the review; the playbook; the match outcome; the parties; the run
             dependencies; the detector; the cancel check; whether the AI can be
             used for the re-check; the new personal items that the user
             confirmed; whether to store it.
    Output:  `NewClauseSaved`; `NotAllowed` when the position was found
             (`NOT_MISSING_NOW`); `GateNeedsConfirmation` for a new name.
    Raises:  ValueError for a position that is not in the playbook.
    Effects: AI calls of the re-check, only when `can_ask` is true; one saved new
             clause when `save` is true.
    """

    refused = _position_or_refuse(playbook, matches, position_id)
    if refused is not None:
        return refused
    shared = _Shared(
        review_id=review_id,
        position_id=position_id,
        playbook=playbook,
        outputs=outputs,
        parties=parties,
        deps=deps,
        detector=detector,
        cancel=cancel,
        confirmed=confirmed,
        save=save,
    )
    matched = _pending_ai_clause(
        text,
        known,
        review_id=review_id,
        position_id=position_id,
        outputs=outputs,
    )
    if matched is not None and matched.state is SuggestionState.UNSURE:
        # The AI wording is unsure with its own reason: it is kept as it is (S12D-M4-T5).
        return _store(deps, matched, save=save)
    # The name gate runs first, so that a new name is asked about and not read as a scan failure.
    gate = gate_text(
        text=text,
        outputs=outputs,
        parties=parties,
        detector=detector,
        confirmed=confirmed,
    )
    if isinstance(gate, GateNeedsConfirmation) and matched is None:
        return gate
    # Unchanged AI wording stays the AI's, also while a new name waits for the user.
    writer = WrittenBy.USER if matched is None else WrittenBy.AI
    instruction = None if matched is None else matched.instruction
    typed = text if isinstance(gate, GateNeedsConfirmation) else with_items(gate.text, gate.added)
    no_scan_context = new_clause_scan_context(instruction=None, positions=(), defined_roles=())
    judged = _judge_text(typed, no_scan_context, detector, scan=False)
    return _finish(
        shared,
        instruction=instruction,
        judged=judged,
        writer=writer,
        gate_input=typed,
        can_ask=can_ask,
    )


def recheck_new_clauses(
    *,
    review_id: ReviewId,
    playbook: Playbook,
    matches: MatchOutcome,
    outputs: Mapping[str, object],
    parties: tuple[Party, ...],
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
) -> int:
    """Re-check every saved new clause of one review after a Re-run (12d-M3-T4).

    Input:   the review id; the new playbook; the match outcome of the new run; the
             outputs and the parties of the review (for the name gate); the run
             dependencies; the detector; the cancel check.
    Output:  how many new clauses were saved again.
    Raises:  the errors of the steps and of the AI call.
    Effects: AI calls for a clause that is read, and a saved new clause for each one.

    A clause whose position is no longer in the playbook is not checked. A position
    that is found now makes the clause unsure with `not_missing`. A clause that is
    already unsure for its own reason stays so, with no call. A position whose match
    failed is not missing: the clause is not re-checked. A clause still missing goes
    through the name gate again; an unconfirmed name keeps it not re-checked, with no
    call.
    """

    document = _document(outputs["read"])
    placeholder = _placeholder(outputs["anonymise"])
    saved = 0
    for clause in deps.store.load_new_clauses(review_id):
        replaced = _recheck_one(
            clause,
            review_id=review_id,
            playbook=playbook,
            matches=matches,
            document=document,
            placeholder=placeholder,
            parties=parties,
            outputs=outputs,
            deps=deps,
            detector=detector,
            cancel=cancel,
        )
        deps.store.save_new_clause(replaced)
        saved += 1
    return saved


def _recheck_one(
    clause: NewClause,
    *,
    review_id: ReviewId,
    playbook: Playbook,
    matches: MatchOutcome,
    document: Document,
    placeholder: PlaceholderText,
    parties: tuple[Party, ...],
    outputs: Mapping[str, object],
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
) -> NewClause:
    """The clause after one Re-run: its state, level and flags, saved by the caller."""

    now = deps.clock.now()
    own_flags = tuple(flag for flag in clause.flags if flag is not SuggestionFlag.NOT_MISSING)
    if clause.state is SuggestionState.UNSURE and own_flags:
        # The wording has its own reason (a failed scan, a reference, two clauses, an
        # edit): it stays unsure with that reason, whatever the position does now (12d-M3-T4).
        position = _position_in(playbook, clause.position_id)
        if position is not None and _position_state(matches, position) == "found":
            flags = (*own_flags, SuggestionFlag.NOT_MISSING)
        else:
            flags = own_flags
        return dataclasses.replace(clause, level=None, flags=flags, changed_at=now)
    position = _position_in(playbook, clause.position_id)
    if position is None:
        return dataclasses.replace(
            clause, state=SuggestionState.NOT_RECHECKED, level=None, flags=(), changed_at=now
        )
    state = _position_state(matches, position)
    if state == "found":
        return dataclasses.replace(
            clause,
            state=SuggestionState.UNSURE,
            level=None,
            flags=(SuggestionFlag.NOT_MISSING,),
            changed_at=now,
        )
    if state == "failed":
        return dataclasses.replace(
            clause, state=SuggestionState.NOT_RECHECKED, level=None, flags=(), changed_at=now
        )
    keeps_its_reason = clause.state is SuggestionState.UNSURE and (
        SuggestionFlag.NOT_MISSING not in clause.flags
    )
    if keeps_its_reason:
        return dataclasses.replace(clause, level=None, changed_at=now)
    restored = restore_reply(placeholder, document, clause.after.text)
    gate = gate_text(
        text=restored, outputs=outputs, parties=parties, detector=detector, confirmed=frozenset()
    )
    if isinstance(gate, GateNeedsConfirmation):
        return dataclasses.replace(
            clause, state=SuggestionState.NOT_RECHECKED, level=None, flags=(), changed_at=now
        )
    recheck = recheck_wording(
        review_id=review_id,
        playbook=playbook,
        affected=(clause.position_id,),
        after=gate.text,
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
    if isinstance(recheck, RecheckDone) and recheck.levels:
        return dataclasses.replace(
            clause,
            state=SuggestionState.CHECKED,
            level=recheck.levels[0][1],
            flags=(),
            after=Wording(
                text=with_items(gate.text, gate.added), written_by=clause.after.written_by
            ),
            changed_at=now,
        )
    return dataclasses.replace(
        clause,
        state=SuggestionState.NOT_RECHECKED,
        level=None,
        flags=(),
        after=Wording(text=with_items(gate.text, gate.added), written_by=clause.after.written_by),
        changed_at=now,
    )
