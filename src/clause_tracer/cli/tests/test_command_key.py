"""The `key` command and the guards of `send` (S9-M5-T6)."""

import dataclasses
import io
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.cli.__main__ import main
from clause_tracer.cli.commands import check_saved_key, privacy, resume, review, send, set_key
from clause_tracer.cli.engine import open_engine, stored_key
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.keys import OPENROUTER_KEY_ID
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import CountingClient
from clause_tracer.core import (
    AiClient,
    NetworkUnavailableError,
    ReviewId,
    ReviewStatus,
)

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
CANARY_KEY = "sk-or-v1-canary-1111111111111111"


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _stderr(env: CliEnv) -> str:
    return cast(io.StringIO, env.stderr).getvalue()


def _env(
    tmp_path: Path,
    *,
    ask_key: Callable[[str], str] | None = None,
    check_key: Callable[[str], bool] | None = None,
    make_ai_client: Callable[[Callable[[], str]], AiClient] | None = None,
    ai_client: AiClient | None = None,
) -> CliEnv:
    env = make_env(tmp_path, ai_client=ai_client)
    return dataclasses.replace(
        env,
        ask_key=ask_key or env.ask_key,
        check_key=check_key,
        make_ai_client=make_ai_client,
    )


def test_set_key_saves_it_in_the_secret_store(tmp_path: Path) -> None:
    env = _env(tmp_path, ask_key=lambda prompt: f"  {CANARY_KEY}\n")
    assert set_key(env) is ExitCode.OK
    with open_engine(env) as engine:
        assert engine.opened.secrets.get_secret(OPENROUTER_KEY_ID) == CANARY_KEY
    assert "The OpenRouter key is saved." in _stdout(env)
    assert CANARY_KEY not in _stdout(env) + _stderr(env)


def test_set_key_prompt_never_holds_the_key(tmp_path: Path) -> None:
    prompts: list[str] = []

    def ask(prompt: str) -> str:
        prompts.append(prompt)
        return CANARY_KEY

    set_key(_env(tmp_path, ask_key=ask))
    assert prompts == ["OpenRouter key (the typed key is not shown): "]


def test_an_empty_key_is_refused_and_nothing_is_saved(tmp_path: Path) -> None:
    env = _env(tmp_path, ask_key=lambda prompt: "   ")
    with pytest.raises(CommandRefused) as raised:
        set_key(env)
    assert raised.value.key == "key_empty"
    with open_engine(env) as engine:
        assert stored_key(engine.opened) is None


def test_a_new_key_replaces_the_old_one(tmp_path: Path) -> None:
    env = _env(tmp_path, ask_key=lambda prompt: CANARY_KEY)
    set_key(env)
    set_key(dataclasses.replace(env, ask_key=lambda prompt: CANARY_KEY + "-new"))
    with open_engine(env) as engine:
        assert stored_key(engine.opened) == CANARY_KEY + "-new"


def _with_saved_key(tmp_path: Path, accepted: bool | Exception) -> tuple[CliEnv, list[str]]:
    seen: list[str] = []

    def check(key: str) -> bool:
        seen.append(key)
        if isinstance(accepted, Exception):
            raise accepted
        return bool(accepted)

    env = _env(tmp_path, ask_key=lambda prompt: CANARY_KEY, check_key=check)
    set_key(env)
    return env, seen


def test_check_key_accepted(tmp_path: Path) -> None:
    env, seen = _with_saved_key(tmp_path, True)
    assert check_saved_key(env) is ExitCode.OK
    assert seen == [CANARY_KEY]
    assert "OpenRouter accepts the key." in _stdout(env)


def test_check_key_rejected(tmp_path: Path) -> None:
    env, _ = _with_saved_key(tmp_path, False)
    with pytest.raises(CommandRefused) as raised:
        check_saved_key(env)
    assert raised.value.key == "key_rejected"
    assert raised.value.exit_code is ExitCode.MODEL_SERVICE


def test_check_key_with_no_answer(tmp_path: Path) -> None:
    env, _ = _with_saved_key(tmp_path, NetworkUnavailableError({"step": "key_check"}))
    with pytest.raises(CommandRefused) as raised:
        check_saved_key(env)
    assert raised.value.key == "key_not_checked"


def test_check_key_without_a_saved_key(tmp_path: Path) -> None:
    env = _env(tmp_path, check_key=lambda key: True)
    with pytest.raises(CommandRefused) as raised:
        check_saved_key(env)
    assert raised.value.key == "no_key"


def _prepared(
    tmp_path: Path,
    *,
    ask_key: Callable[[str], str] | None = None,
    make_ai_client: Callable[[Callable[[], str]], AiClient] | None = None,
    ai_client: AiClient | None = None,
) -> tuple[CliEnv, ReviewId]:
    env = _env(tmp_path, ask_key=ask_key, make_ai_client=make_ai_client, ai_client=ai_client)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=True)
    return env, review_id


def test_send_with_a_stored_key_but_no_client_is_no_key(tmp_path: Path) -> None:
    """Milestone 6 opens real sending, with the spend cap. Until then it stays shut."""

    env, review_id = _prepared(tmp_path, ask_key=lambda prompt: CANARY_KEY)
    set_key(env)
    with pytest.raises(CommandRefused) as raised:
        send(env, review_id=review_id)
    assert raised.value.key == "no_key"
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None and row.status is ReviewStatus.DRAFT
        assert engine.store.load_records(review_id) == ()


def test_a_client_from_the_factory_reads_the_key_at_each_call(tmp_path: Path) -> None:
    keys: list[Callable[[], str]] = []
    clients: list[AiClient] = []

    def make(key: Callable[[], str]) -> AiClient:
        keys.append(key)
        client = CountingClient()
        clients.append(client)
        return client

    env, review_id = _prepared(
        tmp_path,
        ask_key=lambda prompt: CANARY_KEY,
        make_ai_client=make,
    )
    set_key(env)
    assert send(env, review_id=review_id) is ExitCode.OK
    read_key = keys[-1]
    assert read_key() == CANARY_KEY
    assert cast(CountingClient, clients[-1]).requests


def test_send_with_a_factory_and_no_key_is_refused(tmp_path: Path) -> None:
    env, review_id = _prepared(tmp_path, make_ai_client=lambda key: CountingClient())
    with pytest.raises(CommandRefused) as raised:
        send(env, review_id=review_id)
    assert raised.value.key == "no_key"
    assert raised.value.exit_code is ExitCode.USAGE


def test_resume_without_a_client_is_no_key(tmp_path: Path) -> None:
    env, review_id = _prepared(tmp_path, ai_client=CountingClient())
    send(env, review_id=review_id)
    interrupted = dataclasses.replace(env, ai_client=None)
    with open_engine(interrupted) as engine:
        engine.store.set_status(review_id, ReviewStatus.RUNNING, interrupted.clock.now())
        engine.store.set_status(review_id, ReviewStatus.INTERRUPTED, interrupted.clock.now())
    with pytest.raises(CommandRefused) as raised:
        resume(interrupted, review_id=review_id)
    assert raised.value.key == "no_key"


def test_main_runs_key_set_and_key_check(tmp_path: Path) -> None:
    env, _ = _with_saved_key(tmp_path, True)
    assert main(["key", "check"], env=env) == 0
    assert "OpenRouter accepts the key." in _stdout(env)
    assert main(["key", "set"], env=env) == 0


def test_main_turns_a_refusal_into_words_and_an_exit_code(tmp_path: Path) -> None:
    env = _env(tmp_path, ask_key=lambda prompt: "")
    assert main(["key", "set"], env=env) == int(ExitCode.LOCAL)
    assert "No key was typed." in _stderr(env)
    rejected, _ = _with_saved_key(tmp_path / "second", False)
    assert main(["key", "check"], env=rejected) == int(ExitCode.MODEL_SERVICE)
    assert "OpenRouter turned down the key." in _stderr(rejected)


def test_a_saved_key_reaches_the_live_client_through_the_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The engine reads the saved key at the call and sends it; the transport is a fake."""

    import httpx2

    from clause_tracer.adapters import openrouter
    from clause_tracer.cli._wiring import live_ai_client

    sent: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return httpx2.Response(401, content=b"{}")

    real = openrouter.OpenRouterClient

    def through_mock(**kwargs: object) -> openrouter.OpenRouterClient:
        return real(**{**kwargs, "transport": httpx2.MockTransport(handler)})  # type: ignore[arg-type]

    monkeypatch.setattr(openrouter, "OpenRouterClient", through_mock)
    env, review_id = _prepared(
        tmp_path, ask_key=lambda prompt: CANARY_KEY, make_ai_client=live_ai_client
    )
    set_key(env)

    code = send(env, review_id=review_id)

    assert code is ExitCode.MODEL_SERVICE
    assert len(sent) == 1
    assert sent[0].headers["Authorization"] == f"Bearer {CANARY_KEY}"
