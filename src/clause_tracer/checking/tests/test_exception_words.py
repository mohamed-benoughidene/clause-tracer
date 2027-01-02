"""The exception words of sheet C, found in a clause (S10B-M2-T3)."""

import pytest

from clause_tracer.checking.values import holds_exception_word


@pytest.mark.parametrize(
    "text",
    [
        "Fees are due, except as stated below.",
        "An exception applies to the deposit.",
        "Exceptions are listed in clause 9.",
        "Nothing here is excluding the fee.",
        "The fee is excluded from the cap.",
        "This clause does not apply to the fee.",
        "This clause do not apply here.",
        "This clause shall not apply here.",
        "This clause will not apply here.",
        "This applies other than to the fee.",
        "The liability is uncapped.",
        "The liability is unlimited.",
        "EXCEPT for the fee, the cap applies.",
        "This does  not\napply here.",
    ],
)
def test_exception_words_are_found(text: str) -> None:
    assert holds_exception_word(text)


@pytest.mark.parametrize(
    "text",
    [
        "The price is accepted by the client.",
        "Fees are paid within 30 days.",
        "The work is excellent.",
        "Each side may exclude nothing.",
        "The deposit does apply to the fee.",
    ],
)
def test_ordinary_text_has_no_exception_word(text: str) -> None:
    assert not holds_exception_word(text)
