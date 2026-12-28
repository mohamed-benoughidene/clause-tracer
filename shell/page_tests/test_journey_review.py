"""The review page on the real engine, without the window (S12B-M5-T5)."""

import shutil
import sys
import uuid
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"
JOURNEY_MS = 180_000


def _run_review(client: object, contract: Path) -> str:
    review_id = uuid.uuid4().hex
    call = client.call  # type: ignore[attr-defined]
    call("create_draft", {"review_id": review_id, "path": str(contract)})
    call(
        "update_draft",
        {
            "review_id": review_id,
            "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
            "confirm": True,
        },
    )
    call("start_review", {"review_id": review_id})
    events_after = client.events_after  # type: ignore[attr-defined]
    after = 0
    for _ in range(200):
        events, after = events_after(after, 60)
        if any(event.get("event") == "review_ready" for event in events):
            return review_id
    raise AssertionError("the review did not become ready")


def test_journey_review_real_engine(page: Page, tmp_path: Path) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    client = install(page, tmp_path / "engine", contract, tmp_path / "report.pdf")
    page.set_default_timeout(JOURNEY_MS)
    try:
        review_id = _run_review(client, contract)
        page.goto((pages / "review.html").as_uri() + "?review=" + review_id)
        page.wait_for_selector("#list-walk li")

        positions: list[str] = page.evaluate(
            """() => [...document.querySelectorAll('#tab-labels li[data-pid]')]
                .map(row => row.dataset.pid)"""
        )
        assert len(positions) == 11
        for group in ("walk", "unsure", "acceptable", "preferred"):
            assert page.locator(f"#list-{group} li").count() >= 1

        # ux-copy 4.7, Decision: an unsure label is answered with "Ask about it", every other
        # label with "Looks right". Each decision opens the next unchecked label.
        answer: Any = client.call("get_review_view", {"review_id": review_id})
        levels = {
            str(position["position_id"]): position["level"]
            for position in answer["view"]["positions"]
        }
        for position_id in positions:
            decision = "ask_about_it" if levels[position_id] == "unsure" else "looks_right"
            if page.locator("#detail-back:visible").count():
                page.click("#detail-back")
            page.click(f'#tab-labels li[data-pid="{position_id}"] a')
            page.wait_for_selector(f'#detail-body button[data-decision="{decision}"]')
            page.click(f'#detail-body button[data-decision="{decision}"]')
            # The list is hidden while a label is open, so the check is read without waiting for it.
            page.wait_for_selector(
                f'#tab-labels li[data-pid="{position_id}"].checked', state="attached"
            )

        page.click("#tab-button-grey")
        page.check("#grey-read")
        page.wait_for_selector("#review-done:not([hidden])")
        assert page.locator("#output-button").is_visible()
    finally:
        client.close()
