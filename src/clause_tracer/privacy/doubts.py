"""The five places where a finder could not be sure.

Input:   the contract, the final entities and the defined terms.
Output:  the doubts, in text order. A doubt never changes what is replaced.
Effects: none (pure; Constitution T1).
"""

import re
from collections.abc import Sequence
from typing import Final

from clause_tracer.core import (
    DefinedTerm,
    Document,
    Doubt,
    DoubtCode,
    PlaceholderEntity,
    PlaceholderKind,
    Span,
    fold_for_matching,
)
from clause_tracer.privacy._match import find_word
from clause_tracer.privacy.names import (
    COMMON_WORD_NAMES,
    NAME_STOP_WORDS,
    fold_text,
    strip_honorific,
)
from clause_tracer.privacy.people import LEAD_STOP_WORDS, LEGAL_STOP_WORDS

NO_CUE_WINDOW: Final[int] = 1500
SHORT_NAME_LETTERS: Final[int] = 2
_NAMED: Final[tuple[PlaceholderKind, ...]] = (PlaceholderKind.PERSON, PlaceholderKind.COMPANY)
_CAPITAL_WORD: Final[str] = r"[A-Z][a-z]+(?:['’-][A-Za-z]+)?"
_RUN_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?<![\w-]){_CAPITAL_WORD}(?: {_CAPITAL_WORD}){{1,2}}(?![\w-])"
)


def _folded(text: str) -> str:
    return fold_text(" ".join(text.split()))


def _one_edit_apart(first: str, second: str) -> bool:
    if first == second or abs(len(first) - len(second)) > 1:
        return False
    if len(first) == len(second):
        return sum(a != b for a, b in zip(first, second, strict=True)) == 1
    short, long = sorted((first, second), key=len)
    return any(long[:index] + long[index + 1 :] == short for index in range(len(long)))


def find_doubts(
    document: Document,
    entities: Sequence[PlaceholderEntity],
    terms: Sequence[DefinedTerm],
) -> tuple[Doubt, ...]:
    """Every doubt, sorted by place and then by code, with no duplicate."""

    text = document.text
    covered = [span for entity in entities for span in entity.spans]

    def is_free(span: Span) -> bool:
        return all(span.end <= one.start or one.end <= span.start for one in covered)

    forms: dict[tuple[str, str], tuple[PlaceholderEntity, Span]] = {}
    for entity in entities:
        for span in entity.spans:
            forms.setdefault((entity.id, _folded(text[span.start : span.end])), (entity, span))

    found: set[tuple[int, int, DoubtCode]] = set()

    def mark(span: Span, code: DoubtCode) -> None:
        found.add((span.start, span.end, code))

    listed = list(forms.items())
    for index, ((_, form), (entity, span)) in enumerate(listed):
        if entity.kind is PlaceholderKind.PERSON:
            words = strip_honorific(form.split())
            if words and sum(char.isalpha() for char in words[-1]) <= SHORT_NAME_LETTERS:
                mark(span, DoubtCode.SHORT_NAME)
        for (_, other_form), (other, other_span) in listed[index + 1 :]:
            if other.id == entity.id:
                continue
            both_named = entity.kind in _NAMED and other.kind in _NAMED
            if both_named and _one_edit_apart(form, other_form):
                mark(span, DoubtCode.NEAR_DUPLICATE)
                mark(other_span, DoubtCode.NEAR_DUPLICATE)
            if other.kind is not entity.kind and other_form == form:
                mark(span, DoubtCode.TWO_KINDS)
                mark(other_span, DoubtCode.TWO_KINDS)

    key = fold_for_matching(text)
    common = NAME_STOP_WORDS | COMMON_WORD_NAMES
    name_words = {
        word
        for (_, form), (entity, _span) in forms.items()
        if entity.kind in _NAMED and len(form.split()) > 1
        for word in form.split()
    }
    for word in sorted(name_words & common):
        for span in find_word(key, word):
            if text[span.start].isupper() and is_free(span):
                mark(span, DoubtCode.SKIPPED_COMMON)

    stop = {word.casefold() for word in LEGAL_STOP_WORDS | LEAD_STOP_WORDS | NAME_STOP_WORDS}
    stop |= {word.casefold() for term in terms for word in term.term.split()}
    runs: dict[str, list[Span]] = {}
    for match in _RUN_RE.finditer(text):
        parts = [re.split("['’]", part)[0].casefold() for part in match.group().split()]
        span = Span(start=match.start(), end=match.end())
        if is_free(span) and not any(part in stop for part in parts):
            runs.setdefault(match.group(), []).append(span)
    for spans in runs.values():
        if len(spans) == 1 and spans[0].start < NO_CUE_WINDOW:
            mark(spans[0], DoubtCode.NO_CUE_RUN)

    ordered = sorted(found, key=lambda item: (item[0], item[1], item[2].value))
    return tuple(Doubt(span=Span(start=a, end=b), code=code) for a, b, code in ordered)
