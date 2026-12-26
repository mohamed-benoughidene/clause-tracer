"""The real window, driven through the engine only (S12B-M8-T4).

Marked `window`: it needs a display and pywebview, so it runs only with `-m window`,
under a virtual display on CI.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from clause_tracer.cli.serve.sample_replies import PACKAGED_REPLAY, sample_recordings
from clause_tracer.cli.serve.saved_replies import save_saved_replies
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT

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
    save_saved_replies(sample_recordings(PACKAGED_REPLAY), replies)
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

    assert result["ok"] is True, result
    # The labels of Spec 14.5.
    assert result["counts"] == {"acceptable": 4, "preferred": 1, "unsure": 3, "walk_away": 3}
    assert child.returncode == 0


def test_leaving_the_boot_page_raises_no_error_in_any_thread(tmp_path: Path) -> None:
    """The boot page leaves while its own answer is on its way; that must not raise.

    The page changes while the bridge's answer to `next_events` is pending. The new page
    has no callback for it, and pywebview then raises in the thread that answers.
    """
    _child, result = _run(tmp_path)

    assert result.get("ok") is True, result
    assert result.get("thread_errors") == [], result


def test_the_first_page_is_the_boot_page(tmp_path: Path) -> None:
    _child, result = _run(tmp_path)

    assert result.get("ok") is True, result
    url = str(result["url"])
    assert url.startswith("file://")
    assert url.endswith("/shell/pages/boot.html") or url.endswith("/pages/boot.html")
