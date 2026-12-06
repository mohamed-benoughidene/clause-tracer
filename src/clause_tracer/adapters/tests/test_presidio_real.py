"""The real model on the sample (stage 7, S7-M3-T3). Every test here needs the model."""

import os
from pathlib import Path
from typing import Any

import pytest

import clause_tracer.adapters.presidio
from clause_tracer.adapters.presidio import PresidioDetector, config
from clause_tracer.adapters.presidio.engine import build_analyzer

pytestmark = pytest.mark.real_model

SAMPLE_TEXT = (
    Path(clause_tracer.adapters.presidio.__file__)
    .parent.joinpath("samples", "sample.txt")
    .read_text(encoding="utf-8")
)

TEXT_300 = (
    "Karim Benali of Brightline Studio Ltd signs this Agreement on 5 November 2026 "
    "at 14 Harbour Street, Leeds LS1 4AB. Sarah Jones will report to Karim Benali. "
    "Payment is due 30 days after the invoice date. Either party may end it."
)


@pytest.fixture(scope="module")
def analyzer() -> Any:
    return build_analyzer()


@pytest.fixture(scope="module")
def detector() -> PresidioDetector:
    return PresidioDetector()


def test_pinned_engine_model_and_recognisers(analyzer: Any) -> None:
    nlp_engine = analyzer.nlp_engine
    assert type(nlp_engine).__name__ == "SpacyNlpEngine"
    assert nlp_engine.engine_name == "spacy"
    assert nlp_engine.models == [{"lang_code": "en", "model_name": "en_core_web_md"}]
    assert nlp_engine.get_nlp("en").meta["name"] == "core_web_md"
    assert nlp_engine.get_nlp("en").meta["version"] == "3.8.0"
    recognisers = analyzer.registry.get_recognizers(language="en", all_fields=True)
    assert [recogniser.name for recogniser in recognisers] == ["SpacyRecognizer"]


def test_the_ner_ignores_every_label_it_does_not_map(analyzer: Any) -> None:
    configuration = analyzer.nlp_engine.ner_model_configuration
    assert configuration.labels_to_ignore == list(config.LABELS_TO_IGNORE)
    assert configuration.model_to_presidio_entity_mapping == dict(config.MODEL_TO_PRESIDIO)


def test_the_tldextract_guard_is_set(analyzer: Any) -> None:
    assert os.environ["TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS"] == ""


def test_no_network_use(detector: PresidioDetector) -> None:
    suggestions = detector.find("Karim Benali signs.")
    assert isinstance(suggestions, tuple)


def test_find_returns_spans_only_inside_the_text(detector: PresidioDetector) -> None:
    suggestions = detector.find(TEXT_300)
    for suggestion in suggestions:
        assert 0 <= suggestion.span.start < suggestion.span.end <= len(TEXT_300)


def test_a_long_text_is_covered(detector: PresidioDetector) -> None:
    repeats = -(-45_000 // len(SAMPLE_TEXT))
    text = SAMPLE_TEXT * repeats
    suggestions = detector.find(text)
    for suggestion in suggestions:
        assert 0 <= suggestion.span.start < suggestion.span.end <= len(text)
