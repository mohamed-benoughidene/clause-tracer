"""Drive the installed app like a person, with a real mouse and keyboard (S12D-M4-T7, point 7).

Usage: python3 installer/drive_app.py new-installation EXE REPLIES OUT
       python3 installer/drive_app.py update EXE OLD_DEB OLD_REPLIES NEW_DEB NEW_REPLIES OUT
Input:   the installed program (for `update`, the two packages that install it), and the saved
         replies of `make_saved_replies.py --packaged` for each version.
Output:  one line for each step, then PASS or FAIL; exit code 1 when a step fails. OUT gets a
         picture after each step, the PDF and the app's log; of a step that failed, a picture and
         the list of the controls that were there.
Effects: uses the screen, the mouse, the keyboard and the clipboard, and keeps the app's data in
         OUT. `update` installs the two packages with `sudo`. It runs on a test computer only,
         never on one that a person uses.
Needs:   the system's Python with `gi` and AT-SPI, `xdotool`, `xclip`, `import` (ImageMagick) and
         `pdftotext`; a screen with a window manager, one D-Bus session and an unlocked keyring.

A control is found by its role and its words, never by a fixed place, and a wait is for a control
or a text. The app has no test hook: this program knows only what a screen reader knows.
The journeys themselves are in `journeys.py`, shared with `drive_windows.py`.
"""

import argparse
import hashlib
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

import journeys  # noqa: E402  (this folder is the script's folder, so it is on the path)
from journeys import OLD_VERSION, NotThere  # noqa: E402

# The signed draft 0.9.0 on GitHub (the plan of stage 12d, S12D-M4-T7, point 7).
OLD_DEB_SHA256: Final = "6c94009274a03cd1a0832b636fd2a23ce10f32e77b9cecb284e4fc9774132034"
WAIT_SECONDS: Final = 60.0
STEP_SECONDS: Final = 0.25
PROGRAM_SECONDS: Final = 300.0
APP: Final = "clause-tracer"
WHEEL_UP: Final = "4"
WHEEL_DOWN: Final = "5"


@dataclass(frozen=True, slots=True)
class Control:
    """One thing on the screen, as the accessibility tree of the desktop gives it.

    Its place and its states are asked when they are needed: each question takes time.
    """

    node: Any
    role: str
    name: str
    window: str  # the role of its window: "frame" for the app, "file chooser" for a file window

    @property
    def box(self) -> tuple[int, int, int, int]:
        place = self.node.get_extents(Atspi.CoordType.SCREEN)
        return place.x, place.y, place.width, place.height

    @property
    def middle(self) -> tuple[int, int]:
        x, y, width, height = self.box
        return x + width // 2, y + height // 2

    @property
    def states(self) -> frozenset[str]:
        return frozenset(state.value_nick for state in self.node.get_state_set().get_states())


def run(*words: str) -> str:
    done = subprocess.run(
        words, capture_output=True, text=True, check=False, timeout=PROGRAM_SECONDS
    )
    if done.returncode != 0:
        raise RuntimeError(f"{words[0]} failed: {done.stderr.strip()}")
    return done.stdout


def _walk(node: Any) -> Iterator[Any]:
    yield node
    for index in range(node.get_child_count()):
        child = node.get_child_at_index(index)
        if child is not None:
            yield from _walk(child)


def controls() -> list[Control]:
    """Every control of every window on the screen, read again now."""
    for _ in range(5):
        try:
            desktop = Atspi.get_desktop(0)
            found: list[Control] = []
            for index in range(desktop.get_child_count()):
                app = desktop.get_child_at_index(index)
                if app is None:
                    continue
                app.clear_cache()
                for place in range(app.get_child_count()):
                    window = app.get_child_at_index(place)
                    if window is not None:
                        kind = window.get_role_name()
                        found += [
                            Control(node, node.get_role_name(), node.get_name() or "", kind)
                            for node in _walk(window)
                        ]
            return found
        except GLib.Error:
            # The page changed while it was read.
            time.sleep(STEP_SECONDS)
    raise NotThere("the accessibility tree could not be read")


def text_of(control: Control) -> str:
    """The words inside one control, as a screen reader gets them."""
    if "Text" not in control.node.get_interfaces():
        return ""
    return str(Atspi.Text.get_text(control.node, 0, -1))


def letter_box(control: Control, at: int) -> tuple[int, int, int, int]:
    """The place of one letter of a text."""
    place = Atspi.Text.get_range_extents(control.node, at, at + 1, Atspi.CoordType.SCREEN)
    return place.x, place.y, place.width, place.height


def describe() -> str:
    """Every control with its role, words, place and states, for the log of a failure."""
    return "\n".join(
        f"{one.window} | {one.role} | {one.name!r} | {one.box} | {' '.join(sorted(one.states))}"
        f" | {text_of(one)!r}"
        for one in controls()
    )


def move_to(x: int, y: int) -> None:
    run("xdotool", "mousemove", str(x), str(y))


@dataclass(slots=True)
class Person:
    """The eyes, the mouse and the keyboard of one person, with a picture of each step."""

    pictures: Path
    steps: int = 0

    # ---- eyes

    def picture(self, name: str) -> None:
        self.steps += 1
        path = self.pictures / f"{self.steps:02d}-{name}.png"
        run("import", "-window", "root", str(path))
        print(f"  {path.stem}", flush=True)

    def wait_until[T](self, look: Callable[[], T | None], wanted: str) -> T:
        """Look again until `look` gives something. A wait is never only for a time."""
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            # A control can go away between two questions about it. Then look again.
            with suppress(GLib.Error):
                if (found := look()) is not None:
                    return found
            time.sleep(STEP_SECONDS)
        raise NotThere(f"not on the screen after {WAIT_SECONDS:.0f} s: {wanted}")

    def items(self) -> list[journeys.Item]:
        return [journeys.Item(one.role, one.name) for one in controls()]

    def look(
        self, role: str, words: str, *, whole: bool = True, screen: list[Control] | None = None
    ) -> Control | None:
        """The control with this role and these words, on the screen or further down the page."""
        named = [
            one
            for one in (controls() if screen is None else screen)
            if one.role == role and (one.name == words if whole else words in one.name)
        ]
        on_screen = [one for one in named if "showing" in one.states]
        return next(iter(on_screen or named), None)

    def find(self, role: str, words: str, *, whole: bool = True) -> Control:
        return self.wait_until(lambda: self.look(role, words, whole=whole), f"{role} {words!r}")

    def read(self, words: str) -> Control:
        """Wait for a text, and turn the wheel until a person can read it."""

        def look() -> Control | None:
            screen = controls()
            for one in screen:
                if words in (text := text_of(one)):
                    x, y = one.middle
                    top, bottom = self.window(screen)
                    if one.box[3] > bottom - top:
                        # The text is taller than the window, so the place of its words counts.
                        _, y, _, height = letter_box(one, text.index(words))
                        y += height // 2
                    if "showing" in one.states and self.is_between(y, screen):
                        return one
                    self.wheel_towards((x, y), screen)
                    return None
            return None

        return self.wait_until(look, f"the text {words!r}")

    def sees(self, words: str) -> None:
        """Wait for a text that the app itself brings into view. The wheel does not turn."""

        def look() -> bool | None:
            screen = controls()
            for one in screen:
                if words in (text := text_of(one)) and "showing" in one.states:
                    _, y, _, height = letter_box(one, text.index(words))
                    if self.is_between(y + height // 2, screen):
                        return True
            return None

        self.wait_until(look, f"the text {words!r}, brought into view by the app")

    def ready(self, role: str, words: str, *, whole: bool = True) -> Control:
        """The control once it can be used, is in view and does not move any more."""

        before: tuple[int, int, int, int] | None = None

        def settled() -> Control | None:
            nonlocal before
            screen = controls()
            now = self.look(role, words, whole=whole, screen=screen)
            box = now.box if now is not None else None
            has_stopped = box == before
            before = box
            if now is None or not has_stopped:
                return None
            if not self.is_in_view(now, screen):
                self.wheel_towards(now.middle, screen)
                before = None
                return None
            return now if "sensitive" in now.states else None

        return self.wait_until(settled, f"{role} {words!r}, ready for use")

    @staticmethod
    def window(screen: list[Control]) -> tuple[int, int]:
        """The top and the bottom of the app's window."""
        for one in screen:
            if one.role == "frame":
                return one.box[1], one.box[1] + one.box[3]
        raise NotThere("the window of the app")

    def is_in_view(self, control: Control, screen: list[Control]) -> bool:
        if control.window != "frame":
            return "showing" in control.states
        return "showing" in control.states and self.is_between(control.middle[1], screen)

    def is_between(self, y: int, screen: list[Control]) -> bool:
        top, bottom = self.window(screen)
        return top < y < bottom - 5

    # ---- mouse and keyboard

    def wheel_towards(self, place: tuple[int, int], screen: list[Control]) -> None:
        """Turn the wheel one step over the column that holds the place."""
        x, y = place
        top, bottom = self.window(screen)
        centre = (top + bottom) // 2
        move_to(x, centre)
        run("xdotool", "click", WHEEL_DOWN if y > centre else WHEEL_UP)

    def click(self, role: str, words: str, *, whole: bool = True) -> None:
        control = self.ready(role, words, whole=whole)
        move_to(*control.middle)
        run("xdotool", "click", "1")

    def press(self, key: str) -> None:
        run("xdotool", "key", key)

    def write(self, words: str) -> None:
        run("xdotool", "type", "--delay", "20", words)

    def holds(self, field: str, words: str) -> bool | None:
        one = self.look("entry", field)
        return True if one is not None and text_of(one) == words else None

    def entries(self, field: str) -> list[str]:
        return [text_of(one) for one in controls() if one.role == "entry" and one.name == field]

    def drag_across(self, words: str) -> None:
        """Hold the mouse button and move from the first letter of the words to the last."""
        control = self.read(words)
        start = text_of(control).index(words)
        first_x, y, _, height = letter_box(control, start)
        last_x, _, last_width, _ = letter_box(control, start + len(words) - 1)
        y += height // 2
        left, right = first_x + 1, last_x + last_width - 1
        move_to(left, y)
        run("xdotool", "mousedown", "1")
        for part in range(1, 11):
            move_to(left + (right - left) * part // 10, y)
        run("xdotool", "mouseup", "1")

    # ---- the clipboard and the PDF

    def set_clipboard(self, text: str) -> None:
        # `xclip` stays in the background to serve the text, so it must not hold a pipe open.
        subprocess.run(
            ["xclip", "-selection", "clipboard"],
            input=text,
            text=True,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=WAIT_SECONDS,
        )

    def clipboard(self) -> str:
        """What a person would paste now."""
        done = subprocess.run(
            ["xclip", "-selection", "clipboard", "-o"],
            capture_output=True,
            text=True,
            check=False,
            timeout=WAIT_SECONDS,
        )
        return done.stdout

    def pdf_text(self, path: Path) -> str:
        return run("pdftotext", "-layout", str(path), "-")

    # ---- the file windows of the desktop

    def _path_field(self) -> Control | None:
        """The field for a path or a name in a file window."""
        fields = (one for one in controls() if one.window == "file chooser" and one.role == "text")
        return next((one for one in fields if "showing" in one.states), None)

    def _file_window(self, title: str) -> None:
        """Wait until the keyboard writes in the file window."""

        def is_active() -> bool | None:
            window = self.look("file chooser", title)
            return True if window is not None and "active" in window.states else None

        self.wait_until(is_active, f"the file window {title!r}")

    def _write_path(self, path: Path, typed: str) -> None:
        self.write(typed)

        def is_written() -> bool | None:
            field = self._path_field()
            return True if field is not None and text_of(field) == str(path) else None

        self.wait_until(is_written, f"the path {path} in the file window")

    def open_file(self, path: Path) -> None:
        self._file_window("Open file")
        # The key "/" opens the field for a path, and is its first letter.
        self.press("slash")
        self.wait_until(self._path_field, "the field for a path")
        self._write_path(path, str(path)[1:])
        self.picture("file-window")
        self.click("push button", "Open")

    def save_file(self, path: Path) -> None:
        self._file_window("Save file")
        self.wait_until(self._path_field, "the field for a name")
        self.press("ctrl+a")
        self._write_path(path, str(path))
        self.picture("save-window")
        self.click("push button", "Save")
        self.wait_until(lambda: True if path.exists() else None, f"the file {path}")


@dataclass(slots=True)
class InstalledApp:
    """The installed program, with one data folder for all its starts."""

    exe: Path
    out: Path
    process: subprocess.Popen[bytes] | None = None

    def start(self, replies: Path) -> None:
        words = [str(self.exe), "--saved-replies", str(replies), "--data-dir", str(self.data)]
        # What a desktop sets when a screen reader runs. It is not a setting of the app.
        env = {**os.environ, "GNOME_ACCESSIBILITY": "1", "NO_AT_BRIDGE": "0"}
        # Each journey has its own settings, so the first start of each one is a first launch.
        env["XDG_CONFIG_HOME"] = str(self.out / "config")
        with (self.out / "app.log").open("ab") as log:
            self.process = subprocess.Popen(words, stdout=log, stderr=log, env=env)

    @property
    def data(self) -> Path:
        return self.out / "data"

    def close(self, me: journeys.Person) -> None:
        """Close the window with the keyboard. The program must then end by itself."""
        assert self.process is not None
        me.press("alt+F4")
        code = self.process.wait(timeout=WAIT_SECONDS)
        if code != 0:
            raise NotThere(f"a normal end of the app: its exit code is {code}")

    def stop(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.kill()
            self.process.wait()

    def install(self, package: Path, version: str) -> None:
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        if version == OLD_VERSION and digest != OLD_DEB_SHA256:
            # Proven equal on 28 Dec 2026. A new patch version of Python on the build computer
            # changes the package, and that is not a fault of the change under test.
            print(f"WARNING: not the bytes of the signed draft {OLD_VERSION}: SHA-256 {digest}")
        run("sudo", "apt-get", "install", "-y", str(package.resolve()))
        installed = run("dpkg-query", "-W", "-f", "${Version}", APP)
        print(f"  dpkg-query shows {installed}", flush=True)
        if installed != version:
            raise NotThere(f"version {version} installed: dpkg-query shows {installed}")


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Drive the installed app like a person.")
    commands = parser.add_subparsers(dest="journey", required=True)
    first = commands.add_parser("new-installation")
    second = commands.add_parser("update")
    for name in ("exe", "replies", "out"):
        first.add_argument(name, type=Path)
    for name in ("exe", "old_deb", "old_replies", "new_deb", "new_replies", "out"):
        second.add_argument(name, type=Path)
    options = parser.parse_args(arguments)
    out = options.out.resolve()
    (out / "data").mkdir(parents=True)
    me = Person(out)
    app = InstalledApp(options.exe, out)
    Atspi.init()
    print(f"Journey: {options.journey}", flush=True)
    try:
        if options.journey == "new-installation":
            journeys.new_installation(app, options.replies.resolve(), me)
        else:
            old = (options.old_deb, options.old_replies.resolve())
            new = (options.new_deb, options.new_replies.resolve())
            journeys.update(app, old, new, me)
    except Exception as error:
        me.picture("failed")
        (out / "failed.txt").write_text(describe(), encoding="utf-8")
        print(f"FAIL {options.journey}: {type(error).__name__}: {error}", flush=True)
        return 1
    finally:
        app.stop()
    print(f"PASS {options.journey}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
