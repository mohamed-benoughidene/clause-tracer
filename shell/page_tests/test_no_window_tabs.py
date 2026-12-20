"""Page test for the shell without the prototype's demo tabs (S12B-M4-T5, S12B-M7-T8)."""

import json
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGE = (HERE.parent / "pages" / "contract-check.html").as_uri()
FIXTURES = HERE / "fixtures"
REVIEW_ID = "00000000000000000000000000000001"


def test_no_tab_strip_and_nothing_stored(page: Page, fake: Any) -> None:
    review = json.loads((FIXTURES / "get_review_ready.json").read_text(encoding="utf-8"))
    fake(page, {"get_review": review}, [])
    page.goto(PAGE + "?review=" + REVIEW_ID)
    page.wait_for_timeout(200)

    assert page.locator(".wintab-title", has_text="Brightline web build").count() == 0
    assert page.evaluate("window.name") == ""
