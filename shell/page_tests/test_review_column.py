"""Page tests for the label column of the review (S12B-M5-T2)."""

import json
import re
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
                "panel": [],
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


def _open(
    page: Page,
    fake: Any,
    pages_root: Path,
    view: dict[str, Any] | None = None,
    table: dict[str, Any] | None = None,
) -> None:
    review = _ready()
    data = _view(review) if view is None else view
    whole = {"get_review": review, "get_review_view": data}
    whole.update(table or {})
    fake(page, whole, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.wait_for_timeout(100)


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def test_groups_are_in_order(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    ids = cast(
        list[str],
        page.evaluate(
            """() => [...document.querySelectorAll('#tab-labels section.group')]
                .filter(section => section.id !== 'group-read')
                .map(section => section.id)"""
        ),
    )
    assert ids == ["group-walk", "group-unsure", "group-acceptable", "group-preferred"]


def test_group_counts(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["groups"]["walk_away"] = ["1", "2"]
    _open(page, fake, pages_root, view)

    assert page.inner_text("#count-walk") == "2"


def test_pencilled_label_is_dashed_only_when_ai(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][0]["pencilled"] = True
    view["view"]["positions"][0]["written_by"] = "ai"
    _open(page, fake, pages_root, view)

    pencilled = page.locator("#tab-labels li.pencilled")
    assert pencilled.count() == 1
    assert pencilled.first.get_attribute("data-pid") == "1"


def test_checked_row_is_faint(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][1]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": None,
    }
    _open(page, fake, pages_root, view)

    checked = page.locator("#tab-labels li.checked")
    assert checked.count() == 1
    assert checked.first.get_attribute("data-pid") == "2"


def test_pie_and_text(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["checked"] = 2
    _open(page, fake, pages_root, view)

    assert page.inner_text("#checked-text") == "2 of 4 positions checked"
    offset = page.eval_on_selector(
        "#checked-pie .pie-fill", "element => element.style.strokeDashoffset"
    )
    assert float(offset) > 0


def test_next_unchecked_picks_walk_away_first(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][2]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": None,
    }
    _open(page, fake, pages_root, view)

    page.click("#next-unchecked")
    selected = page.eval_on_selector("#tab-labels li.selected", "element => element.dataset.pid")
    assert selected == "1"


def test_all_checked_state(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    for position in view["view"]["positions"]:
        position["check"] = {"decision": "looks_right", "your_label": None, "note": None}
    _open(page, fake, pages_root, view)

    assert not page.locator("#all-checked").is_hidden()
    assert page.locator("#next-unchecked").is_hidden()


def test_unsure_heavy_note(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["unsure_heavy"] = True
    _open(page, fake, pages_root, view)

    assert page.locator('[data-state="unsure-heavy"].on').count() == 1


def test_law_line_text_is_shown_as_text(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["law_line"]["text"] = "<b>England and Wales</b>"
    _open(page, fake, pages_root, view)

    assert page.inner_text("#law-line") == "<b>England and Wales</b>"
    assert page.locator("#law-line b").count() == 0


def test_not_covered_tick_calls_mark_read(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["not_covered"] = [
        {"clause_id": "p1", "clause_type": "Parties", "first_line": "Brightline Studio Ltd"}
    ]
    _open(
        page,
        fake,
        pages_root,
        view,
        {"mark_read": {"status": "ready_to_check", "checked": 0, "total": 4}},
    )

    page.click("#tab-button-grey")
    page.check("#grey-read")
    page.wait_for_timeout(100)
    calls = [call for call in _calls(page) if call["method"] == "mark_read"]
    assert calls and calls[-1]["params"] == {
        "review_id": REVIEW_ID,
        "position_id": "1",
        "read": True,
    }


def test_missing_tab_lists_searches(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["missing"] = [
        {"position_id": "3", "topic": "Late payment fee", "searches": ["late fee", "penalty"]}
    ]
    _open(page, fake, pages_root, view)

    page.click("#tab-button-missing")
    text = page.eval_on_selector("#tab-missing", "element => element.textContent")
    assert "Late payment fee" in text
    assert "late fee" in text and "penalty" in text


def test_read_first_rows(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["read_first"] = {
        "hidden_text": True,
        "hidden_count": 1,
        "unloaded_documents": ["Master Agreement"],
        "unedited_starter": True,
    }
    _open(page, fake, pages_root, view)

    assert page.locator("#read-first li").count() == 3
    assert page.locator('#read-first [data-state="warn-hidden"].on').count() == 1
    assert page.locator('#read-first [data-state="doc-missing"].on').count() == 1
    assert page.locator('#read-first [data-state="warn-starter"].on').count() == 1


def test_no_label_is_made_in_the_page() -> None:
    source = (PAGES_DIR / "js" / "review.js").read_text(encoding="utf-8")
    assert not re.search(r"\blevel\s*=(?!=)", source)


def test_checked_row_is_marked_inked(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][1]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": None,
    }
    _open(page, fake, pages_root, view)

    assert page.locator('#tab-labels li.checked.is-checked[data-pid="2"]').count() == 1
    assert page.locator('#tab-labels li[data-pid="2"] .pin.inked').count() == 1
    assert page.locator('#tab-labels li[data-pid="1"] .pin.inked').count() == 0


def test_read_mark_survives_a_decision(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["read_first"]["hidden_text"] = True
    _open(
        page,
        fake,
        pages_root,
        view,
        {"set_label": {"status": "ready_to_check", "checked": 1, "total": 4}},
    )

    page.click("#read-first li button.btn-ghost")
    assert page.locator("#read-first li.read.is-read").count() == 1
    page.click("#list-walk li a")
    page.click("#detail-body button[data-decision='looks_right']")
    page.wait_for_timeout(300)
    assert page.locator("#read-first li.read.is-read").count() == 1
    assert page.eval_on_selector("#read-first li button.btn-ghost", "e => e.disabled") is True


def test_read_first_row_has_an_icon_and_a_wide_label(
    page: Page, fake: Any, pages_root: Path
) -> None:
    view = _view(_ready())
    view["view"]["read_first"]["unedited_starter"] = True
    _open(page, fake, pages_root, view)

    row = page.locator("#read-first .warn-row")
    assert row.locator("use").first.get_attribute("href") == "#i-book"
    read_button = row.locator("button.btn").bounding_box()
    label = row.locator("button:not(.btn)").bounding_box()
    assert read_button is not None and label is not None
    assert label["width"] > 2 * read_button["width"]


def test_not_covered_row_shows_the_number_once(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["not_covered"] = [
        {"clause_id": "1.1", "clause_type": "Definitions", "first_line": "1.1 In this Agreement"}
    ]
    _open(page, fake, pages_root, view)

    row = str(page.locator("#tab-grey li a").text_content())
    assert row.count("1.1") == 1
    assert "In this Agreement" in row


def test_a_read_mark_comes_from_the_engine_and_goes_to_it(
    page: Page, fake: Any, pages_root: Path
) -> None:
    view = _view(_ready())
    first = view["view"]["read_first"]
    first.update({"hidden_text": True, "hidden_count": 3, "unloaded_documents": ["Master"]})
    first["read"] = [{"warning": "unloaded_document", "name": "Master"}]
    _open(page, fake, pages_root, view)

    rows = page.locator("#read-first li")
    assert rows.filter(has_text="Master not loaded").evaluate("li => li.matches('.is-read')")
    hidden = rows.filter(has_text="3 pieces of hidden text")
    assert not hidden.evaluate("li => li.matches('.is-read')")
    hidden.locator("button.btn-ghost").click()
    page.wait_for_selector("#read-first .is-read >> nth=1")

    sent = [
        c for c in page.evaluate("() => window.__fake.calls") if c["method"] == "mark_warning_read"
    ]
    assert sent[0]["params"] == {"review_id": REVIEW_ID, "warning": "hidden_text"}
