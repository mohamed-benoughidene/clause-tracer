"""Page tests for the passphrase dialog on the boot and settings pages (S12B-M8-T2)."""

from pathlib import Path
from typing import Any, Final

import pytest
from playwright.sync_api import Page, Route

PAGES_DIR: Final = Path(__file__).resolve().parent.parent / "pages"
PAGE_NAMES: Final = ("boot.html", "settings.html")
TABLE: Final[dict[str, Any]] = {
    "get_settings": {"settings": {"theme": "system", "text_size": 100}},
    "check_key": {"has_key": True},
}
CAPTURE_ASKS: Final = """
(() => {
  window.__asks = {};
  let stored;
  Object.defineProperty(window, "CT_BRIDGE", {
    configurable: true,
    get: () => stored,
    set: (value) => {
      stored = value;
      const start = value.onEvent;
      value.onEvent = (name, fn) => { window.__asks[name] = fn; return start(name, fn); };
    },
  });
})();
"""
HOLD_CHECK_KEY: Final = """
(() => {
  const start = window.pywebview.api.call;
  window.pywebview.api.call = (method, params) => {
    if (method !== "check_key") return start(method, params);
    return new Promise(() => {});
  };
})();
"""


def _open(page: Page, fake: Any, name: str) -> None:
    state = {"loaded": False}

    def route(request: Route) -> None:
        if not request.request.is_navigation_request():
            request.continue_()
        elif state["loaded"]:
            request.abort()
        else:
            state["loaded"] = True
            request.continue_()

    page.route("**/*", route)
    fake(page, TABLE, [])
    page.add_init_script(CAPTURE_ASKS)
    page.add_init_script(HOLD_CHECK_KEY)
    page.goto((PAGES_DIR / name).as_uri())
    page.evaluate(
        """() => {
            window.__answers = [];
            window.pywebview.api.answer_ask = (id, answer) => window.__answers.push([id, answer]);
        }"""
    )


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_passphrase_dialog_opens_on_the_event(page: Page, fake: Any, name: str) -> None:
    _open(page, fake, name)

    page.evaluate("() => window.__asks.ask_passphrase({ask_id: 'a1'})")

    assert page.evaluate("() => document.getElementById('passphrase').open")
    assert page.evaluate("() => document.querySelectorAll('#passphrase .field')[1].hidden")


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_new_passphrase_needs_two_equal_fields(page: Page, fake: Any, name: str) -> None:
    _open(page, fake, name)
    page.evaluate("() => window.__asks.ask_new_passphrase({ask_id: 'a1'})")
    page.fill("#passphrase-first", "abc")
    page.fill("#passphrase-second", "abd")

    page.locator("#passphrase .dialog-foot button").nth(1).click()

    assert page.evaluate("() => window.__answers") == []
    assert page.evaluate("() => document.getElementById('passphrase').open")

    page.fill("#passphrase-second", "abc")
    page.locator("#passphrase .dialog-foot button").nth(1).click()

    assert page.evaluate("() => window.__answers") == [["a1", {"first": "abc", "second": "abc"}]]


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_passphrase_is_not_in_the_url_or_the_toast(page: Page, fake: Any, name: str) -> None:
    secret = "correct-horse-battery-staple"
    console: list[str] = []
    page.on("console", lambda message: console.append(message.text))
    _open(page, fake, name)
    page.evaluate("() => window.__asks.ask_passphrase({ask_id: 'a1'})")
    page.fill("#passphrase-first", secret)

    page.locator("#passphrase .dialog-foot button").nth(1).click()

    assert page.evaluate("() => window.__answers") == [["a1", {"passphrase": secret}]]
    assert secret not in page.url
    assert secret not in page.evaluate("() => document.body.innerText")
    assert [text for text in console if secret in text] == []


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_escape_answers_the_ask_as_cancelled(page: Page, fake: Any, name: str) -> None:
    _open(page, fake, name)
    page.evaluate("() => window.__asks.ask_passphrase({ask_id: 'a1'})")

    page.keyboard.press("Escape")

    assert page.evaluate("() => window.__answers") == [["a1", {"cancelled": True}]]
    assert not page.evaluate("() => document.getElementById('passphrase').open")


WARNING = (
    "This computer has no password store, so a passphrase keeps your reviews safe. "
    "If you forget it, your reviews can't be opened again."
)


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_enter_answers_with_the_passphrase(page: Page, fake: Any, name: str) -> None:
    _open(page, fake, name)
    page.evaluate("() => window.__asks.ask_passphrase({ask_id: 'a1'})")
    page.fill("#passphrase-first", "typed-words")

    page.press("#passphrase-first", "Enter")

    assert page.evaluate("() => window.__answers") == [["a1", {"passphrase": "typed-words"}]]


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_a_new_passphrase_warns_about_forgetting_it(page: Page, fake: Any, name: str) -> None:
    _open(page, fake, name)
    page.evaluate("() => window.__asks.ask_new_passphrase({ask_id: 'a1'})")

    assert page.locator("#passphrase-text").is_visible()
    assert page.inner_text("#passphrase-text") == WARNING

    page.keyboard.press("Escape")
    page.evaluate("() => window.__asks.ask_passphrase({ask_id: 'a2'})")

    assert page.locator("#passphrase-text").is_hidden()


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_an_empty_passphrase_says_so(page: Page, fake: Any, name: str) -> None:
    _open(page, fake, name)
    page.evaluate("() => window.__asks.ask_passphrase({ask_id: 'a1'})")

    page.locator("#passphrase .dialog-foot button").nth(1).click()

    assert page.evaluate("() => window.__answers") == []
    assert page.inner_text("#passphrase-problem") == "The passphrase is empty."
    assert page.evaluate("() => document.getElementById('passphrase-problem').hidden") is False

    page.fill("#passphrase-first", "abc")
    page.locator("#passphrase .dialog-foot button").nth(1).click()

    assert page.evaluate("() => window.__answers") == [["a1", {"passphrase": "abc"}]]
    assert page.evaluate("() => document.getElementById('passphrase-problem').hidden") is True


@pytest.mark.parametrize("name", PAGE_NAMES)
def test_different_passphrases_say_so(page: Page, fake: Any, name: str) -> None:
    _open(page, fake, name)
    page.evaluate("() => window.__asks.ask_new_passphrase({ask_id: 'a1'})")
    page.fill("#passphrase-first", "abc")
    page.fill("#passphrase-second", "abd")

    page.locator("#passphrase .dialog-foot button").nth(1).click()

    assert page.evaluate("() => window.__answers") == []
    assert page.inner_text("#passphrase-problem") == "The two passphrases don't match."

    page.fill("#passphrase-second", "abc")
    page.locator("#passphrase .dialog-foot button").nth(1).click()

    assert page.evaluate("() => window.__answers") == [["a1", {"first": "abc", "second": "abc"}]]
    assert page.evaluate("() => document.getElementById('passphrase-problem').hidden") is True
