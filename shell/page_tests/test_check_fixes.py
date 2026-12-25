"""The two check screens on the real engine: every fix is saved and shown (S12C-M4)."""

import re
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from clause_tracer_shell.client import EngineClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"
# The emoji is one character and two UTF-16 units, so a page that mixes them cuts too late.
CONTRACT = """11. Fees \U0001f600
11.1 The Agency pays Karim Benali each month. The Agency keeps a record of every payment.
11.2 The Agency repays the travel costs. Send them to post@brightline.example.
12. Term and end
12.1 Either party may end this Agreement with 14 days' written
12.2 notice. If the Agency ends this Agreement, no payment is due.
Schedule 1: Services
The Developer builds a website.
"""


@pytest.fixture
def engine(page: Page, tmp_path: Path) -> Iterator[EngineClient]:
    client = install(page, tmp_path / "engine", tmp_path / "none.txt", tmp_path / "none.pdf")
    yield client
    client.close()


def _open(page: Page, engine: EngineClient, name: str) -> None:
    review_id = uuid.uuid4().hex
    party = {"name": "Karim Benali", "address": None, "yours": True}
    engine.call("create_draft", {"review_id": review_id, "text": CONTRACT, "parties": [party]})
    page.goto((PAGES / name).as_uri() + "?review=" + review_id)


def _box(page: Page, number: str) -> str:
    """The id of the box with this printed number."""
    box = page.locator(".box").filter(
        has=page.locator(".box-num", has_text=re.compile(rf"^{re.escape(number)}$"))
    )
    return f"#{box.get_attribute('id')}"


def test_fix_it_moves_the_word_and_undo_brings_it_back(page: Page, engine: EngineClient) -> None:
    _open(page, engine, "contract-check.html")
    card = page.locator('[data-state="cut-box"]')
    expect(card).to_contain_text(
        "12.1 ends mid-sentence and 12.2 starts with its end. “notice.” probably belongs at the "
        "end of 12.1."
    )

    card.get_by_text("Fix it").click()

    expect(card).to_contain_text("Fixed. 12.1 and 12.2 each hold one whole sentence now.")
    expect(page.locator(_box(page, "12.2") + " .box-text")).to_have_text(
        "If the Agency ends this Agreement, no payment is due."
    )
    page.reload()
    card.get_by_text("Undo").click()
    expect(card).to_contain_text("12.1 ends mid-sentence")


def test_a_click_and_the_key_s_split_at_the_word(page: Page, engine: EngineClient) -> None:
    _open(page, engine, "contract-check.html")
    text = page.locator(_box(page, "11.1") + " .box-text")
    expect(text).to_contain_text("The Agency keeps")
    # The middle of the first "The" of the second sentence.
    spot = text.evaluate(
        """element => {
          const node = element.firstChild;
          const at = node.data.indexOf("The Agency keeps") + 1;
          const range = document.createRange();
          range.setStart(node, at);
          range.setEnd(node, at + 1);
          const box = range.getBoundingClientRect();
          return { x: box.left + 1, y: box.top + box.height / 2 };
        }"""
    )
    page.mouse.click(spot["x"], spot["y"])
    expect(page.locator("#cut-word")).to_have_text("“The”")

    page.keyboard.press("s")

    expect(text).to_have_text("The Agency pays Karim Benali each month.")
    expect(page.locator("#toast")).to_have_text("Split at the cursor")
    page.locator('[data-state="can-undo"] button').click()
    expect(text).to_contain_text("The Agency keeps")


def test_the_arrows_choose_the_place_and_m_merges(page: Page, engine: EngineClient) -> None:
    _open(page, engine, "contract-check.html")
    box = page.locator(_box(page, "11.1"))
    expect(box.get_by_label("Split box 11.1")).to_be_disabled()
    box.focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    expect(page.locator("#cut-word")).to_have_text("“pays”")
    expect(box.get_by_label("Split box 11.1")).to_be_enabled()

    page.keyboard.press("m")

    expect(page.locator("#toast")).to_have_text("Merged 11.1 and 11.2")
    expect(page.locator(_box(page, "11.1") + " .box-text")).to_contain_text("travel costs")
    expect(page.locator(_box(page, "11.1"))).to_be_focused()


def test_a_box_dragged_onto_the_next_one_joins_it(page: Page, engine: EngineClient) -> None:
    _open(page, engine, "contract-check.html")
    first, third = _box(page, "11.1"), _box(page, "12.1")
    count = page.locator(".box").count()

    page.drag_and_drop(first + " .grip", third + " .box-text")
    page.drag_and_drop(first + " .grip", _box(page, "11.2") + " .box-text")

    expect(page.locator("#toast")).to_have_text("Merged 11.1 and 11.2")
    expect(page.locator(".box")).to_have_count(count - 1)


def test_the_schedules_row_names_them(page: Page, engine: EngineClient) -> None:
    _open(page, engine, "contract-check.html")

    expect(page.locator(".facts")).to_contain_text("Schedule 1")


def test_a_heading_can_be_split(page: Page, engine: EngineClient) -> None:
    _open(page, engine, "contract-check.html")
    box = page.locator(_box(page, "12"))
    count = page.locator(".box").count()
    box.focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#cut-word")).to_have_text("“and”")

    page.keyboard.press("s")

    expect(page.locator(".box")).to_have_count(count + 1)
    expect(page.locator(_box(page, "12") + " .box-text")).to_have_text("Term")
