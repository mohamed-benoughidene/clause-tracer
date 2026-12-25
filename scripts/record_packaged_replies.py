"""Write the saved replies of the packaged-app tests, with the real detector on (S12C-M1-T2).

Run: `.venv/bin/uv run python scripts/record_packaged_replies.py`

The tests of stage 8 replay the sample review with a fake detector. The installed app
runs the real one (Presidio), which hides a few more words, so two of the hand-written
replies quote text that the app never sent. `tests/fixtures/packaged/bodies/` holds those
two replies again, with the placeholder text; every other reply comes from
`tests/fixtures/stage8/bodies/`. The command writes `tests/fixtures/packaged/replay.json`.
No AI call is made and nothing costs money. A prompt change changes the request hashes,
so run the command again.
"""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from record_stage8_fixtures import (
    BODIES_DIR,
    ROOT,
    SAMPLE_CONTRACT,
    RecordingClient,
    load_bodies,
    write_replay,
)

from clause_tracer.adapters.presidio import IDENTITY, PresidioDetector
from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.pipeline import ai_input_classes
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party

PACKAGED_DIR = ROOT / "tests" / "fixtures" / "packaged"
PACKAGED_BODIES_DIR = PACKAGED_DIR / "bodies"
PACKAGED_REPLAY_PATH = PACKAGED_DIR / "replay.json"


def packaged_bodies() -> dict[str, str]:
    """The stage 8 replies, with the packaged ones in place of those of the same name."""

    return {**load_bodies(BODIES_DIR), **load_bodies(PACKAGED_BODIES_DIR)}


def record_packaged(output_path: Path = PACKAGED_REPLAY_PATH) -> frozenset[str]:
    """Run the sample with the real detector and write the replay file.

    Output: the body names that were used.
    Raises:  AssertionError for a request with no body, or a body never used.
    """

    client = RecordingClient(packaged_bodies())
    with TemporaryDirectory() as temporary:
        env = make_env(
            Path(temporary),
            ai_client=client,
            detector=PresidioDetector(),
            detector_name=IDENTITY,
        )
        env = replace(env, input_classes=ai_input_classes())
        review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
        with open_engine(env) as engine:
            review_id = engine.store.list_reviews()[-1]
        type_one_party(env, review_id)
        privacy(env, review_id=review_id, confirm=True)
        send(env, review_id=review_id)
    unused = client.unused()
    if unused:
        raise AssertionError(f"bodies never used: {sorted(unused)}")
    write_replay(client.replay(), output_path)
    return client.used()


if __name__ == "__main__":
    record_packaged()
