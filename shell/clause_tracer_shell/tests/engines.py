"""The command that starts the fake engine of the shell tests."""

import sys


def fake_engine_command() -> list[str]:
    return [sys.executable, "-m", "clause_tracer_shell.tests.fake_stdio"]
