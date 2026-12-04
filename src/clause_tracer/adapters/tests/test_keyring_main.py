"""The keyring adapter runs alone (S6-M2-T6)."""

import pytest

from clause_tracer.adapters.keyring.__main__ import main


def test_main_returns_zero_and_prints_the_last_two_lines(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main() == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines()[-2:] == [
        "master key: 32 bytes; wrapped: 40 bytes; unwrapped: matches",
        "in-memory key store: put, get and delete work",
    ]
