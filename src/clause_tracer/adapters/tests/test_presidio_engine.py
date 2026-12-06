"""Tests for the engine loader and its guards (stage 7, S7-M3-T1)."""

import builtins
import importlib.metadata
from typing import Any

import pytest

from clause_tracer.adapters.presidio import engine
from clause_tracer.adapters.presidio.windows import Hit
from clause_tracer.core import DetectorError


def test_missing_model_raises_model_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    def not_found(name: str) -> str:
        raise importlib.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(importlib.metadata, "version", not_found)
    with pytest.raises(DetectorError) as raised:
        engine.check_model()
    assert raised.value.context["reason"] == "model_missing"


def test_wrong_model_version_raises_model_wrong(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "3.7.1")
    with pytest.raises(DetectorError) as raised:
        engine.check_model()
    assert raised.value.context["reason"] == "model_wrong"


def test_right_model_version_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "3.8.0")
    engine.check_model()


def test_build_analyzer_checks_the_model_before_importing_presidio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_check() -> None:
        raise DetectorError({"reason": "model_missing"})

    real_import = builtins.__import__

    def guard(name: str, *args: Any, **kwargs: Any) -> Any:
        if name.startswith("presidio_analyzer"):
            raise AssertionError(f"imported {name}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(engine, "check_model", fail_check)
    monkeypatch.setattr(builtins, "__import__", guard)
    with pytest.raises(DetectorError) as raised:
        engine.build_analyzer()
    assert raised.value.context["reason"] == "model_missing"


@pytest.mark.real_model
def test_the_registry_is_filled_before_the_engine_is_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import presidio_analyzer
    from presidio_analyzer.predefined_recognizers import SpacyRecognizer

    registries: list[list[type[Any]]] = []

    class Recorder:
        def __init__(self, **kwargs: Any) -> None:
            registry = kwargs["registry"]
            registries.append([type(item) for item in registry.recognizers])

    monkeypatch.setattr(presidio_analyzer, "AnalyzerEngine", Recorder)
    engine.build_analyzer()
    assert registries == [[SpacyRecognizer]]


def test_load_engine_returns_hits(monkeypatch: pytest.MonkeyPatch) -> None:
    class StubResult:
        def __init__(self, start: int, end: int, entity_type: str) -> None:
            self.start = start
            self.end = end
            self.entity_type = entity_type

    calls: list[dict[str, Any]] = []

    class StubAnalyzer:
        def analyze(self, **kwargs: Any) -> list[StubResult]:
            calls.append(kwargs)
            return [StubResult(0, 12, "PERSON"), StubResult(20, 33, "ORGANIZATION")]

    monkeypatch.setattr(engine, "build_analyzer", lambda: StubAnalyzer())
    analyze = engine.load_engine()
    hits = analyze("Karim Benali signs. Brightline Studio Ltd pays.")

    assert hits == (
        Hit(start=0, end=12, entity="PERSON"),
        Hit(start=20, end=33, entity="ORGANIZATION"),
    )
    assert calls[0]["language"] == "en"
    assert calls[0]["entities"] == ["PERSON", "ORGANIZATION"]
    assert calls[0]["score_threshold"] == 0.0
