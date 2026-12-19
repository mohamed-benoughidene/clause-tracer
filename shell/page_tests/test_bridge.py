"""Page tests for the bridge script (S12B-M2-T3)."""

from pathlib import Path
from typing import Any

from playwright.sync_api import Page

BLANK = (Path(__file__).resolve().parent / "blank.html").as_uri()
PROGRESS = [{"seq": 1, "event": "progress"}, {"seq": 2, "event": "progress"}]


def _open(page: Page, fake: Any, table: Any, events: list[dict[str, Any]]) -> None:
    fake(page, table, events)
    page.goto(BLANK)


def test_ready_waits_for_the_api(page: Page, fake: Any) -> None:
    _open(page, fake, None, [])
    page.evaluate(
        """() => {
            window.resolved = false;
            CT_BRIDGE.ready().then(() => { window.resolved = true; });
        }"""
    )

    assert page.evaluate("() => window.resolved") is False

    page.evaluate(
        """() => {
            window.pywebview = { api: {} };
            window.dispatchEvent(new Event("pywebviewready"));
        }"""
    )
    page.wait_for_function("() => window.resolved === true")


def test_call_resolves_with_result(page: Page, fake: Any) -> None:
    _open(page, fake, {"get_settings": {"theme": "dark"}}, [])

    assert page.evaluate("() => CT_BRIDGE.call('get_settings')") == {"theme": "dark"}


def test_call_rejects_with_code(page: Page, fake: Any) -> None:
    error = {"code": "review_running", "context": {"review_id": "r1"}}
    _open(page, fake, {"get_settings": {"error": error}}, [])

    result = page.evaluate(
        """async () => {
            try { await CT_BRIDGE.call("get_settings"); return null; }
            catch (error) { return { code: error.code, context: error.context }; }
        }"""
    )

    assert result == {"code": "review_running", "context": {"review_id": "r1"}}


def test_events_reach_the_handler(page: Page, fake: Any) -> None:
    _open(page, fake, {}, PROGRESS)
    page.evaluate(
        """() => {
            window.seen = [];
            CT_BRIDGE.onEvent("progress", event => window.seen.push(event.seq));
            void CT_BRIDGE.startEvents(0);
        }"""
    )

    page.wait_for_function("() => window.seen.length === 2")
    assert page.evaluate("() => window.seen") == [1, 2]


def test_loop_starts_at_the_given_position(page: Page, fake: Any) -> None:
    events = [{"seq": 5, "event": "progress"}, {"seq": 6, "event": "progress"}]
    _open(page, fake, {}, events)
    page.evaluate(
        """() => {
            CT_BRIDGE.onEvent("progress", () => {});
            void CT_BRIDGE.startEvents(5);
        }"""
    )

    page.wait_for_function("() => window.__fake.nextEvents.length === 2")
    assert page.evaluate("() => window.__fake.nextEvents") == [5, 6]


def test_page_change_loses_no_event(page: Page, fake: Any) -> None:
    events = [
        {"seq": 1, "event": "progress"},
        {"seq": 2, "event": "progress"},
        {"seq": 3, "event": "progress"},
    ]
    _open(page, fake, {}, events)
    page.evaluate(
        """() => {
            window.name = JSON.stringify({ "ct-theme": "dark" });
            window.seenA = [];
            CT_BRIDGE.onEvent("progress", event => window.seenA.push(event.seq));
            void CT_BRIDGE.startEvents(0);
        }"""
    )
    page.wait_for_function("() => window.seenA.length === 3")

    saved = page.evaluate("() => JSON.parse(window.name)")
    assert saved["ct-seq"] == 0
    assert saved["ct-theme"] == "dark"

    # Page B starts from the saved position and sees the same events again.
    page.evaluate(
        """() => {
            window.seenB = [];
            CT_BRIDGE.onEvent("progress", event => window.seenB.push(event.seq));
            void CT_BRIDGE.startEvents();
        }"""
    )
    page.wait_for_function("() => window.seenB.length === 3")
    assert page.evaluate("() => window.seenB") == [1, 2, 3]


def test_engine_gone_goes_to_the_error_page(page: Page, fake: Any) -> None:
    _open(page, fake, {}, [{"seq": 1, "event": "engine_gone"}])
    page.evaluate("() => void CT_BRIDGE.startEvents(0)")

    page.wait_for_url(lambda url: url.endswith("error.html?code=engine_gone"))


def test_no_tight_retry(page: Page, fake: Any) -> None:
    _open(page, fake, {"next_events": "reject"}, [])
    page.evaluate("() => void CT_BRIDGE.startEvents(0)")

    page.wait_for_timeout(1500)

    assert page.evaluate("() => window.__fake.nextEvents.length") <= 2
