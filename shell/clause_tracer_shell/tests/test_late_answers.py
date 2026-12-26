"""The late answer to a bridge call whose page has gone, with pywebview's own bridge (S12D-M2-T5).

The real `js_bridge_call` answers from a thread. The stub window raises the error that pywebview
raises when the page has no callback for the answer.
"""

import threading
import time
from collections.abc import Callable
from typing import Any

import pytest
from webview.errors import JavascriptException
from webview.util import js_bridge_call

from clause_tracer_shell import late_answers, selftest

CALLBACK = late_answers.ANSWER_CALLBACK_PREFIX


class _Api:
    def next_events(self, after: int) -> dict[str, object]:
        return {"events": [], "last": after}


class _StubWindow:
    def __init__(self, failure: Callable[[str], BaseException | None]) -> None:
        self._functions: dict[str, Any] = {}
        self._js_api = _Api()
        self.scripts: list[str] = []
        self._failure = failure

    def evaluate_js(self, script: str, callback: Any = None) -> None:
        self.scripts.append(script)
        error = self._failure(script)
        if error is not None:
            raise error


def _late_page(script: str) -> BaseException | None:
    """The page has gone: the callback of the answer is missing."""
    return JavascriptException("missing callback") if script.startswith(CALLBACK) else None


@pytest.fixture
def thread_errors(monkeypatch: pytest.MonkeyPatch) -> list[type[BaseException]]:
    seen: list[type[BaseException]] = []

    def record(args: threading.ExceptHookArgs) -> None:
        seen.append(args.exc_type)

    monkeypatch.setattr(threading, "excepthook", record)
    return seen


def _answer(window: _StubWindow) -> None:
    """Make one bridge call, as the page does, and wait until its answer was sent."""
    js_bridge_call(window, "next_events", [0], "v1")  # type: ignore[arg-type]
    deadline = time.monotonic() + 5
    while not window.scripts and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.1)


def test_a_late_answer_to_a_page_that_left_raises_nothing(
    thread_errors: list[type[BaseException]],
) -> None:
    window = _StubWindow(_late_page)
    late_answers.install(window)

    _answer(window)

    assert thread_errors == []


def test_another_javascript_error_still_raises() -> None:
    window = _StubWindow(lambda script: JavascriptException("other") if "other" in script else None)
    late_answers.install(window)

    with pytest.raises(JavascriptException):
        window.evaluate_js("window.other()")


def test_another_error_on_a_late_answer_still_raises(
    thread_errors: list[type[BaseException]],
) -> None:
    def broken(script: str) -> BaseException | None:
        return RuntimeError("broken") if script.startswith(CALLBACK) else None

    window = _StubWindow(broken)
    late_answers.install(window)

    _answer(window)

    assert thread_errors == [RuntimeError]


def test_the_self_test_recorder_still_reports_the_error(monkeypatch: pytest.MonkeyPatch) -> None:
    reported: list[type[BaseException]] = []
    monkeypatch.setattr(threading, "excepthook", lambda args: reported.append(args.exc_type))
    errors = selftest.record_thread_errors()

    def fail() -> None:
        raise RuntimeError("broken")

    thread = threading.Thread(target=fail)
    thread.start()
    thread.join()

    assert errors == ["RuntimeError: broken"]
    assert reported == [RuntimeError]
