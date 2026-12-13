"""Clause types: batches, the closed list and failed batches (S8-M6-T6)."""

import json
from collections.abc import Iterable, Mapping, Sequence

import pytest

from clause_tracer.checking.clause_types import sort_not_covered
from clause_tracer.checking.matching import ClauseText
from clause_tracer.checking.requests import CallSettings
from clause_tracer.checking.tests.scripted_ai import ScriptedAi, ScriptedReply
from clause_tracer.core import (
    ClauseId,
    ClauseTypes,
    ModelReplyInvalidError,
    ModelTimeoutError,
    NotCoveredClause,
    PrivacyMode,
)


def NO_CANCEL() -> bool:
    return False


TYPES: tuple[tuple[str, str], ...] = (
    ("Fees", "What is paid."),
    ("Notices", "How messages are sent."),
    ("Something else", "No other type fits."),
)


def _clause(clause_id: str, text: str = "Payment is due within 30 days.") -> ClauseText:
    return ClauseText(clause_id=ClauseId(clause_id), number="1", heading="", text=text)


def _reply(*items: tuple[str, str]) -> str:
    return json.dumps(
        {"items": [{"clause_id": clause_id, "type": name} for clause_id, name in items]}
    )


def _run(
    replies: Mapping[str, Sequence[ScriptedReply]],
    *,
    clauses: Sequence[ClauseText] | None = None,
    matched: Iterable[str] = (),
    governing_law: Sequence[str] = (),
    types: Sequence[tuple[str, str]] = TYPES,
) -> tuple[ClauseTypes, ScriptedAi]:
    client = ScriptedAi(replies)
    outcome = sort_not_covered(
        clauses=clauses if clauses is not None else (_clause("c1"),),
        matched={ClauseId(clause_id) for clause_id in matched},
        governing_law=tuple(ClauseId(clause_id) for clause_id in governing_law),
        types=types,
        ai=client,
        settings=CallSettings(model="test-model", privacy_mode=PrivacyMode.ON),
        hide_names=lambda value: value,
        cancel=NO_CANCEL,
    )
    return outcome, client


def test_a_matched_clause_is_never_typed() -> None:
    outcome, client = _run(
        {"clause_type": [_reply(("c2", "Fees"))]},
        clauses=(_clause("c1"), _clause("c2")),
        matched=("c1",),
    )
    assert outcome.items == (NotCoveredClause(clause_id=ClauseId("c2"), clause_type="Fees"),)
    sent = client.requests[0].messages[-1].text
    assert "c2" in sent
    assert "c1" not in sent


def test_the_governing_law_clause_is_never_typed() -> None:
    outcome, client = _run(
        {"clause_type": [_reply(("c2", "Fees"))]},
        clauses=(_clause("c1"), _clause("c2")),
        governing_law=("c1",),
    )
    assert [item.clause_id for item in outcome.items] == [ClauseId("c2")]
    assert "c1" not in client.requests[0].messages[-1].text


def test_a_type_outside_the_list_is_dropped_and_counted() -> None:
    outcome, _ = _run({"clause_type": [_reply(("c1", "Banana"))]})
    assert outcome.items == (
        NotCoveredClause(clause_id=ClauseId("c1"), clause_type="Something else"),
    )
    assert outcome.dropped_ids == 1


def test_a_clause_the_reply_leaves_out_gets_something_else_in_batch_order() -> None:
    outcome, _ = _run(
        {"clause_type": [_reply(("c2", "Fees"))]},
        clauses=(_clause("c1"), _clause("c2"), _clause("c3")),
    )
    assert outcome.items == (
        NotCoveredClause(clause_id=ClauseId("c1"), clause_type="Something else"),
        NotCoveredClause(clause_id=ClauseId("c2"), clause_type="Fees"),
        NotCoveredClause(clause_id=ClauseId("c3"), clause_type="Something else"),
    )
    assert outcome.dropped_ids == 0


def test_a_failed_batch_gives_something_else_for_each_clause_in_it() -> None:
    outcome, _ = _run(
        {"clause_type": [ModelReplyInvalidError, ModelReplyInvalidError]},
        clauses=(_clause("c1"), _clause("c2")),
    )
    assert outcome.items == (
        NotCoveredClause(clause_id=ClauseId("c1"), clause_type="Something else"),
        NotCoveredClause(clause_id=ClauseId("c2"), clause_type="Something else"),
    )


def test_a_service_error_goes_up_to_the_caller() -> None:
    with pytest.raises(ModelTimeoutError):
        _run({"clause_type": [ModelTimeoutError]})


def test_batches_are_25_clauses() -> None:
    clauses = tuple(_clause(f"c{number}") for number in range(1, 27))
    first = tuple((f"c{number}", "Fees") for number in range(1, 26))
    outcome, client = _run(
        {"clause_type": [_reply(*first), _reply(("c26", "Fees"))]},
        clauses=clauses,
    )
    assert len(client.requests) == 2
    assert len(outcome.items) == 26


def test_the_prompt_lists_every_type_name_once() -> None:
    types = (("Fees", "What is paid."), ("Notices", "How messages are sent."))
    _, client = _run({"clause_type": [_reply(("c1", "Fees"))]}, types=types)
    sent = client.requests[0].messages[-1].text
    for name, _hint in types:
        assert sent.count(name) == 1


def test_an_empty_clause_is_not_sent() -> None:
    _, client = _run(
        {"clause_type": [_reply(("c2", "Fees"))]},
        clauses=(_clause("c1", text=""), _clause("c2")),
    )
    sent = client.requests[0].messages[-1].text
    assert "c2" in sent
    assert "c1" not in sent


def test_the_type_comes_from_the_owner_file() -> None:
    outcome, client = _run(
        {"clause_type": [_reply(("c1", "Only"))]},
        types=(("Only", "Its hint."),),
    )
    assert outcome.items == (NotCoveredClause(clause_id=ClauseId("c1"), clause_type="Only"),)
    assert "Only: Its hint." in client.requests[0].messages[-1].text


def test_a_clause_id_in_brackets_is_typed() -> None:
    outcome, _ = _run({"clause_type": [_reply(("[c1]", "Fees"))]})
    assert outcome.items == (NotCoveredClause(clause_id=ClauseId("c1"), clause_type="Fees"),)
    assert outcome.dropped_ids == 0
