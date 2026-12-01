"""The real memory limit of the child (S5-M6-T6).

The tests here touch the real limit of a process, so they run in a child or
patch the call that sets it. The task S5-M6-T6 exists to show that the limit
holds on Windows as well as on Linux.
"""

import io
import subprocess
import sys
from typing import Final

import pytest

from clause_tracer.cli import _child

LIMIT_BYTES: Final[int] = 256 * 1024 * 1024
ALLOCATION_BYTES: Final[int] = 512 * 1024 * 1024


def _refuse(*args: object) -> None:
    """Stand in for the call that sets the limit, and fail."""
    raise OSError("the test refuses the limit")


def test_over_limit_allocation_fails() -> None:
    code = (
        "from clause_tracer.cli._limits import apply_limits\n"
        f"apply_limits({LIMIT_BYTES})\n"
        "try:\n"
        f"    bytearray({ALLOCATION_BYTES})\n"
        "except MemoryError:\n"
        "    print('memory-error')\n"
        "else:\n"
        "    print('allocated')\n"
    )

    result = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60
    )

    assert result.returncode == 0
    assert result.stdout.strip() == "memory-error"


def test_limit_failure_is_fatal(monkeypatch: pytest.MonkeyPatch) -> None:
    if sys.platform.startswith("linux"):
        import resource

        monkeypatch.setattr(resource, "setrlimit", _refuse)
    else:
        from clause_tracer.cli import _limits_windows

        monkeypatch.setattr(_limits_windows, "limit_committed_memory", _refuse)

    with pytest.raises(OSError):
        _child.main(
            ["--memory-bytes", str(64 * 1024**3), "--name", "a.txt"],
            stdin=io.BytesIO(b"x"),
            stdout=io.BytesIO(),
        )
