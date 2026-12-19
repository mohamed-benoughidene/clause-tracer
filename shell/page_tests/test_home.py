"""Page tests for Home (S12B-M3-T4)."""

from pathlib import Path
from typing import Any

from playwright.sync_api import Page

HOME = (Path(__file__).resolve().parent.parent / "pages" / "home.html").as_uri()
AUTO_DELETE = "2026-12-16T09:00:00+00:00"


def _entry(
    number: int,
    status: str,
    name: str = "Contract",
    auto_delete_at: str = AUTO_DELETE,
) -> dict[str, Any]:
    return {
        "review_id": f"{number:032x}",
        "name": name,
        "status": status,
        "playbook_id": "starter-freelancer-v1",
        "privacy_mode": "on",
        "created_at": "2026-11-16T09:00:00+00:00",
        "last_change": "2026-11-16T09:00:00+00:00",
        "auto_delete_at": auto_delete_at,
    }


def _open(page: Page, fake: Any, reviews: list[dict[str, Any]], events: Any = None) -> None:
    fake(page, {"list_reviews": {"reviews": reviews}}, events or [])
    page.goto(HOME)
    page.wait_for_function(
        """() => document.querySelectorAll("tbody tr").length > 0
            || document.querySelector('[data-state="empty"]').classList.contains("on")"""
    )


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call for call in calls if call["method"] == method]


def test_empty_state(page: Page, fake: Any) -> None:
    _open(page, fake, [])

    assert page.evaluate(
        """() => document.querySelector('[data-state="empty"]').classList.contains("on")"""
    )
    assert page.evaluate("() => document.querySelector('table.reviews').hidden")


def test_each_status_in_its_group(page: Page, fake: Any) -> None:
    statuses = ["draft", "running", "interrupted", "failed", "done", "ready_to_check"]
    _open(page, fake, [_entry(index, status) for index, status in enumerate(statuses, 1)])

    for group in ("draft", "running", "interrupted", "failed", "done", "ready"):
        assert page.locator(f'tr[data-group="{group}"]').count() == 1


def test_delete_calls_the_engine(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "draft")])
    page.click('tr[data-group="draft"] [data-act="delete"]')
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'delete_review')"
    )

    calls = _calls(page, "delete_review")
    assert calls[0]["params"] == {"review_id": f"{1:032x}"}


def test_delete_running_asks_first(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "running")])
    page.click('tr[data-group="running"] [data-act="delete"]')

    assert page.evaluate("() => document.getElementById('delete-running').open")
    assert _calls(page, "delete_review") == []


def test_offline_state(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "draft")])
    page.context.set_offline(True)
    page.evaluate("() => window.dispatchEvent(new Event('offline'))")

    assert page.evaluate(
        """() => document.querySelector('[data-state="offline"]').classList.contains("on")"""
    )


def test_auto_delete_notice_within_three_days(page: Page, fake: Any) -> None:
    page.clock.set_fixed_time("2026-12-14T09:00:00+00:00")
    _open(page, fake, [_entry(1, "done")])

    assert page.locator('tr[data-group="done"] [data-show="delete_soon"]').first.is_visible()


def test_auto_deleted_event_reloads_the_list(page: Page, fake: Any) -> None:
    events = [{"seq": 1, "event": "auto_deleted"}]
    fake(page, {"list_reviews": {"reviews": [_entry(1, "draft")]}}, events)
    page.add_init_script("window.name = JSON.stringify({ 'ct-seq': 0 });")
    page.goto(HOME)

    page.wait_for_function(
        "() => window.__fake.calls.filter(call => call.method === 'list_reviews').length >= 2"
    )
