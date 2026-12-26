"""Page tests for the review banner that says which steps ran in private mode (S12D-M1-T5)."""

from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
REVIEW_ID = "00000000000000000000000000000001"


def _table(private_modes: dict[str, str]) -> dict[str, Any]:
    view = {
        "positions": [],
        "groups": {"walk_away": [], "unsure": [], "acceptable": [], "preferred": []},
        "counts": {"walk_away": 0, "unsure": 0, "acceptable": 0, "preferred": 0},
        "checked": 0,
        "total": 0,
        "unsure_heavy": False,
        "law_line": {"text": "Law", "written_by": "code"},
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
        "private_modes": private_modes,
    }
    review = {
        "row": {"name": "Contract", "status": "done"},
        "derived": {"read": {"text": "A clause", "hidden": []}, "split": []},
    }
    return {"get_review": {"review": review}, "get_review_view": {"view": view}}


def _open(page: Page, fake: Any, table: dict[str, Any]) -> None:
    fake(page, table, [])
    page.goto((PAGES_DIR / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#review-done:not([hidden])")


@pytest.mark.parametrize(
    ("modes", "words"),
    [
        (
            {"match": "on", "extract": "on", "judge": "off", "text": "off", "types": "off"},
            "Mixed: step 2 ran in private mode, steps 3 and 4 didn't.",
        ),
        (
            {"match": "on", "extract": "on", "judge": "on", "text": "off", "types": "off"},
            "Mixed: steps 2 and 3 ran in private mode, step 4 didn't.",
        ),
        (
            {"match": "on", "extract": "off", "judge": "off", "text": "off", "types": "off"},
            "Private mode: On for some steps, off for others",
        ),
        (
            {"match": "on", "extract": "on", "judge": "on", "text": "on", "types": "off"},
            "Private mode: On for some steps, off for others",
        ),
    ],
)
def test_banner_words_for_each_split(
    page: Page, fake: Any, modes: dict[str, str], words: str
) -> None:
    _open(page, fake, _table(modes))
    page.wait_for_selector('[data-state~="mixed-mode"].on')

    assert page.inner_text("#banner-mixed-text") == words


def test_banner_shows_beside_the_playbook_changed_banner(page: Page, fake: Any) -> None:
    table = _table({"match": "on", "extract": "on", "judge": "off", "text": "off", "types": "off"})
    table["get_review_view"]["view"]["banner"] = "playbook_changed"
    _open(page, fake, table)
    page.wait_for_selector('[data-state~="mixed-mode"].on')

    assert page.is_visible('[data-state~="playbook-changed"].on')
    assert page.is_visible("#banner-mixed")


def test_banner_is_hidden_when_every_step_ran_in_one_mode(page: Page, fake: Any) -> None:
    _open(page, fake, _table({"match": "on", "extract": "on", "judge": "on", "text": "on"}))

    assert page.is_hidden("#banner-mixed")
    _open(page, fake, _table({"match": "off", "judge": "off"}))

    assert page.is_hidden("#banner-mixed")
