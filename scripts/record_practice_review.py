"""Write the ready-made results of the practice review (S12C-M6-T1).

Run: `.venv/bin/uv run python scripts/record_practice_review.py`

The practice review is the sample contract with another § 11.1, in
`src/clause_tracer/cli/practice_review/contract.txt`. The command runs it through
`review`, `privacy --confirm` and `send` with the real detector and with hand-written
replies, then writes the saved records to `practice_review/results.json`. One reply is
wrong on purpose: `tests/fixtures/practice/bodies/judge__10__1.json` calls an unlimited
liability "preferred". The code that picks labels is the normal code.

No AI call is made and nothing costs money. A change of a step or of a prompt changes the
records, so run the command again.
"""

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from record_packaged_replies import packaged_bodies
from record_stage8_fixtures import ROOT, RecordingClient, load_bodies

from clause_tracer.adapters.presidio import IDENTITY, PresidioDetector
from clause_tracer.cli.commands import privacy, review, save_parties, send, sent_steps_for
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.pipeline import ai_input_classes
from clause_tracer.cli.practice import CONTRACT_PATH, RESULTS_PATH, results_file_bytes
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import Party

PRACTICE_BODIES_DIR = ROOT / "tests" / "fixtures" / "practice" / "bodies"
PARTY = Party(name="Karim Benali", address="27 Rue Didouche Mourad, Algiers 16000", yours=True)


def practice_bodies() -> dict[str, str]:
    """The replies of the packaged-app tests, with those of the practice review in their place."""

    return {**packaged_bodies(), **load_bodies(PRACTICE_BODIES_DIR)}


def record_practice(
    output_path: Path = RESULTS_PATH, bodies: Mapping[str, str] | None = None
) -> None:
    """Run the practice contract and write its results.

    Raises:  AssertionError for a request with no body, or a body never used.
    """

    client = RecordingClient(practice_bodies() if bodies is None else bodies)
    with TemporaryDirectory() as temporary:
        env = make_env(
            Path(temporary),
            ai_client=client,
            detector=PresidioDetector(),
            detector_name=IDENTITY,
        )
        env = replace(env, input_classes=ai_input_classes())
        review(env, input_path=CONTRACT_PATH, playbook_path=None)
        with open_engine(env) as engine:
            review_id = engine.store.list_reviews()[-1]
            save_parties(env, engine, review_id, (PARTY,))
        privacy(env, review_id=review_id, confirm=True)
        send(env, review_id=review_id)
        with open_engine(env) as engine:
            row = engine.store.load_review(review_id)
            assert row is not None
            steps = sent_steps_for(env, engine, row)
            output_path.write_bytes(results_file_bytes(engine.store, review_id, steps))
    unused = client.unused()
    if unused:
        raise AssertionError(f"bodies never used: {sorted(unused)}")


if __name__ == "__main__":
    record_practice()
