"""Page tests for the detail panel, Change it, notes and Undo (S12B-M5-T3)."""

import json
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
                "panel": [
                    {"part": "lead", "text": "Lead text", "written_by": "code"},
                    {"part": "source_line", "text": "Source line", "written_by": "code"},
                    {"part": "what_to_check", "text": "Check this", "written_by": "code"},
                ],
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
    data = _view(_ready()) if view is None else view
    whole = {"get_review": _ready(), "get_review_view": data}
    whole.update(table or {})
    fake(page, whole, [])
    page.goto((pages_root / "review.html").as_uri() + "?review=" + REVIEW_ID)
    page.wait_for_selector("#list-walk li")
    page.click("#list-walk li a")
    page.wait_for_selector("#detail-body .detail-card")


def _calls(page: Page) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], page.evaluate("() => window.__fake.calls"))


def _last(page: Page, method: str) -> dict[str, Any] | None:
    found = [call for call in _calls(page) if call["method"] == method]
    return found[-1] if found else None


def test_panel_shows_each_part(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    text = page.eval_on_selector("#detail-body", "element => element.textContent")
    assert "Lead text" in text
    assert "Check this" in text
    assert "Source line" in text


def test_panel_text_goes_through_restore_text(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={
            "restore_text": {"texts": ["Restored lead", "Restored source", "Restored check", ""]}
        },
    )
    page.wait_for_function("() => document.body.innerText.includes('Restored lead')")

    text = page.inner_text("#detail-body")
    assert "Restored lead" in text
    assert "Lead text" not in text


def test_ai_label_says_ai_judgment(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][0]["pencilled"] = True
    view["view"]["positions"][0]["written_by"] = "ai"
    _open(page, fake, pages_root, view)

    assert "AI judgment" in page.inner_text("#detail-body")


def test_source_line_is_under_more(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    assert "Source line" in page.eval_on_selector(
        "#detail-body details.more", "element => element.textContent"
    )


def test_show_on_the_page_marks_the_evidence(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)
    clause_id = _view(_ready())["view"]["positions"][0]["clause_ids"][0]

    page.click("#detail-body button:has-text('Show on the page')")
    assert page.locator(f"#c-{clause_id} mark.evidence-mark").count() >= 1


def test_show_on_the_page_leaves_the_clause_in_sight(
    page: Page, fake: Any, pages_root: Path
) -> None:
    # ux-copy 4.7: the link scrolls the contract to the clause. The bars at the top stay in place,
    # so a clause at the very top of the window would lie behind them.
    page.set_viewport_size({"width": 1280, "height": 400})
    _open(page, fake, pages_root)
    clause_id = _view(_ready())["view"]["positions"][0]["clause_ids"][0]

    page.click("#detail-body button:has-text('Show on the page')")
    is_in_sight = page.evaluate(
        """id => {
          const mark = document.querySelector("#" + CSS.escape("c-" + id) + " mark.evidence-mark");
          const box = mark.getClientRects()[0];
          const top = document.elementFromPoint(box.left + 2, box.top + box.height / 2);
          return top !== null && mark.contains(top);
        }""",
        clause_id,
    )
    assert is_in_sight


def test_looks_right_calls_set_label(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"set_label": {"status": "ready_to_check", "checked": 1, "total": 4}},
    )

    page.click("#detail-body button[data-decision='looks_right']")
    page.wait_for_timeout(200)
    call = _last(page, "set_label")
    assert call is not None
    assert call["params"]["decision"] == "looks_right"
    assert call["params"]["position_id"] == "1"


def test_change_it_needs_a_level(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"set_label": {"status": "ready_to_check", "checked": 1, "total": 4}},
    )

    page.click("#change-it")
    page.click("#change-save")
    page.wait_for_timeout(100)
    assert _last(page, "set_label") is None


def test_change_it_sends_your_label(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"set_label": {"status": "ready_to_check", "checked": 1, "total": 4}},
    )

    page.click("#change-it")
    page.check("#change-levels input[value='preferred']")
    page.click("#change-save")
    page.wait_for_timeout(200)
    call = _last(page, "set_label")
    assert call is not None
    assert call["params"]["decision"] == "changed"
    assert call["params"]["your_label"] == "preferred"


def test_note_saves_on_blur(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"set_note": {"status": "ready_to_check", "checked": 0, "total": 4}},
    )

    page.click("#detail-body .note-link")
    page.fill("#note", "A note")
    page.eval_on_selector("#note", "element => element.dispatchEvent(new Event('blur'))")
    page.wait_for_timeout(200)
    call = _last(page, "set_note")
    assert call is not None
    assert call["params"]["note"] == "A note"


def test_an_empty_note_waits_behind_its_link(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    assert page.locator("#note").is_visible() is False
    page.click("#detail-body .note-link")

    assert page.locator("#note").is_visible()
    assert page.locator("#detail-body .note-link").is_visible() is False
    assert page.evaluate("() => document.activeElement.id") == "note"


def test_a_saved_note_shows_at_once(page: Page, fake: Any, pages_root: Path) -> None:
    ready = _ready()
    view = _view(ready)
    view["view"]["positions"][0]["check"] = {
        "decision": None,
        "your_label": None,
        "note": "Ask Sam",
    }
    _open(page, fake, pages_root, table={"get_review_view": view})
    page.wait_for_function("() => document.getElementById('note').value !== ''")

    assert page.locator("#note").is_visible()
    assert page.input_value("#note") == "Ask Sam"


def test_note_over_limit_is_cut(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"set_note": {"status": "ready_to_check", "checked": 0, "total": 4}},
    )

    page.eval_on_selector(
        "#note",
        "element => {"
        " element.value = 'x'.repeat(2500);"
        " element.dispatchEvent(new Event('blur')); }",
    )
    page.wait_for_timeout(200)
    call = _last(page, "set_note")
    assert call is not None
    assert len(call["params"]["note"]) == 2000


def test_undo_calls_undo_label(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"undo_label": {"status": "ready_to_check", "checked": 0, "total": 4}},
    )

    page.click("#change-undo")
    page.wait_for_timeout(200)
    call = _last(page, "undo_label")
    assert call is not None
    assert call["params"] == {"review_id": REVIEW_ID, "position_id": "1"}


def test_after_a_call_the_pie_updates(page: Page, fake: Any, pages_root: Path) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={"set_label": {"status": "ready_to_check", "checked": 1, "total": 4}},
    )

    page.click("#detail-body button[data-decision='looks_right']")
    page.wait_for_function(
        "() => document.getElementById('checked-text').textContent === '1 of 4 positions checked'"
    )


def test_hostile_panel_and_note_stay_text(page: Page, fake: Any, pages_root: Path) -> None:
    hostile = "<img src=x onerror=window.hit=1>"
    view = _view(_ready())
    view["view"]["positions"][0]["panel"][0]["text"] = hostile
    view["view"]["positions"][0]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": hostile,
    }
    _open(page, fake, pages_root, view)

    assert page.evaluate("() => window.hit") is None
    assert page.locator("#detail-body img").count() == 0


SVG_NS = "http://www.w3.org/2000/svg"


def test_ai_label_is_dashed_on_pin_and_stamp(page: Page, fake: Any, pages_root: Path) -> None:
    view = _view(_ready())
    view["view"]["positions"][0]["pencilled"] = True
    _open(page, fake, pages_root, view)

    assert page.locator("#list-walk li .pin.pencilled").count() == 1
    assert page.locator("#sheets .pin.pencilled").count() == 1
    assert page.locator("#detail-body .stamp.pencilled").count() == 1


def test_human_label_is_not_dashed(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    assert page.locator("#list-walk li .pin.pencilled").count() == 0
    assert page.locator("#sheets .pin.pencilled").count() == 0
    assert page.locator("#detail-body .stamp.pencilled").count() == 0


def test_note_then_looks_right_makes_one_call_and_one_panel(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(
        page,
        fake,
        pages_root,
        table={
            "set_note": {"status": "ready_to_check", "checked": 0, "total": 4},
            "set_label": {"status": "ready_to_check", "checked": 1, "total": 4},
        },
    )

    page.click("#detail-body .note-link")
    page.fill("#note", "A note")
    page.click("#detail-body button[data-decision='looks_right']")
    page.wait_for_timeout(400)
    labels = [call for call in _calls(page) if call["method"] == "set_label"]
    assert len(labels) == 1
    assert page.locator("#note").count() == 1


def test_stamp_and_what_to_check_icons_are_svg(page: Page, fake: Any, pages_root: Path) -> None:
    _open(page, fake, pages_root)

    icons = page.evaluate(
        """() => {
            const stamp = document.querySelector('#detail-body .stamp .mark svg');
            const check = document.querySelector('#detail-body .notice svg.icon');
            return {
                stampNs: stamp.namespaceURI,
                stampHref: stamp.querySelector('use').getAttribute('href'),
                checkNs: check.namespaceURI,
                checkHref: check.querySelector('use').getAttribute('href'),
                checkClass: check.getAttribute('class'),
            };
        }"""
    )
    assert icons["stampNs"] == SVG_NS
    assert icons["stampHref"] == "#i-x"
    assert icons["checkNs"] == SVG_NS
    assert icons["checkHref"] == "#i-search"
    assert icons["checkClass"] == "icon"


def test_emoji_before_a_clause_and_an_evidence_span(
    page: Page, fake: Any, pages_root: Path
) -> None:
    review = _ready()
    review["review"]["derived"]["read"]["text"] = "😀 First. Second."
    review["review"]["derived"]["read"]["hidden"] = []
    review["review"]["derived"]["split"] = [
        {"id": "a", "number": None, "heading": None, "span": {"start": 2, "end": 8}},
        {"id": "b", "number": None, "heading": None, "span": {"start": 9, "end": 16}},
    ]
    view = _view(review)
    view["view"]["positions"][0]["evidence"] = [{"clause_id": "b", "start": 9, "end": 16}]
    _open(page, fake, pages_root, view, table={"get_review": review})

    assert page.eval_on_selector("#c-a .text", "element => element.textContent") == "First."
    assert page.eval_on_selector("#c-b .text", "element => element.textContent") == "Second."
    quote = page.eval_on_selector("#detail-body blockquote.quote", "element => element.textContent")
    assert quote == "Second."


def test_clause_without_a_number_shows_only_its_heading(
    page: Page, fake: Any, pages_root: Path
) -> None:
    _open(page, fake, pages_root)

    line = page.locator("#detail-body .evidence p").first.text_content()
    assert line == "Development Services Agreement"


# The engine answers a decision with the review as it is after it, so the view changes.
# HOLD_CALLS names the calls that wait until the test calls window.__go(); after that
# no call waits. The view of get_review_view is the one from before the decision until
# set_label has been called, then the one after it (S12D-M4-T6).
HOLD_SCRIPT = """(args) => {
  const api = window.pywebview.api;
  const base = api.call;
  const held = [];
  let holding = true;
  let decided = false;
  window.__go = () => {
    holding = false;
    for (const release of held.splice(0)) release();
  };
  api.call = (method, params) => {
    if (method === "set_label") decided = true;
    let pending;
    if (method === "get_review_view" && decided) {
      pending = Promise.resolve({ ok: true, result: { view: args.after } });
    } else {
      pending = base(method, params);
    }
    if (!holding || !args.holdCalls.includes(method)) return pending;
    return new Promise(resolve => held.push(() => pending.then(resolve)));
  };
}"""


def _after_looks_right(view: dict[str, Any]) -> dict[str, Any]:
    """The view after position 1 is marked looks right, with one checked of four."""
    after: dict[str, Any] = json.loads(json.dumps(view))
    after["view"]["positions"][0]["check"] = {
        "decision": "looks_right",
        "your_label": None,
        "note": None,
    }
    after["view"]["checked"] = 1
    return after


def _looks_right_then_next(page: Page, fake: Any, pages_root: Path, hold: list[str]) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    view = _view(_ready())
    after = _after_looks_right(view)
    table = {
        "set_label": {"status": "ready_to_check", "checked": 1, "total": 4},
        "restore_text": {"texts": []},
    }
    _open(page, fake, pages_root, table=table)
    page.evaluate(HOLD_SCRIPT, {"after": after["view"], "holdCalls": hold})

    # The window is scrolled to the top, so the panel's buttons are below it. The clicks are
    # made by script, which would scroll the buttons into view by itself.
    page.evaluate("() => window.scrollTo(0, 0)")
    assert page.evaluate("() => window.scrollY") == 0
    page.evaluate("() => { document.getElementById('side').scrollTop = 100000; }")
    app_bar_top = page.evaluate(
        "() => document.querySelector('.appbar').getBoundingClientRect().top"
    )
    page.evaluate(
        "() => document.querySelector(\"#detail-body button[data-decision='looks_right']\").click()"
    )
    page.evaluate("() => window.__go()")
    page.wait_for_timeout(600)
    # The app bar stays where it is: only the column scrolls, not the whole page.
    assert (
        page.evaluate("() => document.querySelector('.appbar').getBoundingClientRect().top")
        == app_bar_top
    )


def _assert_next_panel_is_usable(page: Page) -> None:
    assert page.inner_text("#detail-title").startswith("Position 2")
    assert page.locator("#tab-labels li.selected").get_attribute("data-pid") == "2"
    # The new label starts at the top of the column, as its title shows.
    offset = page.evaluate(
        "() => document.getElementById('detail-title').getBoundingClientRect().top"
        " - document.getElementById('side').getBoundingClientRect().top"
    )
    assert 0 <= offset < 60, offset
    decide = page.locator(
        "#detail-body button[data-decision='looks_right'], "
        "#detail-body button[data-decision='ask_about_it']"
    )
    assert decide.count() == 1
    assert decide.is_visible()
    sent = [call for call in _calls(page) if call["method"] == "set_label"]
    assert len(sent) == 1
    assert sent[0]["params"]["position_id"] == "1"
    assert sent[0]["params"]["decision"] == "looks_right"


@pytest.mark.parametrize(
    "hold",
    [
        ["set_label"],
        ["get_review_view"],
        ["restore_text"],
        ["set_label", "get_review_view", "restore_text"],
    ],
    ids=["set_label", "get_review_view", "restore_text", "all_together"],
)
def test_looks_right_goes_on_to_the_next_label_when_answers_are_slow(
    page: Page, fake: Any, pages_root: Path, hold: list[str]
) -> None:
    _looks_right_then_next(page, fake, pages_root, hold)

    _assert_next_panel_is_usable(page)


def test_a_decision_that_is_not_saved_stays_on_its_label(
    page: Page, fake: Any, pages_root: Path
) -> None:
    # ux-copy 4.7, Decision: the next unchecked label opens once the decision is saved. A decision
    # the engine refuses leaves the user on the same label.
    table = {"set_label": {"error": {"code": "internal", "context": {}}}}
    _open(page, fake, pages_root, table=table)
    # _open has opened the first label already.
    page.wait_for_selector("#detail-body button[data-decision='looks_right']")
    first = page.inner_text("#detail-title")
    page.click("#detail-body button[data-decision='looks_right']")
    page.wait_for_timeout(400)
    # A code with no words opens the error page (ux-copy 4.16); otherwise the label stays open.
    if "error.html" in page.url:
        return
    assert page.inner_text("#detail-title") == first, "the decision moved on before it was saved"
