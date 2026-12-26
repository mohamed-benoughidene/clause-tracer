"""Check that the packaged engine reaches OpenRouter, with a key that is refused (S12D-M1-T1).

Usage: python installer/check_service.py PROGRAM
Input:   the packaged program (the installed app, or the built folder's program).
Output:  one PASS or FAIL line; exit code 1 when the check fails.
Effects: starts the program's engine with a data folder of its own, in a temporary folder, and
         sends one invented key. No real key and no contract are used.
Pass:    OpenRouter answers the key with `key_rejected`. Any other answer is a failure, and
         `network_unavailable` means the packaged app cannot make a safe connection.
"""

import argparse
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO, Final

PROTOCOL_VERSION: Final = "1.0.0"
CHECK_VERSION: Final = "installer-check"
# A key of the test only: OpenRouter must refuse it, and nothing is saved.
INVENTED_KEY: Final = "sk-or-v1-invented-key-for-a-test"
TEST_PASSPHRASE: Final = "invented-passphrase-for-a-test"
REFUSED: Final = "key_rejected"
# The check answers a passphrase question itself, so no person waits on it. An engine that
# takes longer than this to answer `hello` has failed. The shell waits 600 s (client.py).
HELLO_SECONDS: Final = 120.0
SERVE_WORDS: Final = ("serve", "--stdio", "--separate-keys")
NAME: Final = "the packaged app reaches OpenRouter"


def _settings_path(config: Path) -> Path:
    if sys.platform == "win32":
        return config / "Clause Tracer" / "settings.json"
    return config / "clause-tracer" / "settings.json"


def _process_env(folder: Path) -> dict[str, str]:
    # The same folders the shell gives its engine (shell/clause_tracer_shell/lifecycle.py).
    env = os.environ.copy()
    env.update(
        {
            "XDG_CONFIG_HOME": str(folder / "config"),
            "XDG_DATA_HOME": str(folder),
            "APPDATA": str(folder / "config"),
            "LOCALAPPDATA": str(folder),
        }
    )
    return env


def _write_settings(folder: Path) -> None:
    path = _settings_path(folder / "config")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"data_dir": str(folder / "data")}), encoding="utf-8")


def _read_lines(stream: IO[bytes], lines: "queue.Queue[str | None]") -> None:
    for raw in iter(stream.readline, b""):
        lines.put(raw.decode("utf-8", errors="replace"))
    lines.put(None)


def _send(
    process: subprocess.Popen[bytes], request_id: str, method: str, params: dict[str, object]
) -> None:
    message = {
        "protocol_version": PROTOCOL_VERSION,
        "type": "request",
        "id": request_id,
        "method": method,
        "params": params,
    }
    assert process.stdin is not None
    process.stdin.write((json.dumps(message, sort_keys=True) + "\n").encode("utf-8"))
    process.stdin.flush()


def _answer(process: subprocess.Popen[bytes], ask: Mapping[str, object], kind: str) -> bool:
    """Answer one ask of the engine; false when this check has no answer for it."""
    answers: dict[str, dict[str, object]] = {
        "passphrase": {"passphrase": TEST_PASSPHRASE},
        "new_passphrase": {"first": TEST_PASSPHRASE, "second": TEST_PASSPHRASE},
        # Nothing destructive is confirmed.
        "yes_no": {"yes": False},
    }
    if kind not in answers:
        return False
    message = {
        "protocol_version": PROTOCOL_VERSION,
        "type": "answer",
        "id": ask.get("id"),
        "result": answers[kind],
    }
    assert process.stdin is not None
    process.stdin.write((json.dumps(message, sort_keys=True) + "\n").encode("utf-8"))
    process.stdin.flush()
    return True


def _judge(
    process: subprocess.Popen[bytes], lines: "queue.Queue[str | None]", timeout: float
) -> list[str]:
    """Talk to the engine until `set_key` answers; give the problems (none when it refused)."""
    _send(process, "c1", "hello", {"app_version": CHECK_VERSION})
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        try:
            line = lines.get(timeout=max(remaining, 0.0))
        except queue.Empty:
            return [f"the engine did not answer in {timeout} s"]
        if line is None:
            return ["the engine stopped before it answered"]
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            return ["the engine sent a line that is not JSON"]
        kind = message.get("type")
        if kind == "event":
            continue
        if kind == "ask":
            asked = str(message.get("ask"))
            if not _answer(process, message, asked):
                return [f"the engine asked something this check cannot answer: {asked}"]
            continue
        if kind == "response" and message.get("id") == "c1":
            _send(process, "c2", "set_key", {"key": INVENTED_KEY})
            continue
        if kind == "error" and message.get("id") == "c1":
            return [f"hello answered {message['error']['code']}"]
        if kind == "error" and message.get("id") == "c2":
            code = message["error"]["code"]
            return [] if code == REFUSED else [f"set_key answered {code}, not {REFUSED}"]
        if kind == "response" and message.get("id") == "c2":
            return ["set_key answered a saved key, not key_rejected"]
        return [f"the engine sent a line this check did not expect: {kind}"]


def check_key_refused(
    program: Sequence[str], folder: Path, timeout: float = HELLO_SECONDS
) -> list[str]:
    """Start the engine with a data folder of its own, send the invented key; give the problems."""
    _write_settings(folder)
    command = [*program, *SERVE_WORDS]
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=_process_env(folder),
    )
    lines: queue.Queue[str | None] = queue.Queue()
    assert process.stdout is not None
    threading.Thread(target=_read_lines, args=(process.stdout, lines), daemon=True).start()
    try:
        return _judge(process, lines, timeout)
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        if process.stdin is not None:
            process.stdin.close()


def main(argv: Sequence[str] | None = None) -> int:
    """Run the check on one packaged program and print its result."""
    parser = argparse.ArgumentParser(
        description="Check that the packaged engine reaches OpenRouter."
    )
    parser.add_argument("program", type=Path)
    args = parser.parse_args(argv)
    program = str(args.program.resolve())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        problems = check_key_refused([program], Path(name))
    detail = f": {'; '.join(problems)}" if problems else ""
    print(f"{'FAIL' if problems else 'PASS'} {NAME}{detail}", flush=True)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
