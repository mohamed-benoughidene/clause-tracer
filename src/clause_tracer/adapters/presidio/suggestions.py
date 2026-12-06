"""Turn the engine's hits into suggestions for the privacy placeholders (ADR 0008)."""

from collections.abc import Sequence

from clause_tracer.core import (
    DetectorError,
    PiiSource,
    PiiSuggestion,
    Span,
)

from .config import ENTITY_KINDS
from .windows import Hit


def to_suggestions(hits: Sequence[Hit]) -> tuple[PiiSuggestion, ...]:
    """Map each hit to a suggestion with a span and a placeholder kind, and no text."""

    suggestions: list[PiiSuggestion] = []
    for hit in hits:
        kind = ENTITY_KINDS.get(hit.entity)
        if kind is None:
            raise DetectorError({"reason": "bad_result"})
        suggestions.append(
            PiiSuggestion(
                span=Span(start=hit.start, end=hit.end),
                kind=kind,
                source=PiiSource.NER,
            )
        )
    return tuple(suggestions)
