"""A free report of the saved calls of one review (S10-M7-T1).

`python -m clause_tracer.cli.cache_report --review ID` reads the AI records of
one review and prints one line for each saved call that has a reply, then one
count line. The line shows the provider, the input and cached tokens, and
whether the request asked the AI service to cache a part. It is read-only and
sends nothing, so a cache miss can be read without a paid run. The records are
read as they are (D8: save the AI's exact reply).
"""

import argparse
import sys
from collections.abc import Sequence

from clause_tracer.cli._wiring import build_tool_env
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.core import AiRecord, AiReply, ReviewId, cache_key


def _is_marked(record: AiRecord) -> bool:
    """True when the request asks the AI service to cache a part."""

    return cache_key(record.request.messages) is not None


def _call_line(record: AiRecord, reply: AiReply) -> str:
    """One line for one saved call that has a reply."""

    marked = "yes" if _is_marked(record) else "no"
    return (
        f"{record.request.step} {reply.provider_used} "
        f"input={reply.usage.input_tokens} cached={reply.usage.cached_input_tokens} "
        f"marked={marked}"
    )


def cache_lines(records: Sequence[AiRecord]) -> tuple[str, ...]:
    """One line for each record with a reply, then the count line.

    Input:   the saved AI records of one review, in saved order.
    Output:  the call lines and the last line `calls {n}, marked {m}, cached {c}`.
    Effects: none.
    """

    answered: list[tuple[AiRecord, AiReply]] = []
    for record in records:
        if record.reply is not None:
            answered.append((record, record.reply))
    lines = [_call_line(record, reply) for record, reply in answered]
    marked = sum(1 for record, _ in answered if _is_marked(record))
    cached = sum(1 for _, reply in answered if reply.usage.cached_input_tokens > 0)
    lines.append(f"calls {len(answered)}, marked {marked}, cached {cached}")
    return tuple(lines)


def main(argv: Sequence[str] | None = None, *, env: CliEnv | None = None) -> int:
    """Print the saved calls of one review, and return 0 or 2."""

    args = _parser().parse_args(argv)
    chosen = env or build_tool_env()
    with open_engine(chosen) as engine:
        records = engine.store.load_records(ReviewId(args.review))
        if not any(record.reply is not None for record in records):
            print(f"not ready {args.review}", file=chosen.stdout)
            return 2
        for line in cache_lines(records):
            print(line, file=chosen.stdout)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m clause_tracer.cli.cache_report",
        description="Show the saved calls of one review and their cache use.",
    )
    parser.add_argument("--review", required=True, metavar="ID")
    return parser


if __name__ == "__main__":
    sys.exit(main())
