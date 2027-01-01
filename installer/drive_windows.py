"""Drive the installed app on Windows like a person, with a real mouse and keyboard (S12D-M4-T11).

Usage: python installer/drive_windows.py new-installation SETUP REPLIES OUT
       python installer/drive_windows.py windows-line-ends SETUP REPLIES OUT
       python installer/drive_windows.py update SETUP_OLD REPLIES_OLD SETUP_NEW REPLIES_NEW OUT
Input:   the Windows installer of the version under test (and, for `update`, of 0.9.0), and the
         saved replies of `make_saved_replies.py --packaged` for each version.
Output:  one line for each step, then PASS or FAIL; exit code 1 when a step fails. OUT/<journey>/
         gets a picture and a control tree (tree-NN-name.txt) after each step, the PDF, the app's
         log and the installer's log. Of a step that failed: failed.png and failed-tree.txt.
Effects: installs and removes the app for this user (no administrator), starts it, moves the real
         mouse and keyboard, and uses the clipboard. A test computer only.
Needs:   Windows, pythonnet (the .NET Framework accessibility client), Pillow and pypdfium2 from
         the locked environment, and a screen that is not scaled.

The journeys are in `journeys.py`, shared with `drive_app.py`. A control is found by its role and
its words in UI Automation, never by a fixed place. Two things differ from Linux. A drag ends on
the middle letters of the first and last word, because the app takes whole words and Windows gives
wrong rectangles for words inside a page, so the row comes from the one-line text node that holds
the words. The journey `update` makes the draft in 0.9.0, goes Home, closes, installs 0.10.0 over
it and goes on from Home, because 0.9.0 sends a review page back when its Continue is pressed.
"""

import argparse
import ctypes
import math
import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from ctypes import wintypes
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final

if sys.platform != "win32":
    raise SystemExit("this program runs on Windows only")

import winreg

import journeys
from journeys import CONTRACT, NEW_VERSION, OLD_VERSION, NotThere

APP_TITLE: Final = "Clause Tracer"
APP_ID: Final = "{6E0B8C52-6B1C-4E0B-9C0F-6B6B8E1D3A57}_is1"
UNINSTALL_KEY: Final = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"
APP_FOLDER: Final = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Clause Tracer"
SILENT: Final = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
FOLDER_NAME: Final = "Contrats sign\u00e9s 2026"
WAIT_SECONDS: Final = 60.0
EXIT_SECONDS: Final = 300.0
STEP_SECONDS: Final = 0.25
TAB_BAR_HEIGHT: Final = 60  # the tab bar covers the top of the page
TAB_BAR_TURNS: Final = 6  # wheel steps before a control under the tab bar is clicked as it is
TRANSIENT: Final = ("COMException", "ElementNotAvailableException")
KEY_CHARS: Final = {"slash": "/", "bracketright": "]", "bracketleft": "[", "1": "1"}
Rect = tuple[float, float, float, float]

# ---- Windows input: the mouse, the keys and the clipboard (ctypes).

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
MOUSEEVENTF_LEFTDOWN: Final = 0x0002
MOUSEEVENTF_LEFTUP: Final = 0x0004
MOUSEEVENTF_WHEEL: Final = 0x0800
KEYEVENTF_KEYUP: Final = 0x0002
KEYEVENTF_SCANCODE: Final = 0x0008
VK: Final = {
    "Shift": 0x10,
    "Control": 0x11,
    "Alt": 0x12,
    "Tab": 0x09,
    "F4": 0x73,
    "a": 0x41,
    "v": 0x56,
}
CHORDS: Final = {
    "ctrl+a": ("Control", "a"),
    "ctrl+v": ("Control", "v"),
    "alt+F4": ("Alt", "F4"),
}
CF_UNICODETEXT: Final = 13
GMEM_MOVEABLE: Final = 0x0002
# Handles and pointers are 64 bits on a 64-bit Windows: their types are declared here.
user32.OpenClipboard.argtypes = [ctypes.c_void_p]
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]


def key_event(vk: int, down: bool) -> None:
    """One key by its scan code, as a person's keyboard sends it."""
    scan = user32.MapVirtualKeyW(vk, 0)
    user32.keybd_event(0, scan, KEYEVENTF_SCANCODE | (0 if down else KEYEVENTF_KEYUP), 0)


def can_type(text: str) -> bool:
    """True when every character has a key on this keyboard layout."""
    return all(int(user32.VkKeyScanW(ord(char))) != -1 for char in text)


def type_text(text: str) -> None:
    """Press the key of each character, with Shift when the layout needs it."""
    for char in text:
        code = int(user32.VkKeyScanW(ord(char)))
        if code == -1 or (code >> 8) & ~1:
            raise ValueError(f"no key types {char!r} alone")
        vk, shift = code & 0xFF, (code >> 8) & 1
        if shift:
            key_event(VK["Shift"], True)
        key_event(vk, True)
        key_event(vk, False)
        if shift:
            key_event(VK["Shift"], False)
        time.sleep(0.02)


def press(name: str) -> None:
    """A key by the name the journeys use: a character, Tab, ctrl+a, ctrl+v or alt+F4."""
    if name == "Tab":
        keys = [VK["Tab"]]
    elif name in CHORDS:
        keys = [VK[part] for part in CHORDS[name]]
    else:
        type_text(KEY_CHARS.get(name, name))
        time.sleep(0.1)
        return
    for vk in keys:
        key_event(vk, True)
    for vk in reversed(keys):
        key_event(vk, False)
    time.sleep(0.1)


def move_to(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)


def left_button(down: bool) -> None:
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def wheel(down: bool) -> None:
    user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, (-120 if down else 120) & 0xFFFFFFFF, 0)
    time.sleep(0.15)


def _open_clipboard() -> None:
    for _ in range(50):
        if user32.OpenClipboard(None):
            return
        time.sleep(0.1)
    raise OSError("the clipboard stayed busy")


def set_clipboard(text: str) -> None:
    data = text.encode("utf-16-le") + b"\x00\x00"
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    pointer = kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)
    _open_clipboard()
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            raise OSError("SetClipboardData failed")
    finally:
        user32.CloseClipboard()


def clipboard_text() -> str:
    _open_clipboard()
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def make_dpi_aware() -> str:
    """Per-monitor DPI awareness before any coordinate is read. Gives what the call said."""
    shcore = ctypes.WinDLL("shcore")
    return f"SetProcessDpiAwareness(2) -> {shcore.SetProcessDpiAwareness(2):#x}"


def load_uia() -> SimpleNamespace:
    """The .NET Framework accessibility client of Windows, loaded by its path in the cache."""
    import pythonnet

    pythonnet.load("netfx")
    import clr

    cache = (
        Path(os.environ.get("WINDIR", "C:\\Windows")) / "Microsoft.NET" / "assembly" / "GAC_MSIL"
    )
    for name in ("UIAutomationClient", "UIAutomationTypes", "WindowsBase"):
        found = sorted(cache.glob(f"{name}/*/{name}.dll"))
        if not found:
            raise NotThere(f"no {name}.dll in the global cache")
        clr.AddReference(str(found[-1]))
    from System.Windows.Automation import (
        AutomationElement,
        CacheRequest,
        Condition,
        TextPattern,
        TreeScope,
        ValuePattern,
        WindowPattern,
        WindowVisualState,
    )

    return SimpleNamespace(
        AutomationElement=AutomationElement,
        CacheRequest=CacheRequest,
        Condition=Condition,
        TextPattern=TextPattern,
        TreeScope=TreeScope,
        ValuePattern=ValuePattern,
        WindowPattern=WindowPattern,
        WindowVisualState=WindowVisualState,
    )


def rect_of(rect: Any) -> Rect | None:
    values = (rect.X, rect.Y, rect.Width, rect.Height)
    if rect.IsEmpty or any(math.isinf(v) or math.isnan(v) for v in values):
        return None
    return values


@dataclass(frozen=True, slots=True)
class Node:
    """One control of the app or of its file window, as UI Automation gives it."""

    element: Any
    top: str  # the name of the top-level window that holds the control
    ctype: str  # for example "ControlType.Button"
    localized: str
    name: str
    auto_id: str
    rect: Rect | None  # x, y, width, height; None when empty
    offscreen: bool
    enabled: bool

    @property
    def middle(self) -> tuple[int, int]:
        assert self.rect is not None
        x, y, width, height = self.rect
        return int(x + width / 2), int(y + height / 2)


@dataclass(frozen=True, slots=True)
class Found:
    """A control or a text that the screen shows: its name is the words."""

    name: str


def role_of(one: Node) -> str:
    """The role in the words of the journeys (the words of the Linux driver)."""
    if one.ctype == "ControlType.Button":
        return "toggle button" if one.localized == "toggle button" else "push button"
    if one.ctype == "ControlType.Text":
        return "heading" if one.localized == "heading" else "text"
    roles = {
        "ControlType.Hyperlink": "link",
        "ControlType.Edit": "entry",
        "ControlType.RadioButton": "radio button",
        "ControlType.CheckBox": "check box",
        "ControlType.TabItem": "page tab",
    }
    return roles.get(one.ctype, one.localized)


def _node(element: Any, top: str) -> Node:
    cached = element.Cached
    return Node(
        element=element,
        top=top,
        ctype=str(cached.ControlType.ProgrammaticName),
        localized=str(cached.LocalizedControlType or ""),
        name=str(cached.Name or "").strip(),
        auto_id=str(cached.AutomationId or ""),
        rect=rect_of(cached.BoundingRectangle),
        offscreen=bool(cached.IsOffscreen),
        enabled=bool(cached.IsEnabled),
    )


def _is_one_line_with(one: Node, words: str) -> bool:
    """A text node that holds the words and is one line high (its height is under 30 px)."""
    return (
        one.top == APP_TITLE
        and one.ctype == "ControlType.Text"
        and one.rect is not None
        and words in one.name
        and one.rect[3] < 30
    )


def _inside(point: tuple[int, int], rect: Rect) -> bool:
    x, y, width, height = rect
    return x <= point[0] <= x + width and y <= point[1] <= y + height


class Person:
    """The eyes, the mouse and the keyboard of one person, with a picture of each step."""

    def __init__(self, u: SimpleNamespace, out: Path) -> None:
        self.u = u
        self.out = out
        self.steps = 0
        self.pid = 0

    # ---- eyes

    def picture(self, name: str) -> None:
        from PIL import ImageGrab

        self.steps += 1
        stem = f"{self.steps:02d}-{name}"
        ImageGrab.grab(all_screens=True).convert("RGB").save(self.out / f"{stem}.png")
        (self.out / f"tree-{stem}.txt").write_text(self._tree_text(), encoding="utf-8")
        print(f"  {stem}", flush=True)

    def _tree_text(self) -> str:
        return "\n".join(
            f"{one.top} | {one.ctype} | {one.localized!r} | {one.name!r} | {one.auto_id!r} | "
            f"{one.rect} | off={one.offscreen} | enabled={one.enabled}"
            for one in self.snapshot()
        )

    def wait_until[T](self, look: Callable[[], T | None], wanted: str) -> T:
        """Look again until `look` gives something. A wait is never only for a time."""
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            try:
                if (found := look()) is not None:
                    return found
            except Exception as error:
                # The page changed while it was read: only these two errors are waited out.
                if type(error).__name__ not in TRANSIENT:
                    raise
            time.sleep(STEP_SECONDS)
        raise NotThere(f"not on the screen after {WAIT_SECONDS:.0f} s: {wanted}")

    def items(self) -> list[journeys.Item]:
        return [journeys.Item(role_of(one), one.name) for one in self.snapshot()]

    def find(self, role: str, words: str, *, whole: bool = True) -> Found:
        def look() -> Found | None:
            one = self._look(role, words, whole, self.snapshot())
            return Found(one.name) if one is not None else None

        return self.wait_until(look, f"{role} {words!r}")

    def read(self, words: str) -> Found:
        """Wait for a text, and turn the wheel until a person can read it."""
        return self.wait_until(partial(self._text, words, wheel=True), f"the text {words!r}")

    def sees(self, words: str) -> None:
        """Wait for a text that the app itself brings into view. The wheel does not turn."""
        self.wait_until(partial(self._text, words, wheel=False), f"the text {words!r}")

    def _text(self, words: str, *, wheel: bool) -> Found | None:
        nodes = self.snapshot()
        holders = [
            one
            for one in nodes
            if one.top == APP_TITLE and one.rect is not None and words in one.name
        ]
        if not holders:
            # A value typed into a field is text of the page only, and its place is not known. So
            # it counts for `read`, and never for `sees`, which asks for the place.
            return Found(words) if wheel and self._page_has(words, nodes) else None
        # A text can be in the page twice (one copy off the screen): the shown copy is read.
        shown = [one for one in holders if self._in_view(one, nodes)]
        target = (shown or holders)[0]
        if self._in_view(target, nodes):
            return Found(words)
        if wheel:
            self._turn(target, nodes)
        return None

    def ready(self, role: str, words: str, *, whole: bool = True) -> Node:
        """The control once it can be used, is in view and does not move any more."""
        previous: Rect | None = None
        turns = 0

        def look() -> Node | None:
            nonlocal previous, turns
            nodes = self.snapshot()
            one = self._look(role, words, whole, nodes)
            if one is None or one.rect is None:
                previous = None
                return None
            if not self._in_view(one, nodes):
                self._turn(one, nodes)
                previous = None
                return None
            if self._under_tab_bar(one, nodes) and turns < TAB_BAR_TURNS:
                # The tab bar covers the top of the page: the control is moved down first. A
                # control in a fixed bar does not move, so after the turns it is clicked as it is.
                turns += 1
                self._turn(one, nodes)
                previous = None
                return None
            stopped = one.rect == previous
            previous = one.rect
            return one if stopped and one.enabled else None

        return self.wait_until(look, f"{role} {words!r}, ready for use")

    # ---- mouse and keyboard

    def click(self, role: str, words: str, *, whole: bool = True) -> None:
        """Click once the control has stopped, and measure once more just before the press."""

        def attempt() -> bool | None:
            one = self.ready(role, words, whole=whole)
            again = self._look(role, words, whole, self.snapshot())
            if again is None or again.rect != one.rect:
                return None
            x, y = one.middle
            move_to(x, y)
            left_button(True)
            time.sleep(0.05)
            left_button(False)
            print(f"  clicked {role} {one.name!r} at {x},{y}", flush=True)
            return True

        self.wait_until(attempt, f"a click on {role} {words!r}")

    def press(self, key: str) -> None:
        press(key)

    def write(self, words: str) -> None:
        type_text(words)

    def holds(self, field: str, words: str) -> bool | None:
        named = self._edits(field)
        return True if named and self._value(named[0]) == words else None

    def entries(self, field: str) -> list[str]:
        return [self._value(one) for one in self._edits(field)]

    def drag_across(self, words: str) -> None:
        """Hold the mouse button at the first word and move to the last, and let go.

        The ends aim at the middle letter of each word: the app takes whole words, so a drag
        inside the first and the last word selects them. The row is the middle of the one-line
        text node that holds the words; a letter's column is estimated from its index in that
        node's name, because Windows gives the wrong rectangles for words inside a page. The
        place is measured twice, half a second apart, and the two must agree.
        """
        start, stop = self.wait_until(
            partial(self._settled, words), f"the words {words!r} on one line, still"
        )
        if self._settled(words) != (start, stop):
            raise NotThere(f"the words {words!r} moved before the drag")
        move_to(*start)
        left_button(True)
        for part in range(1, 11):
            move_to(
                start[0] + (stop[0] - start[0]) * part // 10,
                start[1] + (stop[1] - start[1]) * part // 10,
            )
        left_button(False)

    def _settled(self, words: str) -> tuple[tuple[int, int], tuple[int, int]] | None:
        first = self._word_ends(words)
        if first is None:
            return None
        time.sleep(0.5)
        return first if self._word_ends(words) == first else None

    def _word_ends(self, words: str) -> tuple[tuple[int, int], tuple[int, int]] | None:
        nodes = self.snapshot()
        line = next((one for one in nodes if _is_one_line_with(one, words)), None)
        if line is None:
            return None
        if not self._in_view(line, nodes):
            self._turn(line, nodes)
            return None
        assert line.rect is not None
        left, _, width, height = line.rect
        text = line.name
        first_word, last_word = words.split()[0], words.split()[-1]
        first_index = text.index(words) + len(first_word) // 2
        last_index = text.index(words) + len(words) - len(last_word) + len(last_word) // 2

        def column(index: int) -> int:
            return int(left + width * (index + 0.5) / len(text))

        row = int(line.rect[1] + height / 2)
        return (column(first_index), row), (column(last_index), row)

    # ---- the clipboard and the PDF

    def set_clipboard(self, text: str) -> None:
        set_clipboard(text)

    def clipboard(self) -> str:
        return clipboard_text()

    def pdf_text(self, path: Path) -> str:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(str(path))
        return "\n".join(document[i].get_textpage().get_text_range() for i in range(len(document)))

    # ---- the file windows

    def open_file(self, path: Path) -> None:
        self._file_window("Open")
        field = self.wait_until(partial(self._file_field, "1148"), "the File name field")
        self._type_into(field, path)
        self.picture("file-window")
        self.click("push button", "Open")

    def save_file(self, path: Path) -> None:
        self._file_window("Save")
        field = self.wait_until(partial(self._file_field, "1001"), "the File name field")
        self._type_into(field, path)
        self.picture("save-window")
        self.click("push button", "Save")
        self.wait_until(
            lambda: True if path.exists() and path.stat().st_size > 0 else None, f"{path}"
        )

    def _file_window(self, title: str) -> None:
        """Wait for the file window, which is a part of the app's own window tree."""

        def look() -> bool | None:
            names = [one.name for one in self.snapshot() if one.ctype == "ControlType.Window"]
            return True if any(name.startswith(title) for name in names) else None

        self.wait_until(look, f"the file window {title!r}")

    def _file_field(self, auto_id: str) -> Node | None:
        return next(
            (
                one
                for one in self.snapshot()
                if one.auto_id == auto_id and one.ctype == "ControlType.Edit"
            ),
            None,
        )

    def _type_into(self, field: Node, path: Path) -> None:
        """Click the field and type the path; a path with a character that has no key is pasted."""
        move_to(*field.middle)
        left_button(True)
        left_button(False)
        time.sleep(0.2)
        press("ctrl+a")
        text = str(path)
        if can_type(text):
            type_text(text)
        else:
            set_clipboard(text)
            press("ctrl+v")

        def is_written() -> bool | None:
            now = self._file_field(field.auto_id)
            return True if now is not None and self._value(now).lower() == text.lower() else None

        self.wait_until(is_written, f"the path {text} in the file window")

    # ---- the controls of the windows

    def snapshot(self) -> list[Node]:
        """Every control of the app's windows and of its file windows, read in one pass."""
        return self.wait_until(self._snapshot_once, "the controls of the app")

    def _snapshot_once(self) -> list[Node]:
        u = self.u
        cache = u.CacheRequest()
        for prop in (
            u.AutomationElement.NameProperty,
            u.AutomationElement.ControlTypeProperty,
            u.AutomationElement.LocalizedControlTypeProperty,
            u.AutomationElement.AutomationIdProperty,
            u.AutomationElement.BoundingRectangleProperty,
            u.AutomationElement.IsOffscreenProperty,
            u.AutomationElement.IsEnabledProperty,
        ):
            cache.Add(prop)
        nodes: list[Node] = []
        kids = u.AutomationElement.RootElement.FindAll(
            u.TreeScope.Children, u.Condition.TrueCondition
        )
        for index in range(kids.Count):
            window = kids[index]
            current = window.Current
            if current.ProcessId != self.pid and current.Name != APP_TITLE:
                continue
            top = str(current.Name or "")
            activation = cache.Activate()
            try:
                found = window.FindAll(u.TreeScope.Subtree, u.Condition.TrueCondition)
                nodes.extend(_node(found[i], top) for i in range(found.Count))
            finally:
                activation.Dispose()
        return nodes

    def _look(self, role: str, words: str, whole: bool, nodes: list[Node]) -> Node | None:
        """The control with this role and these words; one that shows is preferred."""
        if role == "radio button":
            return self._radio_in_group(words, nodes)
        if role == "landmark":
            # A position's panel is named by its position; a row of the list is not.
            named = [one for one in nodes if one.name.startswith(words)]
        else:
            named = [
                one
                for one in nodes
                if role_of(one) == role and (one.name == words if whole else words in one.name)
            ]
        shown = [one for one in named if one.rect is not None and not one.offscreen]
        return next(iter(shown or named), None)

    def _radio_in_group(self, words: str, nodes: list[Node]) -> Node | None:
        """A radio button's own name is "Their name"; the party's words name its group."""
        for group in nodes:
            if group.ctype != "ControlType.Group" or group.rect is None or words not in group.name:
                continue
            for one in nodes:
                is_radio = one.ctype == "ControlType.RadioButton" and one.rect is not None
                if is_radio and _inside(one.middle, group.rect):
                    return one
        return None

    def button_shown(self, name: str) -> bool:
        return any(
            one.name == name and one.ctype == "ControlType.Button" for one in self.snapshot()
        )

    def _edits(self, field: str) -> list[Node]:
        named = [
            one for one in self.snapshot() if one.ctype == "ControlType.Edit" and one.name == field
        ]
        return sorted(named, key=lambda one: one.rect is None or one.offscreen)

    def _page_has(self, words: str, nodes: list[Node]) -> bool:
        pattern = [
            doc.element.GetCurrentPattern(self.u.TextPattern.Pattern)
            for doc in self._documents(nodes)
        ]
        return any(p.DocumentRange.FindText(words, False, False) is not None for p in pattern)

    def _documents(self, nodes: list[Node]) -> list[Node]:
        return [
            one for one in nodes if one.top == APP_TITLE and one.ctype == "ControlType.Document"
        ]

    def _value(self, one: Node) -> str:
        return str(one.element.GetCurrentPattern(self.u.ValuePattern.Pattern).Current.Value)

    # ---- "in view": on the screen, and its middle inside the page (the same rule as drive_app.py)

    def _page(self, nodes: list[Node]) -> Rect:
        for one in nodes:
            if (
                one.top == APP_TITLE
                and one.ctype == "ControlType.Document"
                and one.rect is not None
            ):
                return one.rect
        for one in nodes:
            if one.top == APP_TITLE and one.ctype == "ControlType.Window" and one.rect:
                return one.rect
        raise NotThere("the page of the app")

    def _in_view(self, one: Node, nodes: list[Node]) -> bool:
        if one.rect is None or one.offscreen:
            return False
        if one.top != APP_TITLE:
            return True  # a file window is not scrolled
        _, top, _, height = self._page(nodes)
        return top + 5 < one.middle[1] < top + height - 5

    def _under_tab_bar(self, one: Node, nodes: list[Node]) -> bool:
        _, top, _, _ = self._page(nodes)
        return one.top == APP_TITLE and one.middle[1] < top + TAB_BAR_HEIGHT

    def _turn(self, one: Node, nodes: list[Node]) -> None:
        """Turn the wheel one step towards the control, when it has a place."""
        if one.rect is None:
            return
        x, top, width, height = self._page(nodes)
        down = one.middle[1] > top + height / 2
        move_to(int(x + width / 2), int(top + height / 2))
        wheel(down)


@dataclass(slots=True)
class WindowsApp:
    """The installed program, with one data folder and its own settings for each journey."""

    out: Path
    person: Person
    process: subprocess.Popen[bytes] | None = None

    @property
    def exe(self) -> Path:
        return APP_FOLDER / "clause-tracer.exe"

    @property
    def data(self) -> Path:
        return self.out / "data"

    def start(self, replies: Path) -> None:
        words = [str(self.exe), "--saved-replies", str(replies), "--data-dir", str(self.data)]
        # Each journey has its own settings, so the first start of each one is a first launch.
        env = {**os.environ, "APPDATA": str(self.out / "appdata")}
        with (self.out / "app.log").open("ab") as log:
            self.process = subprocess.Popen(words, stdout=log, stderr=log, env=env)
        self.person.pid = self.process.pid
        self._maximise()

    def _maximise(self) -> None:
        """Fill the screen once after each start: the window is larger than a 1024 x 768 screen."""
        u = self.person.u

        def look() -> bool | None:
            for one in self.person.snapshot():
                if one.name == APP_TITLE and one.ctype == "ControlType.Window" and one.rect:
                    pattern = one.element.GetCurrentPattern(u.WindowPattern.Pattern)
                    pattern.SetWindowVisualState(u.WindowVisualState.Maximized)
                    return True
            return None

        self.person.wait_until(look, "the window of the app")
        self.person.wait_until(
            lambda: True if self.person.button_shown("Restore") else None, "the window is maximised"
        )

    def close(self, me: journeys.Person) -> None:
        """Close the window with the keyboard. The program must then end by itself."""
        assert self.process is not None
        me.press("alt+F4")
        code = self.process.wait(timeout=WAIT_SECONDS)
        if code != 0:
            raise NotThere(f"a normal end of the app: its exit code is {code}")

    def stop(self) -> None:
        if self.process is not None and self.process.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)], check=False)
            self.process.wait(timeout=WAIT_SECONDS)

    def remove(self) -> None:
        """Remove the app if an earlier journey left it. Its data stays in the journey's folder."""
        uninstaller = APP_FOLDER / "unins000.exe"
        if not uninstaller.exists():
            return
        subprocess.run([str(uninstaller), *SILENT], timeout=EXIT_SECONDS, check=False)
        deadline = time.monotonic() + WAIT_SECONDS
        while APP_FOLDER.exists() and time.monotonic() < deadline:
            time.sleep(0.5)
        if APP_FOLDER.exists():
            raise NotThere("the app folder is still there after the uninstaller")

    def install(self, setup: Path, version: str) -> None:
        """Run the installer with nobody present, and check its version in the uninstall entry."""
        code = subprocess.run(
            [str(setup), *SILENT, f"/LOG={self.out / 'setup.log'}"],
            timeout=EXIT_SECONDS,
            check=False,
        ).returncode
        if code != 0 or not self.exe.exists():
            raise NotThere(f"the installer exit code is {code}; app exists {self.exe.exists()}")
        shown = _display_version()
        print(f"  uninstall entry shows {shown}", flush=True)
        if shown != version:
            raise NotThere(f"version {version} installed: the uninstall entry shows {shown}")


def _display_version() -> str:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        value, _ = winreg.QueryValueEx(key, "DisplayVersion")
    return str(value)


# ---- the two journeys of Windows that differ from Linux


def windows_line_ends(app: WindowsApp, replies: Path, me: Person) -> None:
    """Journey C: a contract with Windows line ends, in a folder with a space and an accent.

    The app fills in both names and both addresses from the contract; the journey reads them.
    The service provider is picked as in the other journeys, and the privacy page lists the names.
    """
    contract = app.out / FOLDER_NAME / CONTRACT.name
    contract.parent.mkdir(parents=True, exist_ok=True)
    contract.write_bytes(CONTRACT.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    app.start(replies)
    journeys.go_home_without_a_key(me)
    me.click("link", "Start your first review")
    me.click("push button", "Choose a file")
    me.open_file(contract)
    me.read("developer-agreement.txt")
    both = ["Brightline Studio Ltd", "Karim Benali"]
    me.wait_until(lambda: True if me.entries("Name") == both else None, "both names")
    addresses = [
        "14 Harbour Street, Leeds LS1 4AB",
        "27 Rue Didouche Mourad, Algiers 16000, Algeria",
    ]
    me.wait_until(lambda: True if me.entries("Address") == addresses else None, "both addresses")
    journeys.pick_the_party(me)
    me.picture("party-filled")
    journeys.continue_to_privacy(me)
    me.find("check box", "Karim Benali", whole=False)
    me.find("check box", "Brightline Studio Ltd", whole=False)
    me.picture("names-in-the-list")
    app.close(me)


def update_from_draft(
    app: WindowsApp, old: tuple[Path, Path], new: tuple[Path, Path], me: Person
) -> None:
    """Journey B on Windows: the draft made in 0.9.0 goes on, in the new version, from Home."""
    old_setup, old_replies = old
    new_setup, new_replies = new
    app.install(old_setup, OLD_VERSION)
    app.start(old_replies)
    journeys.go_home_without_a_key(me)
    journeys.open_the_contract(
        me, CONTRACT, journeys.type_the_party, text="developer-agreement.txt"
    )
    me.click("link", "Home")
    me.find("heading", "Reviews")
    me.read("developer-agreement.txt")
    me.picture("draft-on-home")
    app.close(me)
    app.install(new_setup, NEW_VERSION)
    app.start(new_replies)
    journeys.see_home_at_once(me)
    me.click("link", "Continue")
    journeys.pick_the_party(me)
    journeys.continue_to_privacy(me)
    me.click("push button", "Start the review")
    journeys.check_the_labels(me)
    app.close(me)
    app.start(new_replies)
    journeys.see_home_at_once(me)
    journeys.open_from_home(me)
    app.close(me)


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Drive the installed app on Windows.")
    commands = parser.add_subparsers(dest="journey", required=True)
    for name in ("new-installation", "windows-line-ends"):
        command = commands.add_parser(name)
        for word in ("setup", "replies", "out"):
            command.add_argument(word, type=Path)
    update = commands.add_parser("update")
    for word in ("setup_old", "replies_old", "setup_new", "replies_new", "out"):
        update.add_argument(word, type=Path)
    options = parser.parse_args(arguments)
    out = options.out.resolve() / options.journey
    out.mkdir(parents=True, exist_ok=True)
    print(make_dpi_aware(), flush=True)
    print(f"Journey: {options.journey}", flush=True)
    me = Person(load_uia(), out)
    app = WindowsApp(out, me)
    try:
        app.remove()
        if options.journey == "update":
            old = (options.setup_old.resolve(), options.replies_old.resolve())
            new = (options.setup_new.resolve(), options.replies_new.resolve())
            update_from_draft(app, old, new, me)
        else:
            app.install(options.setup.resolve(), NEW_VERSION)
            if options.journey == "new-installation":
                journeys.new_installation(app, options.replies.resolve(), me)
            else:
                windows_line_ends(app, options.replies.resolve(), me)
    except Exception as error:
        me.picture("failed")
        print(f"FAIL {options.journey}: {type(error).__name__}: {error}", flush=True)
        return 1
    finally:
        app.stop()
    print(f"PASS {options.journey}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
