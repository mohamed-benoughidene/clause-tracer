"""The journeys of a person in the installed app, shared by the Linux and the Windows driver.

Usage:   not run alone. `drive_app.py` (Linux) and `drive_windows.py` (Windows) import it.
Input:   a Person (the eyes, the mouse and the keyboard of one system) and an App (the installed
         program), both given by the driver. Each journey also gets the saved replies.
Output:  nothing. A journey raises NotThere when a control or a text does not come, or is not the
         one that the spec, ux-copy or the prototype gives.
Effects: none of its own. The driver does the work through Person and App.

The roles are the words of the Linux driver ("push button", "link", "heading", "entry",
"radio button", "page tab", "toggle button", "check box", "landmark"). Each driver maps them to
its own controls. What differs by system (the clipboard, the PDF text, the file windows, the
install) is a method of Person or App, never a test in a journey.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Final, Protocol

ROOT: Final = Path(__file__).resolve().parents[1]
SAMPLES: Final = ROOT / "src" / "clause_tracer" / "ingest" / "samples"
CONTRACT: Final = SAMPLES / "developer-agreement.txt"
OLD_VERSION: Final = "0.9.0"
NEW_VERSION: Final = "0.10.0"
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
WORDS: Final = "whose registered office is at"
MESSAGE_TO: Final = "Sarah Jones, Brightline Studio Ltd"
MESSAGE_FROM: Final = "Karim Benali"
PDF_WORDS: Final = (
    "Karim Benali",
    "Brightline Studio Ltd",
    "Walk-away 3 · Unsure 3 · Acceptable 4 · Preferred 1",
)
PDF_WARNING: Final = "This PDF isn't encrypted, and auto-delete won't remove it."


class NotThere(AssertionError):
    """A control or a text that a person must see did not come, or is not right."""


class Shown(Protocol):
    """A control that the driver found: its words are its name."""

    @property
    def name(self) -> str: ...


@dataclass(frozen=True, slots=True)
class Item:
    """One control in the order of the screen, with its role in the words of this module."""

    role: str
    name: str


class Person(Protocol):
    """What a driver gives a journey: looking, pointing, typing and the files of the system."""

    def picture(self, name: str) -> None: ...

    def wait_until[T](self, look: Callable[[], T | None], wanted: str) -> T: ...

    def items(self) -> list[Item]: ...

    def find(self, role: str, words: str, *, whole: bool = True) -> Shown: ...

    def read(self, words: str) -> Shown: ...

    def sees(self, words: str) -> None: ...

    def ready(self, role: str, words: str, *, whole: bool = True) -> Shown: ...

    def click(self, role: str, words: str, *, whole: bool = True) -> None: ...

    def press(self, key: str) -> None: ...

    def write(self, words: str) -> None: ...

    def holds(self, field: str, words: str) -> bool | None: ...

    def entries(self, field: str) -> list[str]: ...

    def drag_across(self, words: str) -> None: ...

    def open_file(self, path: Path) -> None: ...

    def save_file(self, path: Path) -> None: ...

    def set_clipboard(self, text: str) -> None: ...

    def clipboard(self) -> str: ...

    def pdf_text(self, path: Path) -> str: ...


class App(Protocol):
    """The installed program: its start, its end and its installation."""

    out: Path

    def start(self, replies: Path) -> None: ...

    def close(self, me: Person) -> None: ...

    def stop(self) -> None: ...

    def install(self, package: Path, version: str) -> None: ...


def fill(me: Person, field: str, words: str) -> None:
    """Click a field and type over what it holds."""
    me.click("entry", field)
    me.press("ctrl+a")
    me.write(words)
    me.wait_until(lambda: me.holds(field, words), f"{words!r} in the field {field!r}")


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
    fill(me, "Name", "Karim Benali")
    # Past the address, to the name of the other side.
    me.press("Tab")
    me.press("Tab")
    me.write("Brightline Studio Ltd")
    me.read("Brightline Studio Ltd")


def open_the_contract(
    me: Person, path: Path, choose_party: Callable[[Person], None], *, text: str
) -> None:
    """From Home to the party page: the file is open, and the party is chosen."""
    me.click("link", "Start your first review")
    me.click("push button", "Choose a file")
    me.open_file(path)
    me.read(text)
    choose_party(me)
    me.picture("party")


def continue_to_privacy(me: Person) -> None:
    """From the party page to the privacy page, through the contract check."""
    me.click("push button", "Continue")
    me.ready("push button", "Looks right, continue")
    me.picture("contract-check")
    me.click("push button", "Looks right, continue")
    me.ready("push button", "Start the review")
    me.picture("privacy-page")


def select_words(me: Person) -> None:
    """Select the words of the contract with the mouse, and check the find field holds them."""
    me.read(WORDS)
    me.drag_across(WORDS)
    me.wait_until(lambda: me.holds("Type words to find and replace", WORDS), "the words selected")
    me.picture("words-selected")


def check_the_labels(me: Person) -> None:
    """The review column holds the labels of Spec 14.5, each position under its own label."""
    for group in EXPECTED_LABELS:
        me.find("heading", group)
    shown: dict[str, list[str]] = {}
    group = ""
    for one in me.items():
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
    fill(me, "Note", NOTE)
    me.press("Tab")
    me.click("push button", "Looks right")
    me.picture("confirmed")
    me.click("push button", "All labels")
    me.read("1 of 11 positions checked")


def confirm_and_note(me: Person) -> None:
    """Type a note on position 1, then confirm its walk-away with the key 1."""
    open_label(me, "1")
    me.click("push button", "Add a note")
    fill(me, "Note", NOTE)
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


def copy_the_message(me: Person) -> None:
    me.set_clipboard("nothing copied yet")
    me.click("link", "Output")
    # The app fills in both names from the signature lines, before anything is typed.
    for field, name in (("To", MESSAGE_TO), ("From", MESSAGE_FROM)):
        me.wait_until(partial(me.holds, field, name), f"{name!r} in the field {field!r}")
    me.click("push button", "Copy message")
    message = me.wait_until(
        lambda: text if (text := me.clipboard()).startswith("Hi Sarah,") else None,
        "the message on the clipboard, from 'Hi Sarah,'",
    )
    me.picture("message-copied")
    # Windows puts "\r\n" on the clipboard; the text is the same message.
    message = message.replace("\r\n", "\n")
    if not message.rstrip().endswith("Thanks,\nKarim"):
        raise NotThere(f"the name of the sender at the end of the message: {message[-60:]!r}")
    if "⟦" in message or "[TO]" in message or "[FROM]" in message:
        raise NotThere("a message with real names only: it holds a placeholder")


def save_the_report(me: Person, path: Path) -> None:
    me.click("page tab", "Report")
    me.click("toggle button", "Full contract")
    me.click("push button", "Save PDF")
    # The warning comes before the choice of a place (ux-copy 4.8).
    me.read(PDF_WARNING)
    me.picture("pdf-dialog")
    me.click("push button", "Save PDF")
    me.save_file(path)
    me.read("Saved")
    me.picture("pdf-saved")
    text = " ".join(me.pdf_text(path).split())
    missing = [words for words in PDF_WORDS if words not in text]
    if missing or "⟦" in text:
        raise NotThere(f"names and labels in the PDF: missing {missing}")


# ---- the journey of a new installation


def new_installation(app: App, replies: Path, me: Person) -> None:
    """Journey A: a new installation, from the first start to a restart."""
    app.start(replies)
    me.ready("push button", "Check your own contract")
    me.picture("first-start")
    go_home_without_a_key(me)
    open_the_contract(me, CONTRACT, pick_the_party, text="developer-agreement.txt")
    continue_to_privacy(me)
    select_words(me)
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


# ---- the journey of an update on Linux (its 0.9.0 is correct on Linux)


def update(app: App, old: tuple[Path, Path], new: tuple[Path, Path], me: Person) -> None:
    """Journey B on Linux: a review made in 0.9.0 is still whole after the update.

    `old` and `new` are the package and the saved replies of each version.
    """
    old_package, old_replies = old
    new_package, new_replies = new
    app.install(old_package, OLD_VERSION)
    app.start(old_replies)
    go_home_without_a_key(me)
    open_the_contract(me, CONTRACT, type_the_party, text="developer-agreement.txt")
    continue_to_privacy(me)
    me.click("push button", "Start the review")
    check_the_labels(me)
    confirm_and_note_in_the_old_version(me)
    app.close(me)
    app.install(new_package, NEW_VERSION)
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
