"""The launcher interface: one way to start the fake engine and the real one.

Input:   a temporary folder.
Output:  a running engine, with the protocol methods.
Effects: starts a thread and two pipes; `stop` closes them.
"""

import json
import os
import queue
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO, Protocol

from clause_tracer.adapters.keyring import InMemoryPasswordBackend, PasswordBackend
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.session import Session
from clause_tracer.cli.serve.wire import encode_line
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import AiClient, AiReply, AiRequest, ReplayAiClient
from tests.protocol.fake_engine import FakeEngine

PASSPHRASE_MARKER = "fake-passphrase"


class RunGate:
    """A run that waits at its first AI call until the test opens the gate."""

    def __init__(self) -> None:
        self.reached = threading.Event()
        self.release = threading.Event()

    def wait(self) -> None:
        self.reached.set()
        self.release.wait(20)

    def open(self) -> None:
        self.release.set()


class _GatedClient:
    """A client that waits at its first call, then answers as the inner client does."""

    def __init__(self, inner: AiClient, gate: RunGate) -> None:
        self._inner = inner
        self._gate = gate
        self._waited = False

    def complete(self, request: AiRequest) -> AiReply:
        if not self._waited:
            self._waited = True
            self._gate.wait()
        return self._inner.complete(request)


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

    def start(
        self,
        tmp_path: Path,
        *,
        saved_replies: bool = False,
        gate: RunGate | None = None,
    ) -> Running: ...


class _Running:
    """A thread, an input pipe and an output pipe."""

    def __init__(
        self,
        thread: threading.Thread,
        in_w: int,
        out: BinaryIO,
        exit: list[int],
        writer: BinaryIO,
    ) -> None:
        self._thread = thread
        self._writer = writer
        self._in_w: int | None = in_w
        self._out = out
        self._exit = exit
        self._lines: queue.Queue[bytes] = queue.Queue()
        self._pump_thread = threading.Thread(target=self._pump, daemon=True)
        self._pump_thread.start()

    def _pump(self) -> None:
        # select does not work on pipes on Windows, so a thread reads the lines.
        while True:
            try:
                line = self._out.readline()
            except (OSError, ValueError):
                line = b""
            self._lines.put(line)
            if not line:
                return

    def send(self, message: Mapping[str, object]) -> None:
        self.send_raw(encode_line(message))

    def send_raw(self, line: bytes) -> None:
        if self._in_w is None:
            raise ValueError("the input is closed")
        os.write(self._in_w, line)

    def read(self, timeout: float = 5.0) -> dict[str, object]:
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError("no protocol line") from None
        if not line:
            self._lines.put(line)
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
        self._writer.close()
        self._pump_thread.join(timeout=5)
        self._out.close()


class FakeEngineLauncher:
    """Start the fake engine in a thread."""

    def start(
        self,
        tmp_path: Path,
        *,
        saved_replies: bool = False,
        gate: RunGate | None = None,
    ) -> Running:
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        marker = tmp_path / PASSPHRASE_MARKER
        passphrase = marker.read_text(encoding="utf-8") if marker.exists() else None
        fake = FakeEngine(passphrase=passphrase, saved_replies=saved_replies, gate=gate)
        reader = os.fdopen(in_r, "rb")
        writer = os.fdopen(out_w, "wb")
        exit: list[int] = []
        thread = threading.Thread(
            target=lambda: exit.append(fake.serve(reader, writer)), daemon=True
        )
        thread.start()
        return _Running(thread, in_w, os.fdopen(out_r, "rb", buffering=0), exit, writer)


class RealEngineLauncher:
    """Start the real session in a thread, with a test env and a folder."""

    def __init__(self) -> None:
        self._backends: dict[Path, PasswordBackend] = {}

    def start(
        self,
        tmp_path: Path,
        *,
        saved_replies: bool = False,
        gate: RunGate | None = None,
    ) -> Running:
        client: AiClient | None = ReplayAiClient(sample_recordings()) if saved_replies else None
        if client is not None and gate is not None:
            client = _GatedClient(client, gate)
        settings_path = tmp_path / "config" / "settings.json"
        kept = (
            json.loads(settings_path.read_text(encoding="utf-8"))
            if settings_path.exists()
            else None
        )
        backend = self._backends.setdefault(tmp_path, InMemoryPasswordBackend())
        env = make_env(tmp_path, ai_client=client, settings=kept, backend=backend)
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        channel_writer = os.fdopen(out_w, "wb")
        channel = Channel(channel_writer)
        session = Session(env=env, channel=channel, methods=METHODS)
        reader = os.fdopen(in_r, "rb")
        exit: list[int] = []
        thread = threading.Thread(target=lambda: exit.append(session.run(reader)), daemon=True)
        thread.start()
        return _Running(thread, in_w, os.fdopen(out_r, "rb", buffering=0), exit, channel_writer)
