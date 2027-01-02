"""Page tests for Review running (S12B-M4-T3)."""

import shutil
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE.parent / "pages"
REVIEW_ID = "00000000000000000000000000000001"
OTHER_ID = "00000000000000000000000000000002"
STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Next</title></head>'
    "<body></body></html>"
)


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "review.html").write_bytes(STUB.encode("utf-8"))
    (root / "home.html").write_bytes(STUB.encode("utf-8"))
    return root


def _event(seq: int, name: str, **fields: Any) -> dict[str, Any]:
    return {"seq": seq, "event": name, "review_id": REVIEW_ID, **fields}


def _open(
    page: Page,
    fake: Any,
    events: list[dict[str, Any]],
    pages_root: Path,
    after: str | None = "0",
    table: dict[str, Any] | None = None,
) -> None:
    fake(page, table or {}, events)
    url = (pages_root / "running.html").as_uri() + "?review=" + REVIEW_ID
    if after is not None:
        url += "&after=" + after
    page.goto(url)


def _state_on(page: Page, name: str) -> None:
    page.wait_for_selector(f'[data-state~="{name}"].on')


def _record(page: Page) -> list[dict[str, Any]]:
    """Every request the page makes, and it keeps them after the page moves on."""
    records: list[dict[str, Any]] = []
    # A name of its own: fake_api.js also calls window.__record with the method name only.
    page.expose_function(
        "__record_call",
        lambda method, params=None: records.append({"method": method, "params": params}),
    )
    page.evaluate(
        """() => {
            const api = window.pywebview.api;
            const start = api.call;
            api.call = (method, params) => {
                window.__record_call(method, params);
                return start(method, params);
            };
        }"""
    )
    return records


def test_steps_advance_the_pie(page: Page, fake: Any, pages_root: Path) -> None:
    events = [
        _event(1, "step_started", step="read", index=1, total=4),
        _event(2, "step_finished", step="read", index=1, total=4, from_store=False),
        _event(3, "step_started", step="match", index=2, total=4),
    ]
    _open(page, fake, events, pages_root)
    page.wait_for_selector('#live-pie[data-index="2"]')

    assert page.get_attribute("#live-pie", "data-total") == "4"
    assert page.locator("#stage-list li.running").inner_text() == "Matching clauses"


def test_events_before_the_page_opened_are_not_lost(
    page: Page, fake: Any, pages_root: Path
) -> None:
    events = [
        _event(1, "step_started", step="read", index=1, total=4),
        _event(2, "step_started", step="split", index=2, total=4),
        _event(3, "step_started", step="links", index=3, total=4),
    ]
    _open(page, fake, events, pages_root)
    page.wait_for_function("() => document.querySelectorAll('#live-log li').length === 3")

    assert page.locator("#live-log li").count() == 3


def test_events_of_other_reviews_are_ignored(page: Page, fake: Any, pages_root: Path) -> None:
    events = [
        {
            "seq": 1,
            "event": "step_started",
            "review_id": OTHER_ID,
            "step": "read",
            "index": 1,
            "total": 4,
        },
        _event(2, "step_started", step="read", index=1, total=4),
    ]
    _open(page, fake, events, pages_root)
    page.wait_for_selector("#live-log li")

    assert page.locator("#live-log li").count() == 1


def test_ready_goes_to_the_review(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, [_event(1, "review_ready")], pages_root)

    page.wait_for_url(f"**/review.html?review={REVIEW_ID}")


def test_cancel_asks_then_calls(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, [], pages_root)
    page.evaluate(
        """() => {
            const call = window.pywebview.api.call;
            window.pywebview.api.call = (method, params) => {
                const answer = call(method, params);
                return method === "cancel" ? new Promise(() => {}) : answer;
            };
        }"""
    )
    page.click('[data-act="cancel"]')

    assert page.evaluate("() => document.getElementById('cancel-review').open")
    assert not page.evaluate("() => window.__fake.calls.some(c => c.method === 'cancel')")

    page.click('[data-act="cancel-ok"]')
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'cancel')")
    sent = [
        call for call in page.evaluate("() => window.__fake.calls") if call["method"] == "cancel"
    ]
    assert sent[0]["params"] == {"review_id": REVIEW_ID}


@pytest.mark.parametrize(
    ("code", "state"),
    [
        ("invalid_api_key", "wrong-key"),
        ("no_credit", "no-credit"),
        ("network_unavailable", "no-internet"),
        ("service_failed", "service-failed"),
        ("no_private_model", "no-private-model"),
        ("rate_limited", "rate-limit-no-wait"),
    ],
)
def test_failure_code_to_state(
    page: Page, fake: Any, pages_root: Path, code: str, state: str
) -> None:
    _open(page, fake, [_event(1, "review_failed", code=code, step="judge", index=3)], pages_root)
    _state_on(page, state)


def test_unknown_failure_goes_to_error_page(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, [_event(1, "review_failed", code="weird", step="judge", index=3)], pages_root)

    page.wait_for_url("**/error.html?code=weird")


def test_no_money_text_on_the_page(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, [], pages_root)
    page.wait_for_selector("#stage-list li")

    text = page.inner_text("body")
    assert "$" not in text
    assert "cost" not in text.lower()


def test_cancel_goes_home(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, [], pages_root)
    page.click('[data-act="cancel"]')
    page.click('[data-act="cancel-ok"]')

    page.wait_for_url("**/home.html")


def test_finished_review_opens_the_review_page(page: Page, fake: Any, pages_root: Path) -> None:
    table = {"get_review": {"review": {"row": {"status": "done"}}}}
    _open(page, fake, [], pages_root, after=None, table=table)

    page.wait_for_url(f"**/review.html?review={REVIEW_ID}")


def test_failed_review_goes_home(page: Page, fake: Any, pages_root: Path) -> None:
    table = {"get_review": {"review": {"row": {"status": "failed"}}}}
    _open(page, fake, [], pages_root, after=None, table=table)

    page.wait_for_url("**/home.html")


def test_event_text_stays_text(page: Page, fake: Any, pages_root: Path) -> None:
    hostile_step = "<img src=x onerror=window.hit=1><script>window.hit=1</script>"
    events = [_event(1, "step_started", step=hostile_step, index=1, total=4)]
    _open(page, fake, events, pages_root)
    page.wait_for_selector('#live-pie[data-index="1"]')
    page.wait_for_timeout(200)

    assert page.evaluate("() => window.hit") is None
    assert page.evaluate("() => document.querySelectorAll('#live-sub *, #live-log *').length") == 3
    assert hostile_step in page.inner_text("#live-sub")


def test_running_page_opens_its_tab_on_every_load(page: Page, fake: Any, pages_root: Path) -> None:
    table = {"get_review": {"review": {"row": {"name": "contract.txt", "status": "running"}}}}
    _open(page, fake, [], pages_root, after="0", table=table)
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'open_tab')")

    opened = page.evaluate(
        "() => window.__fake.calls.filter(c => c.method === 'open_tab').map(c => c.params)"
    )

    assert opened == [{"review_id": REVIEW_ID, "title": "contract.txt", "page": "running.html"}]


def _private_table(privacy_mode: str) -> dict[str, Any]:
    return {
        "get_review": {"review": {"row": {"name": "contract.txt", "privacy_mode": privacy_mode}}},
        "set_private_mode": {"private_mode": "off"},
    }


def test_private_off_button_shows_only_when_private_mode_is_on(
    page: Page, fake: Any, pages_root: Path
) -> None:
    events = [_event(1, "review_interrupted", code="no_private_model", step="judge", index=3)]
    _open(page, fake, events, pages_root, table=_private_table("off"))
    _state_on(page, "no-private-model")

    assert page.is_hidden("#private-off-open")
    assert page.is_visible("#footer-private-off")
    assert page.is_hidden("#footer-private-on")


def test_turn_off_makes_one_request_and_no_resume(page: Page, fake: Any, pages_root: Path) -> None:
    events = [_event(1, "review_interrupted", code="no_private_model", step="judge", index=3)]
    _open(page, fake, events, pages_root, table=_private_table("on"))
    _state_on(page, "no-private-model")
    page.click("#private-off-open")
    page.click('[data-act="private-off-ok"]')
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'set_private_mode')")
    page.wait_for_timeout(200)

    methods = [call["method"] for call in page.evaluate("() => window.__fake.calls")]
    assert methods.count("set_private_mode") == 1
    assert "resume_review" not in methods
    assert "start_review" not in methods


def test_cancel_in_the_private_dialog_changes_nothing(
    page: Page, fake: Any, pages_root: Path
) -> None:
    events = [_event(1, "review_interrupted", code="no_private_model", step="judge", index=3)]
    _open(page, fake, events, pages_root, table=_private_table("on"))
    _state_on(page, "no-private-model")
    page.click("#private-off-open")
    page.click('#private-off button[value="cancel"]')
    page.wait_for_timeout(200)

    methods = [call["method"] for call in page.evaluate("() => window.__fake.calls")]
    assert "set_private_mode" not in methods
    assert not page.evaluate("() => document.getElementById('private-off').open")
    assert page.is_visible("#private-off-open")
    assert page.is_visible("#footer-private-on")


@pytest.mark.parametrize(
    ("code", "state"),
    [
        ("invalid_api_key", "wrong-key"),
        ("no_credit", "no-credit"),
        ("network_unavailable", "no-internet"),
        ("service_failed", "service-failed"),
        ("rate_limited", "rate-limit-no-wait"),
    ],
)
def test_turn_off_button_is_not_in_the_other_stopped_states(
    page: Page, fake: Any, pages_root: Path, code: str, state: str
) -> None:
    events = [_event(1, "review_interrupted", code=code, step="judge", index=3)]
    _open(page, fake, events, pages_root, table=_private_table("on"))
    _state_on(page, state)

    assert page.is_hidden("#private-off-open")


def test_a_cancelled_review_goes_home_and_never_to_the_error_page(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """The event of a cancel can arrive before the answer of the cancel call."""

    seen: list[str] = []
    page.on("framenavigated", lambda frame: seen.append(frame.url))
    events = [_event(1, "review_interrupted", code="review_cancelled", step="judge", index=3)]
    _open(page, fake, events, pages_root)
    page.wait_for_url("**/home.html")

    assert not any("error.html" in url for url in seen)


def test_no_privacy_line_until_the_mode_is_known(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, [], pages_root, table={})
    page.wait_for_selector("#stage-list li")
    page.wait_for_timeout(200)

    assert page.is_hidden("#footer-private-on")
    assert page.is_hidden("#footer-private-off")
    assert page.is_hidden("#private-off-open")


def test_turn_private_mode_off_calls_the_engine_and_keeps_resume(
    page: Page, fake: Any, pages_root: Path
) -> None:
    events = [_event(1, "review_interrupted", code="no_private_model", step="judge", index=3)]
    _open(page, fake, events, pages_root, table=_private_table("on"))
    _state_on(page, "no-private-model")
    page.click("#private-off-open")
    page.click('[data-act="private-off-ok"]')
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'set_private_mode')")

    sent = [
        call
        for call in page.evaluate("() => window.__fake.calls")
        if call["method"] == "set_private_mode"
    ]
    assert sent[0]["params"] == {"review_id": REVIEW_ID, "private_mode": "off"}
    assert page.is_hidden("#private-off-open")
    assert page.is_visible("#footer-private-off")
    assert page.is_visible('[data-state~="no-private-model"].on [data-resume]')


_STOPPED = [
    ("invalid_api_key", "wrong-key"),
    ("no_credit", "no-credit"),
    ("network_unavailable", "no-internet"),
    ("service_failed", "service-failed"),
    ("no_private_model", "no-private-model"),
    ("rate_limited", "rate-limit-no-wait"),
]


@pytest.mark.parametrize("code,state", _STOPPED)
def test_resume_sends_one_request_in_each_stopped_state(
    page: Page, fake: Any, pages_root: Path, code: str, state: str
) -> None:
    _open(page, fake, [_event(1, "review_failed", code=code, step="judge", index=3)], pages_root)
    _state_on(page, state)
    assert page.is_hidden("#resume-error")
    records = _record(page)
    assert records == []

    with page.expect_navigation():
        page.click(f'.stage[data-state~="{state}"] [data-resume]')

    assert [call["method"] for call in records] == ["resume_review"]
    assert records[0]["params"] == {"review_id": REVIEW_ID}


def test_a_double_click_on_resume_sends_one_request(
    page: Page, fake: Any, pages_root: Path
) -> None:
    events = [_event(1, "review_failed", code="no_credit", step="judge", index=3)]
    _open(page, fake, events, pages_root)
    _state_on(page, "no-credit")
    records = _record(page)

    with page.expect_navigation():
        page.dblclick('.stage[data-state~="no-credit"] [data-resume]')

    assert [call["method"] for call in records] == ["resume_review"]


def test_resume_with_no_key_shows_the_words_on_the_page(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"resume_review": {"error": {"code": "no_key", "context": {}}}}
    _open(
        page,
        fake,
        [_event(1, "review_failed", code="invalid_api_key", step="judge", index=3)],
        pages_root,
        table=table,
    )
    _state_on(page, "wrong-key")

    page.click('.stage[data-state~="wrong-key"] [data-resume]')
    page.wait_for_selector("#resume-error:not([hidden])")

    assert page.inner_text("#resume-error") == (
        "No OpenRouter key is saved yet. Add one in Settings, then try again. Nothing was sent."
    )
    assert "running.html" in page.url


def test_resume_with_another_code_opens_the_error_page(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"resume_review": {"error": {"code": "not_interrupted", "context": {}}}}
    _open(
        page,
        fake,
        [_event(1, "review_failed", code="invalid_api_key", step="judge", index=3)],
        pages_root,
        table=table,
    )
    _state_on(page, "wrong-key")

    page.click('.stage[data-state~="wrong-key"] [data-resume]')

    page.wait_for_url("**/error.html?code=not_interrupted")


# S12D-M4-T7, point 5: the finished steps of the store show at once, after a Resume and when a
# running review is opened again. The start comes from one get_review answer (review.derived).
STEP_ORDER = [
    "read",
    "split",
    "links",
    "find",
    "group",
    "anonymise",
    "sent_text",
    "match",
    "extract",
    "judge",
    "text",
    "types",
]
STAGE_ONE_DONE = STEP_ORDER[:7]


def _review_with(derived_steps: list[str]) -> dict[str, Any]:
    derived: dict[str, Any] = {step: {} for step in derived_steps}
    return {"review": {"row": {"name": "contract.txt", "status": "running"}, "derived": derived}}


def test_resume_after_two_finished_steps_shows_the_start(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"get_review": _review_with(STEP_ORDER[:2])}
    _open(page, fake, [], pages_root, after="0", table=table)
    page.wait_for_selector("#stage-list li.running")

    assert page.get_attribute("#live-pie", "data-index") == "2"
    assert page.get_attribute("#live-pie", "data-total") == "12"
    assert page.locator("#stage-list li.running").inner_text() == "Reading the pages"
    assert page.locator("#stage-list li.done").count() == 0


def test_a_finished_stage_shows_as_done_at_once(page: Page, fake: Any, pages_root: Path) -> None:
    table = {"get_review": _review_with(STAGE_ONE_DONE)}
    _open(page, fake, [], pages_root, after="0", table=table)
    page.wait_for_selector("#stage-list li.running")

    assert page.locator("#stage-list li.done").inner_text() == "Reading the pages"
    assert page.locator("#stage-list li.running").inner_text() == "Matching clauses"
    assert page.get_attribute("#live-pie", "data-index") == "7"


def test_nothing_is_drawn_until_the_answer_is_there(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {
        "get_review": {"hold": True, "answer": _review_with(STAGE_ONE_DONE)},
    }
    events = [
        _event(1, "step_finished", step="read", index=1, total=12, from_store=True),
        _event(2, "step_started", step="match", index=8, total=12),
    ]
    _open(page, fake, events, pages_root, after="0", table=table)
    page.wait_for_timeout(400)

    assert page.locator("#stage-list li.running, #stage-list li.done").count() == 0
    assert page.locator("#live-log li").count() == 0

    page.evaluate("() => window.__release()")
    page.wait_for_selector("#stage-list li.running")

    assert page.locator("#stage-list li.done").inner_text() == "Reading the pages"
    assert page.locator("#stage-list li.running").inner_text() == "Matching clauses"


def test_a_finished_step_from_the_store_does_not_lower_the_start(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"get_review": _review_with(STAGE_ONE_DONE)}
    events = [
        _event(1, "step_finished", step="read", index=1, total=12, from_store=True),
        _event(2, "step_finished", step="split", index=2, total=12, from_store=True),
    ]
    _open(page, fake, events, pages_root, after="0", table=table)
    page.wait_for_function("() => document.querySelectorAll('#live-log li').length === 2")

    assert page.locator("#stage-list li.running").inner_text() == "Matching clauses"
    assert page.get_attribute("#live-pie", "data-index") == "7"


def test_opening_a_running_review_again_shows_its_finished_steps(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"get_review": _review_with(STEP_ORDER[:2])}
    _open(page, fake, [], pages_root, after=None, table=table)
    page.wait_for_selector("#stage-list li.running")

    assert page.get_attribute("#live-pie", "data-index") == "2"
    assert page.locator("#stage-list li.running").inner_text() == "Reading the pages"


def test_a_rerun_with_every_step_present_starts_at_the_first_step(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"get_review": _review_with(STEP_ORDER)}
    _open(page, fake, [], pages_root, after="0", table=table)
    page.wait_for_selector("#stage-list li.running")

    assert page.locator("#stage-list li.running").inner_text() == "Reading the pages"
    assert page.locator("#stage-list li.done").count() == 0


def test_a_new_review_with_no_steps_starts_at_the_first_step(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"get_review": _review_with([])}
    _open(page, fake, [], pages_root, after="0", table=table)
    page.wait_for_selector("#stage-list li.running")

    assert page.get_attribute("#live-pie", "data-index") == "0"
    assert page.locator("#stage-list li.done").count() == 0


def test_a_review_opened_again_takes_its_place_in_the_events_first(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """An event that comes while the review is read must not be lost."""
    table = {"get_review": {"hold": True, "answer": _review_with(STEP_ORDER[:2])}}
    _open(page, fake, [], pages_root, after=None, table=table)
    page.wait_for_function("() => typeof window.__release === 'function'")
    page.evaluate(
        "() => { window.pywebview.api.event_position = () => { window.__late = true; return 0; }; }"
    )
    page.evaluate("() => window.__release()")
    page.wait_for_selector("#stage-list li.running")

    assert page.evaluate("() => window.__late === true") is False
