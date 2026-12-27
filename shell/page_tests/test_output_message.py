"""Page tests for Output, the message (S12B-M6-T1)."""

import shutil
from pathlib import Path
from typing import Any, cast

import pytest
from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE.parent / "pages"
REVIEW_ID = "00000000000000000000000000000001"
STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Next</title></head>'
    "<body></body></html>"
)


@pytest.fixture
def pages_root(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "error.html").write_bytes(STUB.encode("utf-8"))
    return root


def _item(
    key: str,
    topic: str,
    *,
    level: str = "acceptable",
    kind: str = "label",
    clause_number: str | None = "1",
    document: str | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "kind": kind,
        "position_id": key.split("::")[0],
        "clause_id": "c1",
        "clause_number": clause_number,
        "document": document,
        "topic": topic,
        "level": level,
    }


def _message(
    text: str = "Hi Sarah,\n\nPlease check these points.\n\nThanks,\nKarim",
    *,
    tone: str = "friendly",
    ticks: list[str] | None = None,
    items: list[dict[str, Any]] | None = None,
    rebuilt: bool = False,
) -> dict[str, Any]:
    return {
        "message": {
            "review_id": REVIEW_ID,
            "schema_version": 1,
            "ticks": ticks if ticks is not None else ["1"],
            "tone": tone,
            "to_name": "Sarah Jones",
            "from_name": "Karim Benali",
            "text": {"text": text, "written_by": "code"},
            "original": None,
            "labels_digest": "0" * 64,
            "changed_at": "2026-12-20T10:00:00+00:00",
        },
        "rebuilt": rebuilt,
        "items": items
        if items is not None
        else [
            _item("1", "Days until paid", level="walk_away"),
            _item("2", "Ownership", level="acceptable"),
        ],
    }


def _view(checked: int = 1, total: int = 3) -> dict[str, Any]:
    return {
        "view": {
            "positions": [
                {"position_id": "1", "topic": "Days until paid", "clause_ids": ["c1"]},
                {"position_id": "2", "topic": "Ownership", "clause_ids": ["c2"]},
            ],
            "groups": {"walk_away": ["1"], "unsure": [], "acceptable": ["2"], "preferred": []},
            "counts": {"walk_away": 1, "unsure": 0, "acceptable": 1, "preferred": 0},
            "checked": checked,
            "total": total,
        }
    }


def _open(
    page: Page,
    fake: Any,
    pages_root: Path,
    table: dict[str, Any] | None = None,
) -> None:
    whole: dict[str, Any] = {
        "get_review_view": _view(),
        "get_message": _message(),
        "build_message": _message(),
        "edit_message": _message(),
        "restore_text": {"texts": ["Hi Sarah,\n\nPlease check these points.\n\nThanks,\nKarim"]},
    }
    whole.update(table or {})
    fake(page, whole, [])
    page.goto((pages_root / "output.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#message-text")
    page.wait_for_timeout(100)


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _last(page: Page, method: str) -> dict[str, Any] | None:
    found = [call for call in _calls(page) if call["method"] == method]
    return found[-1] if found else None


def test_message_is_shown_as_text(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    assert page.input_value("#message-text") == (
        "Hi Sarah,\n\nPlease check these points.\n\nThanks,\nKarim"
    )


def test_names_save_on_blur(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.fill("#to", "Dana Smith")
    page.fill("#from", "Alex Jones")
    page.click("#message-text")
    page.wait_for_timeout(200)

    call = _last(page, "build_message")
    assert call is not None
    assert call["params"]["to_name"] == "Dana Smith"
    assert call["params"]["from_name"] == "Alex Jones"


def test_tone_change_rebuilds(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.click('[data-tone="formal"]')
    page.wait_for_timeout(200)

    call = _last(page, "build_message")
    assert call is not None
    assert call["params"]["tone"] == "formal"


def test_untick_sends_the_new_tick_list(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, table={"get_message": _message(ticks=["1", "2"])})

    page.uncheck('[data-key="1"]')
    page.wait_for_timeout(200)

    call = _last(page, "build_message")
    assert call is not None
    assert call["params"]["ticks"] == ["2"]


def test_edit_saves_on_blur(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.fill("#message-text", "My own words.")
    page.click("#to")
    page.wait_for_timeout(200)

    call = _last(page, "edit_message")
    assert call is not None
    assert call["params"]["text"] == "My own words."


def test_labels_changed_notice(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, table={"get_message": _message(rebuilt=True)})

    assert page.locator("#labels-changed.on").count() == 1


def test_nothing_to_ask_state(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root, table={"get_message": _message(items=[])})

    assert page.locator("#nothing-to-ask.on").count() == 1


def test_unchecked_warning_counts(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    assert page.locator("#unchecked.on").count() == 1
    assert "2 positions aren't checked yet" in page.inner_text("#unchecked-count")


def test_copy_uses_the_clipboard(page: Page, fake: Any, pages_root: Path) -> None:
    page.add_init_script(
        """(() => {
            window.__copied = [];
            Object.defineProperty(navigator, "clipboard", {
                value: {
                    writeText: text => {
                        window.__copied.push(text);
                        return Promise.resolve();
                    },
                },
            });
        })();"""
    )
    _open(page, fake, pages_root)

    page.click("#copy-message")
    page.wait_for_function("() => window.__copied.length > 0")

    copied = page.evaluate("() => window.__copied")
    assert copied == [page.input_value("#message-text")]
    assert page.inner_text("#toast") == "Copied"


def test_hostile_message_stays_text(page: Page, fake: Any, pages_root: Path) -> None:
    hostile = "<img src=x onerror=window.hit=1><script>window.hit=1</script>"
    _open(
        page,
        fake,
        pages_root,
        table={
            "get_message": _message(text=hostile),
            "restore_text": {"texts": [hostile]},
        },
    )

    assert page.input_value("#message-text") == hostile
    assert page.evaluate("() => window.hit") is None
    assert page.locator("#panel-message img").count() == 0


def _count(page: Page, method: str) -> int:
    return len([call for call in _calls(page) if call["method"] == method])


def test_back_links_name_this_review(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    target = "review.html?review=" + REVIEW_ID
    assert page.get_attribute("#back-to-review", "href") == target
    assert page.get_attribute("#unchecked-back", "href") == target
    assert page.get_attribute("#unchecked-dialog a", "href") == target


def test_names_blur_without_a_change_sends_nothing(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    before = _count(page, "build_message")

    page.click("#to")
    page.click("#from")
    page.wait_for_timeout(200)

    assert _count(page, "build_message") == before


def test_text_blur_without_a_change_sends_nothing(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    before = _count(page, "edit_message")

    page.click("#message-text")
    page.click("#to")
    page.wait_for_timeout(200)

    assert _count(page, "edit_message") == before


NO_PLACEHOLDERS = "#no-placeholders"


def test_the_no_placeholders_line_shows_when_the_text_has_none(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)

    assert page.locator(NO_PLACEHOLDERS).is_visible()


def test_the_no_placeholders_line_hides_when_a_placeholder_is_left(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """The line promises no placeholders, so code hides it when one is in the text (S12D-M4-T6)."""
    table = {"restore_text": {"texts": ["Hi \u27e6P1\u27e7,\n\nPlease check these points."]}}
    _open(page, fake, pages_root, table)

    assert page.input_value("#message-text") == "Hi \u27e6P1\u27e7,\n\nPlease check these points."
    assert page.locator(NO_PLACEHOLDERS).is_hidden()
