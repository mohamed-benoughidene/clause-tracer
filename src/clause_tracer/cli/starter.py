"""The starter playbook (S6-M5-T2; O-37).

The starter ships as a playbook file and is read by the same reader as an
imported one, with its "why this matters" notes allowed.
"""

from pathlib import Path

from clause_tracer.cli.playbook_file import read_playbook_file
from clause_tracer.core import Playbook, PlaybookId

STARTER_ID = PlaybookId("starter-freelancer-v1")
STARTER_FILE = Path(__file__).parent / "starters" / "freelancer-v1.ctplaybook"


def load_starter() -> Playbook:
    """Read the starter playbook from its file."""

    return read_playbook_file(
        STARTER_FILE.read_bytes(),
        playbook_id=STARTER_ID,
        starter=True,
        allow_why_notes=True,
    )
