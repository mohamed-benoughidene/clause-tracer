"""Page tests for the IBM Plex fonts of the shell (S12B-M7-T7)."""

import re
from pathlib import Path
from typing import Any

from playwright.sync_api import Page

ROOT = Path(__file__).resolve().parents[2]
PROTOTYPE_STYLES = ROOT / "prototype" / "styles.css"
PROTOTYPE_FONTS = ROOT / "prototype" / "fonts"
SHELL_FONTS = ROOT / "shell" / "pages" / "assets" / "fonts"
PAGES_DIR = ROOT / "shell" / "pages"
HOME = (PAGES_DIR / "home.html").as_uri()
FONT_URL = re.compile(r'url\("(fonts/[^"]+\.woff2)"\)')


def _font_files() -> list[str]:
    return FONT_URL.findall(PROTOTYPE_STYLES.read_text(encoding="utf-8"))


def test_every_font_face_file_exists() -> None:
    files = _font_files()

    assert len(files) == 11
    for name in files:
        assert (PROTOTYPE_FONTS / Path(name).name).is_file(), name
        assert (SHELL_FONTS / Path(name).name).is_file(), name


def test_plex_sans_loads_from_the_shell(page: Page, fake: Any) -> None:
    fake(page, {}, [])
    page.goto(HOME)

    faces = page.evaluate(
        """async () => {
            const loaded = await document.fonts.load('400 16px "IBM Plex Sans"');
            return loaded.length;
        }"""
    )

    assert faces >= 1
