"""The protocol streams (S12A-M2-T4)."""

import io

from clause_tracer.cli.serve.streams import read_line
from clause_tracer.cli.serve.wire import MAX_LINE_BYTES


def test_read_line_strips_newline() -> None:
    assert read_line(io.BytesIO(b"hello\n")) == b"hello"


def test_read_line_strips_carriage_return() -> None:
    assert read_line(io.BytesIO(b"hello\r\n")) == b"hello"


def test_read_line_at_end_is_none() -> None:
    assert read_line(io.BytesIO(b"")) is None


def test_last_line_without_newline_is_returned() -> None:
    assert read_line(io.BytesIO(b"last")) == b"last"


def test_long_line_is_dropped_to_the_next_newline_and_the_next_line_is_read() -> None:
    reader = io.BytesIO(b"x" * (MAX_LINE_BYTES + 10) + b"\n" + b"ok\n")
    first = read_line(reader)
    assert first is not None
    assert len(first) > MAX_LINE_BYTES
    assert read_line(reader) == b"ok"
