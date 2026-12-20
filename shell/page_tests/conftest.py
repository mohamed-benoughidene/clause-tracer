"""Fixtures for the page tests: a real browser and a fake window.pywebview.api."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, sync_playwright

HERE = Path(__file__).resolve().parent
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


@pytest.fixture(params=["chromium", "webkit"])
def browser_name(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def page(browser_name: str) -> Iterator[Page]:
    with sync_playwright() as playwright:
        browser_type = {"chromium": playwright.chromium, "webkit": playwright.webkit}[browser_name]
        browser = browser_type.launch()
        # No viewport: WebKit cannot resize its window in this headless session.
        page = browser.new_page(no_viewport=True)
        yield page
        browser.close()


@pytest.fixture
def fake() -> Fake:
    def apply(page: Page, table: Any, events: list[dict[str, Any]]) -> None:
        script = FAKE_API.read_text(encoding="utf-8")
        script = script.replace("__TABLE__", json.dumps(table))
        script = script.replace("__EVENTS__", json.dumps(events))
        page.add_init_script(script)

    return apply
