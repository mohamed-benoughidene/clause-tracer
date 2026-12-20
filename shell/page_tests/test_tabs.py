"""Page tests for the window tabs, kept in memory by the shell (S12B-M7-T8)."""

import json
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES = HERE.parent / "pages"
FIXTURES = HERE / "fixtures"
HOME = (PAGES / "home.html").as_uri()
NEW_REVIEW = (PAGES / "new-review.html").as_uri()
CONTRACT_CHECK = (PAGES / "contract-check.html").as_uri()
REVIEW_ONE = "0" * 31 + "1"
REVIEW_TWO = "0" * 31 + "2"
TABS = [
    {"id": REVIEW_ONE, "title": "First contract", "page": "review.html"},
    {"id": REVIEW_TWO, "title": "Second contract", "page": "output.html"},
]


def _ready_review() -> dict[str, Any]:
    review: dict[str, Any] = json.loads(
        (FIXTURES / "get_review_ready.json").read_text(encoding="utf-8")
    )
    return review


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = page.evaluate(
        "(method) => window.__fake.calls.filter(call => call.method === method)", method
    )
    return result


def test_strip_shows_open_reviews(page: Page, fake: Any) -> None:
    fake(page, {"tabs": TABS}, [])
    page.goto(HOME)

    titles = page.locator(".wintab-title").all_text_contents()

    assert titles == ["First contract", "Second contract"]


def test_current_tab_is_marked(page: Page, fake: Any) -> None:
    fake(page, {"get_review": _ready_review(), "tabs": TABS}, [])
    page.goto(CONTRACT_CHECK + "?review=" + REVIEW_ONE)
    page.wait_for_function("() => document.querySelectorAll('.wintab').length >= 1")

    current = page.locator(".wintab.is-current .wintab-title")

    assert current.count() == 1
    assert current.text_content() == "contract.txt"


def test_close_current_goes_home_and_does_not_cancel(page: Page, fake: Any) -> None:
    heard: list[str] = []
    page.expose_function("__record", heard.append)
    fake(page, {"get_review": _ready_review(), "tabs": TABS}, [])
    page.goto(CONTRACT_CHECK + "?review=" + REVIEW_ONE)
    page.wait_for_function("() => document.querySelectorAll('.wintab').length >= 1")

    page.click(".wintab.is-current .wintab-close")
    page.wait_for_url("**/home.html")

    assert heard.count("close_tab") == 1
    assert not [name for name in heard if "cancel" in name]


def test_delete_review_drops_the_tab(page: Page, fake: Any) -> None:
    reviews = json.loads((FIXTURES / "list_reviews.json").read_text(encoding="utf-8"))
    fake(page, {"list_reviews": reviews, "tabs": TABS}, [])
    page.goto(HOME)
    page.wait_for_selector('tr[data-group="done"] [data-act="delete"]')

    page.click('tr[data-group="done"] [data-act="delete"]')
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'close_tab')")

    review_id = reviews["reviews"][0]["review_id"]
    assert _calls(page, "close_tab")[0]["params"] == {"review_id": review_id}


def test_pie_shows_checked_share(page: Page, fake: Any) -> None:
    fake(page, {"tabs": TABS}, [])
    page.goto(HOME)
    page.evaluate("() => CT_TABS.progress('" + REVIEW_ONE + "', 3, 10)")
    page.wait_for_selector(".pie[data-pie-id='" + REVIEW_ONE + "']")

    offset = page.evaluate(
        "() => document.querySelector(\".pie[data-pie-id='" + REVIEW_ONE + "'] .pie-fill\")"
        ".style.strokeDashoffset"
    )

    assert offset == f"{21.99 * 0.7:.2f}"


def test_hostile_title_stays_text(page: Page, fake: Any) -> None:
    hostile = '<img src="x" onerror="window.__pwned = 1">'
    fake(page, {"tabs": [{"id": REVIEW_ONE, "title": hostile, "page": "review.html"}]}, [])
    page.goto(HOME)
    page.wait_for_selector(".wintab-title")

    assert page.locator(".wintabs img").count() == 0
    assert page.locator(".wintab-title").text_content() == hostile
    assert page.evaluate("() => window.__pwned === undefined")


def test_missing_bridge_method_shows_home_only(page: Page, fake: Any) -> None:
    table = {"tabs": TABS, "without_tab_methods": ["list_tabs"]}
    fake(page, table, [])
    page.goto(HOME)
    page.wait_for_selector(".wintab-home")
    page.wait_for_timeout(200)

    assert page.locator(".wintab").count() == 0
    assert page.locator(".wintab-home").count() == 1
    assert page.locator(".wintab-new").count() == 1


def test_new_review_shows_an_unstored_current_tab(page: Page, fake: Any) -> None:
    fake(page, {"tabs": TABS}, [])
    page.goto(NEW_REVIEW)
    page.wait_for_selector(".wintab.is-current")

    assert page.locator(".wintab.is-current .wintab-title").text_content() == "New review"
    assert _calls(page, "open_tab") == []
