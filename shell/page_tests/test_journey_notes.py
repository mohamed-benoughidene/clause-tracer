"""The notes journey on the real engine and the real pages (S12D-M4-T7).

A playbook has a "why this matters" note on each position. The contract is the Spec 14.5 sample
with no limit on the liability of the developer in clause 11.1, so position 10, the one position
that is judged from its words, is a walk-away. The first review runs with the switch as a new
user finds it. Then the user turns the switch on in Settings, opens the app again and reviews
the same contract.

Where the expected results come from: the switch is off at first and has its own words (Spec
14.3, Settings, and docs/ux-copy.md 4.14); no note is in a request while the switch is off (the
acceptance test of Spec 11); a note goes only into the reason of a words label (Spec 8.1); a note
changes no label, because code picks it (Spec 5); "Above 2x fees, a fixed sum, or uncapped" is
the walk-away of position 10 (Spec 7).

Input:   a Playwright page and a temporary folder.
Output:  the asserts of the journey; a failed assert names the step.
Effects: starts the real engine in a child process, with no network and an invented key.
"""

import json
import sys
import uuid
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from clause_tracer.cli.paid_trial import trial_contract
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from provider_api import (  # noqa: E402
    KEY,
    App,
    check_private,
    labels,
    restart_app,
    shown_labels,
    start_app,
)

SWITCH = "Send “why this matters” notes to the AI"
PROMPT = HERE.parent.parent / "src/clause_tracer/checking/prompt_files/words_text_v2.txt"
QUOTE = "There is no limit on the Developer's total liability to the Agency"
# The answers for position 10. Every other answer is the saved one of the sample.
REPLIES = {
    "match_position__10": json.dumps({"clause_ids": ["11.1"]}),
    "match_pair__10__11": json.dumps({"answer": False}),
    "match_pair__10__11.1": json.dumps({"answer": True}),
    "judge__10": json.dumps(
        {
            "items": [
                {
                    "clause_id": "11.1",
                    "sentence_ids": ["11.1.s1"],
                    "quote": QUOTE,
                    "level": "walk_away",
                }
            ]
        }
    ),
    "words_text__10": json.dumps(
        {
            "reason": "The clause puts no limit on what the developer can owe.",
            "reading_1": "The developer owes every loss of the agency.",
            "reading_2": "The developer owes the losses that the law allows.",
            "question": "Can the liability stop at the fees paid?",
        }
    ),
}


def _mark(position_id: str) -> str:
    return f"invented reason number {position_id} ends here"


def _save_playbook(app: App) -> tuple[str, list[str]]:
    """A copy of the starter with a marked note on each position."""
    starter: Any = app.client.call("list_playbooks", {})
    starter_id = next(one["id"] for one in starter["playbooks"] if one["starter"])
    answer: Any = app.client.call("get_playbook", {"playbook_id": starter_id})
    file = json.loads(answer["file"])
    file["name"] = "Playbook with notes"
    for position in file["positions"]:
        position["why_note"] = f"An {_mark(position['id'])}."
    playbook_id = uuid.uuid4().hex
    app.client.call("save_playbook", {"playbook_id": playbook_id, "file": json.dumps(file)})
    return playbook_id, [str(position["id"]) for position in file["positions"]]


def _review(app: App, playbook_id: str) -> tuple[str, list[dict[str, Any]]]:
    """From New review to the finished review by clicks. Gives the id and what was sent."""
    page = app.page
    before = len(app.provider.sent())
    page.goto(app.url("new-review.html"))
    page.click('.dropzone [data-act="pick-file"]')
    page.wait_for_selector("#party-filled:visible")
    page.select_option("#playbook", playbook_id)
    page.check('.party-option:has-text("Karim Benali") input')
    page.click('[data-act="continue"]')
    page.wait_for_url("**/contract-check.html?review=*")
    page.wait_for_selector("#clause-list li.box")
    page.click('[data-act="continue"]')
    page.wait_for_url("**/privacy-check.html?review=*")
    page.wait_for_selector("#repl-list li.repl")
    page.click('[data-act="start"]')
    page.wait_for_url("**/review.html?review=*")
    page.wait_for_selector('#list-walk li[data-pid="10"]')
    review_id = page.url.split("review=")[1][:32]
    assert shown_labels(page) == labels(app, review_id), "the screen and the store do not agree"
    app.check("the review", review_id)
    return review_id, app.provider.sent()[before:]


def _open_the_switch(app: App) -> None:
    app.page.goto(app.url("settings.html"))
    app.page.click('.set-nav a[href="#privacy"]')
    app.page.wait_for_selector("#send-notes:visible")
    assert SWITCH in app.page.inner_text("#privacy"), "the words of the switch"


def _wait_for_the_switch(app: App, on: bool) -> None:
    app.page.wait_for_function(
        "(on) => document.getElementById('send-notes').checked === on", arg=on
    )


def _messages(sent: dict[str, Any]) -> list[str]:
    """The text of each message on the wire; a message is one text or a list of parts."""
    texts: list[str] = []
    for message in json.loads(sent["body"])["messages"]:
        content = message["content"]
        parts = [content] if isinstance(content, str) else [part["text"] for part in content]
        texts.append("\n".join(parts))
    return texts


def _holding(sent: list[dict[str, Any]], position_id: str) -> list[dict[str, Any]]:
    return [one for one in sent if _mark(position_id) in "\n".join(_messages(one))]


def test_a_note_goes_out_only_with_the_switch_on_and_only_for_a_words_label(
    page: Page, tmp_path: Path
) -> None:
    contract = tmp_path / "contract.txt"
    contract.write_text(trial_contract(SAMPLE_CONTRACT.read_text("utf-8")), encoding="utf-8")
    app = start_app(page, tmp_path, contract)
    try:
        app.provider.set(replies=REPLIES)
        app.client.call("set_key", {"key": KEY})
        playbook_id, positions = _save_playbook(app)

        # A new user finds the switch off. No request holds a note.
        _open_the_switch(app)
        settings: Any = app.client.call("get_settings", {})
        assert settings["settings"]["send_why_notes"] is False, "the switch is off at first"
        _wait_for_the_switch(app, on=False)
        off_id, off_sent = _review(app, playbook_id)
        assert "words_text" in [one["step"] for one in off_sent], "no reason was asked for"
        for position_id in positions:
            assert _holding(off_sent, position_id) == [], f"the note of {position_id} was sent"
        off_labels = labels(app, off_id)

        # The user turns it on. The page says that it needs a restart, and names the setting.
        _open_the_switch(app)
        app.page.click("#send-notes")
        app.page.wait_for_selector('[data-state~="restart"].on')
        note = app.page.inner_text("#restart-text")
        assert note == f"This applies after a restart: {SWITCH}."

        app = restart_app(app, tmp_path)
        _open_the_switch(app)
        _wait_for_the_switch(app, on=True)
        on_id, on_sent = _review(app, playbook_id)

        # Only the reason of position 10 gets a note: its own, in the place of the note.
        with_note = _holding(on_sent, "10")
        assert with_note, "the switch is on, and no note was sent"
        assert {one["step"] for one in with_note} == {"words_text"}
        system = PROMPT.read_text(encoding="utf-8").split("=== user ===")[0].strip()
        for one in with_note:
            messages = _messages(one)
            assert messages[0].strip() == system, "the request is not words_text_v2"
            text = "\n".join(messages)
            assert text.count(_mark("10")) == 1
            assert _mark("10") in text.split("<<<NOTE", 1)[1].split("NOTE>>>", 1)[0]
        for position_id in positions:
            if position_id != "10":
                assert _holding(on_sent, position_id) == [], f"the note of {position_id} was sent"
        assert labels(app, on_id) == off_labels, "a note changed a label"
        check_private(app)
    finally:
        app.client.close()
