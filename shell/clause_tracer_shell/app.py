"""The start command of the shell: it builds the real parts and opens the window.

Input:   the command line: `--saved-replies FILE` and `--data-dir DIR`.
Output:  `main` returns the exit code: 0 when the window ran, 2 without pywebview.
Raises:  nothing of its own.
Effects: starts the engine, opens the window and stops the engine at the end.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from clause_tracer_shell.api import Api
from clause_tracer_shell.client import EngineClient
from clause_tracer_shell.lifecycle import Shell, engine_command
from clause_tracer_shell.window import BrowserOpener, PortDialogs, PywebviewWindow

PAGES_ROOT: Final = Path(__file__).resolve().parents[1] / "pages"


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="clause_tracer_shell",
        description="The Clause Tracer window.",
    )
    parser.add_argument("--saved-replies", type=Path, help="run on saved replies instead of AI")
    parser.add_argument("--data-dir", type=Path, help="keep the app's data in this folder")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Open the window and run the shell until it closes."""
    args = _parse(argv)
    try:
        import webview
    except ImportError:
        print("pywebview is not installed. Install it with: uv sync --group shell", file=sys.stderr)
        return 2
    command, env = engine_command(args.saved_replies, args.data_dir)
    client = EngineClient(command, env)
    dialogs = PortDialogs()
    api = Api(client, dialogs, BrowserOpener())
    port = PywebviewWindow(api, PAGES_ROOT)
    dialogs.use(port)
    shell = Shell(port, client, api, PAGES_ROOT)
    code = 0

    def run() -> None:
        nonlocal code
        code = shell.run()

    webview.start(run, http_server=False, private_mode=True, debug=False)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
