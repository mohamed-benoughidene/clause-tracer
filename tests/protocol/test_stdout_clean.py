"""Standard output holds protocol lines only (S12A-M2-T9)."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from clause_tracer.cli.exit_codes import ExitCode

COMMAND = [sys.executable, "-m", "clause_tracer.cli", "serve", "--stdio", "--separate-keys"]


def _env(tmp_path: Path, **extra: str) -> dict[str, str]:
    name = "Clause Tracer" if sys.platform == "win32" else "clause-tracer"
    config = tmp_path / "config" / name
    config.mkdir(parents=True)
    (config / "settings.json").write_text(
        json.dumps({"default_model": "m1", "data_dir": str(tmp_path / "data")}),
        encoding="utf-8",
    )
    env = os.environ.copy()
    env.update(
        {
            "XDG_CONFIG_HOME": str(tmp_path / "config"),
            "XDG_DATA_HOME": str(tmp_path),
            "APPDATA": str(tmp_path / "config"),
            "LOCALAPPDATA": str(tmp_path),
            # No password store on Linux, so a test writes nothing into the one of the person.
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path={tmp_path}/no-bus",
        }
    )
    env.update(extra)
    return env


def _start(tmp_path: Path, **extra: str) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        COMMAND,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_env(tmp_path, **extra),
    )


def _hello(version: str = "1.0.0") -> bytes:
    return (
        json.dumps(
            {
                "protocol_version": version,
                "type": "request",
                "id": "r1",
                "method": "hello",
                "params": {"app_version": "test"},
            },
            separators=(",", ":"),
        ).encode("utf-8")
        + b"\n"
    )


def test_no_byte_on_stdout_before_a_request(tmp_path: Path) -> None:
    process = _start(tmp_path)
    time.sleep(1)
    out, _ = process.communicate(timeout=20)
    assert out == b""
    assert process.returncode == 0


def test_every_stdout_line_is_a_protocol_line(tmp_path: Path) -> None:
    process = _start(tmp_path)
    out, _ = process.communicate(input=_hello(), timeout=20)
    lines = out.splitlines()
    assert lines
    for line in lines:
        assert "protocol_version" in json.loads(line)


def test_a_print_in_the_engine_does_not_reach_stdout(tmp_path: Path) -> None:
    process = _start(tmp_path, CLAUSE_TRACER_TEST_STRAY_PRINT="1")
    out, err = process.communicate(input=_hello(), timeout=20)
    assert b"stray" not in out
    assert err == b""
    log = tmp_path / "data" / "logs" / "clause-tracer.log"
    assert "stray hook ran" in log.read_text(encoding="utf-8")


def test_the_engine_exits_at_end_of_input_with_no_request(tmp_path: Path) -> None:
    process = _start(tmp_path)
    process.communicate(timeout=20)
    assert process.returncode == ExitCode.OK


def test_the_other_first_number_exits_with_usage(tmp_path: Path) -> None:
    process = _start(tmp_path)
    process.communicate(input=_hello("2.0.0"), timeout=20)
    assert process.returncode == ExitCode.USAGE
