"""The PiiDetector contract on the fake (S7-M1-T4) and the real detector (S7-M3-T3)."""

from pathlib import Path

import pytest

import clause_tracer.adapters.presidio
from clause_tracer.adapters.presidio import PresidioDetector
from clause_tracer.core import (
    FakePiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    Span,
)
from tests.contracts.detector_contract import check_detector_contract

TEXT = "Karim Benali signs."

SAMPLE_TEXT = (
    Path(clause_tracer.adapters.presidio.__file__)
    .parent.joinpath("samples", "sample.txt")
    .read_text(encoding="utf-8")
)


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


@pytest.mark.real_model
def test_the_contract_suite_passes_on_the_real_detector() -> None:
    check_detector_contract(PresidioDetector(), SAMPLE_TEXT)
