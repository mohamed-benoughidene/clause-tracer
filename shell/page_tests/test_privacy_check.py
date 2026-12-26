"""Page tests for Privacy check (S12B-M4-T2)."""

import json
import shutil
from pathlib import Path
from typing import Any, cast

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE.parent / "pages"
FIXTURES = HERE / "fixtures"
REVIEW_ID = "00000000000000000000000000000001"
STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Next</title></head>'
    "<body></body></html>"
)
# Capture the ask handler that the page registers, before the page scripts run.
# Log every engine call, so the order is still readable after a navigation.
LOG_CALLS = """
(() => {
  const api = window.pywebview.api;
  const call = api.call;
  api.call = (method, params) => { console.log("CALL:" + method); return call(method, params); };
  api.event_position = () => { console.log("CALL:event_position"); return 7; };
})();
"""
CAPTURE_ASKS = """
(() => {
  window.__asks = {};
  let stored;
  Object.defineProperty(window, "CT_BRIDGE", {
    configurable: true,
    get: () => stored,
    set: (value) => {
      stored = value;
      const start = value.onEvent;
      value.onEvent = (name, fn) => { window.__asks[name] = fn; return start(name, fn); };
    },
  });
})();
"""


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "running.html").write_bytes(STUB.encode("utf-8"))
    return root


def _ready() -> dict[str, Any]:
    return cast(
        dict[str, Any],
        json.loads((FIXTURES / "get_review_ready.json").read_text(encoding="utf-8")),
    )


def _table(review: Any = None, **overrides: Any) -> dict[str, Any]:
    table: dict[str, Any] = {
        "get_review": _ready() if review is None else review,
        "update_draft": {"review_id": REVIEW_ID},
        "start_review": {"started": True},
    }
    table.update(overrides)
    return table


def _open(
    page: Page,
    fake: Any,
    table: dict[str, Any] | None = None,
    pages_root: Path | None = None,
) -> None:
    fake(page, table or _table(), [])
    page.add_init_script(CAPTURE_ASKS)
    base = (
        (pages_root / "privacy-check.html").as_uri()
        if pages_root
        else (PAGES_DIR / "privacy-check.html").as_uri()
    )
    page.goto(base + "?review=" + REVIEW_ID)
    page.wait_for_selector("#repl-list .repl")


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call for call in calls if call["method"] == method]


def _wait_call(page: Page, method: str, count: int = 1) -> None:
    page.wait_for_function(
        f"() => window.__fake.calls.filter(c => c.method === '{method}').length >= {count}"
    )


def _row(page: Page, place: int) -> str:
    return f"#repl-list li.repl:nth-child({place})"


def test_rows_are_listed_with_placeholders(page: Page, fake: Any) -> None:
    review = _ready()
    read = review["review"]["derived"]["read"]
    entity = review["review"]["derived"]["group"][0]
    _open(page, fake, _table(review))

    row = page.locator(_row(page, 1))
    assert row.locator(".ph").inner_text() == "Company 1"
    assert (
        row.locator(".val").inner_text()
        == read["text"][entity["spans"][0]["start"] : entity["spans"][0]["end"]]
    )


def test_untick_sends_keep_with_the_row(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click(_row(page, 3) + ' input[type="checkbox"]')
    _wait_call(page, "update_draft")

    sent = _calls(page, "update_draft")[0]["params"]
    assert sent["privacy_changes"] == [{"action": "keep", "rows": [3]}]
    _wait_call(page, "get_review", 2)


def test_a_kept_row_is_drawn_unticked_and_sends_restore_with_its_place(
    page: Page, fake: Any
) -> None:
    review = _ready()
    kept = [{"kind": "person", "texts": ["Ada"]}, {"kind": "company", "texts": ["Acme", "ACME"]}]
    review["review"]["draft"] = {"cut_boxes": [], "last_fix": None, "kept_rows": kept}
    _open(page, fake, _table(review))
    row = page.locator("#repl-list li.kept").nth(1)

    assert not row.locator("input").is_checked()
    assert row.locator(".val").inner_text() == "Acme, ACME"
    row.locator("input").click()
    _wait_call(page, "update_draft")

    sent = _calls(page, "update_draft")[0]["params"]
    assert sent["privacy_changes"] == [{"action": "restore", "rows": [2]}]


def test_a_refused_untick_ticks_the_row_again(page: Page, fake: Any) -> None:
    refusal = {"error": {"code": "keep_party", "context": {"row": 1}}}
    _open(page, fake, _table(update_draft=refusal))
    page.click(_row(page, 1) + ' input[type="checkbox"]')
    page.wait_for_selector("#refusals .notice")

    assert page.locator(_row(page, 1) + " input").is_checked()
    assert "comes from the party details" in page.inner_text("#refusals")


def test_merge_sends_two_rows(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click(_row(page, 1) + ' [data-act="merge"]')
    page.click(_row(page, 2) + ' [data-act="merge"]')
    _wait_call(page, "update_draft")

    sent = _calls(page, "update_draft")[0]["params"]
    assert sent["privacy_changes"] == [{"action": "merge", "rows": [1, 2]}]


def _variants_review() -> dict[str, Any]:
    review = _ready()
    derived = review["review"]["derived"]
    derived["read"]["text"] = "Alpha Beta"
    derived["group"] = [
        {
            "id": "person-1",
            "kind": "person",
            "number": 1,
            "spans": [{"start": 0, "end": 5}, {"start": 6, "end": 10}],
        }
    ]
    return review


def test_split_sends_the_variant_place(page: Page, fake: Any) -> None:
    _open(page, fake, _table(_variants_review()))
    page.select_option(_row(page, 1) + " select", "2")
    page.click(_row(page, 1) + ' [data-act="split"]')
    _wait_call(page, "update_draft")

    sent = _calls(page, "update_draft")[0]["params"]
    assert sent["privacy_changes"] == [{"action": "split", "rows": [1], "name": 2}]


def test_name_variants_state(page: Page, fake: Any) -> None:
    _open(page, fake, _table(_variants_review()))

    assert page.locator(_row(page, 1)).evaluate("el => el.classList.contains('name-variants')")

    _open(page, fake)
    assert not page.locator(_row(page, 1)).evaluate("el => el.classList.contains('name-variants')")


def _with_privacy_mode(mode: str) -> dict[str, Any]:
    review = _ready()
    review["review"]["row"]["privacy_mode"] = mode
    return review


def test_private_switch_on_is_one_click_and_sends_on(page: Page, fake: Any) -> None:
    _open(page, fake, _table(_with_privacy_mode("off")))
    page.click("#private-switch")
    _wait_call(page, "update_draft")

    sent = _calls(page, "update_draft")[0]["params"]
    assert sent == {"review_id": REVIEW_ID, "private_mode": "on"}
    assert not page.evaluate("() => document.getElementById('private-off').open")


def test_private_switch_off_asks_first_and_sends_off(page: Page, fake: Any) -> None:
    _open(page, fake, _table(_with_privacy_mode("on")))
    page.click("#private-switch")

    assert page.evaluate("() => document.getElementById('private-off').open")
    assert _calls(page, "update_draft") == []

    page.click('[data-act="private-ok"]')
    _wait_call(page, "update_draft")
    sent = _calls(page, "update_draft")[0]["params"]
    assert sent == {"review_id": REVIEW_ID, "private_mode": "off"}


def _record_answers(page: Page) -> None:
    page.evaluate(
        """() => {
            window.__answers = [];
            window.pywebview.api.answer_ask = (id, answer) => window.__answers.push([id, answer]);
        }"""
    )


def test_yes_no_ask_is_answered_yes_after_the_dialog(page: Page, fake: Any) -> None:
    _open(page, fake, _table(_with_privacy_mode("on")))
    _record_answers(page)
    page.click("#private-switch")
    page.click('[data-act="private-ok"]')
    page.evaluate("() => window.__asks.ask_yes_no({ask_id: 'a1', text: 'Turn private mode off?'})")

    assert page.evaluate("() => window.__answers") == [["a1", {"yes": True}]]


def test_yes_no_ask_without_the_dialog_is_answered_no(page: Page, fake: Any) -> None:
    _open(page, fake, _table(_with_privacy_mode("on")))
    _record_answers(page)
    page.evaluate("() => window.__asks.ask_yes_no({ask_id: 'a2', text: 'Turn private mode off?'})")

    assert page.evaluate("() => window.__answers") == [["a2", {"yes": False}]]


def test_start_reads_the_event_position_then_confirms_then_starts(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, _table(), pages_root)
    messages: list[str] = []
    page.on("console", lambda message: messages.append(message.text))
    page.evaluate(LOG_CALLS)
    page.click('[data-act="start"]')
    page.wait_for_url(f"**/running.html?review={REVIEW_ID}&after=7")

    order = [
        message[len("CALL:") :]
        for message in messages
        if message.startswith("CALL:")
        and message[len("CALL:") :] in ("event_position", "update_draft", "start_review")
    ]
    assert order == ["event_position", "update_draft", "start_review"]


def test_confirm_stale_rereads_the_list(page: Page, fake: Any) -> None:
    error = {"error": {"code": "confirm_stale", "context": {}}}
    _open(page, fake, _table(update_draft=error))
    page.click('[data-act="start"]')
    _wait_call(page, "get_review", 2)

    assert "The list changed while you were looking at it." in page.inner_text("#refusals")


def test_start_refused_with_no_key_shows_the_words(page: Page, fake: Any) -> None:
    refusal = {"error": {"code": "no_key", "context": {}}}
    _open(page, fake, _table(start_review=refusal))
    page.click('[data-act="start"]')
    _wait_call(page, "start_review")

    assert (
        "No OpenRouter key is saved yet. Add one in Settings, then try again. Nothing was sent."
        in page.inner_text("#refusals")
    )
    assert "privacy-check.html" in page.url


def test_start_with_another_code_opens_the_error_page(page: Page, fake: Any) -> None:
    refusal = {"error": {"code": "network_unavailable", "context": {}}}
    _open(page, fake, _table(start_review=refusal))
    page.click('[data-act="start"]')

    page.wait_for_url("**/error.html?code=network_unavailable")


def test_replace_waits_for_the_words_and_the_kind(page: Page, fake: Any) -> None:
    _open(page, fake)
    button = page.locator("#replace-text")
    assert button.is_disabled()
    page.fill("#hide-words", "the only bakery in town")
    assert button.is_disabled()
    page.select_option("#hide-kind", "company")

    button.click()
    _wait_call(page, "update_draft")

    change = {"action": "add", "kind": "company", "text": "the only bakery in town"}
    assert _calls(page, "update_draft")[0]["params"]["privacy_changes"] == [change]


def test_hostile_names_stay_text(page: Page, fake: Any) -> None:
    hostile = "<img src=x onerror=window.hit=1>"
    review = _ready()
    derived = review["review"]["derived"]
    derived["read"]["text"] = hostile
    derived["group"] = [
        {
            "id": "person-1",
            "kind": "person",
            "number": 1,
            "spans": [{"start": 0, "end": len(hostile)}],
        }
    ]
    _open(page, fake, _table(review))

    assert page.evaluate("() => window.hit") is None
    assert page.locator("#repl-list img").count() == 0
    assert page.locator(_row(page, 1) + " .val").inner_text() == hostile


def test_reload_clears_a_half_finished_merge(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click(_row(page, 2) + ' [data-act="merge"]')
    page.click(_row(page, 1) + ' [data-act="split"]')
    _wait_call(page, "update_draft")
    _wait_call(page, "get_review", 2)
    page.click(_row(page, 3) + ' [data-act="merge"]')
    page.wait_for_timeout(200)

    merges = [
        call
        for call in _calls(page, "update_draft")
        if call["params"]["privacy_changes"][0]["action"] == "merge"
    ]
    assert merges == []


def test_two_unticks_in_one_tick_save_one_change(page: Page, fake: Any) -> None:
    _open(page, fake)
    second_box_checked = page.evaluate(
        """() => {
            const boxes = [...document.querySelectorAll('#repl-list li.repl input')];
            boxes[0].click();
            boxes[1].click();
            return boxes[1].checked;
        }"""
    )
    _wait_call(page, "get_review", 2)

    sent = [call["params"]["privacy_changes"] for call in _calls(page, "update_draft")]
    assert sent == [[{"action": "keep", "rows": [1]}]]
    assert second_box_checked is True
    assert page.locator(_row(page, 2) + " input").is_checked()


def test_a_change_works_again_after_a_refusal(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.evaluate(
        """() => {
            const api = window.pywebview.api;
            const call = api.call;
            let refused = false;
            api.call = (method, params) => {
              if (method === "update_draft" && !refused) {
                refused = true;
                const error = { code: "keep_party", context: { row: 1 } };
                return Promise.resolve({ ok: false, error: error });
              }
              return call(method, params);
            };
        }"""
    )
    page.click(_row(page, 1) + ' input[type="checkbox"]')
    page.wait_for_selector("#refusals .notice")
    page.click(_row(page, 2) + ' input[type="checkbox"]')
    _wait_call(page, "update_draft")

    sent = _calls(page, "update_draft")[0]["params"]
    assert sent["privacy_changes"] == [{"action": "keep", "rows": [2]}]
