"""Turning one extraction reply value into a CheckedValue (S8-M5-T2)."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from decimal import Decimal

from clause_tracer.checking.replies import ExtractedValue
from clause_tracer.checking.sent_text import SentText, build_sent_text
from clause_tracer.checking.tests.support import one_clause_document
from clause_tracer.checking.values import check_value
from clause_tracer.core import (
    Answer,
    CheckedValue,
    Clause,
    Direction,
    Document,
    Glyph,
    HiddenReason,
    HiddenText,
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
) -> tuple[CheckedValue, bool]:
    return check_value(
        position_id=POSITION,
        item=item,
        clause=clause,
        sent=sent,
        sentence_spans=sentence_spans,
        map_to_original=map_to_original,
        document=document,
    )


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
