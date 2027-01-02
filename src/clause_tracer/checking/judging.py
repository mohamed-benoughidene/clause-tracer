"""Judging, step 9: the level of each matched words position (S8-M6-T4).

One call for each words position that matching found, over its matched
clauses, with the three level sentences of the playbook. A reply is
untrusted (D4): its ids and its level word are checked, and its quote is
checked by code. A broken reply or a failed quote check is asked once more
with a note. A call that fails twice leaves its position in
`failed_positions`, never an empty judgement that reads as missing
(ADR 0012).
"""

import hashlib
from collections.abc import Callable, Mapping, Sequence
from typing import Final

from pydantic import BaseModel

from clause_tracer.checking.evidence import build_evidence
from clause_tracer.checking.matching import ClauseText
from clause_tracer.checking.prompt_rules import (
    PLACEHOLDER_RULE,
    SIDE_WHEN_EMPTY,
    help_line,
    user_line,
)
from clause_tracer.checking.prompts import Prompt, load_prompt
from clause_tracer.checking.replies import (
    JudgeItem,
    JudgeReply,
    bare_id,
)
from clause_tracer.checking.reply_parser import ReplyParsed, parse_reply
from clause_tracer.checking.requests import CallSettings, build_request
from clause_tracer.checking.sent_text import SentText
from clause_tracer.core import (
    AiClient,
    AiRequest,
    CallInputs,
    CancelCheck,
    Clause,
    ClauseId,
    Document,
    Evidence,
    JudgedLevel,
    JudgeOutcome,
    Level,
    MatchFound,
    MatchOutcome,
    ModelReplyInvalidError,
    Position,
    PositionId,
    PositionType,
    ReviewCancelled,
    SentenceId,
    Span,
    WordsRule,
)

MAX_TOKENS: Final[int] = 2000  # [Assumption]: a structured reply is short

JUDGE_PROMPTS: Final[tuple[Prompt, ...]] = (load_prompt("judge", 3),)
JUDGE_PROMPT_HASH: Final[str] = hashlib.sha256(
    "".join(prompt.sha256 for prompt in JUDGE_PROMPTS).encode("ascii")
).hexdigest()


def _clause_lines(
    clause: Clause,
    sent_text: str,
    sentence_spans: Mapping[SentenceId, Span],
) -> str:
    """One clause as the prompt lists it: its id, then each sentence with its id."""

    label = " ".join(part for part in (clause.number, clause.heading) if part)
    head = f"[{clause.id}] {label}" if label else f"[{clause.id}]"
    lines = [head]
    for sentence in clause.sentences:
        span = sentence_spans.get(sentence.id)
        if span is None:
            continue
        lines.append(f"{sentence.id}: {sent_text[span.start : span.end]}")
    return "\n".join(lines)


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


def _retry_note(clause: Clause) -> str:
    number = clause.number or str(clause.id)
    return (
        f"Clause {number}: your quote was not confirmed inside the cited sentences. "
        "Copy the wording exactly from those sentences, or give no level."
    )


def _ask[M: BaseModel](
    *,
    ai: AiClient,
    cancel: CancelCheck,
    model: type[M],
    build: Callable[[str | None], AiRequest],
    attempts: int = 2,
) -> tuple[M | None, bool]:
    """Send one request, retry a broken reply once; any other model error goes up.

    Output: the parsed value, or None, and True when the call failed.
    """

    note: str | None = None
    for attempt in range(1, attempts + 1):
        if cancel():
            raise ReviewCancelled({"step": "judge"})
        try:
            reply = ai.complete(build(note))
        except ModelReplyInvalidError:
            if attempt == attempts:
                return None, True
            continue
        parsed = parse_reply(model, reply.text)
        if isinstance(parsed, ReplyParsed):
            return parsed.value, False
        if attempt == attempts:
            return None, True
        note = parsed.problem.value
    raise AssertionError("the retry loop returns")


def _quote_in_another_clause(
    item: JudgeItem,
    named: Clause,
    clauses: Sequence[Clause],
    *,
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
) -> Evidence | None:
    """The evidence of a quote that stands in the one other clause the item cites.

    Input:   the item of the reply; the clause it names; the clauses of this
             request; the sent text, its sentence spans, the map to the
             original file and the document (as build_evidence takes them).
    Output:  the Evidence, placed in that other clause, when the item cites a
             sentence of the named clause and sentences of exactly one other
             clause of the request, and the quote is confirmed inside those
             sentences. Else None. No AI call (S10B-M4-T2).
    Raises:  nothing.
    Effects: none (T1).
    """

    cited = {SentenceId(sentence_id) for sentence_id in item.sentence_ids}
    names_own_sentence = any(sentence.id in cited for sentence in named.sentences)
    others = [
        clause
        for clause in clauses
        if clause.id != named.id and any(sentence.id in cited for sentence in clause.sentences)
    ]
    if not names_own_sentence or len(others) != 1:
        return None
    other = others[0]
    evidence, failed = build_evidence(
        clause=other,
        sentence_ids=[sentence.id for sentence in other.sentences if sentence.id in cited],
        quote=item.quote,
        sent=sent,
        sentence_spans=sentence_spans,
        map_to_original=map_to_original,
        document=document,
    )
    return None if failed else evidence


def _level_of(item: JudgeItem) -> Level | None:
    """The item's level when it is one of the four words, else None."""

    try:
        return Level(item.level)
    except ValueError:
        return None


def _one_position(
    position: Position,
    clauses: Sequence[Clause],
    *,
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
    hide_names: Callable[[str], str],
    side: str,
    help_text: str | None,
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> tuple[tuple[JudgedLevel, ...], bool, int]:
    """One judge call for one position, with its retry.

    Output: the judged levels, True when the call failed twice, and the
    count of unknown ids and bad level words dropped from the replies.
    """

    prompt = JUDGE_PROMPTS[0]
    by_id = {clause.id: clause for clause in clauses}
    slots = {
        "placeholder_rule": PLACEHOLDER_RULE,
        "user_line": user_line(hide_names(side)),
        "topic": hide_names(position.topic),
        "help_line": help_line(None if help_text is None else hide_names(help_text)),
        "side": hide_names(side).strip() or SIDE_WHEN_EMPTY,
        "level_sentences": _level_sentences(position, hide_names),
        "clauses": "\n".join(
            _clause_lines(clause, sent.text, sentence_spans) for clause in clauses
        ),
    }

    def build(note: str | None) -> AiRequest:
        return build_request(
            prompt=prompt,
            slots=slots,
            inputs=CallInputs(call_key=str(position.id)),
            model=JudgeReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )

    def read(
        reply: JudgeReply, wanted: frozenset[ClauseId] | None
    ) -> tuple[dict[ClauseId, JudgedLevel], set[ClauseId], int]:
        found: dict[ClauseId, JudgedLevel] = {}
        retry: set[ClauseId] = set()
        dropped = 0
        for item in reply.items:
            clause_id = ClauseId(bare_id(item.clause_id, by_id))
            clause = by_id.get(clause_id)
            if clause is None or (wanted is not None and clause_id not in wanted):
                dropped += 1
                continue
            level = _level_of(item)
            if level is None:
                dropped += 1
                continue
            evidence, failed = build_evidence(
                clause=clause,
                sentence_ids=item.sentence_ids,
                quote=item.quote,
                sent=sent,
                sentence_spans=sentence_spans,
                map_to_original=map_to_original,
                document=document,
            )
            if failed:
                elsewhere = _quote_in_another_clause(
                    item,
                    clause,
                    clauses,
                    sent=sent,
                    sentence_spans=sentence_spans,
                    map_to_original=map_to_original,
                    document=document,
                )
                if elsewhere is not None:
                    evidence, failed = elsewhere, False
            found[clause_id] = JudgedLevel(
                position_id=position.id,
                clause_id=clause_id,
                evidence=evidence,
                level=level,
            )
            if failed:
                retry.add(clause_id)
        return found, retry, dropped

    first, failed_twice = _ask(ai=ai, cancel=cancel, model=JudgeReply, build=build)
    if first is None:
        return (), failed_twice, 0
    levels, retry, dropped = read(first, None)
    if not retry:
        return tuple(levels.values()), False, dropped
    failed_clauses = tuple(by_id[clause_id] for clause_id in retry if clause_id in by_id)
    note = "; ".join(_retry_note(clause) for clause in failed_clauses)
    second, _ = _ask(
        ai=ai,
        cancel=cancel,
        model=JudgeReply,
        build=lambda _note: build(note),
        attempts=1,
    )
    if second is None:
        return tuple(levels.values()), False, dropped
    replacement, _, more_dropped = read(second, frozenset(retry))
    levels.update(replacement)
    return tuple(levels.values()), False, dropped + more_dropped


def judge_positions(
    *,
    positions: Sequence[Position],
    matches: MatchOutcome,
    clause_texts: Sequence[ClauseText],
    clause_records: Sequence[Clause],
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
    hide_names: Callable[[str], str],
    side: str,
    help_texts: Mapping[PositionId, str],
    ai: AiClient,
    settings: CallSettings,
    cancel: CancelCheck,
) -> JudgeOutcome:
    """Judge every matched words position.

    Input:   the playbook positions; matching's outcome; the clauses of the
             sent text; the clause records of the document; the sent text;
             the span of every sentence in its coordinates; the callable that
             maps a placeholder span to the original file; the original
             document; the known-name callable; the side word of the playbook;
             the help text of each starter position (S10B-M2-T1); the AI
             client; the call settings; the cancel check.
    Output:  JudgeOutcome: the judged levels, the positions whose call failed
             twice, and the count of unknown ids and bad level words dropped.
    Raises:  ReviewCancelled when cancel() is true before a call.
    Effects: AI calls through `ai` (T2).
    """

    by_position = {position.id: position for position in positions}
    by_clause = {clause.id: clause for clause in clause_records}
    text_ids = {text.clause_id for text in clause_texts}
    judged: list[JudgedLevel] = []
    failed: list[PositionId] = []
    dropped_total = 0
    for match in matches.matches:
        position = by_position.get(match.position_id)
        if position is None or position.type is not PositionType.WORDS:
            continue
        result = match.result
        if not isinstance(result, MatchFound):
            continue
        clauses = tuple(
            by_clause[clause_id]
            for clause_id in result.clause_ids
            if clause_id in by_clause and clause_id in text_ids
        )
        if not clauses:
            continue
        levels, failed_twice, dropped = _one_position(
            position,
            clauses,
            sent=sent,
            sentence_spans=sentence_spans,
            map_to_original=map_to_original,
            document=document,
            hide_names=hide_names,
            side=side,
            help_text=help_texts.get(position.id),
            ai=ai,
            settings=settings,
            cancel=cancel,
        )
        dropped_total += dropped
        if failed_twice:
            failed.append(position.id)
        else:
            judged.extend(levels)
    return JudgeOutcome(
        judged=tuple(judged),
        failed_positions=tuple(failed),
        dropped_ids=dropped_total,
    )
