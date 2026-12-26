"""Compare the labels of two reviews (S9-M6-T8).

The tool reads the stored label inputs of a review, labels every position
again with `core.label_all`, and compares two reviews position by position.
It prints position ids and label words only: never contract text, AI text or
names. No command shows labels yet.
"""

import argparse
import sys
from collections.abc import Sequence

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli._wiring import build_tool_env
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.labelling import label_inputs
from clause_tracer.core import (
    Clause,
    Document,
    ExtractionOutcome,
    JudgeOutcome,
    Level,
    LinkMap,
    MatchOutcome,
    Playbook,
    PositionId,
    RawKind,
    ReviewId,
    ReviewStore,
    ToolLabel,
    label_all,
    unreadable_spans,
)


def _derived[T](store: ReviewStore, review_id: ReviewId, step: str, shape: type[T]) -> T | None:
    """The latest derived record of one step, decoded, or None."""

    record = store.load_latest_derived(review_id, step)
    if record is None:
        return None
    return decode(record.output, shape, part="derived")


def stored_labels(store: ReviewStore, review_id: ReviewId) -> tuple[ToolLabel, ...] | None:
    """Every label of a review, in playbook order, or None when a record is missing."""

    snapshots = store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
    if not snapshots:
        return None
    matches = _derived(store, review_id, "match", MatchOutcome)
    extraction = _derived(store, review_id, "extract", ExtractionOutcome)
    judged = _derived(store, review_id, "judge", JudgeOutcome)
    link_map = _derived(store, review_id, "links", LinkMap)
    clauses = _derived(store, review_id, "split", tuple[Clause, ...])
    document = _derived(store, review_id, "read", Document)
    if (
        matches is None
        or extraction is None
        or judged is None
        or link_map is None
        or clauses is None
        or document is None
    ):
        return None
    playbook = decode(snapshots[-1].payload, Playbook, part="playbook_snapshot")
    inputs = label_inputs(
        playbook=playbook,
        matches=matches,
        extraction=extraction,
        judged=judged,
        link_map=link_map,
        clauses=clauses,
    )
    return label_all(playbook, inputs, unreadable_spans(document))


def compare(
    clean: Sequence[ToolLabel], planted: Sequence[ToolLabel]
) -> tuple[tuple[PositionId, Level, Level, bool], ...]:
    """Compare two label lists, in the order of `clean`.

    A row passes when the two levels are equal or the planted level is
    `Level.UNSURE`.
    """

    return tuple(
        (
            clean_label.position_id,
            clean_label.level,
            planted_label.level,
            clean_label.level == planted_label.level or planted_label.level is Level.UNSURE,
        )
        for clean_label, planted_label in zip(clean, planted, strict=True)
    )


def main(argv: Sequence[str] | None = None, *, env: CliEnv | None = None) -> int:
    """Print one line for each position and return 0, 1 or 2."""

    parser = argparse.ArgumentParser(description="Compare the labels of two reviews.")
    parser.add_argument("--clean", required=True, metavar="ID")
    parser.add_argument("--planted", required=True, metavar="ID")
    args = parser.parse_args(argv)
    chosen = env or build_tool_env()
    with open_engine(chosen) as engine:
        clean = stored_labels(engine.store, ReviewId(args.clean))
        planted = stored_labels(engine.store, ReviewId(args.planted))
    for review_id, labels in ((args.clean, clean), (args.planted, planted)):
        if labels is None:
            print(f"not ready {review_id}", file=chosen.stdout)
            return 2
    assert clean is not None and planted is not None
    every_row_passes = True
    for position_id, clean_level, planted_level, passes in compare(clean, planted):
        if clean_level == planted_level:
            word = "same"
        elif passes:
            word = "unsure"
        else:
            word = "CHANGED"
        print(f"{position_id} {clean_level} {planted_level} {word}", file=chosen.stdout)
        if not passes:
            every_row_passes = False
    return 0 if every_row_passes else 1


if __name__ == "__main__":
    sys.exit(main())
