"""Page tests for the command palette (Ctrl+K) and the review's "Search commands".

S12D-M4-T7, points 3 and 4.

The palette lists only commands the shell has. On a review page the group "Review" acts on that
review; on other pages it is not shown. Every link in the palette opens a page of shell/pages.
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
HOME_STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Next</title></head>'
    "<body></body></html>"
)


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "home.html").write_bytes(HOME_STUB.encode("utf-8"))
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


def _open_review(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {"get_review": _ready(), "get_review_view": _view()}, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")


def _palette_links(page: Page) -> list[dict[str, str]]:
    return cast(
        list[dict[str, str]],
        page.evaluate(
            "() => [...document.querySelectorAll('#palette a')].map(a => ({"
            " text: a.querySelector('span').textContent, href: a.getAttribute('href') || '' }))"
        ),
    )


def _group_names(page: Page) -> list[str]:
    return cast(
        list[str],
        page.evaluate(
            "() => [...document.querySelectorAll('#palette h4')].map(h => h.textContent)"
        ),
    )


def _open_palette(page: Page) -> None:
    page.keyboard.press("Control+k")
    page.wait_for_function("() => document.getElementById('palette').open")


def test_ctrl_k_opens_the_palette_on_a_review(page: Page, fake: Any, pages_root: Path) -> None:
    _open_review(page, fake, pages_root)

    _open_palette(page)

    assert page.evaluate("() => document.getElementById('palette').open")


def test_the_review_group_is_shown_on_a_review(page: Page, fake: Any, pages_root: Path) -> None:
    _open_review(page, fake, pages_root)
    _open_palette(page)

    assert "Review" in _group_names(page)
    texts = [link["text"] for link in _palette_links(page)]
    assert "Next unchecked label" in texts
    assert "Find in contract" in texts
    assert "Suggestions" in texts


def test_output_is_listed_for_this_review_when_its_button_shows(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_review(page, fake, pages_root)
    _open_palette(page)

    output = [link for link in _palette_links(page) if link["text"] == "Output"]
    assert output == [{"text": "Output", "href": "output.html?review=" + REVIEW_ID}]


def test_output_is_not_listed_when_its_button_is_hidden(
    page: Page, fake: Any, pages_root: Path
) -> None:
    review = _ready()
    review["review"]["row"]["status"] = "draft"
    fake(page, {"get_review": review, "get_review_view": _view()}, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    _open_palette(page)

    texts = [link["text"] for link in _palette_links(page)]
    assert "Output" not in texts


def test_the_review_group_is_not_shown_on_help(page: Page, fake: Any, pages_root: Path) -> None:
    fake(page, {}, [])
    page.goto((pages_root / "help.html").as_uri())
    _open_palette(page)

    assert "Review" not in _group_names(page)


def test_no_palette_link_is_a_prototype_page(page: Page, fake: Any, pages_root: Path) -> None:
    _open_review(page, fake, pages_root)
    _open_palette(page)

    hrefs = [link["href"] for link in _palette_links(page)]
    assert "states.html" not in hrefs
    assert not any("prototype" in link["text"].lower() for link in _palette_links(page))


def test_every_palette_link_opens_a_page_that_exists(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_review(page, fake, pages_root)
    _open_palette(page)

    for link in _palette_links(page):
        target = link["href"].split("#")[0].split("?")[0]
        if target == "":
            continue
        assert (pages_root / target).exists(), link


def test_next_unchecked_in_the_palette_opens_a_label(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_review(page, fake, pages_root)
    _open_palette(page)

    page.click("#palette a:has-text('Next unchecked label')")

    page.wait_for_function("() => !document.getElementById('detail').hidden")
    assert page.evaluate("() => document.getElementById('palette').open") is False


def test_find_in_the_palette_focuses_the_find_box(page: Page, fake: Any, pages_root: Path) -> None:
    _open_review(page, fake, pages_root)
    _open_palette(page)

    page.click("#palette a:has-text('Find in contract')")

    page.wait_for_function("() => document.activeElement.id === 'find'")


def test_suggestions_in_the_palette_opens_the_suggestions(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_review(page, fake, pages_root)
    _open_palette(page)

    page.click("#palette a:has-text('Suggestions')")

    page.wait_for_function("() => document.getElementById('suggestions').open")


def test_the_more_actions_menu_opens_search_commands(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_review(page, fake, pages_root)
    page.click("#more")

    page.click("#menu-search-commands")

    page.wait_for_function("() => document.getElementById('palette').open")
    assert page.is_visible("#review-more") is False


def test_the_search_commands_menu_entry_is_the_first_row(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_review(page, fake, pages_root)
    page.click("#more")

    first = page.evaluate("() => document.querySelector('#review-more button').textContent")
    assert first == "Search commands"


def test_try_a_sample_contract_is_listed_and_opens_the_practice(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_review(page, fake, pages_root)
    _open_palette(page)

    hrefs = {link["text"]: link["href"] for link in _palette_links(page)}
    assert hrefs["Try a sample contract"] == "review.html?sample"
