"""Page tests for Customers (S12B-M7-T4)."""

from pathlib import Path
from typing import Any

from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
CUSTOMERS = (PAGES_DIR / "customers.html").as_uri()
HOSTILE = "<img src=x onerror=window.hit=1>"


def _entry(number: int, name: str, playbooks: int) -> dict[str, Any]:
    return {"id": f"{number:032x}", "name": name, "playbooks": playbooks}


def _open(page: Page, fake: Any, customers: list[dict[str, Any]], **overrides: Any) -> None:
    table: dict[str, Any] = {"list_customers": {"customers": customers}}
    table.update(overrides)
    fake(page, table, [])
    page.goto(CUSTOMERS)


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call for call in calls if call["method"] == method]


def test_list_and_counts(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "Atlas Media", 2), _entry(2, "Osprey", 0)])

    rows = page.locator("#customer-list tr[data-id]")
    assert rows.count() == 2
    assert rows.first.locator(".customer-count").text_content() == "2 playbooks"
    assert rows.nth(1).locator(".customer-count").text_content() == "0 playbooks"


def test_empty_state(page: Page, fake: Any) -> None:
    _open(page, fake, [])

    assert page.evaluate(
        """() => document.querySelector('[data-state="empty"]').classList.contains("on")"""
    )
    assert page.locator("#customer-list").is_hidden()


def test_add_calls_save_customer(page: Page, fake: Any) -> None:
    _open(page, fake, [], save_customer=_entry(3, "Acme", 0))
    page.click('[data-act="add-customer"]:visible')
    page.fill("#customer-name", "Acme")
    page.click("#customer-save")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'save_customer')"
    )

    assert _calls(page, "save_customer")[0]["params"] == {"name": "Acme"}


def test_rename_sends_the_id(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "Atlas Media", 2)], save_customer=_entry(1, "Atlas 2", 2))
    page.click(f'tr[data-id="{1:032x}"] [data-act="rename"]')
    page.fill("#customer-name", "Atlas 2")
    page.click("#customer-save")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'save_customer')"
    )

    assert _calls(page, "save_customer")[0]["params"] == {
        "customer_id": f"{1:032x}",
        "name": "Atlas 2",
    }


def test_delete_asks_and_shows_unlinked(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "Atlas Media", 2)], delete_customer={"unlinked": 2})
    page.click(f'tr[data-id="{1:032x}"] [data-act="delete"]')

    assert page.evaluate("() => document.getElementById('delete-customer').open")
    assert _calls(page, "delete_customer") == []

    page.click('#delete-customer [data-act="confirm-delete-customer"]')
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'delete_customer')"
    )

    assert _calls(page, "delete_customer")[0]["params"] == {"customer_id": f"{1:032x}"}
    assert "2" in (page.locator("#delete-count").text_content() or "")


def test_name_over_the_limit_shows_words(page: Page, fake: Any) -> None:
    refusal = {"error": {"code": "bad_params", "context": {"field": "name"}}}
    _open(page, fake, [], save_customer=refusal)

    assert page.get_attribute("#customer-name", "maxlength") == "100"

    page.click('[data-act="add-customer"]:visible')
    page.evaluate("() => { document.getElementById('customer-name').value = 'a'.repeat(101); }")
    page.click("#customer-save")
    page.wait_for_function("() => document.getElementById('customer-error').textContent.length > 0")
    assert page.evaluate("() => document.getElementById('customer-dialog').open")

    page.evaluate("() => { document.getElementById('customer-name').value = ''; }")
    page.click("#customer-save")
    page.evaluate("() => { document.getElementById('customer-name').value = 'A\\u0001B'; }")
    page.click("#customer-save")
    assert len(_calls(page, "save_customer")) == 1


def test_hostile_name_stays_text(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, HOSTILE, 0)])

    row = page.locator(f'tr[data-id="{1:032x}"]')
    assert row.locator(".customer-name").text_content() == HOSTILE
    assert row.locator("img").count() == 0
    assert page.evaluate("() => window.hit") is None


def test_editor_links_a_customer(page: Page, fake: Any) -> None:
    file_text = (
        '{"format": "clause-tracer-playbook", "version": 1, "name": "Mine",'
        ' "side": "service provider", "positions": []}'
    )
    table: dict[str, Any] = {
        "list_playbooks": {
            "playbooks": [
                {
                    "id": f"{1:032x}",
                    "name": "Mine",
                    "side": "service provider",
                    "starter": False,
                    "customer_id": None,
                    "positions": 0,
                }
            ]
        },
        "list_customers": {"customers": [_entry(2, "Atlas Media", 0)]},
        "get_playbook": {"file": file_text},
        "check_playbook": {"problems": []},
        "link_playbook": _entry(2, "Atlas Media", 1),
    }
    fake(page, table, [])
    page.goto((PAGES_DIR / "playbook-editor.html").as_uri() + f"?id={1:032x}")
    page.wait_for_selector(f'#pb-customer option[value="{2:032x}"]', state="attached")
    page.select_option("#pb-customer", f"{2:032x}")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'link_playbook')"
    )

    assert _calls(page, "link_playbook")[0]["params"] == {
        "playbook_id": f"{1:032x}",
        "customer_id": f"{2:032x}",
    }


def test_delete_one_playbook_uses_the_singular(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "Atlas Media", 1)], delete_customer={"unlinked": 1})
    page.click(f'tr[data-id="{1:032x}"] [data-act="delete"]')

    body = page.locator("#delete-customer-body").text_content()
    assert body == "Its 1 playbook stays, unlinked from this customer. This can't be undone."

    page.click('#delete-customer [data-act="confirm-delete-customer"]')
    page.wait_for_function("() => document.getElementById('delete-count').textContent !== ''")
    assert page.locator("#delete-count").text_content() == (
        "1 playbook stays, unlinked from this customer."
    )
