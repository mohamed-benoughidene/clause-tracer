"""The engine lock (S6-M4-T8, Q-A1)."""

import subprocess
import sys
from pathlib import Path

import pytest

from clause_tracer.cli.engine_lock import LOCK_FILE_NAME, EngineLock
from clause_tracer.core import EngineBusyError

HOLDER_SCRIPT = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "from clause_tracer.cli.engine_lock import EngineLock\n"
    "lock = EngineLock(Path(sys.argv[1]))\n"
    "lock.__enter__()\n"
    "print('locked', flush=True)\n"
    "time.sleep(60)\n"
)


def test_second_lock_is_refused(tmp_path: Path) -> None:
    first = EngineLock(tmp_path)
    second = EngineLock(tmp_path)
    with first:
        with pytest.raises(EngineBusyError) as raised:
            second.__enter__()
        assert raised.value.context == {}
        assert not second.held
    assert not first.held


def test_lock_is_free_after_exit(tmp_path: Path) -> None:
    with EngineLock(tmp_path):
        pass
    with EngineLock(tmp_path) as again:
        assert again.held


def test_lock_file_stays(tmp_path: Path) -> None:
    with EngineLock(tmp_path):
        pass
    assert (tmp_path / LOCK_FILE_NAME).exists()


def test_killed_holder_frees_the_lock(tmp_path: Path) -> None:
    child = subprocess.Popen(
        [sys.executable, "-I", "-c", HOLDER_SCRIPT, str(tmp_path)],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline().strip() == "locked"
        with pytest.raises(EngineBusyError):
            EngineLock(tmp_path).__enter__()
    finally:
        child.kill()
        child.wait()
    with EngineLock(tmp_path) as lock:
        assert lock.held


def test_held_follows_enter_and_exit(tmp_path: Path) -> None:
    lock = EngineLock(tmp_path)
    assert not lock.held
    lock.__enter__()
    assert lock.held
    lock.__exit__(None, None, None)
    assert not lock.held
