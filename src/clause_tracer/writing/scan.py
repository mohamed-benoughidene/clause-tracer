"""The output scans of a rewrite (Spec 6.2, ADR 0011)."""

import re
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
    scan_ai_text,
)
from clause_tracer.core.scan_rules import LAW_WORDS
from clause_tracer.core.scans import (
    EMAIL_PATTERN,
    NUMBER_PATTERN,
    PLACEHOLDER_PATTERN,
    WEB_ADDRESS_PATTERN,
    contains_phrase,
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


def _added_addresses(new_text: str, clause_text: str, pattern: re.Pattern[str]) -> bool:
    """True when the new text holds an address that the clause does not hold."""

    in_new = {match.group(0) for match in pattern.finditer(new_text)}
    in_clause = {match.group(0) for match in pattern.finditer(clause_text)}
    return bool(in_new - in_clause)


def _added_law_word(new_text: str, clause_text: str) -> bool:
    """True when some law word is in the new text and not in the clause."""

    return any(
        contains_phrase(new_text, word) and not contains_phrase(clause_text, word)
        for word in LAW_WORDS
    )


def scan_rewrite(
    new_text: str, context: ScanContext, detector: PiiDetector
) -> tuple[ScanFinding, ...]:
    """Every scan of one rewrite.

    A law word, a web address or an email address counts only when the
    rewrite added it: the clause's own words and addresses pass, one by one.
    """

    clause_text = context.source_text if context.source_text is not None else ""
    added = {
        ScanFinding.LAW_WORD: _added_law_word(new_text, clause_text),
        ScanFinding.WEB_ADDRESS: _added_addresses(new_text, clause_text, WEB_ADDRESS_PATTERN),
        ScanFinding.EMAIL_ADDRESS: _added_addresses(new_text, clause_text, EMAIL_PATTERN),
    }
    findings = scan_ai_text(new_text, TextSlot.REWRITE, context, detector)
    return tuple(finding for finding in findings if added.get(finding, True))
