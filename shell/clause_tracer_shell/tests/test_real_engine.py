"""Tests of the shell against the real engine, over pipes, on saved replies."""

import time
import uuid
from collections.abc import Mapping
from pathlib import Path

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from clause_tracer_shell.client import EngineClient
from clause_tracer_shell.tests.real_engine import real_engine_command

JOURNEY_SECONDS = 120.0


def test_real_engine_says_hello(tmp_path: Path) -> None:
    command, env = real_engine_command(tmp_path)
    client = EngineClient(command, env)
    try:
        result = client.start("t")
    finally:
        client.close()

    assert result["store"] in ("created", "ready")


def test_real_engine_runs_a_review_on_saved_replies(tmp_path: Path) -> None:
    command, env = real_engine_command(tmp_path)
    client = EngineClient(command, env)
    client.start("t")
    try:
        review_id = uuid.uuid4().hex
        contract = tmp_path / "contract.txt"
        contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
        client.call("create_draft", {"review_id": review_id, "path": str(contract)})
        client.call(
            "update_draft",
            {
                "review_id": review_id,
                "parties": [{"name": "Zebulon Quillfeather", "address": None, "yours": True}],
                "confirm": True,
            },
        )
        client.call("start_review", {"review_id": review_id})

        after = 0
        seen: list[Mapping[str, object]] = []
        deadline = time.monotonic() + JOURNEY_SECONDS
        while not any(event.get("event") == "review_ready" for event in seen):
            assert time.monotonic() < deadline, f"no review_ready event; saw {seen}"
            events, after = client.events_after(after, 60)
            seen.extend(events)
    finally:
        client.close()

    assert seen[-1]["event"] == "review_ready"
