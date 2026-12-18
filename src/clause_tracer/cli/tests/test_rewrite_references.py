"""The reference check of a rewrite (S11-M3-T3)."""

from pathlib import Path

import pytest

import clause_tracer.ingest
from clause_tracer.cli.rewrite_references import reference_flags
from clause_tracer.core import Clause, ClauseId, Document, SuggestionFlag
from clause_tracer.ingest import read_pasted_text, split_clauses

SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"


def _document() -> Document:
    return read_pasted_text(SAMPLE.read_text(encoding="utf-8"))


def _clauses() -> tuple[Clause, ...]:
    return split_clauses(_document())


def _clause(clauses: tuple[Clause, ...], clause_id: str) -> Clause:
    return next(clause for clause in clauses if str(clause.id) == clause_id)


def _text(clause: Clause, document: Document) -> str:
    return document.text[clause.span.start : clause.span.end]


def _flags(
    *,
    clause_id: str = "2.1",
    old: str | None = None,
    new: str = "",
) -> tuple[SuggestionFlag, ...]:
    document = _document()
    clauses = _clauses()
    clause = _clause(clauses, clause_id)
    text = _text(clause, document)
    new_text = text if old is None else text.replace(old, new, 1)
    assert new_text != text or old is None
    return reference_flags(
        document=document,
        clauses=clauses,
        clause_id=clause.id,
        new_text=new_text,
    )


def test_the_clause_unchanged_has_no_flag() -> None:
    assert _flags() == ()


def test_dropping_a_reference_is_flagged() -> None:
    assert _flags(old=" under clause 12") == (SuggestionFlag.REFERENCE_DROPPED,)


def test_a_reference_to_no_clause_is_flagged() -> None:
    assert _flags(old="clause 12", new="clause 99") == (
        SuggestionFlag.REFERENCE_DROPPED,
        SuggestionFlag.REFERENCE_UNKNOWN,
    )


def test_a_new_reference_to_a_missing_clause_is_flagged() -> None:
    assert _flags(old="under clause 12", new="under clause 12 and clause 99") == (
        SuggestionFlag.REFERENCE_UNKNOWN,
    )


def test_changing_the_target_counts_as_dropping() -> None:
    assert _flags(old="clause 12", new="clause 8") == (SuggestionFlag.REFERENCE_DROPPED,)


def test_dropping_a_definition_is_flagged() -> None:
    assert _flags(
        clause_id="1.1",
        old='"Milestone" means a stage of the Services listed in Schedule 1.\n',
    ) == (SuggestionFlag.REFERENCE_DROPPED, SuggestionFlag.TERM_DROPPED)


def test_a_number_that_joins_the_clause_to_the_previous_one_is_flagged() -> None:
    assert _flags(old="2.1 ") == (SuggestionFlag.CLAUSES_CHANGED,)


def test_an_unknown_clause_id_raises() -> None:
    document = _document()
    clauses = _clauses()
    with pytest.raises(ValueError, match="no clause nope"):
        reference_flags(
            document=document,
            clauses=clauses,
            clause_id=ClauseId("nope"),
            new_text="x",
        )


def test_a_new_clause_that_reuses_an_existing_number_is_flagged() -> None:
    assert _flags(old="2.1 ", new="2.1 Start.\n2.2 Next.\n") == (SuggestionFlag.CLAUSES_CHANGED,)


def test_flags_come_in_member_order() -> None:
    flags = _flags(old="clause 12", new="clause 99")
    order = list(SuggestionFlag)
    assert flags == tuple(sorted(flags, key=order.index))
    assert len(flags) == 2
