"""The playbook editor on the real engine: a blank playbook is saved and read back (S12C-M5-T6)."""

import json
import sys
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, expect

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"


def test_a_blank_playbook_is_saved_and_read_back(page: Page, tmp_path: Path) -> None:
    client = install(page, tmp_path / "engine", tmp_path / "none.txt", tmp_path / "none.pdf")
    try:
        page.goto((PAGES / "playbook-editor.html").as_uri() + "?state=blank")
        page.fill("#pb-name", "Design retainer")
        page.fill("#pb-side", "service provider")
        page.fill("#pos-topic", "Late payment fee exists")
        page.select_option("#pos-type", "yes_no")
        page.fill("#pos-why", "Without a fee, paying late costs nothing.")
        page.click("#add-position")
        page.fill("#pos-topic", "Notice to end")
        page.fill("#n-pref", "15")
        page.fill("#n-accept", "10")
        expect(page.locator("#problems")).to_have_text(
            "Position 2: Acceptable has to be more than 15, the preferred limit."
        )
        page.fill("#n-accept", "30")
        expect(page.locator("#save")).to_be_enabled()
        page.click("#save")
        page.wait_for_url("**/playbook-editor.html?id=*")

        page.reload()
        page.click("#position-list [data-id='p1']")
        expect(page.locator("#pos-why")).to_have_value("Without a fee, paying late costs nothing.")
        playbook_id = page.url.split("?id=")[1]
        answer: Any = client.call("get_playbook", {"playbook_id": playbook_id})
        assert [one["topic"] for one in json.loads(answer["file"])["positions"]] == [
            "Late payment fee exists",
            "Notice to end",
        ]
    finally:
        client.close()
