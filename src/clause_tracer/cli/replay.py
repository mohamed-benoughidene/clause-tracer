"""Replay the saved replies of a run through the current code (S10-M8-T8).

`python -m clause_tracer.cli.replay --review ID` runs the sent steps of one
review again on an in-memory copy of its raw records and playbook, with a
`ReplayAiClient` that answers from the saved AI records. It never reaches the
network, uses no key and writes nothing to the engine's store (D8). It prints
position ids and label words only: never contract text, AI text or names.
"""

import argparse
import dataclasses
import sys
from collections.abc import Sequence

from clause_tracer.cli._wiring import build_tool_env
from clause_tracer.cli.commands import sent_steps_for
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.labels import compare, stored_labels
from clause_tracer.cli.runner import run_sent_review
from clause_tracer.core import (
    InMemoryReviewStore,
    RawKind,
    ReplayAiClient,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    ToolLabel,
)

SHA_MARKER = "sha256="


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ReplayResult:
    """The stored labels of a review before and after a replay."""

    old: tuple[ToolLabel, ...]
    new: tuple[ToolLabel, ...]


class _ReplayStopped(Exception):
    """The replay stopped before its run was ready; the line says where."""

    def __init__(self, *, step: str | None, request_sha256: str) -> None:
        super().__init__(step, request_sha256)
        self.step = step
        self.request_sha256 = request_sha256


def _request_sha256(error: BaseException | None) -> str:
    """The request hash of an unrecorded request, read from its message."""

    if error is None:
        return ""
    _before, marker, found = str(error).partition(SHA_MARKER)
    return found if marker else ""


def replay_labels(env: CliEnv, review_id: ReviewId) -> ReplayResult:
    """Run the saved replies of one review through the current code again.

    Input:   an environment, and the id of a review that ran before.
    Output:  the stored labels before the replay and after it.
    Raises:  ReviewNotFoundError when the review has no row; _ReplayStopped
        when a request has no saved reply.
    Effects: writes to an in-memory store only; the engine's store is read.
    """

    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        records = engine.store.load_records(review_id)
        playbook = engine.store.load_playbook(row.playbook_id)
        if playbook is None:
            raise ValueError("the review's playbook is missing")
        memory = InMemoryReviewStore()
        memory.create_review(dataclasses.replace(row, status=ReviewStatus.DRAFT))
        memory.set_status(review_id, ReviewStatus.RUNNING, row.last_change)
        for kind in RawKind:
            for raw in engine.store.load_raw(review_id, kind):
                memory.save_raw(raw)
        memory.save_playbook(playbook)
        client = ReplayAiClient(
            {record.request_sha256: record.reply for record in records if record.reply is not None}
        )
        deps = dataclasses.replace(engine.deps, store=memory, ai_client=client)
        flag = env.new_cancel_flag()
        result = run_sent_review(review_id, sent_steps_for(env, engine, row), deps, flag)
        if result.status is not ReviewStatus.READY_TO_CHECK:
            raise _ReplayStopped(
                step=result.step,
                request_sha256=_request_sha256(result.error),
            )
        new = stored_labels(memory, review_id)
        old = stored_labels(engine.store, review_id)
    if old is None or new is None:
        raise ValueError("the review holds no stored labels")
    return ReplayResult(old=old, new=new)


def main(argv: Sequence[str] | None = None, *, env: CliEnv | None = None) -> int:
    """Print the labels of one review before and after a replay, and return 0 or 2."""

    parser = argparse.ArgumentParser(
        prog="python -m clause_tracer.cli.replay",
        description="Replay the saved replies of one review through the current code.",
    )
    parser.add_argument("--review", required=True, metavar="ID")
    args = parser.parse_args(argv)
    chosen = env or build_tool_env()
    try:
        result = replay_labels(chosen, ReviewId(args.review))
    except _ReplayStopped as stopped:
        print(
            f"replay stopped: step {stopped.step or ''}, request {stopped.request_sha256}",
            file=chosen.stdout,
        )
        return 2
    rows = compare(result.old, result.new)
    changed = 0
    for position_id, old_level, new_level, _passes in rows:
        print(f"{position_id} {old_level} {new_level}", file=chosen.stdout)
        if old_level != new_level:
            changed += 1
    print(f"changed {changed}", file=chosen.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
