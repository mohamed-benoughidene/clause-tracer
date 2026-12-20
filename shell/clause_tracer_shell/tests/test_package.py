"""The shell package exists, imports and is typed."""

from pathlib import Path

import clause_tracer_shell


def test_package_imports() -> None:
    assert clause_tracer_shell.__all__ == []


def test_package_is_typed() -> None:
    folder = Path(clause_tracer_shell.__file__).resolve().parent
    assert (folder / "py.typed").is_file()
