"""Replay the saved replies of a run through the current code (S10-M8-T8).

The tool prints position ids and label words only, never contract text, AI
text or names, so these tests also check that no sample word reaches the
output.
"""

import io
import json
from decimal import Decimal
from pathlib import Path
from typing import cast

import clause_tracer.ingest
from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.replay import main as replay_main
from clause_tracer.cli.replay import replay_labels
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.core import (
    AiReply,
    RawKind,
    ReplayAiClient,
    ReviewId,
    ReviewStore,
    Usage,
)

ROOT = Path(__file__).resolve().parents[4]
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"
SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
SAMPLE_WORDS = ("Brightline", "Harbour", "Karim", "Zebulon", "Agreement")
STEP_NAMES = (
    "read",
    "split",
    "links",
    "find",
    "group",
    "anonymise",
    "sent_text",
    "match",
    "extract",
    "judge",
    "text",
    "types",
)


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="m1",
        provider_used="recorded",
        usage=Usage(input_tokens=0, cached_input_tokens=0, output_tokens=0, cost_usd=Decimal(0)),
        generation_id="recorded",
    )


def _recordings() -> dict[str, str]:
    recordings: dict[str, str] = json.loads(REPLAY.read_text(encoding="utf-8"))
    return recordings


def _replay_client(recordings: dict[str, str]) -> ReplayAiClient:
    return ReplayAiClient({key: _reply(text) for key, text in recordings.items()})


def _run_sample(
    tmp_path: Path,
    *,
    recordings: dict[str, str] | None = None,
    expect_ok: bool = True,
) -> tuple[CliEnv, ReviewId]:
    chosen = recordings if recordings is not None else _recordings()
    env = make_env(tmp_path, ai_client=_replay_client(chosen))
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    code = send(env, review_id=review_id)
    if expect_ok:
        assert code is ExitCode.OK
    return env, review_id


def _store_state(store: ReviewStore, review_id: ReviewId) -> tuple[object, ...]:
    raw = tuple((kind, store.load_raw(review_id, kind)) for kind in RawKind)
    derived = tuple(store.load_latest_derived(review_id, step) for step in STEP_NAMES)
    return (store.load_review(review_id), store.load_records(review_id), raw, derived)


def test_replay_gives_the_same_labels_for_the_same_code(tmp_path: Path) -> None:
    env, review_id = _run_sample(tmp_path)

    result = replay_labels(env, review_id)

    assert result.old == result.new


def test_replay_refuses_a_request_without_a_saved_reply(tmp_path: Path) -> None:
    probe_env, probe_id = _run_sample(tmp_path / "probe")
    with open_engine(probe_env) as engine:
        used = {record.request_sha256 for record in engine.store.load_records(probe_id)}
    recordings = _recordings()
    dropped = sorted(used & set(recordings))[0]
    del recordings[dropped]
    env, review_id = _run_sample(tmp_path / "case", recordings=recordings, expect_ok=False)

    code = replay_main(["--review", review_id], env=env)

    assert code == 2
    assert "replay stopped" in cast(io.StringIO, env.stdout).getvalue()


def test_replay_writes_nothing_to_the_engine_store(tmp_path: Path) -> None:
    env, review_id = _run_sample(tmp_path)
    with open_engine(env) as engine:
        before = _store_state(engine.store, review_id)

    replay_labels(env, review_id)

    with open_engine(env) as engine:
        after = _store_state(engine.store, review_id)
    assert after == before


def test_replay_prints_no_text_of_the_sample(tmp_path: Path) -> None:
    env, review_id = _run_sample(tmp_path)

    code = replay_main(["--review", review_id], env=env)

    assert code == 0
    printed = cast(io.StringIO, env.stdout).getvalue() + cast(io.StringIO, env.stderr).getvalue()
    for word in SAMPLE_WORDS:
        assert word not in printed
