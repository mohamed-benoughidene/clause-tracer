"""Page tests for the error page and the engine-error rule (S12B-M2-T5)."""

from pathlib import Path
from typing import Any

from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
BLANK = (HERE / "blank.html").as_uri()
ERROR_PAGE = (HERE.parent / "pages" / "error.html").as_uri()


def _wait_for_details(page: Page) -> str:
    page.wait_for_function("() => document.querySelector('pre').textContent.length > 0")
    details = page.text_content("pre")
    assert details is not None
    return details


def test_error_page_shows_code(page: Page, fake: Any) -> None:
    fake(page, {}, [])
    page.goto(ERROR_PAGE + "?code=engine_gone&step=start")

    details = _wait_for_details(page)

    assert details.splitlines() == ["Clause Tracer t", "step: start", "error: engine_gone"]
    assert page.text_content("h1") == "The review couldn't be opened"


def test_error_page_applies_settings(page: Page, fake: Any) -> None:
    settings = {"theme": "dark", "text_size": 150}
    fake(page, {"get_settings": {"settings": settings}}, [])
    page.goto(ERROR_PAGE + "?code=engine_gone")

    page.wait_for_function("() => document.documentElement.dataset.text === '150'")
    assert page.evaluate("() => document.documentElement.dataset.theme") == "dark"


def _reject_to_error_event(page: Page, method: str) -> None:
    """Make a real rejected bridge call, then fire the event the browser would.

    Chromium does not fire `unhandledrejection` for a rejection from a
    `file://` script, so the event is fired here with the error the call made.
    """
    page.evaluate(
        """async method => {
            try { await CT_BRIDGE.call(method); }
            catch (error) {
                window.dispatchEvent(new PromiseRejectionEvent("unhandledrejection", {
                    promise: Promise.resolve(), reason: error,
                }));
            }
        }""",
        method,
    )


def test_details_hold_no_contract_text(page: Page, fake: Any) -> None:
    error = {"code": "unreadable_file", "context": {"text": "Karim"}}
    fake(page, {"get_review": {"error": error}}, [])
    page.goto(BLANK)

    _reject_to_error_event(page, "get_review")
    page.wait_for_url(lambda url: url.endswith("error.html?code=unreadable_file"))

    page.goto(ERROR_PAGE + "?code=unreadable_file")
    details = _wait_for_details(page)
    assert "Karim" not in details
    assert "unreadable_file" in details


def test_bad_code_becomes_unknown(page: Page, fake: Any) -> None:
    fake(page, {}, [])
    page.goto(ERROR_PAGE + "?code=%3Cb%3E")

    details = _wait_for_details(page)

    assert details.endswith("error: unknown")


def test_unhandled_rejection_goes_to_error_page(page: Page, fake: Any) -> None:
    error = {"code": "review_running", "context": {}}
    fake(page, {"get_review": {"error": error}}, [])
    page.goto(BLANK)

    _reject_to_error_event(page, "get_review")

    page.wait_for_url(lambda url: url.endswith("error.html?code=review_running"))
