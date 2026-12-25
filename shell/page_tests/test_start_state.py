"""Page tests for the first page while the engine starts, waits or fails (S12C-M1-T5)."""

from pathlib import Path
from typing import Any, Final

import pytest
from playwright.sync_api import Page

PAGES_DIR: Final = Path(__file__).resolve().parent.parent / "pages"
BOOT: Final = (PAGES_DIR / "boot.html").as_uri()
STARTING: Final = {"state": "starting", "code": "", "reason": ""}
WAIT_MS: Final = 5000


def _failed(code: str, reason: str = "") -> dict[str, str]:
    return {"state": "failed", "code": code, "reason": reason}


@pytest.mark.parametrize(
    ("start", "words"),
    [
        (_failed("secret_store_unavailable", "locked"), "is locked or not set up yet"),
        (_failed("secret_store_unavailable"), "didn't answer"),
        (_failed("wrong_passphrase"), "doesn't open your reviews"),
        (_failed("engine_busy"), "already open"),
        (_failed("schema_too_new"), "newer version"),
        (_failed("storage_corrupt"), "can't be read"),
        (_failed("config", "unreadable"), "settings file isn't usable"),
        (_failed("engine_gone"), "stopped while it was starting"),
        (_failed("a_new_code"), "stopped while it was starting"),
    ],
)
def test_a_failed_start_says_why(page: Page, fake: Any, start: dict[str, str], words: str) -> None:
    fake(page, {"start_states": [STARTING, start]}, [{"seq": 1, "event": "engine_gone"}])
    page.goto(BOOT)

    page.wait_for_selector("#start-card:not([hidden])", timeout=WAIT_MS)

    assert page.inner_text("#start-title") == "Clause Tracer can't open your reviews"
    assert words in page.inner_text("#start-body")
    assert page.inner_text("#start-code") == f"Code: {start['code']}"
    assert page.url == BOOT
    assert page.evaluate("() => window.__fake.calls") == []


def test_a_long_wait_says_so(page: Page, fake: Any) -> None:
    fake(page, {"start_states": [STARTING]}, [])
    page.clock.install()
    page.goto(BOOT)
    page.clock.run_for(9000)
    assert page.locator("#start-card").is_hidden()

    page.clock.run_for(2000)

    assert page.inner_text("#start-title") == "Still starting"
    assert page.locator("#start-code").is_hidden()


def test_the_passphrase_dialog_opens_from_the_event_stream(page: Page, fake: Any) -> None:
    ask = {"seq": 1, "event": "ask_new_passphrase", "ask_id": "a1"}
    fake(page, {"start_states": [STARTING]}, [ask])
    page.goto(BOOT)

    page.wait_for_selector("#passphrase[open]", timeout=WAIT_MS)


@pytest.mark.parametrize("name", ["settings.html", "privacy-check.html"])
def test_a_page_with_an_ask_listens_for_it(page: Page, fake: Any, name: str) -> None:
    query = "?review=" + "a" * 32 if name.startswith("privacy") else ""
    fake(page, {"get_settings": {"settings": {"theme": "system", "text_size": 100}}}, [])
    page.goto((PAGES_DIR / name).as_uri() + query)

    page.wait_for_function("() => window.__fake.nextEvents.length > 0", timeout=WAIT_MS)


def test_the_wait_starts_again_after_a_passphrase(page: Page, fake: Any) -> None:
    ask = {"seq": 1, "event": "ask_passphrase", "ask_id": "a1"}
    fake(page, {"start_states": [STARTING]}, [ask])
    page.clock.install()
    page.goto(BOOT)
    page.evaluate(
        "() => { window.__answers = []; window.pywebview.api.answer_ask = "
        "(id, answer) => window.__answers.push([id, answer]); }"
    )
    page.wait_for_selector("#passphrase[open]", timeout=WAIT_MS)

    page.clock.run_for(12000)
    page.fill("#passphrase-first", "typed-words")
    page.locator("#passphrase .dialog-foot button").nth(1).click()
    page.clock.run_for(5000)

    assert page.locator("#start-card").is_hidden()

    page.clock.run_for(6000)

    assert page.locator("#start-card").is_visible()


def test_a_failure_after_the_start_is_shown(page: Page, fake: Any) -> None:
    ready = {"state": "ready", "code": "", "reason": ""}
    error = {"code": "secret_store_unavailable", "context": {}}
    fake(
        page,
        {
            "start_states": [ready],
            "get_settings": {"settings": {"theme": "system", "text_size": 100}},
            "check_key": {"error": error},
        },
        [],
    )
    page.goto(BOOT)

    page.wait_for_selector("#start-card:not([hidden])", timeout=WAIT_MS)

    assert page.inner_text("#start-code") == "Code: secret_store_unavailable"
    assert page.url == BOOT
