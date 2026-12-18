"""Rewrite a clause on request, then hand it back for re-checking.

Implements Spec section 6.1 step 12.
"""

from clause_tracer.writing.edits import (
    EditProblem,
    EditsApplied,
    EditsRefused,
    apply_edits,
    refusal_note,
)
from clause_tracer.writing.replies import RewriteEdit, RewriteReply
from clause_tracer.writing.rewrite import RewriteDone, rewrite_clause, scan_note
from clause_tracer.writing.scan import rewrite_scan_context, scan_rewrite
from clause_tracer.writing.slots import PROMPT_FILES, RewritePoint, rewrite_slots

__all__ = [
    "PROMPT_FILES",
    "EditProblem",
    "EditsApplied",
    "EditsRefused",
    "RewriteDone",
    "RewriteEdit",
    "RewritePoint",
    "RewriteReply",
    "apply_edits",
    "refusal_note",
    "rewrite_clause",
    "rewrite_scan_context",
    "rewrite_slots",
    "scan_note",
    "scan_rewrite",
]
