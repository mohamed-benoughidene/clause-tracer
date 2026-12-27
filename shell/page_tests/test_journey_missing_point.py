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
        check_step(page, errors, "open the review", corpus)

        page.click("#tab-button-missing")
        page.click("#tab-missing .add-clause >> nth=0")
        page.wait_for_selector("#rewrite[open]")
        page.fill("#rw-instr", INSTRUCTION)
        page.click("#rewrite-run")
        page.wait_for_selector("#rewrite-new:not([hidden])")
        sent = [one for one in _requests(folder) if one["step"] == "new_clause"]
        assert sent == [], "a new-clause request was sent before the name was confirmed"
        check_step(page, errors, "name asks to be confirmed", corpus)

        page.click("#rewrite-confirm")
        page.wait_for_selector("#rewrite-use:not([hidden])")
        check_step(page, errors, "after Confirm", corpus)

        page.click("#rewrite-use")
        page.wait_for_selector("#rewrite[open]", state="detached")
        page.reload()
        page.wait_for_selector("#list-walk li")
        page.click("#tab-button-missing")
        page.wait_for_selector("#tab-missing .new-clause")
        assert NAME in page.inner_text("#tab-missing .new-clause"), "the confirmed name is lost"
        check_step(page, errors, "after Use and reload", corpus)

        for request in _requests(folder):
            assert NAME not in json.dumps(request["request"], ensure_ascii=False), (
                "a confirmed name was sent"
            )
    finally:
        client.close()
