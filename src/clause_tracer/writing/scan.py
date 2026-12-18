"""The output scans of a rewrite (Spec 6.2, ADR 0011)."""

from collections.abc import Sequence
from decimal import Decimal

from clause_tracer.core import (
    NumberRule,
    PiiDetector,
    Position,
    ScanContext,
    ScanFinding,
    TextSlot,
    WordsRule,
    scan_ai_text_added,
)
from clause_tracer.core.scans import (
    NUMBER_PATTERN,
    PLACEHOLDER_PATTERN,
)


def _numbers(text: str) -> tuple[Decimal, ...]:
    return tuple(
        Decimal(match.group(0).replace(",", "")) for match in NUMBER_PATTERN.finditer(text)
    )


def rewrite_scan_context(
    *,
    clause_text: str,
    instruction: str | None,
    positions: Sequence[Position],
    defined_roles: Sequence[str],
    clause_numbers: Sequence[str],
) -> ScanContext:
    """What a rewrite is scanned against."""

    clause_numbers_found = _numbers(clause_text)
    allowed = list(clause_numbers_found)
    given_text = clause_text
    if instruction is not None:
        allowed.extend(_numbers(instruction))
        given_text = f"{clause_text}\n{instruction}"
    limits: list[Decimal] = []
    for position in positions:
        rule = position.rule
        if isinstance(rule, NumberRule):
            allowed.append(rule.preferred_limit)
            if rule.acceptable_limit not in clause_numbers_found:
                limits.append(rule.acceptable_limit)
        elif isinstance(rule, WordsRule):
            allowed.extend(_numbers(rule.preferred))
    return ScanContext(
        label=None,
        allowed_numbers=tuple(allowed),
        acceptable_limits=tuple(limits),
        known_placeholders=tuple(
            dict.fromkeys(match.group(0) for match in PLACEHOLDER_PATTERN.finditer(given_text))
        ),
        defined_roles=tuple(defined_roles),
        clause_numbers=tuple(clause_numbers),
        quote=None,
        source_text=clause_text,
        instruction_given=instruction is not None and instruction.strip() != "",
    )


def scan_rewrite(
    new_text: str, context: ScanContext, detector: PiiDetector
) -> tuple[ScanFinding, ...]:
    """Every scan of one rewrite.

    A law word, a web address or an email address counts only when the
    rewrite added it: the clause's own words and addresses pass, one by one.
    """

    return scan_ai_text_added(new_text, TextSlot.REWRITE, context, detector)
