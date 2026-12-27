"""The practice review in the window, on the real engine with no saved key (S12C-M6-T3)."""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"


@pytest.fixture(autouse=True)
def engine(page: Page, tmp_path: Path) -> Iterator[None]:
    client = install(page, tmp_path / "engine", tmp_path / "none.txt", tmp_path / "none.pdf")
    yield
    client.close()


def _open(page: Page) -> None:
    page.goto((PAGES / "index.html").as_uri())
    page.click(".first-action a")
    page.wait_for_url("**/review.html?review=" + "0" * 32)
    expect(page.locator("#review-name")).to_have_text("Practice review")


def test_the_wrong_label_is_found_and_fixed(page: Page) -> None:
    _open(page)
    expect(page.locator("#banner-practice")).to_be_visible()
    expect(page.locator("#banner-playbook-changed")).to_be_hidden()
    expect(page.locator("#list-preferred")).to_contain_text("My liability is capped")
    # Output works in the practice review too, so its button shows (S12D-M4-T6).
    expect(page.locator("#output-button")).to_be_visible()

    page.click('.label-list li[data-pid="10"]')
    title = "Practice review · Position 10 · My liability is capped"
    expect(page.locator("#detail-title")).to_have_text(title)
    body = page.locator("#detail-body")
    expect(body).to_contain_text("You found it. This label was wrong: § 11.1")
    expect(body.locator("blockquote")).to_contain_text("is unlimited")
    expect(body).not_to_contain_text("names no other document")

    page.click("#fix-planted")
    expect(page.locator("#fix-planted")).to_have_count(0)
    page.reload()
    expect(page.locator("#title-pie")).to_be_visible()
    page.click('.label-list li[data-pid="10"]')
    expect(page.locator("#detail-body")).to_contain_text("You found it.")
    expect(page.locator("#fix-planted")).to_have_count(0)


def test_the_practice_review_offers_no_ai(page: Page) -> None:
    _open(page)
    page.click("#more")
    expect(page.locator("#menu-start-over")).to_be_visible()
    expect(page.locator("#menu-rerun")).to_be_hidden()
    page.keyboard.press("Escape")

    page.click('.label-list li[data-pid="1"]')
    page.click("#rewrite-clause")
    expect(page.locator("#rw-text")).to_be_visible()
    expect(page.locator("#rw-by-ai")).to_be_hidden()


def test_home_lists_it_like_any_review(page: Page) -> None:
    _open(page)
    page.goto((PAGES / "home.html").as_uri())

    expect(page.locator("tbody td.name")).to_have_text("Practice review")


def test_output_opens_a_message_in_the_practice_review(page: Page) -> None:
    _open(page)

    page.click("#output-button")
    page.wait_for_url("**/output.html?review=" + "0" * 32)
    expect(page.locator("#message-text")).not_to_have_value("")
