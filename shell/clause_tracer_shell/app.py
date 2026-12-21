"""The start command of the shell: it builds the real parts and opens the window.

Input:   the command line: `--saved-replies FILE` and `--data-dir DIR`.
Output:  `main` returns the exit code: 0 when the window ran, 2 without pywebview.
Raises:  nothing of its own.
Effects: starts the engine, opens the window and stops the engine at the end.
"""

import argparse
import faulthandler
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Final

from clause_tracer_shell import selftest
from clause_tracer_shell.api import Api
from clause_tracer_shell.client import EngineClient
from clause_tracer_shell.lifecycle import Shell, engine_command
from clause_tracer_shell.window import BrowserOpener, PortDialogs, PywebviewWindow

PAGES_ROOT: Final = Path(__file__).resolve().parents[1] / "pages"
SELFTEST_WAIT_SECONDS: Final = 90.0
RUN_END_WAIT_SECONDS: Final = 30.0
REPORT_AFTER_SECONDS: Final = 15.0


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="clause_tracer_shell",
        description="The Clause Tracer window.",
    )
    parser.add_argument("--saved-replies", type=Path, help="run on saved replies instead of AI")
    parser.add_argument("--data-dir", type=Path, help="keep the app's data in this folder")
    return parser.parse_args(argv)


def _constant(value: str) -> Callable[[], str]:
    return lambda: value


def _selftest_when_ready(api: Api, port: PywebviewWindow) -> None:
    """Run the self test once the boot page is the page in the window (a test hook)."""
    # The engine may ask for a passphrase before it answers hello; nobody types in this test.
    stop = threading.Event()
    threading.Thread(target=selftest.answer_asks, args=(api, stop), daemon=True).start()
    try:
        deadline = time.monotonic() + SELFTEST_WAIT_SECONDS
        while time.monotonic() < deadline:
            try:
                url = port.current_url()
            except Exception as error:
                selftest.write_failure(f"the window gave no address: {error}", port.destroy)
                return
            if url.endswith("boot.html"):
                selftest.run(api, url=_constant(url), close=port.destroy)
                return
            time.sleep(0.1)
    finally:
        stop.set()


def _report_state_later(port: PywebviewWindow) -> None:
    """In the self test, print the event state and every thread's stack after a while."""
    time.sleep(REPORT_AFTER_SECONDS)
    print(
        f"window events after {REPORT_AFTER_SECONDS:.0f} s: {port.event_state()}", file=sys.stderr
    )
    faulthandler.dump_traceback(file=sys.stderr, all_threads=True)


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
    finished = threading.Event()

    def run() -> None:
        nonlocal code
        try:
            if selftest.enabled(args.saved_replies):
                threading.Thread(target=_report_state_later, args=(port,), daemon=True).start()
                threading.Thread(target=_selftest_when_ready, args=(api, port), daemon=True).start()
            code = shell.run()
        finally:
            finished.set()

    webview.start(run, http_server=False, private_mode=True, debug=False)
    # webview.start returns when the window ends; run() may still be closing the engine.
    finished.wait(RUN_END_WAIT_SECONDS)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
