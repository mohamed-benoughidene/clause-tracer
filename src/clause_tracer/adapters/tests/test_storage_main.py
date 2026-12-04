"""The storage adapter runs alone (S6-M3-T9)."""

import pytest

from clause_tracer.adapters.storage import SqlCipherReviewStore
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


def test_main_returns_one_when_the_read_back_differs(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(SqlCipherReviewStore, "load_raw", lambda *_args: ())
    assert main() == 1
    last_line = capsys.readouterr().out.splitlines()[-2]
    assert last_line == "one review saved, closed, opened: the record read back differs"


def test_main_returns_one_when_the_text_is_found(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # key-source.json holds this word in plain form, so the scan must find it.
    monkeypatch.setattr("clause_tracer.adapters.storage.__main__.SAMPLE_TEXT", b"schema_version")
    assert main() == 1
    assert capsys.readouterr().out.splitlines()[-1] == "sample text found in the files on disk: yes"
