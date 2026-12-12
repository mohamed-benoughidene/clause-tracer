"""The stage 6 end-to-end test (S6-M5-T13; O-46 to O-49)."""

import io
from datetime import timedelta
from pathlib import Path
from typing import cast

import clause_tracer.ingest
from clause_tracer.adapters.keyring import InMemoryPasswordBackend
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.__main__ import main
from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.child_runner import read_file_in_child
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    CountingClient,
    RoutingAiClient,
    echo_step,
    extract_replies,
    judge_replies,
    match_replies,
    text_replies,
    types_replies,
)
from clause_tracer.core import FixedClock

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _clear(env: CliEnv) -> None:
    stream = cast(io.StringIO, env.stdout)
    stream.seek(0)
    stream.truncate(0)


def _latest_id(env: CliEnv) -> str:
    from clause_tracer.cli.engine import open_engine

    with open_engine(env) as engine:
        return str(engine.store.list_reviews()[-1])


def test_sample_review_from_draft_to_ready_to_check(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    flag = CancelFlag()
    client = CountingClient()
    client.on_call = lambda number: flag.set()
    env = make_env(
        tmp_path,
        backend=backend,
        reader=read_file_in_child,
        extra_steps=(echo_step(),),
        ai_client=client,
        cancel_flag=flag,
    )

    assert main(["review", "--input", str(SAMPLE_CONTRACT)], env=env) == 0
    review_id = _latest_id(env)
    _clear(env)

    assert main(["privacy", "--review", review_id], env=env) == 0
    assert len([line for line in _stdout(env).splitlines() if line.startswith("Item ")]) == 7
    _clear(env)

    type_one_party(env, review_id)
    assert main(["privacy", "--review", review_id, "--confirm"], env=env) == 0
    assert main(["send", "--review", review_id], env=env) == 6
    _clear(env)

    assert main(["list"], env=env) == 0
    assert "Interrupted" in _stdout(env)
    _clear(env)

    later_client = CountingClient()
    later = make_env(
        tmp_path,
        backend=backend,
        reader=read_file_in_child,
        extra_steps=(echo_step(),),
        ai_client=RoutingAiClient(
            match=ScriptedAi(match_replies()),
            other=later_client,
            extract=ScriptedAi(extract_replies()),
            judge=ScriptedAi(judge_replies()),
            text=ScriptedAi(text_replies()),
            types=ScriptedAi(types_replies()),
        ),
    )
    assert main(["resume", "--review", review_id], env=later) == 0
    assert len(later_client.requests) == 2
    _clear(later)
    assert main(["list"], env=later) == 0
    assert "Ready to check" in _stdout(later)

    assert b"Karim Benali" in SAMPLE_CONTRACT.read_bytes()
    for path in (tmp_path / "data").rglob("*"):
        if path.is_file():
            assert b"Karim Benali" not in path.read_bytes()


def test_review_is_deleted_on_schedule(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    env = make_env(
        tmp_path,
        backend=backend,
        reader=read_file_in_child,
        ai_client=CountingClient(),
    )
    assert main(["review", "--input", str(SAMPLE_CONTRACT)], env=env) == 0
    review_id = _latest_id(env)
    _clear(env)
    type_one_party(env, review_id)
    assert main(["privacy", "--review", review_id, "--confirm"], env=env) == 0
    assert main(["send", "--review", review_id], env=env) == 0
    _clear(env)

    almost = make_env(
        tmp_path,
        backend=backend,
        reader=read_file_in_child,
        clock=FixedClock(NOW + timedelta(days=30, seconds=-1)),
    )
    assert main(["list"], env=almost) == 0
    assert "Ready to check" in _stdout(almost)

    after = make_env(
        tmp_path,
        backend=backend,
        reader=read_file_in_child,
        clock=FixedClock(NOW + timedelta(days=30, seconds=1)),
    )
    assert main(["list"], env=after) == 0
    assert _stdout(after) == "No reviews yet.\n"
