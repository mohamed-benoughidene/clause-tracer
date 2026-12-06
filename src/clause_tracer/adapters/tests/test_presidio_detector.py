"""Tests for the Presidio detector (stage 7, S7-M3-T2)."""

import re
from dataclasses import fields
from enum import Enum
from typing import Any

import pytest

from clause_tracer.adapters.presidio import IDENTITY, PresidioDetector
from clause_tracer.adapters.presidio import detector as detector_module
from clause_tracer.adapters.presidio.engine import WindowAnalyzer
from clause_tracer.adapters.presidio.windows import Hit, Window, plan_windows
from clause_tracer.core import (
    DetectorError,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    Span,
)


def _analyzer_from_regex(pattern_text: str) -> WindowAnalyzer:
    pattern = re.compile(pattern_text)

    def analyze(window_text: str) -> tuple[Hit, ...]:
        return tuple(
            Hit(start=match.start(), end=match.end(), entity="PERSON")
            for match in pattern.finditer(window_text)
        )

    return analyze


def _person_suggestion(start: int, end: int) -> PiiSuggestion:
    return PiiSuggestion(
        span=Span(start=start, end=end),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )


def test_empty_text_returns_nothing_and_loads_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def load() -> WindowAnalyzer:
        raise AssertionError("the engine must not load for an empty text")

    monkeypatch.setattr(detector_module, "load_engine", load)
    assert PresidioDetector().find("") == ()


def test_engine_loads_once_and_only_on_first_use(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []

    def load() -> WindowAnalyzer:
        calls.append(1)

        def analyze(window_text: str) -> tuple[Hit, ...]:
            return ()

        return analyze

    monkeypatch.setattr(detector_module, "load_engine", load)
    detector = PresidioDetector()
    assert calls == []
    detector.find("Karim Benali signs.")
    detector.find("Karim Benali signs.")
    assert len(calls) == 1


def test_one_window_gives_suggestions() -> None:
    detector = PresidioDetector(analyze=_analyzer_from_regex("Karim Benali"))
    assert detector.find("Karim Benali signs.") == (_person_suggestion(0, 12),)


def test_a_name_cut_by_a_hard_window_end_is_found_whole() -> None:
    text = "a" * 19_990 + "KarimBenali" + "a" * 20_000
    windows = plan_windows(text)
    assert windows[0] == Window(start=0, end=20_000)

    detector = PresidioDetector(analyze=_analyzer_from_regex("Karim[A-Za-z]{0,6}"))
    assert detector.find(text) == (_person_suggestion(19_990, 20_001),)


def test_hits_in_two_windows_are_not_doubled() -> None:
    text = "a" * 19_500 + " Karim Benali " + "a" * 5_000
    detector = PresidioDetector(analyze=_analyzer_from_regex("Karim Benali"))
    assert detector.find(text) == (_person_suggestion(19_501, 19_513),)


def test_engine_error_becomes_detector_error_with_no_text() -> None:
    def fail(window_text: str) -> tuple[Hit, ...]:
        raise RuntimeError("Karim Benali is secret")

    with pytest.raises(DetectorError) as raised:
        PresidioDetector(analyze=fail).find("Karim Benali signs.")

    error = raised.value
    assert error.context == {"reason": "engine_failed", "error": "RuntimeError"}
    assert "Karim" not in repr(error.context)
    assert error.__cause__ is None
    assert error.__suppress_context__ is True


def test_a_detector_error_from_the_engine_passes_through() -> None:
    def fail(window_text: str) -> tuple[Hit, ...]:
        raise DetectorError({"reason": "model_missing"})

    with pytest.raises(DetectorError) as raised:
        PresidioDetector(analyze=fail).find("Karim Benali signs.")
    assert raised.value.context == {"reason": "model_missing"}


def test_engine_load_fault_becomes_engine_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def load() -> WindowAnalyzer:
        raise OSError("Karim Benali is secret")

    monkeypatch.setattr(detector_module, "load_engine", load)
    with pytest.raises(DetectorError) as raised:
        PresidioDetector().find("Karim Benali signs.")

    error = raised.value
    assert error.context == {"reason": "engine_failed", "error": "OSError"}
    assert "Karim" not in repr(error.context)
    assert error.__cause__ is None
    assert error.__suppress_context__ is True


def test_a_detector_error_from_the_load_passes_through(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def load() -> WindowAnalyzer:
        raise DetectorError({"reason": "model_missing"})

    monkeypatch.setattr(detector_module, "load_engine", load)
    with pytest.raises(DetectorError) as raised:
        PresidioDetector().find("Karim Benali signs.")
    assert raised.value.context == {"reason": "model_missing"}


def test_a_hit_outside_its_window_is_bad_result() -> None:
    def analyze(window_text: str) -> tuple[Hit, ...]:
        return (Hit(start=0, end=999, entity="PERSON"),)

    with pytest.raises(DetectorError) as raised:
        PresidioDetector(analyze=analyze).find("a" * 10)
    assert raised.value.context == {"reason": "bad_result"}


def test_a_gap_between_windows_is_not_covered(monkeypatch: pytest.MonkeyPatch) -> None:
    def plan(text: str) -> tuple[Window, ...]:
        return (Window(start=0, end=5), Window(start=7, end=10))

    def analyze(window_text: str) -> tuple[Hit, ...]:
        return ()

    monkeypatch.setattr(detector_module, "plan_windows", plan)
    with pytest.raises(DetectorError) as raised:
        PresidioDetector(analyze=analyze).find("a" * 10)
    assert raised.value.context == {"reason": "not_covered", "windows": 2}


def test_unknown_entity_is_bad_result() -> None:
    def analyze(window_text: str) -> tuple[Hit, ...]:
        return (Hit(start=0, end=4, entity="LOCATION"),)

    with pytest.raises(DetectorError) as raised:
        PresidioDetector(analyze=analyze).find("Rue ")
    assert raised.value.context == {"reason": "bad_result"}


def test_identity_is_the_pinned_text() -> None:
    assert PresidioDetector.identity == IDENTITY


def test_no_engine_call_gets_more_than_one_window() -> None:
    lengths: list[int] = []

    def analyze(window_text: str) -> tuple[Hit, ...]:
        lengths.append(len(window_text))
        return ()

    PresidioDetector(analyze=analyze).find("a " * 50_000)
    assert lengths
    assert max(lengths) <= 20_000


def test_suggestions_hold_no_text() -> None:
    detector = PresidioDetector(analyze=_analyzer_from_regex("Karim Benali"))
    suggestions = detector.find("Karim Benali signs.")
    assert suggestions
    assert not any(
        _holds_plain_text(getattr(item, field.name))
        for item in suggestions
        for field in fields(item)
    )


def _holds_plain_text(value: Any) -> bool:
    is_a_string = isinstance(value, str)
    is_an_enum = isinstance(value, Enum)
    return is_a_string and not is_an_enum
