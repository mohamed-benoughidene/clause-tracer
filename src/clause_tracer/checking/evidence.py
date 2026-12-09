"""The evidence of one checked quote, shared by extraction and judging (S8-M6-T4).

The quote is checked once, inside the cited sentences of the sent text; its
span is mapped back to the original file through the two maps; and the last
check before drawing runs there. A refusal by the page-box half keeps the
evidence, unplaced; a refusal by the text half drops it (ADR 0012).
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Final

from clause_tracer.checking.quote_check import QuoteFound, check_quote
from clause_tracer.checking.sent_text import SentText, map_sent_span
from clause_tracer.core import (
    PLACEHOLDER_CLOSE,
    PLACEHOLDER_OPEN,
    Clause,
    Document,
    DrawFailure,
    DrawRefused,
    Evidence,
    SentenceId,
    Span,
    check_before_drawing,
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


def _region(
    sentence_ids: Sequence[SentenceId], sentence_spans: Mapping[SentenceId, Span]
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


def build_evidence(
    *,
    clause: Clause,
    sentence_ids: Sequence[str],
    quote: str,
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
) -> tuple[Evidence | None, bool]:
    """Check one quoted value and place it.

    Input:   the clause record; the cited sentence ids; the quote as the AI
             wrote it; the sent text; the span of every sentence in the sent
             text's coordinates; the callable that maps a span of the
             placeholder text to the original file; the original document.
    Output:  the Evidence, and True when the quote check failed, so the caller
             may ask once more. Unknown sentence ids count as a failed quote
             check. A quote confirmed in the sent text but refused by the text
             half of the last check keeps no evidence; a refusal by the
             page-box half keeps the evidence with placed false.
    Raises:  nothing of its own; a bug in the maps crashes loudly.
    Effects: none (T1).
    """

    known_sentences = {sentence.id for sentence in clause.sentences}
    cited = tuple(
        SentenceId(sentence_id)
        for sentence_id in sentence_ids
        if SentenceId(sentence_id) in known_sentences and SentenceId(sentence_id) in sentence_spans
    )
    region = _region(cited, sentence_spans)
    if region is None:
        return None, True
    found = check_quote(sent.text, region, quote)
    if not isinstance(found, QuoteFound):
        return None, True
    original = map_to_original(map_sent_span(sent, found.span))
    if original is None:
        return None, False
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
        quote_text=quote,
    )
    return evidence, False
