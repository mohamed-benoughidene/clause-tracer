"""Apply the edits of a rewrite reply to the clause text (Spec 4.6, ADR 0011).

The AI sends edits, not a new clause: each edit names a piece of the clause
and the text that replaces it. Code applies them. An edit that does not
match the clause exactly once is refused, so the AI cannot change what it
did not name.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from clause_tracer.core import PLACEHOLDER_CLOSE, PLACEHOLDER_OPEN
from clause_tracer.core.scans import PLACEHOLDER_PATTERN


class EditProblem(StrEnum):
    """Why a set of edits was refused. Each value is the retry note's reason."""

    NO_EDITS = "no_edits"
    EMPTY_OLD = "empty_old"
    NOT_FOUND = "not_found"
    AMBIGUOUS = "ambiguous"
    CUTS_PLACEHOLDER = "cuts_placeholder"
    OVERLAP = "overlap"
    STRAY_MARKER = "stray_marker"
    NO_CHANGE = "no_change"


@dataclass(frozen=True, slots=True, kw_only=True)
class EditsApplied:
    """Every edit matched once; text is the clause after all of them."""

    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class EditsRefused:
    """The edits were refused; edit_number is 1-based, and 0 when no one edit is to blame."""

    problem: EditProblem
    edit_number: int


def _occurrences(text: str, piece: str) -> list[int]:
    """Every start of the piece in the text, overlapping ones included."""

    starts: list[int] = []
    index = text.find(piece)
    while index != -1:
        starts.append(index)
        index = text.find(piece, index + 1)
    return starts


def _cuts_a_placeholder(clause_text: str, start: int, end: int) -> bool:
    """True when the piece overlaps a placeholder without holding all of it."""

    for token in PLACEHOLDER_PATTERN.finditer(clause_text):
        overlaps = start < token.end() and token.start() < end
        holds_all = start <= token.start() and token.end() <= end
        if overlaps and not holds_all:
            return True
    return False


def apply_edits(clause_text: str, edits: Sequence[tuple[str, str]]) -> EditsApplied | EditsRefused:
    """Apply (old, new) edits to the clause text, all against the original text.

    Input:   the clause text; the edits as (old, new) pairs in the AI's order.
    Output:  EditsApplied with the new text, or EditsRefused with the first
             problem found. An edit is checked in this order: an empty list
             is NO_EDITS; an empty `old` is EMPTY_OLD; an `old` that is not in
             the clause is NOT_FOUND; one that is in it more than once, even
             overlapping itself, is AMBIGUOUS; one that cuts into a
             placeholder without holding all of it is CUTS_PLACEHOLDER. Then
             two edits whose pieces overlap are OVERLAP (the number is the
             edit whose piece starts later). A result with a placeholder
             marker outside a whole placeholder is STRAY_MARKER (edit number
             0), and a result equal to the clause is NO_CHANGE. Matching is
             exact: no case or space folding. Every `old` is looked up in the
             original clause, so one edit never sees the text of another.
    Raises:  Nothing.
    Effects: None.
    """

    if not edits:
        return EditsRefused(problem=EditProblem.NO_EDITS, edit_number=0)
    spans: list[tuple[int, int, int, str]] = []
    for number, (old, new) in enumerate(edits, start=1):
        if old == "":
            return EditsRefused(problem=EditProblem.EMPTY_OLD, edit_number=number)
        starts = _occurrences(clause_text, old)
        if not starts:
            return EditsRefused(problem=EditProblem.NOT_FOUND, edit_number=number)
        if len(starts) > 1:
            return EditsRefused(problem=EditProblem.AMBIGUOUS, edit_number=number)
        end = starts[0] + len(old)
        if _cuts_a_placeholder(clause_text, starts[0], end):
            return EditsRefused(problem=EditProblem.CUTS_PLACEHOLDER, edit_number=number)
        spans.append((starts[0], end, number, new))
    spans.sort()
    for earlier, later in zip(spans, spans[1:], strict=False):
        if later[0] < earlier[1]:
            return EditsRefused(problem=EditProblem.OVERLAP, edit_number=later[2])
    pieces: list[str] = []
    position = 0
    for start, end, _number, new in spans:
        pieces.append(clause_text[position:start])
        pieces.append(new)
        position = end
    pieces.append(clause_text[position:])
    result = "".join(pieces)
    leftover = PLACEHOLDER_PATTERN.sub("", result)
    if PLACEHOLDER_OPEN in leftover or PLACEHOLDER_CLOSE in leftover:
        return EditsRefused(problem=EditProblem.STRAY_MARKER, edit_number=0)
    if result == clause_text:
        return EditsRefused(problem=EditProblem.NO_CHANGE, edit_number=0)
    return EditsApplied(text=result)


def refusal_note(refusal: EditsRefused) -> str:
    """The retry note for a refusal: `edit 2: not_found`, or the reason alone."""

    if refusal.edit_number == 0:
        return refusal.problem.value
    return f"edit {refusal.edit_number}: {refusal.problem.value}"
