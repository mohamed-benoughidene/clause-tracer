"""`delete-everything --yes` of the installed app (S12C-M7-T4). The Windows uninstaller runs it.

Input:   the command line.
Output:  exit code 0 when nothing is left, 1 when something is, 2 when it refuses to run.
Effects: deletes everything that the app keeps for this user, with no question.

The question is in the uninstaller. The command runs only in the installed app, so nobody
deletes their reviews from a development folder by mistake.
"""

import sys
from collections.abc import Sequence
from typing import Final

from clause_tracer.adapters.keyring import KeyringSecretStore
from clause_tracer.cli.erase import erase_everything
from clause_tracer.cli.settings_file import default_data_dir, settings_path

COMMAND: Final = ("delete-everything", "--yes")


def main(argv: Sequence[str]) -> int:
    """Delete everything of this user."""

    is_installed = bool(getattr(sys, "frozen", False))
    if not is_installed or tuple(argv) != COMMAND:
        return 2
    try:
        erase_everything(
            settings_path=settings_path(),
            default_dir=default_data_dir(),
            secrets=KeyringSecretStore(),
        )
    except Exception:
        # The uninstaller shows the words; a program with no console has nowhere to show them.
        return 1
    return 0
