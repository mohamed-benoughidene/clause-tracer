"""One rewrite, from the AI's reply to a checked text (system design 15.11)."""

from dataclasses import dataclass

from clause_tracer.core import PiiDetector, ScanContext, ScanFinding
from clause_tracer.writing.edits import EditsRefused, apply_edits
from clause_tracer.writing.replies import RewriteReply
from clause_tracer.writing.scan import scan_rewrite


@dataclass(frozen=True, slots=True, kw_only=True)
class RewriteDone:
    """The edits applied and the scans ran; findings is empty when the text passed."""

    text: str
    findings: tuple[ScanFinding, ...]


def rewrite_clause(
    *,
    clause_text: str,
    reply: RewriteReply,
    context: ScanContext,
    detector: PiiDetector,
) -> RewriteDone | EditsRefused:
    """Apply a reply's edits to the clause, then scan the new text."""

    applied = apply_edits(clause_text, [(edit.old, edit.new) for edit in reply.edits])
    if isinstance(applied, EditsRefused):
        return applied
    return RewriteDone(text=applied.text, findings=scan_rewrite(applied.text, context, detector))


def scan_note(findings: tuple[ScanFinding, ...]) -> str:
    """The retry note for a failed scan: it names the failed scans, never the failed text."""

    codes = sorted({finding.value for finding in findings})
    return (
        "Your last reply failed these scans: "
        + ", ".join(codes)
        + ". Write the edits again, with no word or number that the scans refuse."
    )
