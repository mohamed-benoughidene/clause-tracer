"""The re-check of one rewritten clause against its affected positions (S11-M3-T5)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from clause_tracer.adapters.storage.codec import encode
from clause_tracer.checking.sent_text import build_sent_text
from clause_tracer.cli.labelling import label_inputs
from clause_tracer.cli.pipeline import extract_step, judge_step
from clause_tracer.cli.steps import AiCaller, CallSettings, StepCall
from clause_tracer.core import (
    CancelCheck,
    ClauseId,
    ExtractionOutcome,
    JudgeOutcome,
    Level,
    MatchFound,
    MatchOutcome,
    Playbook,
    PositionId,
    PositionMatch,
    RawKind,
    ReviewId,
    SentTextRecord,
    label_all,
    unreadable_spans,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import anonymise


@dataclass(frozen=True, slots=True, kw_only=True)
class RecheckDone:
    """The level that each affected position gets from the new wording."""

    levels: tuple[tuple[PositionId, Level], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class RecheckRefused:
    """The new wording does not read as exactly one clause, so it is not re-checked."""


def recheck_wording(
    *,
    review_id: ReviewId,
    playbook: Playbook,
    affected: Sequence[PositionId],
    after: str,
    caller_for: Callable[[str], AiCaller],
    settings_for: Callable[[str], CallSettings],
    cancel: CancelCheck,
) -> RecheckDone | RecheckRefused:
    """Re-check the new wording of one clause against the positions it affects.

    Input:   the review id; the playbook; the affected position ids, sorted;
             the new wording as placeholder text (what the suggestion stores);
             a function from a step name to its AI caller and one to its
             settings (`extract` and `judge` may use different models); the
             cancel check.
    Output:  `RecheckDone` with one level for each affected position, in the
             order of `affected`; or `RecheckRefused` when `after` does not
             split into exactly one clause.
    Raises:  `ReviewCancelled`, and the errors of the extract and judge steps.
    Effects: the AI calls of the extract and judge steps, through `ai`.

    The wording is read as a document of its own, so every quote and span
    points into `after`, never into the contract file. `after` holds
    placeholders already: it is anonymised with no entities, and the marker
    characters of its tokens become the escapes of `privacy`, so nothing
    new leaves the computer. The match is made by code: each affected
    position is found in the one clause.
    """

    document = read_pasted_text(after)
    clauses = split_clauses(document)
    if len(clauses) != 1:
        return RecheckRefused()
    clause_id: ClauseId = clauses[0].id
    placeholder = anonymise(document, ())
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    matches = MatchOutcome(
        matches=tuple(
            PositionMatch(
                position_id=position_id,
                result=MatchFound(position_id=position_id, clause_ids=(clause_id,)),
            )
            for position_id in affected
        ),
        governing_law=(),
        dropped_ids=0,
    )
    wanted = set(affected)
    narrowed = replace(
        playbook, positions=tuple(item for item in playbook.positions if item.id in wanted)
    )
    outputs: dict[str, object] = {
        "read": document,
        "split": clauses,
        "anonymise": placeholder,
        "sent_text": SentTextRecord(
            text=sent.text,
            to_placeholder=sent.to_placeholder,
            to_placeholder_end=sent.to_placeholder_end,
        ),
        "match": matches,
    }

    def call_for(step: str) -> StepCall:
        return StepCall(
            review_id=review_id,
            raw={RawKind.PLAYBOOK_SNAPSHOT: (encode(narrowed),)},
            outputs=outputs,
            ai=caller_for(step),
            cancel=cancel,
            settings=settings_for(step),
        )

    extraction = extract_step().run(call_for("extract"))
    judged = judge_step().run(call_for("judge"))
    if not isinstance(extraction, ExtractionOutcome) or not isinstance(judged, JudgeOutcome):
        raise TypeError("the extract and judge steps return their outcomes")
    inputs = label_inputs(
        playbook=narrowed,
        matches=matches,
        extraction=extraction,
        judged=judged,
        link_map=map_links(document, clauses),
        clauses=clauses,
    )
    labels = {
        label.position_id: label.level
        for label in label_all(narrowed, inputs, unreadable_spans(document))
    }
    return RecheckDone(levels=tuple((position_id, labels[position_id]) for position_id in affected))
