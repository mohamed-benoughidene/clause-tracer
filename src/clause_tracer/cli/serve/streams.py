"""The protocol streams: keep the real pipes, and give the rest nowhere.

Input:   the process streams.
Output:  a `Protocol` with the saved reader and writer; one line at a time.
Effects: moves fds 1 and 2 to the null device, and fd 0 to it as well, so
         nothing that prints can reach the window. The saved streams stay.
"""

import io
import os
import sys
from dataclasses import dataclass
from typing import BinaryIO

from clause_tracer.cli.serve.wire import MAX_LINE_BYTES


@dataclass(frozen=True, slots=True)
class Protocol:
    """The two streams of the protocol, saved before the takeover."""

    reader: BinaryIO
    writer: BinaryIO


def take_over_streams() -> Protocol:
    """Save the protocol streams, then send every other output nowhere."""

    writer = os.fdopen(os.dup(1), "wb")
    reader = io.BufferedReader(os.fdopen(os.dup(0), "rb", buffering=0))
    out = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(out, 1)
        os.dup2(out, 2)
    finally:
        os.close(out)
    into = os.open(os.devnull, os.O_RDONLY)
    try:
        os.dup2(into, 0)
    finally:
        os.close(into)
    sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    sys.stdin = open(os.devnull, "r", encoding="utf-8")  # noqa: SIM115, UP015
    return Protocol(reader=reader, writer=writer)


def read_line(reader: BinaryIO) -> bytes | None:
    """Read one line without its ending; drop the rest of a line that is too long.

    Input:   the binary reader.
    Output:  the line without `\\n` or `\\r\\n`, or `None` at end of file.
             A line over the limit comes back as its first `MAX_LINE_BYTES + 1`
             bytes, so the parser refuses it, and the reader is at the next line.
    Effects: reads the reader.
    """

    line = reader.readline(MAX_LINE_BYTES + 1)
    if line == b"":
        return None
    if not line.endswith(b"\n") and len(line) > MAX_LINE_BYTES:
        while True:
            rest = reader.readline(MAX_LINE_BYTES + 1)
            if rest == b"" or rest.endswith(b"\n"):
                break
        return line
    if line.endswith(b"\r\n"):
        return line[:-2]
    if line.endswith(b"\n"):
        return line[:-1]
    return line
