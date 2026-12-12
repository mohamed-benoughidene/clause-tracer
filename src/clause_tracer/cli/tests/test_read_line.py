"""Reading one typed line (S9-M1-T5)."""

import io
import sys
from typing import cast

import pytest

from clause_tracer.cli._wiring import read_line


class _Terminal(io.StringIO):
    """A stream that says it is a terminal."""

    def isatty(self) -> bool:
        return True


def test_prompt_is_written_only_on_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", _Terminal("Zebulon Quillfeather\n"))
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    assert read_line("Type it: ") == "Zebulon Quillfeather"
    assert cast(io.StringIO, sys.stderr).getvalue() == "Type it: "


def test_no_prompt_when_input_is_not_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("Zebulon Quillfeather\n"))
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    assert read_line("Type it: ") == "Zebulon Quillfeather"
    assert cast(io.StringIO, sys.stderr).getvalue() == ""


def test_a_name_with_an_accent_is_read_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("Zebulón Quillfeather\r\n"))
    assert read_line("") == "Zebulón Quillfeather"


def test_end_of_input_gives_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert read_line("") is None
