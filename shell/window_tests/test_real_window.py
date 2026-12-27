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
    assert result["thread_errors"] == [], result
    # The labels of Spec 14.5.
    assert result["counts"] == {"acceptable": 4, "preferred": 1, "unsure": 3, "walk_away": 3}
    assert child.returncode == 0


def _late_answer(folder: Path, *options: str) -> dict[str, object]:
    folder.mkdir()
    out = folder / "result.json"
    probe = Path(__file__).with_name("late_answer_probe.py")
    subprocess.run(
        [sys.executable, str(probe), str(folder), str(out), *options],
        timeout=WAIT_SECONDS,
        check=True,
    )
    found: dict[str, object] = json.loads(out.read_text(encoding="utf-8"))
    return found


def test_a_late_answer_to_a_page_that_has_gone_raises_nothing(tmp_path: Path) -> None:
    """The first run has no fix and must show the error, so the second run proves something."""
    without_fix = _late_answer(tmp_path / "without")
    with_fix = _late_answer(tmp_path / "with", "--drop-late-answers")

    assert without_fix == {"errors": ["JavascriptException"], "title": "second"}
    assert with_fix == {"errors": [], "title": "second"}


def test_the_first_page_is_the_boot_page(tmp_path: Path) -> None:
    _child, result = _run(tmp_path)

    assert result.get("ok") is True, result
    url = str(result["url"])
    assert url.startswith("file://")
    assert url.endswith("/shell/pages/boot.html") or url.endswith("/pages/boot.html")


def test_the_privacy_page_lets_the_user_select_text(tmp_path: Path) -> None:
    """pywebview's default `user-select: none` made dragging across words do nothing."""
    result_file = tmp_path / "selection.json"
    probe = Path(__file__).with_name("selection_probe.py")
    subprocess.run(
        [sys.executable, str(probe), str(result_file)],
        timeout=WAIT_SECONDS,
        check=True,
    )
    found: dict[str, object] = json.loads(result_file.read_text(encoding="utf-8"))

    assert str(found["page"]).endswith("privacy-check.html"), found
    assert found["user_select"] not in ("none", "", None), found
    assert isinstance(found["selected"], str) and found["selected"] != "", found
