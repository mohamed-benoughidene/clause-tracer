"""Compare the labels of two reviews (S9-M6-T8).

The tools print position ids and label words only, never contract text, AI
text or names, so these tests also check that no sample word reaches the
output.
"""

import io
from pathlib import Path
from typing import cast

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.labels import compare, stored_labels
from clause_tracer.cli.labels import main as labels_main
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import run_sample as _run_sample
from clause_tracer.core import Level, Playbook, PositionId, RawKind, ToolLabel, WrittenBy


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
