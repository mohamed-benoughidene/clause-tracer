"""The storage adapter runs alone (S6-M3-T9)."""

import pytest

from clause_tracer.adapters.storage.__main__ import main


def test_main_returns_zero_and_prints_the_last_three_lines(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main() == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines()[-3:] == [
        "store made: reviews.db and key-source.json",
        "one review saved, closed, opened and read back",
        "sample text found in the files on disk: no",
    ]
