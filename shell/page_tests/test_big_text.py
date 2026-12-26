"""With text at 200%, no page is wider than a window of 1366 px (S12C-M8-T3, Spec 14.4)."""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Page, Route

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from real_api import install  # noqa: E402

PAGES = HERE.parent / "pages"
REVIEW = "0" * 32
# The page needs a review: a finished one, or a draft.
QUERIES = {
    "review": f"?review={REVIEW}",
    "output": f"?review={REVIEW}",
    "contract-check": "?review={draft}",
    "privacy-check": "?review={draft}",
    # With a place in the events, this page waits for the next event and stays open.
    "running": "?review={draft}&after=0",
}
CONTRACT = """1. Services
1.1 The Developer will build a website for the Agency as Schedule 1 says.
2. Ending
2.1 Either party may end this Agreement with 14 days' written
2.2 notice. If the Agency ends this Agreement, no payment is due.
Schedule 1: Services
The Developer builds a website.
"""
TOO_WIDE = """() => {
  const limit = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth <= limit) return [];
  const wide = [...document.querySelectorAll("body *")].filter(
    one => one.getBoundingClientRect().right > limit + 1);
  return ["page: " + document.documentElement.scrollWidth + " px",
    ...wide.slice(0, 5).map(one => one.tagName + "#" + one.id + "." + one.className)];
}"""


def _stay(route: Route) -> None:
    """Refuse the next page. The start page goes on by itself as soon as the app is ready."""
    is_next_page = route.request.is_navigation_request() and "boot.html" not in route.request.url
    if is_next_page:
        route.abort("aborted")
    else:
        route.continue_()


@pytest.fixture
def window(page: Page, tmp_path: Path, browser_name: str) -> Iterator[Page]:
    if browser_name == "webkit":
        pytest.skip("this WebKit can't change the size of its window")
    client = install(page, tmp_path / "engine", tmp_path / "none.txt", tmp_path / "none.pdf")
    page.set_viewport_size({"width": 1366, "height": 768})
    yield page
    client.close()


def test_every_page_fits_at_200_percent(window: Page) -> None:
    window.goto((PAGES / "index.html").as_uri())
    window.click(".first-action a")
    window.wait_for_url("**/review.html?review=" + REVIEW)
    window.evaluate("() => CT_BRIDGE.call('set_settings', {text_size: 200})")
    draft = "d" * 32
    party = {"name": "Karim Benali", "address": None, "yours": True}
    window.evaluate(
        "draft => CT_BRIDGE.call('create_draft', draft)",
        {"review_id": draft, "text": CONTRACT, "parties": [party]},
    )
    problems = {}
    names = sorted(path.stem for path in PAGES.glob("*.html"))
    for name in names:
        if name == "boot":
            window.route("**/*", _stay)
        window.goto((PAGES / f"{name}.html").as_uri() + QUERIES.get(name, "").format(draft=draft))
        window.wait_for_function("() => document.documentElement.dataset.text === '200'")
        window.wait_for_timeout(400)
        if name == "boot":
            window.evaluate("() => { document.getElementById('start-card').hidden = false; }")
        assert f"/{name}.html" in window.url, f"{name} went to {window.url}"
        wide = window.evaluate(TOO_WIDE)
        if name == "boot":
            window.unroute("**/*", _stay)
        if wide:
            problems[name] = wide

    assert len(names) >= 18
    assert problems == {}
