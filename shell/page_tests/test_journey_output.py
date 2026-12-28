"""The Output journey (S12B-M6-T5).

The message and the report run on the real engine on saved replies. The
rewrite of a clause runs on the page's fake api, because the saved-replies
fixture holds no reply for the rewrite step.
"""

import json
import shutil
import sys
import uuid
from pathlib import Path
from typing import Any, cast

from playwright.sync_api import Page

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"
FIXTURES = HERE / "fixtures"
JOURNEY_MS = 180_000


def _run_review(client: Any, contract: Path) -> str:
    review_id = uuid.uuid4().hex
    call = client.call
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
    after = 0
    for _ in range(200):
        events, after = client.events_after(after, 60)
        if any(event.get("event") == "review_ready" for event in events):
            return review_id
    raise AssertionError("the review did not become ready")


def _finish(client: Any, review_id: str) -> None:
    call = client.call
    review = call("get_review", {"review_id": review_id})
    positions = [entry["id"] for entry in review["review"]["playbook_snapshot"]["positions"]]
    for position_id in positions:
        call(
            "set_label",
            {"review_id": review_id, "position_id": position_id, "decision": "looks_right"},
        )
    call("mark_read", {"review_id": review_id, "read": True})


def _no_error(page: Page) -> None:
    assert "error.html" not in page.url, page.url


def _wait_for_pdf(path: Path, page: Page) -> None:
    for _ in range(100):
        if path.exists() and path.read_bytes().startswith(b"%PDF"):
            return
        page.wait_for_timeout(200)
    raise AssertionError("the report PDF was not written")


def _ready() -> dict[str, Any]:
    return cast(
        dict[str, Any], json.loads((FIXTURES / "get_review_ready.json").read_text(encoding="utf-8"))
    )


def _view(review: dict[str, Any]) -> dict[str, Any]:
    split = review["review"]["derived"]["split"]
    positions = [
        {
            "position_id": str(index + 1),
            "topic": "Topic " + str(index + 1),
            "type": "number",
            "level": "walk_away",
            "reasons": [],
            "written_by": "code",
            "pencilled": False,
            "clause_ids": [clause["id"]],
            "clause_number": clause.get("number"),
            "evidence": [],
            "panel": [],
            "check": None,
        }
        for index, clause in enumerate(split[:2])
    ]
    groups = {
        "walk_away": [one["position_id"] for one in positions],
        "unsure": [],
        "acceptable": [],
        "preferred": [],
    }
    return {
        "view": {
            "positions": positions,
            "groups": groups,
            "counts": {name: len(ids) for name, ids in groups.items()},
            "checked": 0,
            "total": len(positions),
            "unsure_heavy": False,
            "law_line": {"text": "Governed by England and Wales.", "written_by": "code"},
            "not_covered": [],
            "not_covered_read": False,
            "missing": [],
            "read_first": {
                "hidden_text": False,
                "hidden_count": 0,
                "unloaded_documents": [],
                "unedited_starter": False,
            },
            "banner": None,
            "labels_digest": "0" * 64,
        }
    }


def test_journey_output_real_engine(page: Page, fake: Any, tmp_path: Path) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    report = tmp_path / "report.pdf"
    client = install(page, tmp_path / "engine", contract, report)
    page.set_default_timeout(JOURNEY_MS)
    try:
        review_id = _run_review(client, contract)
        _finish(client, review_id)

        page.goto((pages / "output.html").as_uri() + "?review=" + review_id)
        page.wait_for_selector("#message-text")
        page.wait_for_timeout(300)
        _no_error(page)

        box = page.locator("#ask-list input[type=checkbox]").first
        if box.count():
            box.uncheck()
            page.wait_for_timeout(200)
            _no_error(page)
            box.check()
            page.wait_for_timeout(200)
            _no_error(page)

        page.fill("#message-text", "Hello, please look at these points.")
        page.click("#to")
        page.wait_for_timeout(300)
        _no_error(page)

        page.click("#tab-report")
        page.click("#save-pdf")
        page.click("#save-pdf-dialog[open] button:has-text('Save PDF')")
        _wait_for_pdf(report, page)
    finally:
        client.close()

    # The rewrite: the fake api, since the saved replies hold no rewrite reply.
    review = _ready()
    fake(
        page,
        {
            "get_review": review,
            "get_review_view": _view(review),
            "restore_text": {"texts": ["New wording"]},
            "rewrite_clause": {
                "result": "rewritten",
                "suggestion": {
                    "clause_id": review["review"]["derived"]["split"][0]["id"],
                    "after": {"text": "New wording", "written_by": "ai"},
                    "affected": ["1"],
                    "levels": [],
                    "state": "checked",
                    "flags": [],
                },
            },
        },
        [],
    )
    page.goto((pages / "review.html").as_uri() + "?review=00000000000000000000000000000001")
    page.wait_for_selector("#list-walk li a")
    page.click("#list-walk li a")
    page.wait_for_selector("#rewrite-clause")
    page.click("#rewrite-clause")
    page.wait_for_selector("#rewrite[open]")
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")
    assert page.inner_text("#rw-after") == "New wording"
