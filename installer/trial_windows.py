"""Temporary trial (branch test/windows-app-trial): drive the installed Windows app like a person.

Usage: python installer/trial_windows.py SETUP REPLIES OUT [--contract checkout|lf|crlf]
Input:   the Windows installer and the saved replies (from trial-build.yml).
Output:  OUT/log.txt (one line for each step and each answer Q1 to Q7), pictures NN-name.png,
         control trees tree-NN-name.txt, roles.txt (Q7), the app's log and its start output.
Effects: installs the app silently, starts it, and moves the real mouse and keyboard.
         It runs on a GitHub test computer only.
"""

import argparse
import ctypes
import math
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final

ROOT: Final = Path(__file__).resolve().parents[1]
SAMPLE: Final = ROOT / "src" / "clause_tracer" / "ingest" / "samples" / "developer-agreement.txt"
EXE: Final = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Clause Tracer" / "clause-tracer.exe"
)
APP_TITLE: Final = "Clause Tracer"
WAIT_SECONDS: Final = 60.0
POLL: Final = 0.5
EXPECTED_LABELS: Final = {
    "WALK-AWAY 3": ("1", "7a", "9"),
    "UNSURE 3": ("4", "5", "10"),
    "ACCEPTABLE 4": ("2", "3", "7b", "8"),
    "PREFERRED 1": ("6",),
}
CLAUSE_OF_1: Final = "Invoices will be paid within 60 days"
CLAUSE_OF_7A: Final = "is a work made for hire and belongs to the Agency"
NOTE: Final = "Ask Sarah for thirty days"
WORDS: Final = "designs and builds websites"
FIELD_FIND: Final = "Type words to find and replace"

# ---- Windows input (ctypes): SendInput for the mouse buttons, the wheel and the keys.

user32 = ctypes.WinDLL("user32", use_last_error=True) if sys.platform == "win32" else None
INPUT_MOUSE: Final = 0
INPUT_KEYBOARD: Final = 1
MOUSEEVENTF_LEFTDOWN: Final = 0x0002
MOUSEEVENTF_LEFTUP: Final = 0x0004
MOUSEEVENTF_WHEEL: Final = 0x0800
KEYEVENTF_KEYUP: Final = 0x0002
KEYEVENTF_SCANCODE: Final = 0x0008
MAPVK_VK_TO_VSC: Final = 0
VK_SHIFT: Final = 0x10
VK_CONTROL: Final = 0x11
VK_MENU: Final = 0x12
VK_TAB: Final = 0x09
VK_F4: Final = 0x73
VK_A: Final = 0x41
SM_CXSCREEN: Final = 0
SM_CYSCREEN: Final = 1
SPI_SETSCREENREADER: Final = 0x0047
SPIF_SENDCHANGE: Final = 0x0002
GA_ROOT: Final = 2
CHARS: Final = {"slash": "/", "bracketright": "]", "bracketleft": "[", "1": "1"}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _InputUnion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


if user32 is not None:
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.VkKeyScanW.restype = ctypes.c_short
    user32.WindowFromPoint.argtypes = [POINT]
    user32.WindowFromPoint.restype = ctypes.c_void_p
    user32.GetAncestor.argtypes = [ctypes.c_void_p, wintypes.UINT]
    user32.GetAncestor.restype = ctypes.c_void_p
    user32.GetWindowTextW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR, ctypes.c_int]


def send(*inputs: INPUT) -> None:
    assert user32 is not None
    array = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise OSError(f"SendInput sent {sent} of {len(inputs)} (error {ctypes.get_last_error()})")


def _mouse(flags: int, data: int = 0) -> INPUT:
    return INPUT(INPUT_MOUSE, _InputUnion(mi=MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)))


def _key(vk: int, down: bool) -> INPUT:
    assert user32 is not None
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_SCANCODE | (0 if down else KEYEVENTF_KEYUP)
    return INPUT(INPUT_KEYBOARD, _InputUnion(ki=KEYBDINPUT(0, scan, flags, 0, 0)))


def tap_char(char: str) -> None:
    """Press the key that types one character, with Shift when the layout needs it."""
    assert user32 is not None
    code = int(user32.VkKeyScanW(ord(char)))
    if code == -1:
        raise ValueError(f"no key types {char!r}")
    vk, shift = code & 0xFF, (code >> 8) & 0xFF
    if shift & ~1:
        raise ValueError(f"{char!r} needs Ctrl or Alt, which this trial does not press")
    events = [_key(VK_SHIFT, True)] if shift & 1 else []
    events += [_key(vk, True), _key(vk, False)]
    if shift & 1:
        events.append(_key(VK_SHIFT, False))
    send(*events)
    time.sleep(0.02)


def type_text(text: str) -> None:
    for char in text:
        tap_char(char)


def press(name: str) -> None:
    """A key by name: a character, Tab, ctrl+a or alt+F4."""
    assert user32 is not None
    if name == "Tab":
        send(_key(VK_TAB, True), _key(VK_TAB, False))
    elif name == "ctrl+v":
        send(_key(VK_CONTROL, True), _key(0x56, True), _key(0x56, False), _key(VK_CONTROL, False))
    elif name == "ctrl+a":
        send(_key(VK_CONTROL, True), _key(VK_A, True), _key(VK_A, False), _key(VK_CONTROL, False))
    elif name == "Return":
        send(_key(0x0D, True), _key(0x0D, False))
    elif name == "alt+F4":
        send(_key(VK_MENU, True), _key(VK_F4, True), _key(VK_F4, False), _key(VK_MENU, False))
    else:
        tap_char(CHARS[name])
    time.sleep(0.1)


def move_to(x: int, y: int) -> None:
    assert user32 is not None
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.05)


def left_button(down: bool) -> None:
    send(_mouse(MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP))


def wheel(down: bool) -> None:
    send(_mouse(MOUSEEVENTF_WHEEL, -120 if down else 120))
    time.sleep(0.15)


def window_text_at(x: int, y: int) -> str:
    """The title and the process of the top window under this point, for the log."""
    assert user32 is not None
    hwnd = user32.WindowFromPoint(POINT(int(x), int(y)))
    if not hwnd:
        return "nothing"
    root = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
    buffer = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(root, buffer, 200)
    return f"window {buffer.value!r}"


def make_dpi_aware() -> str:
    """Per-monitor DPI awareness before any coordinate is read. Gives what the call said."""
    shcore = ctypes.WinDLL("shcore")
    result = shcore.SetProcessDpiAwareness(2)
    return f"SetProcessDpiAwareness(2) -> {result:#x}"


def set_screen_reader_flag() -> str:
    assert user32 is not None
    ok = user32.SystemParametersInfoW(SPI_SETSCREENREADER, 0, ctypes.c_void_p(1), SPIF_SENDCHANGE)
    return f"SPI_SETSCREENREADER TRUE -> {bool(ok)}"


def grab(path: Path) -> float:
    from PIL import ImageGrab, ImageStat

    picture = ImageGrab.grab(all_screens=True).convert("RGB")
    picture.save(path)
    return float(ImageStat.Stat(picture.convert("L")).mean[0])


def dll_of(name: str) -> str:
    """The full path of a .NET Framework assembly in the global cache (or the framework folder)."""
    windir = Path(os.environ.get("WINDIR", "C:\\Windows"))
    cache = windir / "Microsoft.NET" / "assembly" / "GAC_MSIL"
    found = sorted(cache.glob(f"{name}/*/{name}.dll"))
    framework = windir / "Microsoft.NET" / "Framework64" / "v4.0.30319"
    if not found:
        found = sorted(framework.rglob(f"{name}.dll"))
    if not found:
        listed = sorted(path.name for path in cache.glob("*UIA*")) if cache.exists() else []
        raise NotThere(f"no {name}.dll; cache names: {listed}")
    return str(found[-1])


def load_uia() -> SimpleNamespace:
    """Load .NET Framework and System.Windows.Automation through pythonnet."""
    import pythonnet

    try:
        pythonnet.load("netfx")
        runtime = "netfx"
    except Exception as error:  # the default runtime is the fallback
        runtime = f"default, netfx failed: {error}"
    import clr

    dlls = [dll_of(name) for name in ("UIAutomationClient", "UIAutomationTypes", "WindowsBase")]
    for dll in dlls:
        clr.AddReference(dll)
    from System.Windows import Point
    from System.Windows.Automation import (
        AutomationElement,
        CacheRequest,
        Condition,
        TextPattern,
        TogglePattern,
        TreeScope,
        ValuePattern,
        WindowPattern,
        WindowVisualState,
    )

    return SimpleNamespace(
        runtime=runtime + f" {dlls}",
        AutomationElement=AutomationElement,
        CacheRequest=CacheRequest,
        Point=Point,
        Condition=Condition,
        TextPattern=TextPattern,
        TogglePattern=TogglePattern,
        TreeScope=TreeScope,
        ValuePattern=ValuePattern,
        WindowPattern=WindowPattern,
        WindowVisualState=WindowVisualState,
    )


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if sys.platform == "win32" else None
CF_UNICODETEXT: Final = 13
GMEM_MOVEABLE: Final = 0x0002
if user32 is not None and kernel32 is not None:
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = ctypes.c_void_p


def _open_clipboard() -> None:
    assert user32 is not None
    for _ in range(50):
        if user32.OpenClipboard(None):
            return
        time.sleep(0.1)
    raise OSError("the clipboard stayed busy")


def set_clipboard(text: str) -> None:
    """Put text on the Windows clipboard, as a copy would."""
    assert user32 is not None and kernel32 is not None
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
    assert user32 is not None and kernel32 is not None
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


def can_type(text: str) -> bool:
    """True when every character has a key on this keyboard layout."""
    assert user32 is not None
    return all(int(user32.VkKeyScanW(ord(char))) != -1 for char in text)


def type_path(path: Path) -> None:
    """Type a path with real keys. A character with no key (such as e-acute) is pasted instead."""
    text = str(path)
    if can_type(text):
        type_text(text)
        return
    set_clipboard(text)
    press("ctrl+a")
    press("ctrl+v")


class NotThere(AssertionError):
    """A control or a text that a person must see did not come, or a check failed."""


@dataclass(frozen=True, slots=True)
class Node:
    element: Any
    top: str  # the name of the top-level window that holds the control
    ctype: str  # for example "ControlType.Button"
    localized: str
    name: str
    auto_id: str
    cls: str
    rect: tuple[float, float, float, float] | None  # x, y, width, height; None when empty
    offscreen: bool
    enabled: bool

    @property
    def middle(self) -> tuple[int, int]:
        assert self.rect is not None
        x, y, width, height = self.rect
        return int(x + width / 2), int(y + height / 2)


def rect_of(rect: Any) -> tuple[float, float, float, float] | None:
    values = (rect.X, rect.Y, rect.Width, rect.Height)
    if rect.IsEmpty or any(math.isinf(v) or math.isnan(v) for v in values):
        return None
    return values


def _pick(
    nodes: list[Node],
    ctype: str | None,
    name: str,
    exact: bool,
    top: str | None,
    auto_id: str | None = None,
) -> Node | None:
    """The first control with this role and these words; a shown one is preferred."""
    matches = []
    for one in nodes:
        if ctype is not None and one.ctype != f"ControlType.{ctype}":
            continue
        if top is not None and one.top != top:
            continue
        if auto_id is not None and one.auto_id != auto_id:
            continue
        found_words = one.name == name if exact else name in one.name
        if not found_words:
            continue
        matches.append(one)
    shown = [one for one in matches if not one.offscreen and one.rect is not None]
    return next(iter(shown or matches), None)


class Trial:
    def __init__(self, u: SimpleNamespace, out: Path, replies: Path, contract: Path) -> None:
        self.u = u
        self.out = out
        self.replies = replies
        self.contract = contract
        self.data = out / "data"
        self.proc: subprocess.Popen[bytes] | None = None
        self.pid = 0
        self.pictures = 0
        self.trees = 0
        self.steps_needed: list[str] = []
        self.roles: dict[tuple[str, str], dict[str, Any]] = {}
        self.started = time.monotonic()

    # ---- log, pictures, trees

    def log(self, line: str) -> None:
        text = f"{time.monotonic() - self.started:7.1f} {line}"
        print(text, flush=True)
        with (self.out / "log.txt").open("a", encoding="utf-8") as stream:
            stream.write(text + "\n")

    def answer(self, number: int, ok: bool, detail: str) -> None:
        self.log(f"Q{number} {'YES' if ok else 'NO'}: {detail}")

    def picture(self, name: str) -> None:
        self.pictures += 1
        path = self.out / f"{self.pictures:02d}-{name}.png"
        brightness = grab(path)
        note = "  (almost black: the picture shows no page)" if brightness < 5 else ""
        self.log(f"picture {path.name} brightness {brightness:.1f}{note}")

    def dump(self, name: str) -> list[Node]:
        nodes = self.snapshot()
        self.trees += 1
        lines = []
        for one in nodes:
            key = (one.ctype, one.localized)
            if key not in self.roles:
                self.roles[key] = {"count": 0, "examples": [], "patterns": self._patterns(one)}
            entry = self.roles[key]
            entry["count"] += 1
            if one.name and len(entry["examples"]) < 3 and one.name not in entry["examples"]:
                entry["examples"].append(one.name)
            lines.append(
                f"{one.top} | {one.ctype} | {one.localized!r} | {one.name!r} | {one.auto_id!r} | "
                f"{one.cls!r} | {one.rect} | off={one.offscreen} | enabled={one.enabled}"
            )
        (self.out / f"tree-{self.trees:02d}-{name}.txt").write_text(
            "\n".join(lines), encoding="utf-8"
        )
        return nodes

    def _patterns(self, one: Node) -> list[str]:
        try:
            return sorted(str(p.ProgrammaticName) for p in one.element.GetSupportedPatterns())
        except Exception:
            return []

    # ---- the app

    def start(self) -> None:
        words = [str(EXE), "--saved-replies", str(self.replies), "--data-dir", str(self.data)]
        with (self.out / "app-start.txt").open("ab") as stream:
            self.proc = subprocess.Popen(words, stdout=stream, stderr=subprocess.STDOUT)
        self.pid = self.proc.pid
        self.log(f"started {EXE.name} pid {self.pid} with --saved-replies and --data-dir")

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(self.proc.pid)],
                check=False,
                capture_output=True,
            )
            self.proc.wait(timeout=30)
        self.log(f"app stopped, exit code {self.proc.returncode if self.proc else None}")

    def top_windows(self) -> list[Any]:
        u = self.u
        kids = u.AutomationElement.RootElement.FindAll(
            u.TreeScope.Children, u.Condition.TrueCondition
        )
        found = []
        for index in range(kids.Count):
            window = kids[index]
            current = window.Current
            if current.ProcessId == self.pid or current.Name == APP_TITLE:
                found.append(window)
        return found

    def snapshot(self) -> list[Node]:
        """The controls, read again when the tree changes during the read."""
        for attempt in range(5):
            try:
                return self._snapshot_once()
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(POLL)
        raise NotThere("the tree could not be read")

    def _snapshot_once(self) -> list[Node]:
        """Every control of the app's windows, with the properties read in one call each."""
        u = self.u
        cache = u.CacheRequest()
        for prop in (
            u.AutomationElement.NameProperty,
            u.AutomationElement.ControlTypeProperty,
            u.AutomationElement.LocalizedControlTypeProperty,
            u.AutomationElement.AutomationIdProperty,
            u.AutomationElement.ClassNameProperty,
            u.AutomationElement.BoundingRectangleProperty,
            u.AutomationElement.IsOffscreenProperty,
            u.AutomationElement.IsEnabledProperty,
        ):
            cache.Add(prop)
        nodes: list[Node] = []
        for window in self.top_windows():
            top = str(window.Current.Name or "")
            activation = cache.Activate()
            try:
                found = window.FindAll(u.TreeScope.Subtree, u.Condition.TrueCondition)
                for index in range(found.Count):
                    nodes.append(self._node(found[index], top))
            finally:
                activation.Dispose()
        return nodes

    def _node(self, element: Any, top: str) -> Node:
        cached = element.Cached
        return Node(
            element=element,
            top=top,
            ctype=str(cached.ControlType.ProgrammaticName),
            localized=str(cached.LocalizedControlType or ""),
            name=str(cached.Name or ""),
            auto_id=str(cached.AutomationId or ""),
            cls=str(cached.ClassName or ""),
            rect=rect_of(cached.BoundingRectangle),
            offscreen=bool(cached.IsOffscreen),
            enabled=bool(cached.IsEnabled),
        )

    def window_rect(self, nodes: list[Node]) -> tuple[float, float, float, float] | None:
        for one in nodes:
            if one.name == APP_TITLE and one.ctype == "ControlType.Window" and one.rect:
                return one.rect
        return None

    def visible(self, one: Node, nodes: list[Node]) -> bool:
        if one.rect is None or one.offscreen:
            return False
        if one.top != APP_TITLE:
            return True  # a file window is not scrolled
        frame = self.window_rect(nodes)
        if frame is None:
            return False
        x, y, width, height = frame
        cx, cy = one.middle
        return x < cx < x + width and y + 30 < cy < y + height - 10

    def scroll_towards(self, one: Node, nodes: list[Node]) -> None:
        frame = self.window_rect(nodes)
        if frame is None or one.rect is None:
            return
        x, y, width, height = frame
        move_to(x + width // 2, y + height // 2)
        wheel(down=one.middle[1] > y + height // 2)

    def wait_node(
        self,
        ctype: str | None,
        name: str,
        *,
        exact: bool = True,
        top: str | None = None,
        auto_id: str | None = None,
        enabled: bool = True,
        timeout: float = WAIT_SECONDS,
    ) -> Node:
        """Wait for one control with this role and these words, in view, and not moving."""
        end = time.monotonic() + timeout
        previous: tuple[float, ...] | None = None
        last_error = ""
        while time.monotonic() < end:
            try:
                nodes = self.snapshot()
                one = _pick(nodes, ctype, name, exact, top, auto_id)
                if one is not None and (one.enabled or not enabled):
                    if self.visible(one, nodes):
                        if one.rect == previous:
                            return one
                        previous = one.rect
                    else:
                        self.scroll_towards(one, nodes)
                        previous = None
                        continue
            except Exception as error:  # the page changed while it was read
                last_error = f"{type(error).__name__}: {error}"
            time.sleep(POLL)
        raise NotThere(f"{ctype or 'any'} {name!r} not in view after {timeout:.0f} s {last_error}")

    def find_node(self, ctype: str | None, name: str, *, exact: bool = True) -> Node:
        """Wait for a control with these words to exist. It need not be in view."""
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            try:
                one = _pick(self.snapshot(), ctype, name, exact, None)
                if one is not None:
                    return one
            except Exception:
                pass
            time.sleep(POLL)
        raise NotThere(f"{ctype or 'any'} {name!r} did not appear within 60 s")

    def wait_text(self, words: str, *, scroll: bool = True) -> Node:
        """Wait for a text in the app's page. The wheel turns only when `scroll` is set."""
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            try:
                nodes = self.snapshot()
                for one in nodes:
                    if one.top == APP_TITLE and words in one.name and one.rect is not None:
                        if self.visible(one, nodes):
                            return one
                        if scroll:
                            self.scroll_towards(one, nodes)
                            break
            except Exception:
                pass
            time.sleep(POLL)
        raise NotThere(f"the text {words!r} did not come within 60 s")

    def click_radio_in(self, words: str) -> Node:
        """Click the radio button inside the group whose name holds these words.

        In UI Automation the radio's own name is "Their name"; the party's words are the name of
        its group. So the radio is found by its place inside that group.
        """
        end = time.monotonic() + WAIT_SECONDS
        previous: tuple[float, ...] | None = None
        while time.monotonic() < end:
            try:
                nodes = self.snapshot()
                groups = [
                    one
                    for one in nodes
                    if one.ctype == "ControlType.Group" and words in one.name and one.rect
                ]
                if groups:
                    gx, gy, gw, gh = groups[0].rect or (0, 0, 0, 0)
                    radios = [
                        one
                        for one in nodes
                        if one.ctype == "ControlType.RadioButton"
                        and one.rect
                        and gx <= one.middle[0] <= gx + gw
                        and gy <= one.middle[1] <= gy + gh
                    ]
                    if radios:
                        radio = radios[0]
                        if self.visible(radio, nodes):
                            if radio.rect == previous:
                                x, y = radio.middle
                                move_to(x, y)
                                where = self.hit_at(x, y)
                                left_button(True)
                                time.sleep(0.05)
                                left_button(False)
                                self.log(
                                    f"clicked radio {radio.name!r} in group {groups[0].name!r} "
                                    f"at {x},{y}; "
                                    f"under the pointer: {where}"
                                )
                                return radio
                            previous = radio.rect
                        else:
                            self.scroll_towards(radio, nodes)
                            previous = None
                            continue
            except Exception:
                pass
            time.sleep(POLL)
        raise NotThere(f"no radio button in a group with {words!r} within 60 s")

    def click(self, ctype: str | None, name: str, **kwargs: Any) -> Node:
        one = self.wait_node(ctype, name, **kwargs)
        x, y = one.middle
        move_to(x, y)
        where = self.hit_at(x, y)
        left_button(True)
        time.sleep(0.05)
        left_button(False)
        self.log(f"clicked {one.ctype} {one.name!r} at {x},{y}; under the pointer: {where}")
        return one

    def hit_at(self, x: int, y: int) -> str:
        """What UI Automation says is under the pointer, and the window on top of it."""
        try:
            element = self.u.AutomationElement.FromPoint(self.u.Point(x, y))
            current = element.Current
            found = f"{current.ControlType.ProgrammaticName} {current.Name!r}"
        except Exception as error:
            found = f"no element ({type(error).__name__})"
        return f"{found}; {window_text_at(x, y)}"

    def text_value(self, one: Node) -> str | None:
        try:
            pattern = one.element.GetCurrentPattern(self.u.ValuePattern.Pattern)
            return str(pattern.Current.Value)
        except Exception:
            return None

    def wait_value(self, name: str, words: str) -> None:
        end = time.monotonic() + WAIT_SECONDS
        value: str | None = None
        while time.monotonic() < end:
            try:
                one = _pick(self.snapshot(), "Edit", name, False, APP_TITLE)
                value = self.text_value(one) if one is not None else None
                if value == words:
                    return
            except Exception:
                pass
            time.sleep(POLL)
        raise NotThere(f"the field {name!r} holds {value!r}, not {words!r}")

    def fill(self, name: str, words: str) -> None:
        self.click("Edit", name, exact=False)
        press("ctrl+a")
        type_text(words)
        self.wait_value(name, words)

    def text_rects(self, doc: Node, words: str) -> list[tuple[float, float, float, float]]:
        pattern = doc.element.GetCurrentPattern(self.u.TextPattern.Pattern)
        found = pattern.DocumentRange.FindText(words, False, False)
        if found is None:
            return []
        rects = []
        for rect in found.GetBoundingRectangles():
            values = rect_of(rect)
            if values is not None:
                rects.append(values)
        return rects

    def drag_words(self, words: str) -> None:
        """Bring the words into view with the wheel, then drag across them with the mouse."""
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            nodes = self.snapshot()
            docs = [
                one for one in nodes if one.top == APP_TITLE and one.ctype == "ControlType.Document"
            ]
            rects = self.text_rects(docs[0], words) if docs else []
            frame = self.window_rect(nodes)
            if frame is None:
                time.sleep(POLL)
                continue
            x, y, width, height = frame
            if not rects:
                self.log("the words are not in the page yet: wheel down")
                move_to(x + width // 2, y + height // 2)
                wheel(down=True)
            else:
                first, last = rects[0], rects[-1]
                if y + 120 < first[1] and last[1] + last[3] < y + height - 80:
                    # The page may still be scrolling: the rectangles must hold still for 1 s.
                    time.sleep(1.0)
                    if self.text_rects(docs[0], words) != rects:
                        self.log("the rectangles moved after the wheel: read them again")
                        time.sleep(POLL)
                        continue
                    self.log(
                        f"words {words!r}: {len(rects)} rectangles, first {first}, last {last}"
                    )
                    start = (int(first[0] + 2), int(first[1] + first[3] / 2))
                    stop = (int(last[0] + last[2] - 2), int(last[1] + last[3] / 2))
                    move_to(*start)
                    left_button(True)
                    for part in range(1, 11):
                        move_to(
                            start[0] + (stop[0] - start[0]) * part // 10,
                            start[1] + (stop[1] - start[1]) * part // 10,
                        )
                    left_button(False)
                    self.log(f"dragged from {start} to {stop}")
                    return
                move_to(x + width // 2, y + height // 2)
                wheel(down=last[1] + last[3] >= y + height - 80 and first[1] > y + 120)
            time.sleep(POLL)
        raise NotThere(f"the words {words!r} did not come into view within 60 s")

    # ---- the file window

    def open_file(self, path: Path) -> None:
        self.click("Button", "Choose a file")
        dialog = self.wait_node("Window", "Open", exact=True, enabled=False)
        self.log(f"file window found: {dialog.ctype} {dialog.name!r} class {dialog.cls!r}")
        self.dump("file-window")
        field = self.wait_node("Edit", "File name:", exact=True, auto_id="1148", enabled=False)
        x, y = field.middle
        move_to(x, y)
        left_button(True)
        left_button(False)
        time.sleep(0.2)
        type_path(path)
        end = time.monotonic() + WAIT_SECONDS
        value: str | None = None
        while time.monotonic() < end:
            field = _pick(self.snapshot(), "Edit", "File name:", True, None, "1148")
            value = self.text_value(field) if field is not None else None
            if value is not None and value.lower() == str(path).lower():
                break
            time.sleep(POLL)
        self.log(f"typed path; the field holds {value!r}")
        if value is None or value.lower() != str(path).lower():
            raise NotThere(f"the file window holds {value!r}, not the path")
        self.picture("file-window")
        self.click("Button", "Open", exact=True, auto_id="1")

    # ---- the questions

    def fit_window(self) -> None:
        """Make the app window fit the screen when it is bigger (the trial screen is 1024 x 768)."""
        assert user32 is not None
        screen_w = user32.GetSystemMetrics(SM_CXSCREEN)
        screen_h = user32.GetSystemMetrics(SM_CYSCREEN)
        end = time.monotonic() + WAIT_SECONDS
        frames: list[Node] = []
        while time.monotonic() < end and not frames:
            frames = [
                one
                for one in self.snapshot()
                if one.top == APP_TITLE and one.ctype == "ControlType.Window" and one.rect
            ]
            time.sleep(POLL)
        if not frames:
            raise NotThere("the app window did not come within 60 s")
        window = frames[0]
        assert window.rect is not None
        self.log(f"app window {window.rect}; screen {screen_w} x {screen_h}")
        if window.rect[2] <= screen_w and window.rect[3] <= screen_h:
            return
        pattern = window.element.GetCurrentPattern(self.u.WindowPattern.Pattern)
        pattern.SetWindowVisualState(self.u.WindowVisualState.Maximized)
        time.sleep(1.0)
        self.steps_needed.append("maximised the window to fit the screen")
        self.log(f"maximised; app window now {self.window_rect(self.snapshot())}")

    def q1_first_page(self) -> None:
        self.start()
        self.fit_window()
        try:
            one = self.wait_node("Button", "Check your own contract", timeout=WAIT_SECONDS)
        except NotThere as error:
            self.log(f"not in UI Automation after 60 s: {error}")
            self.steps_needed.append("first wait without the flag: no")
            self.log(set_screen_reader_flag())
            self.stop()
            self.start()
            one = self.wait_node("Button", "Check your own contract", timeout=WAIT_SECONDS)
            self.steps_needed.append("screen reader flag, then restart")
        else:
            self.steps_needed.append("none: the controls came with the first wait")
        self.dump("first-page")
        self.picture("first-page")
        self.answer(
            1,
            True,
            f"name={one.name!r} type={one.ctype} localized={one.localized!r} rect={one.rect}"
            f" steps={self.steps_needed}",
        )

    def q2_mouse(self) -> None:
        self.click("Button", "Check your own contract")
        self.click("Hyperlink", "Skip for now")
        heading = self.find_node("Text", "Reviews")
        brightness = grab(self.out / "q2-reviews.png")
        self.dump("reviews")
        self.picture("reviews")
        self.answer(
            2,
            brightness >= 5,
            f"heading 'Reviews' {heading.ctype} localized={heading.localized!r}; "
            f"picture brightness {brightness:.1f}",
        )

    def q3_file(self, contract: Path) -> None:
        raw = contract.read_bytes()
        crlf = raw.count(b"\r\n")
        lf = raw.count(b"\n") - crlf
        self.log(f"contract file {contract}: {len(raw)} bytes, CRLF {crlf}, bare LF {lf}")
        self.click("Hyperlink", "Start your first review")
        self.open_file(contract)
        self.wait_text("developer-agreement.txt")
        self.dump("contract-page")
        self.picture("contract-page")
        self.answer(
            3, True, f"page shows developer-agreement.txt; file {len(raw)} bytes, CRLF {crlf}"
        )

    def q4_party_and_words(self) -> None:
        self.dump("party-page")
        self.picture("party-page")
        names = [
            (one.name, self.text_value(one))
            for one in self.snapshot()
            if one.top == APP_TITLE and one.ctype == "ControlType.Edit" and one.name == "Name"
        ]
        self.log(f"party name fields: {names}")
        self.click_radio_in("Karim Benali")
        self.click("Button", "Continue")
        self.click("Button", "Looks right, continue")
        self.picture("contract-check")
        self.wait_node("Button", "Start the review")
        self.dump("privacy-page")
        self.picture("privacy-page")
        try:
            self.drag_words(WORDS)
            self.picture("after-drag")
            self.wait_value(FIELD_FIND, WORDS)
            self.picture("words-selected")
            self.answer(4, True, f"drag across {WORDS!r} put it in {FIELD_FIND!r}")
        except NotThere as error:
            self.answer(4, False, f"the drag did not fill the field: {error}")
        self.click("Button", "Start the review")

    def q5_labels(self) -> None:
        headings = list(EXPECTED_LABELS)
        end = time.monotonic() + WAIT_SECONDS
        found: dict[str, tuple[str, ...]] = {}
        while time.monotonic() < end:
            nodes = self.snapshot()
            group = ""
            shown: dict[str, list[str]] = {}
            for one in nodes:
                if one.name in EXPECTED_LABELS and one.top == APP_TITLE:
                    group = one.name
                elif group and one.ctype == "ControlType.Hyperlink" and " Position " in one.name:
                    shown.setdefault(group, []).append(one.name.split()[0])
            found = {name: tuple(positions) for name, positions in shown.items()}
            if (
                all(name in {one.name for one in nodes} for name in headings)
                and found == EXPECTED_LABELS
            ):
                break
            time.sleep(POLL)
        self.dump("labels")
        self.picture("labels")
        texts = [one.name for one in self.snapshot() if one.top == APP_TITLE and one.name]
        (self.out / "page-text.txt").write_text("\n".join(texts), encoding="utf-8")
        ok = found == EXPECTED_LABELS
        self.answer(5, ok, f"headings and positions on the screen: {found}")
        if not ok:
            raise NotThere("the labels of Spec 14.5 are not on the page: see page-text.txt")

    def q6_keys(self) -> None:
        self.click("Hyperlink", "Position 1 · ", exact=False)
        self.wait_text(CLAUSE_OF_1)
        press("bracketright")
        self.find_node(None, "Position 7a · ", exact=False)
        self.log("after ] the view moved to position 7a")
        press("bracketleft")
        self.find_node(None, "Position 1 · ", exact=False)
        self.log("after [ the view moved back to position 1")
        self.answer(6, True, "keys ] and [ moved the view between positions 1 and 7a")

    def confirm_note(self) -> None:
        """A note on position 1, then key 1 (walk-away), then All labels."""
        self.click("Button", "Add a note")
        self.fill("Note", NOTE)
        press("Tab")
        press("1")
        self.find_node(None, "Position 7a · ", exact=False)
        self.picture("confirmed")
        self.click("Button", "All labels", exact=False)
        self.wait_text("1 of 11 positions checked")
        self.picture("all-labels")

    def wait_clipboard(self, start: str) -> str:
        end = time.monotonic() + WAIT_SECONDS
        text = ""
        while time.monotonic() < end:
            text = clipboard_text()
            if text.startswith(start):
                return text
            time.sleep(POLL)
        raise NotThere(f"the clipboard does not start with {start!r}; it holds {text[:60]!r}")

    def save_file(self, path: Path) -> None:
        """The native Save dialog: type the path into its File name field, then Save."""
        self.wait_node("Window", "Save", exact=False, enabled=False)
        field = self.wait_node("Edit", "File name:", exact=True, auto_id="1148", enabled=False)
        x, y = field.middle
        move_to(x, y)
        left_button(True)
        left_button(False)
        time.sleep(0.2)
        press("ctrl+a")
        type_path(path)
        end = time.monotonic() + WAIT_SECONDS
        value: str | None = None
        while time.monotonic() < end:
            field = _pick(self.snapshot(), "Edit", "File name:", True, None, "1148")
            value = self.text_value(field) if field is not None else None
            if value is not None and value.lower() == str(path).lower():
                break
            time.sleep(POLL)
        self.log(f"save dialog holds {value!r}")
        if value is None or value.lower() != str(path).lower():
            raise NotThere(f"the save window holds {value!r}, not the path")
        self.picture("save-window")
        self.click("Button", "Save", exact=True, auto_id="1")
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end and not (path.exists() and path.stat().st_size > 0):
            time.sleep(POLL)
        if not path.exists():
            raise NotThere(f"the file {path} was not written within 60 s")

    def q8_copy_and_pdf(self, pdf: Path) -> None:
        """Copy message (clipboard) and Report > Full contract > Save PDF (native Save dialog)."""
        try:
            set_clipboard("nothing copied yet")
            self.click("Hyperlink", "Output")
            time.sleep(1.0)
            self.dump("output-page")
            self.log(
                "output page edits: "
                + str(
                    [
                        (one.name, one.ctype)
                        for one in self.snapshot()
                        if "Edit" in one.ctype or one.ctype.endswith("ComboBox")
                    ]
                )
            )
            self.wait_value("To", "Sarah Jones, Brightline Studio Ltd")
            self.wait_value("From", "Karim Benali")
            self.click("Button", "Copy message")
            text = self.wait_clipboard("Hi Sarah,").replace("\r\n", "\n")
            self.picture("message-copied")
            ends = text.rstrip().endswith("Thanks,\nKarim")
            placeholder = "\u27e6" in text or "[TO]" in text or "[FROM]" in text
            self.answer(
                8,
                ends and not placeholder,
                f"clipboard starts 'Hi Sarah,'; ends {text.rstrip()[-24:]!r}; "
                f"placeholder {placeholder}",
            )
        except NotThere as error:
            self.answer(8, False, f"copy message: {error}")
        try:
            self.click(None, "Report", exact=True)
            self.dump("report-page")
            self.click(None, "Full contract", exact=False)
            self.dump("report-full-contract")
            self.click("Button", "Save PDF", exact=True)
            self.wait_text("encrypted")
            self.picture("pdf-dialog")
            self.click("Button", "Save PDF", exact=True)
            self.save_file(pdf)
            head = pdf.read_bytes()[:5]
            self.picture("pdf-saved")
            self.answer(
                8,
                head == b"%PDF-",
                f"saved {pdf} ({pdf.stat().st_size} bytes); first bytes {head!r}",
            )
        except NotThere as error:
            self.dump("report-failed")
            self.answer(8, False, f"save PDF: {error}")

    def open_review_from_home(self) -> None:
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            links = {
                one.name
                for one in self.snapshot()
                if one.top == APP_TITLE and one.ctype == "ControlType.Hyperlink"
            }
            for word in ("Continue", "Check"):
                if word in links:
                    self.click("Hyperlink", word, exact=True)
                    return
            time.sleep(POLL)
        raise NotThere("no Continue or Check link on Home")

    def q9_close_and_return(self) -> None:
        """Alt+F4 ends the app with exit code 0; a second start shows the review and its label."""
        assert self.proc is not None
        press("alt+F4")
        try:
            code = self.proc.wait(timeout=WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            self.answer(9, False, "the app did not end 60 s after Alt+F4")
            return
        self.log(f"exit code {code} after Alt+F4")
        self.start()
        try:
            self.fit_window()
            self.find_node("Text", "Reviews")
            self.picture("home-second-start")
            self.open_review_from_home()
            self.wait_text("1 of 11 positions checked")
            self.dump("review-second-start")
            self.picture("review-second-start")
            self.answer(9, code == 0, f"exit code {code}; second start shows the confirmed label")
        except NotThere as error:
            self.answer(9, False, f"exit code {code}; second start: {error}")

    def write_roles(self) -> None:
        lines = []
        for (ctype, localized), entry in sorted(self.roles.items()):
            lines.append(
                f"{ctype} | localized {localized!r} | count {entry['count']} | "
                f"examples {entry['examples']} | patterns {entry['patterns']}"
            )
        (self.out / "roles.txt").write_text("\n".join(lines), encoding="utf-8")


def install(setup: Path, out: Path) -> str:
    code = subprocess.run(
        [str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/LOG={out / 'setup.log'}"],
        timeout=300,
        check=False,
    ).returncode
    if code != 0 or not EXE.exists():
        raise NotThere(f"the installer exit code is {code}; app exists {EXE.exists()}")
    return f"installed; exit code {code}; {EXE}"


def prepare_contract(mode: str, out: Path) -> Path:
    """The contract as the file window will show it: the checkout, or a copy with LF or CRLF."""
    if mode == "checkout":
        return SAMPLE
    text = SAMPLE.read_bytes().replace(b"\r\n", b"\n")
    if mode in ("crlf", "crlf-accent"):
        text = text.replace(b"\n", b"\r\n")
    folder_name = "Contrats sign\u00e9s 2026" if mode == "crlf-accent" else f"contract-{mode}"
    folder = out / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / SAMPLE.name
    path.write_bytes(text)
    return path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Drive the installed app (trial).")
    parser.add_argument("setup", type=Path)
    parser.add_argument("replies", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--contract", choices=("checkout", "lf", "crlf", "crlf-accent"), default="checkout"
    )
    args = parser.parse_args(argv)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    trial: Trial | None = None
    try:
        dpi = make_dpi_aware()
        print(dpi, flush=True)
        assert user32 is not None
        width = user32.GetSystemMetrics(SM_CXSCREEN)
        height = user32.GetSystemMetrics(SM_CYSCREEN)
        print(f"screen {width} x {height}; python {sys.version.split()[0]}", flush=True)
        u = load_uia()
        print(f"pythonnet runtime: {u.runtime}", flush=True)
        print(install(args.setup.resolve(), out), flush=True)
        contract = prepare_contract(args.contract, out)
        trial = Trial(u, out, args.replies.resolve(), contract)
        trial.log(f"environment: screen {width} x {height}; {u.runtime}; contract {args.contract}")
        trial.log(f"DPI: {dpi}; SendInput INPUT size {ctypes.sizeof(INPUT)}")
        (out / "data").mkdir(parents=True, exist_ok=True)
        trial.q1_first_page()
        trial.q2_mouse()
        trial.q3_file(contract)
        trial.q4_party_and_words()
        trial.q5_labels()
        trial.q6_keys()
        trial.confirm_note()
        trial.q8_copy_and_pdf(out / "report.pdf")
        trial.q9_close_and_return()
        trial.log("journey finished")
        return 0
    except Exception as error:
        message = f"{type(error).__name__}: {error}"
        print(f"FAIL: {message}", flush=True)
        if trial is not None:
            trial.log(f"FAIL: {message}")
            try:
                trial.dump("failed")
                trial.picture("failed")
            except Exception as again:
                trial.log(f"could not take the last picture: {again}")
        return 1
    finally:
        if trial is not None:
            trial.stop()
            trial.write_roles()
            for log in (out / "data").rglob("*.log"):
                (out / log.name).write_bytes(log.read_bytes())


if __name__ == "__main__":
    sys.exit(main())
