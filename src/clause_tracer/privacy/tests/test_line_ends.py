"""Files with Windows or old Mac line ends give the same finds as "\n" (S12D-M4-T8).

`read_file` keeps a text as it arrived, so a "\r\n" or a lone "\r" stays in the
text. The finders read `plain_line_ends` of the text, which has the same length,
so each span of the view is a span of the text. A span found in a "\r\n" text
may differ from the "\n" span only by a "\r" inside it; the helper below maps
each span back to the "\n" text before the two are compared.
"""

from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from clause_tracer.core import (
    Clause,
    ClauseId,
    DefinedTerm,
    Document,
    FakePiiDetector,
    Party,
    PiiSuggestion,
    PlaceholderKind,
    Sentence,
    SentenceId,
    Span,
)
from clause_tracer.privacy import PrivacyInput, find_personal_data
from clause_tracer.privacy.corrections import find_typed
from clause_tracer.privacy.doubts import find_doubts
from clause_tracer.privacy.entities import group_entities
from clause_tracer.privacy.placeholder import anonymise, restore_text
from clause_tracer.privacy.soft_breaks import plain_line_ends
from clause_tracer.privacy.tests.case_builder import make_case
from clause_tracer.privacy.tests.strategies import SETTINGS

WIDTH = 80
FILLER = "the parties agree that the services and the fees in the schedule apply to each"
PARTIES = (
    Party(name="Brightline Studio Ltd", address="14 Harbour Street, Leeds LS1 4AB", yours=False),
    Party(name="Karim Benali", address=None, yours=True),
)
TERMS = (DefinedTerm(term="Developer", definition=Span(start=0, end=1), uses=()),)


def _words_up_to(width: int) -> str:
    """Filler words, as many as fit in `width` characters."""

    words = FILLER.split()
    out = ""
    index = 0
    while True:
        candidate = words[index % len(words)] if not out else f"{out} {words[index % len(words)]}"
        if len(candidate) > width:
            return out
        out = candidate
        index += 1


def _cut_paragraph(head: str, tail: str) -> str:
    """Three lines; the first ends with `head`, the second starts with `tail`."""

    first = f"{_words_up_to(WIDTH - len(head) - 1)} {head}".strip()
    second = f"{tail} {_words_up_to(WIDTH - len(tail) - 1)}"
    third = f"{_words_up_to(WIDTH)}."
    return f"{first}\n{second}\n{third}"


def _document(text: str) -> Document:
    return replace(make_case(["placeholder"]).document, text=text)


def _case(text: str, *, parties: tuple[Party, ...] = ()) -> PrivacyInput:
    """A privacy input with one clause over the whole text."""

    clause = Clause(
        id=ClauseId("1"),
        number="1",
        heading=None,
        level=1,
        parent_id=None,
        span=Span(start=0, end=len(text)),
        numbering_source="numbers",
        sentences=(Sentence(id=SentenceId("1.s1"), span=Span(start=0, end=len(text))),),
    )
    return PrivacyInput(document=_document(text), clauses=(clause,), parties=parties, terms=TERMS)


def _lf_map(text: str) -> list[int]:
    """For each index of a "\r\n" text, the index of the same place in the text without "\r"."""

    mapped: list[int] = []
    kept = 0
    for character in text:
        mapped.append(kept)
        if character != "\r":
            kept += 1
    mapped.append(kept)
    return mapped


def _same_length_map(text: str) -> list[int]:
    """The identity map: a lone "\r" replaces "\n" one for one, so the length is the same."""

    return list(range(len(text) + 1))


def _mapped_suggestions(
    mapping: list[int], found: tuple[PiiSuggestion, ...]
) -> list[tuple[int, int, PlaceholderKind, str]]:
    """Each suggestion as (start, end, kind, source) on the "\n" text."""

    return sorted(
        (mapping[item.span.start], mapping[item.span.end], item.kind, item.source.value)
        for item in found
    )


def _lf_suggestions(text: str, parties: tuple[Party, ...] = ()) -> tuple[PiiSuggestion, ...]:
    return find_personal_data(_case(text, parties=parties), FakePiiDetector({}))


CUT_TEXTS: tuple[tuple[str, tuple[Party, ...]], ...] = (
    (_cut_paragraph("Mr Karim", "Benali"), ()),
    (_cut_paragraph("Brightline", "Studio Ltd"), ()),
    (_cut_paragraph("Brightline", "Studio Ltd"), PARTIES),
    (_cut_paragraph("14 Harbour", "Street, Leeds LS1 4AB"), ()),
    (_cut_paragraph("karim.benali", "@example.com"), ()),
    (_cut_paragraph("karim.benali@", "example.com"), ()),
    (_cut_paragraph("karim.benali@example", ".com"), ()),
    (
        "This Agreement is between Brightline\n"
        "Studio Ltd and Karim\n"
        "Benali of 14 Harbour\n"
        "Street, Leeds LS1 4AB.",
        PARTIES,
    ),
    ("Send notices to karim.benali\n@example.com.\nThe Agency keeps the notes.", ()),
)


def test_plain_line_ends_turns_crlf_into_a_space_and_a_newline() -> None:
    assert plain_line_ends("a\r\nb") == "a \nb"


def test_plain_line_ends_turns_a_lone_cr_into_a_newline() -> None:
    assert plain_line_ends("a\rb") == "a\nb"


def test_plain_line_ends_keeps_a_text_without_cr_unchanged() -> None:
    text = "one line.\nAnother line.  \n\nLast"

    assert plain_line_ends(text) == text


@given(st.text(alphabet="ab \r\n.@", max_size=60))
@SETTINGS
def test_plain_line_ends_keeps_the_length_and_has_no_cr(text: str) -> None:
    result = plain_line_ends(text)

    assert len(result) == len(text)
    assert "\r" not in result
    if "\r" not in text:
        assert result == text


def test_the_finds_of_a_crlf_text_are_the_finds_of_the_lf_text() -> None:
    for text, parties in CUT_TEXTS:
        lf = _lf_suggestions(text, parties)
        crlf_text = text.replace("\n", "\r\n")
        crlf = find_personal_data(_case(crlf_text, parties=parties), FakePiiDetector({}))

        assert _mapped_suggestions(_lf_map(crlf_text), crlf) == sorted(
            (item.span.start, item.span.end, item.kind, item.source.value) for item in lf
        ), text


def test_the_finds_of_a_lone_cr_text_are_the_finds_of_the_lf_text() -> None:
    for text, parties in CUT_TEXTS:
        lf = _lf_suggestions(text, parties)
        cr_text = text.replace("\n", "\r")
        cr = find_personal_data(_case(cr_text, parties=parties), FakePiiDetector({}))

        assert _mapped_suggestions(_same_length_map(cr_text), cr) == sorted(
            (item.span.start, item.span.end, item.kind, item.source.value) for item in lf
        ), text


def test_the_cut_name_is_found_in_a_crlf_text() -> None:
    text = _cut_paragraph("Mr Karim", "Benali").replace("\n", "\r\n")

    found = find_personal_data(_case(text), FakePiiDetector({}))

    people = [text[item.span.start : item.span.end] for item in found]
    assert "Mr Karim\r\nBenali" in people


def test_doubts_of_a_crlf_text_are_the_doubts_of_the_lf_text() -> None:
    for text, parties in CUT_TEXTS:
        crlf_text = text.replace("\n", "\r\n")
        lf_case = _case(text, parties=parties)
        crlf_case = _case(crlf_text, parties=parties)
        lf_entities = group_entities(lf_case.document, _lf_suggestions(text, parties))
        crlf_entities = group_entities(
            crlf_case.document,
            find_personal_data(crlf_case, FakePiiDetector({})),
        )
        lf_doubts = find_doubts(lf_case.document, lf_entities, TERMS)
        crlf_doubts = find_doubts(crlf_case.document, crlf_entities, TERMS)
        mapped = _lf_map(crlf_text)

        assert [
            (mapped[item.span.start], mapped[item.span.end], item.code) for item in crlf_doubts
        ] == [(item.span.start, item.span.end, item.code) for item in lf_doubts], text


def test_typed_spans_of_a_crlf_text_are_the_spans_of_the_lf_text() -> None:
    for text, _parties in CUT_TEXTS:
        crlf_text = text.replace("\n", "\r\n")
        mapped = _lf_map(crlf_text)

        for typed in ("Brightline", "Studio Ltd", "karim.benali", "Karim", "Benali"):
            lf_spans = [(item.start, item.end) for item in find_typed(text, typed)]
            crlf_spans = [
                (mapped[item.start], mapped[item.end]) for item in find_typed(crlf_text, typed)
            ]

            assert crlf_spans == lf_spans, (text, typed)


def test_the_cut_name_is_not_in_the_placeholder_text_and_restore_is_exact() -> None:
    text = _cut_paragraph("Mr Karim", "Benali").replace("\n", "\r\n")
    case = _case(text, parties=PARTIES)
    suggestions = find_personal_data(case, FakePiiDetector({}))
    entities = group_entities(case.document, suggestions)

    placeholder = anonymise(case.document, entities)

    assert "Karim" not in placeholder.text
    assert "Benali" not in placeholder.text
    assert restore_text(placeholder, case.document) == text
