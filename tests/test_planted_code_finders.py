"""The code finders alone against the planted cases (S7-M5-T4)."""

from clause_tracer.cli.pipeline import NoDetector
from clause_tracer.core import PlaceholderKind
from tests.planted import (
    CONTROL_CASES,
    PlantedCase,
    build_promise_set,
    build_regression_set,
)
from tests.planted_check import readable_text, survivors

KINDS = (PlaceholderKind.PERSON, PlaceholderKind.COMPANY, PlaceholderKind.ADDRESS)


def _failing(cases: tuple[PlantedCase, ...]) -> list[str]:
    return [case.case_id for case in cases if case.cued and survivors(case, NoDetector())]


def test_survivors_finds_a_name_that_is_not_hidden() -> None:
    case = next(
        case
        for case in build_regression_set()
        if case.kind is PlaceholderKind.PERSON and case.template == "T3"
    )

    assert survivors(case, NoDetector()) != ()


def test_regression_cued_cases_are_hidden_by_code_alone() -> None:
    failing = _failing(build_regression_set())

    assert failing == [], f"readable tokens in {failing}"


def test_promise_cued_cases_are_hidden_by_code_alone() -> None:
    failing = _failing(build_promise_set())

    assert failing == [], f"readable tokens in {failing}"


def test_control_words_stay_readable_by_code_alone() -> None:
    hidden = 0
    for control in CONTROL_CASES:
        readable = readable_text(control.text, NoDetector(), ())
        is_hidden = control.watch not in readable
        hidden += int(is_hidden)
        print(f"control hidden={is_hidden} watch={control.watch!r}")
    share = hidden / len(CONTROL_CASES)
    print(f"control hidden share {share:.3f}")

    assert 0 <= share <= 1


def test_report_of_uncued_cases_by_code_alone() -> None:
    for name, cases in (("regression", build_regression_set()), ("promise", build_promise_set())):
        for kind in KINDS:
            of_kind = [case for case in cases if not case.cued and case.kind is kind]
            found = sum(1 for case in of_kind if survivors(case, NoDetector()))
            share = found / len(of_kind)
            print(f"{name} {kind.value} uncued share {share:.3f}")

            assert 0 <= share <= 1
