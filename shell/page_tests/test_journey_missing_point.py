"""The first journey of the whole app, on the real engine and the real pages (S12D-M4-T7, J1).

A review of the Spec 14.5 sample has missing points. The user adds a clause for one of them
with AI. The instruction holds a name, so the app asks the user to confirm it before anything
is sent. Then: Confirm, the AI writes the clause, Use, reload. The confirmed name is in no
request, and it is back in the words that the user reads.

Every AI answer is scripted by step, so the run is the same at normal speed and with each
answer held for a moment.

Input:   a Playwright page, a temporary folder, and the hold in milliseconds.
Output:  the asserts of the journey; a failed assert names the step.
Effects: starts the real engine in a child process, with no network and no key.
"""

import json
import shutil
import sys
import time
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
from scripted_child import REWORDED_MESSAGE  # noqa: E402

PAGES = HERE.parent / "pages"
JOURNEY_MS = 60_000
NAME = "Ada Byron"
INSTRUCTION = f"Say that {NAME} gives written notice of any breach."
# The reply copies the placeholder of the name that the user confirmed, never the name.
NEW_CLAUSE = json.dumps(
    {"text": "The Developer gives written notice of any breach to {{instruction_placeholder}}."}
)
NO_VALUES = json.dumps({"values": []})
NO_ITEMS = json.dumps({"items": []})


def _run_review(client: Any, contract: Path) -> str:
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
    after = 0
    for _ in range(400):
        events, after = client.events_after(after, 5)
        if any(event.get("event") == "review_ready" for event in events):
            return review_id
    raise AssertionError("the review did not become ready")


TITLE_ABOVE = """() => {
  const card = document.querySelector('#tab-missing .new-clause');
  if (!card) return null;
  const root = card.closest('li') || card.parentElement;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (card.contains(node) || !node.textContent.includes('Late payment fee exists')) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    return { titleBottom: range.getBoundingClientRect().bottom,
             cardTop: card.getBoundingClientRect().top };
  }
  return null;
}"""


def _title_above_card(page: Page) -> dict[str, float] | None:
    found: Any = page.evaluate(TITLE_ABOVE)
    return None if found is None else {key: float(value) for key, value in found.items()}


def _wait_for_pdf(path: Path) -> None:
    for _ in range(100):
        if path.exists() and path.read_bytes().startswith(b"%PDF"):
            return
        time.sleep(0.2)
    raise AssertionError("the report PDF was not written")


def _requests(folder: Path) -> list[dict[str, Any]]:
    log = folder / "ai-requests.jsonl"
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def _corpus(client: Any, review_id: str, contract: Path) -> str:
    """Every number that the contract or the playbook holds, as text."""
    review = client.call("get_review", {"review_id": review_id})
    return contract.read_text(encoding="utf-8") + json.dumps(review, ensure_ascii=False)


@pytest.mark.parametrize("hold_ms", [0, 250], ids=["normal", "held"])
def test_missing_point_to_use_and_reload(page: Page, tmp_path: Path, hold_ms: int) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    folder = tmp_path / "engine"
    script = {
        "new_clause": [NEW_CLAUSE, NEW_CLAUSE],
        "extract": [NO_VALUES, NO_VALUES],
        "judge": [NO_ITEMS, NO_ITEMS],
        "message_rewrite": [REWORDED_MESSAGE, REWORDED_MESSAGE],
    }
    client = install_scripted(
        page, folder, contract, tmp_path / "report.pdf", script, hold_ms=hold_ms, names=(NAME,)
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
        corpus = _corpus(client, review_id, contract)
        page.goto((pages / "review.html").as_uri() + "?review=" + review_id)
        page.wait_for_selector("#list-walk li")
        check_step(page, errors, "open the review", corpus, folder)

        page.click("#tab-button-missing")
        page.click("#tab-missing .add-clause >> nth=0")
        page.wait_for_selector("#rewrite[open]")
        page.fill("#rw-instr", INSTRUCTION)
        page.click("#rewrite-run")
        page.wait_for_selector("#rewrite-new:not([hidden])")
        sent = [one for one in _requests(folder) if one["step"] == "new_clause"]
        assert sent == [], "a new-clause request was sent before the name was confirmed"
        check_step(page, errors, "name asks to be confirmed", corpus, folder)

        page.click("#rewrite-confirm")
        page.wait_for_selector("#rewrite-use:not([hidden])")
        check_step(page, errors, "after Confirm", corpus, folder)

        page.click("#rewrite-use")
        page.wait_for_selector("#rewrite[open]", state="detached")
        page.reload()
        page.wait_for_selector("#list-walk li")
        page.click("#tab-button-missing")
        page.wait_for_selector("#tab-missing .new-clause")
        assert NAME in page.inner_text("#tab-missing .new-clause"), "the confirmed name is lost"
        check_step(page, errors, "after Use and reload", corpus, folder)

        title = _title_above_card(page)
        assert title is not None, "the point's title is not found above its clause"
        assert title["titleBottom"] <= title["cardTop"] + 1, "the title is under its clause card"
        check_step(page, errors, "title above the clause card", corpus, folder)

        page.click("#output-button")
        page.wait_for_url("**/output.html?review=*", timeout=JOURNEY_MS)
        page.wait_for_function(
            "() => document.getElementById('message-text').value.includes('Ada Byron')"
        )
        before = page.input_value("#message-text")
        check_step(page, errors, "Output: message with the clause line", corpus, folder)

        page.click("#rewrite-ai")
        page.wait_for_selector("#rewrite-new:not([hidden])")
        check_step(page, errors, "Output: rewrite asks to confirm the name", corpus, folder)
        page.click("#rewrite-confirm")
        page.wait_for_selector("#rewrite-use:not([hidden])")
        after_text = page.inner_text("#rewrite-after")
        assert NAME in after_text, "the confirmed name is not restored in the result"
        assert "Before I sign the contract," in after_text, "the AI wording is not shown"
        assert len(after_text.split("\n")) == len(before.split("\n")), "lines were joined"
        check_step(page, errors, "Output: rewrite result", corpus, folder)

        page.click("#rewrite-use")
        page.wait_for_selector("#rewrite-ai-dialog", state="hidden")
        page.reload()
        page.wait_for_function(
            "() => document.getElementById('message-text').value"
            ".includes('Before I sign the contract,')"
        )
        shown = page.inner_text("body")
        assert "Labels changed" not in shown, "the page says the labels changed"
        assert "Regenerate to use the new labels" not in shown
        check_step(page, errors, "Output: after Use and reload", corpus, folder)

        page.click("#tab-report")
        page.click("#save-pdf")
        page.click("#save-pdf-dialog[open] button:has-text('Save PDF')")
        # Some labels are not checked yet, so the page asks once. The answer is "Continue anyway".
        for _ in range(100):
            if page.locator("#unchecked-dialog[open]").count():
                page.click("#unchecked-continue")
                break
            if (tmp_path / "report.pdf").exists():
                break
            page.wait_for_timeout(200)
        _wait_for_pdf(tmp_path / "report.pdf")
        check_step(page, errors, "report made", corpus, folder)

        for request in _requests(folder):
            assert NAME not in json.dumps(request["request"], ensure_ascii=False), (
                "a confirmed name was sent"
            )
    finally:
        client.close()
