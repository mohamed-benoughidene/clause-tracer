"""Page tests for the playbook editor (S12B-M7-T3)."""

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
    "name": "My playbook",
    "side": "service provider",
    "positions": [
        {
            "type": "number",
            "id": "p1",
            "topic": "Days to pay",
            "unit": "days",
            "direction": "lower_is_better",
            "preferred_limit": "15",
            "acceptable_limit": "30",
            "missing_level": "unsure",
        },
        {
            "type": "yes_no",
            "id": "p2",
            "topic": "Late fee",
            "question": "Is there a late fee?",
            "yes_level": "preferred",
            "no_level": "acceptable",
            "missing_level": "acceptable",
        },
    ],
}


def _text(playbook: dict[str, Any] = PLAYBOOK) -> str:
    return json.dumps(playbook, indent=2) + "\n"


def _entry(number: int, name: str, starter: bool = False) -> dict[str, Any]:
    return {
        "id": f"{number:032x}",
        "name": name,
        "side": "service provider",
        "starter": starter,
        "customer_id": None,
        "positions": 2,
    }


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "playbooks.html").write_bytes(
        b'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>P</title></head>'
        b"<body></body></html>"
    )
    return root


def _table(**overrides: Any) -> dict[str, Any]:
    table: dict[str, Any] = {
        "list_playbooks": {"playbooks": [_entry(1, "My playbook"), _entry(9, "Starter", True)]},
        "list_customers": {"customers": []},
        "get_playbook": {"file": _text()},
        "check_playbook": {"problems": []},
        "save_playbook": _entry(1, "My playbook"),
    }
    table.update(overrides)
    return table


def _open(page: Page, fake: Any, table: dict[str, Any], pages_root: Path) -> None:
    fake(page, table, [])
    page.goto((pages_root / "playbook-editor.html").as_uri() + f"?id={1:032x}")
    page.wait_for_selector("#position-list [data-act='select-position']")


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call for call in calls if call["method"] == method]


def test_editor_loads_the_playbook(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)

    assert page.input_value("#pb-name") == "My playbook"
    assert page.input_value("#pb-side") == "service provider"
    assert page.locator("#position-list [data-act='select-position']").count() == 2


def test_edit_calls_check_playbook(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.fill("#pb-name", "A new name")

    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'check_playbook')"
    )
    sent = _calls(page, "check_playbook")[-1]["params"]["file"]
    assert json.loads(sent)["name"] == "A new name"


def test_problem_marks_the_field(page: Page, fake: Any, pages_root: Path) -> None:
    table = _table(
        check_playbook={"problems": [{"position_id": "p1", "code": "limits_not_stricter"}]}
    )
    _open(page, fake, table, pages_root)
    page.click("#position-list [data-id='p1']")
    page.fill("#n-accept", "10")
    page.wait_for_function("() => document.querySelector('#n-accept').hasAttribute('data-problem')")

    assert page.locator("#n-accept").get_attribute("data-problem") == "limits_not_stricter"


def test_format_refusal_stays_on_the_form(page: Page, fake: Any, pages_root: Path) -> None:
    table = _table(
        check_playbook={
            "error": {"code": "playbook_format", "context": {"reason": "hidden_characters"}}
        }
    )
    _open(page, fake, table, pages_root)
    page.fill("#pb-name", "A new name")
    page.wait_for_function(
        "() => document.getElementById('format-error-text')"
        ".textContent.includes('hidden characters')"
    )

    assert page.url.startswith((pages_root / "playbook-editor.html").as_uri())
    assert not page.locator("#save").is_enabled()


def test_why_note_field_is_hidden(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.click("#position-list [data-id='p1']")

    assert page.locator("#pos-why").is_hidden()


def test_save_disabled_with_problems(page: Page, fake: Any, pages_root: Path) -> None:
    table = _table(check_playbook={"problems": [{"position_id": "p1", "code": "limit_negative"}]})
    _open(page, fake, table, pages_root)
    page.fill("#pb-name", "A new name")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'check_playbook')"
    )

    assert not page.locator("#save").is_enabled()


def test_save_calls_save_playbook(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.fill("#pb-name", "A new name")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'check_playbook')"
    )
    page.click("#save")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'save_playbook')"
    )

    sent = _calls(page, "save_playbook")[0]["params"]
    assert sent["playbook_id"] == f"{1:032x}"
    assert json.loads(sent["file"])["name"] == "A new name"


def test_leave_asks_when_changed(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.fill("#pb-name", "A new name")
    page.click("#back-link")

    assert page.evaluate("() => document.getElementById('leave-dialog').open")


def test_leave_does_not_ask_when_unchanged(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.click("#back-link")
    page.wait_for_url("**/playbooks.html")


def test_add_position_adds_a_row(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.click("#add-position")

    assert page.locator("#position-list [data-act='select-position']").count() == 3


def test_delete_position_asks(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.click("#position-list [data-id='p1'] [data-act='delete-position']")

    assert page.evaluate("() => document.getElementById('delete-position').open")
    assert page.locator("#position-list [data-act='select-position']").count() == 2

    page.click('#delete-position [data-act="confirm-delete-position"]')
    assert page.locator("#position-list [data-act='select-position']").count() == 1


def test_starter_copy_state_copied(page: Page, fake: Any, pages_root: Path) -> None:
    table = _table(
        list_playbooks={"playbooks": [_entry(1, "Starter", False), _entry(9, "Starter", True)]},
        get_playbook={"file": _text(dict(PLAYBOOK, name="Starter"))},
    )
    _open(page, fake, table, pages_root)

    assert page.evaluate(
        """() => document.querySelector('[data-state="copied"]').classList.contains("on")"""
    )


def test_hostile_playbook_text_stays_text(page: Page, fake: Any, pages_root: Path) -> None:
    hostile = dict(PLAYBOOK, name=HOSTILE)
    hostile["positions"] = [dict(PLAYBOOK["positions"][0], topic=HOSTILE)]
    _open(page, fake, _table(get_playbook={"file": _text(hostile)}), pages_root)

    assert page.evaluate("() => window.hit") is None
    assert page.input_value("#pb-name") == HOSTILE
    first = page.locator("#position-list [data-act='select-position']").first
    assert first.locator("[data-bind='topic']").text_content() == HOSTILE
