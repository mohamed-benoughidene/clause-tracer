"""Tests for the life cycle: the engine command, the settings file and the shell's run."""

import json
import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from clause_tracer_shell.api import Api
from clause_tracer_shell.client import EngineClient
from clause_tracer_shell.lifecycle import Shell, _settings_path, engine_command
from clause_tracer_shell.tests.engines import fake_engine_command
from clause_tracer_shell.tests.fake_window import FakeWindow
from clause_tracer_shell.window import BrowserOpener, PortDialogs


def _wait_for(predicate: Callable[[], bool], seconds: float = 10.0) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("the condition did not become true")


def _shell(
    tmp_path: Path,
    port: FakeWindow | None = None,
    ask_timeout: float = 300.0,
) -> tuple[Shell, EngineClient, Api, FakeWindow]:
    (tmp_path / "boot.html").write_bytes(b"<!doctype html>")
    window = port or FakeWindow()
    client = EngineClient(fake_engine_command())
    api = Api(client, PortDialogs(window), BrowserOpener())
    shell = Shell(window, client, api, tmp_path, ask_timeout=ask_timeout)
    return shell, client, api, window


def test_command_without_saved_replies() -> None:
    command, env = engine_command(None, None)

    assert command == [sys.executable, "-m", "clause_tracer.cli", "serve", "--stdio"]
    assert env is None


def test_command_with_saved_replies(tmp_path: Path) -> None:
    replies = tmp_path / "saved-replies.json"

    command, env = engine_command(replies, None)

    assert command == [
        sys.executable,
        "-m",
        "clause_tracer.cli",
        "serve",
        "--stdio",
        "--saved-replies",
        str(replies),
    ]
    assert env is None


def test_data_dir_writes_the_settings_file_and_the_environment(tmp_path: Path) -> None:
    replies = tmp_path / "saved-replies.json"

    command, env = engine_command(replies, tmp_path)

    assert command[-1] == "--separate-keys"
    assert env is not None
    assert env["XDG_CONFIG_HOME"] == str(tmp_path / "config")
    assert env["XDG_DATA_HOME"] == str(tmp_path)
    assert env["APPDATA"] == str(tmp_path / "config")
    assert env["LOCALAPPDATA"] == str(tmp_path)
    settings = json.loads(_settings_path(tmp_path).read_text(encoding="utf-8"))
    assert settings == {"data_dir": str(tmp_path / "data"), "default_model": "m1"}


def test_data_dir_keeps_other_settings(tmp_path: Path) -> None:
    path = _settings_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")

    engine_command(None, tmp_path)

    settings = json.loads(path.read_text(encoding="utf-8"))
    assert settings["theme"] == "dark"
    assert settings["data_dir"] == str(tmp_path / "data")
    assert "default_model" not in settings


def test_run_starts_loads_and_closes(tmp_path: Path) -> None:
    shell, client, _api, port = _shell(tmp_path)
    codes: list[int] = []
    thread = threading.Thread(target=lambda: codes.append(shell.run()))
    thread.start()
    _wait_for(lambda: port.closing is not None)

    port.close()
    thread.join(10)

    assert not thread.is_alive()
    assert codes == [0]
    assert port.loaded == [(tmp_path / "boot.html").as_uri()]
    assert port.timeout == 90.0
    assert client.alive is False


def test_slow_window_returns_2_and_stops_the_engine(tmp_path: Path) -> None:
    shell, client, _api, port = _shell(tmp_path, FakeWindow(ready=False))

    assert shell.run() == 2
    assert port.loaded == [(tmp_path / "boot.html").as_uri()]
    assert client.alive is False


def test_close_returns_0_on_a_clean_exit(tmp_path: Path) -> None:
    shell, _client, _api, port = _shell(tmp_path)
    codes: list[int] = []
    thread = threading.Thread(target=lambda: codes.append(shell.run()))
    thread.start()
    _wait_for(lambda: port.closing is not None)

    port.close()
    thread.join(10)

    assert codes == [0]


def test_ask_reaches_the_page_and_the_answer_returns(tmp_path: Path) -> None:
    _shell_value, client, api, _port = _shell(tmp_path)
    client.start("t")
    try:

        def page() -> None:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                events, _last = client.events_after(0, 1)
                for event in events:
                    if event.get("event") == "ask_passphrase":
                        api.answer_ask(str(event["ask_id"]), {"passphrase": "x"})
                        return

        player = threading.Thread(target=page)
        player.start()
        assert client.call("ask_me", {}, timeout=10) == {"echo": {"passphrase": "x"}}
        player.join(10)
        assert not player.is_alive()
    finally:
        client.close()


def test_ask_times_out_as_cancelled(tmp_path: Path) -> None:
    _shell_value, client, _api, _port = _shell(tmp_path, ask_timeout=0.2)
    client.start("t")
    try:
        assert client.call("ask_me", {}, timeout=10) == {"echo": {"cancelled": True}}
    finally:
        client.close()


class _OrderWindow(FakeWindow):
    """A window that records whether the closing handler was set before the page loaded."""

    def __init__(self) -> None:
        super().__init__()
        self.closing_set_before_load: bool | None = None

    def load(self, url: str) -> None:
        self.closing_set_before_load = self.closing is not None
        super().load(url)


def test_closing_is_watched_before_the_page_loads(tmp_path: Path) -> None:
    port = _OrderWindow()
    shell, _client, _api, _port = _shell(tmp_path, port)
    codes: list[int] = []
    thread = threading.Thread(target=lambda: codes.append(shell.run()))
    thread.start()
    _wait_for(lambda: port.loaded != [])

    port.close()
    thread.join(10)

    assert port.closing_set_before_load is True
    assert codes == [0]


def test_the_window_opens_while_the_engine_waits_for_a_passphrase(tmp_path: Path) -> None:
    """The engine asks before it answers hello; the page must load first, or no dialog can open."""
    (tmp_path / "boot.html").write_bytes(b"<!doctype html>")
    port = FakeWindow()
    client = EngineClient(fake_engine_command(), {**os.environ, "FAKE_HELLO_ASKS": "1"})
    api = Api(client, PortDialogs(port), BrowserOpener())
    shell = Shell(port, client, api, tmp_path)
    codes: list[int] = []
    thread = threading.Thread(target=lambda: codes.append(shell.run()))
    thread.start()
    _wait_for(lambda: port.loaded != [] and client.position() > 0)

    events, _last = client.events_after(0, 1.0)
    ask = next(event for event in events if event.get("event") == "ask_new_passphrase")
    assert client.hello_result == {}
    assert api.answer_ask(str(ask["ask_id"]), {"first": "x", "second": "x"}) == {"ok": True}
    _wait_for(lambda: client.hello_result != {})
    port.close()
    thread.join(10)

    assert codes == [0]


def test_a_window_closed_while_the_engine_waits_ends_the_run(tmp_path: Path) -> None:
    (tmp_path / "boot.html").write_bytes(b"<!doctype html>")
    port = FakeWindow()
    client = EngineClient(fake_engine_command(), {**os.environ, "FAKE_HELLO_ASKS": "1"})
    shell = Shell(port, client, Api(client, PortDialogs(port), BrowserOpener()), tmp_path)
    codes: list[int] = []
    thread = threading.Thread(target=lambda: codes.append(shell.run()))
    thread.start()
    _wait_for(lambda: port.loaded != [] and client.position() > 0)

    port.close()
    thread.join(30)

    assert not thread.is_alive()
    assert client.alive is False


def _run_until_failed(shell: Shell, api: Api, port: FakeWindow) -> list[int]:
    """Run the shell, wait for the failed start, close the window and give the exit code."""
    codes: list[int] = []
    thread = threading.Thread(target=lambda: codes.append(shell.run()))
    thread.start()
    _wait_for(lambda: api.start_state()["state"] == "failed" and port.loaded != [])
    assert thread.is_alive(), "the window must stay open to show the reason"
    assert port.destroyed is False
    port.close()
    thread.join(10)
    assert not thread.is_alive()
    return codes


def test_a_refused_start_keeps_the_window_and_gives_the_reason(tmp_path: Path) -> None:
    (tmp_path / "boot.html").write_bytes(b"<!doctype html>")
    port = FakeWindow()
    client = EngineClient(fake_engine_command(), {**os.environ, "FAKE_HELLO_FAILS": "1"})
    api = Api(client, PortDialogs(port), BrowserOpener())
    assert api.start_state() == {"state": "starting", "code": "", "reason": ""}

    assert _run_until_failed(Shell(port, client, api, tmp_path), api, port) == [1]
    assert api.start_state() == {
        "state": "failed",
        "code": "secret_store_unavailable",
        "reason": "locked",
    }


def test_an_engine_that_is_not_there_keeps_the_window(tmp_path: Path) -> None:
    (tmp_path / "boot.html").write_bytes(b"<!doctype html>")
    port = FakeWindow()
    client = EngineClient([str(tmp_path / "no-such-program")])
    api = Api(client, PortDialogs(port), BrowserOpener())

    assert _run_until_failed(Shell(port, client, api, tmp_path), api, port) == [1]
    assert api.start_state() == {"state": "failed", "code": "engine_gone", "reason": ""}


def test_a_good_start_is_ready(tmp_path: Path) -> None:
    shell, _client, api, port = _shell(tmp_path)
    thread = threading.Thread(target=shell.run)
    thread.start()
    _wait_for(lambda: api.start_state()["state"] == "ready")

    port.close()
    thread.join(10)

    assert not thread.is_alive()


def test_the_packaged_app_starts_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    command, env = engine_command(None, None)

    assert command == [sys.executable, "serve", "--stdio"]
    assert env is None
