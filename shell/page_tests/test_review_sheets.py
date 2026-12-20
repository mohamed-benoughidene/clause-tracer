"""Page tests for the sheets of the contract (S12B-M5-T1)."""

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
HOSTILE = "<img src=x onerror=window.hit=1>"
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
    positions = [
        {
            "position_id": str(entry["id"]),
            "topic": entry["topic"],
            "type": "number",
            "level": ["walk_away", "unsure", "acceptable", "preferred"][index % 4],
            "reasons": [],
            "written_by": "code",
            "pencilled": False,
            "clause_ids": [clause["id"]],
            "clause_number": clause.get("number"),
            "evidence": [],
            "panel": [],
            "check": None,
        }
        for index, (entry, clause) in enumerate(
            zip(
                review["review"]["playbook_snapshot"]["positions"],
                review["review"]["derived"]["split"],
                strict=False,
            )
        )
    ]
    groups: dict[str, list[str]] = {
        "walk_away": [],
        "unsure": [],
        "acceptable": [],
        "preferred": [],
    }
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
    review: dict[str, Any] | None = None,
    view: dict[str, Any] | None = None,
) -> None:
    data = _ready() if review is None else review
    table = {"get_review": data, "get_review_view": _view(data) if view is None else view}
    fake(page, table, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#sheets .clause")
    page.wait_for_timeout(100)


def _text(page: Page, selector: str) -> str:
    return cast(str, page.eval_on_selector(selector, "element => element.textContent"))


def test_one_block_per_clause(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    _open(page, fake, pages_root, review)

    assert page.locator("#sheets .clause").count() == len(review["review"]["derived"]["split"])


def test_block_text_is_the_clause_span(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    clause = review["review"]["derived"]["split"][0]
    text = review["review"]["derived"]["read"]["text"]
    _open(page, fake, pages_root, review)

    assert (
        _text(page, "#sheets .clause .text")
        == text[clause["span"]["start"] : clause["span"]["end"]]
    )


def test_clause_id_with_odd_characters_is_safe(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    review["review"]["derived"]["split"][0]["id"] = 'a b"c'
    _open(page, fake, pages_root, review)

    block = page.locator("#sheets .clause[data-id='a b\"c']")
    assert block.count() == 1
    assert block.get_attribute("id") == "c-a_b_c"


def test_pin_sits_on_the_first_evidence_clause(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    view = _view(review)
    first = review["review"]["derived"]["split"][0]["id"]
    view["view"]["positions"][0]["clause_ids"] = [first]
    _open(page, fake, pages_root, review, view)

    pin = page.locator("#c-" + first + " .pin")
    assert pin.count() == 1
    assert pin.get_attribute("data-id") == view["view"]["positions"][0]["position_id"]


def test_walk_away_and_unsure_have_a_wash(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    split = review["review"]["derived"]["split"]
    view = _view(review)
    view["view"]["positions"][0]["clause_ids"] = [split[0]["id"]]
    view["view"]["positions"][0]["level"] = "walk_away"
    view["view"]["positions"][1]["clause_ids"] = [split[1]["id"]]
    view["view"]["positions"][1]["level"] = "unsure"
    _open(page, fake, pages_root, review, view)

    assert page.locator("#c-" + split[0]["id"] + ".wash-walk").count() == 1
    assert page.locator("#c-" + split[1]["id"] + ".wash-unsure").count() == 1


def test_hidden_text_is_marked(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    review["review"]["derived"]["read"]["hidden"] = [
        {"span": {"start": 1, "end": 5}, "reason": "invisible_text", "boxes": []}
    ]
    _open(page, fake, pages_root, review)

    assert page.locator("#sheets .clause mark.hidden-text").count() >= 1


def test_pages_toggle_shows_thumbs(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    assert page.locator("#thumbs").is_hidden()

    page.eval_on_selector("#pages-toggle", "element => element.click()")
    assert page.locator("#thumbs").get_attribute("hidden") is None


def test_bad_review_id_goes_to_the_error_page(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {}, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=nope")
    page.wait_for_url("**/error.html?code=unknown")


def test_hostile_clause_text_stays_text(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    review["review"]["derived"]["read"]["text"] = HOSTILE
    review["review"]["derived"]["split"][0]["span"] = {"start": 0, "end": len(HOSTILE)}
    _open(page, fake, pages_root, review)

    assert page.evaluate("() => window.hit") is None
    assert page.locator("#sheets .clause img").count() == 0
    assert page.locator("#sheets .clause script").count() == 0
