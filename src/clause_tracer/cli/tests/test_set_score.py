"""Compare one record with one key (S10-M2-T6)."""

import dataclasses
from decimal import Decimal

import pytest

from clause_tracer.cli.answer_keys import AnswerKey, AnswerKind, KeyAnswer, Quote, rule_sha256
from clause_tracer.cli.set_files import CallRecord, RunRecord
from clause_tracer.cli.set_score import score, score_matching
from clause_tracer.core import (
    CheckedValue,
    Clause,
    ClauseId,
    Direction,
    Document,
    Evidence,
    ExtractionOutcome,
    FileKind,
    Level,
    MatchFound,
    MatchOutcome,
    MatchUnconfirmed,
    NothingFound,
    NumberRule,
    Playbook,
    PlaybookId,
    Position,
    PositionId,
    PositionMatch,
    PositionType,
    ReviewId,
    SourceFile,
    Span,
    ToolLabel,
    Unit,
    WrittenBy,
)

TEXT = "Payment is due in 30 days. The fee is 5 percent."
FIRST = Span(start=0, end=TEXT.index(" The fee"))
SECOND = Span(start=TEXT.index("The fee"), end=len(TEXT))
DAYS = NumberRule(
    unit=Unit.DAYS,
    direction=Direction.LOWER_IS_BETTER,
    preferred_limit=Decimal("15"),
    acceptable_limit=Decimal("30"),
)


def _clause(number: str, span: Span) -> Clause:
    return Clause(
        id=ClauseId(number),
        number=number,
        heading=None,
        level=0,
        parent_id=None,
        span=span,
        numbering_source="manual",
        sentences=(),
    )


def _document() -> Document:
    return Document(
        schema_version=1,
        source=SourceFile(
            name="sample.md", kind=FileKind.MARKDOWN, sha256="0" * 64, size=len(TEXT)
        ),
        text=TEXT,
        char_map=(),
        glyphs=(),
        pages=(),
        furniture=(),
        hidden=(),
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )


def _position(
    number: str = "1", *, missing: Level = Level.UNSURE, rule: NumberRule = DAYS
) -> Position:
    return Position(
        id=PositionId(number),
        topic="Payment days",
        type=PositionType.NUMBER,
        rule=rule,
        missing_level=missing,
        why_note=None,
    )


def _playbook(*positions: Position) -> Playbook:
    return Playbook(
        id=PlaybookId("pb1"),
        schema_version=1,
        name="Test",
        side="client",
        customer_id=None,
        positions=positions,
        starter=False,
    )


def _answer(
    position: Position,
    *,
    kind: AnswerKind = AnswerKind.NUMBERS,
    numbers: tuple[Decimal, ...] = (),
    no_limit: bool = False,
    level: Level | None = None,
    quotes: tuple[Quote, ...] = (),
) -> KeyAnswer:
    return KeyAnswer(
        position_id=position.id,
        rule_sha256=rule_sha256(position),
        kind=kind,
        numbers=numbers,
        no_limit=no_limit,
        level=level,
        quotes=quotes,
        later=False,
    )


def _key(*answers: KeyAnswer) -> AnswerKey:
    return AnswerKey(contract_id="sample", text_sha256="b" * 64, answers=answers)


def _quote(span: Span) -> Quote:
    return Quote(start=span.start, end=span.end, text=TEXT[span.start : span.end])


def _label(number: str, level: Level) -> ToolLabel:
    return ToolLabel(
        position_id=PositionId(number),
        level=level,
        reasons=(),
        evidence=(),
        written_by=WrittenBy.CODE,
    )


def _value(
    number: str = "1",
    *,
    value: Decimal | None = None,
    unlimited: bool = False,
    clause: str = "1",
) -> CheckedValue:
    span = FIRST if clause == "1" else SECOND
    return CheckedValue(
        position_id=PositionId(number),
        clause_id=ClauseId(clause),
        evidence=Evidence(clause_id=ClauseId(clause), sentence_ids=(), quote=span, placed=True),
        raw_value=None,
        number=value,
        range_high=None,
        unit_as_written=None,
        start_point_as_written=None,
        answer=None,
        condition=None,
        vague=False,
        amount=None,
        total=None,
        reasons=(),
        unlimited=unlimited,
    )


def _matches(*results: MatchFound | NothingFound | MatchUnconfirmed) -> MatchOutcome:
    return MatchOutcome(
        matches=tuple(
            PositionMatch(position_id=result.position_id, result=result) for result in results
        ),
        governing_law=(),
        dropped_ids=0,
    )


def _call(step: str, call_key: str, text: str | None) -> CallRecord:
    return CallRecord(
        step=step,
        call_key=call_key,
        attempt=1,
        request_sha256="a" * 64,
        private=True,
        text=text,
        provider="recorded",
        input_tokens=10,
        cached_input_tokens=0,
        output_tokens=5,
        cost_usd=Decimal("0.0012"),
        error_code=None,
    )


def _record(**changes: object) -> RunRecord:
    base = RunRecord(
        contract_id="sample",
        review_id=ReviewId("r1"),
        done=True,
        model="anthropic/claude-haiku-5.5",
        reasoning="none",
        batch_size=15,
        match_only=False,
        text_sha256="b" * 64,
        document=_document(),
        clauses=(_clause("1", FIRST), _clause("2", SECOND)),
        matches=_matches(MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("1"),))),
        extraction=ExtractionOutcome(
            values=(_value(value=Decimal("15")),),
            failed_positions=(),
            dropped_ids=0,
            governing_laws=(),
            unconfirmed_law_clauses=(),
        ),
        judged=None,
        labels=(_label("1", Level.PREFERRED),),
        panels=(),
        types=None,
        calls=(),
        leaked_requests=(),
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def test_label_match_and_mismatch() -> None:
    position = _position()
    key = _key(_answer(position, numbers=(Decimal("15"),), quotes=(_quote(FIRST),)))
    playbook = _playbook(position)

    same = score(_record(), key, playbook)
    assert len(same) == 1
    assert same[0].right is Level.PREFERRED
    assert same[0].tool is Level.PREFERRED
    assert same[0].label_ok is True

    other = score(_record(labels=(_label("1", Level.WALK_AWAY),)), key, playbook)
    assert other[0].label_ok is False
    assert other[0].right is Level.PREFERRED
    assert other[0].tool is Level.WALK_AWAY


def test_number_ok_needs_every_number() -> None:
    position = _position()
    key = _key(
        _answer(
            position,
            numbers=(Decimal("15"), Decimal("30")),
            quotes=(_quote(FIRST),),
        )
    )
    playbook = _playbook(position)

    one = score(_record(labels=(_label("1", Level.ACCEPTABLE),)), key, playbook)
    assert one[0].number_ok is False

    every = score(
        _record(
            labels=(_label("1", Level.ACCEPTABLE),),
            extraction=ExtractionOutcome(
                values=(_value(value=Decimal("15")), _value(value=Decimal("30"), clause="2")),
                failed_positions=(),
                dropped_ids=0,
                governing_laws=(),
                unconfirmed_law_clauses=(),
            ),
        ),
        key,
        playbook,
    )
    assert every[0].number_ok is True


def test_unsure_is_not_a_correct_number() -> None:
    position = _position()
    key = _key(_answer(position, numbers=(Decimal("15"),), quotes=(_quote(FIRST),)))
    cases = score(_record(labels=(_label("1", Level.UNSURE),)), key, _playbook(position))
    assert cases[0].number_ok is False


def test_no_limit_matches_unlimited() -> None:
    position = _position()
    key = _key(_answer(position, no_limit=True, quotes=(_quote(FIRST),)))
    cases = score(
        _record(
            labels=(_label("1", Level.WALK_AWAY),),
            extraction=ExtractionOutcome(
                values=(_value(unlimited=True),),
                failed_positions=(),
                dropped_ids=0,
                governing_laws=(),
                unconfirmed_law_clauses=(),
            ),
        ),
        key,
        _playbook(position),
    )
    assert cases[0].number_ok is True


def test_false_missing_and_dangerous() -> None:
    dangerous = _position("1", missing=Level.PREFERRED)
    safe = _position("2", missing=Level.WALK_AWAY)
    missing = _position("3", missing=Level.PREFERRED)
    playbook = _playbook(dangerous, safe, missing)
    key = _key(
        _answer(dangerous, numbers=(Decimal("60"),), quotes=(_quote(FIRST),)),
        _answer(safe, numbers=(Decimal("60"),), quotes=(_quote(FIRST),)),
        _answer(missing, kind=AnswerKind.MISSING),
    )
    record = _record(
        labels=(
            _label("1", Level.WALK_AWAY),
            _label("2", Level.WALK_AWAY),
            _label("3", Level.PREFERRED),
        ),
        matches=_matches(
            NothingFound(position_id=PositionId("1"), searches=("position",)),
            NothingFound(position_id=PositionId("2"), searches=("position",)),
            NothingFound(position_id=PositionId("3"), searches=("position",)),
        ),
    )
    cases = score(record, key, playbook)
    assert cases[0].false_missing is True
    assert cases[0].dangerous_false_missing is True
    assert cases[1].false_missing is True
    assert cases[1].dangerous_false_missing is False
    assert cases[2].false_missing is False
    assert cases[2].dangerous_false_missing is False


def test_match_rows_count_quotes_for_each_pass() -> None:
    first = _position("1")
    second = _position("2")
    third = _position("3")
    playbook = _playbook(first, second, third)
    key = _key(
        _answer(
            first,
            numbers=(Decimal("15"),),
            quotes=(
                _quote(FIRST),
                _quote(SECOND),
                _quote(Span(start=FIRST.end, end=FIRST.end + 1)),
            ),
        ),
        _answer(second, kind=AnswerKind.MISSING),
        _answer(third, numbers=(Decimal("15"),), quotes=(_quote(FIRST),)),
    )
    record = _record(
        labels=(
            _label("1", Level.PREFERRED),
            _label("2", Level.WALK_AWAY),
            _label("3", Level.UNSURE),
        ),
        matches=_matches(
            MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("1"),)),
            MatchFound(position_id=PositionId("2"), clause_ids=(ClauseId("2"),)),
            MatchUnconfirmed(position_id=PositionId("3"), clauses_to_read=(ClauseId("1"),)),
        ),
        calls=(
            _call("match_position", "1", '{"clause_ids": ["1"]}'),
            _call(
                "match_clause",
                "batch1",
                '{"clauses": [{"clause_id": "2", "position_ids": ["1"], '
                '"names_governing_law": false}]}',
            ),
            _call("match_position", "3", "not a reply"),
        ),
    )
    rows = score_matching(record, key, playbook)
    assert rows[0].quotes == 3
    assert rows[0].found == 1
    assert rows[0].found_by_position_pass == 1
    assert rows[0].found_by_clause_pass == 1
    assert rows[0].unconfirmed is False
    assert rows[0].false_find is False
    assert rows[1].false_find is True
    assert rows[2].unconfirmed is True
    assert rows[2].found_by_position_pass == 0


def test_no_labels_raises() -> None:
    position = _position()
    key = _key(_answer(position, numbers=(Decimal("15"),)))
    with pytest.raises(ValueError, match="no labels"):
        score(_record(labels=()), key, _playbook(position))
