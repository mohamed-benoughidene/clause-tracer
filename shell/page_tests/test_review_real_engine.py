"""Home and the review on the real engine: a name, a Read mark and a suggestion stay (S12C-M5)."""

import sys
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, expect

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from clause_tracer_shell.client import EngineClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"
READY_SECONDS = 60


@pytest.fixture
def engine(page: Page, tmp_path: Path) -> Iterator[EngineClient]:
    client = install(page, tmp_path / "engine", tmp_path / "none.txt", tmp_path / "none.pdf")
    yield client
    client.close()


def _status(engine: EngineClient, review_id: str) -> str:
    review: Any = engine.call("get_review", {"review_id": review_id})
    return str(review["review"]["row"]["status"])


@pytest.fixture
def review_id(engine: EngineClient) -> str:
    one = uuid.uuid4().hex
    party = {"name": "Karim Benali", "address": None, "yours": True}
    draft = {"review_id": one, "path": str(SAMPLE_CONTRACT), "parties": [party]}
    engine.call("create_draft", draft)
    engine.call("update_draft", {"review_id": one, "confirm": True})
    engine.call("start_review", {"review_id": one})
    give_up = time.monotonic() + READY_SECONDS
    while _status(engine, one) != "ready_to_check":
        assert time.monotonic() < give_up
        time.sleep(0.2)
    return one


def test_a_new_name_shows_on_home(page: Page, engine: EngineClient, review_id: str) -> None:
    page.goto((PAGES / "home.html").as_uri())
    page.click('[data-menu="row-menu"]')
    page.click('#row-menu [data-act="rename"]')
    page.fill("#rename-input", "Brightline web build")
    page.click("#rename-save")

    expect(page.locator("tbody td.name")).to_have_text("Brightline web build")
    page.reload()
    expect(page.locator("tbody td.name")).to_have_text("Brightline web build")


def test_a_read_mark_stays_after_a_reload(page: Page, engine: EngineClient, review_id: str) -> None:
    page.goto((PAGES / "review.html").as_uri() + "?review=" + review_id)
    row = page.locator("#read-first li").first
    row.get_by_role("button").click()
    page.get_by_role("button", name="Got it").click()
    expect(row.locator(".tick svg")).to_have_count(1)

    page.reload()
    expect(page.locator("#read-first li").first.locator(".tick svg")).to_have_count(1)


def test_a_typed_suggestion_stays_after_a_reload(
    page: Page, engine: EngineClient, review_id: str
) -> None:
    page.goto((PAGES / "review.html").as_uri() + "?review=" + review_id)
    page.click("#list-walk li a")
    page.click("#rewrite-clause")
    page.click("#rw-by-hand")
    page.fill("#rw-text", "Karim Benali is paid within 15 days of the invoice date.")
    page.click("#rewrite-use")
    page.wait_for_selector("#rewrite", state="hidden")

    page.reload()
    page.wait_for_selector("#list-walk li a")
    page.click("#more")
    page.click("#menu-suggestions")
    expect(page.locator("#sug-list .sug-card")).to_contain_text(
        "Karim Benali is paid within 15 days"
    )
    expect(page.locator("#sug-list .sug-card")).to_contain_text("Written by you")


def test_start_over_opens_new_review_with_the_same_contract(
    page: Page, engine: EngineClient, review_id: str
) -> None:
    """The party must be picked again, and Home lists the old review beside the new draft."""
    page.goto((PAGES / "review.html").as_uri() + "?review=" + review_id)
    page.click("#more")
    page.click("#menu-start-over")
    page.click("#start-over-yes")
    page.wait_for_url("**/new-review.html?review=*")

    expect(page.locator("#file-panel")).to_contain_text(SAMPLE_CONTRACT.name)
    expect(page.locator("#party-name-0")).not_to_have_value("")
    assert page.locator('input[name="party"]:checked').count() == 0
    assert page.url.rsplit("=", 1)[-1] != review_id
    assert _status(engine, review_id) == "ready_to_check"

    page.goto((PAGES / "home.html").as_uri())
    expect(page.locator('tr[data-group="ready"]')).to_have_count(1)
    expect(page.locator('tr[data-group="draft"]')).to_have_count(1)
