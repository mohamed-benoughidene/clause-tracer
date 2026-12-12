"""The five marks where a finder could not be sure (S9-M1-T3)."""

from dataclasses import replace

from clause_tracer.core import (
    Document,
    Doubt,
    DoubtCode,
    FakePiiDetector,
    PlaceholderEntity,
    PlaceholderKind,
)
from clause_tracer.privacy import find_doubts, find_personal_data, group_entities
from clause_tracer.privacy.__main__ import DEFAULT_INPUT
from clause_tracer.privacy.sample_input import load_privacy_fixture
from clause_tracer.privacy.tests.case_builder import make_case, span_of

PERSON = PlaceholderKind.PERSON
COMPANY = PlaceholderKind.COMPANY


def _document(text: str) -> Document:
    return make_case([text]).document


def _entity(
    text: str, kind: PlaceholderKind, needle: str, number: int = 1, nth: int = 1
) -> PlaceholderEntity:
    return PlaceholderEntity(
        id=f"{kind.value}-{number}",
        kind=kind,
        number=number,
        spans=(span_of(text, needle, nth),),
    )


def _codes(doubts: tuple[Doubt, ...]) -> set[DoubtCode]:
    return {doubt.code for doubt in doubts}


def test_short_name() -> None:
    text = "Sarah Wu signs."
    entities = (_entity(text, PERSON, "Sarah Wu"),)
    assert _codes(find_doubts(_document(text), entities, ())) == {DoubtCode.SHORT_NAME}

    near = "Sarah Jones signs."
    near_entities = (_entity(near, PERSON, "Sarah Jones"),)
    assert find_doubts(_document(near), near_entities, ()) == ()


def test_near_duplicate() -> None:
    text = "Sarah Jones met Sara Jones."
    entities = (
        _entity(text, PERSON, "Sarah Jones", 1),
        _entity(text, PERSON, "Sara Jones", 2),
    )
    assert _codes(find_doubts(_document(text), entities, ())) == {DoubtCode.NEAR_DUPLICATE}

    near = "Sarah Jones met Tom Smith."
    near_entities = (
        _entity(near, PERSON, "Sarah Jones", 1),
        _entity(near, PERSON, "Tom Smith", 2),
    )
    assert find_doubts(_document(near), near_entities, ()) == ()


def test_two_kinds() -> None:
    text = "Brightline met Brightline."
    entities = (
        _entity(text, PERSON, "Brightline", 1, 1),
        _entity(text, COMPANY, "Brightline", 1, 2),
    )
    assert _codes(find_doubts(_document(text), entities, ())) == {DoubtCode.TWO_KINDS}

    near = "Brightline met Brightline."
    near_entities = (
        _entity(near, COMPANY, "Brightline", 1, 1),
        _entity(near, COMPANY, "Brightline", 2, 2),
    )
    assert find_doubts(_document(near), near_entities, ()) == ()


def test_skipped_common() -> None:
    text = "Grace Jones signs. Grace is here."
    entities = (_entity(text, PERSON, "Grace Jones"),)
    doubts = find_doubts(_document(text), entities, ())
    assert _codes(doubts) == {DoubtCode.SKIPPED_COMMON}
    marked = doubts[0]
    assert text[marked.span.start : marked.span.end] == "Grace"

    near = "Grace Jones signs. grace is here."
    near_entities = (_entity(near, PERSON, "Grace Jones"),)
    assert find_doubts(_document(near), near_entities, ()) == ()


def test_no_cue_run() -> None:
    text = "Acme Widgets signs."
    assert _codes(find_doubts(_document(text), (), ())) == {DoubtCode.NO_CUE_RUN}

    near = "Acme Widgets met Acme Widgets."
    assert find_doubts(_document(near), (), ()) == ()


def test_doubts_do_not_change_the_entities() -> None:
    text = "Sarah Wu met Sara Wu."
    entities = (
        _entity(text, PERSON, "Sarah Wu", 1),
        _entity(text, PERSON, "Sara Wu", 2),
    )
    before = tuple(entities)
    document = _document(text)

    find_doubts(document, entities, ())

    assert entities == before
    assert document.text == text


def test_the_sample_contract_with_no_party_details_gives_no_doubt() -> None:
    case = replace(
        load_privacy_fixture(DEFAULT_INPUT.read_text(encoding="utf-8")),
        parties=(),
    )
    suggestions = find_personal_data(case, FakePiiDetector({}))
    entities = group_entities(case.document, suggestions)

    assert find_doubts(case.document, entities, case.terms) == ()
