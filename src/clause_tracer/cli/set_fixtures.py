"""Save the real replies of one review as contract test cases (S10-M3-T1).

`python -m clause_tracer.cli.set_fixtures --review ID [--out PATH] [--count-only]`
reads the AI records of one review, keeps the first reply of each step and
writes them in the shape of the OpenRouter contract suite. It refuses a review
that is not the public sample, and a reply that holds a party name or address,
so a private contract never reaches this repository (D1, D4).
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final, TextIO

from clause_tracer.adapters.openrouter import reply_is_cut_off
from clause_tracer.adapters.storage.codec import decode
from clause_tracer.checking.replies import ClausePassReply
from clause_tracer.checking.reply_parser import ReplyRefused, parse_reply
from clause_tracer.cli._wiring import build_tool_env
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.set_files import call_key_of, redaction_kind
from clause_tracer.core import AiRecord, Document, Party, RawKind, ReviewId, ReviewStore

PUBLIC_SAMPLE_TEXTS: Final[frozenset[str]] = frozenset(
    {
        # The PDF without the hidden line, the .txt, the .pdf and the .docx sample,
        # read with read_file_in_child on 13 Dec 2026.
        "e9780e0843e00afb1169c433853d4339d89d4cd7f26e94c2e3e65a95952dc5da",
        "587ff8bcf8116bf4ef7855d7bee25caff597d20a2859e727199fedde8e82d617",
        "b19c2abd3db02880fb58fb38d44f3accee2c6e5ea81ebc54689062cbca45f342",
        "7116f99b0563a29c8d8366c465f732fce90e8ee53adeee83f4d4c5368d89b010",
    }
)
WHY: Final = "A real reply to the public sample, with the model's own reasoning."


def real_case(record: AiRecord) -> dict[str, object]:
    """One AI record as one case of the contract suite.

    Input:   one AI record.
    Output:  a case dict, with its single exchange and the expected reply.
    Raises:  ValueError("no reply") when the record holds no reply.
    Effects: none.
    """

    reply = record.reply
    if reply is None:
        raise ValueError("no reply")
    cost = reply.usage.cost_usd
    return {
        "id": "real_" + record.request.step,
        "source": "recorded",
        "why": WHY,
        "request": "cached_private",
        "exchanges": [
            {
                "status": 200,
                "headers": {},
                "body": reply.raw_body.decode("utf-8"),
            }
        ],
        "expect": {
            "reply": {
                "text": reply.text,
                "model_used": reply.model_used,
                "provider_used": reply.provider_used,
                "generation_id": reply.generation_id,
                "input_tokens": reply.usage.input_tokens,
                "cached_input_tokens": reply.usage.cached_input_tokens,
                "output_tokens": reply.usage.output_tokens,
                "cost_usd": None if cost is None else str(cost),
            }
        },
        "requests": 1,
    }


def _first_for_each_step(records: Sequence[AiRecord]) -> tuple[AiRecord, ...]:
    """The first record with a usable reply and no error, for each step, in saved order.

    A reply cut at the token limit is skipped: the runner asked it again with a
    larger limit, and the case must hold the good reply (S10-M6-T2).
    """

    seen: set[str] = set()
    taken: list[AiRecord] = []
    for record in records:
        step = record.request.step
        reply = record.reply
        if step in seen or reply is None or record.error_code is not None:
            continue
        if reply_is_cut_off(reply):
            continue
        seen.add(step)
        taken.append(record)
    return tuple(taken)


def _failed_groups(records: Sequence[AiRecord]) -> int:
    """The match_clause call keys whose last record is failed or unreadable."""

    last: dict[str, AiRecord] = {}
    for record in records:
        if record.request.step == "match_clause":
            last[call_key_of(record.request)] = record
    failed = 0
    for record in last.values():
        reply = record.reply
        refused = reply is not None and isinstance(
            parse_reply(ClausePassReply, reply.text), ReplyRefused
        )
        if record.error_code is not None or reply is None or refused:
            failed += 1
    return failed


def _count_line(records: Sequence[AiRecord]) -> str:
    """The one line: calls, output tokens, largest and failed groups."""

    output_tokens: list[int] = []
    for record in records:
        if record.reply is not None:
            output_tokens.append(record.reply.usage.output_tokens)
    return (
        f"calls {len(output_tokens)}, output tokens {sum(output_tokens)}, "
        f"largest {max(output_tokens)}, failed groups {_failed_groups(records)}"
    )


def _latest_document(store: ReviewStore, review_id: ReviewId) -> Document | None:
    """The latest derived read record of the review, decoded, or None."""

    record = store.load_latest_derived(review_id, "read")
    if record is None:
        return None
    return decode(record.output, Document, part="derived")


def _is_public_sample(store: ReviewStore, review_id: ReviewId) -> bool:
    """True when the review's text is one of the public sample texts."""

    document = _latest_document(store, review_id)
    if document is None:
        return False
    digest = hashlib.sha256(document.text.encode("utf-8")).hexdigest()
    return digest in PUBLIC_SAMPLE_TEXTS


def _party_secrets(store: ReviewStore, review_id: ReviewId) -> tuple[str, ...]:
    """Every name and address of the latest saved party details."""

    saved = store.load_raw(review_id, RawKind.PARTY_DETAILS)
    if not saved:
        return ()
    parties = decode(saved[-1].payload, tuple[Party, ...], part="party_details")
    found: list[str] = []
    for party in parties:
        found.append(party.name)
        if party.address is not None:
            found.append(party.address)
    return tuple(found)


def _redaction(store: ReviewStore, review_id: ReviewId, records: Sequence[AiRecord]) -> str | None:
    """The kind of the first personal or secret item in the taken replies, or None."""

    secrets = _party_secrets(store, review_id)
    for record in records:
        reply = record.reply
        if reply is None:
            continue
        kind = redaction_kind(reply.raw_body.decode("utf-8"), secrets)
        if kind is not None:
            return kind
    return None


def _run(
    store: ReviewStore,
    review_id: ReviewId,
    out: Path | None,
    *,
    count_only: bool,
    stdout: TextIO,
) -> int:
    """Read the review's records, and write the cases unless it is only a count."""

    records = store.load_records(review_id)
    if not any(record.reply is not None for record in records):
        print(f"not ready {review_id}", file=stdout)
        return 2
    taken = _first_for_each_step(records)
    line = _count_line(records)
    if count_only:
        print(line, file=stdout)
        return 0
    if not _is_public_sample(store, review_id):
        print("not the public sample", file=stdout)
        return 1
    kind = _redaction(store, review_id, taken)
    if kind is not None:
        print(f"redaction: {kind}", file=stdout)
        return 1
    cases = [real_case(record) for record in taken]
    assert out is not None
    out.write_text(json.dumps(cases, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(line, file=stdout)
    return 0


def main(argv: Sequence[str] | None = None, *, env: CliEnv | None = None) -> int:
    """Save one review's real replies as cases, or count them, and return 0, 1 or 2."""

    args = _parser().parse_args(argv)
    out: Path | None = args.out
    count_only: bool = args.count_only
    if out is None and not count_only:
        return 2
    chosen = env or build_tool_env()
    with open_engine(chosen) as engine:
        return _run(
            engine.store,
            ReviewId(args.review),
            out,
            count_only=count_only,
            stdout=chosen.stdout,
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m clause_tracer.cli.set_fixtures",
        description="Save the real replies of one review as contract test cases.",
    )
    parser.add_argument("--review", required=True, metavar="ID")
    parser.add_argument("--out", default=None, type=Path, metavar="PATH")
    parser.add_argument("--count-only", action="store_true")
    return parser


if __name__ == "__main__":
    sys.exit(main())
