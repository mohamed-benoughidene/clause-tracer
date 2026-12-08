"""The clause of a span, in `links` (S8-M5-T4)."""

from clause_tracer.core import (
    Clause,
    ClauseId,
    Sentence,
    SentenceId,
    Span,
)
from clause_tracer.links import clause_of_span


def _clause(clause_id: str, start: int, end: int, *, level: int = 1) -> Clause:
    return Clause(
        id=ClauseId(clause_id),
        number=None,
        heading=None,
        level=level,
        parent_id=None,
        span=Span(start=start, end=end),
        numbering_source="test",
        sentences=(Sentence(id=SentenceId(f"{clause_id}.s1"), span=Span(start=start, end=end)),),
    )


def test_clause_of_span_picks_the_deepest_clause() -> None:
    clauses = (
        _clause("outer", 0, 100, level=1),
        _clause("inner", 10, 50, level=2),
        _clause("other", 200, 300, level=1),
    )
    assert clause_of_span(clauses, Span(start=20, end=30)) == ClauseId("inner")
    assert clause_of_span(clauses, Span(start=60, end=70)) == ClauseId("outer")
    assert clause_of_span(clauses, Span(start=400, end=410)) is None
