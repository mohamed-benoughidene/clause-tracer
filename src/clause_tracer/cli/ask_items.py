"""The checklist items of a review, built from its labels (S8-M7-T2b, Spec 4.7).

Input:   the label inputs of each position, the labels of the review and the
         clauses of the split.
Output:  one AskItem for each position in playbook order, and one more for each
         outside document of a position. The contract text never reaches an item.
Effects: none (pure; Constitution T1).
"""

from collections.abc import Sequence
from decimal import Decimal

from clause_tracer.core import (
    Clause,
    ClauseId,
    Direction,
    LabelInput,
    NumberRule,
    Position,
    PositionId,
    ToolLabel,
    WordsRule,
    YesNoRule,
    counts_as_missing,
    is_better,
)
from clause_tracer.outputs.message import AskItem, AskKind


def _limit_text(value: Decimal) -> str:
    """The limit as written, without trailing zeros after a point (15.0 gives 15)."""

    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _number_text(rule: NumberRule) -> str:
    """The limit and unit, then "or less" or "or more"; a limit of 0 gets no direction."""

    words = f"{_limit_text(rule.preferred_limit)} {rule.unit.value}"
    if rule.preferred_limit == 0:
        return words
    if rule.direction is Direction.LOWER_IS_BETTER:
        return f"{words} or less"
    return f"{words} or more"


def _yes_no_text(rule: YesNoRule) -> str | None:
    """The answer yes when yes is the better level, no when it is worse, None when equal."""

    if is_better(rule.yes_level, rule.no_level):
        return "yes"
    if is_better(rule.no_level, rule.yes_level):
        return "no"
    return None


def preferred_text(position: Position) -> str | None:
    """The answer or limit that the preferred label asks for (Spec 4.7)."""

    rule = position.rule
    if isinstance(rule, NumberRule):
        return _number_text(rule)
    if isinstance(rule, YesNoRule):
        return _yes_no_text(rule)
    if isinstance(rule, WordsRule):
        return rule.preferred
    raise ValueError(f"unknown rule for position {position.id}")


def _clause_number(label: ToolLabel, clause_by_id: dict[ClauseId, Clause]) -> str | None:
    """The number of the clause of the first evidence, or None without evidence or number."""

    if not label.evidence:
        return None
    clause_id = label.evidence[0].clause_id
    clause = clause_by_id.get(clause_id)
    if clause is None:
        raise ValueError(f"evidence names a clause that is not in the split: {clause_id}")
    return clause.number


def ask_items(
    *,
    inputs: Sequence[LabelInput],
    labels: Sequence[ToolLabel],
    clauses: Sequence[Clause],
) -> tuple[AskItem, ...]:
    """The checklist items: each position, then its outside documents, in playbook order.

    Raises ValueError when a position has no label, or evidence names a clause
    that is not in the split.
    """

    label_by_position: dict[PositionId, ToolLabel] = {label.position_id: label for label in labels}
    clause_by_id: dict[ClauseId, Clause] = {clause.id: clause for clause in clauses}
    items: list[AskItem] = []
    for label_input in inputs:
        position = label_input.position
        label = label_by_position.get(position.id)
        if label is None:
            raise ValueError(f"no label for position {position.id}")
        clause_number = _clause_number(label, clause_by_id)
        kind = AskKind.MISSING if counts_as_missing(position, label_input.match) else AskKind.LABEL
        preferred = preferred_text(position)
        items.append(
            AskItem(
                position_id=position.id,
                topic=position.topic,
                clause_number=clause_number,
                level=label.level,
                position_type=position.type,
                preferred_text=preferred,
                kind=kind,
            )
        )
        for outside in label_input.outside_documents:
            items.append(
                AskItem(
                    position_id=position.id,
                    topic=position.topic,
                    clause_number=clause_number,
                    level=label.level,
                    position_type=position.type,
                    preferred_text=preferred,
                    document=outside.name,
                    kind=AskKind.UNLOADED_DOCUMENT,
                )
            )
    return tuple(items)
