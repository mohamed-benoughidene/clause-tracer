"""Page tests for Done, Re-run and Start over (S12B-M5-T4)."""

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
    for name in ("home.html", "running.html", "output.html"):
        (root / name).write_bytes(STUB.encode("utf-8"))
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
    status: str = "ready_to_check",
    view: dict[str, Any] | None = None,
    table: dict[str, Any] | None = None,
) -> None:
    review = _ready()
    review["review"]["row"]["status"] = status
    data = _view(review) if view is None else view
    whole = {"get_review": review, "get_review_view": data}
    whole.update(table or {})
    fake(page, whole, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.wait_for_timeout(100)


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _last(page: Page, method: str) -> dict[str, Any] | None:
    found = [call for call in _calls(page) if call["method"] == method]
    return found[-1] if found else None


def _record(page: Page) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    # A name of its own: fake_api.js also calls window.__record with the method name only.
    page.expose_function(
        "__record_call",
        lambda method, params=None: records.append({"method": method, "params": params}),
    )
    page.evaluate(
        """() => {
            const api = window.pywebview.api;
            const start = api.call;
            api.call = (method, params) => {
                window.__record_call(method, params);
                return start(method, params);
            };
        }"""
    )
    return records


def test_done_status_shows_output_button(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, status="done")

    assert page.locator("#output-button").is_visible()
    assert page.get_attribute("#output-button", "href") == "output.html?review=" + REVIEW_ID


def test_ready_to_check_shows_output_button(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, status="ready_to_check")

    assert page.locator("#output-button").is_visible()
    assert page.get_attribute("#output-button", "href") == "output.html?review=" + REVIEW_ID


def test_running_review_hides_output_button(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, status="running")

    assert page.locator("#output-button").is_hidden()


def test_undo_keeps_output_button(page: Page, fake: Any, pages_root: Path) -> None:
    """Output is shown for a review that is ready to check, so an undo keeps it (S12D-M4-T6)."""
    _open(
        page,
        fake,
        pages_root,
        status="done",
        table={"undo_label": {"status": "ready_to_check", "checked": 0, "total": 4}},
    )
    page.click("#list-walk li a")
    page.wait_for_selector("#change-undo")

    page.click("#change-undo")
    page.wait_for_timeout(300)
    assert page.locator("#output-button").is_visible()


def test_rerun_asks_then_calls(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, table={"rerun_review": {}})
    records = _record(page)

    page.click("#more")
    page.click("#menu-rerun")
    assert page.locator("#rerun").is_visible()
    page.click("#rerun-yes")
    page.wait_for_timeout(300)
    calls = [record for record in records if record["method"] == "rerun_review"]
    assert calls
    assert calls[-1]["params"] == {"review_id": REVIEW_ID}


def test_rerun_goes_to_running_with_saved_position(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, table={"rerun_review": {}})

    page.click("#more")
    page.click("#menu-rerun")
    page.click("#rerun-yes")
    page.wait_for_url("**/running.html?review=" + REVIEW_ID + "&after=0")


def test_rerun_refused_while_running_shows_words(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rerun_review": {"error": {"code": "review_running", "context": {}}}},
    )

    page.click("#more")
    page.click("#menu-rerun")
    page.click("#rerun-yes")
    page.wait_for_selector("#rerun-error:not([hidden])")
    assert "running now" in page.inner_text("#rerun-error")


def test_the_rerun_dialog_has_the_words_of_the_deck(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """ux-copy 4.7, "Re-run", without "asks again which party is yours": it does not ask yet."""
    _open(page, fake, pages_root)
    page.click("#more")
    page.click("#menu-rerun")

    dialog = page.get_by_role("dialog", name="Re-run this review?")
    assert dialog.locator("p").first.inner_text() == (
        "Uses your playbook as it is now and keeps your privacy check. "
        "Labels and notes stay for positions whose levels didn't change."
    )
    assert dialog.get_by_role("button").all_inner_texts() == ["Cancel", "Re-run"]


def test_start_over_makes_a_new_review_and_keeps_this_one(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """The words of ux-copy 4.7, "Start over": nothing is lost, and New review opens."""
    (pages_root / "new-review.html").write_bytes(STUB.encode("utf-8"))
    _open(page, fake, pages_root, table={"start_over": {"hold": True, "answer": {}}})
    records = _record(page)

    page.click("#more")
    page.click("#menu-start-over")
    dialog = page.get_by_role("dialog", name="Start over with this contract?")
    words = (
        "Makes a new review from the same file. This review stays in your list, so nothing is lost."
    )
    assert dialog.locator("p").inner_text() == words
    assert dialog.get_by_role("button", name="Cancel").is_visible()
    button = dialog.get_by_role("button", name="Start over")
    button.click()
    # A second click while the first one works must not make a second review.
    assert button.is_disabled()
    page.evaluate("() => window.__release()")
    page.wait_for_url("**/new-review.html?review=*")

    asked = [record for record in records if record["method"] in ("start_over", "delete_review")]
    new_id = page.url.rsplit("=", 1)[-1]
    assert [one["method"] for one in asked] == ["start_over"]
    assert asked[0]["params"] == {"review_id": REVIEW_ID, "new_review_id": new_id}
    assert re.fullmatch("[0-9a-f]{32}", new_id) and new_id != REVIEW_ID


def test_a_failed_start_over_leaves_a_button_that_works(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """The error page opens. Its "Try again" goes back, and can show this page as it was left."""
    error = {"code": "storage_corrupt", "context": {}}
    _open(page, fake, pages_root, table={"start_over": {"hold": True, "error": error}})
    page.click("#more")
    page.click("#menu-start-over")
    page.click("#start-over-yes")
    assert page.locator("#start-over-yes").is_disabled()
    page.evaluate("""() => {
        window.addEventListener("pagehide", () => {
          const button = document.getElementById("start-over-yes");
          sessionStorage.setItem("left-disabled", String(button.disabled));
        });
        window.__release();
      }""")
    page.wait_for_url("**/error.html?code=storage_corrupt")

    assert page.evaluate("() => sessionStorage.getItem('left-disabled')") == "false"


def test_banner_null_shows_none(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    assert page.locator("#banner-playbook-changed.on").count() == 0


def test_playbook_changed_banner_shows(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["banner"] = "playbook_changed"
    _open(page, fake, pages_root, view=view)

    assert page.locator("#banner-playbook-changed.on").count() == 1


def _all_checked(read: bool) -> dict[str, Any]:
    view = _view(_ready())
    for position in view["view"]["positions"]:
        position["check"] = {"decision": "looks_right", "your_label": None, "note": None}
    view["view"]["not_covered_read"] = read
    return view


def test_playbook_changed_banner_is_visible(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["banner"] = "playbook_changed"
    _open(page, fake, pages_root, view=view)

    assert page.locator("#banner-playbook-changed").is_visible()


def test_no_banner_is_not_visible(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    assert not page.locator("#banner-playbook-changed").is_visible()


def test_rerun_without_a_key_shows_the_words(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rerun_review": {"error": {"code": "no_key", "context": {}}}},
    )

    page.click("#more")
    page.click("#menu-rerun")
    page.click("#rerun-yes")
    page.wait_for_selector("#rerun-error:not([hidden])")
    text = page.eval_on_selector("#rerun-error", "element => element.textContent")
    assert text == (
        "No OpenRouter key is saved yet. Add one in Settings, then try again. Nothing was sent."
    )


def test_rerun_other_error_goes_to_the_error_page(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"rerun_review": {"error": {"code": "not_ready_to_rerun", "context": {}}}},
    )

    page.click("#more")
    page.click("#menu-rerun")
    page.click("#rerun-yes")
    page.wait_for_url("**/error.html?code=not_ready_to_rerun")


def test_all_checked_hidden_when_not_covered_is_read(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root, view=_all_checked(read=True))

    assert page.locator("#all-checked").is_hidden()


def test_all_checked_hidden_while_a_position_is_unchecked(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)

    assert page.locator("#all-checked").is_hidden()
