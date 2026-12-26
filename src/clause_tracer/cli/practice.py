"""The practice review: ready-made results of one public contract (S12C-M6-T1).

Input:   a review store and a clock's time.
Output:  the practice review, stored like any other review.
Raises:  `StorageCorruptError` for a results file that this version cannot read.
Effects: reads the results file, and writes one review. No AI call, no network.

One label in it is wrong on purpose (Spec 14.1, screen 1). The error is in the results
file, as a wrong reply of the AI would be: no code here or elsewhere sets a wrong label,
so no other review can get one. Contract adapted from Dominic Fallows, CC BY-SA 4.0.
"""

import json
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Final

from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.starter import STARTER_ID
from clause_tracer.cli.steps import StepSpec, input_hashes, input_key
from clause_tracer.core import (
    DerivedRecord,
    Level,
    PositionId,
    PrivacyMode,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    StorageCorruptError,
)

FOLDER: Final = Path(__file__).parent / "practice_review"
CONTRACT_PATH: Final = FOLDER / "contract.txt"
RESULTS_PATH: Final = FOLDER / "results.json"

PRACTICE_ID: Final = ReviewId("0" * 32)
PRACTICE_NAME: Final = "Practice review"
# The label that is wrong on purpose, and the level it should have.
PLANTED_POSITION: Final = PositionId("10")
PLANTED_SHOULD_BE: Final = Level.WALK_AWAY

_FORMAT: Final = 1
_OPEN_STATUSES: Final = (ReviewStatus.READY_TO_CHECK, ReviewStatus.DONE)


def is_practice(review_id: ReviewId) -> bool:
    """True for the one practice review. It never asks the AI anything."""

    return review_id == PRACTICE_ID


def refuse_practice(review_id: ReviewId) -> None:
    """Refuse, in words, an AI call for the practice review: it has no cost, with any key."""

    if is_practice(review_id):
        raise CommandRefused("practice_no_ai", {})


def results_file_bytes(store: ReviewStore, review_id: ReviewId, steps: Sequence[StepSpec]) -> bytes:
    """The records of one finished review as the results file, with no time and no record id.

    An AI step is saved under the key that names no model, so the results are found
    whatever models the user picks.
    """

    raw = {
        kind: tuple(record.payload for record in store.load_raw(review_id, kind))
        for kind in RawKind
    }
    outputs: dict[str, bytes] = {}
    derived = []
    for spec in steps:
        record = store.load_latest_derived(review_id, spec.name)
        if record is None:
            raise ValueError(f"the review has no {spec.name} record")
        derived.append(
            {
                "step": spec.name,
                "step_version": spec.version,
                "cache_key": input_key(spec, input_hashes(spec, raw, outputs)),
                "output": record.output.decode("utf-8"),
            }
        )
        outputs[spec.name] = record.output
    data = {
        "format": _FORMAT,
        "raw": [
            {"kind": kind.value, "payload": payload.decode("utf-8")}
            for kind, payloads in raw.items()
            for payload in payloads
        ],
        "derived": derived,
    }
    return (json.dumps(data, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def open_practice(
    store: ReviewStore, now: datetime, make_record_id: Callable[[], RecordId]
) -> ReviewId:
    """The practice review, made from the results file when it is not in the store.

    A practice review that was not saved to its end is made again. One that the user
    has worked on stays as it is.
    """

    row = store.load_review(PRACTICE_ID)
    if row is not None:
        if row.status in _OPEN_STATUSES:
            return PRACTICE_ID
        store.delete_review(PRACTICE_ID)
    data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    if data["format"] != _FORMAT:
        raise StorageCorruptError({"part": "practice_review"})
    store.create_review(
        ReviewRow(
            review_id=PRACTICE_ID,
            schema_version=1,
            name=PRACTICE_NAME,
            status=ReviewStatus.DRAFT,
            playbook_id=STARTER_ID,
            privacy_mode=PrivacyMode.ON,
            created_at=now,
            last_change=now,
        )
    )
    for one in data["raw"]:
        store.save_raw(
            RawRecord(
                record_id=make_record_id(),
                schema_version=1,
                review_id=PRACTICE_ID,
                kind=RawKind(one["kind"]),
                payload=one["payload"].encode("utf-8"),
                saved_at=now,
            )
        )
    for one in data["derived"]:
        store.save_derived(
            DerivedRecord(
                record_id=make_record_id(),
                schema_version=1,
                review_id=PRACTICE_ID,
                step=one["step"],
                step_version=one["step_version"],
                cache_key=one["cache_key"],
                output=one["output"].encode("utf-8"),
                finished_at=now,
            )
        )
    store.set_status(PRACTICE_ID, ReviewStatus.RUNNING, now)
    store.set_status(PRACTICE_ID, ReviewStatus.READY_TO_CHECK, now)
    return PRACTICE_ID
