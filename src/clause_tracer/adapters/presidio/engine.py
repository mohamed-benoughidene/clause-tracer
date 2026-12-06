"""The Presidio engine, its guards and the function that runs one window (ADR 0008)."""

import importlib.metadata
import os
from collections.abc import Callable
from typing import Any

from clause_tracer.core import DetectorError

from .config import (
    LABELS_TO_IGNORE,
    LANGUAGE,
    MODEL_NAME,
    MODEL_TO_PRESIDIO,
    MODEL_VERSION,
    PRESIDIO_ENTITIES,
)
from .windows import Hit

WindowAnalyzer = Callable[[str], tuple[Hit, ...]]


def check_model() -> None:
    """Check that the pinned model is installed, before any Presidio import.

    A missing model raises `DetectorError` with reason `model_missing`; a model
    of another version raises it with reason `model_wrong`. The check runs first
    so that Presidio's own loader can never reach its model download call.
    """

    try:
        version = importlib.metadata.version(MODEL_NAME)
    except importlib.metadata.PackageNotFoundError:
        raise DetectorError({"reason": "model_missing"}) from None
    if version != MODEL_VERSION:
        raise DetectorError({"reason": "model_wrong"})


def build_analyzer() -> Any:
    """Build the Presidio engine with the pinned settings and no download.

    Only `SpacyRecognizer` is registered, and it is registered before the
    engine is built: an empty registry would make `AnalyzerEngine` load every
    predefined recogniser, including the email one that calls `tldextract`.
    """

    check_model()
    os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")
    from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
    from presidio_analyzer.nlp_engine import NerModelConfiguration, SpacyNlpEngine
    from presidio_analyzer.predefined_recognizers import SpacyRecognizer

    nlp_engine = SpacyNlpEngine(
        models=[{"lang_code": LANGUAGE, "model_name": MODEL_NAME}],
        ner_model_configuration=NerModelConfiguration(
            labels_to_ignore=list(LABELS_TO_IGNORE),
            model_to_presidio_entity_mapping=dict(MODEL_TO_PRESIDIO),
            low_score_entity_names=[],
            low_confidence_score_multiplier=1.0,
            default_score=0.85,
        ),
    )
    registry = RecognizerRegistry(supported_languages=[LANGUAGE])
    registry.add_recognizer(
        SpacyRecognizer(supported_language=LANGUAGE, supported_entities=list(PRESIDIO_ENTITIES))
    )
    nlp_engine.load()
    return AnalyzerEngine(
        registry=registry,
        nlp_engine=nlp_engine,
        supported_languages=[LANGUAGE],
        default_score_threshold=0.0,
    )


def load_engine() -> WindowAnalyzer:
    """Load the engine once and return a function that analyzes one window."""

    analyzer = build_analyzer()

    def analyze(window_text: str) -> tuple[Hit, ...]:
        results = analyzer.analyze(
            text=window_text,
            language=LANGUAGE,
            entities=list(PRESIDIO_ENTITIES),
            score_threshold=0.0,
        )
        return tuple(
            Hit(start=result.start, end=result.end, entity=result.entity_type) for result in results
        )

    return analyze
