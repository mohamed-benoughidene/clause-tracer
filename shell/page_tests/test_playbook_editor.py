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


def test_a_why_note_is_sent_as_one_line(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.click("#position-list [data-id='p1']")
    page.fill("#pos-why", "Rent is due\non the 1st. ")
    page.wait_for_timeout(200)
    assert _last_sent_positions(page)[0]["why_note"] == "Rent is due on the 1st."

    page.fill("#pos-why", "")
    page.wait_for_timeout(200)
    assert "why_note" not in _last_sent_positions(page)[0]


def test_another_type_keeps_the_topic_and_the_note(page: Page, fake: Any, pages_root: Path) -> None:
    first = dict(PLAYBOOK["positions"][0], why_note="Rent is due.")
    playbook = dict(PLAYBOOK, positions=[first])
    _open(page, fake, _table(get_playbook={"file": _text(playbook)}), pages_root)
    page.click("#position-list [data-id='p1']")

    page.select_option("#pos-type", "yes_no")
    page.select_option("#yn-no", "walk_away")
    page.wait_for_timeout(200)

    assert _last_sent_positions(page) == [
        {
            "type": "yes_no",
            "id": "p1",
            "topic": "Days to pay",
            "question": "Days to pay",
            "yes_level": "preferred",
            "no_level": "walk_away",
            "missing_level": "walk_away",
            "why_note": "Rent is due.",
        }
    ]


def _open_blank(page: Page, fake: Any, table: dict[str, Any], pages_root: Path) -> None:
    fake(page, table, [])
    page.goto((pages_root / "playbook-editor.html").as_uri() + "?state=blank")
    page.wait_for_selector("#position-list [data-act='select-position']")


def test_a_blank_playbook_asks_nothing_and_checks_nothing(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_blank(page, fake, _table(), pages_root)

    assert page.inner_text("#editor-title") == "New playbook"
    assert page.locator('[data-state="blank"]').is_visible()
    assert "Untitled position" in page.inner_text("#position-list")
    assert page.locator("#save").is_disabled()
    assert page.inner_text("#problems") == ""
    assert _calls(page, "check_playbook") == []

    page.click("#back-link")
    page.wait_for_url("**/playbooks.html")


def test_a_blank_playbook_says_what_is_missing(page: Page, fake: Any, pages_root: Path) -> None:
    _open_blank(page, fake, _table(), pages_root)
    page.fill("#pb-name", "Design retainer")

    assert page.inner_text("#problems").split("\n") == [
        "Enter a side.",
        "Position 1: Give the position a topic.",
        "Position 1: Enter a number of 0 or more.",
    ]
    page.click("#back-link")
    assert page.inner_text("#leave-text") == "If you leave now, you'll lose this new playbook."


def test_the_first_save_makes_the_playbook_and_links_the_customer(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = _table(list_customers={"customers": [{"id": "c1", "name": "Atlas Media"}]})
    _open_blank(page, fake, table, pages_root)
    page.select_option("#pb-customer", "c1")
    page.fill("#pb-name", "Design retainer")
    page.fill("#pb-side", "service provider")
    page.fill("#pos-topic", "Days to pay")
    page.fill("#n-pref", "15")
    page.fill("#n-accept", "30")
    page.wait_for_selector("#save:enabled")
    assert _calls(page, "link_playbook") == []
    page.click("#save")
    page.wait_for_url("**/playbook-editor.html?id=*")

    playbook_id = page.url.split("?id=")[1]
    assert len(playbook_id) == 32
    assert _calls(page, "save_playbook")[0]["params"]["playbook_id"] == playbook_id
    linked = _calls(page, "link_playbook")[0]["params"]
    assert linked == {"playbook_id": playbook_id, "customer_id": "c1"}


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


WORDS_POSITION: dict[str, Any] = {
    "type": "words",
    "id": "p3",
    "topic": "Governing law",
    "preferred": "England",
    "acceptable": "Scotland",
    "walk_away": "Nowhere",
    "missing_level": "unsure",
}
FIELDS = [
    "pos-topic",
    "pos-unit",
    "dir-label",
    "n-pref",
    "n-accept",
    "n-walk",
    "n-missing",
    "yn-yes",
    "yn-no",
]


def _visible_fields(page: Page) -> list[str]:
    return [field for field in FIELDS if page.locator(f"label:has(#{field})").is_visible()]


def _select(page: Page, position_id: str) -> None:
    page.click(f"#position-list [data-id='{position_id}']")


def _last_sent_positions(page: Page) -> list[dict[str, Any]]:
    sent = _calls(page, "check_playbook")[-1]["params"]["file"]
    positions: list[dict[str, Any]] = json.loads(sent)["positions"]
    return positions


def test_customer_select_shows_the_linked_customer(page: Page, fake: Any, pages_root: Path) -> None:
    entries = [_entry(1, "My playbook")]
    entries[0]["customer_id"] = "c1"
    table = _table(
        list_playbooks={"playbooks": entries},
        list_customers={"customers": [{"id": "c1", "name": "Atlas Media", "playbooks": 1}]},
    )
    _open(page, fake, table, pages_root)

    assert page.input_value("#pb-customer") == "c1"
    assert _calls(page, "link_playbook") == []


def test_number_position_shows_only_its_fields(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    _select(page, "p1")

    assert sorted(_visible_fields(page)) == sorted(
        ["pos-topic", "pos-unit", "dir-label", "n-pref", "n-accept", "n-missing"]
    )


def test_yes_no_position_shows_only_its_fields(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    _select(page, "p2")

    assert sorted(_visible_fields(page)) == sorted(["pos-topic", "yn-yes", "yn-no"])


def test_words_position_shows_only_its_fields(page: Page, fake: Any, pages_root: Path) -> None:
    playbook = dict(PLAYBOOK, positions=[WORDS_POSITION])
    _open(page, fake, _table(get_playbook={"file": _text(playbook)}), pages_root)
    _select(page, "p3")

    assert sorted(_visible_fields(page)) == sorted(
        ["pos-topic", "n-pref", "n-accept", "n-walk", "n-missing"]
    )


def test_hidden_field_cannot_add_a_key_to_another_type(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, _table(), pages_root)
    _select(page, "p2")
    page.evaluate(
        """() => {
            const field = document.getElementById('pos-unit');
            field.value = 'days';
            field.dispatchEvent(new Event('input'));
        }"""
    )
    page.wait_for_timeout(200)

    yes_no = next(p for p in _last_sent_positions(page) if p["id"] == "p2")
    assert "unit" not in yes_no


def test_hidden_yes_field_cannot_add_a_key_to_a_number_position(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, _table(), pages_root)
    _select(page, "p1")
    page.evaluate(
        """() => {
            const field = document.getElementById('yn-yes');
            field.value = 'preferred';
            field.dispatchEvent(new Event('input'));
        }"""
    )
    page.wait_for_timeout(200)

    number = next(p for p in _last_sent_positions(page) if p["id"] == "p1")
    assert "yes_level" not in number


def test_problem_line_shows_for_a_hidden_field(page: Page, fake: Any, pages_root: Path) -> None:
    problem = {"position_id": "p1", "code": "limits_not_stricter"}
    table = _table(check_playbook={"problems": [problem]})
    _open(page, fake, table, pages_root)
    _select(page, "p2")
    page.fill("#pb-name", "A new name")
    page.wait_for_function("() => document.getElementById('problems').textContent !== ''")

    assert page.inner_text("#problems") == (
        "Position 1: Acceptable has to be more than 15, the preferred limit."
    )
    assert page.locator("label:has(#n-accept)").is_hidden()


def test_export_is_disabled_while_changed(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    assert page.locator("#export-playbook").is_enabled()

    page.fill("#pb-name", "A new name")
    assert page.locator("#export-playbook").is_disabled()


def test_export_writes_the_saved_playbook(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, _table(), pages_root)
    page.fill("#pb-name", "Good name")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'check_playbook')"
    )
    page.click("#save")
    page.wait_for_function("() => document.getElementById('export-playbook').disabled === false")
    page.click("#export-playbook")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'export_playbook')"
    )

    assert _calls(page, "export_playbook")[0]["params"] == {
        "playbook_id": f"{1:032x}",
        "path": "/tmp/Good-name.ctplaybook",
    }


def test_export_over_an_existing_file_shows_the_notice(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = _table(
        export_playbook={"error": {"code": "report_exists", "context": {}}},
    )
    _open(page, fake, table, pages_root)
    page.click("#export-playbook")
    page.wait_for_function(
        """() => document.querySelector('[data-state="export-failed"]').classList.contains("on")"""
    )

    assert page.locator("#export-text").text_content() == (
        "My-playbook.ctplaybook already exists. "
        "Choose another name, or add `--force` to replace it."
    )
