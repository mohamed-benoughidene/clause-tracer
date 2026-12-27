"""The app is killed during a review and during a save (S12D-M4-T7, point 6).

The engine process ends at once, with nothing closed: between two answers of the AI service,
just before and just after an answer is saved, and in the middle of saving a label, a note or
the privacy list. The user then opens the app again on the same data. Nothing that was done is
lost, a save is there whole or not at all, Home says the true status, and the user can go on.

Expected results: a review that is stopped from outside is Interrupted, keeps its finished
steps and is resumed from Home (Spec 6.3); a stopped engine opens the error page (docs/ux-copy.md
4.16); a finished request is not paid for again (Spec 6.3).

Input:   a Playwright page and a temporary folder.
Output:  the asserts of the journey; a failed assert names the step.
Effects: starts the real engine in child processes, with no network, and ends them.
"""

import sys
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from provider_api import (  # noqa: E402
    KEY,
    App,
    check_private,
    draft,
    home_row,
    labels,
    restart_app,
    shown_labels,
    spec_labels,
    start_app,
    start_review,
    status,
)

STOPPED = (
    "The part of Clause Tracer that reads contracts stopped. "
    "Close the app and open it again. Your reviews are saved."
)
AI_SAVE = {"sql": "INSERT INTO records", "holds": "'ai'"}
STEP_SAVE = {"sql": "INSERT INTO records", "holds": "'derived'"}
LIST_SAVE = {"sql": "INSERT INTO records", "holds": "'raw'"}
LABEL_SAVE = {"sql": "INSERT INTO position_checks", "holds": ""}


def _says_it_stopped(app: App) -> None:
    # Two parts of a page can open the error page at once, and WebKit then cancels the first of
    # the two. So the words are waited for, and the address is read after them.
    app.page.wait_for_selector(f"text={STOPPED}")
    assert "/error.html?code=engine_gone" in app.page.url


def _resume_from_home(app: App, review_id: str) -> None:
    row = home_row(app, review_id)
    assert "Interrupted" in row and "Resume" in row, f"the row on Home says: {row}"
    assert status(app, review_id) == "interrupted", "the status in the store"
    app.check("Home after the restart", review_id)
    app.page.click(f'tr[data-id="{review_id}"] [data-act="resume"]')
    app.page.wait_for_url("**/review.html?review=*")
    app.page.wait_for_selector("#list-walk li")
    assert labels(app, review_id) == spec_labels(), "the labels in the store"
    assert shown_labels(app.page) == spec_labels(), "the labels on the screen"
    check_private(app)
    app.check("the review after Resume", review_id)


@pytest.mark.parametrize(
    ("stop", "sent_again"),
    [
        # The answer came and the app died before the save: only this one is asked again.
        ({**AI_SAVE, "skip": 3, "when": "before"}, 1),
        ({**AI_SAVE, "skip": 3, "when": "after"}, 0),
        ({**AI_SAVE, "skip": 27, "when": "after"}, 0),
        # All the answers of the last request are there; the app dies while it saves a step.
        ({**STEP_SAVE, "skip": 9, "when": "before"}, 0),
    ],
    ids=["answer not saved", "matching", "values", "a step"],
)
def test_killed_during_a_review_then_resume(
    page: Page, tmp_path: Path, stop: dict[str, Any], sent_again: int
) -> None:
    app = start_app(page, tmp_path)
    try:
        app.provider.set(stop=stop)
        review_id = start_review(app)
        app.wait_until_gone()
        _says_it_stopped(app)
        assert app.provider.sent(), "the app died before the review began"
        app.provider.recover()
        app = restart_app(app, tmp_path)
        _resume_from_home(app, review_id)
        again = app.provider.answered_twice()
        assert len(again) == sent_again, f"requests that were sent again: {again}"
    finally:
        app.client.close()


def test_killed_while_an_answer_is_on_its_way(page: Page, tmp_path: Path) -> None:
    """The process is ended from outside, as by the system or the user, while it waits."""
    app = start_app(page, tmp_path)
    try:
        app.provider.set(delay_ms=200)
        review_id = start_review(app)
        while len(app.provider.sent()) < 6:
            page.wait_for_timeout(20)
        app.kill()
        _says_it_stopped(app)
        app.provider.recover()
        app = restart_app(app, tmp_path)
        _resume_from_home(app, review_id)
        # At most the one answer that was on its way when the app died comes twice.
        assert len(app.provider.answered_twice()) <= 1
    finally:
        app.client.close()


def _finished_review(app: App) -> str:
    review_id = start_review(app)
    app.page.wait_for_url("**/review.html?review=*")
    app.page.wait_for_selector("#list-walk li")
    return review_id


def _checks(app: App, review_id: str) -> dict[str, tuple[str | None, str | None]]:
    """The decision and the note of each label in the store."""
    answer: Any = app.client.call("get_review_view", {"review_id": review_id})
    found = {}
    for one in answer["view"]["positions"]:
        check = one.get("check") or {}
        found[str(one["position_id"])] = (check.get("decision"), check.get("note"))
    return found


def _open_label(app: App, position_id: str) -> None:
    app.page.click(f'#tab-labels li[data-pid="{position_id}"] a')
    app.page.wait_for_selector("#detail-body [data-decision]")


def _decide(app: App, position_id: str) -> None:
    _open_label(app, position_id)
    app.page.click('#detail-body [data-decision="looks_right"]')


def _wait_for_count(app: App, count: int) -> None:
    app.page.wait_for_function(
        "(words) => document.getElementById('checked-text').textContent.startsWith(words)",
        arg=f"{count} of ",
    )


@pytest.mark.parametrize("when", ["before", "after"])
def test_killed_while_a_label_is_saved(page: Page, tmp_path: Path, when: str) -> None:
    app = start_app(page, tmp_path)
    try:
        review_id = _finished_review(app)
        walk = [one for one, level in spec_labels().items() if level == "walk_away"]
        first, second = walk[0], walk[1]
        _decide(app, first)
        _wait_for_count(app, 1)
        app.provider.set(stop={**LABEL_SAVE, "when": when})
        if page.locator("#detail-back:visible").count():
            page.click("#detail-back")
        _decide(app, second)
        app.wait_until_gone()
        app.provider.recover()

        app = restart_app(app, tmp_path)
        sent_before = len(app.provider.sent())
        assert "Ready to check" in home_row(app, review_id), "the status on Home"
        app.page.goto(app.url("review.html") + f"?review={review_id}")
        app.page.wait_for_selector("#list-walk li")
        stored = _checks(app, review_id)
        decided = [one for one, (decision, _) in stored.items() if decision is not None]
        # The save did not finish, so the second label is still unchecked, not half saved.
        assert decided == [first], f"the decisions after the restart: {stored}"
        _wait_for_count(app, 1)
        assert app.page.locator(".label-list li.checked").count() == 1, "the list on the screen"
        assert labels(app, review_id) == spec_labels(), "the labels after the restart"
        app.check("the review after the restart", review_id)

        _decide(app, second)
        _wait_for_count(app, 2)
        assert _checks(app, review_id)[second][0] == "looks_right", "the user can go on"
        assert len(app.provider.sent()) == sent_before, "a decision sent a request"
        check_private(app)
    finally:
        app.client.close()


def test_killed_while_a_note_is_saved(page: Page, tmp_path: Path) -> None:
    """The first note is kept word for word. The second is saved after the restart."""
    app = start_app(page, tmp_path)
    try:
        review_id = _finished_review(app)
        position_id = next(one for one, level in spec_labels().items() if level == "walk_away")
        first, second = "Ask for 30 days.", "Ask for 30 days, and call first."

        def write(words: str) -> None:
            _open_label(app, position_id)
            if app.page.locator(".note-link:visible").count():
                app.page.click(".note-link")
            app.page.fill("#note", words)
            app.page.locator("#note").blur()

        write(first)
        while _checks(app, review_id)[position_id][1] != first:
            page.wait_for_timeout(50)
        app.provider.set(stop={**LABEL_SAVE, "when": "after"})
        page.fill("#note", second)
        page.locator("#note").blur()
        app.wait_until_gone()
        app.provider.recover()

        app = restart_app(app, tmp_path)
        app.page.goto(app.url("review.html") + f"?review={review_id}")
        app.page.wait_for_selector("#list-walk li")
        _open_label(app, position_id)
        assert app.page.input_value("#note") == first, "the note after the restart"
        app.page.fill("#note", second)
        app.page.locator("#note").blur()
        while _checks(app, review_id)[position_id][1] != second:
            app.page.wait_for_timeout(50)
    finally:
        app.client.close()


def test_the_review_page_says_that_the_engine_stopped(
    page: Page, tmp_path: Path, browser_name: str, request: pytest.FixtureRequest
) -> None:
    """ux-copy 4.16. It works in WebKit, the engine of the Linux window.

    The page relies on the `unhandledrejection` event of live.js. Chromium does not send it to a
    page that is opened as a file, as the app opens its pages. The Windows window is Chromium.
    """
    if browser_name == "chromium":
        reason = "in Chromium the review page says nothing when the engine stops"
        request.applymarker(pytest.mark.xfail(strict=True, reason=reason))
    app = start_app(page, tmp_path)
    try:
        _finished_review(app)
        page.set_default_timeout(5_000)
        app.kill()
        _decide(app, next(iter(spec_labels())))
        _says_it_stopped(app)
    finally:
        app.client.close()


def _privacy_rows(page: Page) -> list[str]:
    page.wait_for_selector("#repl-list li.repl")
    return [" ".join(one.split()) for one in page.locator("#repl-list li.repl").all_inner_texts()]


def _reopen_privacy(app: App, tmp_path: Path, review_id: str) -> App:
    """The app was killed: open it again, look at Home, and go back to the privacy check."""
    app.wait_until_gone()
    _says_it_stopped(app)
    app.provider.recover()
    app = restart_app(app, tmp_path)
    assert "Draft" in home_row(app, review_id), "the status on Home"
    app.page.goto(app.url("privacy-check.html") + f"?review={review_id}")
    app.page.wait_for_selector("#repl-list li.repl")
    return app


def _open_privacy(app: App) -> str:
    app.client.call("set_key", {"key": KEY})
    review_id = draft(app)
    app.page.goto(app.url("privacy-check.html") + f"?review={review_id}")
    app.page.wait_for_selector("#repl-list li.repl")
    return review_id


def _send(app: App) -> str:
    """Press the button that starts the review. Returns the words of every request."""
    app.page.click('[data-act="start"]')
    app.page.wait_for_url("**/review.html?review=*")
    app.page.wait_for_selector("#list-walk li")
    return "\n".join(one["body"].casefold() for one in app.provider.sent())


def _hide(page: Page, words: str) -> None:
    page.fill("#hide-words", words)
    page.select_option("#hide-kind", label="Company")
    page.click("#replace-text")


def test_killed_before_a_hidden_word_is_saved(page: Page, tmp_path: Path) -> None:
    """The earlier list is there, the word is hidden again, and the review runs without it."""
    app = start_app(page, tmp_path)
    words = "front end"
    try:
        review_id = _open_privacy(app)
        before = _privacy_rows(page)
        app.provider.set(stop={**LIST_SAVE, "when": "before"})
        _hide(page, words)
        app = _reopen_privacy(app, tmp_path, review_id)
        assert _privacy_rows(app.page) == before, "the list after the restart"
        _hide(app.page, words)
        app.page.wait_for_function(
            "(count) => document.querySelectorAll('#repl-list li.repl').length === count",
            arg=len(before) + 1,
        )
        sent = _send(app)
        assert sent != "" and words not in sent, "the hidden words were sent"
        check_private(app)
    finally:
        app.client.close()


@pytest.mark.xfail(
    strict=True, reason="after the restart the list says a name is replaced, and Send sends it"
)
def test_killed_after_an_untick_is_saved(page: Page, tmp_path: Path) -> None:
    """Spec 4.2: the list that the user sees and confirms is the list that is used.

    The user unticks a name and the app is killed when that is just saved. The list may come
    back ticked or unticked. When it says that the name is replaced, the name must not be sent.
    """
    app = start_app(page, tmp_path)
    try:
        review_id = _open_privacy(app)
        app.provider.set(stop={**LIST_SAVE, "when": "after"})
        page.locator("#repl-list li.repl", has_text="Ms Jones").locator('[data-act="keep"]').click()
        app = _reopen_privacy(app, tmp_path, review_id)
        rows = app.page.locator("#repl-list li.repl", has_text="Ms Jones")
        is_replaced = rows.locator("input:checked").count() > 0
        sent = _send(app)
        is_sent = "jones" in sent
        assert is_sent != is_replaced, "the list on the screen is not the list that was used"
    finally:
        app.client.close()
