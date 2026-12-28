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
from functools import partial
from pathlib import Path
from typing import Any, Final

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib  # noqa: E402

ROOT: Final = Path(__file__).resolve().parents[1]
SAMPLES: Final = ROOT / "src" / "clause_tracer" / "ingest" / "samples"
CONTRACT: Final = SAMPLES / "developer-agreement.txt"
OLD_VERSION: Final = "0.9.0"
NEW_VERSION: Final = "0.10.0"
# The signed draft 0.9.0 on GitHub (the plan of stage 12d, S12D-M4-T7, point 7).
OLD_DEB_SHA256: Final = "6c94009274a03cd1a0832b636fd2a23ce10f32e77b9cecb284e4fc9774132034"
# The labels of Spec 14.5, in the order of the review column.
EXPECTED_LABELS: Final = {
    "WALK-AWAY 3": ("1", "7a", "9"),
    "UNSURE 3": ("4", "5", "10"),
    "ACCEPTABLE 4": ("2", "3", "7b", "8"),
    "PREFERRED 1": ("6",),
}
# The clauses that these labels rest on.
CLAUSE_OF_1: Final = "Invoices will be paid within 60 days"
CLAUSE_OF_7A: Final = "is a work made for hire and belongs to the Agency"
NOTE: Final = "Ask Sarah for thirty days"
WAIT_SECONDS: Final = 60.0
STEP_SECONDS: Final = 0.25
PROGRAM_SECONDS: Final = 300.0
APP: Final = "clause-tracer"
WHEEL_UP: Final = "4"
WHEEL_DOWN: Final = "5"


class NotThere(AssertionError):
    """A control or a text that a person must see did not come."""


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

    def fill(self, field: str, words: str) -> None:
        """Click a field and type over what it holds."""
        self.click("entry", field)
        self.press("ctrl+a")
        self.write(words)
        self.wait_until(lambda: self.holds(field, words), f"{words!r} in the field {field!r}")

    def holds(self, field: str, words: str) -> bool | None:
        one = self.look("entry", field)
        return True if one is not None and text_of(one) == words else None

    def drag_across(self, control: Control, words: str) -> None:
        """Hold the mouse button and move from the first letter of the words to the last."""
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

    def close(self, me: Person) -> None:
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


# ---- the parts of a journey


def go_home_without_a_key(me: Person) -> None:
    """From the first page to Home. The saved replies need no key, and no key is typed here."""
    me.click("push button", "Check your own contract")
    me.click("link", "Skip for now")
    me.find("heading", "Reviews")


def pick_the_party(me: Person) -> None:
    me.click("radio button", "Karim Benali", whole=False)


def type_the_party(me: Person) -> None:
    """0.9.0 does not fill in the parties, so a person types both names."""
    me.fill("Name", "Karim Benali")
    # Past the address, to the name of the other side.
    me.press("Tab")
    me.press("Tab")
    me.write("Brightline Studio Ltd")
    me.read("Brightline Studio Ltd")


def load_the_contract(me: Person, choose_party: Callable[[Person], None]) -> None:
    me.click("link", "Start your first review")
    me.click("push button", "Choose a file")
    me.open_file(CONTRACT)
    me.read("developer-agreement.txt")
    choose_party(me)
    me.picture("party")
    me.click("push button", "Continue")
    me.ready("push button", "Looks right, continue")
    me.picture("contract-check")
    me.click("push button", "Looks right, continue")
    me.ready("push button", "Start the review")
    me.picture("privacy-page")


def check_the_labels(me: Person) -> None:
    """The review column holds the labels of Spec 14.5, each position under its own label."""
    for group in EXPECTED_LABELS:
        me.find("heading", group)
    shown: dict[str, list[str]] = {}
    group = ""
    for one in controls():
        if one.role == "heading":
            group = one.name if one.name in EXPECTED_LABELS else ""
        elif group and one.role == "link" and " Position " in one.name:
            shown.setdefault(group, []).append(one.name.split()[0])
    found = {name: tuple(positions) for name, positions in shown.items()}
    if found != EXPECTED_LABELS:
        raise NotThere(f"the labels of Spec 14.5: the screen shows {found}")
    me.picture("labels")


def open_label(me: Person, position: str) -> None:
    me.click("link", f"{position} Position {position} · ", whole=False)
    see_label(me, position)


def see_label(me: Person, position: str) -> None:
    me.find("landmark", f"Position {position} · ", whole=False)


def confirm_and_note_in_the_old_version(me: Person) -> None:
    """The same as `confirm_and_note`, with the words and the open note field of 0.9.0."""
    open_label(me, "1")
    me.fill("Note", NOTE)
    me.press("Tab")
    me.click("push button", "Looks right")
    me.picture("confirmed")
    me.click("push button", "All labels")
    me.read("1 of 11 positions checked")


def confirm_and_note(me: Person) -> None:
    """Type a note on position 1, then confirm its walk-away with the key 1."""
    open_label(me, "1")
    me.click("push button", "Add a note")
    me.fill("Note", NOTE)
    me.picture("note")
    # Leaving the field saves the note. The keys act only outside a field.
    me.press("Tab")
    me.press("1")
    # Deciding ticks the row and opens the next unchecked label (ux-copy 4.7).
    see_label(me, "7a")
    me.picture("confirmed")
    me.click("push button", "All labels")
    me.read("1 of 11 positions checked")


def see_home_at_once(me: Person) -> None:
    """The welcome is for the first launch only (Spec 3), so a later start shows Home."""
    me.find("heading", "Reviews")


def open_from_home(me: Person) -> None:
    me.find("push button", "More for developer-agreement.txt")
    me.picture("home")
    me.click("link", "Check")
    check_the_labels(me)


def check_kept(me: Person, *, checked: int, next_unchecked: str) -> None:
    """The confirmed labels and the note are still there."""
    me.read(f"{checked} of 11 positions checked")
    # What a screen reader says for a decided label (ux-copy 4.7, "Pin names").
    row = me.find("link", "1 Position 1 · ", whole=False)
    if not row.name.endswith(", checked"):
        raise NotThere(f"position 1 read as checked: its row is {row.name!r}")
    me.find("push button", "Label 1: Walk-away, checked")
    open_label(me, "1")
    me.wait_until(lambda: me.holds("Note", NOTE), f"the note {NOTE!r} on position 1")
    me.picture("note-kept")
    me.click("push button", "Next unchecked", whole=False)
    see_label(me, next_unchecked)


# ---- the two journeys


def clipboard() -> str:
    """What a person would paste now."""
    words = ["xclip", "-selection", "clipboard", "-o"]
    return subprocess.run(
        words, capture_output=True, text=True, check=False, timeout=WAIT_SECONDS
    ).stdout


def fill_clipboard(text: str) -> None:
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


def copy_the_message(me: Person) -> None:
    fill_clipboard("nothing copied yet")
    me.click("link", "Output")
    # The app fills in both names from the signature lines, before anything is typed.
    for field, name in (("To", "Sarah Jones, Brightline Studio Ltd"), ("From", "Karim Benali")):
        me.wait_until(partial(me.holds, field, name), f"{name!r} in the field {field!r}")
    me.click("push button", "Copy message")
    message = me.wait_until(
        lambda: text if (text := clipboard()).startswith("Hi Sarah,") else None,
        "the message on the clipboard, from 'Hi Sarah,'",
    )
    me.picture("message-copied")
    if not message.rstrip().endswith("Thanks,\nKarim"):
        raise NotThere(f"the name of the sender at the end of the message: {message[-60:]!r}")
    if "⟦" in message or "[TO]" in message or "[FROM]" in message:
        raise NotThere("a message with real names only: it holds a placeholder")


def save_the_report(me: Person, path: Path) -> None:
    me.click("page tab", "Report")
    me.click("toggle button", "Full contract")
    me.click("push button", "Save PDF")
    # The warning comes before the choice of a place (ux-copy 4.8).
    me.read("This PDF isn't encrypted, and auto-delete won't remove it.")
    me.picture("pdf-dialog")
    me.click("push button", "Save PDF")
    me.save_file(path)
    me.read("Saved")
    me.picture("pdf-saved")
    text = " ".join(run("pdftotext", "-layout", str(path), "-").split())
    wanted = (
        "Karim Benali",
        "Brightline Studio Ltd",
        "Walk-away 3 · Unsure 3 · Acceptable 4 · Preferred 1",
    )
    missing = [words for words in wanted if words not in text]
    if missing or "⟦" in text:
        raise NotThere(f"names and labels in the PDF: missing {missing}")


def new_installation(app: InstalledApp, replies: Path, me: Person) -> None:
    """Journey A: a new installation, from the first start to a restart."""
    app.start(replies)
    me.ready("push button", "Check your own contract")
    me.picture("first-start")
    go_home_without_a_key(me)
    load_the_contract(me, pick_the_party)
    words = "designs and builds websites"
    me.drag_across(me.read(words), words)
    me.wait_until(lambda: me.holds("Type words to find and replace", words), f"{words!r} selected")
    me.picture("words-selected")
    me.click("push button", "Start the review")
    check_the_labels(me)
    open_label(me, "1")
    me.sees(CLAUSE_OF_1)
    me.press("bracketright")
    see_label(me, "7a")
    me.sees(CLAUSE_OF_7A)
    me.press("bracketleft")
    see_label(me, "1")
    me.click("push button", "All labels")
    confirm_and_note(me)
    copy_the_message(me)
    save_the_report(me, app.out / "report.pdf")
    app.close(me)
    app.start(replies)
    see_home_at_once(me)
    open_from_home(me)
    check_kept(me, checked=1, next_unchecked="7a")
    app.close(me)


def install(package: Path, version: str) -> None:
    run("sudo", "apt-get", "install", "-y", str(package.resolve()))
    installed = run("dpkg-query", "-W", "-f", "${Version}", APP)
    print(f"  dpkg-query shows {installed}", flush=True)
    if installed != version:
        raise NotThere(f"version {version} installed: dpkg-query shows {installed}")


def update(app: InstalledApp, old: tuple[Path, Path], new: tuple[Path, Path], me: Person) -> None:
    """Journey B: a review made in 0.9.0 is still whole after the update."""
    old_package, old_replies = old
    new_package, new_replies = new
    digest = hashlib.sha256(old_package.read_bytes()).hexdigest()
    if digest != OLD_DEB_SHA256:
        # Proven equal on 28 Dec 2026. A new patch version of Python on the build computer changes
        # the package, and that is not a fault of the change under test.
        print(f"WARNING: not the bytes of the signed draft {OLD_VERSION}: SHA-256 {digest}")
    install(old_package, OLD_VERSION)
    app.start(old_replies)
    go_home_without_a_key(me)
    load_the_contract(me, type_the_party)
    me.click("push button", "Start the review")
    check_the_labels(me)
    confirm_and_note_in_the_old_version(me)
    app.close(me)
    install(new_package, NEW_VERSION)
    app.start(new_replies)
    see_home_at_once(me)
    open_from_home(me)
    check_kept(me, checked=1, next_unchecked="7a")
    me.press("1")
    see_label(me, "9")
    app.close(me)
    app.start(new_replies)
    see_home_at_once(me)
    open_from_home(me)
    check_kept(me, checked=2, next_unchecked="9")
    app.close(me)


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Drive the installed app like a person.")
    journeys = parser.add_subparsers(dest="journey", required=True)
    first = journeys.add_parser("new-installation")
    second = journeys.add_parser("update")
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
            new_installation(app, options.replies.resolve(), me)
        else:
            old = (options.old_deb, options.old_replies.resolve())
            new = (options.new_deb, options.new_replies.resolve())
            update(app, old, new, me)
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
