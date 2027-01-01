"""New review keeps what the user typed while "Copy a starter" is open.

The real Api holds the text, so these tests use it with the real engine. The pages go back and
forth as a person does: the link, then the copy or the way back.
"""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"
NEW_REVIEW = (PAGES / "new-review.html").as_uri()
CONTRACT = HERE.parents[1] / "src/clause_tracer/ingest/samples/developer-agreement.txt"
PASTED = "1. Payment\n\nInvoices will be paid within 60 days.\n  Two spaces stay."


@pytest.fixture
def new_review(page: Page, tmp_path: Path) -> Iterator[Page]:
    client = install(page, tmp_path / "engine", CONTRACT, tmp_path / "none.pdf")
    try:
        page.goto(NEW_REVIEW)
        expect(page.locator("#playbook option").first).to_be_attached()
        yield page
    finally:
        client.close()


def _names(page: Page) -> list[str]:
    fields = page.locator('input[id^="party-name-"]')
    return [fields.nth(index).input_value() for index in range(fields.count())]


def _open_starter(page: Page) -> None:
    page.click("#copy-starter-link")
    page.wait_for_url("**/starter-preview.html?*")
    expect(page.locator("tbody tr").first).to_be_visible()


def _go_back(page: Page) -> None:
    page.click(".back-link")
    page.wait_for_url("**/new-review.html*")


def test_a_pasted_contract_and_typed_parties_are_back_after_the_copy(new_review: Page) -> None:
    page = new_review
    page.click('[data-act="mode-paste"]')
    page.fill("#paste-inline", PASTED)
    page.fill("#party-name-0", "Karim Benali")
    page.fill("#party-address-0", "27 Rue Didouche Mourad, Algiers")
    page.fill("#party-name-1", "Brightline Studio Ltd")
    page.check(".party-option input >> nth=0")

    _open_starter(page)
    page.click("#copy-starter")
    page.wait_for_url("**/new-review.html?*playbook=*")

    expect(page.locator("#paste-inline")).to_have_value(PASTED)
    expect(page.locator("#paste-panel")).to_be_visible()
    assert _names(page) == ["Karim Benali", "Brightline Studio Ltd"]
    expect(page.locator("#party-address-0")).to_have_value("27 Rue Didouche Mourad, Algiers")
    expect(page.locator(".party-option input >> nth=0")).to_be_checked()
    copied = page.url.split("playbook=")[1].split("&")[0]
    expect(page.locator("#playbook")).to_have_value(copied)
    expect(page.locator('[data-act="continue"]').first).to_be_visible()


def test_names_typed_before_a_contract_are_back_on_the_way_back(new_review: Page) -> None:
    page = new_review
    page.fill("#party-name-0", "Karim Benali")

    _open_starter(page)
    _go_back(page)

    expect(page.locator("#party-name-0")).to_have_value("Karim Benali")
    expect(page.locator(".dropzone")).to_be_visible()


def test_changed_and_added_parties_of_a_chosen_file_are_back(new_review: Page) -> None:
    page = new_review
    page.click('.dropzone [data-act="pick-file"]')
    expect(page.locator("#party-name-1")).to_have_value("Karim Benali")
    page.fill("#party-name-0", "Brightline Studio Limited")
    page.click('[data-act="add-party"]')
    page.fill("#add-name", "Sarah Jones")
    page.click('[data-act="add-party-ok"]')
    page.check(".party-option input >> nth=1")

    _open_starter(page)
    _go_back(page)

    expect(page.locator("#file-panel")).to_contain_text("developer-agreement.txt")
    expect(page.locator("#party-name-2")).to_have_value("Sarah Jones")
    assert _names(page) == ["Brightline Studio Limited", "Karim Benali", "Sarah Jones"]
    expect(page.locator(".party-option input >> nth=1")).to_be_checked()
    # Another contract still takes away what the app itself filled in, and keeps the typed names.
    page.click('#file-panel [data-act="pick-file"]')
    expect(page.locator(".party-option input >> nth=1")).not_to_be_checked()
    assert {"Brightline Studio Limited", "Sarah Jones"} <= set(_names(page))


def test_the_text_does_not_come_back_in_another_new_review(new_review: Page) -> None:
    page = new_review
    page.click('[data-act="mode-paste"]')
    page.fill("#paste-inline", PASTED)
    page.fill("#party-name-0", "Karim Benali")
    _open_starter(page)

    page.goto(NEW_REVIEW)
    expect(page.locator("#playbook option").first).to_be_attached()
    expect(page.locator(".dropzone")).to_be_visible()
    assert _names(page) == ["", ""]

    page.goto(NEW_REVIEW + "?kept=1")
    expect(page.locator("#playbook option").first).to_be_attached()
    expect(page.locator(".dropzone")).to_be_visible()
    assert _names(page) == ["", ""]
