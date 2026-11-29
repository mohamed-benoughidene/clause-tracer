"""The wide match fold, with its index map (S2-M5-T2, question 2)."""

import unicodedata
from collections.abc import Mapping

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from clause_tracer.core import MatchKey, fold_for_matching
from clause_tracer.core.tests.owner_tables import TABLES_DIR, as_str, load_table
from clause_tracer.core.tests.strategies import hazard_text

TABLE = TABLES_DIR / "match_fold.toml"
CASE_KEYS: frozenset[str] = frozenset({"id", "text", "expected"})
REQUIRED: frozenset[str] = frozenset({"id", "text", "expected"})

_TABLE = load_table(TABLE, case_keys=CASE_KEYS, required=REQUIRED)
_ROWS: list[Mapping[str, object]] = list(_TABLE.cases)
_IDS = [str(row["id"]) for row in _ROWS]


def test_sharp_s_becomes_two_letters() -> None:
    key = fold_for_matching("Straße")

    assert key.text == "strasse"
    assert key.to_canonical == (0, 1, 2, 3, 4, 4, 5, 6)


def test_ligature_is_two_letters_from_one() -> None:
    key = fold_for_matching("ﬁne")

    assert key.text == "fine"
    assert key.to_canonical == (0, 0, 1, 2, 3)


def test_soft_hyphen_is_dropped() -> None:
    key = fold_for_matching("A\u00adB")

    assert key.text == "ab"
    assert key.to_canonical == (0, 2, 3)


# The Default_Ignorable set, from the list of stage 5 task S5-M5-T8. Each pair
# is the first and the last code point of a range.
_IGNORABLE_RANGES: tuple[tuple[int, int], ...] = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x2065),
    (0x2066, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)


def test_dropped_set_is_the_default_ignorable_set() -> None:
    for first, last in _IGNORABLE_RANGES:
        for code in range(first, last + 1):
            assert fold_for_matching(f"a{chr(code)}b").text == "ab", f"U+{code:04X}"


def test_variation_selector_does_not_change_the_letters() -> None:
    key = fold_for_matching("a\ufe0fb")

    assert key.text == "ab"
    assert key.to_canonical == (0, 2, 3)


def test_quotes_and_spaces() -> None:
    assert fold_for_matching("“Hi”  \n there").text == '"hi" there'


def test_decomposed_accent_matches_composed() -> None:
    composed = fold_for_matching("Caf\u00e9")
    decomposed = fold_for_matching("Cafe\u0301")

    assert composed.text == decomposed.text == "caf\u00e9"
    assert decomposed.to_canonical == (0, 1, 2, 3, 5)


def test_mark_after_dropped_character_is_its_own_cluster() -> None:
    key = fold_for_matching("e\u200b\u0301")

    assert key.text == "e\u0301"
    assert key.to_canonical == (0, 2, 3)


def test_empty_text() -> None:
    assert fold_for_matching("") == MatchKey(text="", to_canonical=(0,))


@pytest.mark.parametrize("row", _ROWS, ids=_IDS)
def test_match_fold_table(row: Mapping[str, object]) -> None:
    text = as_str(row["text"], f"case {row['id']} text")
    expected = as_str(row["expected"], f"case {row['id']} expected")

    assert fold_for_matching(text).text == expected


def test_match_fold_table_has_rows() -> None:
    assert len(_ROWS) >= 9


@given(text=hazard_text())
def test_map_shape(text: str) -> None:
    key = fold_for_matching(text)

    assert len(key.to_canonical) == len(key.text) + 1
    assert all(
        earlier <= later
        for earlier, later in zip(key.to_canonical, key.to_canonical[1:], strict=False)
    )
    assert key.to_canonical[-1] == len(text)
    assert all(index < len(text) for index in key.to_canonical[:-1])


def _first_at_or_after(to_canonical: tuple[int, ...], index: int) -> int:
    """The first folded position whose source index is at or after `index`."""

    for position, source in enumerate(to_canonical):
        if source >= index:
            return position
    return len(to_canonical) - 1


@given(
    text=hazard_text(),
    first=st.integers(min_value=0, max_value=1000),
    second=st.integers(min_value=0, max_value=1000),
)
def test_invariant_2_folding_a_slice_equals_slicing_the_fold(
    text: str,
    first: int,
    second: int,
) -> None:
    start = first % (len(text) + 1)
    end = second % (len(text) + 1)
    if start > end:
        start, end = end, start
    cuts_are_outside_clusters = all(
        cut == len(text) or unicodedata.combining(text[cut]) == 0 for cut in (start, end)
    )
    assume(cuts_are_outside_clusters)

    key = fold_for_matching(text)
    start_folded = _first_at_or_after(key.to_canonical, start)
    end_folded = _first_at_or_after(key.to_canonical, end)

    assert fold_for_matching(text[start:end]).text.strip(" ") == (
        key.text[start_folded:end_folded].strip(" ")
    )
