"""The launcher interface: one way to start the fake engine and the real one.

Input:   a temporary folder.
Output:  a running engine, with the protocol methods.
Effects: starts a thread and two pipes; `stop` closes them.
"""

import contextlib
import json
import os
import queue
import subprocess
import sys
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO, Final, Protocol

from clause_tracer.adapters.keyring import InMemoryPasswordBackend, PasswordBackend
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.saved_replies import save_saved_replies
from clause_tracer.cli.serve.session import Session
from clause_tracer.cli.serve.wire import encode_line
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import AiClient, AiReply, AiRequest, ReplayAiClient
from tests.protocol.fake_engine import FakeEngine

PASSPHRASE_MARKER = "fake-passphrase"

# A child process starts Python first, which took more than 5 seconds on a slow Windows computer.
ANSWER_SECONDS: Final = 30.0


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

    def read(self, timeout: float = ANSWER_SECONDS) -> dict[str, object]: ...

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

    def read(self, timeout: float = ANSWER_SECONDS) -> dict[str, object]:
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError("no protocol line") from None
        if not line:
            self._lines.put(line)
            raise TimeoutError("the engine closed its output")
        message: dict[str, object] = json.loads(line)
        return message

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


def _settings_path(tmp_path: Path) -> Path:
    if sys.platform == "win32":
        return tmp_path / "config" / "Clause Tracer" / "settings.json"
    return tmp_path / "config" / "clause-tracer" / "settings.json"


def _process_env(tmp_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "config"),
            "XDG_DATA_HOME": str(tmp_path),
            "APPDATA": str(tmp_path / "config"),
            "LOCALAPPDATA": str(tmp_path),
        }
    )
    return env


def _write_settings(tmp_path: Path) -> None:
    path = _settings_path(tmp_path)
    kept = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data = {"default_model": "m1", "data_dir": str(tmp_path / "data"), **kept}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


class _ProcessRunning:
    """One engine in a child process, reached over its standard streams."""

    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self._process = process
        self._lines: queue.Queue[bytes] = queue.Queue()
        self._write_lock = threading.Lock()
        self._pump_thread = threading.Thread(target=self._pump, daemon=True)
        self._pump_thread.start()
        self._error_thread = threading.Thread(target=self._drain_errors, daemon=True)
        self._error_thread.start()

    def _drain_errors(self) -> None:
        assert self._process.stderr is not None
        for _line in self._process.stderr:
            pass

    def _pump(self) -> None:
        assert self._process.stdout is not None
        while True:
            line = self._process.stdout.readline()
            if not line:
                break
            self._lines.put(line)
        self._lines.put(b"")

    def send(self, message: Mapping[str, object]) -> None:
        self.send_raw(encode_line(message))

    def send_raw(self, line: bytes) -> None:
        with self._write_lock:
            stdin = self._process.stdin
            if stdin is None:
                raise ValueError("the input is closed")
            stdin.write(line)
            stdin.flush()

    def read(self, timeout: float = ANSWER_SECONDS) -> dict[str, object]:
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError("no protocol line") from None
        if not line:
            self._lines.put(line)
            raise TimeoutError("the engine closed its output")
        message: dict[str, object] = json.loads(line)
        return message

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
        with self._write_lock:
            stdin = self._process.stdin
            if stdin is not None:
                with contextlib.suppress(OSError):
                    stdin.close()
                self._process.stdin = None

    def wait(self, timeout: float = 15.0) -> int:
        return self._process.wait(timeout=timeout)

    def kill(self) -> None:
        """Kill the process with no clean-up, as a crash would."""

        if sys.platform == "win32":
            self._process.terminate()
        else:
            self._process.kill()

    def stop(self) -> None:
        self.close_input()
        if self._process.poll() is None:
            self._process.terminate()
        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait(timeout=5)
        self._pump_thread.join(timeout=5)
        self._error_thread.join(timeout=5)
        for stream in (self._process.stdout, self._process.stderr):
            if stream is not None:
                stream.close()


class ProcessLauncher:
    """Start the engine as a child process, over real pipes."""

    def start(
        self,
        tmp_path: Path,
        *,
        saved_replies: bool = False,
        gate: RunGate | None = None,
    ) -> Running:
        _write_settings(tmp_path)
        command = [sys.executable, "-m", "tests.protocol.child_engine", str(tmp_path)]
        if saved_replies:
            path = tmp_path / "saved-replies.json"
            save_saved_replies(sample_recordings(), path)
            command.append(str(path))
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_process_env(tmp_path),
        )
        return _ProcessRunning(process)
