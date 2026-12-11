"""The look-alike finder (S8-M8-T3)."""

import unicodedata

from hypothesis import given
from hypothesis import strategies as st

from clause_tracer.core import Span, find_lookalikes, fold_for_matching
from clause_tracer.core.lookalike import LookAlike
from clause_tracer.core.tests.owner_tables import TABLES_DIR, as_str, as_str_tuple, load_table
from clause_tracer.core.tests.strategies import hazard_text

LOOKALIKE_TABLE = TABLES_DIR / "lookalike.toml"
FOLD_TABLE = TABLES_DIR / "match_fold.toml"

LOOKALIKE_KEYS = frozenset({"id", "text", "flagged"})
FOLD_KEYS = frozenset({"id", "text", "expected"})

_TABLE = load_table(LOOKALIKE_TABLE, case_keys=LOOKALIKE_KEYS, required=LOOKALIKE_KEYS)
_ROWS = list(_TABLE.cases)
_FOLD_ROWS = {
    str(row["id"]): row
    for row in load_table(FOLD_TABLE, case_keys=FOLD_KEYS, required=FOLD_KEYS).cases
}

# The four pairs of S8-M8-T1: a zero and O, l and 1, I and l, Cyrillic a and Latin a.
_FOLD_PAIR_IDS = (
    "zero-is-not-o",
    "l-is-not-one",
    "capital-i-is-not-l",
    "cyrillic-a-is-not-latin-a",
)


def _is_word_character(character: str) -> bool:
    category = unicodedata.category(character)
    return category[0] in {"L", "M"} or category in {"Cf", "Nd"} or character == "'"


def _word(text: str, item: LookAlike) -> str:
    return text[item.span.start : item.span.end]


def _has_latin_letter_or_digit(word: str) -> bool:
    return any(
        unicodedata.name(character, "").startswith("LATIN")
        or unicodedata.category(character) == "Nd"
        for character in word
    )


def test_lookalike_table() -> None:
    for row in _ROWS:
        text = as_str(row["text"], f"case {row['id']} text")
        expected = as_str_tuple(row["flagged"], f"case {row['id']} flagged")

        found = tuple(_word(text, item) for item in find_lookalikes(text))

        assert found == expected, str(row["id"])


def test_match_key_does_not_fold_the_four_pairs() -> None:
    for case_id in _FOLD_PAIR_IDS:
        row = _FOLD_ROWS[case_id]
        text = as_str(row["text"], f"case {case_id} text")
        expected = as_str(row["expected"], f"case {case_id} expected")

        assert fold_for_matching(text).text == expected, case_id


@given(text=hazard_text())
def test_every_flagged_word_has_a_latin_letter_and_a_confusable(text: str) -> None:
    for item in find_lookalikes(text):
        word = _word(text, item)

        assert item.characters
        assert all(character in word for character in item.characters)
        assert _has_latin_letter_or_digit(word)


@given(text=st.text(alphabet=st.characters(min_codepoint=0, max_codepoint=127)))
def test_text_without_non_ascii_letters_is_never_flagged(text: str) -> None:
    assert find_lookalikes(text) == ()


@given(text=hazard_text())
def test_spans_are_code_points_of_the_text(text: str) -> None:
    earlier_end = 0
    for item in find_lookalikes(text):
        assert isinstance(item.span, Span)
        assert earlier_end <= item.span.start < item.span.end <= len(text)
        earlier_end = item.span.end


@given(text=hazard_text())
def test_a_word_is_a_run_bounded_by_space_or_punctuation(text: str) -> None:
    for item in find_lookalikes(text):
        start, end = item.span.start, item.span.end

        assert all(_is_word_character(character) for character in text[start:end])
        assert start == 0 or not _is_word_character(text[start - 1])
        assert end == len(text) or not _is_word_character(text[end])
