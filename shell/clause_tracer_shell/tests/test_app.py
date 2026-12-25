"""Tests for the start command (S12B-M8-T3)."""

import sys
from typing import Any

import pytest

from clause_tracer_shell import app


def test_main_without_pywebview_prints_how_to_install(monkeypatch: Any, capsys: Any) -> None:
    monkeypatch.setitem(sys.modules, "webview", None)

    code = app.main(["--saved-replies", "replies.json"])

    captured = capsys.readouterr()
    assert code == 2
    assert captured.err.count("\n") == 1
    assert "pywebview" in captured.err
    # The reason of the import error, so a broken package can be told from an absent one.
    assert "import of webview halted" in captured.err


def test_the_module_leaves_at_once_with_the_code_of_main(monkeypatch: pytest.MonkeyPatch) -> None:
    import runpy

    left: list[int] = []
    monkeypatch.setattr("clause_tracer_shell.app.main", lambda: 7)
    monkeypatch.setattr("os._exit", left.append)

    runpy.run_module("clause_tracer_shell", run_name="__main__")

    assert left == [7]
