"""Page tests for the playbook list and the starter preview (S12B-M7-T1)."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
HOSTILE = "<img src=x onerror=window.hit=1>"
STARTER = "starter-freelancer-v1"
STARTER_FILE = {
    "format": "clause-tracer-playbook",
    "version": 1,
    "name": "Freelancer receiving a service agreement",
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
        },
        {
            "type": "number",
            "id": "p2",
            "topic": "Days until I'm paid",
            "unit": "days",
            "direction": "lower_is_better",
            "preferred_limit": "15",
            "acceptable_limit": "30",
            "missing_level": "unsure",
        },
    ],
}


def _entry(
    number: int,
    name: str,
    starter: bool = False,
    customer_id: str | None = None,
) -> dict[str, Any]:
    return {
        "id": f"{number:032x}",
        "name": name,
        "side": "service provider",
        "starter": starter,
        "customer_id": customer_id,
        "positions": 2,
    }


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    editor = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Editor</title></head>'
        "<body></body></html>"
    )
    (root / "playbook-editor.html").write_bytes(editor.encode("utf-8"))
    return root


def _open(page: Page, fake: Any, table: dict[str, Any], url: str) -> None:
    fake(page, table, [])
    page.goto(url)


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call for call in calls if call["method"] == method]


def _visible_cards(page: Page) -> list[str]:
    names: list[str] = page.evaluate(
        "() => [...document.querySelectorAll('.playbook-grid article')]"
        ".filter(card => !card.classList.contains('is-filtered'))"
        ".map(card => card.querySelector('h2').textContent)"
    )
    return names


def test_list_shows_each_playbook(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [_entry(1, "First"), _entry(2, "Second")]}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )

    assert page.locator(".playbook-grid article").count() == 2
    assert _visible_cards(page) == ["First", "Second"]


def test_search_filters(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [_entry(1, "First"), _entry(2, "Second")]}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    page.fill("#playbook-search", "sec")

    assert _visible_cards(page) == ["Second"]


def test_no_match_state(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [_entry(1, "First")]}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    page.fill("#playbook-search", "zzz")

    note = page.locator("#no-match")
    assert note.is_visible()
    assert note.text_content() == "No playbooks match \u201czzz\u201d."


def test_customer_filter(page: Page, fake: Any) -> None:
    table = {
        "list_playbooks": {
            "playbooks": [
                _entry(1, "Loose"),
                _entry(2, "Atlas one", customer_id=f"{9:032x}"),
            ]
        },
        "list_customers": {
            "customers": [{"id": f"{9:032x}", "name": "Atlas Media", "playbooks": 1}]
        },
    }
    _open(page, fake, table, (PAGES_DIR / "playbooks.html").as_uri())
    page.click("#customer-btn")
    page.click('#customer-menu [data-id="' + f"{9:032x}" + '"]')

    assert _visible_cards(page) == ["Atlas one"]
    assert page.locator("#customer-label").text_content() == "Customer: Atlas Media"


def test_starter_has_no_delete(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [_entry(1, "Starter", starter=True), _entry(2, "Mine")]}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )

    starter = page.locator(f'article[data-id="{1:032x}"]')
    assert starter.locator(".playbook-delete").count() == 0
    assert page.locator(f'article[data-id="{2:032x}"] .playbook-delete').count() == 1


def test_delete_asks_then_calls(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [_entry(2, "Mine")]}, "delete_playbook": {}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    page.click(f'article[data-id="{2:032x}"] .playbook-delete')

    assert page.evaluate("() => document.getElementById('delete-playbook').open")
    assert _calls(page, "delete_playbook") == []

    page.click('#delete-playbook [data-act="confirm-delete"]')
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'delete_playbook')"
    )

    assert _calls(page, "delete_playbook")[0]["params"] == {"playbook_id": f"{2:032x}"}


def test_copy_starter_saves_a_new_id_and_opens_the_editor(
    page: Page, fake: Any, pages_root: Path
) -> None:
    file_text = json.dumps(STARTER_FILE)
    table = {
        "list_playbooks": {"playbooks": [_entry(1, "Starter", starter=True)]},
        "get_playbook": {"file": file_text},
        "save_playbook": {"id": "new", "name": STARTER_FILE["name"]},
    }
    _open(page, fake, table, (pages_root / "starter-preview.html").as_uri())

    page.wait_for_selector("tbody tr")
    assert page.locator("tbody tr").count() == 2

    # Hold the save answer, so the test can read what the page sent before it leaves.
    page.evaluate(
        """() => {
          const original = window.pywebview.api.call;
          window.pywebview.api.call = (method, params) => {
            if (method !== "save_playbook") return original(method, params);
            window.__saved = params;
            return new Promise(resolve => {
              window.__release = () => resolve(original(method, params));
            });
          };
        }"""
    )
    page.click("#copy-starter")
    page.wait_for_function("() => window.__saved !== undefined")

    saved = page.evaluate("() => window.__saved")
    new_id = saved["playbook_id"]
    assert len(new_id) == 32 and all(character in "0123456789abcdef" for character in new_id)
    assert saved["file"] == file_text

    page.evaluate("() => window.__release()")
    page.wait_for_url("**/playbook-editor.html?id=" + new_id)


def test_hostile_names_stay_text(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [_entry(1, HOSTILE)]}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )

    assert page.evaluate("() => window.hit") is None
    assert page.locator(".playbook-grid h2").text_content() == HOSTILE
    assert page.locator(".playbook-grid article img").count() == 0


def test_copy_from_new_review_returns_with_the_copy(
    page: Page, fake: Any, pages_root: Path
) -> None:
    file_text = json.dumps(STARTER_FILE)
    review_id = f"{1:032x}"
    table = {
        "list_playbooks": {"playbooks": [_entry(1, "Starter", starter=True)]},
        "get_playbook": {"file": file_text},
        "save_playbook": {"hold": True, "answer": {"id": "new"}},
    }
    _open(
        page,
        fake,
        table,
        (pages_root / "starter-preview.html").as_uri() + "?from=new-review&review=" + review_id,
    )
    page.wait_for_selector("tbody tr")
    page.click("#copy-starter")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'save_playbook')"
    )

    new_id = _calls(page, "save_playbook")[0]["params"]["playbook_id"]
    page.evaluate("() => window.__release()")
    page.wait_for_url("**/new-review.html?review=" + review_id + "&playbook=" + new_id + "&kept=1")


def _review_of(number: int, playbook_id: str) -> dict[str, Any]:
    return {
        "review_id": f"{number:032x}",
        "name": "Review",
        "status": "draft",
        "playbook_id": playbook_id,
        "privacy_mode": "on",
        "created_at": "2026-11-02T09:00:00+00:00",
        "last_change": "2026-11-02T09:00:00+00:00",
        "auto_delete_at": "2026-12-02T09:00:00+00:00",
    }


def _card_text(page: Page, name: str) -> str:
    return page.locator(".playbook-grid article", has_text=name).inner_text()


def test_each_card_has_a_duplicate_button(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {"list_playbooks": {"playbooks": [_entry(1, "Starter", starter=True), _entry(2, "Mine")]}},
        (PAGES_DIR / "playbooks.html").as_uri(),
    )

    buttons = page.locator('.playbook-grid article button[data-act="duplicate"]')
    assert buttons.count() == 2
    assert (buttons.first.text_content() or "").strip() == "Duplicate"


def test_duplicate_saves_a_copy_with_its_name_and_customer(page: Page, fake: Any) -> None:
    customer = f"{9:032x}"
    file_text = json.dumps(STARTER_FILE)
    table = {
        "list_playbooks": {
            "playbooks": [
                _entry(1, "Starter", starter=True),
                _entry(2, "Mine", customer_id=customer),
            ]
        },
        "list_customers": {"customers": [{"id": customer, "name": "Acme", "playbooks": 1}]},
        "list_reviews": {"reviews": []},
        "get_playbook": {"file": file_text},
        "save_playbook": {"hold": True, "answer": {"id": "new"}},
        "link_playbook": {},
    }
    _open(page, fake, table, (PAGES_DIR / "playbooks.html").as_uri())
    page.wait_for_selector(".playbook-grid article")

    page.locator(".playbook-grid article", has_text="Mine").locator(
        '[data-act="duplicate"]'
    ).click()
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'save_playbook')"
    )

    saved = _calls(page, "save_playbook")[0]["params"]
    assert saved["file"] == file_text
    new_id = saved["playbook_id"]
    assert len(new_id) == 32 and new_id != f"{2:032x}"
    page.evaluate("() => window.__release()")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'link_playbook')"
    )

    link = _calls(page, "link_playbook")[0]["params"]
    assert link == {"playbook_id": new_id, "customer_id": customer}
    page.wait_for_selector("#toast:not([hidden])")
    assert page.locator("#toast").text_content() == "Copy made"


def test_card_shows_how_many_reviews_use_it(page: Page, fake: Any) -> None:
    two, one = f"{2:032x}", f"{4:032x}"
    table = {
        "list_playbooks": {
            "playbooks": [
                _entry(1, "Starter", starter=True),
                _entry(2, "Two uses"),
                _entry(3, "Unused"),
                _entry(4, "One use"),
            ]
        },
        "list_reviews": {
            "reviews": [_review_of(10, two), _review_of(11, two), _review_of(12, one)]
        },
    }
    _open(page, fake, table, (PAGES_DIR / "playbooks.html").as_uri())
    page.wait_for_selector(".playbook-grid article")

    assert "Used by 2 reviews" in _card_text(page, "Two uses")
    assert "Not used by any review" in _card_text(page, "Unused")
    assert "Not used by any review" in _card_text(page, "Starter")
    assert "Used by 1 review" in _card_text(page, "One use")
    assert "Used by 1 reviews" not in _card_text(page, "One use")
    assert "edited" not in _card_text(page, "Two uses")


def test_second_click_on_customer_closes_the_menu(page: Page, fake: Any) -> None:
    _open(
        page,
        fake,
        {
            "list_playbooks": {"playbooks": [_entry(1, "Mine")]},
            "list_customers": {"customers": []},
            "list_reviews": {"reviews": []},
        },
        (PAGES_DIR / "playbooks.html").as_uri(),
    )
    page.wait_for_selector(".playbook-grid article")

    page.click("#customer-btn")
    assert page.locator("#customer-menu").is_visible()
    page.click("#customer-btn")

    assert page.locator("#customer-menu").is_hidden()
    assert page.get_attribute("#customer-btn", "aria-expanded") == "false"


@pytest.mark.parametrize(
    ("count", "words"),
    [
        (0, "No reviews use this playbook. This can't be undone."),
        (
            1,
            "1 review uses this playbook. That review keeps its own copy and won't change. "
            "You can't re-run it. This can't be undone.",
        ),
        (
            4,
            "4 reviews use this playbook. Those reviews keep their own copy and won't change. "
            "You can't re-run them. This can't be undone.",
        ),
    ],
)
def test_delete_says_how_many_reviews_use_it(page: Page, fake: Any, count: int, words: str) -> None:
    """ux-copy 4.9, the three "Delete" rows."""
    mine = f"{2:032x}"
    other = f"{3:032x}"
    reviews = [_review_of(number, mine) for number in range(count)] + [_review_of(9, other)]
    table = {
        "list_playbooks": {"playbooks": [_entry(2, "Mine"), _entry(3, "Other")]},
        "list_reviews": {"reviews": reviews},
    }
    _open(page, fake, table, (PAGES_DIR / "playbooks.html").as_uri())
    page.click(f'article[data-id="{mine}"] .playbook-delete')

    assert page.inner_text("#delete-playbook .dialog-body p") == words
