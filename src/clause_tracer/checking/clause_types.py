"""Clause types, step 11: a type for each clause no position covers (S8-M6-T6).

The candidates are the clauses that no position matched, that are not the
governing-law clause and that hold text. They are sent in batches of 25.
The reply is untrusted (D4): a clause id outside the batch or a type outside
the owner's closed list is dropped and counted. A batch that fails twice
gives "Something else" for each of its clauses (ADR 0011).
"""

import hashlib
from collections.abc import Callable, Sequence
from typing import Final

from pydantic import BaseModel

from clause_tracer.checking.matching import ClauseText
from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.prompts import Prompt, load_prompt
from clause_tracer.checking.replies import (
    ClauseTypeReply,
    bare_clause_id,
)
from clause_tracer.checking.reply_parser import ReplyParsed, parse_reply
from clause_tracer.checking.requests import CallSettings, build_request
from clause_tracer.core import (
    AiClient,
    AiRequest,
    CallInputs,
    CancelCheck,
    ClauseId,
    ClauseTypes,
    ModelReplyInvalidError,
    NotCoveredClause,
    ReviewCancelled,
)

BATCH_SIZE: Final[int] = 25
MAX_TOKENS: Final[int] = 2000  # [Assumption]: a structured reply is short
SOMETHING_ELSE: Final[str] = "Something else"

type TypeEntry = tuple[str, str]

CLAUSE_TYPE_PROMPTS: Final[tuple[Prompt, ...]] = (load_prompt("clause_type", 1),)
CLAUSE_TYPE_PROMPT_HASH: Final[str] = hashlib.sha256(
    "".join(prompt.sha256 for prompt in CLAUSE_TYPE_PROMPTS).encode("ascii")
).hexdigest()


def _clause_line(clause: ClauseText, hide: Callable[[str], str]) -> str:
    """One clause as the prompt lists it: its id, its label, then its text."""

    label = " ".join(part for part in (clause.number, clause.heading) if part)
    head = f"[{clause.clause_id}] {label}" if label else f"[{clause.clause_id}]"
    if not clause.text:
        return hide(head)
    return f"{hide(head)}: {hide(clause.text)}"


def _type_list(types: Sequence[TypeEntry]) -> str:
    """The closed list, one line each as name: hint."""

    return "\n".join(f"{name}: {hint}" for name, hint in types)


def _ask[M: BaseModel](
    ai: AiClient,
    cancel: CancelCheck,
    *,
    model: type[M],
    build: Callable[[str | None], AiRequest],
) -> M | None:
    """Send one request and retry it once; None when both attempts fail."""

    note: str | None = None
    for attempt in (1, 2):
        if cancel():
            raise ReviewCancelled({"step": "types"})
        try:
            reply = ai.complete(build(note))
        except ModelReplyInvalidError:
            if attempt == 2:
                return None
            continue
        parsed = parse_reply(model, reply.text)
        if isinstance(parsed, ReplyParsed):
            return parsed.value
        if attempt == 2:
            return None
        note = parsed.problem.value
    raise AssertionError("the retry loop returns")


def _one_batch(
    batch: Sequence[ClauseText],
    *,
    batch_number: int,
    type_list: str,
    hide: Callable[[str], str],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> ClauseTypeReply | None:
    """Ask the AI for the type of each clause of one batch."""

    prompt = CLAUSE_TYPE_PROMPTS[0]

    def build(note: str | None) -> AiRequest:
        return build_request(
            prompt=prompt,
            slots={
                "placeholder_rule": PLACEHOLDER_RULE,
                "type_list": type_list,
                "clauses": "\n".join(_clause_line(clause, hide) for clause in batch),
            },
            inputs=CallInputs(call_key=f"batch{batch_number}"),
            model=ClauseTypeReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )

    return _ask(ai, cancel, model=ClauseTypeReply, build=build)


def _typed(
    reply: ClauseTypeReply,
    batch: Sequence[ClauseText],
    known_types: frozenset[str],
) -> tuple[tuple[NotCoveredClause, ...], int]:
    """The items of one reply that name a clause of the batch and a known type."""

    in_batch = {clause.clause_id for clause in batch}
    typed: set[ClauseId] = set()
    items: list[NotCoveredClause] = []
    dropped = 0
    for item in reply.items:
        clause_id = ClauseId(bare_clause_id(item.clause_id, in_batch))
        if clause_id not in in_batch or clause_id in typed:
            dropped += 1
            continue
        if item.type not in known_types:
            dropped += 1
            continue
        typed.add(clause_id)
        items.append(NotCoveredClause(clause_id=clause_id, clause_type=item.type))
    return tuple(items), dropped


def sort_not_covered(
    *,
    clauses: Sequence[ClauseText],
    matched: set[ClauseId],
    governing_law: Sequence[ClauseId],
    types: Sequence[TypeEntry],
    ai: AiClient,
    settings: CallSettings,
    hide_names: Callable[[str], str],
    cancel: CancelCheck,
) -> ClauseTypes:
    """Give a type to every clause that the playbook does not cover.

    Input:   the clauses of the sent text; the clause ids a position matched
             (confirmed or to read); the governing-law clause ids; the closed
             list as (name, hint); the AI client; the call settings; the
             known-name callable; the cancel check.
    Output:  ClauseTypes: one NotCoveredClause for each typed clause, in batch
             order, and the count of clause ids and type names dropped from
             the replies. A clause that the reply leaves out, or types
             with a name outside the list, gets "Something else". A batch that
             fails twice gives "Something else" for each of its clauses.
    Raises:  ReviewCancelled when cancel() is true before a call.
    Effects: AI calls through `ai` (T2).
    """

    law = set(governing_law)
    candidates = tuple(
        clause
        for clause in clauses
        if clause.clause_id not in matched and clause.clause_id not in law and clause.text.strip()
    )
    known_types = frozenset(name for name, _hint in types)
    type_list = _type_list(types)
    items: list[NotCoveredClause] = []
    dropped_total = 0
    for batch_number, start in enumerate(range(0, len(candidates), BATCH_SIZE), start=1):
        batch = candidates[start : start + BATCH_SIZE]
        reply = _one_batch(
            batch,
            batch_number=batch_number,
            type_list=type_list,
            hide=hide_names,
            ai=ai,
            settings=settings,
            cancel=cancel,
        )
        if reply is None:
            items.extend(
                NotCoveredClause(clause_id=clause.clause_id, clause_type=SOMETHING_ELSE)
                for clause in batch
            )
            continue
        typed, dropped = _typed(reply, batch, known_types)
        by_clause = {item.clause_id: item for item in typed}
        items.extend(
            by_clause.get(clause.clause_id)
            or NotCoveredClause(clause_id=clause.clause_id, clause_type=SOMETHING_ELSE)
            for clause in batch
        )
        dropped_total += dropped
    return ClauseTypes(items=tuple(items), dropped_ids=dropped_total)
