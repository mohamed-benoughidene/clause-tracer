"""The whole journey on the real engine, without the window (S12B-M4-T4)."""

import shutil
import sys
from pathlib import Path

from playwright.sync_api import Page

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"
JOURNEY_MS = 120_000
STUB = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Review</title></head>'
    "<body></body></html>"
)


def test_journey_from_file_to_review_ready(page: Page, tmp_path: Path) -> None:
    pages = tmp_path / "pages"
    shutil.copytree(PAGES, pages)
    (pages / "review.html").write_bytes(STUB.encode("utf-8"))
    contract = tmp_path / "contract.txt"
    contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
    client = install(page, tmp_path / "engine", contract, tmp_path / "report.pdf")
    page.set_default_timeout(JOURNEY_MS)
    try:
        page.goto((pages / "boot.html").as_uri())
        page.wait_for_url("**/index.html", timeout=JOURNEY_MS)
        page.click('[data-act="to-key"]')
        page.fill("#key", "sk-or-v1-test-key")
        page.click("#save-key")
        page.wait_for_url("**/home.html", timeout=JOURNEY_MS)
        page.click('a[href="new-review.html"]')
        page.wait_for_url("**/new-review.html", timeout=JOURNEY_MS)
        page.click('.dropzone [data-act="pick-file"]')
        page.wait_for_selector("#file-panel:not([hidden])", timeout=JOURNEY_MS)
        page.fill("#party-name-0", "Brightline Studio Ltd")
        page.fill("#party-name-1", "Karim Benali")
        page.check(".party-option input >> nth=0")
        page.click('[data-act="continue"]')
        page.wait_for_url("**/contract-check.html?review=*", timeout=JOURNEY_MS)
        page.click('[data-act="continue"]')
        page.wait_for_url("**/privacy-check.html?review=*", timeout=JOURNEY_MS)
        page.click('[data-act="start"]')
        page.wait_for_url("**/review.html?review=*", timeout=JOURNEY_MS)
    finally:
        client.close()
