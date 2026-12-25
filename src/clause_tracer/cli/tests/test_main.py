"""`main`, the composition root and the test environment (S6-M5-T12)."""

import dataclasses
import io
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer import __version__
from clause_tracer.cli.__main__ import main
from clause_tracer.cli._wiring import build_cli_env
from clause_tracer.cli.child_runner import read_file_in_child
from clause_tracer.cli.commands import review
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import Document, UnreadableFileError

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"

_CLOSED_PIPE_SCRIPT = """
import dataclasses, sys
from pathlib import Path

from clause_tracer.cli.__main__ import main
from clause_tracer.cli.tests.env_for_tests import make_env

sys.stdin.readline()
env = make_env(Path(sys.argv[1]))
env = dataclasses.replace(env, stdout=sys.stdout, stderr=sys.stderr)
raise SystemExit(main(["list"], env=env))
"""


class _ClosedOutput(io.StringIO):
    def write(self, text: str) -> int:
        raise BrokenPipeError


def _stderr(env: CliEnv) -> str:
    return cast(io.StringIO, env.stderr).getvalue()


def _latest_id(env: CliEnv) -> str:
    with open_engine(env) as engine:
        return str(engine.store.list_reviews()[-1])


def _reader_that(error: BaseException) -> Callable[..., Document]:
    def reader(data: bytes, *, name: str) -> Document:
        raise error

    return reader


def test_refusal_prints_its_words_and_code(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    assert main(["send", "--review", _latest_id(env)], env=env) == 2
    assert _stderr(env).endswith("Code: not_confirmed\n")


def test_unknown_review_exits_2(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    assert main(["privacy", "--review", "nope"], env=env) == 2
    assert "No review has the id nope" in _stderr(env)


def test_ctrl_c_outside_a_run(tmp_path: Path) -> None:
    env = make_env(tmp_path, reader=_reader_that(KeyboardInterrupt()))
    assert main(["review", "--input", str(SAMPLE_CONTRACT)], env=env) == 6
    assert "Code: stopped_by_user" in _stderr(env)


def test_cancelled_draft_words(tmp_path: Path) -> None:
    from clause_tracer.cli._wiring import CancelFlag

    flag = CancelFlag()

    def reader(data: bytes, *, name: str) -> Document:
        flag.set()
        return read_file_in_child(data, name=name)

    env = make_env(tmp_path, reader=reader, cancel_flag=flag)
    assert main(["review", "--input", str(SAMPLE_CONTRACT)], env=env) == 6
    text = _stderr(env)
    assert "stopped before its privacy check" in text
    assert "clause-tracer privacy --review" in text


def test_internal_error_prints_no_traceback(tmp_path: Path) -> None:
    env = make_env(tmp_path, reader=_reader_that(RuntimeError("Heron9Canary")))
    assert main(["review", "--input", str(SAMPLE_CONTRACT)], env=env) == 1
    text = _stderr(env)
    assert "Code: internal" in text
    assert f"Clause Tracer {__version__}" in text
    assert "Traceback" not in text
    assert "Heron9Canary" not in text


def test_config_error_names_the_setting(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.settings_path.write_text('{"auto_delete_days": 14}', encoding="utf-8")
    assert main(["list"], env=env) == 5
    assert "auto_delete_days" in _stderr(env)


def test_real_env_is_built() -> None:
    env = build_cli_env()
    assert env.reader is read_file_in_child
    assert env.catch_ctrl_c


def test_error_in_a_command_with_no_review_option(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.settings_path.write_text("not json", encoding="utf-8")
    assert main(["list"], env=env) == 5
    text = _stderr(env)
    assert f"Clause Tracer {__version__}" in text
    assert text.strip().endswith("Code: config:unreadable")
    assert "Traceback" not in text


def test_slow_page_names_the_page(tmp_path: Path) -> None:
    error = UnreadableFileError({"reason": "page_too_slow", "page": 5})
    env = make_env(tmp_path, reader=_reader_that(error))
    assert main(["review", "--input", str(SAMPLE_CONTRACT)], env=env) == 3
    assert "Reading page 5" in _stderr(env)


def test_unfinished_store_names_the_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from clause_tracer.core import StorageCorruptError

    def failing(*args: object, **kwargs: object) -> object:
        raise StorageCorruptError({"part": "database", "reason": "unfinished", "folder": "X"})

    monkeypatch.setattr("clause_tracer.cli.engine.open_or_create_store", failing)
    env = make_env(tmp_path)
    assert main(["list"], env=env) == 5
    assert "key-source.json in X" in _stderr(env)


def test_closed_output_is_quiet(tmp_path: Path) -> None:
    env = dataclasses.replace(make_env(tmp_path), stdout=_ClosedOutput())
    assert main(["list"], env=env) == 5
    assert _stderr(env) == ""
    for path in (tmp_path / "data" / "logs").iterdir():
        assert "error code=" not in path.read_text(encoding="utf-8", errors="replace")


def test_closed_pipe_is_quiet_for_real(tmp_path: Path) -> None:
    process = subprocess.Popen(
        [sys.executable, "-c", _CLOSED_PIPE_SCRIPT, str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdin is not None
    assert process.stdout is not None
    assert process.stderr is not None
    process.stdout.close()
    process.stdin.write(b"go\n")
    process.stdin.close()
    stderr = process.stderr.read()
    process.stderr.close()
    assert process.wait(timeout=60) == 5
    assert stderr == b""


def test_odd_letters_never_crash_the_output(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    env = build_cli_env()
    env.stdout.write("ż")
    env.stdout.flush()


def test_serve_needs_stdio() -> None:
    with pytest.raises(SystemExit) as raised:
        main(["serve"])
    assert raised.value.code == 2


# Milestone 5, task 7: --read-child.


def test_read_child_flag_runs_the_child_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def fake(argv: list[str]) -> int:
        seen.append(argv)
        return 7

    monkeypatch.setattr("clause_tracer.cli._child.main", fake)
    assert main(["--read-child", "--memory-bytes", "5", "--name=x"]) == 7
    assert seen == [["--memory-bytes", "5", "--name=x"]]


def test_the_flag_is_checked_before_the_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def fake(argv: list[str]) -> int:
        seen.append(argv)
        return 0

    monkeypatch.setattr("clause_tracer.cli._child.main", fake)
    assert main(["--read-child", "--not-an-option"]) == 0
    assert seen == [["--not-an-option"]]


def test_reading_a_text_file_through_main_read_child() -> None:
    from clause_tracer.cli.child_limits import CHILD_MEMORY_BYTES
    from clause_tracer.cli.child_reply import ChildDone, decode_child_reply

    data = b"A short contract.\n"
    process = subprocess.run(
        [
            sys.executable,
            "-m",
            "clause_tracer.cli",
            "--read-child",
            "--memory-bytes",
            str(CHILD_MEMORY_BYTES),
            "--name=a.txt",
        ],
        input=data,
        capture_output=True,
        timeout=60,
    )
    assert process.returncode == 0
    reply = decode_child_reply(process.stdout)
    assert isinstance(reply, ChildDone)
    assert reply.document.text == data.decode("utf-8")
