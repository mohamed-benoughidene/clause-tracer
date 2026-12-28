"""Page tests for "Add this clause" on the Missing list (S12D-M3-T5)."""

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
# The words of a failed call in a dialog (ux-copy 4.7, question 7 (d)), by code.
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
AIM_LINE = (
    "The contract doesn't mention this. The AI aims for the preferred level of your playbook."
)
NOT_MISSING_LINE = "The contract mentions this now, so the clause may not be needed."
NOTHING_TO_ADD = (
    "The contract mentions this, so there is nothing to add. Rewrite the clause instead."
)
NOT_READABLE = "The AI service sent a reply that the app couldn't read. Try again."


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    return root


def _view(review: dict[str, Any]) -> dict[str, Any]:
    """The view of the fixture: four positions, one for each of the first four clauses."""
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
            "new_clauses": [],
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


def _open(page: Page, fake: Any, pages_root: Path, table: dict[str, Any]) -> None:
    review = _ready()
    whole: dict[str, Any] = {
        "get_review": review,
        "get_review_view": _view(review),
        "discard_new_clause": {},
    }
    whole.update(table)
    fake(page, whole, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.wait_for_timeout(100)


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _last(page: Page, method: str) -> dict[str, Any] | None:
    found = [call for call in _calls(page) if call["method"] == method]
    return found[-1] if found else None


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


def _ready() -> dict[str, Any]:
    return cast(
        dict[str, Any], json.loads((FIXTURES / "get_review_ready.json").read_text(encoding="utf-8"))
    )


def _missing(position_id: str, topic: str = "Topic 1") -> dict[str, Any]:
    return {"position_id": position_id, "topic": topic, "searches": ["non-compete"]}


def _saved(
    position_id: str = "1",
    text: str = "New clause text",
    state: str = "checked",
    level: str | None = "acceptable",
    flags: list[str] | None = None,
) -> dict[str, Any]:
    """A saved new clause as get_review_view lists it."""
    return {
        "position_id": position_id,
        "topic": "Topic " + position_id,
        "state": state,
        "level": level,
        "text": text,
        "written_by": "ai",
        "instruction": None,
        "flags": flags or [],
    }


def _answer(text: str = "New clause text", state: str = "checked") -> dict[str, Any]:
    """A new clause as the write and edit requests answer it."""
    return {
        "review_id": REVIEW_ID,
        "position_id": "1",
        "schema_version": 1,
        "instruction": None,
        "after": {"text": text, "written_by": "ai"},
        "level": "acceptable",
        "state": state,
        "flags": [],
        "changed_at": "2026-12-26T10:00:00+00:00",
    }


def _open_missing(
    page: Page,
    fake: Any,
    pages_root: Path,
    missing: list[dict[str, Any]] | None = None,
    new_clauses: list[dict[str, Any]] | None = None,
    table: dict[str, Any] | None = None,
) -> None:
    view = _view(_ready())
    view["view"]["missing"] = [_missing("1")] if missing is None else missing
    view["view"]["new_clauses"] = new_clauses or []
    whole: dict[str, Any] = {"get_review_view": view}
    whole.update(table or {})
    _open(page, fake, pages_root, whole)
    page.click("#tab-button-missing")
    page.wait_for_selector("#tab-missing .group-head")


def _row(page: Page, position_id: str) -> Any:
    return page.locator(f"#tab-missing li[data-pid='{position_id}']")


def _add(page: Page, position_id: str = "1") -> None:
    _row(page, position_id).locator("button", has_text="Add this clause").click()
    page.wait_for_selector("#rewrite[open]")


def test_add_button_only_for_points_whose_missing_level_is_not_preferred(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_missing(page, fake, pages_root, missing=[_missing("1"), _missing("4", "Topic 4")])

    assert _row(page, "1").locator("button", has_text="Add this clause").count() == 1
    assert _row(page, "4").locator("button", has_text="Add this clause").count() == 0


def test_the_dialog_has_the_new_clause_title_and_aim_and_no_before_side(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_missing(page, fake, pages_root)
    _add(page)

    assert page.inner_text("#rewrite-t") == "Add a clause: Topic 1"
    assert page.inner_text("#rw-aim") == AIM_LINE
    assert page.locator("#rw-before-card").is_hidden()
    assert _last(page, "rewrite_clause") is None
    assert _last(page, "write_new_clause") is None


def test_writing_by_hand_with_no_ai_key_saves_a_clause_that_is_not_rechecked(
    page: Page, fake: Any, pages_root: Path
) -> None:
    mine = {**_answer("My clause", state="not_rechecked"), "level": None}
    table = {
        "restore_text": {"texts": ["My clause"]},
        "edit_new_clause": {"result": "rewritten", "new_clause": mine},
        "use_new_clause": {"new_clause": mine},
    }
    _open_missing(page, fake, pages_root, table=table)
    _add(page)

    page.click("#rw-by-hand")
    page.fill("#rw-text", "My clause")
    page.click("#rewrite-use")
    page.wait_for_selector("#rewrite", state="hidden")

    edit = _last(page, "edit_new_clause")
    assert edit is not None
    assert edit["params"] == {"review_id": REVIEW_ID, "position_id": "1", "text": "My clause"}
    assert _last(page, "write_new_clause") is None
    assert _last(page, "use_new_clause") is not None
    card = _row(page, "1").locator(".sug-card").inner_text()
    assert "My clause" in card
    assert "Not re-checked" in card


def test_an_ai_clause_is_saved_only_when_the_user_takes_it(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {
        "restore_text": {"texts": ["AI clause"]},
        "write_new_clause": {"result": "rewritten", "new_clause": _answer("AI clause")},
        "use_new_clause": {"new_clause": _answer("AI clause")},
    }
    _open_missing(page, fake, pages_root, table=table)
    _add(page)
    page.fill("#rw-instr", "Keep it short")
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    assert _last(page, "use_new_clause") is None
    page.click("#rewrite-use")
    page.wait_for_selector("#rewrite", state="hidden")

    write = _last(page, "write_new_clause")
    assert write is not None
    assert write["params"] == {
        "review_id": REVIEW_ID,
        "position_id": "1",
        "instruction": "Keep it short",
    }
    assert _last(page, "use_new_clause") is not None
    assert "AI clause" in _row(page, "1").locator(".sug-card").inner_text()


def test_a_saved_clause_shows_after_a_reload_and_can_be_removed(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_missing(page, fake, pages_root, new_clauses=[_saved("1", "Kept clause")])
    assert "Kept clause" in _row(page, "1").inner_text()

    page.reload()
    page.wait_for_selector("#list-walk li")
    page.click("#tab-button-missing")
    page.wait_for_selector("#tab-missing .group-head")
    assert "Kept clause" in _row(page, "1").inner_text()

    _row(page, "1").locator("button.remove").click()
    page.wait_for_selector("#remove-sug[open]")
    page.click("#remove-sug-yes")
    page.wait_for_selector("#tab-missing .sug-card", state="detached")

    call = _last(page, "discard_new_clause")
    assert call is not None
    assert call["params"] == {"review_id": REVIEW_ID, "position_id": "1"}


@pytest.mark.parametrize("code", sorted(DIALOG_WORDS))
def test_a_failed_call_shows_the_words_and_keeps_the_instruction(
    page: Page, fake: Any, pages_root: Path, code: str
) -> None:
    table = {"write_new_clause": {"error": {"code": code, "context": {}}}}
    _open_missing(page, fake, pages_root, table=table)
    _add(page)
    page.fill("#rw-instr", "Shorter.")

    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert page.inner_text("#rewrite-error") == DIALOG_WORDS[code]
    assert page.input_value("#rw-instr") == "Shorter."
    assert page.is_visible("#rewrite")


def test_a_refused_clause_shows_its_words(page: Page, fake: Any, pages_root: Path) -> None:
    table = {"write_new_clause": {"result": "not_allowed", "reason": "not_missing_now"}}
    _open_missing(page, fake, pages_root, table=table)
    _add(page)

    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert page.inner_text("#rewrite-error") == NOTHING_TO_ADD


def test_an_unreadable_reply_twice_shows_its_words(page: Page, fake: Any, pages_root: Path) -> None:
    table = {"write_new_clause": {"result": "not_allowed", "reason": "nothing_usable"}}
    _open_missing(page, fake, pages_root, table=table)
    _add(page)

    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-error:not([hidden])")

    assert page.inner_text("#rewrite-error") == NOT_READABLE


def test_closing_a_waiting_write_sends_one_cancel_and_reopening_works(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {
        "write_new_clause": {
            "hold": True,
            "answer": {"result": "rewritten", "new_clause": _answer()},
        },
        "cancel": {"cancelling": True},
    }
    _open_missing(page, fake, pages_root, table=table)
    _add(page)
    page.click("#rewrite-run")
    page.wait_for_function("() => document.getElementById('rewrite-run').disabled")

    page.click("#rewrite-cancel")
    page.wait_for_selector("#rewrite", state="hidden")
    page.wait_for_function("() => window.__fake.calls.some(call => call.method === 'cancel')")
    page.evaluate("() => window.__release()")
    page.wait_for_timeout(200)

    cancels = [call for call in _calls(page) if call["method"] == "cancel"]
    assert cancels == [{"method": "cancel", "params": {"review_id": REVIEW_ID}}]
    assert _last(page, "use_new_clause") is None
    assert _row(page, "1").locator(".sug-card").count() == 0
    assert "error.html" not in page.url

    _add(page)
    assert page.is_enabled("#rewrite-run")


def test_a_write_answered_after_the_dialog_closed_is_dropped(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"cancel": {"cancelling": True}}
    _open_missing(page, fake, pages_root, table=table)
    _add(page)
    _hold(page, "write_new_clause")
    page.click("#rewrite-run")
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'write_new_clause')")

    page.keyboard.press("Escape")
    page.wait_for_selector("#rewrite", state="hidden")
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'cancel')")
    _release(page, {"ok": True, "result": {"result": "rewritten", "new_clause": _answer()}})
    page.wait_for_timeout(200)

    assert _last(page, "use_new_clause") is None
    assert _row(page, "1").locator(".sug-card").count() == 0


def test_saved_names_are_restored_and_hostile_text_stays_text(
    page: Page, fake: Any, pages_root: Path
) -> None:
    hostile = "<img src=x onerror=window.hit=1><script>window.hit=1</script>"
    table = {"restore_text": {"texts": [hostile]}}
    _open_missing(page, fake, pages_root, new_clauses=[_saved("1", hostile)], table=table)

    assert page.evaluate("() => window.hit") is None
    assert page.locator("#tab-missing img").count() == 0
    assert hostile in _row(page, "1").inner_text()


def test_a_saved_clause_shows_its_restored_names(page: Page, fake: Any, pages_root: Path) -> None:
    table = {"restore_text": {"texts": ["Zebulon Quillfeather clause"]}}
    _open_missing(page, fake, pages_root, new_clauses=[_saved("1", "Party 1 clause")], table=table)

    assert "Zebulon Quillfeather clause" in _row(page, "1").inner_text()
    assert "Party 1 clause" not in _row(page, "1").inner_text()


def test_a_clause_the_contract_now_mentions_says_so(
    page: Page, fake: Any, pages_root: Path
) -> None:
    # The engine's real case: the point is found now, so it is not in the Missing list any more.
    saved = _saved("1", "Old clause", state="unsure", level=None, flags=["not_missing"])
    _open_missing(page, fake, pages_root, missing=[], new_clauses=[saved])

    card = page.locator("#tab-missing .sug-card")
    assert NOT_MISSING_LINE in card.inner_text()
    assert "Unsure" in card.inner_text()


def test_a_saved_clause_outside_the_missing_list_shows_under_it_with_its_topic(
    page: Page, fake: Any, pages_root: Path
) -> None:
    saved = _saved("1", "Kept clause", state="checked", level="acceptable")
    _open_missing(page, fake, pages_root, missing=[_missing("2", "Topic 2")], new_clauses=[saved])

    card = page.locator("#tab-missing .sug-card")
    assert card.count() == 1
    assert card.locator("p").first.inner_text() == "Topic 1"
    assert "Kept clause" in card.inner_text()
    assert "Position 1: Acceptable" in card.inner_text()
    assert card.locator("button.edit").count() == 0


def test_a_clause_outside_the_missing_list_is_shown_and_removed_when_the_list_is_empty(
    page: Page, fake: Any, pages_root: Path
) -> None:
    saved = _saved("1", "Kept clause", state="checked", level="acceptable")
    _open_missing(page, fake, pages_root, missing=[], new_clauses=[saved])

    page.locator("#tab-missing .sug-card button.remove").click()
    page.wait_for_selector("#remove-sug[open]")
    page.click("#remove-sug-yes")
    page.wait_for_selector("#tab-missing .sug-card", state="detached")

    calls = [call for call in _calls(page) if call["method"] == "discard_new_clause"]
    assert calls == [
        {"method": "discard_new_clause", "params": {"review_id": REVIEW_ID, "position_id": "1"}}
    ]


def test_a_saved_clause_with_no_topic_shows_no_topic_line(
    page: Page, fake: Any, pages_root: Path
) -> None:
    saved = {**_saved("1", "Clause without topic", state="not_rechecked", level=None), "topic": ""}
    _open_missing(page, fake, pages_root, missing=[], new_clauses=[saved])

    card = page.locator("#tab-missing .sug-card")
    assert card.locator("p").first.inner_text() == "Clause without topic"
    assert "Not re-checked" in card.inner_text()


def test_a_hostile_topic_and_text_outside_the_list_stay_text(
    page: Page, fake: Any, pages_root: Path
) -> None:
    hostile = "<img src=x onerror=window.hit=1><script>window.hit=1</script>"
    saved = {**_saved("1", hostile, state="checked", level=None), "topic": hostile}
    table = {"restore_text": {"texts": [hostile]}}
    _open_missing(page, fake, pages_root, missing=[], new_clauses=[saved], table=table)

    assert page.evaluate("() => window.hit") is None
    assert page.locator("#tab-missing img").count() == 0
    assert page.locator("#tab-missing .sug-card").inner_text().count(hostile) == 2


def test_edit_waits_for_the_restored_names(page: Page, fake: Any, pages_root: Path) -> None:
    table = {
        "restore_text": {"hold": True, "answer": {"texts": ["Zebulon Quillfeather clause"]}},
    }
    _open_missing(page, fake, pages_root, new_clauses=[_saved("1", "Party 1 clause")], table=table)
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'restore_text')")

    _row(page, "1").locator("button.edit").click()
    page.wait_for_timeout(200)
    assert page.locator("#rewrite").is_hidden()

    page.evaluate("() => window.__release()")
    page.wait_for_selector("#rewrite[open]")
    assert page.input_value("#rw-text") == "Zebulon Quillfeather clause"


def test_a_clause_that_was_not_rechecked_says_so(page: Page, fake: Any, pages_root: Path) -> None:
    saved = _saved("1", "Old clause", state="not_rechecked", level=None)
    _open_missing(page, fake, pages_root, new_clauses=[saved])

    assert "Not re-checked" in _row(page, "1").inner_text()


def test_a_typed_clause_checked_after_close_is_not_saved(
    page: Page, fake: Any, pages_root: Path
) -> None:
    table = {"cancel": {"cancelling": True}}
    _open_missing(page, fake, pages_root, table=table)
    _add(page)
    page.click("#rw-by-hand")
    page.fill("#rw-text", "Typed")
    _hold(page, "edit_new_clause")
    page.click("#rewrite-use")
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'edit_new_clause')")

    page.click("#rewrite-cancel")
    page.wait_for_selector("#rewrite", state="hidden")
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'cancel')")
    _release(page, {"ok": True, "result": {"result": "rewritten", "new_clause": _answer("Typed")}})
    page.wait_for_timeout(200)

    assert _last(page, "use_new_clause") is None


def test_the_dialog_of_a_new_clause_shows_its_level(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """A new clause has one `level` and a `position_id`, not `levels` (S12D-M4-T6)."""
    preferred = {**_answer("AI clause"), "level": "preferred"}
    table = {
        "restore_text": {"texts": ["AI clause"]},
        "write_new_clause": {"result": "rewritten", "new_clause": preferred},
    }
    _open_missing(page, fake, pages_root, table=table)
    _add(page)
    page.click("#rewrite-run")
    page.wait_for_selector("#rewrite-use:not([hidden])")

    assert page.inner_text("#rw-levels") == "Position 1: Preferred"


def test_without_a_before_side_the_after_card_takes_the_full_width(
    page: Page, fake: Any, pages_root: Path
) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    _open_missing(page, fake, pages_root)
    _add(page)

    widths = page.evaluate(
        """() => {
            const after = document.getElementById('rw-after').parentElement;
            const grid = after.parentElement;
            return [after.getBoundingClientRect().width, grid.getBoundingClientRect().width];
        }"""
    )
    assert widths[0] >= widths[1] - 1, widths


def test_a_missing_point_keeps_its_title_above_its_saved_clause(
    page: Page, fake: Any, pages_root: Path
) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    table = {"restore_text": {"texts": ["Party 1 clause"]}}
    _open_missing(page, fake, pages_root, new_clauses=[_saved("1", "Party 1 clause")], table=table)

    title = _row(page, "1").locator(".what")
    card = _row(page, "1").locator(".sug-card")
    row = _row(page, "1")
    title_box = title.bounding_box()
    card_box = card.bounding_box()
    row_box = row.bounding_box()
    assert title_box is not None and card_box is not None and row_box is not None
    assert title_box["height"] > 0
    assert title_box["y"] + title_box["height"] <= card_box["y"] + 1
    assert title_box["width"] >= row_box["width"] * 0.8


def test_a_missing_point_with_the_add_button_keeps_its_title_above_the_button(
    page: Page, fake: Any, pages_root: Path
) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    _open_missing(page, fake, pages_root)

    row = _row(page, "1")
    title_box = row.locator(".what").bounding_box()
    button_box = row.locator("button", has_text="Add this clause").bounding_box()
    row_box = row.bounding_box()
    assert title_box is not None and button_box is not None and row_box is not None
    assert title_box["y"] + title_box["height"] <= button_box["y"] + 1
    assert title_box["width"] >= row_box["width"] * 0.8
