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
            window.seenA = [];
            CT_BRIDGE.onEvent("progress", event => window.seenA.push(event.seq));
            void CT_BRIDGE.startEvents(0);
        }"""
    )
    page.wait_for_function("() => window.seenA.length === 3")

    # Page B opens with ?after=0 and sees the same events again: nothing is taken away.
    page.goto(BLANK + "?after=0")
    page.evaluate(
        """() => {
            window.seenB = [];
            CT_BRIDGE.onEvent("progress", event => window.seenB.push(event.seq));
            void CT_BRIDGE.startEvents(CT_BRIDGE.afterFromUrl());
        }"""
    )
    page.wait_for_function("() => window.seenB.length === 3")
    assert page.evaluate("() => window.seenB") == [1, 2, 3]


def test_after_from_url(page: Page, fake: Any) -> None:
    _open(page, fake, {}, [])

    def read(query: str) -> Any:
        page.goto(BLANK + query)
        return page.evaluate("() => CT_BRIDGE.afterFromUrl()")

    assert read("?after=12") == 12
    assert read("?after=0") == 0
    for query in ("?after=-1", "?after=x", "?after=3000000000", ""):
        assert read(query) is None


def test_apply_settings_sets_theme_and_size(page: Page, fake: Any) -> None:
    settings = {"theme": "dark", "text_size": 150}
    _open(page, fake, {"get_settings": {"settings": settings}}, [])
    page.evaluate(
        """async () => {
            window.CT = { applyTheme: mode => { document.documentElement.dataset.theme = mode; } };
            await CT_BRIDGE.applySettings();
        }"""
    )

    assert page.evaluate("() => document.documentElement.dataset.theme") == "dark"
    assert page.evaluate("() => document.documentElement.dataset.text") == "150"


def test_apply_settings_survives_a_rejection(page: Page, fake: Any) -> None:
    error = {"code": "engine_gone", "context": {}}
    _open(page, fake, {"get_settings": {"error": error}}, [])
    text = page.evaluate(
        """async () => {
            document.documentElement.dataset.text = "100";
            await CT_BRIDGE.applySettings();
            return document.documentElement.dataset.text;
        }"""
    )

    assert text == "100"


def test_window_name_is_not_used(page: Page, fake: Any) -> None:
    table = {"get_settings": {"settings": {"theme": "dark", "text_size": 100}}, "get_review": {}}
    _open(page, fake, table, [])
    page.evaluate(
        """async () => {
            window.CT = { applyTheme: () => {} };
            const args = {
                call: ["get_review", {}],
                onEvent: ["progress", () => {}],
                startEvents: [0],
                saveFile: ["picked.txt"],
                openLink: ["https://example.test"],
            };
            for (const [name, method] of Object.entries(CT_BRIDGE)) {
                const answer = method(...(args[name] || []));
                if (name === "startEvents") continue;
                await answer;
            }
        }"""
    )

    assert page.evaluate("() => window.name") == ""


def test_engine_gone_goes_to_the_error_page(page: Page, fake: Any) -> None:
    _open(page, fake, {}, [{"seq": 1, "event": "engine_gone"}])
    page.evaluate("() => void CT_BRIDGE.startEvents(0)")

    page.wait_for_url(lambda url: url.endswith("error.html?code=engine_gone"))


def test_no_tight_retry(page: Page, fake: Any) -> None:
    _open(page, fake, {"next_events": "reject"}, [])
    page.evaluate("() => void CT_BRIDGE.startEvents(0)")

    page.wait_for_timeout(1500)

    assert page.evaluate("() => window.__fake.nextEvents.length") <= 2
