"""Page tests for Output, the report (S12B-M6-T3)."""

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


def _message() -> dict[str, Any]:
    return {
        "message": {
            "review_id": REVIEW_ID,
            "schema_version": 1,
            "ticks": ["1"],
            "tone": "friendly",
            "to_name": "Sarah Jones",
            "from_name": "Karim Benali",
            "text": {"text": "Hi Sarah,\n\nThanks,\nKarim", "written_by": "code"},
            "original": None,
            "labels_digest": "0" * 64,
            "changed_at": "2026-12-20T10:00:00+00:00",
        },
        "rebuilt": False,
        "items": [],
    }


def _open(page: Page, fake: Any, pages_root: Path, table: dict[str, Any] | None = None) -> None:
    whole: dict[str, Any] = {
        "get_review": {
            "review": {
                "row": {"name": 'Bright/line "Studio"', "status": "done"},
                "derived": {"read": {"text": "", "hidden": []}, "split": []},
            }
        },
        "get_review_view": {"view": {"positions": [], "groups": {}, "checked": 1, "total": 3}},
        "get_message": _message(),
        "build_message": _message(),
        "edit_message": _message(),
        "build_report": {
            "path": "/tmp/Bright-line-Studio-summary.pdf",
            "notices": ["report_notice"],
        },
    }
    whole.update(table or {})
    fake(page, whole, [])
    page.goto((pages_root / "output.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#message-text")
    page.wait_for_timeout(100)


def _record_save(page: Page) -> None:
    page.evaluate(
        """() => {
            window.__saved = [];
            const start = window.pywebview.api.save_file;
            window.pywebview.api.save_file = suggested => {
                window.__saved.push(suggested);
                return start(suggested);
            };
        }"""
    )


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _builds(page: Page) -> list[dict[str, Any]]:
    return [call for call in _calls(page) if call["method"] == "build_report"]


def _save_pdf(page: Page) -> None:
    """The button, then "Save PDF" in the dialog that it opens (ux-copy 4.8, "Save PDF")."""
    page.click("#save-pdf")
    page.click("#save-pdf-dialog[open] button:has-text('Save PDF')")


@pytest.mark.parametrize(("tab", "button"), [("report", "#save-pdf"), ("both", "#both-save-pdf")])
def test_the_dialog_warns_before_the_file_window(
    page: Page, fake: Any, pages_root: Path, tab: str, button: str
) -> None:
    _open(page, fake, pages_root)
    _record_save(page)
    page.click(f"#tab-{tab}")

    page.click(button)

    dialog = page.locator("#save-pdf-dialog[open]")
    assert dialog.locator("h2").inner_text() == "Save report as PDF"
    assert dialog.locator(".notice").inner_text().strip() == (
        "This PDF isn't encrypted, and auto-delete won't remove it. "
        "It has your contract text and real names."
    )
    # A screen reader says the warning when the dialog opens.
    assert dialog.get_attribute("aria-describedby") == "save-pdf-warning"
    assert dialog.locator("#save-pdf-warning").inner_text().startswith("This PDF isn't encrypted")
    assert dialog.locator("button").all_inner_texts() == ["Cancel", "Save PDF"]
    assert page.evaluate("() => window.__saved") == []

    dialog.locator("button", has_text="Cancel").click()
    page.wait_for_timeout(200)
    assert page.locator("#save-pdf-dialog[open]").count() == 0
    assert page.evaluate("() => window.__saved") == []
    assert _builds(page) == []


def test_after_the_save_only_the_toast_shows(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.click("#tab-report")

    _save_pdf(page)

    page.wait_for_selector(".toast:has-text('Saved')")
    # The notice was in the dialog, before the choice, so it does not come again.
    assert page.locator("#report-lines li").count() == 0


def test_save_asks_for_a_path(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    _record_save(page)

    page.click("#tab-report")
    _save_pdf(page)
    page.wait_for_timeout(200)

    saved = page.evaluate("() => window.__saved")
    assert saved == ["Bright-line-Studio-summary.pdf"]
    assert _builds(page)[0]["params"]["output"] == "/tmp/Bright-line-Studio-summary.pdf"


def test_cancelled_dialog_builds_nothing(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.evaluate("() => { window.pywebview.api.save_file = () => null; }")

    page.click("#tab-report")
    _save_pdf(page)
    page.wait_for_timeout(200)

    assert _builds(page) == []


def test_summary_sends_format_summary(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.click("#tab-report")
    _save_pdf(page)
    page.wait_for_timeout(200)

    assert _builds(page)[0]["params"]["format"] == "summary"


def test_full_sends_format_full(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.click("#tab-report")
    page.click('[data-report="full"]')
    _save_pdf(page)
    page.wait_for_timeout(200)

    assert _builds(page)[0]["params"]["format"] == "full"


def test_notes_flag(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    page.click("#tab-report")
    page.check("#include-notes")
    _save_pdf(page)
    page.wait_for_timeout(200)

    assert _builds(page)[0]["params"]["include_notes"] is True


def test_existing_file_asks_then_forces(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    page.evaluate(
        """() => {
            window.__intercepted = [];
            const start = window.pywebview.api.call;
            let first = true;
            window.pywebview.api.call = (method, params) => {
                if (method === "build_report" && first) {
                    first = false;
                    window.__intercepted.push(params);
                    return Promise.resolve({
                        ok: false,
                        error: { code: "report_exists", context: {} },
                    });
                }
                return start(method, params);
            };
        }"""
    )

    page.click("#tab-report")
    _save_pdf(page)
    page.wait_for_selector("#replace-report[open]")
    page.click("#replace-report-yes")
    page.wait_for_timeout(200)

    intercepted = page.evaluate("() => window.__intercepted")
    assert intercepted[0]["force"] is False
    builds = _builds(page)
    assert len(builds) == 1, builds
    assert builds[0]["params"]["force"] is True


def test_notices_show_lines(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={
            "build_report": {
                "path": "/tmp/report.pdf",
                "notices": ["report_notice", "report_unchecked", "report_glyphs", "new_one"],
            }
        },
    )

    page.click("#tab-report")
    _save_pdf(page)
    page.wait_for_timeout(200)

    assert page.locator("#report-lines li").count() == 2
    assert page.locator("#report-details li").count() == 1
    assert "new_one" in (page.text_content("#report-details") or "")


def test_suggested_name_is_clean(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    _record_save(page)

    page.click("#tab-report")
    _save_pdf(page)
    page.wait_for_timeout(200)

    saved = page.evaluate("() => window.__saved")
    assert saved == ["Bright-line-Studio-summary.pdf"]
    assert "/" not in saved[0]
    assert '"' not in saved[0]
