"""The labels journey on the real engine and the real pages (S12D-M4-T7, J4).

The user goes through every label of the Spec 14.5 sample: "Looks right", "Ask about it",
"Doesn't matter", a changed label that is undone, always with "Next unchecked" straight after
the decision. After each step the counter, the list, the engine's store and the Home list must
agree. Then the user ticks "Not covered", finishes, opens Output, reloads, and every decision
is still there.

Expected words come from docs/ux-copy.md: "[n] of [total] positions checked" (4.6), the three
decision buttons and the change dialog (4.6 and 4.7). The store is read through the engine.

Every AI answer is scripted by step, so the run is the same at normal speed and with each
answer held for a moment.

Input:   a Playwright page, a temporary folder, and the hold in milliseconds.
Output:  the asserts of the journey; a failed assert names the step.
Effects: starts the real engine in a child process, with no network and no key.
"""

import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from journey_checks import SIZES, _layout_problems, check_step  # noqa: E402
from real_api import install_scripted  # noqa: E402
from test_journey_missing_point import _run_review  # noqa: E402

PAGES = HERE.parent / "pages"
JOURNEY_MS = 60_000
# The decision of each label, in the order that the labels come (ux-copy 4.7, Decision). The
# third label is "Doesn't matter" when it is walk-away or unsure, and the fourth is changed and
# undone. The first answer is "Looks right" for a walk-away or any other label, and "Ask about it"
# for an unsure label.
FIRST_ANSWER = {"walk_away": "looks_right", "unsure": "ask_about_it"}


def _view(client: Any, review_id: str) -> dict[str, Any]:
    return dict(client.call("get_review_view", {"review_id": review_id})["view"])


def _decisions(view: dict[str, Any]) -> dict[str, str | None]:
    """The decision that the engine holds for each label (None when unchecked)."""
    found: dict[str, str | None] = {}
    for position in view["positions"]:
        check = position.get("check") or {}
        found[str(position["position_id"])] = check.get("decision")
    return found


def _your_labels(view: dict[str, Any]) -> dict[str, str | None]:
    """The label that the user gave instead of the tool's label (None when there is none)."""
    found: dict[str, str | None] = {}
    for position in view["positions"]:
        check = position.get("check") or {}
        found[str(position["position_id"])] = check.get("your_label")
    return found


def _checked_words(count: int, total: int) -> str:
    return f"{count} of {total} positions checked"


def _selected(page: Page) -> str:
    return str(
        page.evaluate("() => document.querySelector('.label-list li.selected')?.dataset.pid || ''")
    )


def _decision_for(level: str, index: int) -> str:
    if index == 3:
        return "changed"
    if index == 2 and level in FIRST_ANSWER:
        return "does_not_matter"
    return FIRST_ANSWER.get(level, "looks_right")


def _level_of(view: dict[str, Any], position_id: str) -> str:
    return next(str(p["level"]) for p in view["positions"] if str(p["position_id"]) == position_id)


def _next(page: Page) -> None:
    """Next unchecked, from whichever of its two buttons is on screen (no wait before it)."""
    page.locator("#detail-next:visible, #next-unchecked:visible").first.click()


def _agree(page: Page, client: Any, review_id: str, count: int, total: int) -> None:
    """The counter, the list and the store show the same number of checked labels."""
    page.wait_for_function(
        "(words) => document.getElementById('checked-text').textContent.includes(words)",
        arg=_checked_words(count, total),
    )
    view = _view(client, review_id)
    assert view["checked"] == count, f"the store holds {view['checked']}, the screen {count}"
    # The list is redrawn after the engine's answer, so it is waited for, not read at once.
    page.wait_for_function(
        "(count) => document.querySelectorAll('.label-list li.checked').length === count",
        arg=count,
    )


@pytest.mark.parametrize("hold_ms", [0, 250], ids=["normal", "held"])
def test_every_label_then_done_and_kept(page: Page, tmp_path: Path, hold_ms: int) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    folder = tmp_path / "engine"
    client = install_scripted(page, folder, contract, tmp_path / "report.pdf", {}, hold_ms=hold_ms)
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console",
        lambda message: errors.append(message.text) if message.type == "error" else None,
    )
    page.set_default_timeout(JOURNEY_MS)
    try:
        review_id = _run_review(client, contract)
        page.goto((pages / "review.html").as_uri() + "?review=" + review_id)
        page.wait_for_selector("#list-walk li")
        view = _view(client, review_id)
        total = int(view["total"])
        corpus = contract.read_text(encoding="utf-8") + json.dumps(
            client.call("get_review", {"review_id": review_id}), ensure_ascii=False
        )
        check_step(page, errors, "open the review", corpus, folder)
        assert page.inner_text("#checked-text") == _checked_words(0, total), "the counter at start"

        _next(page)
        for count_before, index in enumerate(range(total)):
            pid = _selected(page)
            assert pid != "", "no label is open"
            level = _level_of(_view(client, review_id), pid)
            decision = _decision_for(level, index)
            if decision == "changed":
                page.click("#change-it")
                page.check('#change-levels input[value="preferred"]')
                page.click("#change-save")
                page.wait_for_function(
                    '(id) => document.querySelector(`.label-list li[data-pid="${id}"]`)'
                    "?.classList.contains('checked')",
                    arg=pid,
                )
                changed = _view(client, review_id)
                assert _decisions(changed)[pid] == "changed", "the change did not reach the store"
                assert _your_labels(changed)[pid] == "preferred", "the new label is not stored"
                # The change moved on to the next label, so the changed one is opened again.
                page.click("#detail-back")
                page.click(f'#tab-labels li[data-pid="{pid}"] a')
                page.wait_for_selector("#change-undo")
                page.click("#change-undo")
                page.wait_for_function(
                    '(id) => !document.querySelector(`.label-list li[data-pid="${id}"]`)'
                    "?.classList.contains('checked')",
                    arg=pid,
                )
                undone = _view(client, review_id)
                assert _decisions(undone)[pid] is None, "Undo did not clear the change"
                assert _your_labels(undone)[pid] is None, "Undo kept the user's label"
                count_now = sum(1 for one in _decisions(undone).values() if one)
                _agree(page, client, review_id, count_now, total)
                check_step(page, errors, f"label {pid} changed and undone", corpus, folder)
                decision = FIRST_ANSWER.get(level, "looks_right")
            page.click(f'#detail-body [data-decision="{decision}"]')
            count = count_before + 1
            if count < total:
                # A decision opens the next unchecked label by itself; no Next unchecked here.
                page.wait_for_function(
                    "(id) => document.querySelector('.label-list li.selected')?.dataset.pid !== id",
                    arg=pid,
                )
            _agree(page, client, review_id, count, total)
            stored = _decisions(_view(client, review_id))
            assert stored[pid] == decision, f"label {pid}: the store holds {stored[pid]}"
            check_step(page, errors, f"label {pid} decided ({decision})", corpus, folder)

        if page.locator("#detail-back:visible").count():
            page.click("#detail-back")
        page.click("#tab-button-grey")
        page.check("#grey-read")
        page.wait_for_function("() => document.getElementById('review-done')?.hidden === false")
        final = _view(client, review_id)
        assert final["not_covered_read"] is True, "the Not covered tick did not reach the store"
        decided = _decisions(final)
        check_step(page, errors, "all labels and Not covered", corpus, folder)

        page.click("#output-button")
        page.wait_for_url("**/output.html?review=*")
        check_step(page, errors, "Output opens", corpus, folder)
        page.goto((pages / "review.html").as_uri() + "?review=" + review_id)
        page.wait_for_selector("#list-walk li")
        assert _decisions(_view(client, review_id)) == decided, "a decision was lost"
        assert page.inner_text("#checked-text") == _checked_words(total, total)
        check_step(page, errors, "after reload", corpus, folder)

        page.goto((pages / "home.html").as_uri())
        page.wait_for_function(
            '(id) => document.querySelector(`tr[data-id="${id}"] [data-bind=status_word]`)'
            "?.textContent.trim() === 'Done'",
            arg=review_id,
        )
        # The row menu of Home is checked at the normal size only; see the strict test below.
        check_step(page, errors, "Home says Done", corpus, folder, sizes=SIZES[:1])
    finally:
        client.close()


def test_home_row_menu_is_reachable_at_the_small_window(page: Page, tmp_path: Path) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    client = install_scripted(page, tmp_path / "engine", contract, tmp_path / "report.pdf", {})
    page.set_default_timeout(JOURNEY_MS)
    try:
        review_id = _run_review(client, contract)
        # A done review has the longest row ("Open message" beside the menu), so it is the one used.
        review: Any = client.call("get_review", {"review_id": review_id})
        for entry in review["review"]["playbook_snapshot"]["positions"]:
            client.call(
                "set_label",
                {"review_id": review_id, "position_id": entry["id"], "decision": "looks_right"},
            )
        client.call("mark_read", {"review_id": review_id, "read": True})
        page.goto((pages / "home.html").as_uri())
        page.wait_for_selector("tr[data-id] [data-act=row-menu]")
        page.set_viewport_size({"width": 1000, "height": 650})
        assert _layout_problems(page) == [], "Home has a button that can't be reached"
    finally:
        client.close()


def test_decision_buttons_follow_the_level(page: Page, tmp_path: Path) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    client = install_scripted(page, tmp_path / "engine", contract, tmp_path / "report.pdf", {})
    page.set_default_timeout(JOURNEY_MS)
    try:
        review_id = _run_review(client, contract)
        view = _view(client, review_id)
        acceptable = next(p for p in view["positions"] if p["level"] == "acceptable")
        page.goto((pages / "review.html").as_uri() + "?review=" + review_id)
        page.wait_for_selector("#list-walk li")
        page.click(f'[data-detail="{acceptable["position_id"]}"]')
        page.wait_for_selector("#detail:not([hidden]) #detail-body .row > button.btn")
        shown = page.locator("#detail-body .row > button.btn").all_inner_texts()
        assert shown == ["Looks right", "Change it"], f"the buttons are {shown}"
    finally:
        client.close()
