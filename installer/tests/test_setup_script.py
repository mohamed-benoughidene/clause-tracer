"""Tests for the text of the Windows installer script (S12C-M3-T1)."""

import re
from pathlib import Path

INSTALLER = Path(__file__).resolve().parents[1]
SCRIPT = (INSTALLER / "clause-tracer.iss").read_text(encoding="utf-8")
DECK = INSTALLER.parent / "docs" / "ux-copy.md"


def test_the_installer_looks_for_the_mutex_of_the_app() -> None:
    entry = (INSTALLER / "entry.py").read_text(encoding="utf-8")
    (name,) = re.findall(r'^MUTEX_NAME: Final = "(\w+)"$', entry, re.MULTILINE)

    assert f"AppMutex={name}\n" in SCRIPT


def test_the_installer_asks_for_no_admin_rights() -> None:
    assert "PrivilegesRequired=lowest\n" in SCRIPT


def test_the_words_are_those_of_the_deck() -> None:
    messages = SCRIPT.split("[CustomMessages]\n")[1].split("\n\n")[0].splitlines()
    deck = DECK.read_text(encoding="utf-8")

    words = [one.split("=", 1)[1].replace("%n%n", " ") for one in messages]
    assert len(words) == 9
    assert [one for one in words if f"| {one} |" not in deck] == []


def test_a_silent_uninstall_asks_nothing_and_keeping_is_the_default() -> None:
    step = SCRIPT.split("procedure CurUninstallStepChanged")[1]

    assert "or UninstallSilent then\n    Exit;" in step
    assert (
        "[CustomMessage('KeepData'), CustomMessage('DeleteData')], 0,\n    IDYES) <> IDNO" in step
    )
