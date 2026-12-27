"""The suggestion lines of the message, and the quotes a rewrite must keep (S11-M4-T5)."""

from collections.abc import Callable, Sequence
from dataclasses import replace

from clause_tracer.core import (
    Clause,
    ClauseId,
    NewClause,
    PositionType,
    Suggestion,
    SuggestionState,
)
from clause_tracer.outputs import AskItem, AskKind, listed_items


def suggestion_wording(after_text: str, clause_number: str | None) -> str:
    """The new wording as one line: the clause number at its start removed, white space joined."""

    one_line = " ".join(after_text.split())
    if clause_number is not None and one_line.startswith(f"{clause_number} "):
        return one_line[len(clause_number) + 1 :]
    return one_line


def _new_clause_line(missing: AskItem, wording: str) -> AskItem:
    """The line of a checked new clause, in the place of the missing line of its position."""

    return replace(
        missing,
        clause_number=None,
        document=None,
        suggestion=suggestion_wording(wording, None),
        clause_id=None,
        kind=AskKind.NEW_CLAUSE,
    )


def message_items(
    *,
    label_items: Sequence[AskItem],
    suggestions: Sequence[Suggestion],
    clauses: Sequence[Clause],
    text_of: Callable[[str], str],
    new_clauses: Sequence[NewClause] = (),
) -> tuple[AskItem, ...]:
    """The label items, then one line for each suggestion that can be asked for.

    Input:   the checklist items of `ask_items`; the saved suggestions; the
             clauses of the split; a function that turns the stored wording
             (placeholder text) into the text of the line: the same text, or
             with the real names put back.
    Output:  the label items, then one `SUGGESTION` item for each suggestion
             whose state is `CHECKED` and that names at least one affected
             position, in clause id order. Its topic, level, position type and
             preferred text are those of the first affected position.
    Raises:  ValueError when a suggestion names a clause that is not in the split.
    Effects: none.
    """

    clause_by_id: dict[ClauseId, Clause] = {clause.id: clause for clause in clauses}
    checked_new: dict[str, NewClause] = {
        str(clause.position_id): clause
        for clause in new_clauses
        if clause.state is SuggestionState.CHECKED
    }
    label_items = tuple(
        _new_clause_line(item, text_of(checked_new[str(item.position_id)].after.text))
        if item.kind is AskKind.MISSING and str(item.position_id) in checked_new
        else item
        for item in label_items
    )
    item_of: dict[str, AskItem] = {}
    for item in label_items:
        if item.kind is not AskKind.UNLOADED_DOCUMENT:
            item_of.setdefault(str(item.position_id), item)
    lines: list[AskItem] = []
    for suggestion in sorted(suggestions, key=lambda saved: saved.clause_id):
        is_askable = suggestion.state is SuggestionState.CHECKED and bool(suggestion.affected)
        if not is_askable:
            continue
        clause = clause_by_id.get(suggestion.clause_id)
        if clause is None:
            raise ValueError(
                f"a suggestion names a clause that is not in the split: {suggestion.clause_id}"
            )
        first = item_of.get(str(suggestion.affected[0]))
        if first is None:
            continue
        wording = suggestion_wording(text_of(suggestion.after.text), clause.number)
        lines.append(
            replace(
                first,
                clause_number=clause.number,
                document=None,
                suggestion=wording,
                clause_id=str(suggestion.clause_id),
                kind=AskKind.SUGGESTION,
            )
        )
    return (*label_items, *lines)


def quotes_to_keep(
    items: Sequence[AskItem], ticked: frozenset[str], hide: Callable[[str], str]
) -> tuple[str, ...]:
    """The wording that a rewrite of the message must keep as it is.

    These are the preferred wording of each ticked words item and the wording of
    each ticked suggestion, passed through `hide`, so that they are in the form
    the AI sees.
    """

    quotes: list[str] = []
    for item in listed_items(items, ticked):
        if item.kind in (AskKind.SUGGESTION, AskKind.NEW_CLAUSE) and item.suggestion is not None:
            quotes.append(hide(item.suggestion))
            continue
        is_words_line = item.position_type is PositionType.WORDS and item.preferred_text is not None
        is_asked_for = item.kind in (AskKind.LABEL, AskKind.MISSING)
        if is_asked_for and is_words_line and item.preferred_text is not None:
            quotes.append(hide(item.preferred_text))
    return tuple(quotes)
