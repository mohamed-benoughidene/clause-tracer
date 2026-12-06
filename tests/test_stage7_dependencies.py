"""Tests for the pinned Presidio stack (stage 7, S7-M2-T2)."""

import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / "pyproject.toml"
LOCK = ROOT / "uv.lock"
CHECK_WORKFLOW = ROOT / ".github" / "workflows" / "check.yml"


def _pyproject() -> dict[str, Any]:
    with PYPROJECT.open("rb") as handle:
        return tomllib.load(handle)


def test_presidio_stack_is_pinned() -> None:
    dependencies = _pyproject()["project"]["dependencies"]
    assert "presidio-analyzer==2.2.366" in dependencies
    assert "spacy==3.8.18" in dependencies
    assert "en-core-web-md==3.8.0" in dependencies


def test_model_wheel_comes_from_the_release_url() -> None:
    url = _pyproject()["tool"]["uv"]["sources"]["en-core-web-md"]["url"]
    assert url.startswith(
        "https://github.com/explosion/spacy-models/releases/download/en_core_web_md-3.8.0/"
    )
    assert url.endswith("en_core_web_md-3.8.0-py3-none-any.whl")


def test_real_model_marker_is_left_out_by_default() -> None:
    addopts = _pyproject()["tool"]["pytest"]["ini_options"]["addopts"]
    assert "not real_model" in " ".join(addopts)


def test_uv_lock_names_the_model() -> None:
    with LOCK.open("rb") as handle:
        packages = tomllib.load(handle)["package"]
    models = [package for package in packages if package["name"] == "en-core-web-md"]
    assert len(models) == 1
    assert models[0]["version"] == "3.8.0"
    assert "en_core_web_md-3.8.0" in models[0]["source"]["url"]


def test_ci_runs_the_real_model_tests() -> None:
    text = CHECK_WORKFLOW.read_text(encoding="utf-8")
    assert text.count('uv run pytest -m "real_model and not timing" -rP') == 2
