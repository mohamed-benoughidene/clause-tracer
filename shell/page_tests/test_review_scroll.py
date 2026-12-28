"""An opened label brings its clause into view and outlines it (Spec 4.4, S12D-M4-T7)."""

import json
import shutil
import sys
from pathlib import Path
from typing import Any, Final

import pytest
from playwright.sync_api import Page

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_review_panel import HOLD_SCRIPT, PAGES_DIR, _ready, _view  # noqa: E402

REVIEW_ID: Final = "00000000000000000000000000000001"
# How much of the clause's first line a person can see, or null when the clause is out of view.
IN_SIGHT: Final = """id => {
  const text = document.querySelector("#" + CSS.escape("c-" + id) + " .text");
  const box = text.getClientRects()[0];
  const top = document.elementFromPoint(box.left + 4, box.top + Math.min(8, box.height / 2));
  return top !== null && text.contains(top);
}"""
OUTLINED: Final = (
    "() => [...document.querySelectorAll('#sheets .clause.focus')].map(one => one.id.slice(2))"
)


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    return root


def _far_apart() -> tuple[dict[str, Any], list[str]]:
    """Four labels: on a late clause, on the first one, on the last one, and on no clause."""
    review = _ready()
    split = review["review"]["derived"]["split"]
    clauses = [split[-8], split[0], split[-1]]
    view = _view(review)
    for position, clause in zip(view["view"]["positions"], clauses, strict=False):
        position["clause_ids"] = [clause["id"]]
        position["evidence"] = []
    view["view"]["positions"][3]["clause_ids"] = []
    view["view"]["positions"][3]["evidence"] = []
    return view, [clause["id"] for clause in clauses]


def _open_page(
    page: Page, fake: Any, pages_root: Path, view: dict[str, Any], width: int = 1280
) -> None:
    page.set_viewport_size({"width": width, "height": 600})
    table = {
        "get_review": _ready(),
        "get_review_view": view,
        "set_label": {"status": "ready_to_check", "checked": 1, "total": 4},
    }
    fake(page, table, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")


def _open_label(page: Page, label: str) -> None:
    page.click(f"#side-list a[data-detail='{label}']")
    page.wait_for_selector("#detail-body .detail-card")


def test_an_opened_label_shows_its_clause_and_outlines_it(
    page: Page, fake: Any, pages_root: Path
) -> None:
    view, clauses = _far_apart()
    _open_page(page, fake, pages_root, view)
    assert not page.evaluate(IN_SIGHT, clauses[0])

    _open_label(page, "1")

    assert page.evaluate(OUTLINED) == [clauses[0]]
    assert page.evaluate(IN_SIGHT, clauses[0])


def test_the_next_unchecked_label_shows_its_clause(page: Page, fake: Any, pages_root: Path) -> None:
    view, clauses = _far_apart()
    # The first label is checked, so the next unchecked one is label 2, on the first clause.
    view["view"]["positions"][0]["check"] = {"decision": "ask", "your_label": None, "note": None}
    _open_page(page, fake, pages_root, view)
    _open_label(page, "1")

    page.click("#detail-next")
    page.wait_for_selector("#detail-title:has-text('Position 2')")

    assert page.evaluate(OUTLINED) == [clauses[1]]
    assert page.evaluate(IN_SIGHT, clauses[1])


def test_a_decision_shows_the_clause_of_the_next_label(
    page: Page, fake: Any, pages_root: Path
) -> None:
    view, clauses = _far_apart()
    _open_page(page, fake, pages_root, view)
    _open_label(page, "1")
    after = json.loads(json.dumps(view))
    after["view"]["positions"][0]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": None,
    }
    page.evaluate(HOLD_SCRIPT, {"after": after["view"], "holdCalls": []})

    page.click("#detail-body button[data-decision='looks_right']")
    page.wait_for_selector("#detail-title:has-text('Position 2')")

    assert page.evaluate(OUTLINED) == [clauses[1]]
    assert page.evaluate(IN_SIGHT, clauses[1])


def test_a_label_with_no_clause_does_not_scroll(page: Page, fake: Any, pages_root: Path) -> None:
    view, clauses = _far_apart()
    _open_page(page, fake, pages_root, view)
    _open_label(page, "1")
    page.click("#detail-back")
    before = page.evaluate("() => document.querySelector('.viewer').scrollTop")

    _open_label(page, "4")

    assert page.evaluate("() => document.querySelector('.viewer').scrollTop") == before > 0
    # The outline of the label before would point at the wrong clause.
    assert page.evaluate(OUTLINED) == []
    assert page.evaluate(IN_SIGHT, clauses[0])


@pytest.mark.parametrize("label", ["1", "2"])
def test_in_one_column_the_label_stays_in_view(
    page: Page, fake: Any, pages_root: Path, label: str
) -> None:
    # The contract lies above the labels in a narrow window, so the page shows the detail.
    view, clauses = _far_apart()
    _open_page(page, fake, pages_root, view, width=900)

    _open_label(page, label)

    assert page.evaluate(OUTLINED) == [clauses[int(label) - 1]]
    top = page.evaluate("() => document.getElementById('detail').getBoundingClientRect().top")
    assert -20 <= top < 300
