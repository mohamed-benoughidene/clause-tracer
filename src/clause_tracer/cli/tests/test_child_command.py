"""The command line of the child and the runner's source (S5-M2-T6)."""

import sys
from pathlib import Path

import pytest

from clause_tracer.cli.child_runner import child_command

SOURCE = Path(__file__).resolve().parents[1] / "child_runner.py"


def test_child_command_installed() -> None:
    assert child_command(name="a.docx", memory_bytes=5, frozen=False) == [
        sys.executable,
        "-I",
        "-m",
        "clause_tracer.cli._child",
        "--memory-bytes",
        "5",
        "--page-budget-s",
        "5.0",
        "--name=a.docx",
    ]


def test_child_command_frozen() -> None:
    assert child_command(name="a.docx", memory_bytes=5, frozen=True) == [
        sys.executable,
        "--read-child",
        "--memory-bytes",
        "5",
        "--page-budget-s",
        "5.0",
        "--name=a.docx",
    ]


def test_child_command_has_the_page_budget() -> None:
    command = child_command(name="a.docx", memory_bytes=5, page_budget_s=0.3, frozen=False)

    assert command[command.index("--page-budget-s") + 1] == "0.3"
    assert child_command(name="a.docx", memory_bytes=5, frozen=False)[6:8] == [
        "--page-budget-s",
        "5.0",
    ]


def test_no_pickle_no_shell() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    assert "pickle" not in source
    assert "shell=True" not in source
    assert "ProcessPoolExecutor" not in source
    assert "os.fork" not in source


def test_child_command_when_frozen_uses_the_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/app/clause-tracer")
    assert child_command(name="a.docx", memory_bytes=5)[:2] == [
        "/app/clause-tracer",
        "--read-child",
    ]


def test_child_command_when_not_frozen_is_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    command = child_command(name="a.docx", memory_bytes=5)
    assert command[:4] == [sys.executable, "-I", "-m", "clause_tracer.cli._child"]
