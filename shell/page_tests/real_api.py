"""The real bridge for the page journey test: the real Api over the saved-replies engine.

Input:   a Playwright page, a temporary engine folder, the sample contract and a save path.
Output:  the engine client, for the test to close.
Effects: starts the engine and exposes `__call` to the page.
"""

import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from clause_tracer_shell.api import Api
from clause_tracer_shell.client import EngineClient
from clause_tracer_shell.lifecycle import _process_env, _write_settings
from clause_tracer_shell.tests.real_engine import REPO_ROOT, real_engine_command

HERE = Path(__file__).resolve().parent
POLL_SECONDS = 0.25
SCRIPTED_CHILD = HERE / "scripted_child.py"


class FixedDialogs:
    """The file dialogs, with one contract to pick and one path to save."""

    def __init__(self, contract: Path, saved: Path) -> None:
        self._contract = contract
        self._saved = saved

    def pick_file(self) -> str | None:
        return str(self._contract)

    def save_file(self, suggested: str) -> str | None:
        return str(self._saved)


class NoOpOpener:
    """The system browser is not opened in a page test."""

    def open_url(self, url: str) -> None:
        return None


def _start_api(page: Page, client: EngineClient, contract: Path, saved: Path, hold_ms: int) -> None:
    client.start("t")
    api = Api(
        client,
        FixedDialogs(contract, saved),
        NoOpOpener(),
        poll_seconds=POLL_SECONDS,
    )
    api._start_ready()

    def call(name: str, args: list[Any]) -> Any:
        target = getattr(api, name)
        return target(*args)

    page.expose_function("__call", call)
    page.add_init_script(f"window.__holdMs = {int(hold_ms)};")
    page.add_init_script(path=HERE / "real_bridge.js")


def install(
    page: Page,
    folder: Path,
    contract: Path,
    saved: Path,
    *,
    hold_ms: int = 0,
) -> EngineClient:
    """Start the engine, put the real Api behind `__call`, and install the bridge.

    `hold_ms` keeps each answer back for that many milliseconds (0 is normal speed).
    """
    command, env = real_engine_command(folder)
    client = EngineClient(command, env)
    _start_api(page, client, contract, saved, hold_ms)
    return client


def install_scripted(
    page: Page,
    folder: Path,
    contract: Path,
    saved: Path,
    script: Mapping[str, Sequence[str | int]],
    *,
    hold_ms: int = 0,
    names: tuple[str, ...] = (),
) -> EngineClient:
    """As `install`, but the AI answers come from `script` for each step it names.

    Every AI request goes to `folder / "ai-requests.jsonl"`. The script file goes beside it.
    `names` are the personal names the detector finds (a name the user must confirm).
    """
    folder.mkdir(parents=True, exist_ok=True)
    _write_settings(folder, saved_replies=True)
    script_path = folder / "scripts.json"
    script_path.write_text(json.dumps(script, ensure_ascii=False), encoding="utf-8")
    (folder / "planted.json").write_text(json.dumps(list(names)), encoding="utf-8")
    env = _process_env(folder)
    env["PYTHONPATH"] = os.pathsep.join([str(REPO_ROOT / "src"), str(REPO_ROOT)])
    command = [sys.executable, str(SCRIPTED_CHILD), str(folder), str(script_path)]
    client = EngineClient(command, env)
    _start_api(page, client, contract, saved, hold_ms)
    return client
