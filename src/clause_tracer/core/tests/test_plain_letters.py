"""Look-alike letters read as Latin letters (S9-M2-T1)."""

import pytest

from clause_tracer.core import plain_letters


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("Nоrthwind", "Northwind", id="cyrillic_o"),
        pytest.param("Ιan", "Ian", id="greek_capital_iota"),
        pytest.param(
            "Сергей",
            "Сергей",
            id="cyrillic_word_stays",
        ),
        pytest.param("10 O’Neil", "10 O’Neil", id="digits_stay"),
    ],
)
def test_plain_letters(text: str, expected: str) -> None:
    assert plain_letters(text) == expected
