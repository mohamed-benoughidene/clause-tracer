"""The clause of a span (S8-M5-T4).

`links` already knows every clause and its span, so it answers which clause
holds a span. `checking` keeps its own copy of the ten-line rule, because the
module rules forbid it to import `links`; a `cli` test compares the two.
"""

from collections.abc import Sequence

from clause_tracer.core import Clause, ClauseId, Span


def clause_of_span(clauses: Sequence[Clause], span: Span) -> ClauseId | None:
    """The smallest clause that contains the span, or None.

    Input:   the clauses of one document, and a span of its text.
    Output:  the id of the clause with the deepest level that contains the
             span; on a tie, the narrowest one, then the first in the list.
             None when no clause contains it.
    Raises:  nothing.
    Effects: none (T1).
    """

    containing = [
        clause
        for clause in clauses
        if clause.span.start <= span.start and span.end <= clause.span.end
    ]
    if not containing:
        return None
    smallest = min(
        containing,
        key=lambda clause: (-clause.level, clause.span.end - clause.span.start),
    )
    return smallest.id
