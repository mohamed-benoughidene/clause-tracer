"""Process tests: no listening socket, and the engine ends with the shell (S12B-M8-T3).

These tests read `/proc`, so they run on Linux only and skip elsewhere with the reason.
"""

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="reads /proc, which only Linux has")
HEADLESS = [sys.executable, "-m", "clause_tracer_shell.tests.headless"]
LISTEN_STATE = "0A"


def _kill_hard(pid: int) -> None:
    """Send SIGKILL; the platform test keeps mypy from reading it as missing on Windows."""
    if sys.platform == "linux":
        os.kill(pid, signal.SIGKILL)


def _wait_for(predicate: Callable[[], bool], seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("the condition did not become true")


def _start_headless(folder: Path) -> subprocess.Popen[bytes]:
    process = subprocess.Popen(
        [*HEADLESS, str(folder)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _wait_for(lambda: (folder / "ready").exists(), 60)
    return process


def _children(pid: int) -> list[int]:
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text(encoding="utf-8")
        except OSError:
            continue
        fields = stat.rsplit(")", 1)[-1].split()
        if len(fields) > 1 and int(fields[1]) == pid:
            found.append(int(entry.name))
    return found


def _tree(pid: int) -> list[int]:
    found = [pid]
    for child in _children(pid):
        found.extend(_tree(child))
    return found


def _socket_inodes(pid: int) -> set[str]:
    inodes = set()
    for entry in Path(f"/proc/{pid}/fd").iterdir():
        try:
            target = os.readlink(entry)
        except OSError:
            continue
        if target.startswith("socket:["):
            inodes.add(target[len("socket:[") : -1])
    return inodes


def _listening_inodes() -> set[str]:
    inodes = set()
    for name in ("/proc/net/tcp", "/proc/net/tcp6"):
        for line in Path(name).read_text(encoding="utf-8").splitlines()[1:]:
            parts = line.split()
            if parts[3] == LISTEN_STATE:
                inodes.add(parts[9])
    return inodes


def test_no_listening_socket(tmp_path: Path) -> None:
    process = _start_headless(tmp_path)
    try:
        own: set[str] = set()
        for pid in _tree(process.pid):
            own |= _socket_inodes(pid)

        assert own & _listening_inodes() == set()
    finally:
        process.kill()
        process.wait()


def test_killing_the_shell_ends_the_engine(tmp_path: Path) -> None:
    process = _start_headless(tmp_path)
    engine = int((tmp_path / "engine.pid").read_text(encoding="utf-8"))
    try:
        _kill_hard(process.pid)
        process.wait()

        _wait_for(lambda: not Path(f"/proc/{engine}").exists(), 15)
    finally:
        if Path(f"/proc/{engine}").exists():
            _kill_hard(engine)
        if process.poll() is None:
            process.kill()
            process.wait()
