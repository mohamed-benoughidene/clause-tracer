"""The real bridge for the page journey test: the real Api over the saved-replies engine.

Input:   a Playwright page, a temporary engine folder, the sample contract and a save path.
Output:  the engine client, for the test to close.
Effects: starts the engine and exposes `__call` to the page.
"""

from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from clause_tracer_shell.api import Api
from clause_tracer_shell.client import EngineClient
from clause_tracer_shell.tests.real_engine import real_engine_command

HERE = Path(__file__).resolve().parent
POLL_SECONDS = 0.25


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


def install(
    page: Page,
    folder: Path,
    contract: Path,
    saved: Path,
) -> EngineClient:
    """Start the engine, put the real Api behind `__call`, and install the bridge."""
    command, env = real_engine_command(folder)
    client = EngineClient(command, env)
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
    page.add_init_script(path=HERE / "real_bridge.js")
    return client
