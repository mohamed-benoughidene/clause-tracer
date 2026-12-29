"""Tests for the start command (S12B-M8-T3)."""

import json
import sys
from pathlib import Path
from typing import Any, cast

import pytest

from clause_tracer_shell import app
from clause_tracer_shell.api import Api
from clause_tracer_shell.window import PywebviewWindow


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


class SlowWindow:
    """A window whose first page comes late: each address is one answer, an error is raised."""

    def __init__(self, answers: list[str | Exception]) -> None:
        self._answers = answers
        self.closed = 0

    def current_url(self) -> str:
        answer = self._answers.pop(0) if len(self._answers) > 1 else self._answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def destroy(self) -> None:
        self.closed += 1


@pytest.fixture
def result_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    out = tmp_path / "result.json"
    monkeypatch.setenv("CT_SHELL_SELFTEST_OUT", str(out))
    monkeypatch.setattr("clause_tracer_shell.selftest.answer_asks", lambda _api, _stop: None)
    return out


def _start(window: SlowWindow) -> None:
    app._selftest_when_ready(cast(Api, object()), cast(PywebviewWindow, window), [])


def test_the_self_test_waits_for_a_window_that_starts_slowly(
    result_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # pywebview gives this error after 20 seconds without a page. The page can still come.
    started: list[str] = []
    monkeypatch.setattr(
        "clause_tracer_shell.selftest.run", lambda _api, *, url, **_rest: started.append(url())
    )
    window = SlowWindow([RuntimeError("Main window failed to start"), "", "file:///p/boot.html"])

    _start(window)

    assert started == ["file:///p/boot.html"]
    assert not result_file.exists(), "a failure was written for a window that opened"


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (RuntimeError("Main window failed to start"), "Main window failed to start"),
        ("file:///p/error.html", "file:///p/error.html"),
    ],
    ids=["no window", "another page"],
)
def test_the_self_test_fails_at_its_limit_and_says_why(
    result_file: Path, monkeypatch: pytest.MonkeyPatch, answer: str | Exception, reason: str
) -> None:
    monkeypatch.setattr(app, "SELFTEST_WAIT_SECONDS", 0.3)
    window = SlowWindow([answer])

    _start(window)

    result = json.loads(result_file.read_text(encoding="utf-8"))
    assert result["ok"] is False
    assert reason in result["error"]
    assert window.closed == 1
