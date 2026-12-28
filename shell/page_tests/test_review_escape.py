"""Page tests for Escape in the review (ux-copy 4.7; design-system "The review column").

S12D-M4-T7, point 2.

Escape in an open label goes back to the list and puts the focus on the row the label came from.
An open dialog or menu closes first, and the label stays open. Escape in the find box only leaves
the box. Escape in the note saves the note, as leaving the field does.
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


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    return root


def _ready() -> dict[str, Any]:
    return cast(
        dict[str, Any], json.loads((FIXTURES / "get_review_ready.json").read_text(encoding="utf-8"))
    )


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


def _open_detail(page: Page, fake: Any, pages_root: Path, position: str) -> None:
    fake(
        page,
        {
            "get_review": _ready(),
            "get_review_view": _view(),
            "set_note": {"status": "ready_to_check", "checked": 0, "total": 4},
        },
        [],
    )
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.click(f'#tab-labels li[data-pid="{position}"] a')
    page.wait_for_selector("#detail-body .detail-card")


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _count(page: Page, method: str) -> int:
    return len([call for call in _calls(page) if call["method"] == method])


def test_escape_goes_back_to_the_list(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "1")

    page.keyboard.press("Escape")

    page.wait_for_function("() => document.getElementById('detail').hidden")
    assert page.is_visible("#side-list")


def test_escape_puts_the_focus_on_the_row_it_came_from(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_detail(page, fake, pages_root, "2")

    page.keyboard.press("Escape")

    page.wait_for_function("() => document.getElementById('detail').hidden")
    focused = page.evaluate("() => document.activeElement && document.activeElement.dataset.detail")
    assert focused == "2"


def test_escape_closes_an_open_dialog_and_keeps_the_label(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_detail(page, fake, pages_root, "1")
    page.evaluate("() => document.getElementById('change').showModal()")

    page.keyboard.press("Escape")

    page.wait_for_function("() => !document.getElementById('change').open")
    assert page.is_visible("#detail")
    assert page.inner_text("#detail-title").startswith("Position 1")


def test_escape_closes_an_open_menu_and_keeps_the_label(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_detail(page, fake, pages_root, "1")
    page.evaluate("() => document.getElementById('detail-back').blur()")
    page.click("#more")
    assert page.is_visible("#review-more")

    page.keyboard.press("Escape")

    page.wait_for_function("() => document.getElementById('review-more').hidden")
    assert page.is_visible("#detail")


def test_escape_in_the_find_box_only_leaves_the_box(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_detail(page, fake, pages_root, "1")
    page.keyboard.press("Control+f")
    assert page.evaluate("() => document.activeElement.id") == "find"

    page.keyboard.press("Escape")

    assert page.is_visible("#detail")
    assert page.evaluate("() => document.activeElement.id") != "find"


def test_escape_in_the_note_saves_the_note(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "1")
    page.click("#detail-body .note-link")
    page.fill("#note", "Kept on Escape")

    page.keyboard.press("Escape")

    page.wait_for_function("() => document.getElementById('detail').hidden")
    page.wait_for_timeout(200)
    saved = [call for call in _calls(page) if call["method"] == "set_note"]
    assert len(saved) == 1
    assert saved[0]["params"]["note"] == "Kept on Escape"


def test_escape_with_no_label_open_does_nothing(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "1")
    page.keyboard.press("Escape")
    page.wait_for_function("() => document.getElementById('detail').hidden")

    page.keyboard.press("Escape")

    assert page.is_visible("#side-list")
    assert _count(page, "set_label") == 0
