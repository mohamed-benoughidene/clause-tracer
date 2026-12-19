"""One finished sample review over the replay fake, for the command tests (S11-M6-T1)."""

from pathlib import Path

import clause_tracer.ingest
from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.core import ReplayAiClient, ReviewId

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _replay_client() -> ReplayAiClient:
    return ReplayAiClient(sample_recordings())


def run_sample(tmp_path: Path) -> tuple[CliEnv, ReviewId]:
    env = make_env(tmp_path, ai_client=_replay_client())
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert send(env, review_id=review_id) is ExitCode.OK
    return env, review_id
