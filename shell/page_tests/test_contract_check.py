"""Page tests for Contract check (S12B-M4-T1)."""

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
PAGE = (PAGES_DIR / "contract-check.html").as_uri()
REVIEW_ID = "00000000000000000000000000000001"
STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Next</title></head>'
    "<body></body></html>"
)


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "privacy-check.html").write_bytes(STUB.encode("utf-8"))
    return root


def _ready() -> dict[str, Any]:
    return cast(
        dict[str, Any], json.loads((FIXTURES / "get_review_ready.json").read_text(encoding="utf-8"))
    )


def _open(
    page: Page,
    fake: Any,
    review: Any = None,
    pages_root: Path | None = None,
) -> None:
    table = {"get_review": _ready() if review is None else review}
    fake(page, table, [])
    base = (pages_root / "contract-check.html").as_uri() if pages_root else PAGE
    page.goto(base + "?review=" + REVIEW_ID)
    page.wait_for_timeout(200)


def _state_on(page: Page, name: str) -> bool:
    return bool(
        page.evaluate(
            f"""() => [...document.querySelectorAll('[data-state]')].some(
                element => element.getAttribute('data-state').split(/\\s+/).includes("{name}")
                    && element.classList.contains("on"))"""
        )
    )


def test_facts_count_clauses_and_pages(page: Page, fake: Any) -> None:
    review = _ready()
    derived = review["review"]["derived"]
    _open(page, fake, review)

    facts = page.inner_text(".facts")
    assert str(len(derived["split"])) in facts
    assert str(len(derived["read"]["pages"])) in facts


def test_tracked_changes_state(page: Page, fake: Any) -> None:
    review = _ready()
    review["review"]["derived"]["read"]["tracked_changes"] = [
        {"earlier": "30 days", "new": "60 days", "author": "Sarah Jones", "span": None}
    ]
    _open(page, fake, review)

    assert _state_on(page, "tracked-changes")
    row = page.inner_text("#tracked-list tr")
    assert "Sarah Jones" in row
    assert "Changed" in row
    assert "30 days" in row and "60 days" in row


def test_unreadable_text_state(page: Page, fake: Any) -> None:
    review = _ready()
    read = review["review"]["derived"]["read"]
    read["undecodable"] = [1]
    review["review"]["unreadable_pages"] = [3]
    _open(page, fake, review)

    assert _state_on(page, "unreadable-text")
    assert "3" in page.inner_text('[data-state="unreadable-text"]')


def _with_unreadable_pages(pages: list[int]) -> dict[str, Any]:
    """A PDF with unreadable letters; the engine names the pages."""
    review = _ready()
    read = review["review"]["derived"]["read"]
    read["undecodable"] = [{"start": 9, "end": 10}]
    review["review"]["unreadable_pages"] = pages
    return review


@pytest.mark.parametrize(
    ("pages", "words"),
    [([3, 4], "pages 3 and 4"), ([2], "page 2"), ([1, 2, 5], "pages 1, 2 and 5")],
)
def test_unreadable_text_names_its_pages(
    page: Page, fake: Any, pages: list[int], words: str
) -> None:
    _open(page, fake, _with_unreadable_pages(pages))

    lines = page.locator('[data-state="unreadable-text"] p').all_inner_texts()
    assert lines == [
        f"Parts of {words} couldn't be read as text. The letters are stored in a way the app "
        "can't decode, so it can't check them.",
        "Any result that rests on those parts will be marked unsure. "
        f"Read {words} yourself before you rely on the review.",
    ]


@pytest.mark.parametrize(
    ("places", "words"),
    [
        ([4], "Found 1 piece of hidden text in {0}:"),
        ([4, 6], "Found 2 pieces of hidden text in {0} and {1}:"),
        ([4, 4, 6], "Found 3 pieces of hidden text in {0} and {1}:"),
        # A Word header or a comment has no place in the clauses, so no clause is named.
        ([4, None], "Found 2 pieces of hidden text:"),
    ],
)
def test_hidden_text_names_its_clauses(
    page: Page, fake: Any, places: list[int | None], words: str
) -> None:
    review = _ready()
    derived = review["review"]["derived"]
    numbered = [clause for clause in derived["split"] if clause["number"]]
    spans = [None if at is None else numbered[at]["span"] for at in places]
    derived["read"]["hidden"] = [
        {
            "span": span and {"start": span["start"] + 5 + n, "end": span["start"] + 6 + n},
            "reason": "tiny_font",
            "boxes": [],
        }
        for n, span in enumerate(spans)
    ]
    _open(page, fake, review)

    names = [numbered[at]["number"] for at in dict.fromkeys(places) if at is not None]
    assert page.locator('[data-state="hidden-text"] .note-s').inner_text() == (
        words.format(*names) + " text a reader can't see. It's kept and marked so you can see it. "
        "Any label that rests on it becomes unsure."
    )


def test_paragraph_split_state(page: Page, fake: Any) -> None:
    review = _ready()
    for clause in review["review"]["derived"]["split"]:
        clause["numbering_source"] = "paragraphs"
    _open(page, fake, review)

    assert _state_on(page, "paragraph-split")


def test_hidden_text_is_marked(page: Page, fake: Any) -> None:
    review = _ready()
    read = review["review"]["derived"]["read"]
    read["hidden"] = [{"span": {"start": 0, "end": 5}, "reason": "white_text", "boxes": []}]
    _open(page, fake, review)

    mark = page.locator("mark.hidden-text").first
    assert mark.is_visible()
    assert mark.inner_text() == read["text"][0:5]


def test_continue_goes_to_privacy_check(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root=pages_root)
    page.click('[data-act="continue"]')

    page.wait_for_url(f"**/privacy-check.html?review={REVIEW_ID}")


def test_bad_review_id_goes_to_the_error_page(page: Page, fake: Any) -> None:
    fake(page, {"get_review": _ready()}, [])
    page.goto(PAGE + "?review=not-an-id")

    page.wait_for_url("**/error.html?code=unknown")


def test_hostile_clause_text_stays_text(page: Page, fake: Any) -> None:
    review = _ready()
    hostile = "<img src=x onerror=window.hit=1>"
    review["review"]["derived"]["read"]["text"] = hostile * 5
    _open(page, fake, review)

    assert page.evaluate("() => window.hit") is None
    assert page.locator(".boxes img").count() == 0
    assert hostile in page.inner_text(".boxes")


def test_overlapping_hidden_spans_do_not_repeat_text(page: Page, fake: Any) -> None:
    review = _ready()
    read = review["review"]["derived"]["read"]
    clause = review["review"]["derived"]["split"][0]
    start = clause["span"]["start"]
    read["hidden"] = [
        {"span": {"start": start, "end": start + 10}, "reason": "white_text", "boxes": []},
        {"span": {"start": start + 5, "end": start + 20}, "reason": "white_text", "boxes": []},
    ]
    _open(page, fake, review)

    paragraph = page.locator(".boxes li.box").first.locator("p.box-text")
    expected = read["text"][clause["span"]["start"] : clause["span"]["end"]]
    assert paragraph.evaluate("el => el.textContent") == expected


def test_printed_number_is_not_shown_twice(page: Page, fake: Any) -> None:
    _open(page, fake, _ready())

    box = page.locator(".boxes li.box").filter(
        has=page.locator(".box-num", has_text=re.compile(r"^1\.1$"))
    )
    assert str(box.locator("p.box-text").text_content()).startswith("In this Agreement")


def test_a_paragraph_split_offers_no_fix(page: Page, fake: Any) -> None:
    review = _ready()
    review["review"]["draft"] = {"cut_boxes": [], "last_fix": None, "kept_rows": []}
    for clause in review["review"]["derived"]["split"]:
        clause["numbering_source"] = "paragraphs"
    _open(page, fake, review)

    assert page.locator(".box-tools").count() == 0
    assert not page.locator("#drag-hint").is_visible()
    assert not page.locator(".keys-hint").is_visible()


def test_the_hint_can_be_dismissed(page: Page, fake: Any) -> None:
    review = _ready()
    review["review"]["draft"] = {"cut_boxes": [], "last_fix": None, "kept_rows": []}
    _open(page, fake, review)
    assert page.locator("#drag-hint").is_visible()

    page.click('[data-act="dismiss-hint"]')

    assert page.locator("#drag-hint").count() == 0
    assert not page.locator('[data-state="cut-box"]').is_visible()


def test_a_review_that_is_no_draft_offers_no_fix(page: Page, fake: Any) -> None:
    _open(page, fake, _ready())

    assert page.locator(".box-tools").count() == 0
    assert not page.locator("#drag-hint").is_visible()
    assert "Merge or split" not in page.inner_text(".side")
