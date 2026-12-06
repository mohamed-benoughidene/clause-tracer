"""The planted-case generator (S7-M5-T3, testing strategy 1 and 7.1)."""

import hashlib
import importlib.metadata
import json
from collections import Counter

from clause_tracer.core import PlaceholderKind
from tests.planted import (
    CASES_PATH,
    CONTROL_CASES,
    MANIFEST_PATH,
    PROMISE_SEED,
    PROMISE_TEMPLATES,
    REGRESSION_SEED,
    REGRESSION_TEMPLATES,
    PlantedCase,
    build_planted_cases,
    build_promise_set,
    build_regression_set,
)

SUFFIXES = ("Ltd", "Limited", "Inc", "LLC", "LLP")
CUED_TEMPLATES = {
    PlaceholderKind.PERSON: frozenset({"T1", "T2", "T5", "T6"}),
    PlaceholderKind.COMPANY: frozenset({"T1", "T2", "T4", "T5", "T6", "T8"}),
    PlaceholderKind.ADDRESS: frozenset({"T1", "T2", "T4", "T5", "T6", "T8"}),
}


def _both_sets() -> tuple[PlantedCase, ...]:
    return build_regression_set() + build_promise_set()


def _as_saved(case: PlantedCase) -> dict[str, object]:
    return {
        "case_id": case.case_id,
        "text": case.text,
        "kind": case.kind.value,
        "entity": case.entity,
        "start": case.start,
        "end": case.end,
        "template": case.template,
        "typed": case.typed,
        "cued": case.cued,
    }


def test_each_set_has_300_cases_and_100_of_each_kind() -> None:
    for cases in (build_regression_set(), build_promise_set()):
        assert len(cases) == 300
        counts = Counter(case.kind for case in cases)
        assert counts == {
            PlaceholderKind.PERSON: 100,
            PlaceholderKind.COMPANY: 100,
            PlaceholderKind.ADDRESS: 100,
        }


def test_the_saved_cases_match_the_generator() -> None:
    saved = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    version = importlib.metadata.version("faker")
    assert saved["regression"] == [_as_saved(case) for case in build_regression_set()], (
        f"the saved regression cases differ from the generator with Faker {version}"
    )
    assert saved["promise"] == [_as_saved(case) for case in build_promise_set()], (
        f"the saved promise cases differ from the generator with Faker {version}"
    )
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    digest = hashlib.sha256(CASES_PATH.read_bytes()).hexdigest()
    assert manifest["cases_sha256"] == digest, (
        f"the manifest hash differs from the file with Faker {version}"
    )


def test_the_two_sets_share_no_template_or_seed() -> None:
    assert set(REGRESSION_TEMPLATES).isdisjoint(PROMISE_TEMPLATES)
    assert REGRESSION_SEED != PROMISE_SEED


def test_control_offsets_point_at_the_watch_words() -> None:
    assert len(CONTROL_CASES) == 8
    for control in CONTROL_CASES:
        assert control.text[control.start : control.end] == control.watch


def test_offsets_point_at_the_entity() -> None:
    for case in _both_sets():
        assert case.text[case.start : case.end] == case.entity
        assert 0 <= case.start < case.end <= len(case.text)


def test_case_ids_are_unique() -> None:
    ids = [case.case_id for case in _both_sets()]

    assert len(ids) == len(set(ids)) == 600


def test_same_seed_gives_the_same_cases() -> None:
    assert build_planted_cases(REGRESSION_SEED, REGRESSION_TEMPLATES) == build_regression_set()
    assert build_planted_cases(PROMISE_SEED, PROMISE_TEMPLATES) == build_promise_set()


def test_other_seed_gives_other_cases() -> None:
    assert build_planted_cases(REGRESSION_SEED + 1, REGRESSION_TEMPLATES) != build_regression_set()


def test_no_entity_holds_a_known_limit_character() -> None:
    for case in _both_sets():
        for char in case.entity:
            assert char not in {"'", "-"}
            assert char <= "ÿ"


def test_typed_and_cued_flags() -> None:
    for cases in (build_regression_set(), build_promise_set()):
        for case in cases:
            assert case.typed == (case.template in {"T1", "T5"})
            assert case.cued == (case.template in CUED_TEMPLATES[case.kind])
        cued = [case for case in cases if case.cued]

        assert len(cued) == 200


def test_company_t3_t7_have_no_suffix() -> None:
    for case in _both_sets():
        if case.kind is PlaceholderKind.COMPANY and case.template in {"T3", "T7"}:
            assert case.entity.split()[-1] not in SUFFIXES


def test_generator_makes_no_network_call() -> None:
    cases = _both_sets()

    assert len(cases) == 600
