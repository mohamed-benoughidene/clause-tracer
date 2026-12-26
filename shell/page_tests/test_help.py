"""Page tests for Help and its links (S12B-M7-T6)."""

from pathlib import Path
from typing import Any

from playwright.sync_api import Page

PAGES_DIR = Path(__file__).resolve().parent.parent / "pages"
HELP = (PAGES_DIR / "help.html").as_uri()
LICENCE = "https://fsl.software/"


def _open(page: Page, fake: Any) -> None:
    fake(page, {}, [])
    page.goto(HELP)


def test_every_help_section_is_present(page: Page, fake: Any) -> None:
    _open(page, fake)

    for name in ("how", "words", "key", "sent", "protected", "shortcuts", "legal", "all-shortcuts"):
        assert page.locator("#" + name).count() == 1, name


def test_links_go_through_the_warning(page: Page, fake: Any) -> None:
    _open(page, fake)
    page.click('[data-act="open-licence"]')

    assert page.evaluate("() => document.getElementById('link-warning').open")
    assert page.evaluate("() => window.__fake.openLink") == []

    page.click('[data-act="open-link"]')
    page.wait_for_function("() => window.__fake.openLink.length === 1")
    assert page.evaluate("() => window.__fake.openLink[0]") == LICENCE


def test_no_remote_resource_is_loaded(page: Page, fake: Any) -> None:
    requested: list[str] = []
    page.on("request", lambda request: requested.append(request.url))
    _open(page, fake)
    page.wait_for_timeout(200)

    assert requested
    assert [url for url in requested if not url.startswith("file:")] == []


def test_no_article_50_denial(page: Page, fake: Any) -> None:
    _open(page, fake)
    text = page.evaluate("() => document.body.innerText")

    start = 0
    while True:
        place = text.find("Article 50", start)
        if place < 0:
            break
        around = text[max(0, place - 80) : place + 80]
        assert "does not apply" not in around
        start = place + 1


AI_ACT_SENTENCE = (
    "The EU AI Act's Article 50 sets transparency duties for AI systems. "
    "Clause Tracer's working position is that it is a provider, so Article 50 applies to it "
    "from the first release. Labels that the AI judged are marked as AI judgment."
)


def test_help_opens_the_practice_review_and_the_key_guide(page: Page, fake: Any) -> None:
    _open(page, fake)
    sample = page.locator("main a", has_text="Try a sample contract")
    guide = page.locator("main a", has_text="Open the key guide")

    assert sample.get_attribute("href") == "review.html?sample"
    assert guide.get_attribute("href") == "index.html?state=key#guide"
    guide.click()
    page.wait_for_url("**/index.html?state=key#guide")
    assert page.locator("#view-key").is_visible()
    assert page.locator(".key-steps li").count() == 4
    assert page.locator(".key-steps li").last.is_visible()


def test_ai_act_paragraph_is_the_approved_text(page: Page, fake: Any) -> None:
    _open(page, fake)
    paragraphs = page.locator("#legal p").all_text_contents()

    assert AI_ACT_SENTENCE in paragraphs
