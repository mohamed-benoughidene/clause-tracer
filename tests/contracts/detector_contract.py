"""The PiiDetector behaviour suite (S7-M1-T4, T3, ADR 0008, ADR 0013).

Run against the fake, and against the real Presidio adapter on CI.
"""

from clause_tracer.core import PiiDetector, PiiSource, PiiSuggestion, PlaceholderKind


def check_detector_contract(detector: PiiDetector, text: str) -> None:
    """Assert the behaviour every PiiDetector must show for one text."""

    first = detector.find(text)
    assert isinstance(first, tuple), "the result is a tuple"
    for index, suggestion in enumerate(first):
        assert isinstance(suggestion, PiiSuggestion), f"suggestion {index} is a PiiSuggestion"
        span = suggestion.span
        assert 0 <= span.start < span.end <= len(text), (
            f"suggestion {index} span {span.start} to {span.end} is inside the text"
        )
        assert suggestion.source is PiiSource.NER, (
            f"suggestion {index} span {span.start} to {span.end} has source NER"
        )
        assert suggestion.kind in (PlaceholderKind.PERSON, PlaceholderKind.COMPANY), (
            f"suggestion {index} span {span.start} to {span.end} has kind PERSON or COMPANY"
        )
    keys = [(suggestion.span.start, suggestion.span.end) for suggestion in first]
    assert keys == sorted(keys), "the result is sorted by start, then end"
    assert detector.find(text) == first, "two calls give equal results"
    assert detector.find("") == (), "an empty text gives no suggestion"
