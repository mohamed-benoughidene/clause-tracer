"""Page tests for New review: the parties and Continue (S12B-M3-T6)."""

import shutil
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

HERE = Path(__file__).resolve().parent
PAGES_DIR = HERE.parent / "pages"
PAGE = (PAGES_DIR / "new-review.html").as_uri()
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
CHECK_STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    "<title>Check</title></head><body></body></html>"
)


def _table() -> dict[str, Any]:
    read = {"warnings": [], "tracked_changes": [], "pages": [1]}
    return {
        "check_key": {"has_key": True, "accepted": None},
        "list_playbooks": {"playbooks": [STARTER]},
        "create_draft": {"review_id": ROW["review_id"], "status": "draft", "clauses": 3},
        "get_review": {"review": {"row": ROW, "derived": {"read": read}}},
        "update_draft": {"review_id": ROW["review_id"], "status": "draft", "clauses": 3},
    }


def _open(page: Page, fake: Any, url: str = PAGE) -> None:
    fake(page, _table(), [])
    page.goto(url)
    page.wait_for_selector('[data-state~="no-file"].on')


def _load_file(page: Page) -> None:
    page.click('.dropzone [data-act="pick-file"]')
    page.wait_for_selector("#file-panel:not([hidden])")


def test_continue_sends_parties_and_playbook(page: Page, fake: Any) -> None:
    _open(page, fake)
    _load_file(page)
    # Hold the call, so the page does not leave for the next page before the check.
    page.evaluate(
        """() => {
            const start = window.pywebview.api.call;
            window.__updateParams = null;
            window.pywebview.api.call = (method, params) => {
                if (method !== "update_draft") return start(method, params);
                window.__updateParams = params;
                return new Promise(() => {});
            };
        }"""
    )
    page.fill("#party-name-0", "Zebulon Quillfeather")
    page.fill("#party-address-0", "1 Sample Street")
    page.check(".party-option input >> nth=0")
    page.click('[data-act="continue"]')
    page.wait_for_function("() => window.__updateParams !== null")

    params = page.evaluate("() => window.__updateParams")
    assert params["playbook_id"] == "starter-freelancer-v1"
    assert params["confirm"] is False
    assert params["parties"][0] == {
        "name": "Zebulon Quillfeather",
        "address": "1 Sample Street",
        "yours": True,
    }
    assert params["parties"][1]["yours"] is False


def test_continue_goes_to_contract_check(page: Page, fake: Any, tmp_path: Path) -> None:
    root = tmp_path / "pages"
    shutil.copytree(PAGES_DIR, root)
    (root / "contract-check.html").write_bytes(CHECK_STUB.encode("utf-8"))
    _open(page, fake, (root / "new-review.html").as_uri())
    _load_file(page)
    page.check(".party-option input >> nth=0")
    page.click('[data-act="continue"]')

    page.wait_for_url(lambda url: "contract-check.html?review=" in url)


def test_bad_review_id_in_the_query_is_refused(page: Page, fake: Any) -> None:
    fake(page, _table(), [])
    page.goto(PAGE + "?review=not-a-review-id")

    page.wait_for_url(lambda url: url.endswith("error.html?code=unknown"))


def test_add_party_adds_a_row(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click('[data-act="add-party"]')
    page.fill("#add-name", "Third Party Ltd")
    page.click('[data-act="add-party-ok"]')

    assert page.locator("#party-list .party-block").count() == 3


def _party(name: str, role: str | None, address: str | None = None, **more: Any) -> dict[str, Any]:
    found = {"name_found": role is not None, "address_found": address is not None}
    return {"name": name, "address": address, "yours": False, "role": role, **found, **more}


AGENCY = _party("Brightline Studio Ltd", "the Agency", "14 Harbour Street, Leeds LS1 4AB")
DEVELOPER = _party("Karim Benali", "the Developer", "27 Rue Didouche Mourad, Algiers 16000")
FILLED_LINE = "Filled in from the contract's opening lines."
ALWAYS_LINE = "Every copy of them is replaced before anything is sent."


def _answers(page: Page, *answers: tuple[str, list[dict[str, Any]]], held: bool = False) -> None:
    """The parties that each get_review gives, in turn. A held answer waits for __release()."""
    page.evaluate(
        """([answers, held]) => {
            const start = window.pywebview.api.call;
            const gate = new Promise(resolve => { window.__release = resolve; });
            window.pywebview.api.call = async (method, params) => {
                const reply = await start(method, params);
                if (method !== "get_review") return reply;
                const [source, parties] = answers.length > 1 ? answers.shift() : answers[0];
                if (held) await gate;
                reply.result.review.draft = { parties: { source, parties } };
                return reply;
            };
        }""",
        [[list(one) for one in answers], held],
    )


def _names(page: Page) -> list[str]:
    fields = page.locator('#party-list input[id^="party-name-"]')
    return [fields.nth(place).input_value() for place in range(fields.count())]


def _addresses(page: Page) -> list[str]:
    fields = page.locator('#party-list input[id^="party-address-"]')
    return [fields.nth(place).input_value() for place in range(fields.count())]


def _labels(page: Page) -> list[str]:
    return page.locator('[id^="party-label-"]').all_inner_texts()


def _can_continue(page: Page) -> bool:
    return page.locator('[data-act="continue"]').is_visible()


def test_the_found_parties_fill_the_card(page: Page, fake: Any) -> None:
    """ux-copy 4.3 and prototype/new-review.html: the party as the contract names it."""
    _open(page, fake)
    assert FILLED_LINE not in page.inner_text(".party-note"), "nothing is filled in yet"
    assert ALWAYS_LINE in page.inner_text(".party-note")
    assert _labels(page) == ["Your name", "Their name"]
    _answers(page, ("contract", [AGENCY, DEVELOPER]))
    _load_file(page)

    assert _names(page) == [AGENCY["name"], DEVELOPER["name"]]
    assert _addresses(page) == [AGENCY["address"], DEVELOPER["address"]]
    assert _labels(page) == [
        "Brightline Studio Ltd (\u201cthe Agency\u201d)",
        "Karim Benali (\u201cthe Developer\u201d)",
    ]
    assert page.inner_text(".party-note") == f"{FILLED_LINE} {ALWAYS_LINE}"


def test_no_party_is_picked_and_continue_waits_for_the_pick(page: Page, fake: Any) -> None:
    """The owner decided on 27 Dec 2026 that the user always picks the party."""
    _open(page, fake)
    _answers(page, ("contract", [AGENCY, DEVELOPER]))
    _load_file(page)
    assert page.locator(".party-option input:checked").count() == 0
    assert page.locator(".party-tag:visible").count() == 0
    assert not _can_continue(page)

    page.check(".party-option input >> nth=1")
    assert page.locator(".party-tag").all_inner_texts() == ["Other side", "Your party"]
    assert _can_continue(page)


def test_continue_waits_for_the_pick_when_no_party_was_found(page: Page, fake: Any) -> None:
    _open(page, fake)
    _answers(page, ("contract", []))
    _load_file(page)

    assert _names(page) == ["", ""]
    assert FILLED_LINE not in page.inner_text(".party-note")
    assert not _can_continue(page)
    page.check(".party-option input >> nth=0")
    assert _can_continue(page)


def test_three_parties_get_three_blocks(page: Page, fake: Any) -> None:
    _open(page, fake)
    third = _party("Sarah Jones", "the Guarantor")
    _answers(page, ("contract", [AGENCY, DEVELOPER, third]))
    _load_file(page)

    assert _names(page) == ["Brightline Studio Ltd", "Karim Benali", "Sarah Jones"]
    assert _addresses(page)[2] == ""
    assert FILLED_LINE in page.inner_text(".party-note")


def test_a_changed_name_is_not_called_filled_in(page: Page, fake: Any) -> None:
    _open(page, fake)
    _answers(page, ("contract", [AGENCY, DEVELOPER]))
    _load_file(page)
    page.fill("#party-name-0", "Another Studio Ltd")

    assert FILLED_LINE not in page.inner_text(".party-note")
    assert _labels(page)[0] == "Your name"


def test_text_typed_before_the_answer_stays(page: Page, fake: Any) -> None:
    _open(page, fake)
    _answers(page, ("contract", [AGENCY, DEVELOPER]), held=True)
    page.click('.dropzone [data-act="pick-file"]')
    page.fill("#party-name-0", "Karim Benali")
    page.fill("#party-address-0", "1 Sample Street")
    page.check(".party-option input >> nth=0")
    page.evaluate("() => window.__release()")
    page.wait_for_function("() => document.querySelector('#party-name-1').value !== ''")

    assert _names(page) == ["Karim Benali", "Brightline Studio Ltd"]
    assert _addresses(page) == ["1 Sample Street", AGENCY["address"]]
    assert _labels(page)[0] == "Karim Benali (\u201cthe Developer\u201d)"
    assert page.locator(".party-option input >> nth=0").is_checked(), "the pick of a typed name"
    assert FILLED_LINE not in page.inner_text(".party-note"), "the user typed one of the names"


def test_a_typed_name_that_the_contract_does_not_hold_stays(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.fill("#party-name-0", "Zebulon Quillfeather")
    _answers(page, ("contract", [AGENCY, DEVELOPER]))
    _load_file(page)

    assert _names(page) == ["Zebulon Quillfeather", "Brightline Studio Ltd", "Karim Benali"]


def test_a_pick_on_an_empty_block_does_not_pick_the_name_that_comes(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.check(".party-option input >> nth=0")
    _answers(page, ("contract", [AGENCY, DEVELOPER]))
    _load_file(page)

    assert page.locator(".party-option input:checked").count() == 0
    assert not _can_continue(page)


def test_another_file_removes_what_the_first_one_filled_in(page: Page, fake: Any) -> None:
    _open(page, fake)
    third = _party("Sarah Jones", "the Guarantor", "3 Mill Lane, York")
    _answers(page, ("contract", [AGENCY, DEVELOPER, third]), ("contract", []))
    _load_file(page)
    page.fill("#party-address-1", "1 Sample Street")
    page.check(".party-option input >> nth=0")
    page.click('#file-panel [data-act="pick-file"]')
    page.wait_for_function("() => document.querySelector('#party-name-0').value === ''")

    assert _names(page) == ["", ""], "the names of the first file"
    assert _addresses(page) == ["", "1 Sample Street"], "the typed address stays"
    assert _labels(page) == ["Your name", "Their name"]
    assert page.locator(".party-option input:checked").count() == 0
    assert FILLED_LINE not in page.inner_text(".party-note")


def test_the_saved_parties_are_back_with_their_pick(page: Page, fake: Any) -> None:
    """Back from the Contract check: the user finds what they gave."""
    typed = _party("Zebulon Quillfeather", None, "1 Sample Street", yours=True)
    table = _table()
    saved = {"source": "saved", "parties": [AGENCY, typed]}
    table["get_review"]["review"]["draft"] = {"parties": saved}
    fake(page, table, [])
    page.goto(PAGE + "?review=" + ROW["review_id"])
    page.wait_for_function("() => document.querySelector('#party-name-0').value !== ''")

    assert _names(page) == ["Brightline Studio Ltd", "Zebulon Quillfeather"]
    assert page.locator(".party-option input >> nth=1").is_checked()
    assert _can_continue(page)
    assert FILLED_LINE not in page.inner_text(".party-note"), "the user typed one of the names"
