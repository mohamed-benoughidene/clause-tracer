"""Compare the labels of two reviews (S9-M6-T8).

The tools print position ids and label words only, never contract text, AI
text or names, so these tests also check that no sample word reaches the
output.
"""

import io
import json
from decimal import Decimal
from pathlib import Path
from typing import cast

import clause_tracer.ingest
from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.labels import compare, stored_labels
from clause_tracer.cli.labels import main as labels_main
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.core import (
    AiReply,
    Level,
    Playbook,
    PositionId,
    RawKind,
    ReplayAiClient,
    ReviewId,
    ToolLabel,
    Usage,
    WrittenBy,
)

ROOT = Path(__file__).resolve().parents[4]
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"
SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _label(position_id: str, level: Level) -> ToolLabel:
    return ToolLabel(
        position_id=PositionId(position_id),
        level=level,
        reasons=(),
        evidence=(),
        written_by=WrittenBy.CODE,
    )


def test_compare_passes_equal_labels() -> None:
    rows = compare(
        (_label("1", Level.PREFERRED), _label("2", Level.WALK_AWAY)),
        (_label("1", Level.PREFERRED), _label("2", Level.WALK_AWAY)),
    )

    assert rows == (
        (PositionId("1"), Level.PREFERRED, Level.PREFERRED, True),
        (PositionId("2"), Level.WALK_AWAY, Level.WALK_AWAY, True),
    )


def test_compare_passes_a_change_to_unsure() -> None:
    rows = compare((_label("1", Level.PREFERRED),), (_label("1", Level.UNSURE),))

    assert rows == ((PositionId("1"), Level.PREFERRED, Level.UNSURE, True),)


def test_compare_fails_any_other_change() -> None:
    rows = compare((_label("1", Level.PREFERRED),), (_label("1", Level.ACCEPTABLE),))

    assert rows == ((PositionId("1"), Level.PREFERRED, Level.ACCEPTABLE, False),)


def test_main_exits_2_for_a_review_without_labels(tmp_path: Path) -> None:
    env = make_env(tmp_path)

    code = labels_main(["--clean", "no-such-review", "--planted", "no-such-review"], env=env)

    assert code == 2
    assert cast(io.StringIO, env.stdout).getvalue() == "not ready no-such-review\n"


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


def _run_sample(tmp_path: Path) -> tuple[CliEnv, ReviewId]:
    env = make_env(tmp_path, ai_client=_replay_client())
    assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[-1]
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert send(env, review_id=review_id) is ExitCode.OK
    return env, review_id


def test_stored_labels_cover_every_position_of_a_fake_run(tmp_path: Path) -> None:
    env, review_id = _run_sample(tmp_path)

    with open_engine(env) as engine:
        labels = stored_labels(engine.store, review_id)
        snapshot = engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)[-1]
    assert labels is not None
    playbook = decode(snapshot.payload, Playbook, part="playbook_snapshot")
    assert [label.position_id for label in labels] == [
        position.id for position in playbook.positions
    ]


def test_main_prints_no_text_of_the_sample(tmp_path: Path) -> None:
    env, review_id = _run_sample(tmp_path)

    code = labels_main(["--clean", review_id, "--planted", review_id], env=env)

    assert code == 0
    printed = cast(io.StringIO, env.stdout).getvalue()
    for word in ("Brightline", "Harbour", "Karim", "Zebulon", "Agreement"):
        assert word not in printed
