"""Tests for the start command (S12B-M8-T3)."""

import sys
from typing import Any

from clause_tracer_shell import app


def test_main_without_pywebview_prints_how_to_install(monkeypatch: Any, capsys: Any) -> None:
    monkeypatch.setitem(sys.modules, "webview", None)

    code = app.main(["--saved-replies", "replies.json"])

    captured = capsys.readouterr()
    assert code == 2
    assert captured.err.count("\n") == 1
    assert "pywebview" in captured.err
