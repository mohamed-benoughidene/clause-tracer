"""Page tests for New review: the parties and Continue (S12B-M3-T6)."""

import shutil
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE.parent / "pages"
PAGE = (PAGES_DIR / "new-review.html").as_uri()
STARTER = {
    "id": "starter-freelancer-v1",
    "name": "Freelancer service agreement",
    "starter": True,
    "customer_id": None,
    "side": "service provider",
    "positions": 11,
}
ROW = {
    "review_id": "00000000000000000000000000000001",
    "name": "Contract",
    "status": "draft",
    "playbook_id": "starter-freelancer-v1",
    "privacy_mode": "on",
    "created_at": "2026-11-16T09:00:00+00:00",
    "last_change": "2026-11-16T09:00:00+00:00",
    "auto_delete_at": "2026-12-16T09:00:00+00:00",
}
CHECK_STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    "<title>Check</title></head><body></body></html>"
)


def _table() -> dict[str, Any]:
    read = {"warnings": [], "tracked_changes": [], "pages": [1]}
    return {
        "check_key": {"has_key": True, "accepted": None},
        "list_playbooks": {"playbooks": [STARTER]},
        "create_draft": {"review_id": ROW["review_id"], "status": "draft", "clauses": 3},
        "get_review": {"review": {"row": ROW, "derived": {"read": read}}},
        "update_draft": {"review_id": ROW["review_id"], "status": "draft", "clauses": 3},
    }


def _open(page: Page, fake: Any, url: str = PAGE) -> None:
    fake(page, _table(), [])
    page.goto(url)
    page.wait_for_selector('[data-state~="no-file"].on')


def _load_file(page: Page) -> None:
    page.click('.dropzone [data-act="pick-file"]')
    page.wait_for_selector('[data-act="continue"]:visible')


def test_continue_sends_parties_and_playbook(page: Page, fake: Any) -> None:
    _open(page, fake)
    _load_file(page)
    # Hold the call, so the page does not leave for the next page before the check.
    page.evaluate(
        """() => {
            const start = window.pywebview.api.call;
            window.__updateParams = null;
            window.pywebview.api.call = (method, params) => {
                if (method !== "update_draft") return start(method, params);
                window.__updateParams = params;
                return new Promise(() => {});
            };
        }"""
    )
    page.fill("#party-name-0", "Zebulon Quillfeather")
    page.fill("#party-address-0", "1 Sample Street")
    page.click('[data-act="continue"]')
    page.wait_for_function("() => window.__updateParams !== null")

    params = page.evaluate("() => window.__updateParams")
    assert params["playbook_id"] == "starter-freelancer-v1"
    assert params["confirm"] is False
    assert params["parties"][0] == {
        "name": "Zebulon Quillfeather",
        "address": "1 Sample Street",
        "yours": True,
    }
    assert params["parties"][1]["yours"] is False


def test_continue_goes_to_contract_check(page: Page, fake: Any, tmp_path: Path) -> None:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "contract-check.html").write_bytes(CHECK_STUB.encode("utf-8"))
    _open(page, fake, (root / "new-review.html").as_uri())
    _load_file(page)
    page.click('[data-act="continue"]')

    page.wait_for_url(lambda url: "contract-check.html?review=" in url)


def test_bad_review_id_in_the_query_is_refused(page: Page, fake: Any) -> None:
    fake(page, _table(), [])
    page.goto(PAGE + "?review=not-a-review-id")

    page.wait_for_url(lambda url: url.endswith("error.html?code=unknown"))


def test_add_party_adds_a_row(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click('[data-act="add-party"]')
    page.fill("#add-name", "Third Party Ltd")
    page.click('[data-act="add-party-ok"]')

    assert page.locator("#party-list .party-block").count() == 3
