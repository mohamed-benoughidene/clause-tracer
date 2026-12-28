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
# The words of a failed call in the dialog (ux-copy, failed AI calls), by code.
DIALOG_WORDS: dict[str, str] = {
    "review_outdated": (
        "The saved results of this review can't be used for a rewrite any more. Run the "
        "review again first. Nothing was sent."
    ),
    "no_key": (
        "No OpenRouter key is saved yet. Add one in Settings, then try again. Nothing was sent."
    ),
    "invalid_api_key": "OpenRouter didn't accept the key. Check it in Settings, then try again.",
    "no_credit": (
        "Your OpenRouter credit ran out, or your key's limit is reached. Add credit or "
        "raise the limit, then try again."
    ),
    "network_unavailable": (
        "The AI service can't be reached. Check your internet connection, then try again."
    ),
    "service_failed": "The AI service has a problem. Try again in a few minutes.",
    "model_timeout": "The AI service took too long to answer. Try again.",
    "rate_limited": "The AI service is busy. Try again in a minute.",
    "no_private_model": "No private-mode model is available right now. Try again later.",
}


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


@pytest.mark.parametrize("code", sorted(DIALOG_WORDS))
def test_a_failed_call_shows_its_words_in_the_dialog(
    page: Page, fake: Any, pages_root: Path, code: str
) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rewrite_message": {"error": {"code": code, "context": {}}}},
    )

    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert page.inner_text("#rewrite-error") == DIALOG_WORDS[code]


def test_closing_a_waiting_message_rewrite_sends_one_cancel(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={
            "rewrite_message": {"hold": True, "answer": {"result": "failed"}},
            "cancel": {"cancelling": True},
        },
    )

    page.click("#rewrite-ai")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'rewrite_message')"
    )
    page.evaluate("() => document.getElementById('rewrite-ai-dialog').close()")
    page.wait_for_function("() => window.__fake.calls.some(call => call.method === 'cancel')")
    # The late answer: it comes after the cancel, and the dialog drops it.
    page.evaluate("() => window.__release()")
    page.wait_for_timeout(200)

    cancels = [call for call in _calls(page) if call["method"] == "cancel"]
    assert cancels == [{"method": "cancel", "params": {"review_id": REVIEW_ID}}]
    assert page.is_hidden("#rewrite-failed")
    assert "error.html" not in page.url


def _answers_in_turn(page: Page, method: str, answers: list[dict[str, Any]]) -> None:
    """Answers each call of `method` with the next of `answers`; the last one repeats."""
    page.evaluate(
        """([method, answers]) => {
          const api = window.pywebview.api;
          const original = api.call;
          api.call = (name, params) => {
            if (name !== method) return original(name, params);
            original(name, params);
            const next = answers.length > 1 ? answers.shift() : answers[0];
            return Promise.resolve({ ok: true, result: next });
          };
        }""",
        [method, answers],
    )


def test_each_confirmation_keeps_the_items_before(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    _answers_in_turn(
        page,
        "rewrite_message",
        [
            {"result": "needs_confirmation", "new_items": [{"text": "Zorblax", "kind": "person"}]},
            {
                "result": "needs_confirmation",
                "new_items": [{"text": "Quillfeather", "kind": "person"}],
            },
            {"result": "rewritten", "before": "Old text", "after": "New text"},
        ],
    )

    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-new:not([hidden])")
    page.click("#rewrite-confirm")
    page.wait_for_function(
        "() => document.getElementById('rewrite-new-text').textContent.includes('Quillfeather')"
    )
    page.click("#rewrite-confirm")
    page.wait_for_function(
        "() => window.__fake.calls.filter(one => one.method === 'rewrite_message').length === 3"
    )

    sent = [call["params"] for call in _calls(page) if call["method"] == "rewrite_message"]
    assert "confirmed" not in sent[0]
    assert sent[1]["confirmed"] == ["Zorblax"]
    assert sent[2]["confirmed"] == ["Zorblax", "Quillfeather"]


def test_a_new_rewrite_after_closing_asks_without_the_old_items(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)
    _answers_in_turn(
        page,
        "rewrite_message",
        [
            {"result": "needs_confirmation", "new_items": [{"text": "Zorblax", "kind": "person"}]},
            {"result": "rewritten", "before": "Old text", "after": "New text"},
        ],
    )
    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-new:not([hidden])")
    page.click("#rewrite-confirm")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    page.evaluate("() => document.getElementById('rewrite-ai-dialog').close()")
    page.click("#rewrite-ai")
    page.wait_for_function(
        "() => window.__fake.calls.filter(one => one.method === 'rewrite_message').length === 3"
    )

    call = _last(page, "rewrite_message")
    assert call is not None
    assert "confirmed" not in call["params"]


def _checking_on(page: Page) -> bool:
    return bool(
        page.evaluate("() => document.getElementById('rewrite-wait').classList.contains('on')")
    )


def test_closing_a_waiting_message_rewrite_clears_the_line_and_reopening_works(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={
            "rewrite_message": {"hold": True, "answer": {"result": "failed"}},
            "cancel": {"cancelling": True},
        },
    )

    page.click("#rewrite-ai")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'rewrite_message')"
    )
    assert _checking_on(page)
    page.evaluate("() => document.getElementById('rewrite-ai-dialog').close()")
    page.wait_for_function(
        "() => !document.getElementById('rewrite-wait').classList.contains('on')"
    )

    page.click("#rewrite-ai")
    page.wait_for_function(
        "() => window.__fake.calls.filter(call => call.method === 'rewrite_message').length === 2"
    )
    page.evaluate("() => window.__release()")
    page.wait_for_function("() => document.getElementById('rewrite-failed').hidden === false")

    cancels = [call for call in _calls(page) if call["method"] == "cancel"]
    assert cancels == [{"method": "cancel", "params": {"review_id": REVIEW_ID}}]
    assert not _checking_on(page)


def test_the_message_keeps_its_line_breaks_in_before_and_after(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {
        "rewrite_message": {
            "result": "rewritten",
            "before": "Old line one\n\nOld line two",
            "after": "New line one\n\nNew line two",
        }
    }
    page.set_viewport_size({"width": 1280, "height": 800})
    _open(page, fake, pages_root, table=table)

    page.click("#rewrite-ai")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    assert page.inner_text("#rewrite-before") == "Old line one\n\nOld line two"
    assert page.inner_text("#rewrite-after") == "New line one\n\nNew line two"
    tops = page.evaluate(
        """() => [
            document.getElementById('rewrite-before').getBoundingClientRect().top,
            document.getElementById('rewrite-after').getBoundingClientRect().top,
        ]"""
    )
    assert abs(tops[0] - tops[1]) <= 1, tops
