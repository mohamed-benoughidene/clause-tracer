"""The launcher interface: one way to start the fake engine and the real one.

Input:   a temporary folder.
Output:  a running engine, with the protocol methods.
Effects: starts a thread and two pipes; `stop` closes them.
"""

import os
import select
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO, Protocol

from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.session import Session
from clause_tracer.cli.serve.wire import encode_line
from clause_tracer.cli.tests.env_for_tests import make_env
from tests.protocol.fake_engine import FakeEngine

PASSPHRASE_MARKER = "fake-passphrase"


class Running(Protocol):
    """One running engine, reached over two pipes."""

    def send(self, message: Mapping[str, object]) -> None: ...

    def read(self, timeout: float = 5.0) -> dict[str, object]: ...

    def read_until_response(
        self, request_id: str
    ) -> tuple[dict[str, object], list[dict[str, object]]]: ...

    def close_input(self) -> None: ...

    def wait(self, timeout: float = 15.0) -> int: ...

    def stop(self) -> None: ...


class Launcher(Protocol):
    """Something that starts one engine on a folder."""

    def start(self, tmp_path: Path) -> Running: ...


class _Running:
    """A thread, an input pipe and an output pipe."""

    def __init__(self, thread: threading.Thread, in_w: int, out: BinaryIO, exit: list[int]) -> None:
        self._thread = thread
        self._in_w: int | None = in_w
        self._out = out
        self._exit = exit

    def send(self, message: Mapping[str, object]) -> None:
        self.send_raw(encode_line(message))

    def send_raw(self, line: bytes) -> None:
        if self._in_w is None:
            raise ValueError("the input is closed")
        os.write(self._in_w, line)

    def read(self, timeout: float = 5.0) -> dict[str, object]:
        import json

        ready, _, _ = select.select([self._out], [], [], timeout)
        if not ready:
            raise TimeoutError("no protocol line")
        line = self._out.readline()
        if not line:
            raise TimeoutError("the engine closed its output")
        return json.loads(line)

    def read_until_response(
        self, request_id: str
    ) -> tuple[dict[str, object], list[dict[str, object]]]:
        others: list[dict[str, object]] = []
        while True:
            line = self.read()
            if line.get("id") == request_id and line.get("type") in ("response", "error"):
                return line, others
            others.append(line)

    def close_input(self) -> None:
        if self._in_w is not None:
            os.close(self._in_w)
            self._in_w = None

    def wait(self, timeout: float = 15.0) -> int:
        self._thread.join(timeout=timeout)
        if self._thread.is_alive():
            raise TimeoutError("the engine did not stop")
        return self._exit[0]

    def stop(self) -> None:
        self.close_input()
        self._thread.join(timeout=5)
        self._out.close()


class FakeEngineLauncher:
    """Start the fake engine in a thread."""

    def start(self, tmp_path: Path) -> Running:
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        marker = tmp_path / PASSPHRASE_MARKER
        passphrase = marker.read_text(encoding="utf-8") if marker.exists() else None
        fake = FakeEngine(passphrase=passphrase)
        reader = os.fdopen(in_r, "rb")
        writer = os.fdopen(out_w, "wb")
        exit: list[int] = []
        thread = threading.Thread(
            target=lambda: exit.append(fake.serve(reader, writer)), daemon=True
        )
        thread.start()
        return _Running(thread, in_w, os.fdopen(out_r, "rb", buffering=0), exit)


class RealEngineLauncher:
    """Start the real session in a thread, with a test env and a folder."""

    def start(self, tmp_path: Path) -> Running:
        env = make_env(tmp_path)
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        channel = Channel(os.fdopen(out_w, "wb"))
        session = Session(env=env, channel=channel, methods=METHODS)
        reader = os.fdopen(in_r, "rb")
        exit: list[int] = []
        thread = threading.Thread(target=lambda: exit.append(session.run(reader)), daemon=True)
        thread.start()
        return _Running(thread, in_w, os.fdopen(out_r, "rb", buffering=0), exit)
