"""The new clause for a missing position: its reply, slots, reference check and scans (12d-M3-T3).

The AI writes one paragraph for a point the contract does not mention. The
reply holds one key, `text`. A clause number, a reference to another clause, or
a text that reads as two clauses is caught by code, not by the AI (Spec 4.6).
"""

import dataclasses
import re
from collections.abc import Sequence
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from clause_tracer.core import Position, ScanContext
from clause_tracer.writing.scan import rewrite_scan_context
from clause_tracer.writing.slots import NO_INSTRUCTION, NO_POINTS, RewritePoint

NO_TERMS: str = "None given"

# A clause number at the start, or a word that points at another clause or section.
REFERENCE_PATTERN = re.compile(
    r"^\s*\(?\d+(?:\.\d+)*[.)]?\s|\b(?:clause|clauses|section|sections|paragraph|paragraphs)\s+\d",
    re.IGNORECASE,
)


class NewClauseReply(BaseModel):
    """The new clause the AI writes, as one paragraph."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    text: str


def new_clause_slots(
    *,
    placeholder_rule: str,
    topic: str,
    points: Sequence[RewritePoint],
    defined_terms: Sequence[str],
    instruction: str | None,
) -> dict[str, str]:
    """The slot values of `new_clause_v1`, except `retry_note`, which the request builder adds.

    Every text given here has its known names replaced already; `cli` does that.

    Raises ValueError("a new clause needs a point or an instruction") when there is neither.
    """

    given = instruction.strip() if instruction is not None else ""
    if not points and not given:
        raise ValueError("a new clause needs a point or an instruction")
    return {
        "placeholder_rule": placeholder_rule,
        "topic": topic,
        "points": (
            "\n".join(f"- {point.topic}: {point.preferred}" for point in points)
            if points
            else NO_POINTS
        ),
        "defined_terms": ", ".join(defined_terms) if defined_terms else NO_TERMS,
        "instruction": given if given else NO_INSTRUCTION,
    }


def reference_problem(text: str) -> bool:
    """True when the text starts with a clause number or points at another clause."""

    return REFERENCE_PATTERN.search(text) is not None


def new_clause_scan_context(
    *,
    instruction: str | None,
    positions: Sequence[Position],
    defined_roles: Sequence[str],
) -> ScanContext:
    """What a new clause is scanned against: only the preferred numbers and the instruction's.

    There is no old clause, so no number of a clause is allowed (12d-M3-T3).
    """

    context = rewrite_scan_context(
        clause_text="",
        instruction=instruction,
        positions=positions,
        defined_roles=defined_roles,
        clause_numbers=(),
    )
    # A new clause has no old text to add sentences to, so the sentence rule of a
    # rewrite does not apply; `instruction_given` is the flag that switches it off.
    return dataclasses.replace(context, instruction_given=True)
