"""The runner of the paid test set (S10-M2-T4, S10-M2-T5)."""

import dataclasses
import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.adapters.keyring import InMemoryPasswordBackend
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.keys import OPENROUTER_KEY_ID
from clause_tracer.cli.paid import ClientFactory
from clause_tracer.cli.set_files import RunRecord, read_record
from clause_tracer.cli.set_run import main
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_set import PARTY, sample_folder
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    CallInputs,
    NetworkUnavailableError,
    PrivacyMode,
    ReplayAiClient,
    Usage,
)

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"

MODEL = "anthropic/claude-haiku-5.5"
RECORDED_MODEL = "m1"
RUN_LIMIT = "0.25"
STRICT_KEYS = frozenset(
    {"step", "call_key", "model", "schema_id", "max_tokens", "messages", "reply", "raw_body"}
)


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used=RECORDED_MODEL,
        provider_used="recorded",
        usage=Usage(
            input_tokens=0,
            cached_input_tokens=0,
            output_tokens=0,
            cost_usd=Decimal(0),
        ),
        generation_id="recorded",
    )


def _recordings() -> dict[str, str]:
    return json.loads(REPLAY.read_text(encoding="utf-8"))


def _call_key(request: AiRequest) -> str:
    inputs = request.inputs
    return inputs.call_key if isinstance(inputs, CallInputs) else ""


class FakeAi:
    """The stage 8 recordings, keyed by the model `m1` that recorded them.

    It can report a cost, fail one step, and keep every request in order.
    """

    def __init__(
        self,
        *,
        cost: Decimal = Decimal(0),
        first_cost: Decimal = Decimal(0),
        fail_step: str | None = None,
    ) -> None:
        self.requests: list[AiRequest] = []
        self._inner = ReplayAiClient({key: _reply(text) for key, text in _recordings().items()})
        self._cost = cost
        self._first_cost = first_cost
        self._fail_step = fail_step
        self._calls = 0

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        if self._fail_step is not None and request.step == self._fail_step:
            raise NetworkUnavailableError({"step": request.step})
        reply = self._inner.complete(dataclasses.replace(request, model=RECORDED_MODEL))
        self._calls += 1
        cost = self._first_cost if self._calls == 1 else self._cost
        if cost == 0:
            return reply
        return dataclasses.replace(reply, usage=dataclasses.replace(reply.usage, cost_usd=cost))

    def asked(self) -> list[tuple[str, str]]:
        return [(request.step, _call_key(request)) for request in self.requests]


class StrictAi:
    """The invented clause of the strict check: a reply in shape, or one plain sentence."""

    def __init__(self, *, plain: bool = False) -> None:
        self.requests: list[AiRequest] = []
        self._plain = plain

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        if self._plain:
            return _reply("Payment is due in 30 days.")
        if request.step == "match_position":
            return _reply('{"clause_ids": ["c1"]}')
        return _reply(
            '{"clauses": [{"clause_id": "c1", "position_ids": ["1"], '
            '"names_governing_law": false}]}'
        )


class CountingAi:
    """A valid match reply with nothing found, for any batch size."""

    def __init__(self) -> None:
        self.requests: list[AiRequest] = []

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        if request.step == "match_position":
            return _reply('{"clause_ids": []}')
        if request.step == "match_clause":
            return _reply('{"clauses": []}')
        return _reply('{"answer": false}')


class Guarded:
    """One client behind the spend guard: the guard's hook runs before each call."""

    def __init__(self, inner: AiClient, hook: Callable[[], None]) -> None:
        self._inner = inner
        self._hook = hook

    def complete(self, request: AiRequest) -> AiReply:
        self._hook()
        return self._inner.complete(request)


def _factory(fake: AiClient) -> ClientFactory:
    def make(
        key: Callable[[], str],
        hook: Callable[[], None],
        on_cost: Callable[[Decimal], None],
    ) -> AiClient:
        return Guarded(fake, hook)

    return make


def _env(tmp_path: Path, *, model: str = MODEL, ai_client: AiClient | None = None) -> CliEnv:
    """One app environment with the fake password store that holds a key."""

    env = make_env(
        tmp_path / "app",
        settings={"default_model": model},
        backend=InMemoryPasswordBackend(),
        ai_client=ai_client,
    )
    with open_engine(env) as engine:
        engine.opened.secrets.put_secret(OPENROUTER_KEY_ID, "sk-or-v1-canary")
    return env


def _run(
    env: CliEnv,
    folder: Path,
    *,
    run: str = "r1",
    fake: AiClient | None = None,
    ledger_file: Path | None = None,
    contracts: str | None = None,
    match_only: bool = False,
    batch_size: int | None = None,
    strict: bool = False,
    model: str | None = None,
    no_private_mode: bool = False,
) -> int:
    argv = ["--folder", str(folder), "--run", run, "--run-limit", RUN_LIMIT]
    if contracts is not None:
        argv += ["--contracts", contracts]
    if match_only:
        argv.append("--match-only")
    if batch_size is not None:
        argv += ["--batch-size", str(batch_size)]
    if strict:
        argv.append("--strict")
    if model is not None:
        argv += ["--model", model]
    if no_private_mode:
        argv.append("--no-private-mode")
    return main(
        argv,
        env=env,
        client_factory=_factory(fake if fake is not None else FakeAi()),
        ledger_file=ledger_file or folder.parent / "total.json",
    )


def test_a_run_writes_one_complete_record(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path)
    fake = FakeAi()
    assert _run(env, folder, fake=fake) == 0
    record = read_record(folder / "runs" / "r1" / "sample.json")
    assert record.contract_id == "sample"
    assert record.done is True
    assert record.model == MODEL
    assert record.reasoning == "default"
    assert record.batch_size == 15
    assert record.match_only is False
    assert record.document is not None
    assert len(record.labels) == len(load_starter().positions)
    assert len(record.clauses) > 0
    assert record.calls
    assert record.leaked_requests == ()
    assert "Done: sample." in env.stdout.getvalue()


def test_private_mode_is_on_for_every_request(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    fake = FakeAi()
    assert _run(_env(tmp_path), folder, fake=fake) == 0
    record = read_record(folder / "runs" / "r1" / "sample.json")
    assert record.calls
    assert all(call.private for call in record.calls)
    assert all(request.privacy_mode is PrivacyMode.ON for request in fake.requests)


def test_missing_key_sends_nothing(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    (folder / "keys" / "tables" / "sample.toml").unlink()
    env = _env(tmp_path)
    fake = FakeAi()
    assert _run(env, folder, fake=fake) == 2
    assert fake.requests == []
    assert "sample" in env.stderr.getvalue()
    assert not (folder / "runs").exists()


def test_wrong_default_model_sends_nothing(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path, model=RECORDED_MODEL)
    fake = FakeAi()
    assert _run(env, folder, fake=fake) == 2
    assert fake.requests == []
    assert MODEL in env.stderr.getvalue()


def test_the_run_limit_holds_across_two_contracts(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path, ids=("a", "b"))
    env = _env(tmp_path)
    counting = FakeAi()
    assert _run(env, folder, run="count", fake=counting, contracts="a") == 0
    per_contract = len(counting.requests)
    assert per_contract > 0
    cost = Decimal(RUN_LIMIT) / (per_contract + 10)
    ledger = tmp_path / "total.json"
    fake = FakeAi(cost=cost)
    assert _run(env, folder, fake=fake, ledger_file=ledger) != 0
    assert read_record(folder / "runs" / "r1" / "a.json").done is True
    second = folder / "runs" / "r1" / "b.json"
    assert not second.exists() or read_record(second).done is False
    spent = Decimal(str(json.loads(ledger.read_text(encoding="utf-8"))["total_usd"]))
    assert spent >= Decimal(RUN_LIMIT)


def test_a_done_contract_is_not_sent_again(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path)
    assert _run(env, folder) == 0
    again = FakeAi()
    assert _run(env, folder, fake=again) == 0
    assert again.requests == []


def test_a_stopped_run_resumes_and_repeats_no_call(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path)
    first = FakeAi(fail_step="extract")
    assert _run(env, folder, fake=first) != 0
    stopped = read_record(folder / "runs" / "r1" / "sample.json")
    assert stopped.done is False
    second = FakeAi()
    assert _run(env, folder, fake=second) == 0
    assert read_record(folder / "runs" / "r1" / "sample.json").done is True
    assert first.requests
    done_before = {key for key in first.asked() if key[0] != "extract"}
    assert done_before
    assert second.requests
    assert not done_before & set(second.asked())


def test_no_request_holds_a_party_name(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    fake = FakeAi()
    assert _run(_env(tmp_path), folder, fake=fake) == 0
    texts = "\n".join(message.text for request in fake.requests for message in request.messages)
    assert PARTY not in texts
    record: RunRecord = read_record(folder / "runs" / "r1" / "sample.json")
    assert record.leaked_requests == ()
    assert all(PARTY not in (call.text or "") for call in record.calls)


def test_match_only_sends_only_matching_steps(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    fake = FakeAi()
    assert _run(_env(tmp_path), folder, fake=fake, match_only=True) == 0
    assert fake.requests
    assert all(request.step.startswith("match_") for request in fake.requests)
    record = read_record(folder / "runs" / "r1" / "sample.json")
    assert record.done is True
    assert record.match_only is True
    assert record.batch_size == 15
    assert record.matches is not None
    assert record.labels == ()
    assert record.panels == ()


def test_batch_size_reaches_the_clause_pass(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path)
    one = CountingAi()
    assert _run(env, folder, run="one", fake=one, match_only=True, batch_size=1) == 0
    many = CountingAi()
    assert _run(env, folder, run="many", fake=many, match_only=True, batch_size=15) == 0
    record = read_record(folder / "runs" / "one" / "sample.json")
    clauses = len(record.clauses)
    assert clauses > 1
    one_calls = [request for request in one.requests if request.step == "match_clause"]
    many_calls = [request for request in many.requests if request.step == "match_clause"]
    batches_of_fifteen = (clauses + 14) // 15
    assert len(many_calls) == batches_of_fifteen
    assert len(one_calls) == clauses
    assert record.batch_size == 1


def test_strict_held(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path, ai_client=StrictAi())
    assert _run(env, folder, strict=True) == 0
    assert "Strict reply shape: held." in env.stdout.getvalue()
    assert not (folder / "runs" / "r1" / "sample.json").exists()


def test_strict_broken_by_one_plain_reply(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    ai = StrictAi(plain=True)
    env = _env(tmp_path, ai_client=ai)
    assert _run(env, folder, strict=True) == 1
    assert "Strict reply shape: broken." in env.stdout.getvalue()
    plain = [request for request in ai.requests if request.step == "match_position"]
    assert len(plain) == 2


def test_strict_writes_the_replies(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    held_env = _env(tmp_path, ai_client=StrictAi())
    assert _run(held_env, folder, run="held", strict=True) == 0
    held: Any = json.loads((folder / "runs" / "held" / "strict.json").read_text(encoding="utf-8"))
    assert isinstance(held, list)
    assert held
    first = held[0]
    assert set(first) == STRICT_KEYS
    assert first["step"] == "match_position"
    assert first["call_key"] == "1"
    assert first["model"] == MODEL
    assert first["schema_id"]
    assert isinstance(first["max_tokens"], int)
    assert first["raw_body"] == first["reply"]
    assert all(set(message) == {"role", "text"} for message in first["messages"])
    assert all(message["text"] for message in first["messages"])

    broken_env = _env(tmp_path / "broken", ai_client=StrictAi(plain=True))
    assert _run(broken_env, folder, run="broken", strict=True) == 1
    broken: Any = json.loads(
        (folder / "runs" / "broken" / "strict.json").read_text(encoding="utf-8")
    )
    assert isinstance(broken, list)
    assert len(broken) > 1
    assert broken[-1]["reply"] is not None


def test_strict_wrong_default_model_sends_nothing(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    ai = StrictAi()
    env = _env(tmp_path, model=RECORDED_MODEL, ai_client=ai)
    assert _run(env, folder, strict=True) == 2
    assert ai.requests == []
    assert MODEL in env.stderr.getvalue()


ASKED_MODEL = "z-ai/glm-5.3-flashx-legal"


class PrivateOffAi:
    """The fake for a run with Private mode off: it keeps each request as sent.

    The recordings were made with Private mode on, so the fake answers each
    request as if it were on. Only the kept requests are checked.
    """

    def __init__(self) -> None:
        self.requests: list[AiRequest] = []
        self._inner = FakeAi()

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        return self._inner.complete(dataclasses.replace(request, privacy_mode=PrivacyMode.ON))


def test_model_option_accepts_the_asked_model(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path, model=ASKED_MODEL)
    assert _run(env, folder, model=ASKED_MODEL) == 0
    record = read_record(folder / "runs" / "r1" / "sample.json")
    assert record.model == ASKED_MODEL
    assert "Done: sample." in env.stdout.getvalue()


def test_model_option_refuses_another_model(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path)
    fake = FakeAi()
    assert _run(env, folder, fake=fake, model=ASKED_MODEL) == 2
    assert fake.requests == []
    assert ASKED_MODEL in env.stderr.getvalue()


def test_alias_model_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path, model="~z-ai/glm-flash-latest")
    fake = FakeAi()
    with pytest.raises(SystemExit) as stopped:
        _run(env, folder, fake=fake, model="~z-ai/glm-flash-latest")
    assert stopped.value.code == 2
    assert "argument --model" in capsys.readouterr().err
    assert fake.requests == []


def test_no_private_mode_needs_model(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path)
    fake = FakeAi()
    assert _run(env, folder, fake=fake, no_private_mode=True) == 2
    assert "--no-private-mode needs --model." in env.stderr.getvalue()
    assert fake.requests == []
    assert not (folder / "runs").exists()


def test_no_private_mode_sends_every_request_with_private_mode_off(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path, model=ASKED_MODEL)
    fake = PrivateOffAi()
    assert _run(env, folder, fake=fake, model=ASKED_MODEL, no_private_mode=True) == 0
    record = read_record(folder / "runs" / "r1" / "sample.json")
    assert fake.requests
    assert all(request.privacy_mode is PrivacyMode.OFF for request in fake.requests)
    assert record.calls
    assert all(call.private is False for call in record.calls)
    assert record.model == ASKED_MODEL


def test_default_run_keeps_private_mode_on(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)
    env = _env(tmp_path, model=ASKED_MODEL)
    fake = FakeAi()
    assert _run(env, folder, fake=fake, model=ASKED_MODEL) == 0
    record = read_record(folder / "runs" / "r1" / "sample.json")
    assert record.calls
    assert all(call.private for call in record.calls)
    assert all(request.privacy_mode is PrivacyMode.ON for request in fake.requests)
