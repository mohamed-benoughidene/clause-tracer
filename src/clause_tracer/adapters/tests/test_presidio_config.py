"""Tests for the pinned Presidio settings (stage 7, S7-M2-T3)."""

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from clause_tracer.adapters.presidio import config

PYPROJECT = Path(__file__).resolve().parents[4] / "pyproject.toml"


def _pins() -> dict[str, str]:
    with PYPROJECT.open("rb") as handle:
        dependencies = tomllib.load(handle)["project"]["dependencies"]
    return {
        name: version
        for text in dependencies
        for name, _separator, version in (text.partition("=="),)
        if version
    }


def test_identity_text() -> None:
    assert (
        config.IDENTITY == "presidio-analyzer 2.2.366; spacy 3.8.18; en_core_web_md 3.8.0; config 1"
    )


def test_ignored_labels_and_mapped_labels_do_not_overlap() -> None:
    assert set(config.LABELS_TO_IGNORE).isdisjoint(config.MODEL_TO_PRESIDIO)
    assert len(set(config.LABELS_TO_IGNORE)) == 16


def test_versions_match_pyproject() -> None:
    pins = _pins()
    assert pins["presidio-analyzer"] == config.PRESIDIO_VERSION
    assert pins["spacy"] == config.SPACY_VERSION
    assert pins["en-core-web-md"] == config.MODEL_VERSION


def test_every_mapped_entity_has_a_kind() -> None:
    assert (
        set(config.MODEL_TO_PRESIDIO.values())
        == set(config.PRESIDIO_ENTITIES)
        == set(config.ENTITY_KINDS)
    )


def test_mappings_are_read_only() -> None:
    with pytest.raises(TypeError):
        config.MODEL_TO_PRESIDIO["X"] = "X"  # type: ignore[index]


def test_config_imports_no_presidio_or_spacy() -> None:
    code = (
        "import clause_tracer.adapters.presidio.config, sys; "
        "print('spacy' in sys.modules or 'presidio_analyzer' in sys.modules)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "False"
