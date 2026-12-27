"""The page policy of every live shell page (S12B-M2-T2)."""

import re
from html.parser import HTMLParser
from pathlib import Path

PAGES = Path(__file__).resolve().parents[1] / "shell" / "pages"

POLICY = "default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'"
HEAD_START = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    f'<meta http-equiv="Content-Security-Policy" content="{POLICY}">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    "<title>Clause Tracer</title>"
    '<link rel="stylesheet" href="assets/styles.css">'
)
SHARED_SCRIPTS = (
    "assets/icons.js",
    "assets/app.js",
    "js/palette.js",
    "js/bridge.js",
    "js/live.js",
    "js/words.js",
    "js/tabs.js",
)
DEMO_FEATURES = ("data-private-switch", "ct-tabs", "ct-progress")


class _Scripts(HTMLParser):
    """Collect every script tag's src (None when it has none)."""

    def __init__(self) -> None:
        super().__init__()
        self.srcs: list[str | None] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script":
            self.srcs.append(dict(attrs).get("src"))


def _pages() -> list[Path]:
    return sorted(PAGES.glob("*.html"))


def _scripts(html: str) -> list[str | None]:
    parser = _Scripts()
    parser.feed(html)
    return parser.srcs


def test_every_page_has_the_policy() -> None:
    pages = _pages()

    assert pages
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert html.startswith(HEAD_START), page.name
        assert "</head>" in html, page.name


def test_no_inline_event_handlers() -> None:
    for page in _pages():
        html = page.read_text(encoding="utf-8")
        assert re.search(r"\son[a-z]+\s*=", html, re.IGNORECASE) is None, page.name


def test_no_remote_urls() -> None:
    for page in _pages():
        html = page.read_text(encoding="utf-8")
        urls = re.findall(r'\b(?:src|href)\s*=\s*"([^"]*)"', html, re.IGNORECASE)
        assert [url for url in urls if url.startswith(("http://", "https://"))] == [], page.name


def test_script_order() -> None:
    for page in _pages():
        own = f"js/{page.stem}.js"
        assert _scripts(page.read_text(encoding="utf-8")) == [*SHARED_SCRIPTS, own], page.name


def test_no_inline_scripts() -> None:
    for page in _pages():
        assert all(src is not None for src in _scripts(page.read_text(encoding="utf-8"))), page.name


def test_every_page_script_applies_settings() -> None:
    page_names = {page.stem for page in _pages()}
    scripts = [
        script for script in sorted((PAGES / "js").glob("*.js")) if script.stem in page_names
    ]

    assert scripts
    for script in scripts:
        source = script.read_text(encoding="utf-8")
        assert "CT_BRIDGE.applySettings()" in source, script.name


def test_app_js_demo_features_are_not_used() -> None:
    for page in _pages():
        html = page.read_text(encoding="utf-8")
        assert [name for name in DEMO_FEATURES if name in html] == [], page.name


def test_every_page_has_no_tabs() -> None:
    # The shell has no window tab strip (S12B-M4-T5); the prototype keeps its tabs.
    for page in _pages():
        html = page.read_text(encoding="utf-8")
        body = re.search(r"<body\b[^>]*>", html, re.IGNORECASE)
        assert body is not None, page.name
        assert "data-no-tabs" in body.group(0), page.name
