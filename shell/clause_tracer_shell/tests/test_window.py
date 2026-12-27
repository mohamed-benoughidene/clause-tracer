"""Tests for the window port, its pywebview adapter and the dialogs built on it."""

import subprocess
import sys
import webbrowser
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

from clause_tracer_shell import window
from clause_tracer_shell.tests.fake_window import FakeWindow


class HookWindow:
    """The two calls that the loaded hook makes on a pywebview window."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.loaded: list[str] = []

    def get_current_url(self) -> str:
        return self.url

    def load_url(self, url: str) -> None:
        self.loaded.append(url)


def test_fake_window_records_the_loaded_url() -> None:
    fake = FakeWindow()

    fake.load("file:///a/boot.html")

    assert fake.loaded == ["file:///a/boot.html"]


def test_show_when_ready_times_out() -> None:
    fake = FakeWindow(ready=False)

    assert fake.show_when_ready(0.1) is False
    assert fake.timeout == 0.1


def test_port_dialogs_forward() -> None:
    fake = FakeWindow()
    fake.dialog_answer = "/a/b.pdf"
    dialogs = window.PortDialogs(fake)

    assert dialogs.pick_file() == "/a/b.pdf"
    assert dialogs.save_file("report.pdf") == "/a/b.pdf"
    assert fake.dialog_kinds == [("open", ""), ("save", "report.pdf")]


def test_opener_calls_webbrowser_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, int]] = []

    def open_url(url: str, new: int = 0) -> bool:
        calls.append((url, new))
        return True

    monkeypatch.setattr(webbrowser, "open", open_url)

    window.BrowserOpener().open_url("https://example.com/page")

    assert calls == [("https://example.com/page", 2)]


def test_module_import_does_not_import_webview() -> None:
    code = "import sys; sys.modules['webview'] = None; import clause_tracer_shell.window"

    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_loaded_hook_sends_a_foreign_url_back(tmp_path: Path) -> None:
    (tmp_path / "boot.html").write_bytes(b"<!doctype html>")
    fake = HookWindow("https://x.test/page")

    window.loaded_hook(tmp_path)(fake)

    assert fake.loaded == [(tmp_path / "boot.html").as_uri()]


def test_loaded_hook_keeps_an_own_page(tmp_path: Path) -> None:
    page = tmp_path / "boot.html"
    page.write_bytes(b"<!doctype html>")
    fake = HookWindow(page.as_uri())

    window.loaded_hook(tmp_path)(fake)

    assert fake.loaded == []


def test_loaded_hook_names_its_parameter_window(tmp_path: Path) -> None:
    """pywebview passes the window to a handler only when a parameter is named `window`."""
    import inspect

    parameters = inspect.signature(window.loaded_hook(tmp_path)).parameters
    assert "window" in parameters


class DotNetEvent:
    """A .NET event: a handler joins it with `+=`."""

    def __init__(self) -> None:
        self.handlers: list[Callable[[object, object], None]] = []

    def __iadd__(self, handler: Callable[[object, object], None]) -> "DotNetEvent":
        self.handlers.append(handler)
        return self


class FakeControl:
    """What the network hook uses of a WebView2 control."""

    def __init__(self) -> None:
        self.CreationProperties: SimpleNamespace | None = None
        self.ParentChanged = DotNetEvent()

    def join_a_form(self) -> None:
        for handler in self.ParentChanged.handlers:
            handler(self, None)


def test_the_browser_part_gets_no_network() -> None:
    control = FakeControl()

    assert window.close_browser_network(control) is control
    control.CreationProperties = SimpleNamespace(AdditionalBrowserArguments="--first")
    control.join_a_form()
    control.join_a_form()

    assert control.CreationProperties.AdditionalBrowserArguments == f"--first {window.NO_NETWORK}"
    assert '--host-resolver-rules="MAP * ~NOTFOUND"' in window.NO_NETWORK


class _FakeEvent:
    """A pywebview event: a handler joins it with `+=`."""

    def __init__(self) -> None:
        self.handlers: list[Callable[..., object]] = []

    def __iadd__(self, handler: Callable[..., object]) -> "_FakeEvent":
        self.handlers.append(handler)
        return self


class _FakeMadeWindow:
    def __init__(self) -> None:
        self.events = SimpleNamespace(loaded=_FakeEvent(), shown=_FakeEvent(), closing=_FakeEvent())


def test_the_window_lets_the_user_select_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """pywebview sets `user-select: none` unless `text_select=True` is passed."""
    calls: list[dict[str, object]] = []

    def create_window(title: str, url: str, **options: object) -> _FakeMadeWindow:
        calls.append({"title": title, "url": url, **options})
        return _FakeMadeWindow()

    fake_webview = SimpleNamespace(settings={}, create_window=create_window)
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    # On Windows the window also prepares the real WebView2 controls, which the fake has not.
    monkeypatch.setattr(window, "_use_closed_controls", lambda: None)
    (tmp_path / "boot.html").write_bytes(b"<!doctype html>")

    window.PywebviewWindow(object(), tmp_path)

    assert len(calls) == 1
    assert calls[0]["text_select"] is True
