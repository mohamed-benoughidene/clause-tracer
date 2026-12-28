"""Page tests for Settings (S12B-M7-T5)."""

from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
SETTINGS_PAGE = (PAGES_DIR / "settings.html").as_uri()
RELEASES = "https://github.com/mohamed-benoughidene/clause-tracer/releases"
SETTINGS: dict[str, Any] = {
    "default_model": "sonnet",
    "step_models": {"match": "sonnet", "judge": "haiku"},
    "private_mode_default": True,
    "send_why_notes": False,
    "auto_delete_days": 30,
    "data_dir": "/home/user/.local/share/clause-tracer",
    "log_level": "warning",
    "theme": "system",
    "text_size": 100,
    "notify_when_done": True,
}


def _answer(**overrides: Any) -> dict[str, Any]:
    answer: dict[str, Any] = {
        "settings": SETTINGS,
        "applies_now": [],
        "applies_at_restart": [],
    }
    answer.update(overrides)
    return answer


def _open(page: Page, fake: Any, **overrides: Any) -> None:
    table: dict[str, Any] = {
        "get_settings": {"settings": SETTINGS},
        "set_settings": _answer(),
        "app_info": {"app_version": "1.0.0", "protocol_version": "1.0.0"},
        "auto_delete_preview": {"days": 7, "would_delete": 4},
        "delete_all": {"deleted": 12},
        "set_key": {"saved": True},
    }
    table.update(overrides)
    fake(page, table, [])
    page.goto(SETTINGS_PAGE)
    page.wait_for_selector('[data-theme-set="system"][aria-pressed="true"]')


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call for call in calls if call["method"] == method]


def _wait_call(page: Page, method: str) -> None:
    page.wait_for_function(f"() => window.__fake.calls.some(call => call.method === '{method}')")


def test_values_come_from_get_settings(page: Page, fake: Any) -> None:
    _open(page, fake)

    assert page.get_attribute('[data-theme-set][aria-pressed="true"]', "data-theme-set") == "system"
    assert page.get_attribute('[data-text-set][aria-pressed="true"]', "data-text-set") == "100"
    assert page.is_checked("#notify-done")
    assert page.is_checked("#private-default")
    assert not page.is_checked("#send-notes")
    assert page.input_value("#auto-delete-days") == "30"
    assert page.locator("#data-dir").text_content() == "/home/user/.local/share/clause-tracer"
    assert page.locator("#log-level").text_content() == "warning"


def test_theme_saves_and_applies(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click('[data-theme-set="dark"]')
    _wait_call(page, "set_settings")

    assert _calls(page, "set_settings")[0]["params"] == {"theme": "dark"}
    assert page.evaluate("() => document.documentElement.dataset.theme") == "dark"


def test_text_size_saves_and_applies(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click('[data-text-set="150"]')
    _wait_call(page, "set_settings")

    assert _calls(page, "set_settings")[0]["params"] == {"text_size": 150}
    assert page.evaluate("() => document.documentElement.dataset.text") == "150"
    assert page.evaluate("() => document.body.style.zoom") == "1.5"


def test_each_control_sends_one_key(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.uncheck("#notify-done")
    _group(page, "privacy")
    page.uncheck("#private-default")
    page.check("#send-notes")
    _group(page, "ai")
    page.fill("#default-model", "haiku")
    page.press("#default-model", "Tab")
    _group(page, "storage")
    page.fill("#auto-delete-days", "90")
    page.press("#auto-delete-days", "Tab")
    page.wait_for_function(
        "() => window.__fake.calls.filter(call => call.method === 'set_settings').length >= 5"
    )

    calls = _calls(page, "set_settings")
    assert all(len(call["params"]) == 1 for call in calls)
    keys = {next(iter(call["params"])) for call in calls}
    assert keys == {
        "notify_when_done",
        "private_mode_default",
        "send_why_notes",
        "default_model",
        "auto_delete_days",
    }


def test_lower_autodelete_asks_with_the_count(page: Page, fake: Any) -> None:
    _open(page, fake)
    _group(page, "storage")
    page.fill("#auto-delete-days", "7")
    page.press("#auto-delete-days", "Tab")
    _wait_call(page, "auto_delete_preview")

    assert _calls(page, "set_settings") == []
    assert page.evaluate("() => document.getElementById('lower-autodelete').open")
    assert "4" in (page.locator("#lower-count").text_content() or "")

    page.click("#lower-yes")
    _wait_call(page, "set_settings")
    assert _calls(page, "set_settings")[0]["params"] == {"auto_delete_days": 7}


def test_raising_autodelete_asks_nothing(page: Page, fake: Any) -> None:
    _open(page, fake)
    _group(page, "storage")
    page.fill("#auto-delete-days", "90")
    page.press("#auto-delete-days", "Tab")
    _wait_call(page, "set_settings")

    assert _calls(page, "auto_delete_preview") == []
    assert not page.evaluate("() => document.getElementById('lower-autodelete').open")


def test_restart_note(page: Page, fake: Any) -> None:
    _open(page, fake, set_settings=_answer(applies_at_restart=["default_model"]))
    _group(page, "ai")
    page.fill("#default-model", "haiku")
    page.press("#default-model", "Tab")
    _wait_call(page, "set_settings")

    # ux-copy 4.14 (restart note): the name the page shows for the setting, never the key.
    text = page.locator("#restart-text").text_content() or ""
    assert text == "This applies after a restart: Model.", text


def test_change_key_is_not_in_the_url_or_toast(page: Page, fake: Any) -> None:
    _open(page, fake)
    _group(page, "ai")
    page.click("#change-key")
    page.fill("#key-input", "sk-or-secret-123")
    page.click("#key-save")
    _wait_call(page, "set_key")

    assert _calls(page, "set_key")[0]["params"] == {"key": "sk-or-secret-123"}
    assert "sk-or-secret-123" not in page.url
    assert "sk-or-secret-123" not in page.evaluate("() => document.body.innerText")


def test_delete_all_asks_then_calls(page: Page, fake: Any) -> None:
    _open(page, fake)
    _group(page, "storage")
    page.click("#delete-all")

    assert page.evaluate("() => document.getElementById('delete-all-dialog').open")
    assert _calls(page, "delete_all") == []

    page.click("#delete-all-yes")
    _wait_call(page, "delete_all")
    assert "12" in (page.locator("#delete-count").text_content() or "")


def test_check_for_updates_opens_the_warning_first(page: Page, fake: Any) -> None:
    _open(page, fake)
    _group(page, "about")
    page.click("#check-updates")

    assert page.evaluate("() => document.getElementById('update-warning').open")
    assert page.evaluate("() => window.__fake.openLink") == []

    page.click("#update-continue")
    page.wait_for_function("() => window.__fake.openLink.length === 1")
    assert page.evaluate("() => window.__fake.openLink[0]") == RELEASES


def test_a_refused_save_of_another_setting_does_not_blame_the_model(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        set_settings={"error": {"code": "config", "context": {"setting": "settings_file"}}},
    )
    before = page.is_checked("#notify-done")
    page.click("#notify-done")
    _wait_call(page, "set_settings")
    page.wait_for_selector('[data-state="settings-cant"].on')

    # ux-copy 4.20, the line of the code `config`.
    assert "The settings file isn't usable." in page.inner_text('[data-state="settings-cant"]')
    assert page.locator('[data-state="model-cant"]').is_visible() is False
    assert page.is_checked("#notify-done") is before


def test_model_cant_state(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        set_settings={"error": {"code": "config", "context": {"setting": "default_model"}}},
    )
    _group(page, "ai")
    page.fill("#default-model", "some-model")
    page.press("#default-model", "Tab")
    _wait_call(page, "set_settings")

    assert page.evaluate(
        """() => document.querySelector('[data-state="model-cant"]').classList.contains("on")"""
    )


def test_delete_all_one_review_uses_the_singular(page: Page, fake: Any) -> None:
    _open(page, fake, delete_all={"deleted": 1})
    _group(page, "storage")
    page.click("#delete-all")
    page.click("#delete-all-yes")
    _wait_call(page, "delete_all")
    page.wait_for_function("() => document.getElementById('delete-count').textContent !== ''")

    assert page.locator("#delete-count").text_content() == "1 review was deleted."


def test_a_setting_that_deletes_one_review_uses_the_singular(page: Page, fake: Any) -> None:
    _open(page, fake, set_settings=_answer(deleted=1))
    _group(page, "ai")
    page.fill("#default-model", "haiku")
    page.press("#default-model", "Tab")
    _wait_call(page, "set_settings")
    page.wait_for_function("() => document.getElementById('delete-count').textContent !== ''")

    assert page.locator("#delete-count").text_content() == "1 review was deleted."


def test_lower_autodelete_one_review_uses_the_singular(page: Page, fake: Any) -> None:
    _open(page, fake, auto_delete_preview={"days": 7, "would_delete": 1})
    _group(page, "storage")
    page.fill("#auto-delete-days", "7")
    page.press("#auto-delete-days", "Tab")
    _wait_call(page, "auto_delete_preview")

    assert page.locator("#lower-count").text_content() == (
        "1 review hasn't changed in 7 days. It'll be deleted, unless you change it first."
    )


def test_remove_key_asks_first_and_the_page_then_says_no_key(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        get_settings={"settings": SETTINGS, "has_key": True},
        remove_key={"removed": True},
    )
    assert "OpenRouter key saved" in page.inner_text(".sidebar-foot")

    _group(page, "ai")
    page.click("#remove-key")
    assert _calls(page, "remove_key") == []
    page.click("#remove-key-yes")
    _wait_call(page, "remove_key")
    page.wait_for_function("() => document.getElementById('remove-key').hidden")

    assert page.inner_text("#key-place") == "No key saved"
    assert "No key saved" in page.inner_text(".sidebar-foot")


def test_with_no_key_there_is_nothing_to_remove(page: Page, fake: Any) -> None:
    settings = {**SETTINGS, "private_mode_default": False}
    _open(page, fake, get_settings={"settings": settings, "has_key": False})

    assert page.is_hidden("#remove-key")
    page.wait_for_function(
        "() => document.querySelector('.sidebar-foot').innerText.includes('No key saved')"
    )
    assert "Private mode: Off" in page.inner_text(".sidebar-foot")


def test_delete_everything_asks_and_the_last_words_stay(page: Page, fake: Any) -> None:
    _open(page, fake, delete_everything={"deleted": True})
    _group(page, "storage")
    page.click("#delete-everything")
    assert _calls(page, "delete_everything") == []

    page.click("#everything-yes")
    page.wait_for_function("() => document.getElementById('everything-end').open")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")

    # A browser may close a dialog at the second Esc without asking; the page opens it again.
    page.wait_for_function("() => document.getElementById('everything-end').open")
    assert page.inner_text("#everything-end-title") == "Everything deleted"
    assert page.url.split("#")[0] == SETTINGS_PAGE


def test_the_question_stays_while_everything_is_deleted(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.evaluate(
        """() => {
          const api = window.pywebview.api;
          const original = api.call;
          api.call = (name, params) => {
            if (name !== "delete_everything") return original(name, params);
            return new Promise(resolve => { window.__release = resolve; });
          };
        }"""
    )
    _group(page, "storage")
    page.click("#delete-everything")
    page.click("#everything-yes")
    page.wait_for_function("() => window.__release !== undefined")

    # The deletion can't be stopped any more, so nothing may look as if it was.
    assert page.is_disabled("#everything-cancel")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    page.wait_for_timeout(100)
    assert page.evaluate("() => document.getElementById('everything-dialog').open")

    refusal = {"code": "secret_store_unavailable", "context": {"reason": "locked"}}
    page.evaluate("(error) => window.__release({ ok: false, error })", refusal)
    page.wait_for_function("() => document.getElementById('everything-error').innerText !== ''")
    page.click("#everything-cancel")
    assert not page.evaluate("() => document.getElementById('everything-dialog').open")


def test_delete_everything_says_why_it_cannot_start(page: Page, fake: Any) -> None:
    error = {"code": "secret_store_unavailable", "context": {"reason": "locked"}}
    _open(page, fake, delete_everything={"error": error})
    _group(page, "storage")
    page.click("#delete-everything")
    page.click("#everything-yes")
    page.wait_for_function("() => document.getElementById('everything-error').innerText !== ''")

    assert "Unlock it" in page.inner_text("#everything-error")
    assert page.is_enabled("#everything-yes")


def test_delete_everything_says_what_is_left(page: Page, fake: Any) -> None:
    error = {"code": "delete_failed", "context": {"part": "keys"}}
    _open(page, fake, delete_everything={"error": error})
    _group(page, "storage")
    page.click("#delete-everything")
    page.click("#everything-yes")
    page.wait_for_function("() => document.getElementById('everything-end').open")

    assert page.inner_text("#everything-end-title") == "Not everything was deleted"
    assert "still holds a key" in page.inner_text("#everything-end-text")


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
def test_a_key_save_that_cannot_reach_the_service_shows_its_words(
    page: Page, fake: Any, code: str, words: str
) -> None:
    _open(page, fake, set_key={"error": {"code": code, "context": {}}})
    _group(page, "ai")
    page.click("#change-key")
    page.fill("#key-input", "sk-or-secret-123")
    page.click("#key-save")
    page.wait_for_function("() => document.getElementById('key-error').textContent !== ''")

    assert page.inner_text("#key-error") == words
    assert page.evaluate("() => document.getElementById('key-dialog').open")


def test_a_rejected_key_shows_the_wrong_key_words(page: Page, fake: Any) -> None:
    _open(page, fake, set_key={"error": {"code": "key_rejected", "context": {}}})
    _group(page, "ai")
    page.click("#change-key")
    page.fill("#key-input", "sk-or-secret-123")
    page.click("#key-save")
    page.wait_for_function("() => document.getElementById('key-error').textContent !== ''")

    assert page.inner_text("#key-error") == (
        "OpenRouter didn't accept this key. Check you copied all of it, starting with sk-or-."
    )


def test_an_unexpected_code_on_settings_opens_the_error_page(page: Page, fake: Any) -> None:
    _open(page, fake, set_key={"error": {"code": "weird", "context": {}}})
    _group(page, "ai")
    page.click("#change-key")
    page.fill("#key-input", "sk-or-secret-123")
    page.click("#key-save")

    page.wait_for_url("**/error.html?code=weird")


def test_notes_switch_says_what_is_sent(page: Page, fake: Any) -> None:
    _open(page, fake)

    words = page.locator("label[for='send-notes'] ~ p").inner_text()

    assert words == (
        "Gives better explanations. Known names are replaced. A note with another name or address "
        "in it isn't sent, but the check can miss things."
    )


def _group(page: Page, name: str) -> None:
    page.click('.set-nav a[href="#' + name + '"]')


def _open_at(page: Page, fake: Any, hash_part: str) -> None:
    fake(page, {"get_settings": {"settings": SETTINGS}, "app_info": {"app_version": "1.0.0"}}, [])
    page.goto(SETTINGS_PAGE + hash_part)
    page.wait_for_selector("#notify-done", state="attached")


def test_one_group_at_a_time_from_a_list(page: Page, fake: Any) -> None:
    _open(page, fake)

    names = page.eval_on_selector_all(".set-nav a", "els => els.map(e => e.textContent.trim())")
    assert names == ["General", "AI and key", "Privacy", "Storage and data", "About"]
    assert page.locator("#general").is_visible()
    assert page.locator("#storage").is_hidden()


def test_a_list_link_opens_its_group_only(page: Page, fake: Any) -> None:
    _open(page, fake)
    _group(page, "storage")
    page.wait_for_selector("#storage", state="visible")

    assert page.locator("#storage").is_visible()
    assert page.locator("#general").is_hidden()
    assert page.locator('.set-nav a[href="#storage"]').get_attribute("aria-current") == "page"


def test_colours_and_text_size_are_buttons_not_dropdowns(page: Page, fake: Any) -> None:
    _open(page, fake)

    assert page.locator("select#theme").count() == 0
    assert page.locator("select#text-size").count() == 0
    labels = "els => els.map(e => e.textContent.trim())"
    assert page.eval_on_selector_all("[data-theme-set]", labels) == [
        "Match system",
        "Light",
        "Dark",
    ]
    assert page.eval_on_selector_all("[data-text-set]", labels) == [
        "100%",
        "125%",
        "150%",
        "200%",
    ]


@pytest.mark.parametrize(
    ("hash_part", "group"),
    [("#ai-key", "ai"), ("#advanced", "ai"), ("#storage", "storage"), ("#privacy", "privacy")],
)
def test_old_links_open_the_group_that_holds_them(
    page: Page, fake: Any, hash_part: str, group: str
) -> None:
    _open_at(page, fake, hash_part)
    page.wait_for_selector("#" + group, state="visible")

    assert page.locator("#" + group).is_visible()
    for other in ("general", "ai", "privacy", "storage", "about"):
        if other != group:
            assert page.locator("#" + other).is_hidden()


def test_the_restart_note_shows_in_whatever_group_is_open(page: Page, fake: Any) -> None:
    _open(page, fake, set_settings=_answer(applies_at_restart=["send_why_notes"]))
    _group(page, "privacy")
    page.click("#send-notes")
    _wait_call(page, "set_settings")

    assert page.locator('[data-state="restart"]').is_visible()
    assert page.locator("#restart-text").text_content() == (
        "This applies after a restart: Send “why this matters” notes to the AI."
    )
