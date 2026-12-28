"""Page tests for the boot page and the first-launch screens (S12B-M3-T3)."""

import shutil
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE.parent / "pages"
BOOT = (PAGES_DIR / "boot.html").as_uri()
INDEX = (PAGES_DIR / "index.html").as_uri()
KEY = "sk-or-v1-secret-test-key"
HOME_STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Home</title></head>'
    '<body><script src="assets/app.js"></script></body></html>'
)
HOLD_CHECK_KEY = """
(() => {
  const start = window.pywebview.api.call;
  window.pywebview.api.call = (method, params) => {
    if (method !== "check_key") return start(method, params);
    return new Promise(resolve => {
      window.__releaseCheckKey = () => resolve(start(method, params));
    });
  };
})();
"""


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "home.html").write_bytes(HOME_STUB.encode("utf-8"))
    return root


def _settings(theme: str = "system", text_size: int = 100) -> dict[str, Any]:
    return {"get_settings": {"settings": {"theme": theme, "text_size": text_size}}}


def _goes_to(page: Page, name: str) -> None:
    page.wait_for_url(lambda url: url.endswith(name))


def _open_key_view(page: Page, fake: Any, table: Any) -> None:
    fake(page, table, [])
    page.goto(INDEX)
    page.click('[data-act="to-key"]')


def test_boot_goes_home_with_a_key(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {**_settings(), "check_key": {"has_key": True}}, [])
    page.goto((pages_root / "boot.html").as_uri())

    _goes_to(page, "home.html")


def test_boot_goes_to_first_launch_without_a_key(page: Page, fake: Any) -> None:
    fake(page, {**_settings(), "check_key": {"has_key": False}}, [])
    page.goto(BOOT)

    _goes_to(page, "index.html")


@pytest.mark.parametrize(
    ("welcome_done", "reviews"),
    [(True, []), (False, [{"review_id": "1"}])],
    ids=["the welcome was left before", "a review is stored"],
)
def test_boot_goes_home_without_a_key_after_the_first_launch(
    page: Page, fake: Any, pages_root: Path, welcome_done: bool, reviews: list[Any]
) -> None:
    # Spec 3, step 1: "First launch only". The stored review covers an update from 0.9.0.
    settings = _settings()
    settings["get_settings"]["settings"]["welcome_done"] = welcome_done
    table = {**settings, "check_key": {"has_key": False}, "list_reviews": {"reviews": reviews}}
    fake(page, table, [])
    page.goto((pages_root / "boot.html").as_uri())

    _goes_to(page, "home.html")


@pytest.mark.parametrize(
    ("in_key_view", "link", "goes_to"),
    [
        (False, "Open the free sample contract", "review.html?sample"),
        (True, "Skip for now", "home.html"),
    ],
)
def test_leaving_the_welcome_page_is_kept(
    page: Page, fake: Any, pages_root: Path, in_key_view: bool, link: str, goes_to: str
) -> None:
    (pages_root / "review.html").write_bytes(HOME_STUB.encode("utf-8"))
    sent: list[str] = []
    page.expose_function("__record", sent.append)
    fake(page, _settings(), [])
    page.goto((pages_root / "index.html").as_uri())
    if in_key_view:
        page.click('[data-act="to-key"]')

    page.click(f"a:has-text('{link}')")

    _goes_to(page, goes_to)
    assert sent.count("set_settings") == 1


def test_a_saved_key_also_keeps_that_the_welcome_was_left(page: Page, fake: Any) -> None:
    # The key can be removed later. The welcome does not come back then.
    _open_key_view(page, fake, {"set_key": {"saved": True}})
    page.fill("#key", KEY)
    page.click('[data-act="save-key"]')
    page.wait_for_selector('[data-state="key-ok"].on')

    calls = page.evaluate("() => window.__fake.calls")
    assert {"method": "set_settings", "params": {"welcome_done": True}} in calls


def test_settings_that_cannot_be_saved_do_not_hold_the_user(
    page: Page, fake: Any, pages_root: Path
) -> None:
    fake(page, {"set_settings": {"error": {"code": "config", "context": {}}}}, [])
    page.goto((pages_root / "index.html").as_uri())
    page.click('[data-act="to-key"]')

    page.click("a:has-text('Skip for now')")

    _goes_to(page, "home.html")


def test_boot_applies_theme_and_text_size(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {**_settings("dark", 150), "check_key": {"has_key": True}}, [])
    page.add_init_script(HOLD_CHECK_KEY)
    page.goto((pages_root / "boot.html").as_uri())
    page.wait_for_function(
        """() => window.__releaseCheckKey
            && document.documentElement.dataset.theme === "dark"
            && document.documentElement.dataset.text === "150" """
    )
    page.evaluate("() => window.__releaseCheckKey()")

    _goes_to(page, "home.html")


def test_boot_does_not_use_window_name(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {**_settings(), "check_key": {"has_key": True}}, [])
    # Without the hold, the page can leave while the test reads it.
    page.add_init_script(HOLD_CHECK_KEY)
    page.goto((pages_root / "boot.html").as_uri())
    page.wait_for_function("() => window.__releaseCheckKey")

    assert page.evaluate("() => window.name") == ""
    page.evaluate("() => window.__releaseCheckKey()")
    _goes_to(page, "home.html")
    assert page.evaluate("() => window.name") == ""


def test_key_saved_goes_home(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {"set_key": {"saved": True}}, [])
    page.goto((pages_root / "index.html").as_uri())
    page.click('[data-act="to-key"]')
    page.fill("#key", KEY)
    page.click('[data-act="save-key"]')

    _goes_to(page, "home.html")


def test_key_rejected_shows_key_error(page: Page, fake: Any) -> None:
    error = {"code": "key_rejected", "context": {}}
    _open_key_view(page, fake, {"set_key": {"error": error}})
    page.fill("#key", KEY)
    page.click('[data-act="save-key"]')
    page.wait_for_selector('[data-state="key-error"].on')


def test_key_is_not_in_the_url_or_the_toast(page: Page, fake: Any) -> None:
    _open_key_view(page, fake, {"set_key": {"saved": True}})
    page.fill("#key", KEY)
    page.click('[data-act="save-key"]')
    page.wait_for_selector('[data-state="key-ok"].on')

    assert KEY not in page.url
    assert KEY not in page.evaluate("() => document.body.innerText")


def test_checking_state_shows_while_waiting(page: Page, fake: Any) -> None:
    _open_key_view(page, fake, {})
    page.evaluate(
        """() => {
            window.pywebview.api.call = method => method === "set_key"
                ? new Promise(() => {})
                : Promise.resolve({ ok: true, result: {} });
        }"""
    )
    page.fill("#key", KEY)
    page.click('[data-act="save-key"]')

    assert page.evaluate(
        """() => document.querySelector('[data-state="checking"]').classList.contains("on")"""
    )


@pytest.mark.parametrize(
    "code,words",
    [
        (
            "network_unavailable",
            "The AI service can't be reached. Check your internet connection, then try again.",
        ),
        ("service_failed", "The AI service has a problem. Try again in a few minutes."),
        ("model_timeout", "The AI service took too long to answer. Try again."),
        ("rate_limited", "The AI service is busy. Try again in a minute."),
    ],
)
def test_a_key_check_that_cannot_reach_the_service_shows_its_words(
    page: Page, fake: Any, code: str, words: str
) -> None:
    _open_key_view(page, fake, {"set_key": {"error": {"code": code, "context": {}}}})
    page.fill("#key", KEY)
    page.click('[data-act="save-key"]')
    page.wait_for_function("() => document.getElementById('key-status').textContent !== ''")

    assert page.inner_text("#key-status") == words
    assert not page.evaluate("() => document.getElementById('key-error').classList.contains('on')")


def test_an_unexpected_code_on_the_key_page_opens_the_error_page(page: Page, fake: Any) -> None:
    _open_key_view(page, fake, {"set_key": {"error": {"code": "weird", "context": {}}}})
    page.fill("#key", KEY)
    page.click('[data-act="save-key"]')

    page.wait_for_url("**/error.html?code=weird")
