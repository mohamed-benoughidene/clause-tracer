"""The PiiDetector behaviour suite (S7-M1-T4, T3, ADR 0008, ADR 0013).

Run against the fake, and against the real Presidio adapter on CI.
"""

from clause_tracer.core import PiiDetector, PiiSource, PiiSuggestion


def check_detector_contract(detector: PiiDetector, text: str) -> None:
    """Assert the behaviour every PiiDetector must show for one text."""

    first = detector.find(text)
    assert isinstance(first, tuple), "the result is a tuple"
    for suggestion in first:
        assert isinstance(suggestion, PiiSuggestion)
        span = suggestion.span
        assert 0 <= span.start < span.end <= len(text)
        assert suggestion.source is PiiSource.NER
    keys = [(suggestion.span.start, suggestion.span.end) for suggestion in first]
    assert keys == sorted(keys), "the result is sorted by start, then end"
    assert detector.find(text) == first, "two calls give equal results"
    assert detector.find("") == (), "an empty text gives no suggestion"
