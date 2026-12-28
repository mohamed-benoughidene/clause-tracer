"""Page tests for New review: the file, the playbook and the warnings (S12B-M3-T5)."""

import shutil
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
PAGE = (PAGES_DIR / "new-review.html").as_uri()
CHECK_STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Check</title></head>'
    "<body></body></html>"
)
STARTER = {
    "id": "starter-freelancer-v1",
    "name": "Freelancer service agreement",
    "starter": True,
    "customer_id": None,
    "side": "service provider",
    "positions": 11,
}
ROW = {
    "review_id": "00000000000000000000000000000001",
    "name": "Contract",
    "status": "draft",
    "playbook_id": "starter-freelancer-v1",
    "privacy_mode": "on",
    "created_at": "2026-11-16T09:00:00+00:00",
    "last_change": "2026-11-16T09:00:00+00:00",
    "auto_delete_at": "2026-12-16T09:00:00+00:00",
}
DRAFT = {"review_id": ROW["review_id"], "status": "draft", "clauses": 3, "items": 1, "warnings": 0}


def _review(
    warnings: list[dict[str, Any]] | None = None,
    tracked: list[dict[str, Any]] | None = None,
    playbook_id: str = "starter-freelancer-v1",
) -> dict[str, Any]:
    read = {
        "warnings": warnings or [],
        "tracked_changes": tracked or [],
        "pages": [1],
    }
    return {"review": {"row": {**ROW, "playbook_id": playbook_id}, "derived": {"read": read}}}


def _table(
    create: Any = None,
    review: Any = None,
    playbooks: list[dict[str, Any]] | None = None,
    has_key: bool = True,
) -> dict[str, Any]:
    return {
        "check_key": {"has_key": has_key, "accepted": None},
        "list_playbooks": {"playbooks": [STARTER] if playbooks is None else playbooks},
        "create_draft": DRAFT if create is None else create,
        "get_review": _review() if review is None else review,
        "delete_review": {"deleted": 1},
    }


def _open(page: Page, fake: Any, table: dict[str, Any]) -> None:
    fake(page, table, [])
    page.goto(PAGE)
    page.wait_for_selector('[data-state~="no-file"].on')


def _state_on(page: Page, name: str) -> bool:
    return bool(
        page.evaluate(
            f"""() => [...document.querySelectorAll('[data-state]')].some(
                element => element.getAttribute('data-state').split(/\\s+/).includes("{name}")
                    && element.classList.contains("on"))"""
        )
    )


def _load_file(page: Page) -> None:
    page.click('.dropzone [data-act="pick-file"]')


def _calls(page: Page, method: str) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call for call in calls if call["method"] == method]


def test_no_file_state_blocks_continue(page: Page, fake: Any) -> None:
    _open(page, fake, _table())

    assert page.locator('[data-act="continue"]').is_hidden()
    assert page.locator("footer button[disabled]").is_visible()


def test_loaded_file_unblocks_continue(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    _load_file(page)
    page.wait_for_selector("#file-panel:not([hidden])")
    page.check(".party-option input >> nth=0")
    page.wait_for_selector('[data-act="continue"]:visible')

    assert page.locator("footer button[disabled]").is_hidden()


@pytest.mark.parametrize(
    ("name", "create", "review", "expected"),
    [
        ("scanned_pdf", {"error": {"code": "scanned_pdf", "context": {}}}, None, "scanned"),
        (
            "input_too_large_size",
            {"error": {"code": "input_too_large", "context": {"size_bytes": 10}}},
            None,
            "too-large",
        ),
        (
            "input_too_large_words",
            {"error": {"code": "input_too_large", "context": {"words": 50001}}},
            None,
            "too-many-words",
        ),
        ("empty_input", {"error": {"code": "empty_input", "context": {}}}, None, "empty"),
        ("not_text", {"error": {"code": "not_text", "context": {}}}, None, "not-text"),
        ("old_word_file", {"error": {"code": "old_word_file", "context": {}}}, None, "old-word"),
        ("encrypted_pdf", {"error": {"code": "encrypted_pdf", "context": {}}}, None, "locked"),
        ("scanned_page", None, _review([{"code": "scanned_page", "page": 7}]), "mixed"),
        ("pdf_copy_off", None, _review([{"code": "pdf_copy_off", "page": 1}]), "copy-off"),
        ("not_english", None, _review([{"code": "not_english", "page": 1}]), "not-english"),
        (
            "tracked_changes",
            None,
            _review(tracked=[{"author": "a", "kind": "insert"}]),
            "tracked-changes",
        ),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_state_of_each_row(
    page: Page,
    fake: Any,
    name: str,
    create: Any,
    review: Any,
    expected: str,
) -> None:
    _open(page, fake, _table(create=create, review=review))
    _load_file(page)

    page.wait_for_selector(f'[data-state~="{expected}"].on')


def test_unlisted_error_goes_to_error_page(page: Page, fake: Any) -> None:
    error = {"error": {"code": "unreadable_file", "context": {}}}
    _open(page, fake, _table(create=error))
    _load_file(page)

    page.wait_for_url(lambda url: url.endswith("error.html?code=unreadable_file"))


def test_pdf_copy_off_state(page: Page, fake: Any) -> None:
    _open(page, fake, _table(review=_review([{"code": "pdf_copy_off", "page": 1}])))
    _load_file(page)

    page.wait_for_selector('[data-state~="copy-off"].on')


def test_other_warnings_show_no_state(page: Page, fake: Any) -> None:
    warning = {"code": "word_notes", "page": 1}
    _open(page, fake, _table(review=_review([warning])))
    _load_file(page)
    page.wait_for_selector("#file-panel:not([hidden])")
    page.check(".party-option input >> nth=0")
    page.wait_for_selector('[data-act="continue"]:visible')

    for name in ("mixed", "copy-off", "not-english", "tracked-changes"):
        assert not _state_on(page, name)


def test_paste_tab_sends_text(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    page.click('.segmented [data-act="mode-paste"]')
    page.fill("#paste-inline", "A contract, pasted.")
    page.click('[data-act="continue"]')
    page.wait_for_function("() => window.__fake.calls.some(call => call.method === 'create_draft')")

    calls = _calls(page, "create_draft")
    assert calls[0]["params"]["text"] == "A contract, pasted."


def test_paste_continue_then_continue_confirms_the_draft(
    tmp_path: Path, page: Page, fake: Any
) -> None:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "contract-check.html").write_text(CHECK_STUB, encoding="utf-8")
    fake(page, _table(), [])
    page.goto((root / "new-review.html").as_uri())
    page.wait_for_selector('[data-state~="no-file"].on')

    page.click('.segmented [data-act="mode-paste"]')
    page.fill("#paste-inline", "A contract, pasted.")
    page.click('[data-act="continue"]')
    page.wait_for_function("() => !document.getElementById('file-panel').hidden")

    review_id = _calls(page, "create_draft")[0]["params"]["review_id"]
    assert len(_calls(page, "create_draft")) == 1
    page.check(".party-option input >> nth=0")
    page.click('[data-act="continue"]')
    # The page leaves only after update_draft succeeds, so the call log is gone by then.
    page.wait_for_url("**/contract-check.html?review=" + review_id)


def test_offline_state(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    page.context.set_offline(True)
    page.evaluate("() => window.dispatchEvent(new Event('offline'))")

    assert _state_on(page, "offline")


def test_no_key_state(page: Page, fake: Any) -> None:
    _open(page, fake, _table(has_key=False))

    assert _state_on(page, "no-key")


def test_playbook_deleted_state(page: Page, fake: Any) -> None:
    _open(page, fake, _table(review=_review(playbook_id="a-playbook-that-is-gone")))
    _load_file(page)

    page.wait_for_selector('[data-state~="playbook-deleted"].on')


def test_first_run_state(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    _load_file(page)

    page.wait_for_selector('[data-state~="first-run"].on')


def test_cancelled_dialog_changes_nothing(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    page.evaluate("() => { window.pywebview.api.pick_file = () => null; }")
    _load_file(page)
    page.wait_for_timeout(100)

    assert _calls(page, "create_draft") == []
    assert _state_on(page, "no-file")


OTHER_PLAYBOOK = {
    "id": "mine-1",
    "name": "My service playbook",
    "starter": False,
    "customer_id": None,
    "side": "service provider",
    "positions": 3,
}


def test_paste_with_empty_box_keeps_continue_off(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    page.click('.segmented [data-act="mode-paste"]')

    assert page.locator('[data-act="continue"]').is_hidden()
    assert page.locator("footer button[disabled]").is_visible()


def test_paste_mode_hides_the_file_card(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    page.click('.segmented [data-act="mode-paste"]')

    assert page.locator("#file-panel").is_hidden()
    assert page.locator("#paste-panel").is_visible()


def test_first_run_and_no_file_together_on_load(page: Page, fake: Any) -> None:
    _open(page, fake, _table())

    assert _state_on(page, "first-run")
    assert _state_on(page, "no-file")
    assert page.locator('[data-act="continue"]').is_hidden()
    assert page.locator("footer button[disabled]").is_visible()


def test_playbook_change_in_paste_mode_keeps_continue_on(page: Page, fake: Any) -> None:
    _open(page, fake, _table(playbooks=[STARTER, OTHER_PLAYBOOK]))
    page.click('.segmented [data-act="mode-paste"]')
    page.fill("#paste-inline", "A contract, pasted.")
    page.select_option("#playbook", "mine-1")

    assert page.locator('[data-act="continue"]').is_visible()


COPY_OF_STARTER = {
    "id": f"{5:032x}",
    "name": "Freelancer receiving a service agreement",
    "starter": False,
    "customer_id": None,
    "side": "service provider",
    "positions": 11,
}


def test_copy_a_starter_link_opens_the_starter_preview(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    link = page.locator('a[href^="starter-preview.html?from=new-review"]')

    assert (link.text_content() or "").strip() == "Copy a starter"
    assert link.get_attribute("href") == "starter-preview.html?from=new-review"


def test_copy_a_starter_link_keeps_the_draft_once_a_file_is_loaded(page: Page, fake: Any) -> None:
    _open(page, fake, _table())
    _load_file(page)
    page.wait_for_selector("#file-panel:not([hidden])")
    page.check(".party-option input >> nth=0")
    page.wait_for_selector('[data-act="continue"]:visible')

    review_id = _calls(page, "create_draft")[0]["params"]["review_id"]
    href = page.locator('a[href^="starter-preview.html?from=new-review"]').get_attribute("href")
    assert href == "starter-preview.html?from=new-review&review=" + review_id


def test_returned_copy_is_picked_and_sent_on_continue(
    tmp_path: Path, page: Page, fake: Any
) -> None:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "contract-check.html").write_text(CHECK_STUB, encoding="utf-8")
    table = _table(playbooks=[STARTER, COPY_OF_STARTER])
    table["update_draft"] = {"hold": True, "answer": None}
    fake(page, table, [])
    page.goto(
        (root / "new-review.html").as_uri()
        + "?review="
        + ROW["review_id"]
        + "&playbook="
        + str(COPY_OF_STARTER["id"])
    )
    page.wait_for_selector("#file-panel:not([hidden])")
    page.check(".party-option input >> nth=0")
    page.wait_for_selector('[data-act="continue"]:visible')

    assert page.locator("#playbook").input_value() == COPY_OF_STARTER["id"]
    page.click('[data-act="continue"]')
    page.wait_for_function("() => window.__fake.calls.some(call => call.method === 'update_draft')")
    sent = _calls(page, "update_draft")[0]["params"]
    assert sent["playbook_id"] == COPY_OF_STARTER["id"]
    page.evaluate("() => window.__release()")
    page.wait_for_url("**/contract-check.html?review=" + ROW["review_id"])


def test_returned_copy_is_picked_without_a_draft(page: Page, fake: Any) -> None:
    _open(page, fake, _table(playbooks=[STARTER, COPY_OF_STARTER]))
    page.goto(PAGE + "?playbook=" + str(COPY_OF_STARTER["id"]))
    page.wait_for_selector('[data-state~="no-file"].on')

    assert page.locator("#playbook").input_value() == COPY_OF_STARTER["id"]
