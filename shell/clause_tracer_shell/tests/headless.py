"""A child that starts the real engine and its bridge, then sleeps: for the process tests.

Input:   a temporary folder.
Output:  exit code 0.
Effects: writes `engine.pid` and `ready` into the folder, then starts the engine.
"""

import sys
import time
from pathlib import Path

from clause_tracer_shell.api import Api
from clause_tracer_shell.client import EngineClient
from clause_tracer_shell.tests.real_engine import real_engine_command
from clause_tracer_shell.window import BrowserOpener, PortDialogs

SLEEP_SECONDS = 60


def main(folder: Path) -> int:
    command, env = real_engine_command(folder)
    client = EngineClient(command, env)
    client.start("t")
    _api = Api(client, PortDialogs(), BrowserOpener())
    process = client._process
    if process is not None:
        (folder / "engine.pid").write_bytes(str(process.pid).encode("utf-8"))
    (folder / "ready").write_bytes(b"ready")
    try:
        time.sleep(SLEEP_SECONDS)
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
