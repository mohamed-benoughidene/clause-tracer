"""Page tests for Home (S12B-M3-T4)."""

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
HOME = (PAGES_DIR / "home.html").as_uri()
FIXTURES = Path(__file__).resolve().parent / "fixtures"
AUTO_DELETE = "2026-12-16T09:00:00+00:00"
RUNNING_STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Running</title></head>'
    "<body></body></html>"
)


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "running.html").write_bytes(RUNNING_STUB.encode("utf-8"))
    return root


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


def _open(
    page: Page,
    fake: Any,
    reviews: list[dict[str, Any]],
    events: Any = None,
    url: str = HOME,
) -> None:
    fake(page, {"list_reviews": {"reviews": reviews}}, events or [])
    page.goto(url)
    page.wait_for_function(
        """() => document.querySelectorAll("tbody tr").length > 0
            || document.querySelector('[data-state="empty"]').classList.contains("on")"""
    )


@pytest.fixture
def athens(page: Page) -> Page:
    """A page on a computer whose time is 2 hours ahead of UTC in winter."""
    browser = page.context.browser
    assert browser is not None
    return browser.new_page(no_viewport=True, timezone_id="Europe/Athens")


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


def _menu(page: Page, group: str, action: str) -> None:
    page.click(f'tr[data-group="{group}"] [data-menu="row-menu"]')
    page.click(f'#row-menu [data-act="{action}"]')


def test_delete_asks_first_and_then_calls_the_engine(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "draft", "Atlas retainer")])
    _menu(page, "draft", "delete")

    assert page.inner_text("#delete-title") == "Delete “Atlas retainer”?"
    assert not page.locator("#delete-running").is_visible()
    assert _calls(page, "delete_review") == []

    page.click('[data-act="confirm-delete"]')
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'delete_review')"
    )
    assert _calls(page, "delete_review")[0]["params"] == {"review_id": f"{1:032x}"}


def test_delete_says_that_a_running_review_stops(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "running")])
    _menu(page, "running", "delete")

    assert page.locator("#delete-running").is_visible()
    page.click('#delete-review button[value="cancel"]')
    assert _calls(page, "delete_review") == []


def test_delete_now_asks_first_too(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "done", auto_delete_at="2020-01-01T09:00:00+00:00")])
    page.click('[data-act="delete-now"]')

    assert page.locator("#delete-review").is_visible()
    assert _calls(page, "delete_review") == []


def test_rename_sends_the_name_and_opens_no_tab(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "done", "Atlas retainer")])
    _menu(page, "done", "rename")
    assert page.input_value("#rename-input") == "Atlas retainer"

    page.fill("#rename-input", "  ")
    assert page.locator("#rename-save").is_disabled()
    page.fill("#rename-input", "Osprey retainer")
    page.keyboard.press("Enter")
    page.wait_for_selector("#toast:visible")

    params = {"review_id": f"{1:032x}", "name": "Osprey retainer"}
    assert _calls(page, "rename_review")[0]["params"] == params
    assert _calls(page, "open_tab") == []


@pytest.mark.parametrize(
    ("act", "dialog"), [("rename", "rename-review"), ("delete", "delete-review")]
)
def test_the_focus_returns_to_the_menu_button(page: Page, fake: Any, act: str, dialog: str) -> None:
    """The menu item is gone when its dialog closes, so the button of the menu gets the focus."""
    _open(page, fake, [_entry(3, "done")])
    _menu(page, "done", act)
    page.wait_for_selector(f"#{dialog}[open]")
    page.keyboard.press("Escape")
    page.wait_for_function("() => document.querySelector('dialog[open]') === null")

    page.wait_for_function("() => document.activeElement.dataset.menu === 'row-menu'", timeout=3000)


def test_the_menu_opens_the_review_itself(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "done")])
    page.click('[data-menu="row-menu"]')

    assert page.get_attribute("#row-open", "href") == f"review.html?review={1:032x}"


def test_resume_goes_to_running_with_the_saved_position(
    page: Page, fake: Any, pages_root: Path
) -> None:
    events = [{"seq": 1, "event": "auto_deleted"}, {"seq": 7, "event": "auto_deleted"}]
    _open(page, fake, [_entry(1, "interrupted")], events, (pages_root / "home.html").as_uri())
    page.click('tr[data-group="interrupted"] [data-act="resume"]')

    page.wait_for_url("**/running.html?review=00000000000000000000000000000001&after=7")


def test_home_starts_events_at_the_current_position(page: Page, fake: Any) -> None:
    events = [{"seq": 7, "event": "auto_deleted"}]
    _open(page, fake, [_entry(1, "draft")], events)
    page.wait_for_function("() => window.__fake.nextEvents.length > 0")

    assert page.evaluate("() => window.__fake.nextEvents[0]") == 7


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


@pytest.mark.parametrize("status", ["draft", "interrupted", "failed", "done", "ready_to_check"])
def test_a_row_that_is_due_soon_can_be_kept_in_every_group(
    page: Page, fake: Any, status: str
) -> None:
    page.clock.set_fixed_time("2026-12-14T09:00:00+00:00")
    kept = _entry(1, status, auto_delete_at="2027-03-14T09:00:00+00:00")
    fake(page, {"list_reviews": {"reviews": [_entry(1, status)]}, "keep_review": {"days": 90}}, [])
    page.goto(HOME)
    row = page.locator("tbody tr")
    row.locator("span:visible", has_text="Deletes in 2 days").last.wait_for()
    assert row.get_by_role("button", name="Delete now").is_visible()

    page.evaluate(
        """reviews => {
            const api = window.pywebview.api;
            const base = api.call;
            const answer = {ok: true, result: {reviews: reviews}};
            api.call = (method, params) =>
                method === "list_reviews" ? Promise.resolve(answer) : base(method, params);
        }""",
        [kept],
    )
    row.get_by_role("button", name="Keep it").click()

    row.locator("span:visible", has_text="In 90 days").last.wait_for()
    assert page.locator(".toast").inner_text() == "Kept for another 90 days"
    assert _calls(page, "keep_review")[0]["params"] == {"review_id": f"{1:032x}"}
    assert row.get_by_role("button", name="Keep it").count() == 0


# ux-copy 4.2, "Date cells".
@pytest.mark.parametrize(
    ("last_change", "shown"),
    [
        ("2026-12-16T22:29:40+00:00", "Edited just now"),
        ("2026-12-16T22:31:00+00:00", "Edited just now"),
        ("2026-12-16T22:28:00+00:00", "Edited 2 min ago"),
        ("2026-12-16T21:45:00+00:00", "Edited 45 min ago"),
        ("2026-12-16T21:20:00+00:00", "Yesterday, 23:20"),
        ("2026-12-15T22:05:00+00:00", "Yesterday, 00:05"),
        ("2026-12-15T21:59:00+00:00", "15 Dec 2026"),
        ("2026-11-03T09:00:00+00:00", "3 Nov 2026"),
    ],
)
def test_dates_are_in_words_and_in_the_time_of_the_computer(
    athens: Page, fake: Any, last_change: str, shown: str
) -> None:
    athens.clock.set_fixed_time("2026-12-16T22:30:00+00:00")
    _open(athens, fake, [{**_entry(1, "done"), "last_change": last_change}])

    assert athens.locator("tbody td").nth(1).inner_text() == shown


@pytest.mark.parametrize(
    ("last_change", "shown"),
    [
        ("2026-12-16T11:30:00+00:00", "Edited 1 hour ago"),
        ("2026-12-16T09:10:00+00:00", "Edited 3 hours ago"),
    ],
)
def test_a_change_of_today_is_given_in_hours(
    athens: Page, fake: Any, last_change: str, shown: str
) -> None:
    athens.clock.set_fixed_time("2026-12-16T12:45:00+00:00")
    _open(athens, fake, [{**_entry(1, "done"), "last_change": last_change}])

    assert athens.get_by_role("columnheader", name="Date").count() == 1
    assert athens.locator("tbody td").nth(1).inner_text() == shown


def test_a_row_that_is_not_due_soon_has_no_keep_it(page: Page, fake: Any) -> None:
    page.clock.set_fixed_time("2026-11-17T09:00:00+00:00")
    _open(page, fake, [_entry(1, "done"), _entry(2, "draft")])

    assert page.get_by_role("button", name="Keep it").count() == 0
    assert page.get_by_role("button", name="Delete now").count() == 0


@pytest.mark.parametrize(
    ("deleted", "words"),
    [
        (
            {"count": 2, "days": 30},
            "2 reviews were deleted because they hadn't changed in 30 days.",
        ),
        # The one singular form that the owner approved (ux-copy 4.14, "Deleted notice").
        ({"count": 1, "days": 7}, "1 review was deleted."),
    ],
)
def test_home_says_what_auto_delete_removed(
    page: Page, fake: Any, deleted: dict[str, int], words: str
) -> None:
    """Also with an empty list: then every review is gone, and the user must know why."""
    fake(page, {"list_reviews": {"reviews": []}, "get_auto_deleted": deleted}, [])
    page.goto(HOME)
    notice = page.locator("#auto-delete")
    notice.wait_for()

    assert notice.locator("span").first.inner_text() == words
    link = notice.get_by_role("link", name="Change in Settings")
    assert link.get_attribute("href") == "settings.html#storage"

    notice.get_by_role("button", name="Dismiss").click()
    notice.wait_for(state="hidden")
    assert len(_calls(page, "dismiss_auto_deleted")) == 1


def test_home_has_no_notice_when_nothing_was_deleted(page: Page, fake: Any) -> None:
    answers = {"get_auto_deleted": {"count": 0, "days": None}}
    fake(page, {"list_reviews": {"reviews": [_entry(1, "draft")]}, **answers}, [])
    page.goto(HOME)
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'get_auto_deleted')"
    )

    assert not page.locator("#auto-delete").is_visible()


def test_the_heading_gives_the_days_of_the_setting(page: Page, fake: Any) -> None:
    settings = json.loads((FIXTURES / "get_settings.json").read_text(encoding="utf-8"))
    settings["settings"]["auto_delete_days"] = 90
    fake(page, {"list_reviews": {"reviews": []}, "get_settings": settings}, [])
    page.goto(HOME)

    page.get_by_text("Each one deletes itself after 90 days without changes.").wait_for()


def test_auto_deleted_event_reloads_the_list(page: Page, fake: Any) -> None:
    events = [{"seq": 1, "event": "auto_deleted"}]
    fake(page, {"list_reviews": {"reviews": [_entry(1, "draft")]}}, events)
    page.goto(HOME + "?after=0")

    page.wait_for_function(
        "() => window.__fake.calls.filter(call => call.method === 'list_reviews').length >= 2"
    )


def test_a_review_that_stops_shows_interrupted_on_home_without_a_reload(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """Cancel leaves the review running for a moment; the event that ends it refreshes Home."""
    review_id = f"{1:032x}"
    events = [{"seq": 1, "event": "review_interrupted", "review_id": review_id}]
    fake(page, {"list_reviews": {"reviews": [_entry(1, "running")]}}, events)
    # The first read of the list has the review running; every later one has it stopped.
    stopped = json.dumps({"ok": True, "result": {"reviews": [_entry(1, "interrupted")]}})
    page.add_init_script(
        """(() => {
            const api = window.pywebview.api;
            const base = api.call;
            let reads = 0;
            api.call = (method, params) => {
                if (method !== "list_reviews") return base(method, params);
                reads += 1;
                return reads === 1 ? base(method, params) : Promise.resolve(STOPPED);
            };
        })();""".replace("STOPPED", stopped)
    )
    page.goto(HOME + "?after=0")

    page.wait_for_selector('tr[data-group="interrupted"]')
    assert page.locator('tr[data-group="running"]').count() == 0


SEARCH = 'input[aria-label="Search reviews"]'


def test_search_shows_only_the_reviews_named_so(page: Page, fake: Any) -> None:
    _open(
        page, fake, [_entry(1, "draft", "Atlas retainer"), _entry(2, "draft", "Brightline build")]
    )
    page.fill(SEARCH, "ATL")

    page.wait_for_function("() => document.querySelectorAll('tr[data-group]').length === 1")
    assert page.locator("tr[data-group] td.name").text_content() == "Atlas retainer"


def test_search_stays_applied_when_the_list_is_read_again(page: Page, fake: Any) -> None:
    _open(
        page, fake, [_entry(1, "draft", "Atlas retainer"), _entry(2, "draft", "Brightline build")]
    )
    page.fill(SEARCH, "atl")
    page.wait_for_function("() => document.querySelectorAll('tr[data-group]').length === 1")

    page.evaluate("() => window.dispatchEvent(new Event('online'))")
    page.wait_for_function(
        "() => window.__fake.calls.filter(call => call.method === 'list_reviews').length >= 2"
    )
    page.wait_for_timeout(100)
    assert page.locator("tr[data-group]").count() == 1


def test_a_search_with_no_hit_does_not_show_no_reviews_yet(page: Page, fake: Any) -> None:
    _open(page, fake, [_entry(1, "draft", "Atlas retainer")])
    page.fill(SEARCH, "zzz")

    page.wait_for_function("() => document.querySelectorAll('tr[data-group]').length === 0")
    assert page.locator("table.reviews").is_visible()
    assert not page.evaluate(
        """() => document.querySelector('[data-state="empty"]').classList.contains("on")"""
    )
