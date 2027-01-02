"""Build a `ReportInput` from the pieces of a review (S11-M6-T2, Spec 4.7).

Input:   the pieces, the user's checks, the saved suggestions and the notes switch.
Output:  one `ReportInput`: real names put back, no placeholder left.
Effects: none.
"""

from collections import Counter
from collections.abc import Mapping, Sequence

from clause_tracer.cli.review_parts import ReviewParts
from clause_tracer.core import (
    CheckDecision,
    Clause,
    ClauseId,
    Evidence,
    NewClause,
    PanelPart,
    PositionCheck,
    PositionId,
    PrivacyMode,
    ReasonCode,
    ReportInput,
    ReportItem,
    ReportMissing,
    ReportNotCovered,
    ReportPrivateMode,
    ReportSuggestion,
    Suggestion,
    Wording,
    WrittenBy,
    counts_as_missing,
)
from clause_tracer.privacy import restore_reply

SENTENCE_ORDER: tuple[PanelPart, ...] = tuple(PanelPart)


def report_private_mode(
    modes: Mapping[str, PrivacyMode], row_mode: PrivacyMode
) -> ReportPrivateMode:
    """The private mode line: the steps' own modes, or the review's mode when no step ran a call.

    Output: On when every step ran on, Off when every step ran off, and Mixed when some did
    each (stage 12d).
    """

    if not modes:
        return ReportPrivateMode.ON if row_mode is PrivacyMode.ON else ReportPrivateMode.OFF
    values = set(modes.values())
    if values == {PrivacyMode.ON}:
        return ReportPrivateMode.ON
    if values == {PrivacyMode.OFF}:
        return ReportPrivateMode.OFF
    return ReportPrivateMode.MIXED


def _topic_of(parts: ReviewParts, position_id: PositionId) -> str:
    """The topic of a playbook position, or an empty text when the playbook has no such position."""

    for position in parts.playbook.positions:
        if position.id == position_id:
            return position.topic
    return ""


def _same_clause(evidence: Sequence[Evidence]) -> bool:
    """True when the second quote of a label lies in the clause of the first."""

    return len(evidence) >= 2 and evidence[1].clause_id == evidence[0].clause_id


def build_report_input(
    parts: ReviewParts,
    *,
    checks: Sequence[PositionCheck],
    suggestions: Sequence[Suggestion],
    include_notes: bool,
    private_mode: ReportPrivateMode,
    new_clauses: Sequence[NewClause] = (),
) -> ReportInput:
    """The report input of one review.

    Each position is a `ReportItem`, or a `ReportMissing` when the match found
    nothing. The quote is the first confirmed quote of the label, from the real
    document. `why` joins the sentences of the panel in their order, with the
    names put back. A clause with no number gives `clause_number=None`. Not-covered
    clauses are counted for each type, most first, then by type name.

    Raises:  ValueError when the labels, the inputs and the panels do not have
             the same positions in the same order, or when evidence names a clause
             that is not in the split.
    """

    clause_by_id: dict[ClauseId, Clause] = {clause.id: clause for clause in parts.clauses}
    check_of: dict[PositionId, PositionCheck] = {check.position_id: check for check in checks}
    panel_of = {panel.position_id: panel for panel in parts.panels}
    ids = [position.id for position in parts.playbook.positions]
    same_positions = ids == [item.position.id for item in parts.inputs] and ids == [
        label.position_id for label in parts.labels
    ]
    if not same_positions:
        raise ValueError("the labels and the inputs do not name the same positions")

    def real(text: str) -> str:
        return restore_reply(parts.placeholder, parts.document, text)

    items: list[ReportItem] = []
    missing: list[ReportMissing] = []
    for position, label_input, label in zip(
        parts.playbook.positions, parts.inputs, parts.labels, strict=True
    ):
        panel = panel_of.get(position.id)
        sentences = [] if panel is None else [part for part in panel.parts]
        why = real(" ".join(part.text for part in sentences))
        why_by_ai = any(part.written_by is WrittenBy.AI for part in sentences)
        check = check_of.get(position.id)
        decision = None if check is None else check.decision
        your_label = None if check is None else check.your_label
        shown = your_label if decision is CheckDecision.CHANGED and your_label else label.level
        if counts_as_missing(position, label_input.match):
            missing.append(
                ReportMissing(topic=position.topic, why=why, level=shown, decision=decision)
            )
            continue
        quote: str | None = None
        condition: str | None = None
        clause_number: str | None = None
        if label.evidence:
            first = label.evidence[0]
            clause = clause_by_id.get(first.clause_id)
            if clause is None:
                raise ValueError(
                    f"evidence names a clause that is not in the split: {first.clause_id}"
                )
            clause_number = clause.number
            quote = parts.document.text[first.quote.start : first.quote.end]
            if ReasonCode.CONDITIONAL_YES in label.reasons and _same_clause(label.evidence):
                # S10B-M1-T5 (item A): the condition of a conditional yes is the second quote.
                second = label.evidence[1]
                condition = parts.document.text[second.quote.start : second.quote.end]
        note: Wording | None = None
        if include_notes and check is not None and check.note is not None:
            note = Wording(text=real(check.note.text), written_by=check.note.written_by)
        items.append(
            ReportItem(
                position_id=position.id,
                topic=position.topic,
                clause_number=clause_number,
                level=label.level,
                pencilled=label.written_by is WrittenBy.AI,
                why_by_ai=why_by_ai,
                quote=quote,
                condition=condition,
                why=why,
                decision=decision,
                your_label=your_label,
                note=note,
            )
        )
    counts = Counter(entry.clause_type for entry in parts.types.items)
    not_covered = tuple(
        ReportNotCovered(clause_type=name, count=count)
        for name, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    )
    report_suggestions = tuple(
        ReportSuggestion(
            clause_number=(
                clause_by_id[saved.clause_id].number if saved.clause_id in clause_by_id else None
            ),
            after=Wording(text=real(saved.after.text), written_by=saved.after.written_by),
            state=saved.state,
        )
        for saved in sorted(suggestions, key=lambda saved: saved.clause_id)
    ) + tuple(
        ReportSuggestion(
            clause_number=None,
            after=Wording(text=real(clause.after.text), written_by=clause.after.written_by),
            state=clause.state,
            topic=real(_topic_of(parts, clause.position_id)),
        )
        for clause in sorted(new_clauses, key=lambda clause: str(clause.position_id))
    )
    return ReportInput(
        review_name=parts.row.name,
        playbook_name=parts.playbook.name,
        playbook_as_of=parts.as_of,
        private_mode=private_mode,
        include_notes=include_notes,
        items=tuple(items),
        missing=tuple(missing),
        not_covered=not_covered,
        suggestions=report_suggestions,
    )
