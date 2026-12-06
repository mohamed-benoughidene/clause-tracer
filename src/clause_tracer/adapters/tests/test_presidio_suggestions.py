"""Tests for turning hits into suggestions (stage 7, S7-M2-T5)."""

import pytest

from clause_tracer.adapters.presidio.suggestions import to_suggestions
from clause_tracer.adapters.presidio.windows import Hit
from clause_tracer.core import (
    DetectorError,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    Span,
)


def test_person_hit_becomes_a_person_suggestion() -> None:
    hits = (Hit(start=0, end=12, entity="PERSON"),)
    assert to_suggestions(hits) == (
        PiiSuggestion(
            span=Span(start=0, end=12),
            kind=PlaceholderKind.PERSON,
            source=PiiSource.NER,
        ),
    )


def test_organization_becomes_company() -> None:
    hits = (Hit(start=5, end=9, entity="ORGANIZATION"),)
    assert to_suggestions(hits) == (
        PiiSuggestion(
            span=Span(start=5, end=9),
            kind=PlaceholderKind.COMPANY,
            source=PiiSource.NER,
        ),
    )


def test_unknown_entity_raises_bad_result() -> None:
    with pytest.raises(DetectorError) as raised:
        to_suggestions((Hit(start=0, end=4, entity="LOCATION"),))
    assert raised.value.context["reason"] == "bad_result"


def test_no_hits_give_an_empty_tuple() -> None:
    assert to_suggestions(()) == ()
