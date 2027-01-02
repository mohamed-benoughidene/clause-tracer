"""Matching: the three searches, the pair check and each position's result (S8-M4-T6).

The position pass asks the AI once for each position, the clause pass asks it
once for each batch of clauses, and the word list is code. A clause named by
both AI passes is agreed; every other candidate gets the pair check. Replies
are untrusted: unknown ids are dropped and counted, and a broken reply is
asked once more with a note that names the problem (Spec 6.2, D4). A failed
call becomes CallFailed, never "nothing found" (ADR 0012).
"""

import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel

from clause_tracer.checking.match_logic import decide_position, join_searches
from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.prompts import Prompt, load_prompt
from clause_tracer.checking.replies import (
    ClausePassReply,
    PairReply,
    PositionPassReply,
    bare_id,
    clause_id_with_part,
)
from clause_tracer.checking.reply_parser import ReplyProblem, ReplyRefused, parse_reply
from clause_tracer.checking.requests import CallSettings, build_request
from clause_tracer.checking.word_search import WordList, word_hits
from clause_tracer.core import (
    AiClient,
    AiRequest,
    CallFailed,
    CallInputs,
    CancelCheck,
    ClauseId,
    Level,
    MatchFound,
    MatchOutcome,
    MatchUnconfirmed,
    ModelReplyInvalidError,
    NothingFound,
    Position,
    PositionId,
    PositionMatch,
    ReviewCancelled,
    WordsRule,
    fold_for_matching,
)

CLAUSE_BATCH_SIZE: Final[int] = 15  # [Assumption], revisited at the first paid run (D5)
MAX_TOKENS: Final[int] = 2000  # [Assumption]: a structured reply is short
LAW_CUES: Final[tuple[str, ...]] = (
    "governed by",
    "governing law",
    "laws of",
    "exclusive jurisdiction",
    "courts of",
)
POSITION_PASS: Final[str] = "position_pass"
CLAUSE_PASS: Final[str] = "clause_pass"
WORD_LIST: Final[str] = "word_list"
PAIR_RETRY_NOTE: Final[str] = "The first answer was no. Answer the question again."
BROKEN_REPLY_CODE: Final[str] = "model_reply_invalid"

MATCH_PROMPTS: Final[tuple[Prompt, ...]] = (
    load_prompt("match_position", 3),
    load_prompt("match_clause", 2),
    load_prompt("match_pair", 3),
    load_prompt("match_pair", 4),
)
MATCH_PROMPT_HASH: Final[str] = hashlib.sha256(
    "".join(prompt.sha256 for prompt in MATCH_PROMPTS).encode("ascii")
).hexdigest()


@dataclass(frozen=True, slots=True, kw_only=True)
class ClauseText:
    """One clause of the sent text, as the match prompts show it."""

    clause_id: ClauseId
    number: str
    heading: str
    text: str


def _clause_line(clause: ClauseText) -> str:
    """One clause as the prompts list it: `[id] number heading: text`."""

    label = " ".join(part for part in (clause.number, clause.heading) if part)
    if not label:
        return f"[{clause.clause_id}] {clause.text}"
    return f"[{clause.clause_id}] {label}: {clause.text}"


def _level_sentences(position: Position, hide: Callable[[str], str]) -> str:
    """The three level sentences of a words position, each through hide_names."""

    rule = position.rule
    if not isinstance(rule, WordsRule):
        return ""
    lines = (
        (Level.PREFERRED, rule.preferred),
        (Level.ACCEPTABLE, rule.acceptable),
        (Level.WALK_AWAY, rule.walk_away),
    )
    return "\n".join(f"{level.value}: {hide(text)}" for level, text in lines)


def _has_law_cue(text: str) -> bool:
    """True when the clause holds one of the governing-law cues, on the wide fold."""

    folded = fold_for_matching(text).text
    return any(cue in folded for cue in LAW_CUES)


def _known(ids: Sequence[str], known: frozenset[str]) -> tuple[tuple[str, ...], int]:
    """The ids that name something, and the count of those that do not."""

    kept = tuple(item for item in ids if item in known)
    return kept, len(ids) - len(kept)


def _ask[M: BaseModel](
    ai: AiClient,
    cancel: CancelCheck,
    *,
    model: type[M],
    build: Callable[[str | None], AiRequest],
    check: Callable[[M], str | None] | None = None,
) -> tuple[M | None, CallFailed | None]:
    """Send one request, retry it once, and give the value or the failure.

    A broken reply is asked again with the changed request that a note makes;
    the note is the ReplyProblem value, and nothing else. A model error twice,
    or a second broken reply, gives CallFailed with its code.
    """

    note: str | None = None
    for attempt in (1, 2):
        if cancel():
            raise ReviewCancelled({"step": "match"})
        request = build(note)
        try:
            reply = ai.complete(request)
        except ModelReplyInvalidError as error:
            if attempt == 2:
                return None, CallFailed(code=error.code)
            continue
        parsed = parse_reply(model, reply.text)
        if isinstance(parsed, ReplyRefused):
            if attempt == 2:
                return None, CallFailed(code=BROKEN_REPLY_CODE)
            note = parsed.problem.value
            continue
        problem = check(parsed.value) if check is not None else None
        if problem is not None:
            if attempt == 2:
                return None, CallFailed(code=BROKEN_REPLY_CODE)
            note = problem
            continue
        return parsed.value, None
    raise AssertionError("the retry loop returns")


def _position_pass(
    position: Position,
    *,
    clauses: Sequence[ClauseText],
    known_clauses: frozenset[str],
    hide: Callable[[str], str],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> tuple[tuple[ClauseId, ...] | None, int, CallFailed | None]:
    """Ask the AI which clauses concern one position."""

    prompt = MATCH_PROMPTS[0]

    def build(note: str | None) -> AiRequest:
        return build_request(
            prompt=prompt,
            slots={
                "placeholder_rule": PLACEHOLDER_RULE,
                "topic": hide(position.topic),
                "level_sentences": _level_sentences(position, hide),
                "clauses": "\n".join(_clause_line(clause) for clause in clauses),
            },
            inputs=CallInputs(call_key=str(position.id)),
            model=PositionPassReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )

    def check(reply: PositionPassReply) -> str | None:
        ids = [clause_id_with_part(item, known_clauses) for item in reply.clause_ids]
        every_id_dropped = bool(ids) and not _known(ids, known_clauses)[0]
        return ReplyProblem.WRONG_SHAPE.value if every_id_dropped else None

    value, failed = _ask(ai, cancel, model=PositionPassReply, build=build, check=check)
    if value is None:
        return None, 0, failed
    ids = list(dict.fromkeys(clause_id_with_part(item, known_clauses) for item in value.clause_ids))
    kept, dropped = _known(ids, known_clauses)
    return tuple(ClauseId(item) for item in kept), dropped, None


def _clause_pass(
    batch: Sequence[ClauseText],
    *,
    batch_number: int,
    positions: Sequence[Position],
    known_clauses: frozenset[str],
    known_positions: frozenset[str],
    hide: Callable[[str], str],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> tuple[
    tuple[tuple[ClauseId, tuple[PositionId, ...], bool], ...] | None,
    int,
    CallFailed | None,
]:
    """Ask the AI which positions each clause of one batch concerns."""

    prompt = MATCH_PROMPTS[1]

    def build(note: str | None) -> AiRequest:
        return build_request(
            prompt=prompt,
            slots={
                "placeholder_rule": PLACEHOLDER_RULE,
                "positions": "\n".join(
                    f"[{position.id}] {hide(position.topic)}" for position in positions
                ),
                "clauses": "\n".join(_clause_line(clause) for clause in batch),
            },
            inputs=CallInputs(call_key=f"batch{batch_number}"),
            model=ClausePassReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )

    def check(reply: ClausePassReply) -> str | None:
        every_item_dropped = bool(reply.clauses) and all(
            clause_id_with_part(item.clause_id, known_clauses) not in known_clauses
            for item in reply.clauses
        )
        return ReplyProblem.WRONG_SHAPE.value if every_item_dropped else None

    value, failed = _ask(ai, cancel, model=ClausePassReply, build=build, check=check)
    if value is None:
        return None, 0, failed
    items: list[tuple[ClauseId, tuple[PositionId, ...], bool]] = []
    dropped = 0
    for item in value.clauses:
        clause_id = clause_id_with_part(item.clause_id, known_clauses)
        if clause_id not in known_clauses:
            dropped += 1
            continue
        position_ids = [bare_id(one, known_positions) for one in item.position_ids]
        kept, lost = _known(position_ids, known_positions)
        dropped += lost
        items.append(
            (
                ClauseId(clause_id),
                tuple(PositionId(position_id) for position_id in kept),
                item.names_governing_law,
            )
        )
    return tuple(items), dropped, None


def _pair_check(
    position: Position,
    clause: ClauseText,
    *,
    version: int,
    note: str | None,
    hide: Callable[[str], str],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> tuple[bool | None, CallFailed | None]:
    """Ask the AI whether one clause concerns one position, and read the answer."""

    prompt = MATCH_PROMPTS[2] if version == 1 else MATCH_PROMPTS[3]

    def build(retry_note: str | None) -> AiRequest:
        note_for_request = retry_note if retry_note is not None else note
        return build_request(
            prompt=prompt,
            slots={
                "placeholder_rule": PLACEHOLDER_RULE,
                "topic": hide(position.topic),
                "clause": _clause_line(clause),
            },
            inputs=CallInputs(call_key=f"{position.id}__{clause.clause_id}"),
            model=PairReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note_for_request,
        )

    value, failed = _ask(ai, cancel, model=PairReply, build=build)
    if value is None:
        return None, failed
    return value.answer, None


def match_positions(
    *,
    positions: Sequence[Position],
    clauses: Sequence[ClauseText],
    word_lists: Mapping[PositionId, WordList],
    hide_names: Callable[[str], str],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
    batch_size: int = CLAUSE_BATCH_SIZE,
) -> MatchOutcome:
    """Match every position against the clauses, with the three searches and the pair check.

    Input:   the playbook positions, the clauses of the sent text, the word
             list of each position that has one, the known-name callable, the
             AI client, the call settings, the cancel check and the number of
             clauses that one clause-pass call holds.
    Output:  MatchOutcome: one result for each position in playbook order, the
             governing-law clauses in document order, and the count of unknown
             ids dropped from the replies.
    Raises:  ReviewCancelled when cancel() is true before a call; ValueError
             when batch_size is below 1.
    Effects: AI calls through `ai` (T2).
    """

    if batch_size < 1:
        raise ValueError("batch_size must be 1 or more")

    order = tuple(clause.clause_id for clause in clauses)
    known_clauses = frozenset(order)
    known_positions = frozenset(position.id for position in positions)
    by_clause = {clause.clause_id: clause for clause in clauses}
    dropped_total = 0
    failures: dict[PositionId, str] = {}
    results: dict[PositionId, MatchFound | NothingFound | MatchUnconfirmed] = {}

    named_by_position: dict[PositionId, set[ClauseId]] = {
        position.id: set() for position in positions
    }
    for position in positions:
        found, dropped, failed = _position_pass(
            position,
            clauses=clauses,
            known_clauses=known_clauses,
            hide=hide_names,
            ai=ai,
            settings=settings,
            cancel=cancel,
        )
        dropped_total += dropped
        if failed is not None:
            failures[position.id] = failed.code
        elif found is not None:
            named_by_position[position.id].update(found)

    named_by_clause: dict[PositionId, set[ClauseId]] = {
        position.id: set() for position in positions
    }
    law_by_ai: set[ClauseId] = set()
    batches = [clauses[start : start + batch_size] for start in range(0, len(clauses), batch_size)]
    for batch_number, batch in enumerate(batches, start=1):
        items, dropped, failed = _clause_pass(
            batch,
            batch_number=batch_number,
            positions=positions,
            known_clauses=known_clauses,
            known_positions=known_positions,
            hide=hide_names,
            ai=ai,
            settings=settings,
            cancel=cancel,
        )
        dropped_total += dropped
        if failed is not None:
            for position in positions:
                failures.setdefault(position.id, failed.code)
            continue
        if items is None:
            continue
        for clause_id, position_ids, names_governing_law in items:
            for position_id in position_ids:
                named_by_clause[position_id].add(clause_id)
            if names_governing_law:
                law_by_ai.add(clause_id)

    hits = word_hits(
        tuple((clause.clause_id, clause.text) for clause in clauses),
        word_lists,
    )
    governing_law = tuple(
        clause.clause_id
        for clause in clauses
        if clause.clause_id in law_by_ai and _has_law_cue(clause.text)
    )

    for position in positions:
        if position.id in failures:
            continue
        candidates = join_searches(
            tuple(named_by_position[position.id]),
            tuple(named_by_clause[position.id]),
            hits.get(position.id, ()),
            order=order,
        )
        answers: dict[ClauseId, tuple[bool, ...]] = {}
        pair_failed = False
        for clause_id in candidates.disputed:
            given: list[bool] = []
            answer, failed = _pair_check(
                position,
                by_clause[clause_id],
                version=1,
                note=None,
                hide=hide_names,
                ai=ai,
                settings=settings,
                cancel=cancel,
            )
            if failed is not None:
                failures[position.id] = failed.code
                pair_failed = True
                break
            if answer is None:
                raise AssertionError("a pair call without an answer or a failure")
            given.append(answer)
            if not answer:
                again, failed = _pair_check(
                    position,
                    by_clause[clause_id],
                    version=2,
                    note=PAIR_RETRY_NOTE,
                    hide=hide_names,
                    ai=ai,
                    settings=settings,
                    cancel=cancel,
                )
                if failed is not None:
                    failures[position.id] = failed.code
                    pair_failed = True
                    break
                if again is None:
                    raise AssertionError("a pair call without an answer or a failure")
                given.append(again)
            answers[clause_id] = tuple(given)
        if pair_failed:
            continue
        searches = [POSITION_PASS, CLAUSE_PASS]
        if position.id in word_lists:
            searches.append(WORD_LIST)
        results[position.id] = decide_position(
            position.id,
            agreed=candidates.agreed,
            answers=answers,
            searches=tuple(searches),
            order=order,
        )

    matches = tuple(
        PositionMatch(
            position_id=position.id,
            result=(
                CallFailed(code=failures[position.id])
                if position.id in failures
                else results[position.id]
            ),
        )
        for position in positions
    )
    return MatchOutcome(matches=matches, governing_law=governing_law, dropped_ids=dropped_total)
