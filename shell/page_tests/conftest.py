"""Fixtures for the page tests: a real browser and a fake window.pywebview.api."""

import json
import os
import sys
from collections.abc import Callable, Generator, Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from time_limit import Write, helpers_stopped, phase_limit  # noqa: E402

FAKE_API = HERE / "fake_api.js"

Fake = Callable[[Page, Any, list[dict[str, Any]]], None]


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    # Every test here runs a page in a browser, and Playwright reaches its
    # browser over a socket, which `--disable-socket` would stop. This hook gets
    # every collected test of the session, so only the tests of this folder are marked.
    for item in items:
        if HERE not in Path(str(item.path)).resolve().parents:
            continue
        item.add_marker(pytest.mark.pages)
        item.add_marker(pytest.mark.enable_socket)


def _log_writer(config: pytest.Config) -> Write:
    terminal = config.get_terminal_writer()
    capture = config.pluginmanager.getplugin("capturemanager")

    def write(text: str) -> None:
        # Straight to the log: what pytest captures shows only when the phase has ended.
        with capture.global_and_fixture_disabled():
            terminal.write(text, flush=True)

    return write


def _limited(item: pytest.Item, phase: str) -> Generator[None, object, object]:
    # The walks of the explorer take minutes on purpose. Nobody runs them in the checks.
    if os.environ.get("EXPLORE_RUN") == "1":
        return (yield)
    with phase_limit(item.nodeid, phase, _log_writer(item.config)):
        return (yield)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> Generator[None, object, object]:
    return (yield from _limited(item, "set-up"))


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_call(item: pytest.Item) -> Generator[None, object, object]:
    return (yield from _limited(item, "test"))


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_teardown(item: pytest.Item) -> Generator[None, object, object]:
    return (yield from _limited(item, "tear-down"))


@pytest.fixture(params=["chromium", "webkit"])
def browser_name(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def page(browser_name: str, pytestconfig: pytest.Config) -> Iterator[Page]:
    with sync_playwright() as playwright:
        browser_type = {"chromium": playwright.chromium, "webkit": playwright.webkit}[browser_name]
        browser = browser_type.launch()
        # No viewport: WebKit cannot resize its window in this headless session.
        page = browser.new_page(no_viewport=True)
        yield page
        with helpers_stopped(_log_writer(pytestconfig)):
            browser.close()


@pytest.fixture
def fake() -> Fake:
    def apply(page: Page, table: Any, events: list[dict[str, Any]]) -> None:
        script = FAKE_API.read_text(encoding="utf-8")
        script = script.replace("__TABLE__", json.dumps(table))
        script = script.replace("__EVENTS__", json.dumps(events))
        page.add_init_script(script)

    return apply
