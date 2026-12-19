"""Write the saved replies of the sample review to one file (S12A-M3-T6).

Usage: python scripts/make_saved_replies.py <path>
"""

import sys
from collections.abc import Sequence
from pathlib import Path

from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.saved_replies import save_saved_replies


def main(argv: Sequence[str] | None = None) -> int:
    """Write the file at the path given on the command line."""

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: make_saved_replies.py <path>", file=sys.stderr)
        return 2
    save_saved_replies(sample_recordings(), Path(args[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
