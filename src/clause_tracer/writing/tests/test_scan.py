"""The scans of a rewrite (S11-M2-T3)."""

import tomllib
from decimal import Decimal
from pathlib import Path

from clause_tracer.core import (
    Direction,
    FakePiiDetector,
    Level,
    NumberRule,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    Position,
    PositionId,
    PositionType,
    ScanContext,
    ScanFinding,
    Span,
    Unit,
)
from clause_tracer.writing.scan import rewrite_scan_context, scan_rewrite

SAMPLE = Path(__file__).parent.parent / "samples" / "rewrite_clauses.toml"

POSITION = Position(
    id=PositionId("payment-terms"),
    topic="Payment terms",
    type=PositionType.NUMBER,
    rule=NumberRule(
        unit=Unit.DAYS,
        direction=Direction.LOWER_IS_BETTER,
        preferred_limit=Decimal(30),
        acceptable_limit=Decimal(45),
    ),
    missing_level=Level.UNSURE,
    why_note=None,
)


def _clauses() -> dict[str, str]:
    table = tomllib.loads(SAMPLE.read_text(encoding="utf-8"))
    rows: list[dict[str, str]] = table["clause"]
    return {row["number"]: row["text"] for row in rows}


def _context(
    clause_text: str,
    *,
    instruction: str | None = None,
    defined_roles: tuple[str, ...] = (),
    clause_numbers: tuple[str, ...] = ("5.4",),
) -> ScanContext:
    return rewrite_scan_context(
        clause_text=clause_text,
        instruction=instruction,
        positions=(POSITION,),
        defined_roles=defined_roles,
        clause_numbers=clause_numbers,
    )


def _scan(
    new_text: str,
    clause_text: str,
    *,
    instruction: str | None = None,
    detector: FakePiiDetector | None = None,
) -> tuple[ScanFinding, ...]:
    return scan_rewrite(
        new_text,
        _context(clause_text, instruction=instruction),
        detector if detector is not None else FakePiiDetector({}),
    )


def test_a_clause_unchanged_has_no_findings() -> None:
    detector = FakePiiDetector({})
    for clause in _clauses().values():
        assert scan_rewrite(clause, _context(clause), detector) == ()


def test_a_preferred_number_passes() -> None:
    clause = _clauses()["5.4"]
    assert _scan(clause.replace("60", "30"), clause) == ()


def test_an_acceptable_limit_fails_when_new() -> None:
    clause = _clauses()["5.4"]
    assert _scan(clause.replace("60", "45"), clause) == (ScanFinding.ACCEPTABLE_LIMIT,)


def test_an_acceptable_limit_passes_when_the_clause_holds_it() -> None:
    clause = "Invoices will be paid within 45 days of the invoice date."
    assert _scan(clause, clause) == ()


def test_another_number_fails() -> None:
    clause = _clauses()["5.4"]
    assert _scan(clause.replace("60", "90"), clause) == (ScanFinding.NUMBER_NOT_ALLOWED,)


def test_a_number_from_the_instruction_passes() -> None:
    clause = _clauses()["5.4"]
    assert _scan(clause.replace("60", "90"), clause, instruction="Make it 90 days.") == ()


def test_a_new_web_address_is_found() -> None:
    clause = _clauses()["5.5"]
    assert _scan(clause.replace("docs.example.com", "other.example"), clause) == (
        ScanFinding.WEB_ADDRESS,
    )


def test_a_new_email_address_is_found() -> None:
    clause = "The Developer will invoice the Agency at accounts@brightline.example when delivered."
    assert _scan(clause.replace("accounts", "other"), clause) == (ScanFinding.EMAIL_ADDRESS,)
    assert _scan(clause, clause) == ()


def test_a_second_law_word_is_found() -> None:
    clause = _clauses()["8.2"]
    assert _scan(
        clause.replace("the law requires it", "the law requires it, and it is unenforceable"),
        clause,
    ) == (ScanFinding.LAW_WORD,)


def test_an_acceptable_limit_fails_even_when_the_instruction_asks_for_it() -> None:
    clause = _clauses()["5.4"]
    assert _scan(clause.replace("60", "45"), clause, instruction="Make it 45 days.") == (
        ScanFinding.ACCEPTABLE_LIMIT,
    )


def test_a_new_clause_reference_fails_without_its_number_in_the_input() -> None:
    clause = _clauses()["5.4"]
    result = _scan(clause + ", under clause 12", clause)
    assert ScanFinding.NUMBER_NOT_ALLOWED in result


def test_a_new_law_word_is_found_when_the_clause_has_none() -> None:
    clause = _clauses()["5.4"]
    assert _scan(clause + " It is legal.", clause) == (
        ScanFinding.LAW_WORD,
        ScanFinding.ADDED_SENTENCE,
    )


def test_an_added_sentence_is_found_without_an_instruction() -> None:
    clause = _clauses()["5.4"]
    assert _scan(clause + " Thanks.", clause) == (ScanFinding.ADDED_SENTENCE,)
    assert _scan(clause + " Thanks.", clause, instruction="Make it 30 days.") == ()


def test_advice_is_never_excused() -> None:
    clause = "We recommend nothing here."
    assert _scan(clause, clause) == (ScanFinding.ADVICE,)


def test_an_unknown_placeholder_is_found() -> None:
    clause = "The ⟦Person 1⟧ will pay."
    assert _scan("The ⟦Person 2⟧ will pay.", clause) == (ScanFinding.UNKNOWN_PLACEHOLDER,)
    assert _scan("The ⟦Person 1⟧ will pay.", clause) == ()
    assert (
        _scan(
            "The ⟦Person 2⟧ will pay.",
            clause,
            instruction="Keep ⟦Person 2⟧.",
        )
        == ()
    )


def test_personal_data_is_found() -> None:
    clause = _clauses()["5.4"]
    start = clause.index("60")
    detector = FakePiiDetector(
        {
            clause: (
                PiiSuggestion(
                    span=Span(start=start, end=start + 2),
                    kind=PlaceholderKind.ID,
                    source=PiiSource.RULE,
                ),
            )
        }
    )
    assert _scan(clause, clause, detector=detector) == (ScanFinding.PERSONAL_DATA,)


def test_too_long_is_found() -> None:
    clause = _clauses()["5.4"]
    assert ScanFinding.TOO_LONG in _scan("a" * 2001, clause)


def test_context_fields() -> None:
    clause = _clauses()["5.4"]
    context = _context(
        clause,
        instruction="Make it 90 days.",
        defined_roles=("the Agency",),
        clause_numbers=("5.4",),
    )
    assert context.allowed_numbers == (Decimal(60), Decimal(90), Decimal(30))
    assert context.acceptable_limits == (Decimal(45),)
    assert context.known_placeholders == ()
    assert context.label is None
    assert context.quote is None
    assert context.source_text == clause
    assert context.instruction_given is True
