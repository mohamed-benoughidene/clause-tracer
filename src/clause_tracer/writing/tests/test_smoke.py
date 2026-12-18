import pytest

from clause_tracer.writing.__main__ import main


def test_main_returns_zero() -> None:
    assert main() == 0


def test_main_prints_the_sample(capsys: pytest.CaptureFixture[str]) -> None:
    assert main() == 0
    assert capsys.readouterr().out == (
        "text: Invoices will be paid within 30 days of the invoice date.\nfindings: none\n"
    )
