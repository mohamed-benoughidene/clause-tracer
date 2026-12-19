"""The session loop, hello, and serve --stdio (S12A-M2-T7)."""

import json
import os
import queue
import threading
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO, cast

from keyring.backends.fail import Keyring as FailKeyring

from clause_tracer.adapters.keyring import KeyringSecretStore
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.events import CallFinished
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.keys import open_or_create_store
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.events_out import has_money_key
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.serve.wire import PROTOCOL_VERSION, encode_line
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import ReviewId, ReviewNotFoundError

PASSPHRASE = "sample passphrase"


Handler = object


class Harness:
    """One session on two pipes, with a writer the test reads."""

    def __init__(
        self,
        tmp_path: Path,
        *,
        methods: Mapping[str, object] | None = None,
        env: CliEnv | None = None,
    ) -> None:
        self.env = env or make_env(tmp_path)
        in_r, self.in_w = os.pipe()
        out_r, out_w = os.pipe()
        self._writer = os.fdopen(out_w, "wb")
        self.channel = Channel(self._writer)
        self.session = Session(
            env=self.env,
            channel=self.channel,
            methods=methods or {},  # type: ignore[arg-type]
        )
        self._reader: BinaryIO = os.fdopen(in_r, "rb")
        self._out: BinaryIO = os.fdopen(out_r, "rb", buffering=0)
        self._lines: queue.Queue[bytes] = queue.Queue()
        self._pump_thread = threading.Thread(target=self._pump, daemon=True)
        self._pump_thread.start()
        self.exit: list[int] = []
        self._thread = threading.Thread(
            target=lambda: self.exit.append(self.session.run(self._reader)), daemon=True
        )
        self._thread.start()

    def _pump(self) -> None:
        # select does not work on pipes on Windows, so a thread reads the lines.
        while True:
            try:
                line = self._out.readline()
            except (OSError, ValueError):
                line = b""
            self._lines.put(line)
            if not line:
                return

    def send(self, message: Mapping[str, object]) -> None:
        os.write(self.in_w, encode_line(message))

    def send_raw(self, line: bytes) -> None:
        os.write(self.in_w, line)

    def read(self) -> dict[str, object]:
        try:
            line = self._lines.get(timeout=5)
        except queue.Empty:
            raise AssertionError("the session wrote no line") from None
        assert line, "the session closed its output"
        parsed = cast(dict[str, object], json.loads(line))
        assert not has_money_key(parsed)
        return parsed

    def close_input(self) -> None:
        os.close(self.in_w)
        self.in_w = -1

    def finish(self) -> int:
        if self.in_w != -1:
            self.close_input()
        self._thread.join(timeout=10)
        assert not self._thread.is_alive()
        self._reader.close()
        self._writer.close()
        self._pump_thread.join(timeout=5)
        self._out.close()
        return self.exit[0]


def _request(
    request_id: str, method: str, params: Mapping[str, object] | None = None
) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "request",
        "id": request_id,
        "method": method,
        "params": dict(params or {}),
    }


def _hello(request_id: str = "r1") -> dict[str, object]:
    return _request(request_id, "hello", {"app_version": "x"})


def _answer(ask_id: str, result: Mapping[str, object]) -> dict[str, object]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "type": "answer",
        "id": ask_id,
        "result": dict(result),
    }


def test_hello_answers_with_the_versions(tmp_path: Path) -> None:
    from clause_tracer import __version__

    backend = make_env(tmp_path).password_backend
    first = Harness(tmp_path, env=make_env(tmp_path, backend=backend))
    first.send(_hello())
    response = first.read()
    assert response["result"] == {
        "protocol_version": PROTOCOL_VERSION,
        "app_version": __version__,
        "store": "created",
    }
    assert first.finish() == ExitCode.OK

    second = Harness(tmp_path, env=make_env(tmp_path, backend=backend))
    second.send(_hello())
    again = second.read()
    assert again["result"]["store"] == "ready"  # type: ignore[index]
    assert second.finish() == ExitCode.OK


def test_first_request_must_be_hello(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.send(_request("r1", "list_reviews"))
    error = harness.read()
    assert error["error"] == {"code": -32600, "context": {"reason": "hello_first"}}
    assert harness.finish() == ExitCode.USAGE


def test_other_first_number_stops_the_session(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.send({**_hello(), "protocol_version": "2.0.0"})
    error = harness.read()
    assert error["error"] == {
        "code": -32001,
        "context": {"engine": PROTOCOL_VERSION, "window": "2.0.0"},
    }
    assert harness.finish() == ExitCode.USAGE
    assert not (tmp_path / "data" / "reviews.db").exists()


def test_unknown_method(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.send(_hello())
    harness.read()
    harness.send(_request("r2", "nope"))
    error = harness.read()
    assert error["error"] == {"code": -32601, "context": {"method": "nope"}}
    harness.finish()


def test_bad_line_does_not_stop_the_session(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.send_raw(b"not json\n")
    harness.send(_hello())
    error = harness.read()
    assert error["error"] == {"code": -32700, "context": {}}
    response = harness.read()
    assert response["id"] == "r1"
    harness.finish()


def test_params_not_an_object(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    harness.send(_hello())
    harness.read()
    harness.send({**_request("r2", "hello"), "params": []})
    error = harness.read()
    assert error["error"] == {"code": -32602, "context": {}}
    harness.finish()


def test_end_of_file_ends_with_ok(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    assert harness.finish() == ExitCode.OK


def test_handler_error_becomes_an_error_line(tmp_path: Path) -> None:
    def boom(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
        raise ReviewNotFoundError({"review_id": "x"})

    harness = Harness(tmp_path, methods={"boom": boom})
    harness.send(_hello())
    harness.read()
    harness.send(_request("r2", "boom"))
    error = harness.read()
    assert error["error"] == {"code": "review_not_found", "context": {"review_id": "x"}}
    harness.finish()


def test_handler_crash_is_internal_and_logged(tmp_path: Path) -> None:
    def crash(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
        raise KeyError("secret")

    harness = Harness(tmp_path, methods={"crash": crash})
    harness.send(_hello())
    harness.read()
    harness.send(_request("r2", "crash"))
    error = harness.read()
    assert error["error"] == {"code": "internal", "context": {}}
    assert "secret" not in json.dumps(error)
    harness.finish()
    log = (tmp_path / "data" / "logs" / "clause-tracer.log").read_text(encoding="utf-8")
    assert "KeyError" in log


def test_response_over_the_limit_is_an_error_and_the_session_goes_on(tmp_path: Path) -> None:
    def big(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
        return {"text": "x" * 1_100_000}

    harness = Harness(tmp_path, methods={"big": big})
    harness.send(_hello())
    harness.read()
    harness.send(_request("r2", "big"))
    error = harness.read()
    assert error["id"] == "r2"
    assert error["error"] == {"code": "response_too_large", "context": {}}
    harness.send(_hello("r3"))
    assert harness.read()["id"] == "r3"
    harness.finish()


def test_bad_settings_file_answers_hello_with_an_error(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.settings_path.parent.mkdir(parents=True, exist_ok=True)
    env.settings_path.write_text("{not json", encoding="utf-8")
    harness = Harness(tmp_path, env=env)
    harness.send(_hello())
    error = harness.read()
    assert error["id"] == "r1"
    assert error["type"] == "error"
    harness.finish()


def test_open_failure_answers_hello_with_the_error_and_exits_with_its_code(
    tmp_path: Path,
) -> None:
    env = make_env(tmp_path)
    with open_engine(env):
        harness = Harness(tmp_path, env=env)
        harness.send(_hello())
        error = harness.read()
        assert error["error"]["code"] == "engine_busy"  # type: ignore[index]
        assert harness.finish() == ExitCode.LOCAL


def test_requests_are_answered_in_order(tmp_path: Path) -> None:
    def echo(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
        return dict(params)

    harness = Harness(tmp_path, methods={"echo": echo})
    harness.send(_hello())
    harness.read()
    for number in range(3):
        harness.send(_request(f"r{number}", "echo", {"n": number}))
    assert [harness.read()["id"] for _ in range(3)] == ["r0", "r1", "r2"]
    harness.finish()


def test_cancel_is_answered_while_a_handler_waits(tmp_path: Path) -> None:
    release = threading.Event()
    started = threading.Event()

    def wait(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
        started.set()
        release.wait(timeout=5)
        return {"waited": True}

    harness = Harness(tmp_path, methods={"wait": wait})
    harness.send(_hello())
    harness.read()
    harness.send(_request("r2", "wait"))
    assert started.wait(timeout=5)
    harness.send(_request("r3", "cancel", {"review_id": "r"}))
    cancel = harness.read()
    assert cancel["id"] == "r3"
    assert cancel["result"] == {"cancelling": False}
    release.set()
    waited = harness.read()
    assert waited["id"] == "r2"
    harness.finish()


def _make_passphrase_store(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    opened = open_or_create_store(
        tmp_path / "data",
        keyring_store=KeyringSecretStore(backend=FailKeyring()),  # type: ignore[no-untyped-call]
        ask=lambda prompt: PASSPHRASE,
        say=lambda text: None,
        input_classes={},
    )
    opened.database.close()


def test_passphrase_is_asked_through_the_window(tmp_path: Path) -> None:
    _make_passphrase_store(tmp_path)
    harness = Harness(tmp_path, env=make_env(tmp_path, backend=FailKeyring()))  # type: ignore[no-untyped-call]
    harness.send(_hello())
    ask = harness.read()
    assert ask["type"] == "ask"
    assert ask["ask"] == "passphrase"
    harness.send(_answer(str(ask["id"]), {"passphrase": PASSPHRASE}))
    response = harness.read()
    assert response["id"] == "r1"
    assert "result" in response
    harness.finish()


def test_wrong_passphrase_is_an_error_and_not_a_hang(tmp_path: Path) -> None:
    _make_passphrase_store(tmp_path)
    harness = Harness(tmp_path, env=make_env(tmp_path, backend=FailKeyring()))  # type: ignore[no-untyped-call]
    harness.send(_hello())
    ask = harness.read()
    harness.send(_answer(str(ask["id"]), {"passphrase": "wrong"}))
    error = harness.read()
    assert error["error"]["code"] == "wrong_passphrase"  # type: ignore[index]
    assert harness.finish() == ExitCode.LOCAL


def test_new_store_with_a_passphrase_asks_twice_in_one_ask(tmp_path: Path) -> None:
    for root, answer, code in (
        (tmp_path / "one", {"first": "a", "second": "b"}, "passphrase_mismatch"),
        (tmp_path / "two", {"first": "", "second": ""}, "passphrase_empty"),
    ):
        root.mkdir()
        env = make_env(root, backend=FailKeyring())  # type: ignore[no-untyped-call]
        harness = Harness(root, env=env)
        harness.send(_hello())
        ask = harness.read()
        assert ask["type"] == "ask"
        assert ask["ask"] == "new_passphrase"
        harness.send(_answer(str(ask["id"]), answer))
        error = harness.read()
        assert error["error"]["code"] == code  # type: ignore[index]
        harness.finish()


def test_no_money_key_on_the_wire(tmp_path: Path) -> None:
    def emit(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
        context.channel.emit(
            CallFinished(
                review_id=ReviewId("r1"),
                step="judge",
                attempt=1,
                cost_usd=Decimal("0.01"),
                input_tokens=1,
                cached_input_tokens=0,
                output_tokens=1,
            )
        )
        return {}

    harness = Harness(tmp_path, methods={"emit": emit})
    harness.send(_hello())
    harness.read()
    harness.send(_request("r2", "emit"))
    event = harness.read()
    assert event["event"] == "call_finished"
    assert not has_money_key(event)
    harness.finish()
