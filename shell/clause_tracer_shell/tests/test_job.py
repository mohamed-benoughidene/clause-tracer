"""The engine ends with the window, also when the window is killed (S12C-M1-T6)."""

import subprocess
import sys
import time

import pytest

from clause_tracer_shell.job import end_with_this_program

WAIT: list[str] = [sys.executable, "-c", "import time; time.sleep(60)"]
# A parent that ties a child to itself, prints the child's id and waits to be killed.
PARENT: str = """
import subprocess, sys, time
from clause_tracer_shell.job import end_with_this_program
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
job = end_with_this_program(child)
print(child.pid, job is not None, flush=True)
time.sleep(60)
"""


@pytest.mark.skipif(sys.platform == "win32", reason="the other systems need no job")
def test_other_systems_get_no_job() -> None:
    child = subprocess.Popen(WAIT)
    try:
        assert end_with_this_program(child) is None
    finally:
        child.kill()
        child.wait()


@pytest.mark.skipif(sys.platform != "win32", reason="a Windows job object")
def test_the_child_ends_when_the_parent_is_killed() -> None:
    parent = subprocess.Popen([sys.executable, "-c", PARENT], stdout=subprocess.PIPE)
    assert parent.stdout is not None
    pid, is_tied = parent.stdout.readline().decode("ascii").split()
    assert is_tied == "True"

    parent.kill()
    parent.wait()

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True)
        if pid.encode("ascii") not in listed.stdout:
            return
        time.sleep(0.1)
    raise AssertionError("the child is still running")
