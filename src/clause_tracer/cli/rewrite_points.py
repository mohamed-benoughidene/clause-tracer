"""What one clause rewrite is aimed at (S11-M3-T1)."""

from collections.abc import Sequence

from clause_tracer.checking.sent_text import SentText, sent_span_of
from clause_tracer.core import (
    Clause,
    ClauseId,
    Level,
    MatchFound,
    MatchOutcome,
    MatchUnconfirmed,
    NumberRule,
    PlaceholderText,
    Position,
    PositionId,
    PositionType,
    WordsRule,
    YesNoRule,
    original_to_sent_span,
)
from clause_tracer.writing import RewritePoint


def rewrite_point(position: Position) -> RewritePoint | None:
    """The preferred wording of one position, or None when it has none.

    A number position gives its preferred limit and unit, such as `30 days`. A
    yes/no position gives its question and the answer whose level is
    preferred. A words position gives its preferred sentence. A yes/no
    position that prefers neither answer gives None. The topic is the
    playbook's own text: `cli` hides the review's names in it before it is sent.
    """

    rule = position.rule
    if position.type is PositionType.NUMBER and isinstance(rule, NumberRule):
        return RewritePoint(
            topic=position.topic,
            preferred=f"{rule.preferred_limit.normalize():f} {rule.unit.value}",
        )
    if position.type is PositionType.YES_NO and isinstance(rule, YesNoRule):
        if rule.yes_level is Level.PREFERRED:
            answer = "Yes"
        elif rule.no_level is Level.PREFERRED:
            answer = "No"
        else:
            return None
        return RewritePoint(topic=position.topic, preferred=f"{rule.question} Answer: {answer}")
    if position.type is PositionType.WORDS and isinstance(rule, WordsRule):
        return RewritePoint(topic=position.topic, preferred=rule.preferred)
    return None


def affected_positions(matches: MatchOutcome, clause_id: ClauseId) -> tuple[PositionId, ...]:
    """The positions whose match names the clause, sorted, with no repeat.

    A position counts when its match is found in the clause, or unconfirmed
    with the clause among the clauses to read.
    """

    found: set[PositionId] = set()
    for item in matches.matches:
        result = item.result
        is_found_here = isinstance(result, MatchFound) and clause_id in result.clause_ids
        is_unconfirmed_here = (
            isinstance(result, MatchUnconfirmed) and clause_id in result.clauses_to_read
        )
        if is_found_here or is_unconfirmed_here:
            found.add(item.position_id)
    return tuple(sorted(found))


def points_for(
    positions: Sequence[Position],
    affected: Sequence[PositionId],
    levels: dict[PositionId, Level],
) -> tuple[RewritePoint, ...]:
    """The points of a rewrite: each affected position that is not at its preferred level.

    `levels` holds the current label of each position. A position with no
    entry counts as not preferred. The order is the playbook's order.
    """

    wanted = set(affected)
    points: list[RewritePoint] = []
    for position in positions:
        if position.id not in wanted or levels.get(position.id) is Level.PREFERRED:
            continue
        point = rewrite_point(position)
        if point is not None:
            points.append(point)
    return tuple(points)


def rewrite_text_of(clause: Clause, placeholder: PlaceholderText, sent: SentText) -> str | None:
    """The text of the clause that the AI sees and the edits match, or None.

    It is the clause's slice of the placeholder text. When the sent text of
    that slice is not the same string (hidden text, invisible characters or
    page furniture were taken out), the clause cannot be rewritten and the
    answer is None.
    """

    placeholder_span = original_to_sent_span(placeholder.segments, clause.span)
    if placeholder_span is None:
        return None
    sent_span = sent_span_of(sent, placeholder_span)
    if sent_span is None:
        return None
    from_placeholder = placeholder.text[placeholder_span.start : placeholder_span.end]
    from_sent = sent.text[sent_span.start : sent_span.end]
    return from_placeholder if from_placeholder == from_sent else None
