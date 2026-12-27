"""The settings journey on the real engine and the real page (S12D-M4-T7, J5).

Every switch and choice is changed once. For each one, the engine's store holds the new value,
the page shows it after a reload, and a new engine on the same folder shows it too. A save that
fails (the settings folder refuses the write) shows the old value again.

The expected words come from docs/ux-copy.md (4.9, the restart note in its table, line 550).
Every AI answer is scripted by step (there are none here), so the run is the same at normal
speed and with each answer held for a moment.

Input:   a Playwright page, a temporary folder, and the hold in milliseconds.
Output:  the asserts of the journey; a failed assert names the step.
Effects: starts the real engine in a child process, with no network and no key.
"""

import shutil
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from clause_tracer_shell.lifecycle import _settings_path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from journey_checks import SIZES, check_step  # noqa: E402
from real_api import install_scripted  # noqa: E402

PAGES = HERE.parent / "pages"
JOURNEY_MS = 60_000
# Each switch and choice: the element, the setting key, and the value to set.
TOGGLES = [
    ("#notify-done", "notify_when_done"),
    ("#private-default", "private_mode_default"),
    ("#send-notes", "send_why_notes"),
]
CHOICES = [("theme", "theme", "dark"), ("text", "text_size", "125")]


def _store(client: Any) -> dict[str, Any]:
    return dict(client.call("get_settings", {})["settings"])


def _wait_store(client: Any, key: str, value: Any) -> None:
    for _ in range(300):
        if _store(client).get(key) == value:
            return
        time.sleep(0.05)
    raise AssertionError(f"the store does not hold {key} = {value!r}")


def _open_settings(page: Page, pages: Path) -> None:
    page.goto((pages / "settings.html").as_uri())
    page.wait_for_selector("[data-theme-set]")


def _shown(page: Page) -> dict[str, Any]:
    return dict(
        page.evaluate(
            """() => {
              const pressed = name => document.querySelector('[' + name + '][aria-pressed=true]')
                .getAttribute(name);
              return {
                notify: document.getElementById('notify-done').checked,
                privateDefault: document.getElementById('private-default').checked,
                sendNotes: document.getElementById('send-notes').checked,
                theme: pressed('data-theme-set'),
                textSize: pressed('data-text-set'),
              };
            }"""
        )
    )


def _set(page: Page, selector: str, value: Any) -> None:
    if isinstance(value, bool):
        page.locator(selector).set_checked(value)
    else:
        attribute = "data-theme-set" if selector == "theme" else "data-text-set"
        page.click(f'[{attribute}="{value}"]')


def _wait_shown(page: Page, expected: dict[str, Any]) -> dict[str, Any]:
    """The page reads the settings when the engine answers, so wait until it shows them."""
    shown: dict[str, Any] = {}
    for _ in range(600):
        shown = _shown(page)
        if shown == expected:
            break
        page.wait_for_timeout(100)
    return shown


def _expected_shown(store: dict[str, Any]) -> dict[str, Any]:
    return {
        "notify": bool(store["notify_when_done"]),
        "privateDefault": bool(store["private_mode_default"]),
        "sendNotes": bool(store["send_why_notes"]),
        "theme": store["theme"],
        "textSize": str(store["text_size"]),
    }


def _home_check(page: Page, errors: list[str], step: str, folder: Path) -> None:
    check_step(page, errors, step, "", folder, sizes=SIZES[:1])


@pytest.mark.parametrize("hold_ms", [0, 250], ids=["normal", "held"])
def test_each_switch_is_saved_shown_and_kept(page: Page, tmp_path: Path, hold_ms: int) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    folder = tmp_path / "engine"
    client = install_scripted(page, folder, contract, tmp_path / "report.pdf", {}, hold_ms=hold_ms)
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console",
        lambda message: errors.append(message.text) if message.type == "error" else None,
    )
    page.set_default_timeout(JOURNEY_MS)
    try:
        _open_settings(page, pages)
        before = _expected_shown(_store(client))
        assert _wait_shown(page, before) == before, (
            "the settings page does not show the stored values"
        )
        _home_check(page, errors, "settings open", folder)

        for selector, key in TOGGLES:
            group = "privacy" if selector in ("#private-default", "#send-notes") else "general"
            page.click(f'.set-nav a[href="#{group}"]')
            value = not bool(_store(client)[key])
            page.locator(selector).set_checked(value)
            _wait_store(client, key, value)
            _home_check(page, errors, f"switch {key} on", folder)
        page.click('.set-nav a[href="#general"]')
        for selector, key, choice in CHOICES:
            _set(page, selector, choice)
            _wait_store(
                client, key, type(_store(client)[key])(choice) if key == "text_size" else choice
            )
            _home_check(page, errors, f"choice {key}", folder)
        expected = _expected_shown(_store(client))

        page.reload()
        page.wait_for_selector("[data-theme-set]")
        shown = _wait_shown(page, expected)
        assert shown == expected, "the page does not show the saved values after a reload"

        client.close()
        # A new page, because the bridge of the old engine is still on this one.
        browser = page.context.browser
        assert browser is not None
        page2 = browser.new_context().new_page()
        client = install_scripted(
            page2, folder, contract, tmp_path / "report.pdf", {}, hold_ms=hold_ms
        )
        _open_settings(page2, pages)
        shown = _wait_shown(page2, expected)
        assert shown == expected, "a new engine on the same folder shows other values"
        _home_check(page2, errors, "after a new engine", folder)
    finally:
        client.close()


@pytest.mark.parametrize("hold_ms", [0, 250], ids=["normal", "held"])
def test_a_failed_save_shows_the_old_value(page: Page, tmp_path: Path, hold_ms: int) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    folder = tmp_path / "engine"
    client = install_scripted(page, folder, contract, tmp_path / "report.pdf", {}, hold_ms=hold_ms)
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(JOURNEY_MS)
    settings = _settings_path(folder)
    try:
        _open_settings(page, pages)
        # The page reads the settings when the engine answers: wait for them before the old value.
        old = _expected_shown(_store(client))
        assert _wait_shown(page, old) == old, "the page does not show the stored values"
        # A folder stands where the engine writes the new file, so it cannot save the new value.
        # This works on Linux and on Windows.
        settings.with_name(settings.name + ".tmp").mkdir()
        page.click("#notify-done")
        page.wait_for_selector('[data-state="settings-cant"].on')
        assert _store(client)["notify_when_done"] == old["notify"], "the store changed"
        assert _shown(page)["notify"] == old["notify"], "a failed save left the new value on"
        _home_check(page, errors, "failed save shows the old value", folder)
    finally:
        client.close()


def test_the_restart_note_names_the_setting(page: Page, tmp_path: Path) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    client = install_scripted(page, tmp_path / "engine", contract, tmp_path / "r.pdf", {})
    page.set_default_timeout(JOURNEY_MS)
    try:
        _open_settings(page, pages)
        page.click('.set-nav a[href="#privacy"]')
        page.locator("#send-notes").set_checked(not bool(_store(client)["send_why_notes"]))
        page.wait_for_selector('[data-state~="restart"].on', timeout=JOURNEY_MS)
        shown = page.inner_text("#restart-text")
        assert "_" not in shown, f"the note shows a key: {shown!r}"
    finally:
        client.close()
