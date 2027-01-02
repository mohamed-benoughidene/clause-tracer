"""Turning one extraction reply value into a CheckedValue (S8-M5-T2)."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from decimal import Decimal

from clause_tracer.checking.replies import ExtractedValue
from clause_tracer.checking.sent_text import SentText, build_sent_text
from clause_tracer.checking.tests.support import one_clause_document
from clause_tracer.checking.values import check_value, position_terms
from clause_tracer.checking.word_search import WordList
from clause_tracer.core import (
    Answer,
    CheckedValue,
    Clause,
    Direction,
    Document,
    Glyph,
    HiddenReason,
    HiddenText,
    Level,
    NumberRule,
    Page,
    PageBox,
    PlaceholderText,
    PositionId,
    ReasonCode,
    Segment,
    SegmentKind,
    SentenceId,
    Span,
    Unit,
    UnreadableSpans,
    number_verdicts,
)

POSITION = PositionId("1")


def _item(**changes: object) -> ExtractedValue:
    fields: dict[str, object] = {
        "clause_id": "c1",
        "sentence_ids": ["c1.s1"],
        "quote": "",
        "raw_value": None,
        "unit_as_written": None,
        "start_point_as_written": None,
        "answer": None,
        "condition_quote": None,
        "vague": False,
        "amount_text": None,
        "total_text": None,
    }
    fields.update(changes)
    return ExtractedValue.model_validate(fields)


def _identity_sent(text: str) -> SentText:
    return SentText(
        text=text,
        to_placeholder=tuple(range(len(text))),
        to_placeholder_end=tuple(range(1, len(text) + 1)),
    )


def _setup(text: str) -> tuple[Document, Clause, SentText, dict[SentenceId, Span]]:
    document, clause = one_clause_document(text)
    spans = {clause.sentences[0].id: Span(start=0, end=len(text))}
    return document, clause, _identity_sent(text), spans


def _check(
    item: ExtractedValue,
    *,
    document: Document,
    clause: Clause,
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None] = lambda span: span,
    condition_terms: tuple[str, ...] = (),
) -> tuple[CheckedValue, bool]:
    return check_value(
        position_id=POSITION,
        item=item,
        clause=clause,
        sent=sent,
        sentence_spans=sentence_spans,
        map_to_original=map_to_original,
        document=document,
        condition_terms=condition_terms,
    )


def _conditional(condition: str, *, terms: tuple[str, ...]) -> CheckedValue:
    """A conditional yes whose quoted condition is `condition`, in one sentence."""

    text = f"The fee is payable if {condition}."
    document, clause, sent, spans = _setup(text)
    value, _ = _check(
        _item(quote=text, answer="conditional_yes", condition_quote=condition),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
        condition_terms=terms,
    )
    return value


PERMISSION_CONDITIONS = (
    "the client cancels with consent",
    "the client cancels with approval",
    "the client cancels with permission",
    "the client cancels when agreed",
    "the client cancels by agreement of both parties",
    "the client cancels at its discretion",
    "the client cancels when authorised",
)


def test_each_permission_word_keeps_a_conditional_yes_unsure() -> None:
    # S10B-M1-T5: sheet C, permission words (any ending for the stems).
    for condition in PERMISSION_CONDITIONS:
        value = _conditional(condition, terms=("cancel",))
        assert value.answer is Answer.CONDITIONAL_YES, condition
        assert ReasonCode.CONDITION_CLEAR not in value.reasons, condition


def test_a_condition_with_a_word_of_the_position_is_clear() -> None:
    value = _conditional("the client cancels the contract", terms=("cancel",))
    assert value.answer is Answer.CONDITIONAL_YES
    assert ReasonCode.CONDITION_CLEAR in value.reasons


def test_a_close_form_of_a_position_word_counts() -> None:
    # "paid" is a close form of "payment" (sheet C), so "payable" counts.
    value = _conditional("the contract is cancelled", terms=("payment",))
    assert ReasonCode.CONDITION_CLEAR not in value.reasons
    value = _conditional("the fee is payable", terms=("paid",))
    assert ReasonCode.CONDITION_CLEAR in value.reasons


def test_a_condition_with_no_word_of_the_position_stays_unsure() -> None:
    # An invented condition: "only if the Client is satisfied".
    value = _conditional("only if the Client is satisfied", terms=("paid", "cancel"))
    assert value.answer is Answer.CONDITIONAL_YES
    assert ReasonCode.CONDITION_CLEAR not in value.reasons


def test_position_terms_take_topic_words_and_search_words() -> None:
    terms = position_terms(
        "Paid if I cancel",
        WordList(words=("late fee",), weak_words=("fee",)),
    )
    assert "paid" in terms
    assert "cancel" in terms
    assert "late fee" in terms
    assert "fee" not in terms
    assert "if" not in terms


STARTER_TOPIC_4 = "Paid for work done if the other side cancels"
STARTER_TOPIC_7A = "Ownership passes only after full payment"


def test_function_words_of_a_topic_do_not_make_a_condition_clear() -> None:
    # S10B-M1-T5: "only" and "other" are common words, not topic words.
    terms_7a = position_terms(STARTER_TOPIC_7A, None)
    terms_4 = position_terms(STARTER_TOPIC_4, None)
    assert "only" not in terms_7a
    assert "full" not in terms_7a
    assert "other" not in terms_4
    assert "side" not in terms_4
    value = _conditional("only if the Client is satisfied", terms=terms_7a)
    assert value.answer is Answer.CONDITIONAL_YES
    assert ReasonCode.CONDITION_CLEAR not in value.reasons
    value = _conditional("provided the other party agrees", terms=terms_4)
    assert value.answer is Answer.CONDITIONAL_YES
    assert ReasonCode.CONDITION_CLEAR not in value.reasons


def test_a_real_word_of_the_topic_still_makes_a_condition_clear() -> None:
    value = _conditional(
        "only after the Client has paid in full", terms=position_terms(STARTER_TOPIC_7A, None)
    )
    assert ReasonCode.CONDITION_CLEAR in value.reasons


def test_common_words_are_never_dropped_from_search_words() -> None:
    # The owner's list drops words from topic words only.
    terms = position_terms("Cover", WordList(words=("only",), weak_words=()))
    assert "only" in terms


def test_good_number_value() -> None:
    text = "Payment is due within 30 days of the invoice date."
    document, clause, sent, spans = _setup(text)
    value, retry = _check(
        _item(quote="within 30 days", raw_value="30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert retry is False
    assert value.number == Decimal(30)
    assert value.unit_as_written == "days"
    assert value.reasons == ()
    assert value.evidence is not None
    assert value.evidence.placed is True
    quote = value.evidence.quote
    assert text[quote.start : quote.end] == "within 30 days"


def test_quote_not_in_text_gives_no_evidence_and_asks_for_a_retry() -> None:
    document, clause, sent, spans = _setup("Payment is due within 30 days.")
    value, retry = _check(
        _item(quote="within 45 days", raw_value="45 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert retry is True
    assert value.evidence is None


def test_quote_twice_in_the_cited_sentences_is_refused() -> None:
    document, clause, sent, spans = _setup("30 days now, and 30 days later.")
    value, retry = _check(
        _item(quote="30 days", raw_value="30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert retry is True
    assert value.evidence is None


def test_number_not_in_quote_keeps_the_number_and_adds_the_reason() -> None:
    document, clause, sent, spans = _setup("Payment is due within 130 days.")
    value, _ = _check(
        _item(quote="within 130 days", raw_value="30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.number == Decimal(30)
    assert ReasonCode.NUMBER_NOT_IN_QUOTE in value.reasons


def test_vague_text_sets_vague_and_no_number() -> None:
    document, clause, sent, spans = _setup("Payment is due within a reasonable time.")
    value, _ = _check(
        _item(quote="within a reasonable time", raw_value="up to 30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.vague is True
    assert value.number is None
    assert ReasonCode.VAGUE_WORDING not in value.reasons


def test_none_reads_as_zero() -> None:
    document, clause, sent, spans = _setup("No fee is due.")
    value, _ = _check(
        _item(quote="No fee is due", raw_value="none"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.number == Decimal(0)


def test_unlimited_sets_the_flag() -> None:
    document, clause, sent, spans = _setup("Liability is unlimited.")
    value, _ = _check(
        _item(quote="Liability is unlimited", raw_value="unlimited"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.unlimited is True


def test_unlimited_in_a_quote_with_no_number_sets_the_flag() -> None:
    # S10B-M1-T3: the whole word "unlimited" in the confirmed quote counts.
    document, clause, sent, spans = _setup("Liability is unlimited.")
    value, _ = _check(
        _item(quote="Liability is unlimited", raw_value=None),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.number is None
    assert value.unlimited is True


def test_not_unlimited_in_a_quote_does_not_set_the_flag() -> None:
    document, clause, sent, spans = _setup("Liability is not unlimited.")
    value, _ = _check(
        _item(quote="Liability is not unlimited", raw_value=None),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.unlimited is False


def test_a_number_in_the_value_wins_over_unlimited_in_the_quote() -> None:
    text = "Liability is unlimited, or 30 days."
    document, clause, sent, spans = _setup(text)
    value, _ = _check(
        _item(quote="Liability is unlimited, or 30 days", raw_value="30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.number == Decimal(30)
    assert value.unlimited is False


def test_unlimited_in_a_quote_stays_unsure_when_higher_is_better() -> None:
    # Spec 5 Rule 1: unlimited when higher is better is unclear.
    document, clause, sent, spans = _setup("Liability is unlimited.")
    value, _ = _check(
        _item(quote="Liability is unlimited", raw_value=None),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    rule = NumberRule(
        unit=Unit.DAYS,
        direction=Direction.HIGHER_IS_BETTER,
        preferred_limit=Decimal(30),
        acceptable_limit=Decimal(15),
    )
    verdicts = number_verdicts(rule, value, UnreadableSpans(hidden=(), undecodable=()))
    assert [verdict.level for verdict in verdicts] == [Level.UNSURE]


def test_other_start_point_adds_the_reason() -> None:
    document, clause, sent, spans = _setup("Payment is due within 30 days after acceptance.")
    value, _ = _check(
        _item(
            quote="within 30 days after acceptance",
            raw_value="30 days",
            start_point_as_written="acceptance",
        ),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert ReasonCode.OTHER_START_POINT in value.reasons


def test_a_start_point_of_a_value_in_months_adds_no_reason() -> None:
    document, clause, sent, spans = _setup("The term is 12 months after this agreement ends.")
    value, _ = _check(
        _item(
            quote="12 months after this agreement ends",
            raw_value="12 months",
            unit_as_written="months",
            start_point_as_written="after this agreement ends",
        ),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert ReasonCode.OTHER_START_POINT not in value.reasons


def test_a_start_point_of_a_value_without_a_unit_adds_no_reason() -> None:
    document, clause, sent, spans = _setup("The fee is 12 after this agreement ends.")
    value, _ = _check(
        _item(
            quote="12 after this agreement ends",
            raw_value="12",
            start_point_as_written="after this agreement ends",
        ),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert ReasonCode.OTHER_START_POINT not in value.reasons


def test_a_missing_start_point_is_read_from_the_quote() -> None:
    document, clause, sent, spans = _setup("Payment is due within 60 days of delivery.")
    value, _ = _check(
        _item(quote="within 60 days of delivery", raw_value="60 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert ReasonCode.OTHER_START_POINT in value.reasons


def test_no_start_point_anywhere_adds_no_reason() -> None:
    document, clause, sent, spans = _setup("Payment is due within 60 days.")
    value, _ = _check(
        _item(quote="within 60 days", raw_value="60 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.reasons == ()


def test_business_days_unit_is_kept_as_written() -> None:
    document, clause, sent, spans = _setup("Payment is due within 30 business days.")
    value, _ = _check(
        _item(quote="within 30 business days", raw_value="30 business days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.unit_as_written == "business days"
    rule = NumberRule(
        unit=Unit.DAYS,
        direction=Direction.LOWER_IS_BETTER,
        preferred_limit=Decimal(15),
        acceptable_limit=Decimal(30),
    )
    verdicts = number_verdicts(rule, value, UnreadableSpans(hidden=(), undecodable=()))
    assert any(ReasonCode.BUSINESS_DAYS in verdict.reasons for verdict in verdicts)


def test_range_needs_both_ends_in_the_quote() -> None:
    document, clause, sent, spans = _setup("Payment is due within 15 days.")
    value, _ = _check(
        _item(quote="within 15 days", raw_value="15 to 30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.number == Decimal(15)
    assert value.range_high == Decimal(30)
    assert ReasonCode.NUMBER_NOT_IN_QUOTE in value.reasons


def test_page_box_refusal_keeps_the_evidence_unplaced() -> None:
    text = "Payment is due within 30 days."
    document, clause, sent, spans = _setup(text)
    outside = replace(
        document,
        glyphs=(Glyph(page=1, box=PageBox(page=1, x0=0, top=0, x1=10, bottom=10)),),
        pages=(Page(number=1, width=5, height=5),),
        char_map=tuple(0 for _ in text),
    )
    value, _ = _check(
        _item(quote="within 30 days", raw_value="30 days"),
        document=outside,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.evidence is not None
    assert value.evidence.placed is False


def test_text_half_refusal_drops_the_evidence() -> None:
    document, clause, sent, spans = _setup("Payment is due within 30 days.")

    def somewhere_else(span: Span) -> Span | None:
        return Span(start=0, end=8)

    value, retry = _check(
        _item(quote="within 30 days", raw_value="30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
        map_to_original=somewhere_else,
    )
    assert value.evidence is None
    assert retry is False


def test_condition_quote_failure_turns_conditional_yes_into_unclear() -> None:
    document, clause, sent, spans = _setup("Payment is due within 30 days.")
    value, _ = _check(
        _item(
            quote="within 30 days",
            raw_value="30 days",
            answer="conditional_yes",
            condition_quote="if the other side cancels",
        ),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert value.condition is None
    assert value.answer is Answer.UNCLEAR


def test_the_span_is_in_the_original_file_after_a_placeholder_and_a_marker() -> None:
    original = "Acme Ltd shall pay within 30 days."
    document, clause = one_clause_document(original)
    placeholder = PlaceholderText(
        text="⟦Company 1⟧ shall pay within 30 days.",
        entities=(),
        segments=(
            Segment(
                kind=SegmentKind.ENTITY,
                sent=Span(start=0, end=11),
                original=Span(start=0, end=8),
                entity_id="e1",
            ),
            Segment(
                kind=SegmentKind.COPY,
                sent=Span(start=11, end=36),
                original=Span(start=8, end=33),
                entity_id=None,
            ),
        ),
    )
    hidden = HiddenText(span=Span(start=8, end=14), reason=HiddenReason.TINY_FONT, boxes=())
    sent = build_sent_text(placeholder, (hidden,), ())

    def to_original(span: Span) -> Span | None:
        for segment in placeholder.segments:
            covers = segment.sent.start <= span.start and span.end <= segment.sent.end
            if not covers:
                continue
            if segment.kind is SegmentKind.ENTITY:
                return segment.original
            offset = span.start - segment.sent.start
            return Span(
                start=segment.original.start + offset,
                end=segment.original.start + offset + (span.end - span.start),
            )
        return None

    value, retry = _check(
        _item(quote="pay within 30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans={clause.sentences[0].id: Span(start=0, end=len(sent.text))},
        map_to_original=to_original,
    )
    assert retry is False
    assert value.evidence is not None
    quote = value.evidence.quote
    assert original[quote.start : quote.end] == "pay within 30 days"


def test_curly_quote_in_the_reply_still_matches() -> None:
    document, clause, sent, spans = _setup("The Developer's liability is capped.")
    value, retry = _check(
        _item(quote="Developer’s liability"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert retry is False
    assert value.evidence is not None


def test_dash_difference_is_the_known_limit() -> None:
    document, clause, sent, spans = _setup("Payment is due within 15–30 days.")
    value, retry = _check(
        _item(quote="15-30 days", raw_value="15 to 30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
    )
    assert retry is True
    assert value.evidence is None


def _entity_map(segments: Sequence[Segment]) -> Callable[[Span], Span | None]:
    """A map from a placeholder span to the original file, through the segments."""

    def segment_at(index: int) -> Segment | None:
        for segment in segments:
            if segment.sent.start <= index < segment.sent.end:
                return segment
        return None

    def to_original(span: Span) -> Span | None:
        first = segment_at(span.start)
        last = segment_at(span.end - 1)
        if first is None or last is None:
            return None
        start = first.original.start
        if first.kind is SegmentKind.COPY:
            start += span.start - first.sent.start
        end = last.original.end
        if last.kind is SegmentKind.COPY:
            end = last.original.start + (span.end - last.sent.start)
        return Span(start=start, end=end)

    return to_original


def test_a_quote_that_holds_a_placeholder_keeps_its_evidence() -> None:
    entity_text = "⟦Company 1⟧"
    rest = " shall pay within 30 days."
    original = "Acme Ltd" + rest
    placeholder = entity_text + rest
    segments = (
        Segment(
            kind=SegmentKind.ENTITY,
            sent=Span(start=0, end=len(entity_text)),
            original=Span(start=0, end=len("Acme Ltd")),
            entity_id="e1",
        ),
        Segment(
            kind=SegmentKind.COPY,
            sent=Span(start=len(entity_text), end=len(placeholder)),
            original=Span(start=len("Acme Ltd"), end=len(original)),
            entity_id=None,
        ),
    )
    document, clause = one_clause_document(original)
    sent = build_sent_text(
        PlaceholderText(text=placeholder, entities=(), segments=segments), (), ()
    )
    value, retry = _check(
        _item(quote=f"{entity_text} shall pay within 30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans={clause.sentences[0].id: Span(start=0, end=len(sent.text))},
        map_to_original=_entity_map(segments),
    )
    assert retry is False
    assert value.evidence is not None
    assert value.evidence.placed is True
    quote = value.evidence.quote
    assert original[quote.start : quote.end] == "Acme Ltd shall pay within 30 days"


def test_a_quote_over_a_name_variant_keeps_its_evidence() -> None:
    entity_text = "⟦Company 1⟧"
    first_name = "Acme Ltd"
    variant = "Acme Limited"
    middle = " shall pay within 30 days, and "
    last = " must confirm."
    placeholder = entity_text + middle + entity_text + last
    original = first_name + middle + variant + last
    second_start = len(entity_text) + len(middle)
    segments = (
        Segment(
            kind=SegmentKind.ENTITY,
            sent=Span(start=0, end=len(entity_text)),
            original=Span(start=0, end=len(first_name)),
            entity_id="e1",
        ),
        Segment(
            kind=SegmentKind.COPY,
            sent=Span(start=len(entity_text), end=second_start),
            original=Span(start=len(first_name), end=len(first_name) + len(middle)),
            entity_id=None,
        ),
        Segment(
            kind=SegmentKind.ENTITY,
            sent=Span(start=second_start, end=second_start + len(entity_text)),
            original=Span(
                start=len(first_name) + len(middle),
                end=len(first_name) + len(middle) + len(variant),
            ),
            entity_id="e1",
        ),
        Segment(
            kind=SegmentKind.COPY,
            sent=Span(start=second_start + len(entity_text), end=len(placeholder)),
            original=Span(
                start=len(first_name) + len(middle) + len(variant),
                end=len(original),
            ),
            entity_id=None,
        ),
    )
    document, clause = one_clause_document(original)
    sent = build_sent_text(
        PlaceholderText(text=placeholder, entities=(), segments=segments), (), ()
    )
    value, retry = _check(
        _item(quote=f"{entity_text}{last[:-1]}"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans={clause.sentences[0].id: Span(start=0, end=len(sent.text))},
        map_to_original=_entity_map(segments),
    )
    assert retry is False
    assert value.evidence is not None
    assert value.evidence.placed is True
    quote = value.evidence.quote
    assert original[quote.start : quote.end] == "Acme Limited must confirm"


def test_a_quote_without_a_marker_keeps_the_strict_check() -> None:
    text = "Payment is due within 30 days."
    document, clause, sent, spans = _setup(text)
    value, retry = _check(
        _item(quote="within 30 days", raw_value="30 days"),
        document=document,
        clause=clause,
        sent=sent,
        sentence_spans=spans,
        map_to_original=lambda span: Span(start=0, end=14),
    )
    assert value.evidence is None
    assert retry is False


def test_a_satisfaction_condition_is_not_clear() -> None:
    # S10B-M1-T5 (item D): "satisf*" is a permission stem; the owner added it on 2 Jan 2027.
    terms = position_terms(STARTER_TOPIC_4, None)
    for condition in (
        "only for work that satisfies the Client",
        "subject to the Client's satisfaction with the work",
        "if the Client is satisfied with the work",
    ):
        value = _conditional(condition, terms=terms)
        assert value.answer is Answer.CONDITIONAL_YES, condition
        assert ReasonCode.CONDITION_CLEAR not in value.reasons, condition


def test_a_work_condition_about_the_cancellation_stays_clear() -> None:
    value = _conditional(
        "only for work completed before the cancellation",
        terms=position_terms(STARTER_TOPIC_4, None),
    )
    assert ReasonCode.CONDITION_CLEAR in value.reasons
