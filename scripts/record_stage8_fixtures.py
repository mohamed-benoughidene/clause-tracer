"""Write the stage 8 replay file from the hand-written reply bodies (S8-M7-T6).

Run: `.venv/bin/uv run python scripts/record_stage8_fixtures.py`

The bodies live in `tests/fixtures/stage8/bodies/`, one file for each AI call:
`<step>__<key>__<attempt>.json`. The key is the position id, `batch<n>`,
`<position_id>__<clause_id>` or `law`. The command runs the sample contract
through `review`, `privacy --confirm` and `send` with a recording client that
answers each request from its body, then writes `tests/fixtures/stage8/replay.json`
(sorted keys, two-space indent), a map from each request's sha256 to its reply
text. No AI call is made and nothing costs money.

A prompt change changes the request hashes, so run the command again. The
bodies do not change, and neither does the owner's expected table.
"""

import json
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from clause_tracer.cli.commands import privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.core import AiReply, AiRequest, CallInputs, Usage, request_sha256

ROOT = Path(__file__).resolve().parents[1]
BODIES_DIR = ROOT / "tests" / "fixtures" / "stage8" / "bodies"
REPLAY_PATH = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"
SAMPLE_CONTRACT = ROOT / "src" / "clause_tracer" / "ingest" / "samples" / "developer-agreement.txt"
STARTER_PLAYBOOK = ROOT / "src" / "clause_tracer" / "cli" / "starters" / "freelancer-v1.ctplaybook"


def load_bodies(directory: Path) -> dict[str, str]:
    """Every body file, by its name without the extension."""

    return {
        path.stem: path.read_text(encoding="utf-8") for path in sorted(directory.glob("*.json"))
    }


class RecordingClient:
    """An AI client that answers from the bodies and keeps each request's reply."""

    def __init__(self, bodies: Mapping[str, str]) -> None:
        self._bodies = dict(bodies)
        self._counts: dict[tuple[str, str], int] = {}
        self._used: set[str] = set()
        self._recordings: dict[str, str] = {}

    def complete(self, request: AiRequest) -> AiReply:
        call_key = getattr(request.inputs, "call_key", "")
        pair = (request.step, call_key)
        attempt = self._counts.get(pair, 0) + 1
        self._counts[pair] = attempt
        name = f"{request.step}__{call_key}__{attempt}"
        text = self._bodies.get(name)
        if text is None:
            raise AssertionError(f"no body for the request: {name}.json")
        self._used.add(name)
        self._recordings[request_sha256(request)] = text
        return AiReply(
            raw_body=text.encode(),
            text=text,
            model_used=request.model,
            provider_used="recorded",
            usage=Usage(
                input_tokens=0,
                cached_input_tokens=0,
                output_tokens=0,
                cost_usd=Decimal(0),
            ),
            generation_id=f"recorded-{len(self._recordings)}",
        )

    def unused(self) -> frozenset[str]:
        """The body names that no request asked for."""

        return frozenset(self._bodies) - self._used

    def used(self) -> frozenset[str]:
        """The body names that a request asked for."""

        return frozenset(self._used)

    def replay(self) -> dict[str, str]:
        """The reply text of each request hash."""

        return dict(self._recordings)


def write_replay(replay: Mapping[str, str], output_path: Path) -> None:
    """Write a replay file: sorted keys, two-space indent, one newline at the end."""

    output_path.write_text(
        json.dumps(replay, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def record(bodies_dir: Path = BODIES_DIR, output_path: Path = REPLAY_PATH) -> frozenset[str]:
    """Run the sample through the pipeline and write the replay file.

    Output: the body names that were used.
    Raises:  AssertionError for a request with no body, or a body never used.
    """

    client = RecordingClient(load_bodies(bodies_dir))
    with TemporaryDirectory() as temporary:
        env = make_env(Path(temporary), ai_client=client)
        # The stored AI record is read back during the run, so its step's input
        # shape must be known here. The app itself does not register CallInputs
        # in stage 8; the recorder's own environment does.
        input_classes = {
            step: CallInputs
            for step in (
                "match_position",
                "match_clause",
                "match_pair",
                "extract",
                "governing_law",
                "judge",
                "words_text",
                "vague_text",
                "clause_type",
            )
        }
        env = replace(env, input_classes=input_classes)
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


def main() -> None:
    """Write the replay file of the default paths."""

    used = record()
    print(f"wrote {REPLAY_PATH} from {len(used)} bodies")


if __name__ == "__main__":
    main()
