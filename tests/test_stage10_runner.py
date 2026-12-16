"""The runner of the paid test set (S10-M2-T4, S10-M2-T5)."""

import dataclasses
import hashlib
import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import clause_tracer.ingest
from clause_tracer.adapters.keyring import InMemoryPasswordBackend
from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKind,
    KeyAnswer,
    Quote,
    dump_key,
    rule_sha256,
)
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.keys import OPENROUTER_KEY_ID
from clause_tracer.cli.paid import ClientFactory
from clause_tracer.cli.set_files import RunRecord, read_record
from clause_tracer.cli.set_run import main
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    CallInputs,
    Level,
    NetworkUnavailableError,
    NumberRule,
    Position,
    PrivacyMode,
    ReplayAiClient,
    Usage,
    WordsRule,
    YesNoRule,
)
from clause_tracer.core.scans import NUMBER_PATTERN
from clause_tracer.core.tests.owner_tables import as_enum, as_str, load_table

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"
SPEC_TABLE = ROOT / "src" / "clause_tracer" / "core" / "tests" / "tables" / "spec_14_5.toml"
EVIDENCE_TABLE = ROOT / "tests" / "tables" / "stage8_evidence.toml"

MODEL = "anthropic/claude-haiku-5.5"
RECORDED_MODEL = "m1"
PARTY = "Zebulon Quillfeather"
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


def _levels() -> dict[str, Level]:
    table = load_table(
        SPEC_TABLE,
        case_keys=frozenset({"id", "position", "level", "reasons", "written_by"}),
        required=frozenset({"id", "position", "level"}),
    )
    return {
        as_str(row["position"], "position"): as_enum(Level, row["level"], "level")
        for row in table.cases
    }


def _quotes() -> dict[str, str]:
    table = load_table(
        EVIDENCE_TABLE,
        case_keys=frozenset({"id", "kind", "position", "clause", "quote", "type", "place"}),
        required=frozenset({"id", "kind"}),
    )
    quotes: dict[str, str] = {}
    for row in table.cases:
        if row["kind"] != "position":
            continue
        quote = as_str(row["quote"], "quote")
        if quote:
            quotes[as_str(row["position"], "position")] = quote
    return quotes


def _answer(
    position: Position,
    kind: AnswerKind,
    *,
    numbers: tuple[Decimal, ...] = (),
    level: Level | None = None,
    quotes: tuple[Quote, ...] = (),
) -> KeyAnswer:
    return KeyAnswer(
        position_id=position.id,
        rule_sha256=rule_sha256(position),
        kind=kind,
        numbers=numbers,
        no_limit=False,
        level=level,
        quotes=quotes,
        later=False,
    )


def _key(text: str) -> AnswerKey:
    """The owner's key of the sample, with the values of Spec 14.5."""

    levels = _levels()
    quotes = _quotes()
    answers: list[KeyAnswer] = []
    for position in load_starter().positions:
        quote = quotes.get(position.id, "")
        start = text.find(quote) if quote else -1
        if start < 0:
            answers.append(_answer(position, AnswerKind.MISSING))
            continue
        spans = (Quote(start=start, end=start + len(quote), text=quote),)
        rule = position.rule
        if isinstance(rule, NumberRule):
            numbers = tuple(
                Decimal(found.group(0).replace(",", "")) for found in NUMBER_PATTERN.finditer(quote)
            )
            if numbers:
                answers.append(_answer(position, AnswerKind.NUMBERS, numbers=numbers, quotes=spans))
            else:
                answers.append(_answer(position, AnswerKind.MISSING))
        elif isinstance(rule, YesNoRule):
            kind = AnswerKind.YES if levels[position.id] == rule.yes_level else AnswerKind.NO
            answers.append(_answer(position, kind, quotes=spans))
        elif isinstance(rule, WordsRule):
            answers.append(
                _answer(position, AnswerKind.LEVEL, level=levels[position.id], quotes=spans)
            )
        else:
            raise AssertionError("a position has a known rule")
    return AnswerKey(
        contract_id="sample",
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        answers=tuple(answers),
    )


def _folder(tmp_path: Path, *, ids: tuple[str, ...] = ("sample",)) -> Path:
    """One run folder: the public sample under each id, with its key and parties."""

    folder = tmp_path / "set"
    (folder / "contracts").mkdir(parents=True)
    (folder / "keys" / "tables").mkdir(parents=True)
    (folder / "parties").mkdir()
    text = SAMPLE.read_text(encoding="utf-8")
    key = dump_key(_key(text))
    for one in ids:
        # Bytes, not write_text: on Windows write_text turns "\n" into "\r\n", and then
        # the contract no longer matches the hash in the key.
        (folder / "contracts" / f"{one}.txt").write_bytes(text.encode("utf-8"))
        (folder / "keys" / "tables" / f"{one}.toml").write_bytes(key.encode("utf-8"))
        (folder / "parties" / f"{one}.toml").write_bytes(f'your_name = "{PARTY}"\n'.encode())
    return folder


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
    return main(
        argv,
        env=env,
        client_factory=_factory(fake if fake is not None else FakeAi()),
        ledger_file=ledger_file or folder.parent / "total.json",
    )


def test_a_run_writes_one_complete_record(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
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
    folder = _folder(tmp_path)
    fake = FakeAi()
    assert _run(_env(tmp_path), folder, fake=fake) == 0
    record = read_record(folder / "runs" / "r1" / "sample.json")
    assert record.calls
    assert all(call.private for call in record.calls)
    assert all(request.privacy_mode is PrivacyMode.ON for request in fake.requests)


def test_missing_key_sends_nothing(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    (folder / "keys" / "tables" / "sample.toml").unlink()
    env = _env(tmp_path)
    fake = FakeAi()
    assert _run(env, folder, fake=fake) == 2
    assert fake.requests == []
    assert "sample" in env.stderr.getvalue()
    assert not (folder / "runs").exists()


def test_wrong_default_model_sends_nothing(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    env = _env(tmp_path, model=RECORDED_MODEL)
    fake = FakeAi()
    assert _run(env, folder, fake=fake) == 2
    assert fake.requests == []
    assert MODEL in env.stderr.getvalue()


def test_the_run_limit_holds_across_two_contracts(tmp_path: Path) -> None:
    folder = _folder(tmp_path, ids=("a", "b"))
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
    folder = _folder(tmp_path)
    env = _env(tmp_path)
    assert _run(env, folder) == 0
    again = FakeAi()
    assert _run(env, folder, fake=again) == 0
    assert again.requests == []


def test_a_stopped_run_resumes_and_repeats_no_call(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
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
    folder = _folder(tmp_path)
    fake = FakeAi()
    assert _run(_env(tmp_path), folder, fake=fake) == 0
    texts = "\n".join(message.text for request in fake.requests for message in request.messages)
    assert PARTY not in texts
    record: RunRecord = read_record(folder / "runs" / "r1" / "sample.json")
    assert record.leaked_requests == ()
    assert all(PARTY not in (call.text or "") for call in record.calls)


def test_match_only_sends_only_matching_steps(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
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
    folder = _folder(tmp_path)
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
    folder = _folder(tmp_path)
    env = _env(tmp_path, ai_client=StrictAi())
    assert _run(env, folder, strict=True) == 0
    assert "Strict reply shape: held." in env.stdout.getvalue()
    assert not (folder / "runs" / "r1" / "sample.json").exists()


def test_strict_broken_by_one_plain_reply(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
    ai = StrictAi(plain=True)
    env = _env(tmp_path, ai_client=ai)
    assert _run(env, folder, strict=True) == 1
    assert "Strict reply shape: broken." in env.stdout.getvalue()
    plain = [request for request in ai.requests if request.step == "match_position"]
    assert len(plain) == 2


def test_strict_writes_the_replies(tmp_path: Path) -> None:
    folder = _folder(tmp_path)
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
    folder = _folder(tmp_path)
    ai = StrictAi()
    env = _env(tmp_path, model=RECORDED_MODEL, ai_client=ai)
    assert _run(env, folder, strict=True) == 2
    assert ai.requests == []
    assert MODEL in env.stderr.getvalue()
