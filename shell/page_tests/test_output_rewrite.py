"""Page tests for Output, rewriting the message with the AI (S12B-M6-T2)."""

import shutil
from pathlib import Path
from typing import Any, cast

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE.parent / "pages"
REVIEW_ID = "00000000000000000000000000000001"
STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Next</title></head>'
    "<body></body></html>"
)
SENDING_CLOSED = "Sending to the AI service is not open in this version. Nothing was sent."


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "error.html").write_bytes(STUB.encode("utf-8"))
    return root


def _message() -> dict[str, Any]:
    return {
        "message": {
            "review_id": REVIEW_ID,
            "schema_version": 1,
            "ticks": ["1"],
            "tone": "friendly",
            "to_name": "Sarah Jones",
            "from_name": "Karim Benali",
            "text": {"text": "Hi Sarah,\n\nThanks,\nKarim", "written_by": "code"},
            "original": None,
            "labels_digest": "0" * 64,
            "changed_at": "2026-12-20T10:00:00+00:00",
        },
        "rebuilt": False,
        "items": [
            {
                "key": "1",
                "kind": "label",
                "position_id": "1",
                "clause_id": "c1",
                "clause_number": "1",
                "document": None,
                "topic": "Days until paid",
                "level": "walk_away",
            }
        ],
    }


def _open(page: Page, fake: Any, pages_root: Path, table: dict[str, Any] | None = None) -> None:
    whole: dict[str, Any] = {
        "get_review_view": {"view": {"positions": [], "groups": {}, "checked": 1, "total": 1}},
        "get_message": _message(),
        "build_message": _message(),
        "edit_message": _message(),
        "rewrite_message": {"result": "rewritten", "before": "Old text", "after": "New text"},
    }
    whole.update(table or {})
    fake(page, whole, [])
    page.goto((pages_root / "output.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#message-text")
    page.wait_for_timeout(100)


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _last(page: Page, method: str) -> dict[str, Any] | None:
    found = [call for call in _calls(page) if call["method"] == method]
    return found[-1] if found else None


def test_rewritten_shows_before_and_after(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    assert page.inner_text("#rewrite-before") == "Old text"
    assert page.inner_text("#rewrite-after") == "New text"


def test_use_it_saves_the_after_text(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    page.click("#rewrite-use")
    page.wait_for_timeout(200)

    call = _last(page, "edit_message")
    assert call is not None
    assert call["params"]["text"] == "New text"


def test_not_allowed_shows_words(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rewrite_message": {"result": "not_allowed", "reason": "nothing_to_ask"}},
    )

    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert "Nothing to ask for from your playbook." in page.inner_text("#rewrite-error")


def test_failed_state(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, table={"rewrite_message": {"result": "failed"}})

    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-failed:not([hidden])")

    assert page.inner_text("#rewrite-failed")


def test_a_new_detail_is_named_and_confirmed(page: Page, fake: Any, pages_root: Path) -> None:
    items = [{"text": "Zorblax", "kind": "person"}]
    table = {"rewrite_message": {"result": "needs_confirmation", "new_items": items}}
    _open(page, fake, pages_root, table=table)

    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-new:not([hidden])")
    assert "Zorblax" in page.inner_text("#rewrite-new")
    page.click("#rewrite-confirm")
    page.wait_for_function(
        "() => window.__fake.calls.filter(one => one.method === 'rewrite_message').length === 2"
    )

    calls = page.evaluate("() => window.__fake.calls")
    sent = [call["params"] for call in calls if call["method"] == "rewrite_message"]
    assert "confirmed" not in sent[0]
    assert sent[1]["confirmed"] == ["Zorblax"]


def test_sending_closed_shows_words(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rewrite_message": {"error": {"code": "sending_closed", "context": {}}}},
    )

    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert page.inner_text("#rewrite-error") == SENDING_CLOSED
