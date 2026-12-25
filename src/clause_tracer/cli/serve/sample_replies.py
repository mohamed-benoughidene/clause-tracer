"""The saved replies of the Spec 14.5 sample review (S12A-M3-T6).

Input:   none.
Output:  the recordings, keyed by request hash.
Effects: reads the replay fixture.
"""

import json
from decimal import Decimal
from pathlib import Path

from clause_tracer.core import AiReply, Usage

ROOT = Path(__file__).resolve().parents[4]
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"
PACKAGED_REPLAY = ROOT / "tests" / "fixtures" / "packaged" / "replay.json"


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="m1",
        provider_used="recorded",
        usage=Usage(input_tokens=0, cached_input_tokens=0, output_tokens=0, cost_usd=Decimal(0)),
        generation_id="recorded",
    )


def sample_recordings(path: Path = REPLAY) -> dict[str, AiReply]:
    """The recordings of the sample review.

    `REPLAY` fits the fake detector of the tests, `PACKAGED_REPLAY` the real one.
    """

    recordings: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return {key: _reply(text) for key, text in recordings.items()}
