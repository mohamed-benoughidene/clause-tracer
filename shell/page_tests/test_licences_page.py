"""Page tests for the third-party licences (S12C-M8-T2)."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

ROOT = Path(__file__).resolve().parents[2]
PAGES_DIR = ROOT / "shell" / "pages"
SOURCE = "https://pypi.org/project/pikepdf/1.2/"


def _built_page() -> Path:
    """The page with one entry, as the build writes it, beside the real one."""
    spec = importlib.util.spec_from_file_location("licences", ROOT / "installer" / "licences.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["licences"] = module
    spec.loader.exec_module(module)
    entry = module.Entry(
        name="pikepdf",
        version="1.2",
        licence="MPL-2.0",
        source=SOURCE,
        texts=(("LICENSE", "Mozilla " + "x" * 400),),
    )
    # A page loads its scripts from its own folder, so the test hands the text to the browser.
    target = ROOT / "build" / "test-licences.html"
    module.write_page([entry], PAGES_DIR / "licences.html", target)
    return target


def _open(page: Page, fake: Any) -> None:
    fake(page, {}, [])
    address = (PAGES_DIR / "licences.html").as_uri()
    body = _built_page().read_text(encoding="utf-8")
    page.route(address, lambda route: route.fulfill(body=body, content_type="text/html"))
    page.goto(address)


def test_help_leads_to_the_licences_and_back(page: Page, fake: Any) -> None:
    fake(page, {}, [])
    page.goto((PAGES_DIR / "help.html").as_uri())
    page.click("text=Third-party licences")
    page.wait_for_url("**/licences.html")
    page.click("text=Back to Help")
    page.wait_for_url("**/help.html#legal")


def test_an_entry_opens_and_its_source_goes_through_the_warning(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click("summary")

    assert page.locator(".licence-text").is_visible()
    page.click('[data-act="open-source"]')
    assert page.inner_text("#link-address") == SOURCE
    assert page.evaluate("() => window.__fake.openLink") == []

    page.click('[data-act="open-link"]')
    page.wait_for_function("() => window.__fake.openLink.length === 1")
    assert page.evaluate("() => window.__fake.openLink[0]") == SOURCE


def test_a_long_line_does_not_widen_the_page(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click("summary")

    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
