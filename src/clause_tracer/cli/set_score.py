"""Compare one record with one key (S10-M2-T6).

The runner saves one `RunRecord` for each contract. This module reads that
record next to the owner's `AnswerKey` and the playbook, and gives one row
for each position: the key's level, the app's level, and whether the number
or the match was right. It is pure code with no file access, so the report
can use it without a store.
"""

from dataclasses import dataclass
from fractions import Fraction

from clause_tracer.checking.replies import (
    ClausePassReply,
    PositionPassReply,
    bare_id,
    clause_id_with_part,
)
from clause_tracer.checking.reply_parser import ReplyParsed, parse_reply
from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKind,
    KeyAnswer,
    Quote,
    derive_level,
)
from clause_tracer.cli.set_files import RunRecord
from clause_tracer.core import (
    ClauseId,
    Level,
    MatchFound,
    MatchResult,
    MatchUnconfirmed,
    NumberRule,
    Playbook,
    Position,
    PositionId,
    PositionType,
    Span,
    UnreadableSpans,
    counts_as_missing,
    is_better,
    number_verdicts,
    spans_overlap,
    unreadable_spans,
)

_READABLE = (Level.PREFERRED, Level.ACCEPTABLE, Level.WALK_AWAY)


@dataclass(frozen=True, slots=True, kw_only=True)
class CaseResult:
    """One position of one contract, as the key and the app see it."""

    contract_id: str
    position_id: PositionId
    position_type: PositionType
    key_kind: AnswerKind
    right: Level
    tool: Level
    label_ok: bool
    number_ok: bool | None
    false_missing: bool
    dangerous_false_missing: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchResultRow:
    """The quotes of one position, and who found them in the matching."""

    contract_id: str
    position_id: PositionId
    quotes: int
    found: int
    found_by_position_pass: int
    found_by_clause_pass: int
    unconfirmed: bool
    false_find: bool


def _match_result(record: RunRecord, position_id: PositionId) -> MatchResult | None:
    """The matching result of one position, or None without a match record."""

    if record.matches is None:
        return None
    for item in record.matches.matches:
        if item.position_id == position_id:
            return item.result
    return None


def _number_ok(
    record: RunRecord,
    position: Position,
    answer: KeyAnswer,
    tool: Level,
    unreadable: UnreadableSpans,
) -> bool:
    """True when the label is sure and the app read every number of the key."""

    if tool is Level.UNSURE:
        return False
    rule = position.rule
    if not isinstance(rule, NumberRule):
        raise ValueError("not a number rule")
    extraction = record.extraction
    if extraction is None:
        raise ValueError("incomplete record")
    readable: set[str] = set()
    for value in extraction.values:
        if value.position_id != position.id:
            continue
        for verdict in number_verdicts(rule, value, unreadable):
            if verdict.readable_value is not None:
                readable.add(verdict.readable_value)
    wanted = (
        {"unlimited"} if answer.no_limit else {str(Fraction(number)) for number in answer.numbers}
    )
    return readable == wanted


def score(record: RunRecord, key: AnswerKey, playbook: Playbook) -> tuple[CaseResult, ...]:
    """One case for each position, in playbook order.

    Output: the key's level, the app's level, and the checks of the label,
    the number and the missing result.
    Raises: ValueError("no labels") without labels, and
    ValueError("incomplete record") without a document or an extraction.
    """

    if not record.labels:
        raise ValueError("no labels")
    if record.document is None or record.extraction is None:
        raise ValueError("incomplete record")
    unreadable = unreadable_spans(record.document)
    labels = {label.position_id: label for label in record.labels}
    answers = {answer.position_id: answer for answer in key.answers}
    cases: list[CaseResult] = []
    for position in playbook.positions:
        answer = answers[position.id]
        kind = answer.kind
        if kind is None:
            raise ValueError("no answer kind")
        right = derive_level(position, answer)
        tool = labels[position.id].level
        number_ok: bool | None = None
        if position.type is PositionType.NUMBER and kind is AnswerKind.NUMBERS:
            number_ok = _number_ok(record, position, answer, tool, unreadable)
        result = _match_result(record, position.id)
        false_missing = (
            result is not None
            and counts_as_missing(position, result)
            and kind is not AnswerKind.MISSING
        )
        dangerous_false_missing = (
            false_missing
            and position.missing_level in _READABLE
            and right in _READABLE
            and is_better(position.missing_level, right)
        )
        cases.append(
            CaseResult(
                contract_id=record.contract_id,
                position_id=position.id,
                position_type=position.type,
                key_kind=kind,
                right=right,
                tool=tool,
                label_ok=right == tool,
                number_ok=number_ok,
                false_missing=false_missing,
                dangerous_false_missing=dangerous_false_missing,
            )
        )
    return tuple(cases)


def _quotes_found(
    quotes: tuple[Quote, ...], clause_ids: tuple[ClauseId, ...], spans: dict[ClauseId, Span]
) -> int:
    """How many quotes overlap the span of one of the clause ids."""

    found = 0
    for quote in quotes:
        span = Span(start=quote.start, end=quote.end)
        if any(
            spans_overlap(span, spans[clause_id]) for clause_id in clause_ids if clause_id in spans
        ):
            found += 1
    return found


def _pass_ids(
    record: RunRecord, playbook: Playbook
) -> tuple[dict[PositionId, set[ClauseId]], dict[PositionId, set[ClauseId]]]:
    """The clause ids named by each pass, for each position."""

    known_clauses = frozenset(clause.id for clause in record.clauses)
    known_positions = frozenset(position.id for position in playbook.positions)
    by_position: dict[PositionId, set[ClauseId]] = {}
    by_clause: dict[PositionId, set[ClauseId]] = {}
    for call in record.calls:
        if call.text is None:
            continue
        if call.step == "match_position":
            parsed = parse_reply(PositionPassReply, call.text)
            if not isinstance(parsed, ReplyParsed):
                continue
            where = PositionId(call.call_key)
            for item in parsed.value.clause_ids:
                clause_id = clause_id_with_part(item, known_clauses)
                if clause_id in known_clauses:
                    by_position.setdefault(where, set()).add(ClauseId(clause_id))
        elif call.step == "match_clause":
            clause_reply = parse_reply(ClausePassReply, call.text)
            if not isinstance(clause_reply, ReplyParsed):
                continue
            for clause_item in clause_reply.value.clauses:
                clause_id = clause_id_with_part(clause_item.clause_id, known_clauses)
                if clause_id not in known_clauses:
                    continue
                for one in clause_item.position_ids:
                    position_id = bare_id(one, known_positions)
                    if position_id in known_positions:
                        by_clause.setdefault(PositionId(position_id), set()).add(
                            ClauseId(clause_id)
                        )
    return by_position, by_clause


def score_matching(
    record: RunRecord, key: AnswerKey, playbook: Playbook
) -> tuple[MatchResultRow, ...]:
    """One row for each position: its quotes, and the pass that found each one."""

    answers = {answer.position_id: answer for answer in key.answers}
    spans = {clause.id: clause.span for clause in record.clauses}
    by_position, by_clause = _pass_ids(record, playbook)
    rows: list[MatchResultRow] = []
    for position in playbook.positions:
        answer = answers[position.id]
        result = _match_result(record, position.id)
        found_ids = result.clause_ids if isinstance(result, MatchFound) else ()
        rows.append(
            MatchResultRow(
                contract_id=record.contract_id,
                position_id=position.id,
                quotes=len(answer.quotes),
                found=_quotes_found(answer.quotes, found_ids, spans),
                found_by_position_pass=_quotes_found(
                    answer.quotes, tuple(by_position.get(position.id, ())), spans
                ),
                found_by_clause_pass=_quotes_found(
                    answer.quotes, tuple(by_clause.get(position.id, ())), spans
                ),
                unconfirmed=isinstance(result, MatchUnconfirmed),
                false_find=isinstance(result, MatchFound) and answer.kind is AnswerKind.MISSING,
            )
        )
    return tuple(rows)
