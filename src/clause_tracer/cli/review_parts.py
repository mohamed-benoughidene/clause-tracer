"""The stored pieces of a finished review that a report needs (S11-M6-T1).

Input:   a review store and a review id.
Output:  the pieces, or None when the review has not run far enough.
Effects: reads the store.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.labelling import label_inputs
from clause_tracer.core import (
    Clause,
    ClauseTypes,
    Document,
    ExtractionOutcome,
    JudgeOutcome,
    LabelInput,
    LinkMap,
    MatchOutcome,
    PlaceholderText,
    Playbook,
    PositionPanel,
    RawKind,
    ReviewId,
    ReviewRow,
    ReviewStore,
    ToolLabel,
    label_all,
    unreadable_spans,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewParts:
    """What the steps of one sent review saved, decoded, in playbook order."""

    row: ReviewRow
    playbook: Playbook
    as_of: datetime
    document: Document
    placeholder: PlaceholderText
    clauses: tuple[Clause, ...]
    inputs: tuple[LabelInput, ...]
    labels: tuple[ToolLabel, ...]
    panels: tuple[PositionPanel, ...]
    types: ClauseTypes


def match_outcome(outputs: Mapping[str, object]) -> MatchOutcome:
    """The match outcome of a review's outputs.

    Input:   the outputs of the sent steps.
    Output:  the saved match outcome.
    Raises:  TypeError when the match step did not run.
    Effects: none.
    """

    value = outputs.get("match")
    if not isinstance(value, MatchOutcome):
        raise TypeError("the match step did not return its outcome")
    return value


def load_review_parts(store: ReviewStore, review_id: ReviewId) -> ReviewParts | None:
    """The pieces of a review that has run every step, or None when one is missing.

    `as_of` is the time the playbook snapshot was saved. The labels are made again
    from the saved inputs with `label_all`, as `stored_labels` does.
    """

    row = store.load_review(review_id)
    snapshots = store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
    if row is None or not snapshots:
        return None

    def derived[T](step: str, shape: type[T]) -> T | None:
        record = store.load_latest_derived(review_id, step)
        if record is None:
            return None
        return decode(record.output, shape, part="derived")

    document = derived("read", Document)
    clauses = derived("split", tuple[Clause, ...])
    placeholder = derived("anonymise", PlaceholderText)
    matches = derived("match", MatchOutcome)
    extraction = derived("extract", ExtractionOutcome)
    judged = derived("judge", JudgeOutcome)
    link_map = derived("links", LinkMap)
    panels = derived("text", tuple[PositionPanel, ...])
    types = derived("types", ClauseTypes)
    if (
        document is None
        or clauses is None
        or placeholder is None
        or matches is None
        or extraction is None
        or judged is None
        or link_map is None
        or panels is None
        or types is None
    ):
        return None
    playbook = decode(snapshots[-1].payload, Playbook, part="playbook_snapshot")
    inputs = label_inputs(
        playbook=playbook,
        matches=matches,
        extraction=extraction,
        judged=judged,
        link_map=link_map,
        clauses=clauses,
    )
    labels = label_all(playbook, inputs, unreadable_spans(document))
    return ReviewParts(
        row=row,
        playbook=playbook,
        as_of=snapshots[-1].saved_at,
        document=document,
        placeholder=placeholder,
        clauses=clauses,
        inputs=tuple(inputs),
        labels=tuple(labels),
        panels=panels,
        types=types,
    )
