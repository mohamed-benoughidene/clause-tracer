"""Page tests for the label column of the review (S12B-M5-T2)."""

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
    (root / "home.html").write_bytes(STUB.encode("utf-8"))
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
                "panel": [],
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
    view: dict[str, Any] | None = None,
    table: dict[str, Any] | None = None,
) -> None:
    review = _ready()
    data = _view(review) if view is None else view
    whole = {"get_review": review, "get_review_view": data}
    whole.update(table or {})
    fake(page, whole, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.wait_for_timeout(100)


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def test_groups_are_in_order(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    ids = cast(
        list[str],
        page.evaluate(
            """() => [...document.querySelectorAll('#tab-labels section.group')]
                .filter(section => section.id !== 'group-read')
                .map(section => section.id)"""
        ),
    )
    assert ids == ["group-walk", "group-unsure", "group-acceptable", "group-preferred"]


def test_group_counts(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["groups"]["walk_away"] = ["1", "2"]
    _open(page, fake, pages_root, view)

    assert page.inner_text("#count-walk") == "2"


def test_pencilled_label_is_dashed_only_when_ai(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][0]["pencilled"] = True
    view["view"]["positions"][0]["written_by"] = "ai"
    _open(page, fake, pages_root, view)

    pencilled = page.locator("#tab-labels li.pencilled")
    assert pencilled.count() == 1
    assert pencilled.first.get_attribute("data-pid") == "1"


def test_checked_row_is_faint(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][1]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": None,
    }
    _open(page, fake, pages_root, view)

    checked = page.locator("#tab-labels li.checked")
    assert checked.count() == 1
    assert checked.first.get_attribute("data-pid") == "2"


def test_pie_and_text(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["checked"] = 2
    _open(page, fake, pages_root, view)

    assert page.inner_text("#checked-text") == "2 of 4 positions checked"
    offset = page.eval_on_selector(
        "#checked-pie .pie-fill", "element => element.style.strokeDashoffset"
    )
    assert float(offset) > 0


def test_next_unchecked_picks_walk_away_first(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][2]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": None,
    }
    _open(page, fake, pages_root, view)

    page.click("#next-unchecked")
    selected = page.eval_on_selector("#tab-labels li.selected", "element => element.dataset.pid")
    assert selected == "1"


def test_all_checked_state(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    for position in view["view"]["positions"]:
        position["check"] = {"decision": "looks_right", "your_label": None, "note": None}
    _open(page, fake, pages_root, view)

    assert not page.locator("#all-checked").is_hidden()
    assert page.locator("#next-unchecked").is_hidden()


def test_unsure_heavy_note(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["unsure_heavy"] = True
    _open(page, fake, pages_root, view)

    assert page.locator('[data-state="unsure-heavy"].on').count() == 1


def test_law_line_text_is_shown_as_text(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["law_line"]["text"] = "<b>England and Wales</b>"
    _open(page, fake, pages_root, view)

    assert page.inner_text("#law-line") == "<b>England and Wales</b>"
    assert page.locator("#law-line b").count() == 0


def test_not_covered_tick_calls_mark_read(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["not_covered"] = [
        {"clause_id": "p1", "clause_type": "Parties", "first_line": "Brightline Studio Ltd"}
    ]
    _open(
        page,
        fake,
        pages_root,
        view,
        {"mark_read": {"status": "ready_to_check", "checked": 0, "total": 4}},
    )

    page.click("#tab-button-grey")
    page.check("#grey-read")
    page.wait_for_timeout(100)
    calls = [call for call in _calls(page) if call["method"] == "mark_read"]
    assert calls and calls[-1]["params"] == {
        "review_id": REVIEW_ID,
        "position_id": "1",
        "read": True,
    }


def test_missing_tab_lists_searches(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["missing"] = [
        {"position_id": "3", "topic": "Late payment fee", "searches": ["late fee", "penalty"]}
    ]
    _open(page, fake, pages_root, view)

    page.click("#tab-button-missing")
    text = page.eval_on_selector("#tab-missing", "element => element.textContent")
    assert "Late payment fee" in text
    assert "late fee" in text and "penalty" in text


def test_a_missing_item_with_no_searches_shows_no_searched_block(
    page: Page, fake: Any, pages_root: Path
) -> None:
    # S10B-M1-T6 (owner item 7): an unconfirmed match has no searches, so no "nothing found" block.
    view = _view(_ready())
    view["view"]["missing"] = [{"position_id": "3", "topic": "Late payment fee", "searches": []}]
    _open(page, fake, pages_root, view)

    page.click("#tab-button-missing")
    text = page.eval_on_selector("#tab-missing", "element => element.textContent")
    assert "Late payment fee" in text
    assert "Searched, nothing found" not in text


def test_read_first_rows(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["read_first"] = {
        "hidden_text": True,
        "hidden_count": 1,
        "unloaded_documents": ["Master Agreement"],
        "unedited_starter": True,
    }
    _open(page, fake, pages_root, view)

    assert page.locator("#read-first li").count() == 3
    assert page.locator('#read-first [data-state="warn-hidden"].on').count() == 1
    assert page.locator('#read-first [data-state="doc-missing"].on').count() == 1
    assert page.locator('#read-first [data-state="warn-starter"].on').count() == 1


def test_no_label_is_made_in_the_page() -> None:
    source = (PAGES_DIR / "js" / "review.js").read_text(encoding="utf-8")
    assert not re.search(r"\blevel\s*=(?!=)", source)


def test_checked_row_is_marked_inked(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][1]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": None,
    }
    _open(page, fake, pages_root, view)

    assert page.locator('#tab-labels li.checked.is-checked[data-pid="2"]').count() == 1
    assert page.locator('#tab-labels li[data-pid="2"] .pin.inked').count() == 1
    assert page.locator('#tab-labels li[data-pid="1"] .pin.inked').count() == 0


def test_read_mark_survives_a_decision(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["read_first"]["unedited_starter"] = True
    _open(
        page,
        fake,
        pages_root,
        view,
        {"set_label": {"status": "ready_to_check", "checked": 1, "total": 4}},
    )

    page.click("#read-first li button")
    page.get_by_role("button", name="Got it").click()
    page.wait_for_selector("#read-first li.is-read")
    page.click("#list-walk li a")
    page.click("#detail-body button[data-decision='looks_right']")
    page.wait_for_timeout(300)
    assert page.locator("#read-first li.is-read").count() == 1


def test_a_read_first_row_is_one_button(page: Page, fake: Any, pages_root: Path) -> None:
    """An icon, the short name, a tick slot and a chevron, as in the prototype."""
    view = _view(_ready())
    view["view"]["read_first"]["unedited_starter"] = True
    _open(page, fake, pages_root, view)

    row = page.locator("#read-first .warn-row")
    assert row.get_by_role("button").all_inner_texts() == ["Example playbook, unedited"]
    icons = row.locator("use").evaluate_all("uses => uses.map(use => use.getAttribute('href'))")
    assert icons == ["#i-book", "#i-chev-right"]


def _open_warnings(page: Page, fake: Any, pages_root: Path, **read_first: object) -> None:
    view = _view(_ready())
    view["view"]["read_first"].update(read_first)
    _open(page, fake, pages_root, view, {"mark_warning_read": {}})


def _ready_with_hidden_text() -> dict[str, Any]:
    review = _ready()
    clause = review["review"]["derived"]["split"][-1]["span"]
    review["review"]["derived"]["read"]["hidden"] = [
        {"span": {"start": clause["end"] - 6, "end": clause["end"] - 1}}
    ]
    return review


def _marks(page: Page) -> list[dict[str, Any]]:
    calls = page.evaluate("() => window.__fake.calls")
    return [call["params"] for call in calls if call["method"] == "mark_warning_read"]


def _is_read(page: Page) -> bool:
    row = page.locator("#read-first li")
    return bool(row.evaluate("li => li.matches('.is-read') && !!li.querySelector('.tick svg')"))


def test_the_example_playbook_row_opens_in_the_column(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_warnings(page, fake, pages_root, unedited_starter=True)
    page.click("#read-first button")

    warning = page.get_by_role("region", name="Example playbook, unedited")
    words = "This review uses the example playbook, unedited. Its limits are examples, not yours."
    assert warning.locator(".detail-card:visible p").inner_text() == words
    link = warning.get_by_role("link", name="Make the limits yours")
    assert link.get_attribute("href") == "starter-preview.html"
    assert not page.is_visible("#side-list")
    assert _marks(page) == [] and not _is_read(page)

    warning.get_by_role("button", name="Got it").click()
    page.wait_for_selector("#side-list", state="visible")
    assert _marks(page) == [{"review_id": REVIEW_ID, "warning": "unedited_starter"}]
    assert _is_read(page)

    page.click("#read-first button")
    assert warning.is_visible()
    warning.get_by_role("button", name="All labels").click()
    assert page.is_visible("#side-list") and not warning.is_visible()


def test_the_hidden_text_row_opens_in_the_column_and_shows_the_text(
    page: Page, fake: Any, pages_root: Path
) -> None:
    review = _ready_with_hidden_text()
    view = _view(review)
    view["view"]["read_first"].update({"hidden_text": True, "hidden_count": 1})
    _open(page, fake, pages_root, view, {"mark_warning_read": {}, "get_review": review})
    page.click("#read-first button")

    warning = page.get_by_role("region", name="1 piece of hidden text")
    words = (
        "This contract contains hidden text (outlined in the contract). "
        "It may be trying to fool this review."
    )
    assert warning.locator(".detail-card:visible p").inner_text() == words

    warning.get_by_role("button", name="Show me").click()
    page.wait_for_function("() => window.__fake.calls.some(c => c.method === 'mark_warning_read')")
    assert _marks(page) == [{"review_id": REVIEW_ID, "warning": "hidden_text"}]
    assert warning.is_visible()
    in_view = page.locator("mark.hidden-text").evaluate(
        """mark => {
            const box = mark.getBoundingClientRect();
            return box.top >= 0 && box.bottom <= window.innerHeight;
        }"""
    )
    assert in_view

    page.keyboard.press("Escape")
    assert page.is_visible("#side-list")
    assert _is_read(page)
    assert page.evaluate("() => document.activeElement.closest('.warn-row') !== null")


def test_hidden_text_with_no_mark_on_the_page_does_not_say_outlined(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """A Word comment is no part of the text, so nothing is outlined and nothing can be shown."""
    review = _ready()
    comment: dict[str, Any] = {"span": None, "reason": "comment", "boxes": []}
    review["review"]["derived"]["read"]["hidden"] = [comment]
    view = _view(review)
    view["view"]["read_first"].update({"hidden_text": True, "hidden_count": 1})
    _open(page, fake, pages_root, view, {"mark_warning_read": {}, "get_review": review})
    page.click("#read-first button")

    warning = page.get_by_role("region", name="1 piece of hidden text")
    words = "This contract contains hidden text. It may be trying to fool this review."
    assert warning.locator(".detail-card:visible p").inner_text() == words
    assert warning.locator(".detail-card button:visible").all_inner_texts() == ["Got it"]

    warning.get_by_role("button", name="Got it").click()
    page.wait_for_selector("#side-list:visible")
    assert _marks(page) == [{"review_id": REVIEW_ID, "warning": "hidden_text"}]
    assert _is_read(page)


def test_the_unloaded_document_row_opens_its_dialog(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_warnings(page, fake, pages_root, unloaded_documents=["Master Agreement"])
    page.click("#read-first button")

    dialog = page.get_by_role("dialog", name="“Master Agreement” isn't loaded")
    words = (
        "This contract refers to it, and it can change any result here, such as the liability "
        "cap. Ask the other side for it and read it before you sign."
    )
    assert dialog.locator("p").inner_text() == words
    page.keyboard.press("Escape")
    assert _marks(page) == [] and not _is_read(page)

    page.click("#read-first button")
    dialog.get_by_role("button", name="Got it").click()
    page.wait_for_selector("#read-first li.is-read")
    mark = {"warning": "unloaded_document", "name": "Master Agreement"}
    assert _marks(page) == [{"review_id": REVIEW_ID, **mark}]
    assert _is_read(page)
    page.click("#read-first button")
    assert dialog.is_visible()


def test_a_label_opened_from_the_contract_takes_the_place_of_a_warning(
    page: Page, fake: Any, pages_root: Path
) -> None:
    """The column shows one thing at a time (design system, principle 12)."""
    _open_warnings(page, fake, pages_root, unedited_starter=True)
    page.click("#read-first button")
    page.locator("#sheets .pin").first.click()

    assert page.is_visible("#detail")
    assert not page.get_by_role("region", name="Example playbook, unedited").is_visible()
    page.keyboard.press("Escape")
    assert page.is_visible("#side-list")


def test_not_covered_row_shows_the_number_once(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["not_covered"] = [
        {"clause_id": "1.1", "clause_type": "Definitions", "first_line": "1.1 In this Agreement"}
    ]
    _open(page, fake, pages_root, view)

    row = str(page.locator("#tab-grey li a").text_content())
    assert row.count("1.1") == 1
    assert "In this Agreement" in row


def test_a_read_mark_comes_from_the_engine_and_goes_to_it(
    page: Page, fake: Any, pages_root: Path
) -> None:
    review = _ready_with_hidden_text()
    view = _view(review)
    first = view["view"]["read_first"]
    first.update({"hidden_text": True, "hidden_count": 3, "unloaded_documents": ["Master"]})
    first["read"] = [{"warning": "unloaded_document", "name": "Master"}]
    _open(page, fake, pages_root, view, {"get_review": review})

    rows = page.locator("#read-first li")
    assert rows.filter(has_text="Master not loaded").evaluate("li => li.matches('.is-read')")
    hidden = rows.filter(has_text="3 pieces of hidden text")
    assert not hidden.evaluate("li => li.matches('.is-read')")
    hidden.get_by_role("button").click()
    page.get_by_role("button", name="Show me").click()
    page.get_by_role("button", name="All labels").click()
    page.wait_for_selector("#read-first .is-read >> nth=1")

    sent = [
        c for c in page.evaluate("() => window.__fake.calls") if c["method"] == "mark_warning_read"
    ]
    assert sent[0]["params"] == {"review_id": REVIEW_ID, "warning": "hidden_text"}


def test_a_read_warning_is_fainter_than_an_unread_one(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open_warnings(
        page,
        fake,
        pages_root,
        hidden_text=True,
        hidden_count=1,
        unedited_starter=True,
        read=[{"warning": "hidden_text", "name": None}],
    )

    read, unread = page.locator("#read-first .what").evaluate_all(
        "all => all.map(one => getComputedStyle(one).color)"
    )
    assert read != unread


@pytest.mark.parametrize("name", ["review.html", "output.html"])
def test_every_dialog_has_space_around_its_text(
    page: Page, fake: Any, pages_root: Path, name: str
) -> None:
    fake(page, {"get_review": _ready(), "get_review_view": _view(_ready())}, [])
    page.goto((pages_root / name).as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_timeout(300)
    assert f"/{name}?" in page.url

    tight = page.evaluate("""() => {
        const all = [...document.querySelectorAll("dialog[aria-labelledby]")];
        const gap = dialog => {
          const title = document.getElementById(dialog.getAttribute("aria-labelledby"));
          dialog.showModal();
          const left = title.getBoundingClientRect().left - dialog.getBoundingClientRect().left;
          dialog.close();
          return left;
        };
        return all.filter(dialog => gap(dialog) < 16).map(dialog => dialog.id);
      }""")
    assert tight == []


def test_a_conditional_yes_card_shows_its_condition_too(
    page: Page, fake: Any, pages_root: Path
) -> None:
    # S10B-M1-T5 (owner item 2): the card shows the condition after the quote.
    review = _ready()
    read_text = review["review"]["derived"]["read"]["text"]
    clause_id = review["review"]["derived"]["split"][0]["id"]
    view = _view(review)
    position = view["view"]["positions"][0]
    position["reasons"] = ["conditional_yes"]
    position["evidence"] = [
        {"clause_id": clause_id, "start": 0, "end": 10},
        {"clause_id": clause_id, "start": 20, "end": 30},
    ]
    _open(page, fake, pages_root, view)

    page.click('#tab-labels li[data-pid="1"]')
    quotes = page.locator(".detail-card:visible blockquote")
    shown = [text.strip() for text in quotes.all_inner_texts()]
    assert shown == [read_text[0:10].strip(), read_text[20:30].strip()]
