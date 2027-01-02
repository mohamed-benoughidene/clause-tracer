"""Turning one extraction reply value into a CheckedValue (S8-M5-T2).

The reply is untrusted (D4). The quote is checked once, inside the cited
sentences of the sent text; its span is mapped back to the original file
through the two maps; and the last check before drawing runs there. Code
reads the number, the unit and the start point. The model never decides a
label.
"""

import re
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from clause_tracer.checking.evidence import build_evidence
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
from clause_tracer.checking.word_search import WordList
from clause_tracer.core import (
    Answer,
    CheckedValue,
    Clause,
    Document,
    PositionId,
    ReasonCode,
    SentenceId,
    Span,
    sort_reasons,
)

# The label rules add these two from the parsed value; extraction does not.
_NOT_COPIED: Final[frozenset[ReasonCode]] = frozenset(
    {ReasonCode.VAGUE_WORDING, ReasonCode.NO_VALUE}
)


# The whole word "unlimited" that does not follow "not" (S10B-M1-T3).
_UNLIMITED_WORD: Final[re.Pattern[str]] = re.compile(r"(?<!\bnot\s)\bunlimited\b", re.IGNORECASE)

_TOPIC_WORD: Final[re.Pattern[str]] = re.compile(r"[A-Za-z]{4,}")
CONDITION_WORDS_PATH: Final[Path] = Path(__file__).parent / "templates" / "condition_words.toml"


@dataclass(frozen=True, slots=True, kw_only=True)
class _ConditionWords:
    """The words of sheet C: permission words, exception words, and groups of close forms."""

    permission: tuple[str, ...]
    exception: tuple[str, ...]
    common: frozenset[str]
    close_forms: tuple[tuple[str, ...], ...]


def _load_condition_words(path: Path) -> _ConditionWords:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return _ConditionWords(
        permission=tuple(data["permission"]),
        exception=tuple(data["exception"]),
        common=frozenset(word.casefold() for word in data["common"]),
        close_forms=tuple(tuple(group) for group in data["close_forms"]),
    )


_CONDITION_WORDS: Final[_ConditionWords] = _load_condition_words(CONDITION_WORDS_PATH)


def position_terms(topic: str, word_list: WordList | None) -> tuple[str, ...]:
    """The terms of a position that a condition can share (S10B-M1-T5).

    Topic words of four letters or more, and the search words of the position
    (`words` only; `weak_words` do not count). A position of the user's own has
    no search words, so only its topic counts.
    """

    topic_words = tuple(
        word
        for word in (match.group(0).casefold() for match in _TOPIC_WORD.finditer(topic))
        if word not in _CONDITION_WORDS.common
    )
    search_words = () if word_list is None else word_list.words
    return (*topic_words, *search_words)


def _word_pattern(word: str) -> re.Pattern[str]:
    """A whole-word pattern; a word ending in * matches any ending; spaces match any run."""

    folded = word.casefold()
    if folded.endswith("*"):
        body = re.escape(folded[:-1]) + r"\w*"
    else:
        body = r"\s+".join(re.escape(part) for part in folded.split())
    return re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)


def _close_form_words(terms: Sequence[str]) -> tuple[str, ...]:
    """Every word of each close-form group that one of the terms belongs to."""

    words: list[str] = []
    for group in _CONDITION_WORDS.close_forms:
        members = [_word_pattern(member) for member in group]
        if any(pattern.fullmatch(term) for term in terms for pattern in members):
            words.extend(group)
    return tuple(words)


def _condition_is_clear(condition: str, terms: Sequence[str]) -> bool:
    """True when the condition holds no permission word and a word of the position."""

    if any(_word_pattern(word).search(condition) for word in _CONDITION_WORDS.permission):
        return False
    shared = (*terms, *_close_form_words(terms))
    return any(_word_pattern(word).search(condition) for word in shared)


def holds_exception_word(text: str) -> bool:
    """True when the text holds an exception word of sheet C (S10B-M2-T3).

    Whole words, case ignored, spaces match any run of white space. A word
    that ends in * matches any ending.
    """

    return any(_word_pattern(word).search(text) for word in _CONDITION_WORDS.exception)


def _quote_says_unlimited(quote: str) -> bool:
    """True when the quote holds the whole word "unlimited", not after "not"."""

    return _UNLIMITED_WORD.search(quote) is not None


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


def check_value(
    *,
    position_id: PositionId,
    item: ExtractedValue,
    clause: Clause,
    sent: SentText,
    sentence_spans: Mapping[SentenceId, Span],
    map_to_original: Callable[[Span], Span | None],
    document: Document,
    condition_terms: tuple[str, ...],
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
    evidence, retry = build_evidence(
        clause=clause,
        sentence_ids=item.sentence_ids,
        quote=item.quote,
        sent=sent,
        sentence_spans=sentence_spans,
        map_to_original=map_to_original,
        document=document,
    )

    parsed = parse_value_text(item.raw_value or "")
    # S10B-M1-T3: a confirmed quote that says "unlimited" counts when the value has no number.
    quote_unlimited = (
        evidence is not None and parsed.number is None and _quote_says_unlimited(item.quote)
    )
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
    if _is_days_value(unit):
        cited_text = "" if region is None else sent.text[region.start : region.end]
        reasons.extend(start_point_reasons(start_point, cited_text=cited_text))

    answer = _answer(item.answer)
    condition: Span | None = None
    if item.condition_quote and region is not None:
        found_condition = check_quote(sent.text, region, item.condition_quote)
        if isinstance(found_condition, QuoteFound):
            condition = map_to_original(map_sent_span(sent, found_condition.span))
    if answer is Answer.CONDITIONAL_YES and condition is None:
        answer = Answer.UNCLEAR
    if answer is Answer.CONDITIONAL_YES and _condition_is_clear(
        item.condition_quote or "", condition_terms
    ):
        # S10B-M1-T5 (C4): a clear condition lets a no that is a walk-away give a firm label.
        reasons.append(ReasonCode.CONDITION_CLEAR)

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
            unlimited=parsed.unlimited or quote_unlimited,
        ),
        retry,
    )
