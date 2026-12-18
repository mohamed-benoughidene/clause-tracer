"""The slots of the rewrite prompt (system design 15.11)."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

PROMPT_FILES: Final[Path] = Path(__file__).parent / "prompt_files"
NO_INSTRUCTION: Final[str] = "None given"
NO_CLAUSE_NUMBER: Final[str] = "(no number)"
NO_POINTS: Final[str] = "None. Follow the instruction only."


@dataclass(frozen=True, slots=True, kw_only=True)
class RewritePoint:
    """One position the clause touches, with the wording of its preferred level."""

    topic: str
    preferred: str


def rewrite_slots(
    *,
    placeholder_rule: str,
    points: Sequence[RewritePoint],
    instruction: str | None,
    clause_number: str | None,
    clause_text: str,
) -> dict[str, str]:
    """The slot values of `rewrite_v1`, except `retry_note`, which the request builder adds.

    Every text given here has its known names replaced already (Spec 4.6);
    `cli` does that. The placeholder rule comes from `checking`, through `cli`,
    so the sentence of system design 15.8 has one home.

    Raises ValueError("a rewrite needs a point or an instruction") when there is neither.
    """

    given = instruction.strip() if instruction is not None else ""
    if not points and not given:
        raise ValueError("a rewrite needs a point or an instruction")
    return {
        "placeholder_rule": placeholder_rule,
        "points": (
            "\n".join(f"- {point.topic}: {point.preferred}" for point in points)
            if points
            else NO_POINTS
        ),
        "instruction": given if given else NO_INSTRUCTION,
        "clause_number": clause_number if clause_number else NO_CLAUSE_NUMBER,
        "clause": clause_text,
    }
