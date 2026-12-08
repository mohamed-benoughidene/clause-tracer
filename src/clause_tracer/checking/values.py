"""Turning one extraction reply value into a CheckedValue (S8-M5-T2).

The reply is untrusted (D4). The quote is checked once, inside the cited
sentences of the sent text; its span is mapped back to the original file
through the two maps; and the last check before drawing runs there. Code
reads the number, the unit and the start point. The model never decides a
label.
"""

from collections.abc import Callable, Mapping
from typing import Final

from clause_tracer.checking.number_text import (
    find_numbers,
    number_is_in_quote,
    parse_amount_text,
    parse_value_text,
)
from clause_tracer.checking.quote_check import QuoteFound, check_quote
from clause_tracer.checking.replies import ExtractedValue
from clause_tracer.checking.sent_text import SentText, map_sent_span
from clause_tracer.checking.start_points import start_point_reasons
from clause_tracer.core import (
    PLACEHOLDER_CLOSE,
    PLACEHOLDER_OPEN,
    Answer,
    CheckedValue,
    Clause,
    Document,
    DrawFailure,
    DrawRefused,
    Evidence,
    PositionId,
    ReasonCode,
    SentenceId,
    Span,
    check_before_drawing,
    sort_reasons,
)

# A refusal by the page-box half keeps the evidence, unplaced; a refusal by
# the text half drops it (ADR 0012, system design 4.2).
PAGE_BOX_FAILURES: Final[frozenset[DrawFailure]] = frozenset(
    {
        DrawFailure.CHAR_MAP_LENGTH,
        DrawFailure.GLYPH_MISSING,
        DrawFailure.PAGE_MISMATCH,
        DrawFailure.PAGE_UNKNOWN,
        DrawFailure.BOX_OUTSIDE_PAGE,
    }
)


def _holds_marker(quote_text: str) -> bool:
    """True when the quote holds a placeholder open or close marker."""

    return PLACEHOLDER_OPEN in quote_text or PLACEHOLDER_CLOSE in quote_text


# The label rules add these two from the parsed value; extraction does not.
_NOT_COPIED: Final[frozenset[ReasonCode]] = frozenset(
    {ReasonCode.VAGUE_WORDING, ReasonCode.NO_VALUE}
)


def _answer(text: str | None) -> Answer | None:
    """The reply's answer text as an Answer, or None when it is not a member."""

    if text is None:
        return None
    try:
        return Answer(text)
    except ValueError:
        return None


def _is_days_value(unit: str | None) -> bool:
    """True when the unit as written names days (calendar, business or working)."""

    return unit is not None and "day" in unit.casefold()


def _start_point_of_quote(quote: str, unit: str | None) -> str:
    """The text after the last number and its unit of a quote.

    A start point usually follows the period (`within 60 days of delivery`),
    so only that tail is classified. A quote with nothing after the period
    gives empty text, which reads as NOT_GIVEN and adds no reason (Spec 5,
    rule 5).
    """

    tokens = find_numbers(quote)
    if not tokens:
        return ""
    rest = quote[tokens[-1].end :]
    if unit:
        after_spaces = rest.lstrip(" ")
        if after_spaces.casefold().startswith(unit.casefold()):
            rest = after_spaces[len(unit) :]
    return rest


def _region(
    sentence_ids: tuple[SentenceId, ...], sentence_spans: Mapping[SentenceId, Span]
) -> Span | None:
    """The union span of the cited sentences, or None when none has a span."""

    spans = [sentence_spans[sentence_id] for sentence_id in sentence_ids]
    if not spans:
        return None
    return Span(
        start=min(span.start for span in spans),
        end=max(span.end for span in spans),
    )


def place_evidence(
    *,
    document: Document,
    clause: Clause,
    candidate: Evidence,
    quote_text: str,
) -> Evidence | None:
    """Run the last check before drawing and keep the evidence it allows.

    Input:   the original document; its clause; the candidate evidence, whose
             quote is a span of the original file; the quote as the AI wrote
             it (sent text).
    Output:  the candidate when the check allows it; an unplaced copy when the
             refusal is a page-box failure (PAGE_BOX_FAILURES); None when the
             refusal is any other failure. When the first check refuses a
             quote that holds a placeholder marker, the check runs once more
             with the original wording of the candidate span, and that result
             counts. A quote without a marker is checked only once.
    Raises:  nothing.
    Effects: none (T1).
    """

    decision = check_before_drawing(document, clause, candidate, quote_text)
    if isinstance(decision, DrawRefused) and _holds_marker(quote_text):
        original_text = document.text[candidate.quote.start : candidate.quote.end]
        decision = check_before_drawing(document, clause, candidate, original_text)
    if not isinstance(decision, DrawRefused):
        return candidate
    if decision.failure not in PAGE_BOX_FAILURES:
        return None
    return Evidence(
        clause_id=candidate.clause_id,
        sentence_ids=candidate.sentence_ids,
        quote=candidate.quote,
        placed=False,
    )


def check_value(
    *,
    position_id: PositionId,
    item: ExtractedValue,
    clause: Clause,
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
) -> tuple[CheckedValue, bool]:
    """Check one reply value and read it.

    Input:   the position id; one value of the reply; its clause record; the
             sent text; the span of every sentence in the sent text's
             coordinates; the callable that maps a span of the placeholder
             text to the original file (None when it has no place); the
             original document.
    Output:  the CheckedValue, and True when the quote check failed, so the
             caller may ask once more. Unknown sentence ids count as a failed
             quote check. A quote confirmed in the sent text but refused by
             the text half of the last check keeps no evidence; a refusal by
             the page-box half keeps the evidence with placed false.
    Raises:  nothing of its own; a bug in the maps crashes loudly.
    Effects: none (T1).
    """

    known_sentences = {sentence.id for sentence in clause.sentences}
    cited = tuple(
        SentenceId(sentence_id)
        for sentence_id in item.sentence_ids
        if SentenceId(sentence_id) in known_sentences and SentenceId(sentence_id) in sentence_spans
    )
    region = _region(cited, sentence_spans)
    evidence: Evidence | None = None
    retry = region is None
    if region is not None:
        found = check_quote(sent.text, region, item.quote)
        if not isinstance(found, QuoteFound):
            retry = True
        else:
            original = map_to_original(map_sent_span(sent, found.span))
            if original is not None:
                candidate = Evidence(
                    clause_id=clause.id,
                    sentence_ids=cited,
                    quote=original,
                    placed=True,
                )
                evidence = place_evidence(
                    document=document,
                    clause=clause,
                    candidate=candidate,
                    quote_text=item.quote,
                )

    parsed = parse_value_text(item.raw_value or "")
    vague = item.vague or ReasonCode.VAGUE_WORDING in parsed.reasons
    reasons = [reason for reason in parsed.reasons if reason not in _NOT_COPIED]
    unit = item.unit_as_written or parsed.unit_as_written
    if parsed.number is not None and not number_is_in_quote(parsed.number, item.quote):
        reasons.append(ReasonCode.NUMBER_NOT_IN_QUOTE)
    if parsed.range_high is not None and not number_is_in_quote(parsed.range_high, item.quote):
        reasons.append(ReasonCode.NUMBER_NOT_IN_QUOTE)
    start_point = item.start_point_as_written
    if not start_point and _is_days_value(unit):
        start_point = _start_point_of_quote(item.quote, unit)
    reasons.extend(start_point_reasons(start_point))

    answer = _answer(item.answer)
    condition: Span | None = None
    if item.condition_quote and region is not None:
        found_condition = check_quote(sent.text, region, item.condition_quote)
        if isinstance(found_condition, QuoteFound):
            condition = map_to_original(map_sent_span(sent, found_condition.span))
    if answer is Answer.CONDITIONAL_YES and condition is None:
        answer = Answer.UNCLEAR

    return (
        CheckedValue(
            position_id=position_id,
            clause_id=clause.id,
            evidence=evidence,
            raw_value=item.raw_value,
            number=parsed.number,
            range_high=parsed.range_high,
            unit_as_written=unit,
            start_point_as_written=item.start_point_as_written,
            answer=answer,
            condition=condition,
            vague=vague,
            amount=parse_amount_text(item.amount_text) if item.amount_text else None,
            total=parse_amount_text(item.total_text) if item.total_text else None,
            reasons=sort_reasons(reasons),
            unlimited=parsed.unlimited,
        ),
        retry,
    )
