"""Run the writing module alone: python -m clause_tracer.writing.

Applies one fixed reply to clause 5.4 of the Spec 14.5 sample and prints
the new text and the scan findings. It reads no file and calls no AI
(Constitution S1, S2).
"""

from decimal import Decimal

from clause_tracer.core import (
    Direction,
    FakePiiDetector,
    Level,
    NumberRule,
    Position,
    PositionId,
    PositionType,
    Unit,
)
from clause_tracer.writing.edits import EditsRefused, refusal_note
from clause_tracer.writing.replies import RewriteEdit, RewriteReply
from clause_tracer.writing.rewrite import rewrite_clause
from clause_tracer.writing.scan import rewrite_scan_context

SAMPLE_CLAUSE = "Invoices will be paid within 60 days of the invoice date."
SAMPLE_REPLY = RewriteReply(edits=[RewriteEdit(old="60 days", new="30 days")])
SAMPLE_POSITION = Position(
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


def main() -> int:
    context = rewrite_scan_context(
        clause_text=SAMPLE_CLAUSE,
        instruction=None,
        positions=(SAMPLE_POSITION,),
        defined_roles=(),
        clause_numbers=("5.4",),
    )
    result = rewrite_clause(
        clause_text=SAMPLE_CLAUSE,
        reply=SAMPLE_REPLY,
        context=context,
        detector=FakePiiDetector({}),
    )
    if isinstance(result, EditsRefused):
        print(f"refused: {refusal_note(result)}")
        return 1
    print(f"text: {result.text}")
    print("findings: " + (", ".join(f.value for f in result.findings) or "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
