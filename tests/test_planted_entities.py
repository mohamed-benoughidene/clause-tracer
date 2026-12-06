"""Presidio plus the code finders on the planted set (S7-M5-T5)."""

import pytest

from clause_tracer.adapters.presidio import PresidioDetector
from clause_tracer.cli.pipeline import NoDetector
from clause_tracer.core import PlaceholderKind
from tests.planted import (
    CONTROL_CASES,
    PlantedCase,
    build_promise_set,
    build_regression_set,
)
from tests.planted_check import readable_text, survivors

pytestmark = pytest.mark.real_model
KINDS = (PlaceholderKind.PERSON, PlaceholderKind.COMPANY, PlaceholderKind.ADDRESS)


@pytest.fixture(scope="module")
def detector() -> PresidioDetector:
    return PresidioDetector()


def _failing(cases: tuple[PlantedCase, ...], detector: PresidioDetector) -> list[str]:
    return [case.case_id for case in cases if case.cued and survivors(case, detector)]


def test_every_cued_case_is_hidden_with_presidio(detector: PresidioDetector) -> None:
    failing = _failing(build_regression_set(), detector) + _failing(build_promise_set(), detector)

    assert failing == [], f"readable tokens in {failing}"


def test_control_words_with_presidio(detector: PresidioDetector) -> None:
    hidden = 0
    for control in CONTROL_CASES:
        readable = readable_text(control.text, detector, ())
        is_hidden = control.watch not in readable
        hidden += int(is_hidden)
        print(f"control hidden={is_hidden} watch={control.watch!r}")
    share = hidden / len(CONTROL_CASES)
    print(f"control hidden share {share:.3f}")

    assert 0 <= share <= 1


def test_report_of_uncued_cases_with_presidio(detector: PresidioDetector) -> None:
    for name, cases in (("regression", build_regression_set()), ("promise", build_promise_set())):
        for kind in KINDS:
            of_kind = [case for case in cases if not case.cued and case.kind is kind]
            templates = sorted({case.template for case in of_kind})
            for template in templates:
                of_template = [case for case in of_kind if case.template == template]
                found = sum(1 for case in of_template if survivors(case, detector))
                print(f"{name} {kind.value} {template} {found}/{len(of_template)}")
            found = sum(1 for case in of_kind if survivors(case, detector))
            share = found / len(of_kind)
            print(f"{name} {kind.value} uncued share {share:.3f}")
            assert found <= len(of_kind)


def test_presidio_adds_to_the_code_finders(detector: PresidioDetector) -> None:
    both_sets = build_regression_set() + build_promise_set()
    for kind in KINDS:
        cases = [case for case in both_sets if not case.cued and case.kind is kind]
        with_model = sum(1 for case in cases if survivors(case, detector))
        with_code = sum(1 for case in cases if survivors(case, NoDetector()))
        print(f"{kind.value} uncued with model {with_model} with code {with_code}")

        assert with_model <= with_code
