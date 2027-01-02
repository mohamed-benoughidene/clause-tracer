"""Tests for the label rules of Spec 5 (S1-M3-T13 onwards)."""

import dataclasses
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clause_tracer.core import (
    UNSURE_REASONS,
    Answer,
    CallFailed,
    CheckedValue,
    ClauseId,
    Direction,
    Evidence,
    JudgedLevel,
    LabelInput,
    Level,
    MatchFound,
    MatchResult,
    MatchUnconfirmed,
    NothingFound,
    NumberRule,
    OutsideDocument,
    Playbook,
    PlaybookId,
    Position,
    PositionId,
    PositionType,
    ReasonCode,
    SentenceId,
    Span,
    ToolLabel,
    Unit,
    UnreadableSpans,
    ValueVerdict,
    WordsRule,
    WrittenBy,
    YesNoRule,
    clauses_deciding_first,
    combine_rule_4,
    counts_as_missing,
    explaining_reason,
    judged_deciding_first,
    label_all,
    label_position,
    number_verdicts,
    unsure_by_condition,
    values_deciding_first,
    words_verdict,
    yes_no_verdict,
)
from clause_tracer.core.tests.label_cases import LabelCase, label_rule_cases
from clause_tracer.core.tests.strategies import positions, value_verdicts

PAYMENT_DAYS = NumberRule(
    unit=Unit.DAYS,
    direction=Direction.LOWER_IS_BETTER,
    preferred_limit=Decimal(15),
    acceptable_limit=Decimal(30),
)
DEPOSIT_PERCENT = NumberRule(
    unit=Unit.PERCENT,
    direction=Direction.HIGHER_IS_BETTER,
    preferred_limit=Decimal(50),
    acceptable_limit=Decimal(25),
)
PAID_IF_CANCELLED = YesNoRule(
    question="Paid if cancelled",
    yes_level=Level.PREFERRED,
    no_level=Level.WALK_AWAY,
)

NO_HIDDEN = UnreadableSpans(hidden=(), undecodable=())


def value(**changes: object) -> CheckedValue:
    """A confirmed 60-day value on clause c1, with any field replaced."""

    base = CheckedValue(
        position_id=PositionId("1"),
        clause_id=ClauseId("c1"),
        evidence=Evidence(
            clause_id=ClauseId("c1"),
            sentence_ids=(SentenceId("c1.s1"),),
            quote=Span(start=0, end=10),
            placed=True,
        ),
        raw_value="60 days",
        number=Decimal(60),
        range_high=None,
        unit_as_written="days",
        start_point_as_written=None,
        answer=None,
        condition=None,
        vague=False,
        amount=None,
        total=None,
        reasons=(),
    )
    # The plan fixes this signature as **changes: object, a deliberate bag
    # of replacements (see shapes_for_tests.make_request, S1-M2-T6).
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def test_hidden_quote_makes_value_unsure() -> None:
    # Promise test: values resting on hidden text are unsure (Spec 11).
    unreadable = UnreadableSpans(hidden=(Span(start=5, end=8),), undecodable=())
    verdicts = number_verdicts(PAYMENT_DAYS, value(), unreadable)
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].reasons == (ReasonCode.HIDDEN_TEXT,)
    assert verdicts[0].readable_value is None


def test_undecodable_quote_makes_value_unsure() -> None:
    unreadable = UnreadableSpans(hidden=(), undecodable=(Span(start=5, end=8),))
    verdicts = number_verdicts(PAYMENT_DAYS, value(), unreadable)
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].reasons == (ReasonCode.UNDECODABLE_TEXT,)


def test_a_quote_over_a_lookalike_word_is_unsure_with_the_reason() -> None:
    unreadable = UnreadableSpans(hidden=(), undecodable=(), lookalike=(Span(start=5, end=8),))
    verdicts = number_verdicts(PAYMENT_DAYS, value(), unreadable)
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].reasons == (ReasonCode.LOOKALIKE_TEXT,)
    assert verdicts[0].readable_value is None


def test_a_lookalike_elsewhere_changes_no_label() -> None:
    unreadable = UnreadableSpans(hidden=(), undecodable=(), lookalike=(Span(start=50, end=60),))
    verdicts = number_verdicts(PAYMENT_DAYS, value(), unreadable)
    clean = number_verdicts(PAYMENT_DAYS, value(), NO_HIDDEN)
    assert verdicts[0].level is clean[0].level
    assert verdicts[0].reasons == clean[0].reasons
    assert ReasonCode.LOOKALIKE_TEXT not in verdicts[0].reasons


def test_quote_touching_hidden_at_its_end_is_readable() -> None:
    # Half-open spans: 0..10 and 10..12 share no code point.
    unreadable = UnreadableSpans(hidden=(Span(start=10, end=12),), undecodable=())
    verdicts = number_verdicts(PAYMENT_DAYS, value(), unreadable)
    assert verdicts[0].level is not Level.UNSURE


def test_unplaced_quote_keeps_its_level() -> None:
    # An unplaced quote keeps its label (Rule 3, ADR 0012).
    base_verdicts = number_verdicts(PAYMENT_DAYS, value(), NO_HIDDEN)
    unplaced_evidence = Evidence(
        clause_id=ClauseId("c1"),
        sentence_ids=(SentenceId("c1.s1"),),
        quote=Span(start=0, end=10),
        placed=False,
    )
    unplaced = number_verdicts(PAYMENT_DAYS, value(evidence=unplaced_evidence), NO_HIDDEN)
    assert unplaced[0].level is base_verdicts[0].level
    assert unplaced[0].reasons == base_verdicts[0].reasons


def test_missing_quote_is_unsure() -> None:
    # A found clause with no confirmed quote and no other reason is
    # unsure with quote_not_confirmed (Rule 3, question 16b).
    verdicts = number_verdicts(PAYMENT_DAYS, value(evidence=None), NO_HIDDEN)
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].reasons == (ReasonCode.QUOTE_NOT_CONFIRMED,)


def test_reason_on_value_makes_it_unsure() -> None:
    # Rule 5 decided 14 Nov 2026: a reason the checker cannot resolve
    # makes the value unsure.
    verdicts = number_verdicts(
        PAYMENT_DAYS,
        value(reasons=(ReasonCode.OTHER_START_POINT,)),
        NO_HIDDEN,
    )
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE


def test_range_gives_two_verdicts() -> None:
    # A range counts as two values, so Rule 4 applies (Rule 6).
    verdicts = number_verdicts(
        PAYMENT_DAYS, value(number=Decimal(6), range_high=Decimal(9)), NO_HIDDEN
    )
    assert len(verdicts) == 2
    assert all(verdict.reasons == (ReasonCode.RANGE,) for verdict in verdicts)
    assert [verdict.readable_value for verdict in verdicts] == ["6", "9"]


def test_unlimited_is_walk_away_when_lower_is_better() -> None:
    # Unlimited is the worst value when lower is better (Rule 1).
    verdicts = number_verdicts(PAYMENT_DAYS, value(unlimited=True), NO_HIDDEN)
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.WALK_AWAY
    assert verdicts[0].readable_value == "unlimited"
    assert verdicts[0].reasons == ()


def test_unlimited_is_unsure_when_higher_is_better() -> None:
    # Unlimited when higher is better is unclear, not walk-away (16k).
    verdicts = number_verdicts(DEPOSIT_PERCENT, value(unlimited=True), NO_HIDDEN)
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].readable_value is None
    assert verdicts[0].reasons == (ReasonCode.UNLIMITED_UNCLEAR,)


def test_business_days_are_unsure() -> None:
    # Business days never convert (Rule 6).
    verdicts = number_verdicts(PAYMENT_DAYS, value(unit_as_written="business days"), NO_HIDDEN)
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].reasons == (ReasonCode.BUSINESS_DAYS,)


def judged(**changes: object) -> JudgedLevel:
    """A judged acceptable level on clause c10, with any field replaced."""

    base = JudgedLevel(
        position_id=PositionId("10"),
        clause_id=ClauseId("c10"),
        evidence=Evidence(
            clause_id=ClauseId("c10"),
            sentence_ids=(SentenceId("c10.s1"),),
            quote=Span(start=0, end=10),
            placed=True,
        ),
        level=Level.ACCEPTABLE,
    )
    # The plan fixes this signature as **changes: object, a deliberate bag
    # of replacements (see shapes_for_tests.make_request, S1-M2-T6).
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def test_yes_gives_yes_level() -> None:
    verdict = yes_no_verdict(PAID_IF_CANCELLED, value(answer=Answer.YES), NO_HIDDEN)
    assert verdict.level is Level.PREFERRED
    assert verdict.readable_value == "yes"
    assert verdict.reasons == ()


def test_no_unclear_and_missing_give_no_level() -> None:
    # Rule 2: "No" equals "missing" (and "unclear").
    for answer in (Answer.NO, Answer.UNCLEAR, Answer.MISSING):
        verdict = yes_no_verdict(PAID_IF_CANCELLED, value(answer=answer), NO_HIDDEN)
        assert verdict.level is Level.WALK_AWAY, answer
        assert verdict.readable_value == answer.value


def test_conditional_yes_is_unsure() -> None:
    # A conditional yes gives unsure, with the condition quoted (Rule 2).
    verdict = yes_no_verdict(PAID_IF_CANCELLED, value(answer=Answer.CONDITIONAL_YES), NO_HIDDEN)
    assert verdict.level is Level.UNSURE
    assert verdict.reasons == (ReasonCode.CONDITIONAL_YES,)
    assert verdict.readable_value is None


ACCEPTABLE_NO_RULE = YesNoRule(
    question="Cap on damages",
    yes_level=Level.PREFERRED,
    no_level=Level.ACCEPTABLE,
)
YES_NOT_BETTER_RULE = YesNoRule(
    question="Same level",
    yes_level=Level.ACCEPTABLE,
    no_level=Level.PREFERRED,
)


def test_conditional_yes_with_an_acceptable_no_is_acceptable() -> None:
    # S10B-M1-T5, C4 case 2: the no level is acceptable.
    verdict = yes_no_verdict(ACCEPTABLE_NO_RULE, value(answer=Answer.CONDITIONAL_YES), NO_HIDDEN)
    assert verdict.level is Level.ACCEPTABLE
    assert verdict.reasons == (ReasonCode.CONDITIONAL_YES,)


def test_clear_conditional_yes_against_a_walk_away_no_is_the_yes_level() -> None:
    # S10B-M1-T5, C4 case 3: the condition is clear, so the yes level is firm.
    clear = value(answer=Answer.CONDITIONAL_YES, reasons=(ReasonCode.CONDITION_CLEAR,))
    verdict = yes_no_verdict(PAID_IF_CANCELLED, clear, NO_HIDDEN)
    assert verdict.level is Level.PREFERRED
    assert verdict.reasons == (ReasonCode.CONDITIONAL_YES,)


def test_conditional_yes_whose_yes_is_not_better_than_no_stays_unsure() -> None:
    # S10B-M1-T5, C4 case 1: the yes level is not better than the no level.
    clear = value(answer=Answer.CONDITIONAL_YES, reasons=(ReasonCode.CONDITION_CLEAR,))
    verdict = yes_no_verdict(YES_NOT_BETTER_RULE, clear, NO_HIDDEN)
    assert verdict.level is Level.UNSURE
    assert verdict.reasons == (ReasonCode.CONDITIONAL_YES,)
    assert verdict.readable_value is None


def test_conditional_yes_against_a_walk_away_no_without_clear_stays_unsure() -> None:
    # S10B-M1-T5, C4 case 4. A value saved before the rule has no condition_clear.
    verdict = yes_no_verdict(PAID_IF_CANCELLED, value(answer=Answer.CONDITIONAL_YES), NO_HIDDEN)
    assert verdict.level is Level.UNSURE
    assert verdict.reasons == (ReasonCode.CONDITIONAL_YES,)


def test_walk_away_of_another_clause_still_wins_over_a_clear_conditional_yes() -> None:
    clear = yes_no_verdict(
        PAID_IF_CANCELLED,
        value(answer=Answer.CONDITIONAL_YES, reasons=(ReasonCode.CONDITION_CLEAR,)),
        NO_HIDDEN,
    )
    walk_away = yes_no_verdict(PAID_IF_CANCELLED, value(answer=Answer.NO), NO_HIDDEN)
    level, reasons = combine_rule_4((clear, walk_away))
    assert level is Level.WALK_AWAY
    assert ReasonCode.CONDITION_CLEAR not in reasons


def _position(position_type: PositionType, rule: object, missing_level: Level) -> Position:
    return Position(
        id=PositionId("1"),
        topic="Topic",
        type=position_type,
        rule=rule,  # type: ignore[arg-type]
        missing_level=missing_level,
        why_note=None,
    )


UNCONFIRMED = MatchUnconfirmed(position_id=PositionId("1"), clauses_to_read=(ClauseId("c1"),))
NOTHING = NothingFound(position_id=PositionId("1"), searches=())


def test_nothing_found_always_counts_as_missing() -> None:
    # S10B-M1-T6: NothingFound counts for every position type.
    number = _position(PositionType.NUMBER, DEPOSIT_PERCENT, Level.UNSURE)
    assert counts_as_missing(number, NOTHING) is True
    assert (
        counts_as_missing(_position(PositionType.YES_NO, PAID_IF_CANCELLED, Level.UNSURE), NOTHING)
        is True
    )


def test_unconfirmed_yes_no_counts_when_the_no_level_is_the_worst() -> None:
    # Position 4 of the owner table: yes preferred, no walk-away.
    position = _position(PositionType.YES_NO, PAID_IF_CANCELLED, Level.UNSURE)
    assert counts_as_missing(position, UNCONFIRMED) is True


def test_unconfirmed_yes_no_does_not_count_when_yes_is_the_bad_answer() -> None:
    # Yes acceptable, no preferred: the no level is the best, so it is not missing.
    rule = YesNoRule(question="Q", yes_level=Level.ACCEPTABLE, no_level=Level.PREFERRED)
    position = _position(PositionType.YES_NO, rule, Level.UNSURE)
    assert counts_as_missing(position, UNCONFIRMED) is False


def test_unconfirmed_number_counts_only_when_its_missing_level_is_walk_away() -> None:
    walk_away = _position(PositionType.NUMBER, DEPOSIT_PERCENT, Level.WALK_AWAY)
    unsure = _position(PositionType.NUMBER, DEPOSIT_PERCENT, Level.UNSURE)
    assert counts_as_missing(walk_away, UNCONFIRMED) is True
    assert counts_as_missing(unsure, UNCONFIRMED) is False


def test_found_match_and_failed_call_never_count() -> None:
    position = _position(PositionType.NUMBER, DEPOSIT_PERCENT, Level.WALK_AWAY)
    found = MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"),))
    failed = CallFailed(code="reply_broken_twice")
    assert counts_as_missing(position, found) is False
    assert counts_as_missing(position, failed) is False


def test_hidden_yes_is_unsure() -> None:
    # Rule 9: a value whose quote includes hidden text becomes unsure.
    unreadable = UnreadableSpans(hidden=(Span(start=5, end=8),), undecodable=())
    verdict = yes_no_verdict(PAID_IF_CANCELLED, value(answer=Answer.YES), unreadable)
    assert verdict.level is Level.UNSURE
    assert verdict.reasons == (ReasonCode.HIDDEN_TEXT,)


def test_judged_level_is_kept() -> None:
    verdict = words_verdict(judged(), NO_HIDDEN)
    assert verdict.level is Level.ACCEPTABLE
    assert verdict.readable_value == "acceptable"
    assert verdict.reasons == ()


def test_judged_unsure_has_a_reason() -> None:
    # The AI answering unsure is unsure with judged_unsure (16d).
    verdict = words_verdict(judged(level=Level.UNSURE), NO_HIDDEN)
    assert verdict.level is Level.UNSURE
    assert verdict.reasons == (ReasonCode.JUDGED_UNSURE,)
    assert verdict.readable_value is None


def test_hidden_judged_level_is_unsure() -> None:
    unreadable = UnreadableSpans(hidden=(Span(start=5, end=8),), undecodable=())
    verdict = words_verdict(judged(), unreadable)
    assert verdict.level is Level.UNSURE
    assert verdict.reasons == (ReasonCode.HIDDEN_TEXT,)


def test_empty_raises() -> None:
    with pytest.raises(ValueError, match="no values to combine"):
        combine_rule_4(())


def _readable(clause: str, readable: str, level: Level) -> ValueVerdict:
    return ValueVerdict(
        clause_id=ClauseId(clause),
        level=level,
        reasons=(),
        evidence=None,
        readable_value=readable,
    )


def test_clauses_that_disagree() -> None:
    # Clauses that give different values: every one appears with
    # "These clauses disagree" (Rule 4, question 16f).
    verdicts = (
        _readable("c1", "12", Level.PREFERRED),
        _readable("c2", "6", Level.PREFERRED),
        _readable("c2", "9", Level.ACCEPTABLE),
    )
    level, reasons = combine_rule_4(verdicts)
    assert level is Level.ACCEPTABLE
    assert ReasonCode.CLAUSES_DISAGREE in reasons


def test_same_value_in_two_clauses_agrees() -> None:
    verdicts = (
        _readable("c1", "30", Level.ACCEPTABLE),
        _readable("c2", "30", Level.ACCEPTABLE),
    )
    level, reasons = combine_rule_4(verdicts)
    assert level is Level.ACCEPTABLE
    assert ReasonCode.CLAUSES_DISAGREE not in reasons


def test_range_in_one_clause_agrees() -> None:
    # A range inside one clause is not a disagreement (Rule 4, 16f).
    verdicts = (
        _readable("c1", "6", Level.PREFERRED),
        _readable("c1", "9", Level.ACCEPTABLE),
    )
    level, reasons = combine_rule_4(verdicts)
    assert level is Level.ACCEPTABLE
    assert ReasonCode.CLAUSES_DISAGREE not in reasons


@given(verdict_list=st.lists(value_verdicts(), min_size=1, max_size=6), data=st.data())
def test_order_never_changes_the_result(
    verdict_list: list[ValueVerdict], data: st.DataObject
) -> None:
    shuffled = data.draw(st.permutations(verdict_list))
    assert combine_rule_4(tuple(shuffled)) == combine_rule_4(tuple(verdict_list))


@given(
    verdict_list=st.lists(value_verdicts(), min_size=0, max_size=5),
    walk_away=value_verdicts().filter(lambda verdict: verdict.level is Level.WALK_AWAY),
)
def test_readable_walk_away_wins(verdict_list: list[ValueVerdict], walk_away: ValueVerdict) -> None:
    # Promise test: every planted walk-away gets walk-away (Spec 11).
    level, _ = combine_rule_4((*verdict_list, walk_away))
    assert level is Level.WALK_AWAY


@given(verdict_list=st.lists(value_verdicts(), min_size=1, max_size=6))
def test_unsure_always_has_a_reason(verdict_list: list[ValueVerdict]) -> None:
    # Never guess: an unsure label names a reason (Spec 5).
    level, reasons = combine_rule_4(tuple(verdict_list))
    if level is Level.UNSURE:
        assert any(reason in UNSURE_REASONS for reason in reasons)


def _input(
    position: Position,
    match: MatchResult,
    **changes: object,
) -> LabelInput:
    fields: dict[str, object] = {
        "position": position,
        "match": match,
        "values": (),
        "judged": (),
        "outside_documents": (),
    }
    fields.update(changes)
    return LabelInput(**fields)  # type: ignore[arg-type]


DAYS_POSITION = Position(
    id=PositionId("1"),
    topic="Days until I'm paid, from invoice date",
    type=PositionType.NUMBER,
    rule=PAYMENT_DAYS,
    missing_level=Level.UNSURE,
    why_note=None,
)
DEPOSIT_POSITION = Position(
    id=PositionId("2"),
    topic="Upfront deposit",
    type=PositionType.NUMBER,
    rule=DEPOSIT_PERCENT,
    missing_level=Level.WALK_AWAY,
    why_note=None,
)
WORDS_POSITION = Position(
    id=PositionId("10"),
    topic="My liability is capped",
    type=PositionType.WORDS,
    rule=WordsRule(
        preferred="At most the fees paid",
        acceptable="Above the fees, up to 2x fees",
        walk_away="Above 2x fees, a fixed sum, or uncapped",
    ),
    missing_level=Level.WALK_AWAY,
    why_note=None,
)

_TABLE_ROWS = label_rule_cases()
_TABLE_IDS = [case.id for case in _TABLE_ROWS]


@pytest.mark.parametrize("case", _TABLE_ROWS, ids=_TABLE_IDS)
def test_label_rules_table(case: LabelCase) -> None:
    label = label_position(case.label_input, case.unreadable)
    assert label.level is case.level, case.id
    assert frozenset(label.reasons) == case.reasons, case.id
    assert label.written_by is case.written_by, case.id


def test_every_rule_has_rows() -> None:
    rules = {case.rule for case in _TABLE_ROWS}
    for rule in (
        "rule1",
        "rule2",
        "rule3",
        "rule4",
        "rule5",
        "rule6",
        "rule7",
        "rule9",
        "rule10",
    ):
        assert rule in rules


@given(position=positions())
def test_failed_call_never_gives_a_missing_level(position: Position) -> None:
    # A failed call gives unsure, never the missing level (system design 8.2).
    label = label_position(_input(position, CallFailed(code="model_reply_invalid")), NO_HIDDEN)
    assert label.level is Level.UNSURE
    assert label.reasons == (ReasonCode.REPLY_BROKEN_TWICE,)


def test_words_label_is_written_by_ai() -> None:
    label = label_position(
        _input(
            WORDS_POSITION,
            MatchFound(position_id=PositionId("10"), clause_ids=(ClauseId("c10"),)),
            judged=(judged(),),
        ),
        NO_HIDDEN,
    )
    assert label.written_by is WrittenBy.AI
    assert label.level is Level.ACCEPTABLE


def test_missing_words_label_is_written_by_code() -> None:
    # A label a rule produced on a words position is written by code.
    label = label_position(
        _input(
            WORDS_POSITION,
            NothingFound(position_id=PositionId("10"), searches=()),
        ),
        NO_HIDDEN,
    )
    assert label.written_by is WrittenBy.CODE
    assert label.level is Level.WALK_AWAY


def test_rule_10_keeps_a_walk_away() -> None:
    # A walk-away the app found in a clause stays walk-away and gets no
    # extra reason (Rule 10).
    label = label_position(
        _input(
            DAYS_POSITION,
            MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"),)),
            values=(value(),),
            outside_documents=(
                OutsideDocument(name="Master Agreement", evidence=Span(start=0, end=0)),
            ),
        ),
        NO_HIDDEN,
    )
    assert label.level is Level.WALK_AWAY
    assert label.reasons == ()


def _found_with_unloaded(position: Position, *values: CheckedValue) -> ToolLabel:
    return label_position(
        _input(
            position,
            MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"),)),
            values=values,
            outside_documents=(
                OutsideDocument(name="Master Agreement", evidence=Span(start=0, end=0)),
            ),
        ),
        NO_HIDDEN,
    )


def test_a_clear_number_keeps_its_level_when_a_document_is_not_loaded() -> None:
    # S10B-M1-T7 (O2): the level stays firm; the reason stays as a note.
    label = _found_with_unloaded(DAYS_POSITION, value(number=Decimal(20), raw_value="20 days"))
    assert label.level is Level.ACCEPTABLE
    assert label.reasons == (ReasonCode.UNLOADED_DOCUMENT,)


def test_a_second_value_with_no_number_keeps_the_label_unsure() -> None:
    no_number = value(number=None, raw_value=None)
    label = _found_with_unloaded(
        DAYS_POSITION, value(number=Decimal(20), raw_value="20 days"), no_number
    )
    assert label.level is Level.UNSURE
    assert ReasonCode.UNLOADED_DOCUMENT in label.reasons


def test_a_yes_no_position_stays_unsure_when_a_document_is_not_loaded() -> None:
    # Rule 10 for yes/no: only a number keeps its level (S10B-M1-T7).
    position = Position(
        id=PositionId("1"),
        topic="Late payment fee exists",
        type=PositionType.YES_NO,
        rule=PAID_IF_CANCELLED,
        missing_level=Level.UNSURE,
        why_note=None,
    )
    label = _found_with_unloaded(position, value(answer=Answer.YES))
    assert label.level is Level.UNSURE
    assert ReasonCode.UNLOADED_DOCUMENT in label.reasons


def test_an_amount_turned_into_a_percent_stays_unsure_when_a_document_is_not_loaded() -> None:
    percent = value(number=Decimal(20), raw_value="20 days", amount=Decimal(20), total=Decimal(100))
    label = _found_with_unloaded(
        _position(PositionType.NUMBER, DEPOSIT_PERCENT, Level.UNSURE), percent
    )
    assert label.level is Level.UNSURE
    assert ReasonCode.UNLOADED_DOCUMENT in label.reasons


YES_NO_POSITION = Position(
    id=PositionId("1"),
    topic="Paid if cancelled",
    type=PositionType.YES_NO,
    rule=PAID_IF_CANCELLED,
    missing_level=Level.UNSURE,
    why_note=None,
)
CONDITION = Span(start=20, end=40)


def _conditional_label(condition: Span | None, **changes: object) -> ToolLabel:
    values = value(answer=Answer.CONDITIONAL_YES, condition=condition, **changes)
    return label_position(
        _input(
            YES_NO_POSITION,
            MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"),)),
            values=(values,),
        ),
        NO_HIDDEN,
    )


def test_a_condition_outside_the_quote_is_added_after_the_quote() -> None:
    # S10B-M1-T5: the app always shows the condition.
    label = _conditional_label(CONDITION, reasons=(ReasonCode.CONDITION_CLEAR,))
    assert label.level is Level.PREFERRED
    assert len(label.evidence) == 2
    own, condition = label.evidence
    assert own.quote == Span(start=0, end=10)
    assert condition == Evidence(
        clause_id=ClauseId("c1"),
        sentence_ids=(SentenceId("c1.s1"),),
        quote=CONDITION,
        placed=True,
    )


def test_a_condition_inside_the_quote_adds_nothing() -> None:
    label = _conditional_label(Span(start=2, end=8))
    assert len(label.evidence) == 1


def test_an_unsure_conditional_yes_also_shows_its_condition() -> None:
    label = _conditional_label(CONDITION)
    assert label.level is Level.UNSURE
    assert [item.quote for item in label.evidence] == [Span(start=0, end=10), CONDITION]


def test_a_value_without_a_condition_adds_no_evidence() -> None:
    label = label_position(
        _input(
            YES_NO_POSITION,
            MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"),)),
            values=(value(answer=Answer.YES),),
        ),
        NO_HIDDEN,
    )
    assert len(label.evidence) == 1


def test_rule_10_makes_a_missing_walk_away_unsure() -> None:
    # A Missing label whose missing level is walk-away becomes unsure (16h).
    label = label_position(
        _input(
            DEPOSIT_POSITION,
            NothingFound(position_id=PositionId("2"), searches=()),
            outside_documents=(
                OutsideDocument(name="Master Agreement", evidence=Span(start=0, end=0)),
            ),
        ),
        NO_HIDDEN,
    )
    assert label.level is Level.UNSURE
    assert label.reasons == (ReasonCode.UNLOADED_DOCUMENT,)


def test_words_label_turned_unsure_is_written_by_code() -> None:
    # A words label a rule turned unsure is written by code (16i).
    label = label_position(
        _input(
            WORDS_POSITION,
            MatchFound(position_id=PositionId("10"), clause_ids=(ClauseId("c10"),)),
            judged=(judged(),),
            outside_documents=(
                OutsideDocument(name="Master Agreement", evidence=Span(start=0, end=0)),
            ),
        ),
        NO_HIDDEN,
    )
    assert label.level is Level.UNSURE
    assert label.reasons == (ReasonCode.UNLOADED_DOCUMENT,)
    assert label.written_by is WrittenBy.CODE


def test_judged_words_label_is_written_by_ai() -> None:
    label = label_position(
        _input(
            WORDS_POSITION,
            MatchFound(position_id=PositionId("10"), clause_ids=(ClauseId("c10"),)),
            judged=(judged(),),
        ),
        NO_HIDDEN,
    )
    assert label.written_by is WrittenBy.AI


def test_position_mismatch_raises() -> None:
    with pytest.raises(ValueError, match="another position"):
        label_position(
            _input(
                DAYS_POSITION,
                MatchFound(position_id=PositionId("2"), clause_ids=()),
            ),
            NO_HIDDEN,
        )


def _playbook_of(position_list: tuple[Position, ...]) -> Playbook:
    return Playbook(
        id=PlaybookId("test"),
        schema_version=1,
        name="Test",
        side="test",
        customer_id=None,
        positions=position_list,
        starter=False,
    )


def _nothing_found(position: Position) -> LabelInput:
    return LabelInput(
        position=position,
        match=NothingFound(position_id=position.id, searches=()),
        values=(),
        judged=(),
        outside_documents=(),
    )


@given(position_list=st.lists(positions(), min_size=1, max_size=6, unique_by=lambda p: p.id))
def test_no_position_is_dropped(position_list: list[Position]) -> None:
    # Rule 3: a position is never dropped silently (Spec 5).
    labels = label_all(
        _playbook_of(tuple(position_list)),
        tuple(_nothing_found(position) for position in position_list),
        NO_HIDDEN,
    )
    assert [label.position_id for label in labels] == [position.id for position in position_list]


def test_missing_input_raises() -> None:
    playbook = _playbook_of((DAYS_POSITION, DEPOSIT_POSITION))
    inputs = (_nothing_found(DAYS_POSITION),)
    with pytest.raises(ValueError, match="no input"):
        label_all(playbook, inputs, NO_HIDDEN)


def test_duplicate_input_raises() -> None:
    playbook = _playbook_of((DAYS_POSITION,))
    inputs = (_nothing_found(DAYS_POSITION), _nothing_found(DAYS_POSITION))
    with pytest.raises(ValueError, match="one position"):
        label_all(playbook, inputs, NO_HIDDEN)


def test_range_with_unknown_unit_keeps_range() -> None:
    # The clause gave a range, so the reason says so even when the
    # number did not convert (decided 16 Nov 2026).
    verdicts = number_verdicts(
        PAYMENT_DAYS,
        value(number=Decimal(10), range_high=Decimal(15), unit_as_written="business days"),
        NO_HIDDEN,
    )
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].readable_value is None
    assert verdicts[0].reasons == (ReasonCode.BUSINESS_DAYS, ReasonCode.RANGE)


def test_amount_with_range_adds_range() -> None:
    # The range end counts as a last number; it is not compared with
    # the computed percentage (decided 16 Nov 2026).
    verdicts = number_verdicts(
        DEPOSIT_PERCENT,
        value(
            number=Decimal(30),
            range_high=Decimal(60),
            unit_as_written="%",
            amount=Decimal(300),
            total=Decimal(1000),
        ),
        NO_HIDDEN,
    )
    assert len(verdicts) == 2
    assert verdicts[0].level is Level.ACCEPTABLE
    assert verdicts[0].readable_value == "30"
    assert verdicts[1].level is Level.PREFERRED
    assert verdicts[1].readable_value == "60"
    assert all(verdict.reasons == (ReasonCode.RANGE,) for verdict in verdicts)


def _two_clause_item() -> tuple[LabelInput, CheckedValue, CheckedValue]:
    """A short value in clause c1 and a walk-away value in clause c2, in that order."""

    short = value(raw_value="10 days", number=Decimal(10))
    late = value(
        clause_id=ClauseId("c2"),
        raw_value="90 days",
        number=Decimal(90),
        evidence=Evidence(
            clause_id=ClauseId("c2"),
            sentence_ids=(SentenceId("c2.s1"),),
            quote=Span(start=20, end=30),
            placed=True,
        ),
    )
    item = _input(
        DAYS_POSITION,
        MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"), ClauseId("c2"))),
        values=(short, late),
    )
    return item, short, late


def test_the_deciding_evidence_comes_first() -> None:
    item, _, late = _two_clause_item()
    label = label_position(item, NO_HIDDEN)
    assert label.level is Level.WALK_AWAY
    assert label.evidence[0] == late.evidence


def test_the_deciding_value_comes_first() -> None:
    item, short, late = _two_clause_item()
    assert values_deciding_first(item, NO_HIDDEN) == (late, short)


def test_a_first_value_that_already_decides_stays_first() -> None:
    item, short, _ = _two_clause_item()
    other = value(clause_id=ClauseId("c3"), raw_value="95 days", number=Decimal(95))
    kept = _input(item.position, item.match, values=(other, short))
    assert values_deciding_first(kept, NO_HIDDEN) == (other, short)


def test_an_unsure_value_comes_before_a_clean_one() -> None:
    clean = value(raw_value="10 days", number=Decimal(10))
    vague = value(clause_id=ClauseId("c2"), raw_value="soon", number=None, vague=True)
    item = _input(
        DAYS_POSITION,
        MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"), ClauseId("c2"))),
        values=(clean, vague),
    )
    assert values_deciding_first(item, NO_HIDDEN)[0] == vague


def test_a_match_that_is_not_found_keeps_the_input_order() -> None:
    item, short, late = _two_clause_item()
    nothing = NothingFound(position_id=PositionId("1"), searches=())
    kept = _input(item.position, nothing, values=(short, late))
    assert values_deciding_first(kept, NO_HIDDEN) == (short, late)


def test_clause_ids_put_the_deciding_clause_first() -> None:
    ids = (ClauseId("c1"), ClauseId("c2"), ClauseId("c3"))
    assert clauses_deciding_first(ids, ClauseId("c2")) == (
        ClauseId("c2"),
        ClauseId("c1"),
        ClauseId("c3"),
    )
    assert clauses_deciding_first(ids, None) == ids
    assert clauses_deciding_first(ids, ClauseId("c9")) == ids


def test_range_end_in_another_unit_is_converted_too() -> None:
    # The range end uses the unit of the clause: 6 months is 180 days (Rule 6).
    verdicts = number_verdicts(
        PAYMENT_DAYS,
        value(number=Decimal(1), range_high=Decimal(6), unit_as_written="months"),
        NO_HIDDEN,
    )
    assert [verdict.readable_value for verdict in verdicts] == ["30", "180"]
    assert [verdict.level for verdict in verdicts] == [Level.ACCEPTABLE, Level.WALK_AWAY]


def test_a_total_of_one_is_a_real_total() -> None:
    # Only a total of 0 or less counts as no total (Rule 6).
    verdicts = number_verdicts(
        DEPOSIT_PERCENT,
        value(number=None, amount=Decimal(1), total=Decimal(1)),
        NO_HIDDEN,
    )
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.PREFERRED
    assert verdicts[0].readable_value == "100"
    assert verdicts[0].reasons == ()


def test_percentage_range_without_a_number_keeps_the_range() -> None:
    verdicts = number_verdicts(
        DEPOSIT_PERCENT,
        value(number=None, range_high=Decimal(60), amount=Decimal(300), total=Decimal(1000)),
        NO_HIDDEN,
    )
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.ACCEPTABLE
    assert verdicts[0].readable_value == "30"
    assert verdicts[0].reasons == (ReasonCode.RANGE,)


def test_unconvertible_unit_on_a_percentage_is_unsure() -> None:
    # A unit that does not convert makes the value unsure, even with a computed percentage (Rule 6).
    verdicts = number_verdicts(
        DEPOSIT_PERCENT,
        value(number=Decimal(30), unit_as_written="days", amount=Decimal(300), total=Decimal(1000)),
        NO_HIDDEN,
    )
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].readable_value is None
    assert verdicts[0].reasons == (ReasonCode.UNIT_UNKNOWN,)


def test_unconvertible_unit_with_a_range_keeps_both_reasons() -> None:
    # The clause gave a range, so the reason says so (decided 16 Nov 2026).
    verdicts = number_verdicts(
        DEPOSIT_PERCENT,
        value(
            number=Decimal(30),
            range_high=Decimal(60),
            unit_as_written="days",
            amount=Decimal(300),
            total=Decimal(1000),
        ),
        NO_HIDDEN,
    )
    assert len(verdicts) == 1
    assert verdicts[0].level is Level.UNSURE
    assert verdicts[0].readable_value is None
    assert set(verdicts[0].reasons) == {ReasonCode.UNIT_UNKNOWN, ReasonCode.RANGE}


def test_yes_no_nothing_found_takes_the_no_level() -> None:
    # Rule 7: a yes/no position goes to its no level, not its missing level.
    position = Position(
        id=PositionId("3"),
        topic="Paid if cancelled",
        type=PositionType.YES_NO,
        rule=PAID_IF_CANCELLED,
        missing_level=Level.UNSURE,
        why_note=None,
    )
    item = _input(position, NothingFound(position_id=PositionId("3"), searches=()))
    label = label_position(item, NO_HIDDEN)
    assert label.level is Level.WALK_AWAY
    assert label.reasons == ()


def test_unconfirmed_match_keeps_the_judged_order() -> None:
    # Only a found match reorders the judged levels; an unconfirmed one keeps the input order.
    first = judged()
    second = judged(
        clause_id=ClauseId("c11"),
        evidence=Evidence(
            clause_id=ClauseId("c11"),
            sentence_ids=(SentenceId("c11.s1"),),
            quote=Span(start=20, end=30),
            placed=True,
        ),
        level=Level.WALK_AWAY,
    )
    item = _input(
        WORDS_POSITION,
        MatchUnconfirmed(
            position_id=PositionId("10"),
            clauses_to_read=(ClauseId("c10"), ClauseId("c11")),
        ),
        judged=(first, second),
    )
    assert judged_deciding_first(item, NO_HIDDEN) == (first, second)


CONDITION_ONLY = Span(start=20, end=40)
BESIDE_THE_QUOTE = Span(start=25, end=30)


def test_hidden_text_in_the_condition_alone_makes_a_conditional_yes_unsure() -> None:
    # S10B-M1-T5 (Rule 9): the condition is checked as well as the quote.
    unreadable = UnreadableSpans(hidden=(BESIDE_THE_QUOTE,), undecodable=())
    verdict = yes_no_verdict(
        PAID_IF_CANCELLED,
        value(answer=Answer.CONDITIONAL_YES, condition=CONDITION_ONLY),
        unreadable,
    )
    assert verdict.level is Level.UNSURE
    assert ReasonCode.HIDDEN_TEXT in verdict.reasons


def test_undecodable_text_in_the_condition_alone_makes_a_conditional_yes_unsure() -> None:
    unreadable = UnreadableSpans(hidden=(), undecodable=(BESIDE_THE_QUOTE,))
    verdict = yes_no_verdict(
        PAID_IF_CANCELLED,
        value(answer=Answer.CONDITIONAL_YES, condition=CONDITION_ONLY),
        unreadable,
    )
    assert verdict.level is Level.UNSURE
    assert ReasonCode.UNDECODABLE_TEXT in verdict.reasons


def test_lookalike_text_in_the_condition_alone_makes_a_conditional_yes_unsure() -> None:
    unreadable = UnreadableSpans(hidden=(), undecodable=(), lookalike=(BESIDE_THE_QUOTE,))
    verdict = yes_no_verdict(
        PAID_IF_CANCELLED,
        value(answer=Answer.CONDITIONAL_YES, condition=CONDITION_ONLY),
        unreadable,
    )
    assert verdict.level is Level.UNSURE
    assert ReasonCode.LOOKALIKE_TEXT in verdict.reasons


def test_the_condition_check_adds_no_duplicate_reason() -> None:
    unreadable = UnreadableSpans(hidden=(Span(start=0, end=10), BESIDE_THE_QUOTE), undecodable=())
    verdict = yes_no_verdict(
        PAID_IF_CANCELLED,
        value(answer=Answer.CONDITIONAL_YES, condition=CONDITION_ONLY),
        unreadable,
    )
    assert verdict.reasons.count(ReasonCode.HIDDEN_TEXT) == 1


def test_a_conditional_yes_is_not_the_explaining_reason_when_another_unsure_reason_is_present() -> (
    None
):
    # S10B-M1-T5 (item C): a clear conditional yes is not what makes the label unsure.
    reasons = (ReasonCode.CONDITIONAL_YES, ReasonCode.UNLOADED_DOCUMENT)
    assert explaining_reason(reasons, conditional_unsure=False) is ReasonCode.UNLOADED_DOCUMENT
    assert explaining_reason(reasons, conditional_unsure=True) is ReasonCode.CONDITIONAL_YES


def test_explaining_reason_keeps_the_first_reason_when_nothing_else_is_unsure() -> None:
    assert explaining_reason((), conditional_unsure=False) is None
    assert (
        explaining_reason((ReasonCode.CONDITIONAL_YES,), conditional_unsure=False)
        is ReasonCode.CONDITIONAL_YES
    )
    assert (
        explaining_reason(
            (ReasonCode.CONDITIONAL_YES, ReasonCode.NO_VALUE), conditional_unsure=False
        )
        is ReasonCode.NO_VALUE
    )


def test_an_unsure_conditional_yes_by_its_condition_is_the_explaining_reason() -> None:
    unclear = value(
        answer=Answer.CONDITIONAL_YES,
        reasons=(),
        condition=Span(start=20, end=40),
    )
    assert unsure_by_condition(PAID_IF_CANCELLED, unclear) is True
    clear = value(answer=Answer.CONDITIONAL_YES, reasons=(ReasonCode.CONDITION_CLEAR,))
    assert unsure_by_condition(PAID_IF_CANCELLED, clear) is False
    assert unsure_by_condition(PAID_IF_CANCELLED, value(answer=Answer.YES)) is False
