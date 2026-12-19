"""The customer shape and its checks (S12A-M1-T2)."""

import dataclasses

import pytest

from clause_tracer.core import MAX_CUSTOMER_NAME, Customer
from clause_tracer.core.tests.shapes_for_tests import make_customer


def _customer(**changes: object) -> Customer:
    return dataclasses.replace(make_customer("c1"), **changes)  # type: ignore[arg-type]


def test_customer_builds() -> None:
    assert make_customer("c1").name == "Atlas Media"


def test_name_of_a_hundred_characters_builds() -> None:
    assert len(_customer(name="a" * MAX_CUSTOMER_NAME).name) == 100


def test_blank_name_raises() -> None:
    with pytest.raises(ValueError, match="a customer needs a name"):
        _customer(name="   ")


def test_empty_name_raises() -> None:
    with pytest.raises(ValueError, match="a customer needs a name"):
        _customer(name="")


def test_long_name_raises() -> None:
    with pytest.raises(ValueError, match="a customer name is at most 100 characters"):
        _customer(name="a" * 101)


def test_tab_in_name_raises() -> None:
    with pytest.raises(ValueError, match="a customer name has no control characters"):
        _customer(name="At\tlas")


def test_newline_in_name_raises() -> None:
    with pytest.raises(ValueError, match="a customer name has no control characters"):
        _customer(name="At\nlas")


def test_name_with_accents_builds() -> None:
    assert _customer(name="Société Générale").name == "Société Générale"


def test_customer_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        _customer().name = "Other"  # type: ignore[misc]
