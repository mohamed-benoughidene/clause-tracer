"""Page tests for playbook import and export (S12B-M7-T2)."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
HOSTILE = "<img src=x onerror=window.hit=1>"
PLAYBOOK: dict[str, Any] = {
    "format": "clause-tracer-playbook",
    "version": 1,
    "name": "Design retainer",
    "side": "service provider",
    "positions": [
        {
            "type": "yes_no",
            "id": "p1",
            "topic": "Late payment fee exists",
            "question": "Is there a late payment fee?",
            "yes_level": "preferred",
            "no_level": "acceptable",
            "missing_level": "acceptable",
        }
    ],
}


def _entry(name: str = "Design retainer", number: int = 1) -> dict[str, Any]:
    return {
        "id": f"{number:032x}",
        "name": name,
        "side": "service provider",
        "starter": False,
        "customer_id": None,
        "positions": 1,
    }


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    return root


def _open(page: Page, fake: Any, table: dict[str, Any], url: str) -> None:
    fake(page, table, [])
    page.goto(url)


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call for call in calls if call["method"] == method]


def test_import_calls_the_engine_with_the_path(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": []}, "import_playbook": _entry()},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    sent: list[tuple[str, Any]] = []
    page.expose_function("record_call", lambda method, params=None: sent.append((method, params)))
    page.evaluate(
        """() => {
            const bridge = window.CT_BRIDGE;
            const original = bridge.call;
            bridge.call = async (method, params) => {
                await window.record_call(method, params);
                return original(method, params);
            };
        }"""
    )
    page.click('.page-head [data-act="import"]')
    page.wait_for_url(lambda url: "import-preview.html" in url)

    assert [params for method, params in sent if method == "import_playbook"] == [
        {"path": "/tmp/picked.txt"}
    ]


def test_import_ok_state(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": []}, "import_playbook": _entry()},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    page.click('.page-head [data-act="import"]')
    page.wait_for_url(lambda url: "import-preview.html?id=" + f"{1:032x}" in url)

    assert page.url.endswith("import-preview.html?id=" + f"{1:032x}")


def test_imported_state_shows_on_the_list(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [_entry()]}, "list_customers": {"customers": []}},
        (PAGES_DIR / "playbooks.html").as_uri() + f"?imported={1:032x}",
    )
    page.wait_for_function(
        """() => document.querySelector('[data-state="imported"]').classList.contains("on")"""
    )

    text = page.locator('[data-state="imported"]').text_content() or ""
    assert "Imported Design retainer" in text


def test_keep_it_leads_to_the_list_with_the_imported_state(page: Page, fake: Any) -> None:
    table = {"get_playbook": {"file": json.dumps(PLAYBOOK)}}
    _open(page, fake, table, (PAGES_DIR / "import-preview.html").as_uri() + f"?id={1:032x}")
    page.wait_for_selector("tbody tr")

    assert page.get_attribute("#import-button", "href") == (
        "playbooks.html?imported=" + f"{1:032x}"
    )


def test_starter_edit_opens_the_preview(page: Page, fake: Any) -> None:
    starter = dict(_entry("Freelancer starter", 9), starter=True)
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [starter]}, "list_customers": {"customers": []}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    page.wait_for_selector(f'article[data-id="{9:032x}"]')

    edit = page.locator(f'article[data-id="{9:032x}"] a.btn-sm')
    assert edit.get_attribute("href") == "starter-preview.html"


def test_create_blank_is_offered_with_no_playbook(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": []}, "list_customers": {"customers": []}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )

    assert page.locator("a", has_text="Create blank").count() == 1


def test_playbook_format_error_state(page: Page, fake: Any) -> None:
    table = {
        "list_playbooks": {"playbooks": []},
        "import_playbook": {
            "error": {"code": "playbook_format", "context": {"reason": "too_large"}}
        },
    }
    _open(page, fake, table, (PAGES_DIR / "playbooks.html").as_uri())
    page.click('.page-head [data-act="import"]')
    page.wait_for_function(
        """() => document.querySelector('[data-state="import-failed"]').classList.contains("on")"""
    )

    text = page.locator('[data-state="import-failed"] [data-bind="import_text"]').text_content()
    assert text == (
        "That file isn't a Clause Tracer playbook, so it can't be used. "
        "It is larger than 256 KB, the limit for a playbook file."
    )


def test_cancelled_dialog_imports_nothing(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": []}, "import_playbook": _entry()},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    page.evaluate("() => { window.pywebview.api.pick_file = () => null; }")
    page.click('.page-head [data-act="import"]')
    page.wait_for_timeout(200)

    assert _calls(page, "import_playbook") == []


def test_export_asks_for_a_path(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {
            "list_playbooks": {"playbooks": [_entry('My/Play"book')]},
            "export_playbook": {"path": "/tmp/x.ctplaybook"},
        },
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    page.click('.playbook-grid [data-act="export"]')
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'export_playbook')"
    )

    assert _calls(page, "export_playbook")[0]["params"] == {
        "playbook_id": f"{1:032x}",
        "path": "/tmp/My-Play-book.ctplaybook",
    }


def test_hostile_imported_field_stays_text(page: Page, fake: Any, pages_root: Path) -> None:
    hostile_file: dict[str, Any] = dict(
        PLAYBOOK,
        name=HOSTILE,
        side=HOSTILE,
        positions=[dict(PLAYBOOK["positions"][0], topic=HOSTILE)],
    )
    table = {"get_playbook": {"file": json.dumps(hostile_file)}}
    _open(page, fake, table, (pages_root / "import-preview.html").as_uri() + f"?id={1:032x}")

    page.wait_for_selector("tbody tr")
    assert page.evaluate("() => window.hit") is None
    assert page.locator("#import-name").text_content() == "Import \u201c" + HOSTILE + "\u201d?"
    assert page.locator(".position-topic").first.text_content() == HOSTILE
    assert page.locator("main img").count() == 0
