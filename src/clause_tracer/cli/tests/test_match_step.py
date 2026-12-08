"""The match step: its output and its word lists (S8-M4-T6)."""

import dataclasses
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.checking.word_search import WordList
from clause_tracer.cli.pipeline import NoDetector, draft_steps, sent_steps
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.tests.steps_for_tests import (
    NOW,
    CountingClient,
    make_deps,
    make_row,
    never_cancelled,
)
from clause_tracer.core import (
    ClauseId,
    InMemoryReviewStore,
    MatchFound,
    MatchOutcome,
    NothingFound,
    Position,
    PositionId,
    PositionMatch,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
)
from clause_tracer.ingest import read_file

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
REVIEW = ReviewId("review-1")


def test_the_step_output_round_trips() -> None:
    outcome = MatchOutcome(
        matches=(
            PositionMatch(
                position_id=PositionId("1"),
                result=MatchFound(
                    position_id=PositionId("1"),
                    clause_ids=(ClauseId("c1"),),
                ),
            ),
        ),
        governing_law=(ClauseId("c2"),),
        dropped_ids=1,
    )
    assert decode(encode(outcome), MatchOutcome, part="match") == outcome


def test_an_edited_starter_position_gets_no_word_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Mapping[PositionId, WordList]] = []

    def recorder(**kwargs: Any) -> MatchOutcome:
        positions = cast(tuple[Position, ...], kwargs["positions"])
        seen.append(cast(Mapping[PositionId, WordList], kwargs["word_lists"]))
        return MatchOutcome(
            matches=tuple(
                PositionMatch(
                    position_id=position.id,
                    result=NothingFound(
                        position_id=position.id,
                        searches=("position_pass", "clause_pass"),
                    ),
                )
                for position in positions
            ),
            governing_law=(),
            dropped_ids=0,
        )

    monkeypatch.setattr("clause_tracer.cli.pipeline.match_positions", recorder)

    starter = load_starter()
    edited = dataclasses.replace(
        starter,
        positions=tuple(
            dataclasses.replace(position, topic=position.topic + " (edited)")
            if position.id == PositionId("1")
            else position
            for position in starter.positions
        ),
    )
    store = InMemoryReviewStore()
    store.create_review(make_row(str(REVIEW), name="developer-agreement.txt"))
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-1"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.SOURCE_FILE,
            payload=SAMPLE_CONTRACT.read_bytes(),
            saved_at=NOW,
        )
    )
    deps = make_deps(store, ai_client=CountingClient())
    outputs = run_steps(
        REVIEW,
        draft_steps(
            source_name="developer-agreement.txt",
            reader=read_file,
            detector=NoDetector(),
        ),
        deps,
        never_cancelled,
    )
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-confirmed"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.CONFIRMED_PLACEHOLDERS,
            payload=encode(outputs["group"]),
            saved_at=NOW,
        )
    )
    store.save_raw(
        RawRecord(
            record_id=RecordId("raw-snapshot"),
            schema_version=1,
            review_id=REVIEW,
            kind=RawKind.PLAYBOOK_SNAPSHOT,
            payload=encode(edited),
            saved_at=NOW,
        )
    )
    run_steps(
        REVIEW,
        sent_steps(
            source_name="developer-agreement.txt",
            reader=read_file,
            detector=NoDetector(),
        ),
        deps,
        never_cancelled,
    )
    assert len(seen) == 1
    assert PositionId("1") not in seen[0]
    assert PositionId("2") in seen[0]
