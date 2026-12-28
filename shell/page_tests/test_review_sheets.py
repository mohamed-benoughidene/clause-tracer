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


def test_sheet_pin_opens_the_panel(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    pin = page.locator("#sheets .pin[data-id='1']")
    assert pin.get_attribute("aria-label") == "Label 1: Walk-away, not checked"
    pin.click()
    page.wait_for_selector("#detail-body .detail-card")
    assert page.locator("#detail").is_visible()


def test_the_pin_and_the_row_say_whether_the_label_is_checked(
    page: Page, fake: Any, pages_root: Path
) -> None:
    # ux-copy 4.7, "Pin names".
    view = _view(_ready())
    second = view["view"]["positions"][1]
    second["check"] = {"decision": "correct", "note": None, "changed_level": None}
    _open(page, fake, pages_root, _ready(), view)

    pins = page.locator("#sheets .pin")
    names = pins.evaluate_all("all => all.map(pin => pin.getAttribute('aria-label'))")
    assert names[:2] == ["Label 1: Walk-away, not checked", "Label 2: Unsure, checked"]
    for label, words in (("1", ", not checked"), ("2", ", checked")):
        row = page.locator(f".label-list a[data-detail='{label}']")
        assert row.locator(".visually-hidden").last.text_content() == words


def test_pin_goes_in_the_slot_and_text_stays_wide(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    view = _view(review)
    pinned = {position["clause_ids"][0] for position in view["view"]["positions"]}
    bare = next(
        clause["id"]
        for clause in review["review"]["derived"]["split"]
        if clause["id"] not in pinned
    )
    _open(page, fake, pages_root, review, view)

    assert page.locator(f"[id='c-{bare}'] > .slot").count() == 1
    assert page.locator(f"[id='c-{bare}'] > .slot > .pin").count() == 0
    width = page.eval_on_selector(
        f"[id='c-{bare}'] .text", "element => element.getBoundingClientRect().width"
    )
    assert width > 200


def test_two_pins_on_one_clause_share_the_slot(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    first = review["review"]["derived"]["split"][0]["id"]
    view = _view(review)
    view["view"]["positions"][0]["clause_ids"] = [first]
    view["view"]["positions"][1]["clause_ids"] = [first]
    _open(page, fake, pages_root, review, view)

    assert page.locator(f"[id='c-{first}'] > .slot > .pin").count() == 2
    width = page.eval_on_selector(
        f"[id='c-{first}'] .text", "element => element.getBoundingClientRect().width"
    )
    assert width > 200


def test_walk_away_wins_over_unsure_on_one_block(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    first = review["review"]["derived"]["split"][0]["id"]
    view = _view(review)
    view["view"]["positions"][0]["clause_ids"] = [first]
    view["view"]["positions"][1]["clause_ids"] = [first]
    _open(page, fake, pages_root, review, view)

    block = page.locator("#c-" + first)
    classes = str(block.get_attribute("class")).split()
    assert classes.count("walk") == 1
    assert "unsure" not in classes
    assert classes.count("wash-unsure") == 1


def test_sheets_and_washes_have_prototype_classes(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    split = review["review"]["derived"]["split"]
    view = _view(review)
    view["view"]["positions"][0]["clause_ids"] = [split[0]["id"]]
    view["view"]["positions"][0]["level"] = "walk_away"
    view["view"]["positions"][1]["clause_ids"] = [split[1]["id"]]
    view["view"]["positions"][1]["level"] = "unsure"
    _open(page, fake, pages_root, review, view)

    assert page.locator("#sheets section.page.sheet").count() >= 1
    assert page.locator("#c-" + split[0]["id"] + ".wash-walk.walk").count() == 1
    assert page.locator("#c-" + split[1]["id"] + ".wash-unsure.unsure").count() == 1


def test_zoom_button_sets_the_zoom_class(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.click("#zoom-btn")
    assert page.locator("#sheets.zoom-125").count() == 1
    assert page.eval_on_selector(".sheet", "element => getComputedStyle(element).zoom") == "1.25"
    page.click("#zoom-btn")
    assert page.locator("#sheets.zoom-150").count() == 1
    assert page.eval_on_selector(".sheet", "element => getComputedStyle(element).zoom") == "1.5"


def test_checked_position_pin_is_inked_after_a_refresh(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)
    page.evaluate(
        """() => {
            const api = window.pywebview.api;
            const start = api.call;
            api.call = (method, params) => {
                if (method === "set_label") {
                    return Promise.resolve({
                        ok: true,
                        result: { status: "ready_to_check", checked: 1, total: 4 },
                    });
                }
                if (method !== "get_review_view") return start(method, params);
                return start(method, params).then(answer => {
                    answer.result.view.positions[0].check =
                        { decision: "looks_right", your_label: null, note: null };
                    return answer;
                });
            };
        }"""
    )
    page.click("#sheets .pin[data-id='1']")
    page.wait_for_selector("#detail-body .detail-card")
    page.click("#detail-body button[data-decision='looks_right']")
    page.wait_for_timeout(300)
    assert page.locator("#sheets .pin[data-id='1'].inked").count() == 1


def test_no_review_query_goes_to_the_error_page(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {}, [])
    page.goto((pages_root / "review.html").as_uri())
    page.wait_for_url("**/error.html?code=unknown")


def test_printed_number_is_not_shown_twice(page: Page, fake: Any, pages_root: Path) -> None:
    review = _ready()
    split = review["review"]["derived"]["split"]
    _open(page, fake, pages_root, review)

    numbered = next(clause for clause in split if clause["number"] == "1.1")
    block = page.locator("#c-1\\.1")
    assert block.locator(".num").text_content() == numbered["number"]
    assert str(block.locator(".text").text_content()).startswith("In this Agreement")


def test_number_with_a_full_stop_is_not_shown_twice(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)

    text = page.locator("#c-1 .text").text_content()
    assert str(text).startswith("Definitions and interpretation")
