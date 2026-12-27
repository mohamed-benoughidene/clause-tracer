"""The window port and its pywebview adapter.

Input:   the pages folder, and the bridge facade that a page calls.
Output:  `WindowPort` (the shape), `PywebviewWindow` (the real window),
         `PortDialogs` and `BrowserOpener` (the dialogs and the browser).
Raises:  nothing of its own; a derailed start page is a `ValueError` of the guard.
Effects: opens one window, shows file dialogs and opens the system browser.

`webview` is imported inside the methods and `__init__`, never at module level,
so the tests run on a machine without pywebview.
"""

import importlib
import sys
import threading
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any, Final, Literal, Protocol

from clause_tracer_shell import guard, late_answers

START_PAGE: Final = "boot.html"
# The window shows only the shell's own files, so WebView2 never needs the internet.
# Without these arguments it contacts Microsoft by itself.
NO_NETWORK: Final = (
    "--disable-background-networking --disable-component-update "
    '--host-resolver-rules="MAP * ~NOTFOUND"'
)


class WindowPort(Protocol):
    """What the shell needs from a window."""

    def load(self, url: str) -> None: ...

    def file_dialog(self, kind: Literal["open", "save"], suggested: str) -> str | None: ...

    def show_when_ready(self, timeout: float) -> bool: ...

    def destroy(self) -> None: ...

    def on_closing(self, handler: Callable[[], bool]) -> None: ...


class _BrowserWindow(Protocol):
    """The two calls that the loaded hook makes on a pywebview window."""

    def get_current_url(self) -> str: ...

    def load_url(self, url: str) -> None: ...


def loaded_hook(pages_root: Path) -> Callable[[_BrowserWindow], None]:
    """A loaded handler that sends any page but the shell's own back to the start page.

    The parameter must be named `window`: pywebview passes the window only then.
    It is a `loaded` handler, not `before_load`: `get_current_url` waits for `loaded`,
    so inside a `before_load` handler it would wait for 20 seconds and fail.
    """

    def hook(window: _BrowserWindow) -> None:
        if not guard.is_own_page(window.get_current_url(), pages_root):
            window.load_url(guard.allowed_start_url(pages_root, START_PAGE))

    return hook


def close_browser_network(control: Any) -> Any:
    """Add `NO_NETWORK` to a WebView2 control before it starts, and give the control back.

    pywebview sets its own arguments, so a setting from the environment has no effect. It
    then adds the control to its form, and starts it after that.
    """

    def add(_sender: object, _event: object) -> None:
        properties = control.CreationProperties
        if properties is not None and NO_NETWORK not in properties.AdditionalBrowserArguments:
            properties.AdditionalBrowserArguments += f" {NO_NETWORK}"

    control.ParentChanged += add
    return control


def _use_closed_controls() -> None:
    """Make pywebview build every WebView2 control with no network."""
    edge: Any = importlib.import_module("webview.platforms.edgechromium")
    make_control = edge.WebView2
    edge.WebView2 = lambda: close_browser_network(make_control())


class PywebviewWindow:
    """The real window, made by pywebview."""

    def __init__(self, api: object, pages_root: Path) -> None:
        import webview

        self._ready = threading.Event()
        if sys.platform == "win32":
            _use_closed_controls()
        webview.settings["ALLOW_FILE_URLS"] = False
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        webview.settings["ALLOW_DOWNLOADS"] = False
        webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False
        made = webview.create_window(
            "Clause Tracer",
            guard.allowed_start_url(pages_root, START_PAGE),
            js_api=api,
            width=1280,
            height=800,
            min_size=(1000, 650),
            # pywebview sets `user-select: none` unless this is True.
            text_select=True,
        )
        if made is None:
            raise RuntimeError("pywebview made no window")
        self._window = made
        self._window.events.loaded += loaded_hook(pages_root)
        self._window.events.shown += self._mark_ready
        self._window.events.loaded += self._mark_ready

    def drop_late_answers(self) -> None:
        """Drop the error of an answer to a page that has gone (see `late_answers`)."""
        late_answers.install(self._window)

    def _mark_ready(self) -> None:
        self._ready.set()

    def load(self, url: str) -> None:
        self._window.load_url(url)

    def file_dialog(self, kind: Literal["open", "save"], suggested: str) -> str | None:
        import webview

        dialog = webview.FileDialog.OPEN if kind == "open" else webview.FileDialog.SAVE
        chosen = self._window.create_file_dialog(dialog, save_filename=suggested)
        return chosen[0] if chosen else None

    def show_when_ready(self, timeout: float) -> bool:
        return self._ready.wait(timeout)

    def current_url(self) -> str:
        return str(self._window.get_current_url() or "")

    def destroy(self) -> None:
        self._window.destroy()

    def on_closing(self, handler: Callable[[], bool]) -> None:
        self._window.events.closing += handler


class PortDialogs:
    """The file dialogs of the shell, built on the window port."""

    def __init__(self, port: WindowPort | None = None) -> None:
        self._port = port

    def use(self, port: WindowPort) -> None:
        """Set the port after the bridge that the window needs exists."""
        self._port = port

    def pick_file(self) -> str | None:
        return self._port.file_dialog("open", "") if self._port is not None else None

    def save_file(self, suggested: str) -> str | None:
        return self._port.file_dialog("save", suggested) if self._port is not None else None


class BrowserOpener:
    """The system browser, in a new tab."""

    def open_url(self, url: str) -> None:
        webbrowser.open(url, new=2)
