"""Page tests for the find box of the review's viewer bar (ux-copy 4.7, S12D-M4-T7, point 1).

Ctrl+F or Cmd+F puts the focus in the box. Typing alone does nothing. Enter goes to the first
clause that holds the words, and each further Enter goes to the next one, starting again after
the last. The match ignores case. With no match, a toast says so and nothing moves.
"""

import json
import shutil
from pathlib import Path
from typing import Any, cast

import pytest
from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
REVIEW_ID = "00000000000000000000000000000001"
NO_MATCH = "No match in this contract"


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    return root


def _ready() -> dict[str, Any]:
    return cast(
        dict[str, Any], json.loads((FIXTURES / "get_review_ready.json").read_text(encoding="utf-8"))
    )


def _clause_texts() -> list[tuple[str, str]]:
    """The id and the text of every clause, in order, as the sheets show them."""
    review = _ready()["review"]["derived"]
    source = review["read"]["text"]
    return [
        (str(clause["id"]), source[clause["span"]["start"] : clause["span"]["end"]])
        for clause in review["split"]
    ]


def _holding(word: str) -> list[str]:
    """The ids of the clauses that hold the word, ignoring case."""
    return [clause_id for clause_id, text in _clause_texts() if word.lower() in text.lower()]


def _view() -> dict[str, Any]:
    levels = ["walk_away", "unsure", "acceptable", "preferred"]
    split = _ready()["review"]["derived"]["split"]
    positions = []
    for index, clause in enumerate(split[:4]):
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
                "evidence": [],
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
            "law_line": {"text": "", "written_by": "code"},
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


def _open(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {"get_review": _ready(), "get_review_view": _view()}, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")


def _focused_clause(page: Page) -> str:
    return str(
        page.evaluate(
            "() => { const hit = document.querySelector('#sheets .clause.focus');"
            " return hit ? hit.dataset.id : ''; }"
        )
    )


def _find_is_focused(page: Page) -> bool:
    return bool(page.evaluate("() => document.activeElement === document.getElementById('find')"))


def _toast_text(page: Page) -> str:
    return str(
        page.evaluate(
            "() => { const toast = document.getElementById('toast');"
            " return toast && !toast.hidden ? toast.textContent : ''; }"
        )
    )


def test_control_f_puts_the_focus_in_the_find_box(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.keyboard.press("Control+f")

    assert _find_is_focused(page)


def test_meta_f_puts_the_focus_in_the_find_box(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.keyboard.press("Meta+f")

    assert _find_is_focused(page)


def test_the_find_box_has_the_prototype_placeholder_and_label(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)

    assert page.get_attribute("#find", "placeholder") == "Find · Ctrl+F"
    assert page.get_attribute("#find", "aria-label") == "Find in contract"


def test_typing_alone_moves_nothing(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.click("#find")
    page.keyboard.type("Developer")
    page.wait_for_timeout(200)

    assert _focused_clause(page) == ""


def test_enter_goes_to_the_first_clause_with_the_words(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)
    page.click("#find")
    page.keyboard.type("Developer")

    page.keyboard.press("Enter")

    assert _focused_clause(page) == _holding("Developer")[0]


def test_each_further_enter_goes_to_the_next_clause(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)
    page.click("#find")
    page.keyboard.type("Developer")
    holding = _holding("Developer")
    assert len(holding) >= 3

    for expected in holding[0:3]:
        page.keyboard.press("Enter")
        assert _focused_clause(page) == expected


def test_enter_after_the_last_clause_starts_again_at_the_first(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)
    page.click("#find")
    page.keyboard.type("Developer")
    holding = _holding("Developer")

    for _ in range(len(holding) + 1):
        page.keyboard.press("Enter")

    assert _focused_clause(page) == holding[0]


def test_only_one_clause_has_the_focus_outline(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.click("#find")
    page.keyboard.type("Developer")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")

    assert page.locator("#sheets .clause.focus").count() == 1


def test_case_does_not_matter(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.click("#find")
    page.keyboard.type("DEVELOPER")

    page.keyboard.press("Enter")

    assert _focused_clause(page) == _holding("Developer")[0]


def test_a_word_with_no_match_moves_nothing_and_says_so(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)
    page.click("#find")
    page.keyboard.type("zzqxnotthere")

    page.keyboard.press("Enter")

    assert _focused_clause(page) == ""
    page.wait_for_function(
        "(text) => { const toast = document.getElementById('toast');"
        " return toast && !toast.hidden && toast.textContent === text; }",
        arg=NO_MATCH,
    )
    assert _toast_text(page) == NO_MATCH


def test_an_empty_box_does_nothing_on_enter(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.click("#find")

    page.keyboard.press("Enter")

    assert _focused_clause(page) == ""
    assert _toast_text(page) == ""


def test_control_f_with_a_dialog_open_does_not_move_focus_to_the_box(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)
    page.evaluate("() => document.getElementById('start-over').showModal()")

    page.keyboard.press("Control+f")

    assert not _find_is_focused(page)
