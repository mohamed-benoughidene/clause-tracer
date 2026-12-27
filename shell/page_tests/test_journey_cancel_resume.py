"""The cancel and resume journey on the real engine and the real pages (S12D-M4-T7, J3).

A review starts, the user cancels it in the middle, and Home shows it as Interrupted. Resume
finishes it. Two things are checked over the whole run: no finished AI request is sent twice
(the log of the requests has no repeated request), and the progress of the running page never
goes back and is never done before the review is ready.

Every AI answer is the saved reply, so the run is the same at normal speed and with each
answer held for a moment.

Input:   a Playwright page, a temporary folder, and the hold in milliseconds.
Output:  the asserts of the journey; a failed assert names the step.
Effects: starts the real engine in a child process, with no network and no key.
"""

import json
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from journey_checks import check_step  # noqa: E402
from real_api import install_scripted  # noqa: E402
from scripted_child import DELAY_KEY  # noqa: E402
from test_journey_missing_point import _requests  # noqa: E402

PAGES = HERE.parent / "pages"
JOURNEY_MS = 60_000
# Every load of the running page records the stage list, in the tab's session storage, so the
# record holds the progress of the run before the cancel and of the run after the resume.
PROGRESS = """(() => {
  const key = 'journeyStages';
  const push = value => {
    const log = JSON.parse(sessionStorage.getItem(key) || '[]');
    sessionStorage.setItem(key, JSON.stringify([...log, value]));
  };
  document.addEventListener('DOMContentLoaded', () => {
    const list = document.getElementById('stage-list');
    if (!list) return;
    const record = () => {
      const running = list.querySelector('li.running');
      const index = running ? Number(running.dataset.stage) : -1;
      push([index, list.querySelectorAll('li.done').length, location.pathname.split('/').pop()]);
    };
    const options = { subtree: true, attributes: true, childList: true };
    new MutationObserver(record).observe(list, options);
    record();
  });
})();"""


def _create_review(client: Any, contract: Path) -> str:
    review_id = uuid.uuid4().hex
    client.call("create_draft", {"review_id": review_id, "path": str(contract)})
    client.call(
        "update_draft",
        {
            "review_id": review_id,
            "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
            "confirm": True,
        },
    )
    client.call("start_review", {"review_id": review_id})
    return review_id


def _no_repeat(folder: Path) -> None:
    """No finished AI request is sent twice: every request of the run is different."""
    seen = [json.dumps(one["request"], sort_keys=True) for one in _requests(folder)]
    repeats = len(seen) - len(set(seen))
    assert repeats == 0, f"{repeats} AI requests were sent twice"


def _progress(page: Page) -> list[list[int]]:
    found = page.evaluate("() => JSON.parse(sessionStorage.getItem('journeyStages') || '[]')")
    return [[int(one[0]), int(one[1])] for one in found]


def _never_back(stages: list[list[int]]) -> None:
    """The running stage and the done count never go back within one run."""
    running = [index for index, _ in stages if index >= 0]
    assert running, "the page recorded no progress"
    assert running == sorted(running), f"the progress went back: {running}"
    dones = [done for _, done in stages]
    assert dones == sorted(dones), f"a done step was undone: {dones}"


def _cancel_and_resume(
    page: Page, tmp_path: Path, hold_ms: int, ai_delay_ms: int, errors: list[str], corpus: str
) -> tuple[Path, str, list[list[int]], list[list[int]]]:
    """Start a review, cancel it in the middle, resume it. Returns the two runs' progress."""
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    folder = tmp_path / "engine"
    script = {DELAY_KEY: [ai_delay_ms]}
    client = install_scripted(
        page, folder, contract, tmp_path / "report.pdf", script, hold_ms=hold_ms
    )
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console",
        lambda message: errors.append(message.text) if message.type == "error" else None,
    )
    page.set_default_timeout(JOURNEY_MS)
    page.add_init_script(PROGRESS)
    try:
        review_id = _create_review(client, contract)
        page.goto((pages / "running.html").as_uri() + "?review=" + review_id + "&after=0")
        page.wait_for_selector("#stage-list li.done")
        check_step(page, errors, "running, a step is done", corpus, folder)
        page.click('[data-act="cancel"]')
        page.wait_for_selector("#cancel-review[open]")
        page.click('#cancel-review [data-act="cancel-ok"]')
        page.wait_for_url("**/home.html", timeout=JOURNEY_MS)
        first = _progress(page)

        row = page.locator(f'tr[data-id="{review_id}"]')
        row.wait_for()
        page.wait_for_function(
            '(id) => document.querySelector(`tr[data-id="${id}"] [data-bind=status_word]`)'
            "?.textContent.trim() === 'Interrupted'",
            arg=review_id,
        )
        check_step(page, errors, "Home says Interrupted", corpus, folder)

        row.locator('[data-act="resume"]').click()
        page.wait_for_url("**/review.html?review=*", timeout=JOURNEY_MS)
        page.wait_for_selector("#list-walk li")
        everything = _progress(page)
        check_step(page, errors, "after Resume, ready", corpus, folder)
        _no_repeat(folder)
        return folder, review_id, first, everything[len(first) :]
    finally:
        client.close()


# Normal speed: a short wait on each AI call keeps the review running long enough to cancel it.
# Held: every answer of the AI and of the bridge waits.
SPEEDS = pytest.mark.parametrize(
    ("hold_ms", "ai_delay_ms"), [(0, 40), (250, 250)], ids=["normal", "held"]
)


@SPEEDS
def test_cancel_then_resume_finishes_the_review(
    page: Page, tmp_path: Path, hold_ms: int, ai_delay_ms: int
) -> None:
    errors: list[str] = []
    corpus = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    _, _, first, second = _cancel_and_resume(page, tmp_path, hold_ms, ai_delay_ms, errors, corpus)
    _never_back(first)
    _never_back(second)


@SPEEDS
def test_resume_keeps_the_finished_steps_on_screen(
    page: Page, tmp_path: Path, hold_ms: int, ai_delay_ms: int
) -> None:
    errors: list[str] = []
    corpus = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    _, _, first, second = _cancel_and_resume(page, tmp_path, hold_ms, ai_delay_ms, errors, corpus)
    # Before the engine's answer the page draws no step (-1): the first drawn state counts.
    drawn = [stage for stage in second if stage[0] >= 0]
    assert drawn, "nothing was drawn after Resume"
    second = drawn
    assert second[0][1] >= first[-1][1], f"finished steps went back on Resume: {first} {second}"
