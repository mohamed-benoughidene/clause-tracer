"""Faults of the AI service, on the real engine and the real pages (S12D-M4-T7, point 6).

A review of the Spec 14.5 sample stops because of the AI service: no internet, a refused key,
no credit, an error of the provider, a rate limit, no private-mode model. For each one: the
screen and Home say Interrupted, the message is the one of docs/ux-copy.md 4.6, the user can
go on, the review ends with the labels of the owner's Spec 14.5 table, no request that had
its answer is sent again (Spec 6.3), and no name, address or key is in a request or in the log.

The app's own OpenRouter client is used, so each fault is the real answer of the wire: a lost
connection or an HTTP status (docs/system-design.md, the model-service errors).

Input:   a Playwright page and a temporary folder.
Output:  the asserts of the journey; a failed assert names the step.
Effects: starts the real engine in a child process, with no network and an invented key.
"""

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from provider_api import (  # noqa: E402
    KEY,
    NEW_KEY,
    PARTIES,
    App,
    check_private,
    draft,
    home_row,
    labels,
    shown_labels,
    spec_labels,
    start_app,
    start_review,
    status,
)

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT  # noqa: E402

RESUME = "[data-resume]:visible"
# The answers that a review of the sample needs before each stage of the running page:
# 23 for the matching, 9 for the values, 1 for the judging, then the notes.
IN_MATCHING = 5
IN_VALUES = 25
IN_JUDGING = 32
IN_NOTES = 33


@dataclass(frozen=True)
class Fault:
    """One fault: what the wire does, when, and what the screen must say (ux-copy 4.6)."""

    control: dict[str, Any]
    answer: int
    message: tuple[str, ...]
    step: int
    stage: str
    whole_message: str


OFFLINE = Fault(
    control={"fault": "offline"},
    answer=IN_MATCHING,
    message=("The internet dropped", "Resume picks up from the first unfinished step."),
    step=2,
    stage="Matching clauses",
    whole_message=(
        "The internet dropped at step 2. Resume picks up from the first unfinished step."
    ),
)
WRONG_KEY = Fault(
    control={"good_key": NEW_KEY},
    answer=IN_VALUES,
    message=("OpenRouter turned down your key. Check it in Settings, then resume.",),
    step=2,
    stage="Matching clauses",
    whole_message="OpenRouter turned down your key. Check it in Settings, then resume.",
)
NO_CREDIT = Fault(
    control={"fault": {"status": 402, "error": {"code": 402, "message": "Insufficient credits"}}},
    answer=IN_JUDGING,
    message=(
        "Your OpenRouter credit ran out",
        "Add credit, then resume. Nothing done so far is lost.",
    ),
    step=3,
    stage="Judging the labels",
    whole_message=(
        "Your OpenRouter credit ran out at step 3. Add credit, then resume. "
        "Nothing done so far is lost."
    ),
)
# 5xx: the client tries 4 times, and then the page says that the service failed.
PROVIDER_ERROR = Fault(
    control={"fault": {"status": 500, "error": {"code": 500, "message": "Internal error"}}},
    answer=IN_NOTES,
    message=("The AI service has a problem", "Resume picks up from the first unfinished step."),
    step=4,
    stage="Writing the notes",
    whole_message=(
        "The AI service has a problem at step 4. Nothing done so far is lost. Try again in a few "
        "minutes. Resume picks up from the first unfinished step."
    ),
)
RATE_LIMIT = Fault(
    control={"fault": {"status": 429, "error": {"code": 429, "message": "Rate limited"}}},
    answer=IN_MATCHING,
    message=(
        "The AI service is busy, or your key's limit is reached. It gave no wait time, "
        "so try again in a minute. Resume picks up from the first unfinished step",
    ),
    step=2,
    stage="Matching clauses",
    whole_message=(
        "The AI service is busy, or your key's limit is reached. It gave no wait time, so try "
        "again in a minute. Resume picks up from the first unfinished step, and finished steps "
        "aren't paid for again."
    ),
)
NO_PRIVATE_MODEL = Fault(
    control={"fault": {"status": 404, "error": {"code": 404, "message": "No endpoints found"}}},
    answer=IN_JUDGING,
    message=(
        "No private-mode model is available",
        "Wait and resume, or turn private mode off for this review.",
    ),
    step=3,
    stage="Judging the labels",
    whole_message=(
        "No private-mode model is available for step 3 right now. Wait and resume, or turn "
        "private mode off for this review."
    ),
)
FAULTS = {
    "no internet": OFFLINE,
    "refused key": WRONG_KEY,
    "no credit": NO_CREDIT,
    "provider error": PROVIDER_ERROR,
    "rate limit": RATE_LIMIT,
    "no private model": NO_PRIVATE_MODEL,
}
EVERY_FAULT = pytest.mark.parametrize("name", list(FAULTS))


def _shown(page: Page) -> str:
    """The words that the user sees on the page, on one line."""
    return " ".join(page.inner_text("body").split())


def _stop(app: App, fault: Fault) -> str:
    """Start a review and let the fault stop it. Returns its id, with the stop on the screen."""
    app.provider.set(answer=fault.answer, **fault.control)
    review_id = start_review(app)
    app.page.wait_for_selector(RESUME)
    return review_id


def _resume_to_the_end(app: App, review_id: str) -> None:
    """Press Resume, wait for the review page, and check what the whole run left."""
    app.page.click(RESUME)
    app.page.wait_for_url("**/review.html?review=*")
    app.page.wait_for_selector("#list-walk li")
    _check_finished(app, review_id)


def _check_finished(app: App, review_id: str) -> None:
    assert app.provider.answered_twice() == [], "a request that had its answer was sent again"
    assert labels(app, review_id) == spec_labels(), "the labels in the store"
    assert shown_labels(app.page) == spec_labels(), "the labels on the screen"
    check_private(app)
    app.check("the review after Resume", review_id)


@EVERY_FAULT
def test_a_fault_stops_the_review_and_resume_finishes_it(
    page: Page, tmp_path: Path, name: str
) -> None:
    fault = FAULTS[name]
    app = start_app(page, tmp_path)
    try:
        review_id = _stop(app, fault)
        shown = _shown(page)
        for words in fault.message:
            assert words in shown, f"the message is not on the screen: {words}"
        header = page.locator("header .status:visible")
        assert header.all_inner_texts() == ["Interrupted"], "the status in the bar"
        assert page.locator('[data-act="cancel"]:visible').count() == 0, "Cancel is still there"
        assert page.locator("footer").inner_text().startswith("Paused"), "the foot says Paused"
        assert status(app, review_id) == "interrupted", "the status in the store"
        app.check("the review stopped", review_id)
        sent_before = len(app.provider.sent())
        # A reload of the page shows the same stop, and sends nothing.
        page.reload()
        page.wait_for_selector(RESUME)
        assert fault.message[0] in _shown(page), "the message is gone after a reload"
        row = home_row(app, review_id)
        assert "Interrupted" in row and "Resume" in row, f"the row on Home says: {row}"
        assert len(app.provider.sent()) == sent_before, "a stopped review sent a request"

        page.go_back()
        page.wait_for_selector(RESUME)
        app.provider.recover()
        _resume_to_the_end(app, review_id)
        assert "Ready to check" in home_row(app, review_id), "Home after the review"
    finally:
        app.client.close()


@EVERY_FAULT
def test_the_stop_names_its_step(page: Page, tmp_path: Path, name: str) -> None:
    """ux-copy 4.6, "Interrupted progress", and prototype/running.html."""
    fault = FAULTS[name]
    app = start_app(page, tmp_path)
    try:
        _stop(app, fault)
        shown = _shown(page)
        assert f"Interrupted at step {fault.step} of 4 · {fault.stage}" in shown
        assert fault.whole_message in shown
    finally:
        app.client.close()


def test_resume_with_no_internet_yet_stops_again(page: Page, tmp_path: Path) -> None:
    """The user presses Resume too early: the same stop comes back, and nothing is lost."""
    app = start_app(page, tmp_path)
    try:
        review_id = _stop(app, OFFLINE)
        before = page.url
        app.provider.set(answer=0)
        page.click(RESUME)
        page.wait_for_url(lambda url: url != before)
        page.wait_for_selector(RESUME)
        assert OFFLINE.message[0] in _shown(page), "the message of the second stop"
        assert status(app, review_id) == "interrupted", "the status in the store"
        app.provider.recover()
        _resume_to_the_end(app, review_id)
    finally:
        app.client.close()


def test_a_refused_key_is_changed_in_settings_then_resume(page: Page, tmp_path: Path) -> None:
    """ux-copy 4.6, Wrong key: [Open key settings] leads to the key, and Resume uses the new one."""
    app = start_app(page, tmp_path)
    try:
        review_id = _stop(app, WRONG_KEY)
        page.click('a:visible:has-text("Open key settings")')
        page.wait_for_url("**/settings.html*")
        page.click('button:visible:has-text("Change")')
        page.locator("dialog[open] input").fill(NEW_KEY)
        page.click('dialog[open] button:has-text("Check and save")')
        page.wait_for_selector("text=Key works. Saved.")
        assert KEY not in page.content() and NEW_KEY not in page.content(), "a whole key shows"
        assert "Interrupted" in home_row(app, review_id)
        page.click(f'tr[data-id="{review_id}"] [data-act="resume"]')
        page.wait_for_url("**/review.html?review=*")
        page.wait_for_selector("#list-walk li")
        _check_finished(app, review_id)
    finally:
        app.client.close()


def test_the_list_can_change_after_a_start_with_no_key(page: Page, tmp_path: Path) -> None:
    """ux-copy 4.19 `no_key`: "Add one in Settings, then try again."; Spec 4.2 for the list."""
    words = "the kestrel portal"
    contract = tmp_path / "contract.txt"
    text = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    contract.write_text(f"{text}\nThe Services include {words}.\n", encoding="utf-8")
    app = start_app(page, tmp_path, contract)
    try:
        review_id = draft(app)
        page.goto(app.url("privacy-check.html") + f"?review={review_id}")
        page.wait_for_selector("#repl-list li.repl")
        page.click('[data-act="start"]')
        page.wait_for_selector("#refusals .notice:has-text('No OpenRouter key is saved yet')")
        assert app.provider.sent() == [], "a request was sent with no key"

        app.client.call("set_key", {"key": KEY})
        rows = page.locator("#repl-list li.repl").count()
        page.fill("#hide-words", words)
        page.select_option("#hide-kind", label="Company")
        page.click("#replace-text")
        page.wait_for_function(
            "(count) => document.querySelectorAll('#repl-list li.repl').length === count",
            arg=rows + 1,
        )
        page.click('[data-act="start"]')
        page.wait_for_url("**/review.html?review=*")
        page.wait_for_selector("#list-walk li")
        sent = "\n".join(one["body"].casefold() for one in app.provider.sent())
        assert sent != "" and words not in sent, "the list of the first Start was used"
        check_private(app)
    finally:
        app.client.close()


def _my_playbook(app: App, playbook_id: str, days: str) -> None:
    """A copy of the starter that accepts payment within `days` days (the starter: 30)."""
    starter: Any = app.client.call("list_playbooks", {})["playbooks"]
    file: Any = app.client.call("get_playbook", {"playbook_id": starter[0]["id"]})["file"]
    playbook = json.loads(file)
    playbook["name"] = "My playbook"
    payment = next(one for one in playbook["positions"] if one["id"] == "1")
    assert payment["acceptable_limit"] == "30", "the starter changed"
    payment["acceptable_limit"] = days
    params = {"playbook_id": playbook_id, "file": json.dumps(playbook)}
    app.client.call("save_playbook", params)


@pytest.mark.parametrize("change", ["another playbook", "a new limit"])
def test_the_playbook_can_change_after_a_start_with_no_key(
    page: Page, tmp_path: Path, change: str
) -> None:
    """Spec 6.3: the snapshot of the playbook is taken at the Start that runs the review.

    The sample pays in 45 days. That is a walk-away at a limit of 30 days, and acceptable at 60.
    """
    mine = "b" * 32
    app = start_app(page, tmp_path)
    try:
        review_id = draft(app)
        if change == "a new limit":
            _my_playbook(app, mine, "30")
            app.client.call("update_draft", {"review_id": review_id, "playbook_id": mine})
        page.goto(app.url("privacy-check.html") + f"?review={review_id}")
        page.wait_for_selector("#repl-list li.repl")
        page.click('[data-act="start"]')
        page.wait_for_selector("#refusals .notice:has-text('No OpenRouter key is saved yet')")

        app.client.call("set_key", {"key": KEY})
        _my_playbook(app, mine, "60")
        if change == "another playbook":
            page.goto(app.url("new-review.html") + f"?review={review_id}")
            page.select_option("#playbook", label="My playbook")
            page.fill("#party-name-0", str(PARTIES[0]["name"]))
            page.fill("#party-name-1", str(PARTIES[1]["name"]))
            page.check(".party-option input >> nth=0")
            page.click('[data-act="continue"]:visible')
            page.wait_for_url("**/contract-check.html?review=*")
            page.goto(app.url("privacy-check.html") + f"?review={review_id}")
        page.wait_for_selector("#repl-list li.repl")
        page.click('[data-act="start"]')
        page.wait_for_url("**/review.html?review=*")
        page.wait_for_selector("#list-walk li")
        assert shown_labels(page) == {**spec_labels(), "1": "acceptable"}
    finally:
        app.client.close()


def test_a_key_that_is_refused_is_not_saved_over_the_old_one(page: Page, tmp_path: Path) -> None:
    """ux-copy 4.14, Change key: it is checked first, then replaces the old one."""
    app = start_app(page, tmp_path)
    try:
        app.client.call("set_key", {"key": KEY})
        app.provider.set(good_key=KEY)
        page.goto(app.url("settings.html") + "#ai-key")
        page.click('button:visible:has-text("Change")')
        page.locator("dialog[open] input").fill(NEW_KEY)
        page.click('dialog[open] button:has-text("Check and save")')
        page.wait_for_selector("dialog[open] >> text=/key/i")
        page.wait_for_timeout(500)
        assert "Key works. Saved." not in page.inner_text("body"), "a refused key was accepted"
        answer = app.client.call("check_key", {})
        assert answer == {"has_key": True, "accepted": True}, "the old key was lost"
    finally:
        app.client.close()


def test_private_mode_off_after_a_stop_asks_first_and_then_resumes(
    page: Page, tmp_path: Path
) -> None:
    """Spec 8.2: the one way to turn private mode off in a run asks once, and starts nothing."""
    app = start_app(page, tmp_path)
    try:
        review_id = _stop(app, NO_PRIVATE_MODEL)
        page.click("#private-off-open")
        page.wait_for_selector("#private-off[open]")
        page.click('#private-off button:has-text("Cancel")')
        assert "Private mode is on." in _shown(page), "Cancel turned private mode off"
        page.click("#private-off-open")
        sent_before = len(app.provider.sent())
        page.click('#private-off [data-act="private-off-ok"]')
        page.wait_for_selector("#footer-private-off:not([hidden])")
        assert "Private mode is off. The contract goes to AI models that may keep it." in (
            _shown(page)
        )
        assert len(app.provider.sent()) == sent_before, "turning it off sent a request"
        app.provider.recover()
        page.click(RESUME)
        page.wait_for_url("**/review.html?review=*")
        page.wait_for_selector("#list-walk li")
        # The bodies differ in the private-mode setting, so the calls are compared by their words.
        after = [one for one in app.provider.sent()[sent_before:] if one["answered"]]
        assert [one["step"] for one in after] == [
            "judge",
            "vague_text",
            "clause_type",
            "clause_type",
        ]
        assert all('"zdr"' not in one["body"] for one in after), "private mode stayed on"
        assert labels(app, review_id) == spec_labels()
        # ux-copy 4.7, the banner of a mixed review: steps 1 and 2 ran before the change.
        banner = page.locator("#banner-mixed")
        assert banner.is_visible(), "the Mixed banner is not there"
        assert "ran in private mode" in banner.inner_text()
        check_private(app)
    finally:
        app.client.close()


@pytest.mark.parametrize(
    "answer",
    [{"status": 400, "error": {"code": 400, "message": "Bad request"}}],
    ids=["refused request"],
)
def test_another_code_opens_the_error_page_and_the_review_is_kept(
    page: Page, tmp_path: Path, answer: dict[str, Any]
) -> None:
    """ux-copy 4.6: any other code opens the error page. The review waits on Home."""
    app = start_app(page, tmp_path)
    try:
        app.provider.set(fault=answer, answer=IN_VALUES)
        review_id = start_review(app)
        page.wait_for_url("**/error.html?code=*")
        page.wait_for_selector("text=Your files are safe.")
        assert "Bad request" not in page.content(), "the words of the provider are on the page"
        row = home_row(app, review_id)
        assert "Interrupted" in row and "Resume" in row, f"the row on Home says: {row}"
        app.provider.recover()
        page.click(f'tr[data-id="{review_id}"] [data-act="resume"]')
        page.wait_for_url("**/review.html?review=*")
        page.wait_for_selector("#list-walk li")
        _check_finished(app, review_id)
    finally:
        app.client.close()
