"""Page test for the review banner that says which steps ran in private mode (S12D-M1-T5)."""

from pathlib import Path
from typing import Any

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


def test_banner_names_the_steps_in_each_mode(page: Page, fake: Any) -> None:
    modes = {"read": "on", "match": "off", "extract": "off", "judge": "on", "text": "on"}
    fake(page, _table(modes), [])
    page.goto((PAGES_DIR / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector('[data-state~="mixed-mode"].on')

    text = page.inner_text("#banner-mixed-text")
    assert text == "Mixed: steps 1, 3 and 4 ran in private mode, step 2 didn't."


def test_banner_is_hidden_when_every_step_ran_in_one_mode(page: Page, fake: Any) -> None:
    fake(page, _table({"read": "on", "judge": "on"}), [])
    page.goto((PAGES_DIR / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#review-done:not([hidden])")

    assert page.is_hidden("#banner-mixed")
