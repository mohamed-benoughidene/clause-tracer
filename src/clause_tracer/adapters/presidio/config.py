"""The pinned Presidio settings of this adapter (ADR 0008).

The adapter never uses the packaged default settings. Every name here has
one value, and the identity text records all of them.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from clause_tracer.core import PlaceholderKind

ENGINE_NAME: Final[str] = "spacy"
LANGUAGE: Final[str] = "en"
MODEL_NAME: Final[str] = "en_core_web_md"
MODEL_VERSION: Final[str] = "3.8.0"
PRESIDIO_VERSION: Final[str] = "2.2.366"
SPACY_VERSION: Final[str] = "3.8.18"
CONFIG_VERSION: Final[int] = 1

MODEL_TO_PRESIDIO: Mapping[str, str] = MappingProxyType({"PERSON": "PERSON", "ORG": "ORGANIZATION"})

PRESIDIO_ENTITIES: Final[tuple[str, ...]] = ("PERSON", "ORGANIZATION")

LABELS_TO_IGNORE: Final[tuple[str, ...]] = (
    "GPE",
    "LOC",
    "FAC",
    "NORP",
    "DATE",
    "TIME",
    "LAW",
    "EVENT",
    "PRODUCT",
    "WORK_OF_ART",
    "LANGUAGE",
    "MONEY",
    "QUANTITY",
    "PERCENT",
    "CARDINAL",
    "ORDINAL",
)

ENTITY_KINDS: Mapping[str, PlaceholderKind] = MappingProxyType(
    {"PERSON": PlaceholderKind.PERSON, "ORGANIZATION": PlaceholderKind.COMPANY}
)

RECOGNISERS: Final[tuple[str, ...]] = ("SpacyRecognizer",)

IDENTITY: Final[str] = (
    f"presidio-analyzer {PRESIDIO_VERSION}; spacy {SPACY_VERSION}; "
    f"{MODEL_NAME} {MODEL_VERSION}; config {CONFIG_VERSION}"
)
