"""The engine in a child process, with the test environment (S12A-M6-T1).

Input:   a temporary folder, and a saved-replies file or "-".
Output:  the exit code of the session.
Effects: takes over the process streams and runs the real `serve`.
"""

import dataclasses
import sys
from pathlib import Path

from clause_tracer.cli.serve.command import serve
from clause_tracer.cli.settings_file import settings_path
from clause_tracer.cli.tests.env_for_tests import make_env


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0])
    saved = Path(args[1]) if len(args) > 1 and args[1] != "-" else None
    env = make_env(folder)
    # The settings file of the command line, so a CLI command reads the same one.
    env = dataclasses.replace(env, settings_path=settings_path())
    return serve(env, saved_replies=saved)


if __name__ == "__main__":
    raise SystemExit(main())
