"""The life cycle of the shell: the engine command, the window run and the asks.

Input:   the saved replies, a data folder, and the window, engine and bridge.
Output:  `engine_command` gives the child command and its environment;
         `Shell.run` returns the exit code of the app.
Raises:  nothing to the caller: a failure becomes an exit code.
Effects: starts and stops the engine, loads the window, writes the settings file.
"""

import json
import os
import sys
import threading
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from clause_tracer_shell import guard
from clause_tracer_shell.api import Api
from clause_tracer_shell.client import EngineClient, EngineError
from clause_tracer_shell.window import WindowPort

WINDOW_TIMEOUT_SECONDS: Final = 90.0
CLOSE_GRACE_SECONDS: Final = 10.0
ASK_TIMEOUT_SECONDS: Final = 300.0
APP_VERSION: Final = "0.10.0"
_ASK_EVENTS: Final = {
    "passphrase": "ask_passphrase",
    "new_passphrase": "ask_new_passphrase",
    "yes_no": "ask_yes_no",
}


def _settings_path(folder: Path) -> Path:
    if sys.platform == "win32":
        return folder / "config" / "Clause Tracer" / "settings.json"
    return folder / "config" / "clause-tracer" / "settings.json"


def _process_env(folder: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "XDG_CONFIG_HOME": str(folder / "config"),
            "XDG_DATA_HOME": str(folder),
            "APPDATA": str(folder / "config"),
            "LOCALAPPDATA": str(folder),
        }
    )
    return env


def _write_settings(folder: Path, *, saved_replies: bool) -> None:
    path = _settings_path(folder)
    kept = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data: dict[str, object] = {"data_dir": str(folder / "data")}
    if saved_replies:
        data["default_model"] = "m1"
    data.update(kept)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def engine_command(
    saved_replies: Path | None, data_dir: Path | None
) -> tuple[list[str], dict[str, str] | None]:
    """The command that starts the engine, and its environment when a data folder is given."""
    # The packaged app is one program: it starts itself with other words (installer/entry.py).
    is_packaged = bool(getattr(sys, "frozen", False))
    program = [sys.executable] if is_packaged else [sys.executable, "-m", "clause_tracer.cli"]
    command = [*program, "serve", "--stdio"]
    if saved_replies is not None:
        command.extend(["--saved-replies", str(saved_replies)])
    if data_dir is None:
        return command, None
    # A folder of its own has keys of its own, so it never changes the ones of the real reviews.
    command.append("--separate-keys")
    _write_settings(data_dir, saved_replies=saved_replies is not None)
    return command, _process_env(data_dir)


class Shell:
    """One window, one engine, and the bridge between them."""

    def __init__(
        self,
        port: WindowPort,
        client: EngineClient,
        api: Api,
        pages_root: Path,
        *,
        ask_timeout: float = ASK_TIMEOUT_SECONDS,
    ) -> None:
        self._port = port
        self._client = client
        self._api = api
        self._pages_root = pages_root
        self._ask_timeout = ask_timeout
        # The engine's asks reach the page through this object, in their own thread.
        self._client._on_ask = self._on_ask

    def run(self) -> int:
        """Start the engine, show the window, then close the engine when the window ends.

        The engine may ask for a passphrase before it answers `hello`, and the dialog is on the
        boot page. So the window opens first and waits for `hello` in the background.
        """
        started = True
        try:
            self._client.start_begin(APP_VERSION)
        except EngineError as error:
            started = False
            self._api._start_failed(error)
        except OSError:
            started = False
            self._api._start_failed(EngineError("engine_gone", {}))
        closed = threading.Event()

        def closing() -> bool:
            closed.set()
            return True

        # Watch the closing from the start: a window closed during start-up must end the run.
        self._port.on_closing(closing)
        self._port.load(guard.allowed_start_url(self._pages_root, "boot.html"))
        if not self._port.show_when_ready(WINDOW_TIMEOUT_SECONDS):
            print("The window did not open in 90 seconds.", file=sys.stderr)
            self._client.close(grace=CLOSE_GRACE_SECONDS)
            return 2
        hello_failed = threading.Event()

        def wait_for_hello() -> None:
            try:
                self._client.start_finish()
            except EngineError as error:
                # The first page reads the reason and shows it; the window stays open for it.
                self._api._start_failed(error)
                hello_failed.set()
            else:
                self._api._start_ready()

        if started:
            threading.Thread(target=wait_for_hello, daemon=True).start()
        closed.wait()
        code = self._client.close(grace=CLOSE_GRACE_SECONDS)
        return 0 if started and not hello_failed.is_set() and code == 0 else 1

    def _on_ask(self, kind: str, body: Mapping[str, object]) -> Mapping[str, object]:
        """Put the ask in the event stream, then wait for the page's answer."""
        name = _ASK_EVENTS.get(kind)
        if name is None:
            return {"cancelled": True}
        ask_id = uuid.uuid4().hex
        pending = self._api._open_ask(ask_id)
        self._client.post_local({"event": name, "ask_id": ask_id, "context": dict(body)})
        answered = pending.done.wait(self._ask_timeout)
        self._api._close_ask(ask_id)
        if not answered or pending.result is None:
            return {"cancelled": True}
        return pending.result
