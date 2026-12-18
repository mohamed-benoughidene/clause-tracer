"""What one clause rewrite is aimed at (S11-M3-T1)."""

import dataclasses
from decimal import Decimal
from pathlib import Path

import clause_tracer.ingest
from clause_tracer.checking.sent_text import SentText, build_sent_text
from clause_tracer.cli.rewrite_points import (
    affected_positions,
    points_for,
    rewrite_point,
    rewrite_text_of,
)
from clause_tracer.core import (
    Clause,
    ClauseId,
    Direction,
    Document,
    HiddenReason,
    HiddenText,
    Level,
    MatchFound,
    MatchOutcome,
    MatchResult,
    MatchUnconfirmed,
    NothingFound,
    NumberRule,
    PlaceholderText,
    Position,
    PositionId,
    PositionMatch,
    PositionType,
    Span,
    Unit,
    WordsRule,
    YesNoRule,
)
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.privacy import anonymise
from clause_tracer.writing import RewritePoint

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _number_position(*, position_id: str = "p", preferred: Decimal = Decimal("30.0")) -> Position:
    return Position(
        id=PositionId(position_id),
        topic="Payment terms",
        type=PositionType.NUMBER,
        rule=NumberRule(
            unit=Unit.DAYS,
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=preferred,
            acceptable_limit=Decimal(45),
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _yes_no_position(*, yes_level: Level, no_level: Level) -> Position:
    return Position(
        id=PositionId("yn"),
        topic="Payment on delivery",
        type=PositionType.YES_NO,
        rule=YesNoRule(
            question="Is payment due on delivery?",
            yes_level=yes_level,
            no_level=no_level,
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _words_position(*, position_id: str = "w") -> Position:
    return Position(
        id=PositionId(position_id),
        topic="Notice",
        type=PositionType.WORDS,
        rule=WordsRule(preferred="a", acceptable="b", walk_away="c"),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def test_a_number_point() -> None:
    assert rewrite_point(_number_position()) == RewritePoint(
        topic="Payment terms", preferred="30 days"
    )


def test_a_yes_no_point_for_yes() -> None:
    point = rewrite_point(_yes_no_position(yes_level=Level.PREFERRED, no_level=Level.WALK_AWAY))
    assert point == RewritePoint(
        topic="Payment on delivery",
        preferred="Is payment due on delivery? Answer: Yes",
    )


def test_a_yes_no_point_for_no() -> None:
    point = rewrite_point(_yes_no_position(yes_level=Level.ACCEPTABLE, no_level=Level.PREFERRED))
    assert point == RewritePoint(
        topic="Payment on delivery",
        preferred="Is payment due on delivery? Answer: No",
    )


def test_a_yes_no_that_prefers_neither_has_no_point() -> None:
    position = _yes_no_position(yes_level=Level.ACCEPTABLE, no_level=Level.ACCEPTABLE)
    assert rewrite_point(position) is None


def test_a_words_point() -> None:
    assert rewrite_point(_words_position()) == RewritePoint(topic="Notice", preferred="a")


def _matches(*results: tuple[str, MatchResult]) -> MatchOutcome:
    return MatchOutcome(
        matches=tuple(
            PositionMatch(position_id=PositionId(position_id), result=result)
            for position_id, result in results
        ),
        governing_law=(),
        dropped_ids=0,
    )


def test_affected_positions_are_sorted_and_unique() -> None:
    clause = ClauseId("5.4")
    other = ClauseId("5.5")
    matches = _matches(
        ("p2", MatchUnconfirmed(position_id=PositionId("p2"), clauses_to_read=(clause,))),
        ("p1", MatchFound(position_id=PositionId("p1"), clause_ids=(clause,))),
        ("p3", MatchFound(position_id=PositionId("p3"), clause_ids=(other,))),
        ("p4", NothingFound(position_id=PositionId("p4"), searches=())),
        ("p0", MatchFound(position_id=PositionId("p0"), clause_ids=(clause,))),
    )
    assert affected_positions(matches, clause) == (
        PositionId("p0"),
        PositionId("p1"),
        PositionId("p2"),
    )


def test_points_skip_preferred_positions() -> None:
    positions = (_number_position(position_id="p1"), _number_position(position_id="p2"))
    points = points_for(
        positions,
        (PositionId("p1"), PositionId("p2")),
        {PositionId("p1"): Level.PREFERRED},
    )
    assert points == (RewritePoint(topic="Payment terms", preferred="30 days"),)


def test_points_follow_the_playbook_order() -> None:
    positions = (
        _words_position(position_id="w"),
        _number_position(position_id="p"),
    )
    points = points_for(
        positions,
        (PositionId("p"), PositionId("w")),
        {PositionId("p"): Level.ACCEPTABLE, PositionId("w"): Level.WALK_AWAY},
    )
    assert points == (
        RewritePoint(topic="Notice", preferred="a"),
        RewritePoint(topic="Payment terms", preferred="30 days"),
    )


def _sample() -> tuple[Document, tuple[Clause, ...], PlaceholderText, SentText]:
    text = SAMPLE.read_text(encoding="utf-8")
    document = read_pasted_text(text)
    clauses = split_clauses(document)
    placeholder = anonymise(document, ())
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    return document, clauses, placeholder, sent


def test_a_clause_with_no_hidden_text_is_rewritable() -> None:
    _document, clauses, placeholder, sent = _sample()
    assert len(clauses) == 65
    for clause in clauses:
        assert rewrite_text_of(clause, placeholder, sent) is not None
    clause_1_2 = next(clause for clause in clauses if str(clause.id) == "1.2")
    text = rewrite_text_of(clause_1_2, placeholder, sent)
    assert text is not None
    assert text == placeholder.text[clause_1_2.span.start : clause_1_2.span.end]


def test_a_clause_with_hidden_text_is_not_rewritable() -> None:
    text = SAMPLE.read_text(encoding="utf-8")
    document = read_pasted_text(text)
    clause = split_clauses(document)[0]
    start = clause.span.start
    hidden = HiddenText(
        span=Span(start=start, end=start + 3),
        reason=HiddenReason.TINY_FONT,
        boxes=(),
    )
    document = dataclasses.replace(document, hidden=(hidden,))
    placeholder = anonymise(document, ())
    sent = build_sent_text(placeholder, document.hidden, document.furniture)
    assert rewrite_text_of(clause, placeholder, sent) is None
