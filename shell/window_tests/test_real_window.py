"""The real window, driven through the engine only (S12B-M8-T4).

Marked `window`: it needs a display and pywebview, so it runs only with `-m window`,
under a virtual display on CI.
"""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.saved_replies import save_saved_replies
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from clause_tracer_shell.lifecycle import engine_command
from clause_tracer_shell.wire import encode_request

try:
    import webview  # noqa: F401

    HAS_WEBVIEW = True
except ImportError:
    HAS_WEBVIEW = False

pytestmark = [
    pytest.mark.window,
    pytest.mark.skipif(
        not os.environ.get("DISPLAY") or not HAS_WEBVIEW,
        reason="needs DISPLAY and pywebview; run with -m window under xvfb-run",
    ),
]
WAIT_SECONDS = 180


def _run(tmp_path: Path) -> tuple[subprocess.CompletedProcess[bytes], dict[str, object]]:
    replies = tmp_path / "saved-replies.json"
    save_saved_replies(sample_recordings(), replies)
    out = tmp_path / "result.json"
    env = os.environ.copy()
    env.update(
        {
            "CT_SHELL_SELFTEST": "1",
            "PYWEBVIEW_LOG": "debug",
            "CT_SHELL_SELFTEST_OUT": str(out),
            "CT_SHELL_SELFTEST_CONTRACT": str(SAMPLE_CONTRACT),
        }
    )
    child = subprocess.run(
        [
            sys.executable,
            "-m",
            "clause_tracer_shell",
            "--saved-replies",
            str(replies),
            "--data-dir",
            str(tmp_path),
        ],
        env=env,
        timeout=WAIT_SECONDS,
        check=False,
    )
    return child, json.loads(out.read_text(encoding="utf-8"))


def test_the_window_runs_a_review_on_saved_replies(tmp_path: Path) -> None:
    child, result = _run(tmp_path)

    assert result["ok"] is True
    assert child.returncode == 0


def test_the_first_page_is_the_boot_page(tmp_path: Path) -> None:
    _child, result = _run(tmp_path)

    url = str(result["url"])
    assert url.startswith("file://")
    assert url.endswith("/shell/pages/boot.html") or url.endswith("/pages/boot.html")


def test_the_engine_answers_hello_in_the_window_environment(tmp_path: Path) -> None:
    """The engine alone, with the data folder of the window test: it must answer `hello`.

    On a time-out the child gets SIGABRT, and faulthandler writes where it waits.
    """
    replies = tmp_path / "saved-replies.json"
    save_saved_replies(sample_recordings(), replies)
    command, env = engine_command(replies, tmp_path)
    assert env is not None
    env["PYTHONFAULTHANDLER"] = "1"
    child = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    assert child.stdin is not None
    assert child.stdout is not None
    child.stdin.write(encode_request("c1", "hello", {"app_version": "0.0.0"}))
    child.stdin.flush()
    try:
        line = child.stdout.readline() if _answers_within(child, 60) else b""
    finally:
        child.send_signal(signal.SIGABRT if child.poll() is None else signal.SIGTERM)
        _out, err = child.communicate(timeout=30)

    assert line != b"", err.decode("utf-8", "replace")
    assert json.loads(line)["type"] == "response", line


def _answers_within(child: subprocess.Popen[bytes], seconds: float) -> bool:
    """True when the child's output has a byte to read within the time."""
    import select

    assert child.stdout is not None
    ready, _w, _x = select.select([child.stdout], [], [], seconds)
    return bool(ready)
