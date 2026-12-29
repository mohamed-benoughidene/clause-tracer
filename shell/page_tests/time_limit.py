"""A hard limit for each phase of a page test: set-up, body and tear-down.

Input:   the name of a test and of its phase, a number of seconds, and a place to write.
Output:  nothing in time; after the limit, the phase fails with a message that names it.
Effects: after the limit, writes the state of the test and of every process, and stops the
         processes that pytest started.

Playwright's calls have their own limits, but closing a browser has none: it waits until the pipes
of the browser are closed. A test that stands still there takes the whole job with it. The main
thread is then inside the event loop of Playwright, where no other thread can raise an error, and
Windows has no alarm signal. So a second thread stops the driver of Playwright instead. The waiting
call then ends, and the phase fails here.
"""

import csv
import io
import os
import signal
import subprocess
import sys
import threading
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

import pytest
from greenlet import getcurrent  # type: ignore[import-untyped]

# The slowest page test took 28 seconds on Windows (28 Dec 2026).
LIMIT_SECONDS = 120.0
# When stopping the processes does not free the test, the run ends: a job that says where it stood
# still is worth more than one that is cancelled.
GRACE_SECONDS = 60.0
LIST_SECONDS = 45.0
# Closing a browser takes less than a second.
CLOSE_SECONDS = 10.0

Write = Callable[[str], None]


@dataclass(frozen=True)
class Process:
    """One process of the computer."""

    pid: int
    parent: int
    name: str


def _windows_processes() -> list[Process]:
    command = (
        "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name"
        " | ConvertTo-Csv -NoTypeInformation"
    )
    done = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        timeout=LIST_SECONDS,
        check=True,
    )
    rows = csv.DictReader(io.StringIO(done.stdout))
    return [
        Process(int(row["ProcessId"]), int(row["ParentProcessId"]), row["Name"]) for row in rows
    ]


def _linux_processes() -> list[Process]:
    found = []
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            text = stat.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue  # it ended while the list was made
        # The name is in brackets and can hold spaces and brackets of its own.
        name = text[text.index("(") + 1 : text.rindex(")")]
        parent = text[text.rindex(")") + 1 :].split()[1]
        found.append(Process(int(stat.parent.name), int(parent), name))
    return found


def list_processes() -> list[Process]:
    """Every process of the computer, by number."""

    found = _windows_processes() if sys.platform == "win32" else _linux_processes()
    return sorted(found, key=lambda one: one.pid)


def descendants(processes: list[Process], root: int) -> list[Process]:
    """The processes that `root` started, and those that they started, parents first."""

    found: list[Process] = []
    parents = {root}
    while parents:
        level = [one for one in processes if one.parent in parents and one.pid != one.parent]
        level = [one for one in level if one not in found]
        found.extend(level)
        parents = {one.pid for one in level}
    return found


def _stop(pid: int) -> None:
    with suppress(OSError):  # it may have ended by itself
        if sys.platform == "win32":
            os.kill(pid, signal.SIGTERM)  # on Windows this ends the process by force
        else:
            os.kill(pid, signal.SIGKILL)


class PhaseLimit:
    """Watches one phase from a second thread."""

    def __init__(
        self, name: str, phase: str, write: Write, seconds: float, grace: float = GRACE_SECONDS
    ) -> None:
        self.message = f"{name}: the {phase} stood still for {seconds:g} seconds and was stopped"
        self.is_over = False
        self._write = write
        self._seconds = seconds
        self._grace = grace
        self._done = threading.Event()
        self._thread_id = threading.get_ident()
        self._greenlet = getcurrent()
        self._watcher = threading.Thread(target=self._watch, daemon=True)

    def start(self) -> None:
        self._watcher.start()

    def end(self) -> None:
        self._done.set()
        if self.is_over:
            self._watcher.join()

    def _watch(self) -> None:
        if self._done.wait(self._seconds):
            return
        self.is_over = True
        self._write(f"\nTIME LIMIT {self.message}\n{self._stack()}")
        self._stop_processes()
        if self._done.wait(self._grace):
            return
        self._write(f"\nTIME LIMIT {self.message}, and it still stands still: the run ends here\n")
        os._exit(1)

    def _stop_processes(self) -> None:
        try:
            processes = list_processes()
        except (OSError, subprocess.SubprocessError, ValueError) as error:
            self._write(f"The processes could not be listed: {error}\n")
            return
        ours = descendants(processes, os.getpid())
        numbers = {one.pid for one in processes}
        lines = ["Processes (* started by this run and stopped now, ? its parent has ended):"]
        for one in processes:
            mark = "*" if one in ours else " " if one.parent in numbers else "?"
            lines.append(f"{mark} {one.pid} of {one.parent} {one.name}")
        self._write("\n".join(lines) + "\n")
        for one in ours:
            _stop(one.pid)

    def _stack(self) -> str:
        # While a call of Playwright waits, the test is a greenlet that is not running, and the
        # stack of its thread is only the event loop.
        frame = self._greenlet.gr_frame
        if frame is None:
            frame = sys._current_frames().get(self._thread_id)
        calls = traceback.extract_stack(frame)
        of_pytest = [at for at, call in enumerate(calls) if "_pytest" in Path(call.filename).parts]
        return "".join(traceback.format_list(calls[max(of_pytest, default=-1) + 1 :]))


@contextmanager
def phase_limit(
    name: str, phase: str, write: Write, seconds: float = LIMIT_SECONDS
) -> Iterator[None]:
    """Run one phase of a test, and fail it when it takes longer than the limit."""

    limit = PhaseLimit(name, phase, write, seconds)
    limit.start()
    try:
        yield
    except BaseException:
        limit.end()
        if limit.is_over:
            # The error is only what the stopped browser caused.
            raise pytest.fail.Exception(limit.message, pytrace=False) from None
        raise
    limit.end()
    if limit.is_over:
        # Closing a stopped browser gives no error, and a hang must never pass.
        pytest.fail(limit.message, pytrace=False)


def left_behind(processes: list[Process]) -> list[Process]:
    """The helpers of WebKit whose browser has ended."""

    numbers = {one.pid for one in processes}
    return [one for one in processes if one.name.startswith("WebKit") and one.parent not in numbers]


@contextmanager
def helpers_stopped(write: Write, seconds: float = CLOSE_SECONDS) -> Iterator[None]:
    """Close a browser inside this block, and no helper of WebKit can hold the close open.

    On Windows a helper of WebKit sometimes stays alive when its browser ends (seen 28 Dec 2026
    with Playwright 1.66.1). It holds the pipes of the browser open. Playwright waits for them, and
    its own forced stop looks for the helper below a browser that is gone. So a second thread stops
    the helper here, and says so in the log.
    """

    closed = threading.Event()

    def stop_helpers() -> None:
        while not closed.wait(seconds):
            try:
                helpers = left_behind(list_processes())
            except (OSError, subprocess.SubprocessError, ValueError) as error:
                write(f"\nLEFT BEHIND the processes could not be listed: {error}\n")
                continue
            for one in helpers:
                write(f"\nLEFT BEHIND {one.name} {one.pid} outlived its browser: stopped\n")
                _stop(one.pid)

    watcher = threading.Thread(target=stop_helpers, daemon=True)
    if sys.platform == "win32":
        watcher.start()
    try:
        yield
    finally:
        closed.set()
