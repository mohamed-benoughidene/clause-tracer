"""Tests for the window planner and the merge (stage 7, S7-M2-T4)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clause_tracer.adapters.presidio.windows import (
    OVERLAP_CHARS,
    WINDOW_CHARS,
    Hit,
    Window,
    merge_hits,
    plan_windows,
)


def test_short_text_is_one_window() -> None:
    assert plan_windows("abc", size=10, overlap=2) == (Window(start=0, end=3),)


def test_empty_text_is_one_empty_window() -> None:
    assert plan_windows("", size=10, overlap=2) == (Window(start=0, end=0),)


def test_exact_size_is_one_window() -> None:
    assert plan_windows("a" * 10, size=10, overlap=2) == (Window(start=0, end=10),)


def test_breaks_at_white_space() -> None:
    text = "aaaa bbbb cccc dddd eeee"
    windows = plan_windows(text, size=12, overlap=4)
    assert windows[0] == Window(start=0, end=10)
    assert text[9] == " "
    assert windows[1].start == 5


def test_prefers_a_blank_line() -> None:
    text = "aaaaaa\n\nbb. ccc ddddddddddddddd"
    windows = plan_windows(text, size=14, overlap=7)
    assert windows[0] == Window(start=0, end=8)
    assert text[: windows[0].end].endswith("\n\n")


def test_prefers_a_line_break_to_a_sentence_end() -> None:
    text = "aaaaaaaa\nbb. ccc dddddddddddd"
    windows = plan_windows(text, size=14, overlap=7)
    assert windows[0].end == 9


def test_prefers_a_sentence_end_to_a_space() -> None:
    text = "aaaa bbb. cc dd eeeeeeeeeeeeeee"
    windows = plan_windows(text, size=14, overlap=7)
    assert windows[0] == Window(start=0, end=10)
    assert text[: windows[0].end].endswith(". ")


def test_blank_line_with_carriage_returns() -> None:
    text = "aaaaaa\r\n\r\nbb ccc ddddddddddddddd"
    windows = plan_windows(text, size=14, overlap=7)
    assert windows[0] == Window(start=0, end=10)
    assert text[: windows[0].end].endswith("\r\n\r\n")


def test_hard_cut_without_white_space() -> None:
    windows = plan_windows("a" * 30, size=10, overlap=3)
    assert windows[0] == Window(start=0, end=10)
    assert windows[1].start == 7


def test_bad_arguments() -> None:
    with pytest.raises(ValueError):
        plan_windows("abc", size=10, overlap=0)
    with pytest.raises(ValueError):
        plan_windows("abc", size=5, overlap=3)


def test_defaults_are_20000_and_1000() -> None:
    assert WINDOW_CHARS == 20_000
    assert OVERLAP_CHARS == 1_000


@given(
    text=st.text(alphabet="ab .\n\r", max_size=400),
    overlap=st.integers(2, 12),
    extra=st.integers(1, 6),
)
def test_windows_cover_and_overlap(text: str, overlap: int, extra: int) -> None:
    size = 2 * overlap + extra
    windows = plan_windows(text, size=size, overlap=overlap)
    assert windows[0].start == 0
    assert windows[-1].end == len(text)
    for before, after in zip(windows, windows[1:], strict=False):
        assert after.start > before.start
        assert before.end - after.start >= overlap
    for window in windows:
        assert window.end - window.start <= size


def test_merge_shifts_and_dedupes() -> None:
    found = [
        (Window(start=0, end=10), [Hit(start=6, end=10, entity="PERSON")]),
        (
            Window(start=6, end=16),
            [
                Hit(start=0, end=4, entity="PERSON"),
                Hit(start=5, end=9, entity="ORGANIZATION"),
            ],
        ),
    ]
    assert merge_hits(found) == (
        Hit(start=6, end=10, entity="PERSON"),
        Hit(start=11, end=15, entity="ORGANIZATION"),
    )


def test_merge_joins_a_cut_name() -> None:
    found = [
        (Window(start=0, end=10), [Hit(start=7, end=10, entity="PERSON")]),
        (Window(start=6, end=16), [Hit(start=0, end=6, entity="PERSON")]),
    ]
    assert merge_hits(found) == (Hit(start=6, end=12, entity="PERSON"),)


def test_merge_keeps_touching_hits_apart() -> None:
    found = [
        (
            Window(start=0, end=10),
            [
                Hit(start=0, end=3, entity="PERSON"),
                Hit(start=3, end=6, entity="PERSON"),
            ],
        )
    ]
    assert merge_hits(found) == (
        Hit(start=0, end=3, entity="PERSON"),
        Hit(start=3, end=6, entity="PERSON"),
    )


def test_merge_keeps_different_entities_apart() -> None:
    found = [
        (
            Window(start=0, end=10),
            [
                Hit(start=0, end=5, entity="PERSON"),
                Hit(start=0, end=5, entity="ORGANIZATION"),
            ],
        )
    ]
    assert merge_hits(found) == (
        Hit(start=0, end=5, entity="ORGANIZATION"),
        Hit(start=0, end=5, entity="PERSON"),
    )


@pytest.mark.parametrize(("start", "end"), [(-1, 3), (3, 3), (4, 3), (0, 11)])
def test_merge_rejects_a_bad_hit(start: int, end: int) -> None:
    found = [(Window(start=0, end=10), [Hit(start=start, end=end, entity="PERSON")])]
    with pytest.raises(ValueError):
        merge_hits(found)
