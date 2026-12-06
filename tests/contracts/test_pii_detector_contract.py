"""The PiiDetector contract on the fake (S7-M1-T4)."""

import pytest

from clause_tracer.core import (
    FakePiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    Span,
)
from tests.contracts.detector_contract import check_detector_contract

TEXT = "Karim Benali signs."


def test_fake_detector_meets_the_contract() -> None:
    suggestion = PiiSuggestion(
        span=Span(start=0, end=12),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    check_detector_contract(FakePiiDetector({TEXT: (suggestion,)}), TEXT)


def test_contract_catches_a_span_past_the_end() -> None:
    past_the_end = PiiSuggestion(
        span=Span(start=0, end=99),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    with pytest.raises(AssertionError):
        check_detector_contract(FakePiiDetector({TEXT: (past_the_end,)}), TEXT)


def test_contract_catches_a_wrong_kind() -> None:
    wrong_kind = PiiSuggestion(
        span=Span(start=0, end=12),
        kind=PlaceholderKind.EMAIL,
        source=PiiSource.NER,
    )
    with pytest.raises(AssertionError, match="suggestion 0"):
        check_detector_contract(FakePiiDetector({TEXT: (wrong_kind,)}), TEXT)


def test_contract_catches_an_unsorted_result() -> None:
    later = PiiSuggestion(
        span=Span(start=10, end=16),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    earlier = PiiSuggestion(
        span=Span(start=0, end=5),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    with pytest.raises(AssertionError):
        check_detector_contract(FakePiiDetector({TEXT: (later, earlier)}), TEXT)
