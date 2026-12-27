"""Names, companies, addresses and e-mails that a line break cuts (S12D-M4-T8).

The code finders read a copy of the text in which a soft line break is a space.
Each test cuts one item at one of its spaces, in a paragraph of lines about 80
characters long, and checks that the item is still found as one item.
"""

import textwrap
from dataclasses import replace
from unittest.mock import patch

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clause_tracer.core import (
    Clause,
    ClauseId,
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
from clause_tracer.privacy.soft_breaks import soft_break_copy
from clause_tracer.privacy.tests.case_builder import make_case
from clause_tracer.privacy.tests.strategies import SETTINGS

WIDTH = 80
FILLER = "the parties agree that the services and the fees in the schedule apply to each"
PERSON_NAME = "Mr Karim Benali"
COMPANY_NAME = "Brightline Studio Ltd"
ADDRESS = "14 Harbour Street, Leeds LS1 4AB"
EMAIL = "karim.benali@example.com"
PARTIES = (
    Party(name="Brightline Studio Ltd", address="14 Harbour Street, Leeds LS1 4AB", yours=False),
    Party(name="Karim Benali", address=None, yours=True),
)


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


def _full_line(head: str, tail: str) -> str:
    """Filler words, then `head`, on one line of about 80 characters."""

    return f"{_words_up_to(WIDTH - len(head) - 1)} {head}".strip()


def _cut_paragraph(head: str, tail: str) -> str:
    """A paragraph whose second line starts with `tail`; `head` ends the first line."""

    first = _full_line(head, tail)
    second = f"{tail} {_words_up_to(WIDTH - len(tail) - 1)}"
    third = f"{_words_up_to(WIDTH)}."
    return f"{first}\n{second}\n{third}"


def _clause(number: int, start: int, end: int) -> Clause:
    return Clause(
        id=ClauseId(str(number)),
        number=str(number),
        heading=None,
        level=1,
        parent_id=None,
        span=Span(start=start, end=end),
        numbering_source="numbers",
        sentences=(Sentence(id=SentenceId(f"{number}.s1"), span=Span(start=start, end=end)),),
    )


def _case(
    text: str, *, parties: tuple[Party, ...] = (), clause_starts: tuple[int, ...] = ()
) -> PrivacyInput:
    """A privacy input over one text, with clauses that start at `clause_starts`."""

    base = make_case(["placeholder"])
    document: Document = replace(base.document, text=text)
    starts = sorted({0, *clause_starts})
    ends = [*starts[1:], len(text)]
    clauses = tuple(
        _clause(number, start, end)
        for number, (start, end) in enumerate(zip(starts, ends, strict=True), start=1)
    )
    return PrivacyInput(document=document, clauses=clauses, parties=parties, terms=())


def _found(
    text: str,
    *,
    parties: tuple[Party, ...] = (),
    clause_starts: tuple[int, ...] = (),
) -> tuple[PiiSuggestion, ...]:
    case = _case(text, parties=parties, clause_starts=clause_starts)
    return find_personal_data(case, FakePiiDetector({}))


def _texts(text: str, found: tuple[PiiSuggestion, ...], kind: PlaceholderKind) -> list[str]:
    """The found texts of one kind, with each white space run as one space."""

    return [
        " ".join(text[item.span.start : item.span.end].split())
        for item in found
        if item.kind is kind
    ]


def _raw_texts(text: str, found: tuple[PiiSuggestion, ...], kind: PlaceholderKind) -> list[str]:
    """The found texts of one kind, exactly as the text has them."""

    return [text[item.span.start : item.span.end] for item in found if item.kind is kind]


def _space_indexes(name: str) -> list[int]:
    return [index for index, character in enumerate(name) if character == " "]


def _cut_at(name: str, index: int) -> str:
    """The name, with its space at `index` written as a line break in a paragraph."""

    return _cut_paragraph(name[:index], name[index + 1 :])


@pytest.mark.parametrize("index", _space_indexes(PERSON_NAME))
def test_a_person_cut_at_each_space_is_found_as_one_item(index: int) -> None:
    text = _cut_at(PERSON_NAME, index)

    found = _found(text)

    assert [item for item in _texts(text, found, PlaceholderKind.PERSON) if "Karim" in item] == [
        "Mr Karim Benali"
    ]


@pytest.mark.parametrize("index", _space_indexes(COMPANY_NAME))
def test_a_company_cut_at_each_space_is_found_as_one_item(index: int) -> None:
    text = _cut_at(COMPANY_NAME, index)

    found = _found(text)

    assert COMPANY_NAME in _texts(text, found, PlaceholderKind.COMPANY)


@pytest.mark.parametrize("index", _space_indexes(ADDRESS))
def test_an_address_cut_at_each_space_is_found_as_one_item(index: int) -> None:
    text = _cut_at(ADDRESS, index)

    found = _found(text)

    assert ADDRESS in _texts(text, found, PlaceholderKind.ADDRESS)


@pytest.mark.parametrize("index", _space_indexes(COMPANY_NAME))
def test_a_typed_party_cut_at_each_space_is_found(index: int) -> None:
    text = _cut_at(COMPANY_NAME, index)

    found = _found(text, parties=PARTIES)

    assert COMPANY_NAME in _texts(text, found, PlaceholderKind.COMPANY)


@pytest.mark.parametrize(
    "head, tail",
    [
        ("karim.benali", "@example.com"),
        ("karim.benali@", "example.com"),
        ("karim.benali@example", ".com"),
    ],
    ids=["before-at", "after-at", "before-dot"],
)
def test_an_e_mail_cut_beside_the_at_or_before_a_dot_is_found(head: str, tail: str) -> None:
    text = _cut_paragraph(head, tail)

    found = _found(text)

    assert [item.replace("\n", "") for item in _raw_texts(text, found, PlaceholderKind.EMAIL)] == [
        EMAIL
    ]


def test_an_e_mail_in_a_short_line_is_found_across_its_break() -> None:
    text = "Send notices to karim.benali\n@example.com.\nThe Agency keeps the notes."

    found = _found(text)

    assert _raw_texts(text, found, PlaceholderKind.EMAIL) == ["karim.benali\n@example.com"]
    assert not any("Agency" in text[item.span.start : item.span.end] for item in found)


def test_an_e_mail_is_not_joined_to_the_first_word_of_the_next_line() -> None:
    text = f"{_words_up_to(WIDTH - 26)} {EMAIL}\nThe Agency keeps the notes of each visit."

    found = _found(text)

    assert [item.replace("\n", "") for item in _raw_texts(text, found, PlaceholderKind.EMAIL)] == [
        EMAIL
    ]
    assert not any("Agency" in text[item.span.start : item.span.end] for item in found)


def test_the_invented_paragraph_wrapped_at_forty_is_found_across_its_breaks() -> None:
    text = (
        "This Agreement is between Brightline\n"
        "Studio Ltd and Karim\n"
        "Benali of 14 Harbour\n"
        "Street, Leeds LS1 4AB."
    )

    found = _found(text, parties=PARTIES)

    assert "Brightline Studio Ltd" in _texts(text, found, PlaceholderKind.COMPANY)
    assert "Karim Benali" in _texts(text, found, PlaceholderKind.PERSON)
    assert "14 Harbour Street, Leeds LS1 4AB" in _texts(text, found, PlaceholderKind.ADDRESS)


def test_two_names_on_two_short_lines_of_a_signature_block_stay_two_items() -> None:
    paragraph = f"{_words_up_to(WIDTH)}.\n{_words_up_to(WIDTH)}.\n"
    text = f"{paragraph}Signed for Karim Benali\nAna Roe\n{_words_up_to(WIDTH)}."

    found = _found(text)
    people = _texts(text, found, PlaceholderKind.PERSON)

    assert not any("Benali Ana" in item or "Roe" in item and "Benali" in item for item in people)


def test_a_heading_above_a_name_is_not_joined_to_it() -> None:
    paragraph = f"{_words_up_to(WIDTH)}.\n{_words_up_to(WIDTH)}.\n"
    text = f"{paragraph}SCHEDULE OF PARTIES\nMr Karim Benali\n{_words_up_to(WIDTH)}."

    found = _found(text)

    assert "Mr Karim Benali" in _texts(text, found, PlaceholderKind.PERSON)
    assert not any("PARTIES" in text[item.span.start : item.span.end] for item in found)


def test_a_clause_start_ends_an_item() -> None:
    head = "Mr Karim"
    first = _full_line(head, "Benali")
    text = f"{first}\nBenali {_words_up_to(WIDTH - 7)}.\n{_words_up_to(WIDTH)}."
    clause_start = len(first) + 1

    found = _found(text, clause_starts=(clause_start,))

    assert not any(
        "Karim" in text[item.span.start : item.span.end]
        and "Benali" in text[item.span.start : item.span.end]
        for item in found
    )


def test_a_blank_line_ends_an_item() -> None:
    first = _full_line("Mr Karim", "Benali")
    text = f"{first}\n\nBenali {_words_up_to(WIDTH - 7)}."

    found = _found(text)

    assert not any(
        "Karim" in text[item.span.start : item.span.end]
        and "Benali" in text[item.span.start : item.span.end]
        for item in found
    )


def test_a_text_with_no_soft_break_is_not_changed() -> None:
    text = "Mr Karim Benali signs.\n\nBrightline Studio Ltd is the supplier.\nShort."

    assert soft_break_copy(text, frozenset()) == text


def test_the_copy_keeps_the_length_of_the_text() -> None:
    text = _cut_at(ADDRESS, 6) + "\n" + f"{_words_up_to(WIDTH)}."

    assert len(soft_break_copy(text, frozenset())) == len(text)


def test_the_detector_runs_once_on_the_original_text() -> None:
    text = _cut_at(COMPANY_NAME, 10)
    calls: list[str] = []

    class RecordingDetector:
        def find(self, value: str) -> tuple[PiiSuggestion, ...]:
            calls.append(value)
            return ()

    find_personal_data(_case(text), RecordingDetector())

    assert calls == [text]


def _hidden_letters(text: str, found: tuple[PiiSuggestion, ...]) -> set[int]:
    """The offsets of the letters and digits that the found spans hide."""

    return {
        index
        for item in found
        for index in range(item.span.start, item.span.end)
        if text[index].isalnum()
    }


@st.composite
def _wrapped_texts(draw: st.DrawFn) -> str:
    pool = (
        "Karim Benali",
        "Ana Roe",
        COMPANY_NAME,
        ADDRESS,
        EMAIL,
        "Brightline Studio Ltd",
    )
    words = draw(st.lists(st.sampled_from([*FILLER.split(), *pool]), min_size=5, max_size=60))
    width = draw(st.integers(min_value=30, max_value=90))
    return textwrap.fill(" ".join(words), width=width)


@SETTINGS
@given(_wrapped_texts())
def test_everything_hidden_without_the_copy_is_hidden_with_it(text: str) -> None:
    with patch(
        "clause_tracer.privacy.finding.soft_break_copy",
        side_effect=lambda value, starts: value,
    ):
        without = _found(text)
    with_copy = _found(text)

    hidden_without = _hidden_letters(text, without)
    hidden_with = _hidden_letters(text, with_copy)
    assert hidden_without <= hidden_with
