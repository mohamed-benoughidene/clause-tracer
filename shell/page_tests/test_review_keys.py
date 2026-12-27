"""Page tests for the review keys of ux-copy 4.15: ] and [ for the next and the previous label,
1, 2 and 3 for the three answers of a walk-away or unsure label (S12D-M4-T7, point 2).

The keys do nothing while the user types in a field, while a dialog is open, with a
modifier held, or when no label is open (ux-copy 4.15 says nothing about that case).
"""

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
STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Next</title></head>'
    "<body></body></html>"
)


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "home.html").write_bytes(STUB.encode("utf-8"))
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
                "panel": [
                    {"part": "lead", "text": "Lead text", "written_by": "code"},
                    {"part": "source_line", "text": "Source line", "written_by": "code"},
                    {"part": "what_to_check", "text": "Check this", "written_by": "code"},
                ],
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


def _open(page: Page, fake: Any, pages_root: Path) -> None:
    whole = {"get_review": _ready(), "get_review_view": _view(_ready())}
    fake(page, whole, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.click("#list-walk li a")
    page.wait_for_selector("#detail-body .detail-card")


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _last(page: Page, method: str) -> dict[str, Any] | None:
    found = [call for call in _calls(page) if call["method"] == method]
    return found[-1] if found else None


def _position_open(page: Page) -> str:
    return page.locator("#tab-labels li.selected").get_attribute("data-pid") or ""


def _open_detail(page: Page, fake: Any, pages_root: Path, position: str) -> None:
    whole = {
        "get_review": _ready(),
        "get_review_view": _view(_ready()),
        "set_label": {"status": "ready_to_check", "checked": 1, "total": 4},
    }
    fake(page, whole, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.click(f'#tab-labels li[data-pid="{position}"] a')
    page.wait_for_function(
        "(id) => document.getElementById('detail-title').textContent.includes('Position ' + id)",
        arg=position,
    )
    page.wait_for_selector("#detail-body .detail-card")


def _call_count(page: Page, method: str) -> int:
    return len([call for call in _calls(page) if call["method"] == method])


def test_right_bracket_goes_to_the_next_label(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "1")

    page.keyboard.press("]")

    page.wait_for_function(
        "() => document.getElementById('detail-title').textContent.includes('Position 2')"
    )
    assert _position_open(page) == "2"


def test_left_bracket_goes_to_the_previous_label(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "2")

    page.keyboard.press("[")

    page.wait_for_function(
        "() => document.getElementById('detail-title').textContent.includes('Position 1')"
    )
    assert _position_open(page) == "1"


def test_right_bracket_on_the_last_label_does_nothing(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_detail(page, fake, pages_root, "4")

    page.keyboard.press("]")

    assert page.inner_text("#detail-title").startswith("Position 4")


def test_left_bracket_on_the_first_label_does_nothing(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_detail(page, fake, pages_root, "1")

    page.keyboard.press("[")

    assert page.inner_text("#detail-title").startswith("Position 1")


def test_brackets_with_no_label_open_do_nothing(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.click("#detail-back")

    page.keyboard.press("]")
    page.keyboard.press("[")

    assert page.is_visible("#detail") is False
    assert _call_count(page, "set_label") == 0


def test_digit_one_says_looks_right_on_a_walk_away(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "1")

    page.keyboard.press("1")

    page.wait_for_timeout(200)
    assert "review.html" in page.url
    call = _last(page, "set_label")
    assert call is not None
    assert call["params"]["decision"] == "looks_right"
    assert call["params"]["position_id"] == "1"


def test_digit_two_opens_change_it_on_an_unsure(page: Page, fake: Any, pages_root: Path) -> None:
    # ux-copy 4.7, Decision (unsure): 1 asks about it, 2 opens Change it, 3 doesn't matter.
    _open_detail(page, fake, pages_root, "2")

    page.keyboard.press("2")

    page.wait_for_timeout(200)
    assert "review.html" in page.url
    assert _last(page, "set_label") is None
    assert page.is_visible("#change")


def test_digit_three_says_does_not_matter_on_an_unsure(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_detail(page, fake, pages_root, "2")

    page.keyboard.press("3")

    page.wait_for_timeout(200)
    assert "review.html" in page.url
    call = _last(page, "set_label")
    assert call is not None
    assert call["params"]["decision"] == "does_not_matter"


def test_digits_do_nothing_on_an_acceptable_label(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "3")

    page.keyboard.press("1")
    page.keyboard.press("2")
    page.keyboard.press("3")

    page.wait_for_timeout(200)
    assert _call_count(page, "set_label") == 0


def test_digits_do_nothing_with_no_label_open(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.click("#detail-back")

    page.keyboard.press("1")

    page.wait_for_timeout(200)
    assert _call_count(page, "set_label") == 0


def test_digits_do_nothing_while_typing_in_the_note(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_detail(page, fake, pages_root, "1")

    page.click("#detail-body .note-link")
    page.click("#note")
    page.keyboard.press("1")

    page.wait_for_timeout(200)
    assert _call_count(page, "set_label") == 0
    assert page.input_value("#note").endswith("1")


def test_keys_do_nothing_while_a_dialog_is_open(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "1")
    page.evaluate("() => document.getElementById('change').showModal()")

    page.keyboard.press("1")
    page.keyboard.press("]")

    page.wait_for_timeout(200)
    assert _call_count(page, "set_label") == 0
    assert page.inner_text("#detail-title").startswith("Position 1")


def test_keys_with_a_modifier_do_nothing(page: Page, fake: Any, pages_root: Path) -> None:
    _open_detail(page, fake, pages_root, "1")

    page.keyboard.press("Control+1")
    page.keyboard.press("Control+]")

    page.wait_for_timeout(200)
    assert _call_count(page, "set_label") == 0
    assert page.inner_text("#detail-title").startswith("Position 1")
