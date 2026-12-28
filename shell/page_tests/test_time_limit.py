"""The hard limit of a page test: a hang ends as a failure with a name, and the run goes on."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))

from time_limit import (  # noqa: E402
    Process,
    descendants,
    helpers_stopped,
    left_behind,
    list_processes,
    phase_limit,
)


def _quiet(text: str) -> None:
    """For a test that does not read the log."""


SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]


def _freeze(pid: int) -> None:
    if sys.platform == "win32":
        import ctypes

        suspend_right = 0x0800
        handle = ctypes.windll.kernel32.OpenProcess(suspend_right, False, pid)
        assert handle
        assert ctypes.windll.ntdll.NtSuspendProcess(ctypes.c_void_p(handle)) == 0
        ctypes.windll.kernel32.CloseHandle(handle)


def test_a_phase_in_time_passes() -> None:
    written: list[str] = []
    with phase_limit("test_x", "test", written.append, seconds=30):
        pass
    assert written == []


def test_an_error_in_time_stays_the_same_error() -> None:
    with (
        pytest.raises(ValueError, match="mine"),
        phase_limit("test_x", "test", _quiet, seconds=30),
    ):
        raise ValueError("mine")


def test_a_page_that_never_answers_fails_by_name(browser_name: str) -> None:
    # Its own browser: the limit stops it, and the `page` fixture could not close it any more.
    written: list[str] = []
    with (
        sync_playwright() as playwright,
        pytest.raises(pytest.fail.Exception) as failed,
    ):
        browser = {"chromium": playwright.chromium, "webkit": playwright.webkit}[browser_name]
        page = browser.launch().new_page(no_viewport=True)
        with phase_limit("test_x[webkit]", "test", written.append, seconds=3):
            page.evaluate("() => new Promise(() => {})")

    message = "test_x[webkit]: the test stood still for 3 seconds and was stopped"
    assert str(failed.value) == message
    log = "".join(written)
    assert f"TIME LIMIT {message}" in log
    # The log names the line that stood still, not only the event loop of Playwright.
    assert "test_a_page_that_never_answers_fails_by_name" in log
    assert "in evaluate" in log


def test_a_hang_that_ends_without_an_error_still_fails() -> None:
    """Closing a stopped browser gives no error, so the limit itself must fail the phase."""
    child = subprocess.Popen(SLEEPER)
    with (
        pytest.raises(pytest.fail.Exception, match="the tear-down stood still for 1 seconds"),
        phase_limit("test_x", "tear-down", _quiet, seconds=1),
    ):
        child.wait()


def test_the_list_holds_this_process_and_its_child() -> None:
    child = subprocess.Popen(SLEEPER)
    try:
        ours = {one.pid for one in descendants(list_processes(), os.getpid())}
    finally:
        child.kill()
        child.wait()
    assert child.pid in ours
    assert os.getpid() not in ours


def test_descendants_come_parents_first_and_leave_others_out() -> None:
    tree = [Process(4, 3, "d"), Process(3, 1, "c"), Process(2, 9, "b"), Process(1, 0, "a")]
    assert [one.pid for one in descendants(tree, 1)] == [3, 4]


def test_a_test_that_cannot_be_freed_ends_the_run_with_its_name() -> None:
    code = (
        "import sys, threading; sys.path.insert(0, sys.argv[1])\n"
        "from time_limit import PhaseLimit\n"
        "limit = PhaseLimit('test_x', 'test', lambda text: print(text, flush=True), 1, 1)\n"
        "limit.start()\n"
        "threading.Event().wait(100)\n"
    )
    folder = str(Path(__file__).resolve().parent)
    done = subprocess.run(
        [sys.executable, "-c", code, folder], capture_output=True, text=True, timeout=90
    )
    assert done.returncode == 1
    assert "TIME LIMIT test_x: the test stood still for 1 seconds and was stopped, and it" in (
        done.stdout
    )


def test_only_a_webkit_helper_without_its_browser_is_left_behind() -> None:
    running = [
        Process(1, 0, "python.exe"),
        Process(2, 1, "Playwright.exe"),
        Process(3, 2, "WebKitNetworkProcess.exe"),
        Process(4, 9, "WebKitNetworkProcess.exe"),
        Process(5, 9, "explorer.exe"),
    ]
    assert [one.pid for one in left_behind(running)] == [4]


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows leaves a helper behind")
def test_a_frozen_webkit_helper_does_not_hold_the_close_open() -> None:
    written: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.webkit.launch()
        browser.new_page(no_viewport=True)
        ours = descendants(list_processes(), os.getpid())
        helper = next(one for one in ours if one.name == "WebKitNetworkProcess.exe")
        _freeze(helper.pid)
        with helpers_stopped(written.append, seconds=2):
            browser.close()
    assert f"LEFT BEHIND {helper.name} {helper.pid} outlived its browser" in "".join(written)
