"""Page tests for suggestions and Rewrite this clause (S12B-M6-T4)."""

import json
import shutil
from pathlib import Path
from typing import Any, cast

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE.parent / "pages"
FIXTURES = HERE / "fixtures"
REVIEW_ID = "00000000000000000000000000000001"
# The words of a failed call in a dialog (ux-copy, failed AI calls), by code.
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
    return root


def _ready() -> dict[str, Any]:
    return cast(
        dict[str, Any], json.loads((FIXTURES / "get_review_ready.json").read_text(encoding="utf-8"))
    )


def _view(review: dict[str, Any]) -> dict[str, Any]:
    levels = ["walk_away", "unsure", "acceptable", "preferred"]
    split = review["review"]["derived"]["split"]
    positions = []
    for index, clause in enumerate(split[:4]):
        start = clause["span"]["start"]
        positions.append(
            {
                "position_id": str(index + 1),
                "topic": "Topic " + str(index + 1),
                "type": "number",
                "level": levels[index],
                "reasons": [],
                "written_by": "code",
                "pencilled": False,
                "clause_ids": [clause["id"]],
                "clause_number": clause.get("number"),
                "evidence": [{"clause_id": clause["id"], "start": start, "end": start + 5}],
                "panel": [{"part": "lead", "text": "Lead text", "written_by": "code"}],
                "check": None,
            }
        )
    groups: dict[str, list[str]] = {name: [] for name in levels}
    for position in positions:
        groups[position["level"]].append(position["position_id"])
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


def _suggestion(after: str = "New wording", state: str = "checked") -> dict[str, Any]:
    return {
        "review_id": REVIEW_ID,
        "clause_id": "c1",
        "schema_version": 1,
        "instruction": None,
        "after": {"text": after, "written_by": "ai"},
        "affected": ["1"],
        "levels": [],
        "state": state,
        "flags": [] if state != "unsure" else ["scan_failed"],
        "changed_at": "2026-12-20T10:00:00+00:00",
    }


def _rewritten(
    suggestion: dict[str, Any] | None = None, new_items: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    return {
        "result": "rewritten",
        "suggestion": suggestion or _suggestion(),
        "new_items": new_items or [],
    }


def _open(
    page: Page,
    fake: Any,
    pages_root: Path,
    table: dict[str, Any] | None = None,
    review: dict[str, Any] | None = None,
) -> None:
    whole_review = _ready() if review is None else review
    whole: dict[str, Any] = {
        "get_review": whole_review,
        "get_review_view": _view(whole_review),
        "restore_text": {"texts": ["New wording"]},
        "rewrite_clause": _rewritten(),
        "edit_suggestion": _rewritten(),
        "use_suggestion": {"suggestion": _suggestion()},
        "discard_suggestion": {},
    }
    whole.update(table or {})
    fake(page, whole, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.wait_for_timeout(100)


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _last(page: Page, method: str) -> dict[str, Any] | None:
    found = [call for call in _calls(page) if call["method"] == method]
    return found[-1] if found else None


def _open_rewrite(page: Page) -> None:
    page.click("#list-walk li a")
    page.wait_for_selector("#rewrite-clause")
    page.click("#rewrite-clause")
    page.wait_for_selector("#rewrite[open]")


def test_rewrite_lists_the_affected_positions(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    _open_rewrite(page)

    text = page.inner_text("#rw-positions")
    assert "1" in text
    assert "Topic 1" in text


def test_rewrite_sends_instruction(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    _open_rewrite(page)

    page.fill("#rw-instr", "Make it shorter")
    page.click("#rewrite-run")
    page.wait_for_timeout(200)

    call = _last(page, "rewrite_clause")
    assert call is not None
    assert call["params"]["clause_id"] == _ready()["review"]["derived"]["split"][0]["id"]
    assert call["params"]["instruction"] == "Make it shorter"


def test_saved_shows_before_and_after(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    _open_rewrite(page)

    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    assert page.inner_text("#rw-before")
    assert page.locator("#rw-ai-line").is_visible()
    assert page.inner_text("#rw-after") == "New wording"


def test_not_allowed_shows_words(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rewrite_clause": {"result": "not_allowed", "reason": "hidden_text"}},
    )
    _open_rewrite(page)

    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert page.inner_text("#rewrite-error")


def test_unsure_suggestion_shows_the_failed_state(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rewrite_clause": _rewritten(_suggestion(state="unsure"))},
    )
    _open_rewrite(page)

    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-failed.on")

    assert page.locator("#rewrite-unsure").is_visible()
    assert page.locator("#rewrite-use").is_hidden()


def test_cancel_saves_and_removes_nothing(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    page.click("#rewrite-cancel")
    page.wait_for_selector("#rewrite", state="hidden")

    assert _last(page, "use_suggestion") is None
    assert _last(page, "discard_suggestion") is None


@pytest.mark.parametrize("code", sorted(DIALOG_WORDS))
def test_a_failed_call_shows_its_words_and_keeps_the_instruction(
    page: Page, fake: Any, pages_root: Path, code: str
) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rewrite_clause": {"error": {"code": code, "context": {}}}},
    )
    _open_rewrite(page)
    page.fill("#rw-instr", "Shorter.")

    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert page.inner_text("#rewrite-error") == DIALOG_WORDS[code]
    assert page.input_value("#rw-instr") == "Shorter."
    assert page.is_visible("#rewrite")


def test_closing_a_waiting_rewrite_sends_one_cancel_and_drops_the_answer(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={
            "rewrite_clause": {"hold": True, "answer": _rewritten()},
            "cancel": {"cancelling": True},
        },
    )
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_function("() => document.getElementById('rewrite-run').disabled")

    page.click("#rewrite-cancel")
    page.wait_for_selector("#rewrite", state="hidden")
    page.wait_for_function("() => window.__fake.calls.some(call => call.method === 'cancel')")
    # The late answer: it comes after the cancel, and the dialog drops it.
    page.evaluate("() => window.__release()")
    page.wait_for_timeout(200)

    cancels = [call for call in _calls(page) if call["method"] == "cancel"]
    assert cancels == [{"method": "cancel", "params": {"review_id": REVIEW_ID}}]
    assert _last(page, "use_suggestion") is None
    assert page.inner_text("#rw-after") == ""
    assert "error.html" not in page.url


def _with_suggestions(review: dict[str, Any]) -> dict[str, Any]:
    review["review"]["suggestions"] = [
        _suggestion("First new wording"),
        _suggestion("Second new wording"),
    ]
    return review


def _open_suggestions(page: Page) -> None:
    page.click("#more")
    page.click("#menu-suggestions")
    page.wait_for_selector("#suggestions[open]")


def test_suggestions_list(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, review=_with_suggestions(_ready()))
    _open_suggestions(page)

    assert "Suggestions · 2" in page.inner_text("#sug-t")
    assert page.locator("#sug-list .sug-card").count() == 2
    assert "First new wording" in page.inner_text("#sug-list")


def test_remove_asks_then_discards(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, review=_with_suggestions(_ready()))
    _open_suggestions(page)

    page.click("#sug-list .sug-card button.remove")
    page.wait_for_selector("#remove-sug[open]")
    page.click("#remove-sug-yes")
    page.wait_for_timeout(200)

    call = _last(page, "discard_suggestion")
    assert call is not None
    assert call["params"]["clause_id"] == "c1"


def test_missing_tab_has_no_add_clause_button(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.click("#tab-button-missing")
    page.wait_for_timeout(100)

    assert page.locator("#tab-missing button", has_text="Add").count() == 0
    assert page.locator("#add-clause").count() == 0


def test_hostile_suggestion_stays_text(page: Page, fake: Any, pages_root: Path) -> None:
    hostile = "<img src=x onerror=window.hit=1><script>window.hit=1</script>"
    review = _ready()
    review["review"]["suggestions"] = [_suggestion(hostile)]
    _open(
        page,
        fake,
        pages_root,
        table={"restore_text": {"texts": [hostile]}},
        review=review,
    )
    _open_suggestions(page)

    assert page.evaluate("() => window.hit") is None
    assert page.locator("#sug-list img").count() == 0
    assert hostile in page.inner_text("#sug-list")


def _clause_id() -> str:
    return str(_ready()["review"]["derived"]["split"][0]["id"])


def _saved_table() -> dict[str, Any]:
    suggestion = {**_suggestion(), "clause_id": _clause_id()}
    return {
        "rewrite_clause": _rewritten(suggestion),
        "use_suggestion": {"suggestion": suggestion},
    }


def test_saved_rewrite_is_listed(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, table=_saved_table())
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")
    page.click("#rewrite-use")

    _open_suggestions(page)

    assert "Suggestions · 1" in page.inner_text("#sug-t")
    assert "New wording" in page.inner_text("#sug-list")


def test_saved_rewrite_replaces_the_suggestion_of_its_clause(
    page: Page, fake: Any, pages_root: Path
) -> None:
    review = _ready()
    review["review"]["suggestions"] = [{**_suggestion("Old wording"), "clause_id": _clause_id()}]
    _open(page, fake, pages_root, table=_saved_table(), review=review)
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")
    page.click("#rewrite-use")

    _open_suggestions(page)

    assert "Suggestions · 1" in page.inner_text("#sug-t")
    assert "New wording" in page.inner_text("#sug-list")
    assert "Old wording" not in page.inner_text("#sug-list")


def test_write_it_yourself_checks_the_text_and_saves_it(
    page: Page, fake: Any, pages_root: Path
) -> None:
    mine = {**_suggestion("My wording", "not_rechecked"), "clause_id": _clause_id()}
    mine["after"]["written_by"] = "user"
    table = {"edit_suggestion": _rewritten(mine), "use_suggestion": {"suggestion": mine}}
    _open(page, fake, pages_root, table=table)
    _open_rewrite(page)

    page.click("#rw-by-hand")
    assert page.locator("#rewrite-use").is_disabled()
    page.fill("#rw-text", "My wording")
    page.click("#rewrite-use")
    page.wait_for_selector("#rewrite", state="hidden")

    call = _last(page, "edit_suggestion")
    assert call is not None
    assert call["params"]["text"] == "My wording"
    assert _last(page, "rewrite_clause") is None
    _open_suggestions(page)
    assert "Written by you · label is information only · Not re-checked" in page.inner_text(
        "#sug-list"
    )


def test_edit_opens_the_dialog_with_the_wording(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    review["review"]["suggestions"] = [{**_suggestion(), "clause_id": _clause_id()}]
    _open(page, fake, pages_root, review=review)
    _open_suggestions(page)

    page.click("#sug-list .edit")
    page.wait_for_selector("#rewrite[open]")

    assert page.input_value("#rw-text") == "New wording"
    assert page.locator("#rewrite-run").is_hidden()


def test_an_unsure_typed_wording_waits_for_the_user(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"edit_suggestion": _rewritten(_suggestion("Mine", "unsure"))}
    _open(page, fake, pages_root, table=table)
    _open_rewrite(page)
    page.click("#rw-by-hand")
    page.fill("#rw-text", "Mine")

    page.click("#rewrite-use")
    page.wait_for_selector("#rewrite-unsure:not([hidden])")

    assert _last(page, "use_suggestion") is None
    page.click("#rewrite-unsure")
    page.wait_for_selector("#rewrite", state="hidden")
    assert _last(page, "use_suggestion") is not None


def test_suggestion_cards_show_the_real_names(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    review["review"]["suggestions"] = [_suggestion("Party 1 wording")]
    _open(
        page,
        fake,
        pages_root,
        table={"restore_text": {"texts": ["Zebulon Quillfeather wording"]}},
        review=review,
    )

    _open_suggestions(page)

    assert "Zebulon Quillfeather wording" in page.inner_text("#sug-list")
    assert "Party 1 wording" not in page.inner_text("#sug-list")


def test_opening_the_list_twice_does_not_duplicate_cards(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root, review=_with_suggestions(_ready()))
    _open_suggestions(page)
    page.keyboard.press("Escape")
    _open_suggestions(page)

    assert page.locator("#sug-list .sug-card").count() == 2


def test_a_new_detail_in_the_instruction_is_named_and_confirmed(
    page: Page, fake: Any, pages_root: Path
) -> None:
    items = [{"text": "Zorblax", "kind": "person"}]
    table = {"rewrite_clause": {"result": "needs_confirmation", "new_items": items}}
    _open(page, fake, pages_root, table=table)
    _open_rewrite(page)
    page.fill("#rw-instr", "Ask Zorblax")

    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-new:not([hidden])")
    assert page.inner_text("#rewrite-new-text") == (
        "New personal details: Zorblax. If you confirm, the AI gets a placeholder for each one, "
        "never the words themselves."
    )
    page.click("#rewrite-confirm")
    page.wait_for_function(
        "() => window.__fake.calls.filter(one => one.method === 'rewrite_clause').length === 2"
    )

    call = _last(page, "rewrite_clause")
    assert call is not None
    assert call["params"]["confirmed"] == ["Zorblax"]


def test_a_new_detail_in_the_new_wording_is_checked_again(
    page: Page, fake: Any, pages_root: Path
) -> None:
    items = [{"text": "Zorblax", "kind": "person"}]
    table = {"rewrite_clause": _rewritten(_suggestion(state="not_rechecked"), items)}
    _open(page, fake, pages_root, table=table)
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-new:not([hidden])")
    assert page.locator("#rewrite-use").is_visible()

    page.click("#rewrite-confirm")
    page.wait_for_selector("#rewrite-new", state="hidden")

    call = _last(page, "edit_suggestion")
    assert call is not None
    assert call["params"]["confirmed"] == ["Zorblax"]
    assert call["params"]["text"] == "New wording"


def _hold(page: Page, method: str) -> None:
    """Holds the answer of `method` until _release sends it."""
    page.evaluate(
        """(method) => {
          const api = window.pywebview.api;
          const original = api.call;
          api.call = (name, params) => {
            if (name !== method) return original(name, params);
            original(name, params);
            return new Promise(resolve => { window.__release = resolve; });
          };
        }""",
        method,
    )


def _release(page: Page, reply: dict[str, Any]) -> None:
    page.evaluate("(reply) => window.__release(reply)", reply)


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


def _close(page: Page, closing: str) -> None:
    if closing == "escape":
        page.keyboard.press("Escape")
    else:
        page.click("#rewrite-cancel")
    page.wait_for_selector("#rewrite", state="hidden")


@pytest.mark.parametrize("closing", ["escape", "cancel"])
@pytest.mark.parametrize("answer", ["rewritten", "error"])
def test_a_wording_checked_after_the_dialog_closed_is_not_used(
    page: Page, fake: Any, pages_root: Path, closing: str, answer: str
) -> None:
    _open(page, fake, pages_root)
    _open_rewrite(page)
    page.click("#rw-by-hand")
    page.fill("#rw-text", "Typed wording")
    _hold(page, "edit_suggestion")
    page.click("#rewrite-use")
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'edit_suggestion')")

    _close(page, closing)
    if answer == "rewritten":
        _release(page, {"ok": True, "result": _rewritten()})
    else:
        _release(page, {"ok": False, "error": {"code": "unknown", "context": {}}})
    page.wait_for_timeout(200)

    assert _last(page, "use_suggestion") is None
    assert "review.html" in page.url
    # The next rewrite can start: the cancelled one left no button off.
    page.click("#rewrite-clause")
    assert page.locator("#rewrite-run").is_enabled()


def test_a_wording_saved_after_the_dialog_closed_stays_in_the_list(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root, table={"restore_text": {"texts": ["Saved later"]}})
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")
    _hold(page, "use_suggestion")
    page.click("#rewrite-use")
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'use_suggestion')")

    _close(page, "escape")
    saved = {**_suggestion(), "clause_id": _clause_id()}
    _release(page, {"ok": True, "result": {"suggestion": saved}})
    page.wait_for_timeout(200)

    _open_suggestions(page)
    assert "Suggestions · 1" in page.inner_text("#sug-t")
    assert "Saved later" in page.inner_text("#sug-list")


def test_confirm_after_a_regenerate_asks_the_rewrite_again(
    page: Page, fake: Any, pages_root: Path
) -> None:
    items = [{"text": "Zorblax", "kind": "person"}]
    _open(page, fake, pages_root)
    _answers_in_turn(
        page,
        "rewrite_clause",
        [_rewritten(), {"result": "needs_confirmation", "new_items": items}, _rewritten()],
    )
    _open_rewrite(page)
    page.fill("#rw-instr", "Make it shorter")
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-new:not([hidden])")

    page.click("#rewrite-confirm")
    page.wait_for_function(
        "() => window.__fake.calls.filter(one => one.method === 'rewrite_clause').length === 3"
    )

    call = _last(page, "rewrite_clause")
    assert call is not None
    assert call["params"]["instruction"] == "Make it shorter"
    assert call["params"]["confirmed"] == ["Zorblax"]
    assert _last(page, "edit_suggestion") is None


def test_a_refused_regenerate_keeps_use_hidden(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    _answers_in_turn(
        page,
        "rewrite_clause",
        [_rewritten(), {"result": "not_allowed", "reason": "hidden_text"}],
    )
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert page.locator("#rewrite-use").is_hidden()


def test_the_rewrite_dialog_says_checking_only_while_the_call_waits(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={
            "rewrite_clause": {"hold": True, "answer": _rewritten()},
            "cancel": {"cancelling": True},
        },
    )
    _open_rewrite(page)
    assert not _checking_line_on(page, "rewrite-wait")

    page.click("#rewrite-run")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'rewrite_clause')"
    )
    assert _checking_line_on(page, "rewrite-wait")
    assert page.inner_text("#rewrite-wait") == "Checking the rewrite."

    page.evaluate("() => window.__release()")
    page.wait_for_function("() => document.getElementById('rewrite-run').disabled === false")
    assert not _checking_line_on(page, "rewrite-wait")


def test_closing_a_waiting_rewrite_clears_the_line_and_reopening_works(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={
            "rewrite_clause": {"hold": True, "answer": _rewritten()},
            "cancel": {"cancelling": True},
        },
    )
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_function(
        "() => window.__fake.calls.some(call => call.method === 'rewrite_clause')"
    )

    page.click("#rewrite-cancel")
    page.wait_for_selector("#rewrite", state="hidden")
    assert not _checking_line_on(page, "rewrite-wait")

    page.click("#rewrite-clause")
    page.wait_for_selector("#rewrite[open]")
    assert page.is_enabled("#rewrite-run")
    page.click("#rewrite-run")
    page.wait_for_function(
        "() => window.__fake.calls.filter(call => call.method === 'rewrite_clause').length === 2"
    )
    page.evaluate("() => window.__release()")
    page.wait_for_function("() => document.getElementById('rewrite-run').disabled === false")

    cancels = [call for call in _calls(page) if call["method"] == "cancel"]
    assert cancels == [{"method": "cancel", "params": {"review_id": REVIEW_ID}}]
    assert not _checking_line_on(page, "rewrite-wait")
    assert page.inner_text("#rw-after") == "New wording"


def _checking_line_on(page: Page, line_id: str) -> bool:
    return bool(
        page.evaluate("(id) => document.getElementById(id).classList.contains('on')", line_id)
    )


def test_before_and_after_start_at_the_same_top(page: Page, fake: Any, pages_root: Path) -> None:
    """Both cards show their title and then their text from the top (S12D-M4-T6)."""
    page.set_viewport_size({"width": 1280, "height": 800})
    _open(page, fake, pages_root)
    _open_rewrite(page)
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    tops = page.evaluate(
        """() => [
            document.getElementById('rw-before').getBoundingClientRect().top,
            document.getElementById('rw-after').getBoundingClientRect().top,
        ]"""
    )
    assert abs(tops[0] - tops[1]) <= 1, tops
