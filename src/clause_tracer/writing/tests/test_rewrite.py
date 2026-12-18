"""One rewrite, from the reply to the checked text (S11-M2-T4)."""

from decimal import Decimal

from clause_tracer.core import (
    Direction,
    FakePiiDetector,
    Level,
    NumberRule,
    Position,
    PositionId,
    PositionType,
    ScanContext,
    ScanFinding,
    Unit,
)
from clause_tracer.writing.edits import EditProblem, EditsRefused
from clause_tracer.writing.replies import RewriteEdit, RewriteReply
from clause_tracer.writing.rewrite import RewriteDone, rewrite_clause, scan_note
from clause_tracer.writing.scan import rewrite_scan_context

CLAUSE = "Invoices will be paid within 60 days of the invoice date."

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


def _context() -> ScanContext:
    return rewrite_scan_context(
        clause_text=CLAUSE,
        instruction=None,
        positions=(POSITION,),
        defined_roles=(),
        clause_numbers=("5.4",),
    )


def _reply(old: str, new: str) -> RewriteReply:
    return RewriteReply(edits=[RewriteEdit(old=old, new=new)])


def test_a_good_reply_gives_text_and_no_findings() -> None:
    assert rewrite_clause(
        clause_text=CLAUSE,
        reply=_reply("60 days", "30 days"),
        context=_context(),
        detector=FakePiiDetector({}),
    ) == RewriteDone(text="Invoices will be paid within 30 days of the invoice date.", findings=())


def test_a_refused_edit_comes_back_unchanged() -> None:
    assert rewrite_clause(
        clause_text=CLAUSE,
        reply=_reply("90 days", "30 days"),
        context=_context(),
        detector=FakePiiDetector({}),
    ) == EditsRefused(problem=EditProblem.NOT_FOUND, edit_number=1)


def test_a_bad_new_text_gives_findings() -> None:
    result = rewrite_clause(
        clause_text=CLAUSE,
        reply=_reply("60 days", "45 days"),
        context=_context(),
        detector=FakePiiDetector({}),
    )
    assert isinstance(result, RewriteDone)
    assert result.findings == (ScanFinding.ACCEPTABLE_LIMIT,)


def test_scan_note() -> None:
    assert scan_note((ScanFinding.TOO_LONG, ScanFinding.LAW_WORD)) == (
        "Your last reply failed these scans: law_word, too_long. "
        "Write the edits again, with no word or number that the scans refuse."
    )
