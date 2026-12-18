"""One finished sample review over the replay fake, for the command tests (S11-M6-T1)."""

import json
from decimal import Decimal
from pathlib import Path

import clause_tracer.ingest
from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.core import AiReply, ReplayAiClient, ReviewId, Usage

ROOT = Path(__file__).resolve().parents[4]
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"
SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="m1",
        provider_used="recorded",
        usage=Usage(input_tokens=0, cached_input_tokens=0, output_tokens=0, cost_usd=Decimal(0)),
        generation_id="recorded",
    )


def _replay_client() -> ReplayAiClient:
    recordings: dict[str, str] = json.loads(REPLAY.read_text(encoding="utf-8"))
    return ReplayAiClient({key: _reply(text) for key, text in recordings.items()})


def run_sample(tmp_path: Path) -> tuple[CliEnv, ReviewId]:
    env = make_env(tmp_path, ai_client=_replay_client())
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert send(env, review_id=review_id) is ExitCode.OK
    return env, review_id
