"""The rewrite journey of one clause, on the real engine and the real pages (S12D-M4-T7, J2).

The user asks AI to rewrite clause 5.4 of the Spec 14.5 sample. The AI wording is checked and
shown with its line. Regenerate asks the AI again and shows the new wording. Use keeps it as a
suggestion, which is listed under Suggestions with "Written with AI", survives a reload, and can
be removed. A typed wording is then kept as "Written by you".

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

import pytest
from playwright.sync_api import Page

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from journey_checks import check_step  # noqa: E402
from real_api import install_scripted  # noqa: E402
from test_journey_missing_point import NO_ITEMS, NO_VALUES, _requests, _run_review  # noqa: E402

PAGES = HERE.parent / "pages"
JOURNEY_MS = 60_000
# Clause 5.4 of the sample (the first walk-away position). Each edit copies the old words exactly.
FIRST_WORDING = json.dumps(
    {"edits": [{"old": "Invoices will be paid", "new": "Invoices will be paid in full"}]}
)
SECOND_WORDING = json.dumps(
    {"edits": [{"old": "Invoices will be paid", "new": "Invoices will be paid promptly"}]}
)
TYPED = "Invoices will be paid in full within 60 days of the invoice date, by bank transfer."


def _open_rewrite(page: Page) -> None:
    page.click("#list-walk li a >> nth=0")
    page.wait_for_selector("#rewrite-clause")
    page.click("#rewrite-clause")
    page.wait_for_selector("#rewrite[open]")


def _open_suggestions(page: Page) -> None:
    page.click("#more")
    page.click("#menu-suggestions")
    page.wait_for_selector("#suggestions[open]")


def _wait_listed(page: Page, words: str) -> None:
    """The list fills when the engine answers, so wait for the words (a held answer is slow)."""
    page.wait_for_function(
        "(words) => document.getElementById('sug-list').textContent.includes(words)",
        arg=words,
    )


def _close_suggestions(page: Page) -> None:
    page.click("#suggestions [data-close]")
    page.wait_for_selector("#suggestions", state="hidden")


def _rewrite_calls(folder: Path) -> int:
    return sum(1 for one in _requests(folder) if one["step"] == "rewrite")


@pytest.mark.parametrize("hold_ms", [0, 250], ids=["normal", "held"])
def test_rewrite_regenerate_use_and_typed(page: Page, tmp_path: Path, hold_ms: int) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    folder = tmp_path / "engine"
    script = {
        "rewrite": [FIRST_WORDING, SECOND_WORDING],
        # One re-check each for the first wording, the regenerated one and the typed one.
        "extract": [NO_VALUES] * 3,
        "judge": [NO_ITEMS] * 3,
    }
    client = install_scripted(
        page, folder, contract, tmp_path / "report.pdf", script, hold_ms=hold_ms
    )
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "console",
        lambda message: errors.append(message.text) if message.type == "error" else None,
    )
    page.set_default_timeout(JOURNEY_MS)
    try:
        review_id = _run_review(client, contract)
        corpus = contract.read_text(encoding="utf-8") + json.dumps(
            client.call("get_review", {"review_id": review_id}), ensure_ascii=False
        )
        page.goto((pages / "review.html").as_uri() + "?review=" + review_id)
        page.wait_for_selector("#list-walk li")
        check_step(page, errors, "open the review", corpus, folder)

        _open_rewrite(page)
        check_step(page, errors, "rewrite dialog open", corpus, folder)

        page.click("#rewrite-run")
        page.wait_for_selector("#rewrite-use:not([hidden])")
        assert "Invoices will be paid in full" in page.inner_text("#rw-after")
        assert page.is_visible("#rw-ai-line"), "the AI wording line is not shown"
        assert page.inner_text("#rewrite-run") == "Regenerate", "the button does not say Regenerate"
        check_step(page, errors, "first AI wording", corpus, folder)

        page.click("#rewrite-run")
        page.wait_for_function(
            "() => document.getElementById('rw-after').textContent.includes('promptly')"
        )
        assert _rewrite_calls(folder) == 2, "Regenerate did not ask the AI again"
        check_step(page, errors, "regenerated wording", corpus, folder)

        page.click("#rewrite-use")
        page.wait_for_selector("#rewrite[open]", state="detached")
        _open_suggestions(page)
        _wait_listed(page, "promptly")
        assert "Written with AI" in page.inner_text("#sug-list")
        check_step(page, errors, "suggestion listed after Use", corpus, folder)
        _close_suggestions(page)

        page.reload()
        page.wait_for_selector("#list-walk li")
        _open_suggestions(page)
        _wait_listed(page, "promptly")
        check_step(page, errors, "after reload", corpus, folder)

        page.click("#sug-list .sug-card button.remove")
        page.wait_for_selector("#remove-sug[open]")
        page.click("#remove-sug-yes")
        page.wait_for_selector("#sug-list .sug-card", state="detached")
        check_step(page, errors, "suggestion removed", corpus, folder)
        _close_suggestions(page)

        _open_rewrite(page)
        page.click("#rw-by-hand")
        page.fill("#rw-text", TYPED)
        page.click("#rewrite-use")
        page.wait_for_selector("#rewrite[open]", state="detached")
        _open_suggestions(page)
        _wait_listed(page, TYPED)
        assert "Written by you" in page.inner_text("#sug-list")
        check_step(page, errors, "typed wording kept", corpus, folder)
        _close_suggestions(page)

        assert _rewrite_calls(folder) == 2, "a typed wording asked the AI"
    finally:
        client.close()
