"""The navigation guard: the window may only load the shell's own pages.

Input:   a URL, and the root of the pages folder.
Output:  whether the URL is one of the shell's own files, and the start URL.
Raises:  `ValueError` when the start page is not an own page.
Effects: none.
"""

from pathlib import Path
from typing import Final
from urllib.parse import urlsplit
from urllib.request import url2pathname

OWN_SUFFIXES: Final = frozenset({".html", ".js", ".css", ".svg", ".webp", ".png"})


def is_own_page(url: str, pages_root: Path) -> bool:
    """True only for a file inside `pages_root`, with an allowed suffix."""
    parts = urlsplit(url)
    if parts.scheme != "file" or parts.netloc != "":
        return False
    candidate = Path(url2pathname(parts.path)).resolve()
    root = pages_root.resolve()
    if not candidate.is_relative_to(root):
        return False
    return candidate.is_file() and candidate.suffix in OWN_SUFFIXES


def allowed_start_url(pages_root: Path, page: str) -> str:
    """The file URL of the start page, or `ValueError` if it is not an own page."""
    url = (pages_root / page).as_uri()
    if not is_own_page(url, pages_root):
        raise ValueError(f"not an own page: {page}")
    return url
