"""The version number stands in three files, and they agree (S12C-M1-T1).

The shell may not import the engine, so it cannot read the engine's number (ADR 0009).
"""

import tomllib
from pathlib import Path

import clause_tracer
from clause_tracer_shell.lifecycle import APP_VERSION

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def test_the_three_version_numbers_are_equal() -> None:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]

    assert {project["version"], clause_tracer.__version__, APP_VERSION} == {project["version"]}
