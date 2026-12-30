"""Tests for the navigation guard: only the shell's own pages may load."""

from pathlib import Path

import pytest

from clause_tracer_shell.guard import allowed_start_url, is_own_page


@pytest.fixture
def pages(tmp_path: Path) -> Path:
    root = tmp_path / "pages"
    root.mkdir()
    return root


def _make(root: Path, name: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")
    return path


def test_own_page_is_allowed(pages: Path) -> None:
    assert is_own_page(_make(pages, "boot.html").as_uri(), pages)


def test_https_is_refused(pages: Path) -> None:
    assert not is_own_page("https://example.com/review.html", pages)


def test_http_localhost_is_refused(pages: Path) -> None:
    assert not is_own_page("http://localhost:8000/review.html", pages)


def test_file_outside_root_is_refused(pages: Path) -> None:
    assert not is_own_page("file:///etc/passwd", pages)


def test_dot_dot_is_refused(pages: Path, tmp_path: Path) -> None:
    _make(pages, "review.html")
    _make(tmp_path, "secret.html")

    assert not is_own_page((pages / ".." / "secret.html").as_uri(), pages)


def test_encoded_dot_dot_is_refused(pages: Path, tmp_path: Path) -> None:
    page = _make(pages, "review.html")
    _make(tmp_path, "secret.html")
    url = page.as_uri().replace("review.html", "%2e%2e/secret.html")

    assert not is_own_page(url, pages)


def test_symlink_out_is_refused(pages: Path, tmp_path: Path) -> None:
    outside = _make(tmp_path, "outside.html")
    link = pages / "link.html"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("this system does not allow symbolic links")

    assert not is_own_page(link.as_uri(), pages)


def test_other_suffix_is_refused(pages: Path) -> None:
    assert not is_own_page(_make(pages, "notes.txt").as_uri(), pages)


def test_javascript_url_is_refused(pages: Path) -> None:
    assert not is_own_page("javascript:alert(1)", pages)


def test_data_url_is_refused(pages: Path) -> None:
    assert not is_own_page("data:text/html,<p>hello</p>", pages)


def test_start_url_is_a_file_uri(pages: Path) -> None:
    page = _make(pages, "boot.html")

    assert allowed_start_url(pages, "boot.html") == page.as_uri()


def test_query_is_allowed(pages: Path) -> None:
    page = _make(pages, "review.html")

    assert is_own_page(page.as_uri() + "?review=ab", pages)


def test_a_query_as_windows_writes_it_is_allowed(pages: Path) -> None:
    # pywebview gives the address through .NET, which writes the "?" of a file address as "%3F".
    page = _make(pages, "review.html")

    assert is_own_page(page.as_uri() + "%3Freview=ab&after=3", pages)


def test_a_query_as_windows_writes_it_opens_no_other_file(pages: Path, tmp_path: Path) -> None:
    _make(tmp_path, "secret.html")
    _make(pages, "review.html")
    _make(pages, "notes.txt")

    assert not is_own_page((tmp_path / "secret.html").as_uri() + "%3Freview=ab", pages)
    assert not is_own_page((pages / "notes.txt").as_uri() + "%3Fpage=review.html", pages)
    assert not is_own_page((pages / "missing.html").as_uri() + "%3Freview=ab", pages)
