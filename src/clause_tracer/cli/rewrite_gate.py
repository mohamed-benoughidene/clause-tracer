"""The name gate of a rewrite (S11-M3-T4).

Before an instruction or a rewritten clause is sent, it passes the same
name gate as a sent review: the known names of the review become their
placeholders, and any personal data that is still found needs the user's
confirmation. A confirmed item is still never sent as typed: it goes out
as a new placeholder, and only this computer knows what it stands for.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from clause_tracer.cli.names import hide_names
from clause_tracer.core import (
    Party,
    PiiDetector,
    PiiSuggestion,
    PlaceholderKind,
    PlaceholderText,
)
from clause_tracer.core.scans import PLACEHOLDER_PATTERN
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.privacy import (
    PrivacyInput,
    contract_still_has,
    find_personal_data,
    placeholder_token,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class GateClear:
    """The text with every known name replaced by its placeholder.

    `added` maps the new placeholder of each confirmed item to the item as typed.
    """

    text: str
    added: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class GateNeedsConfirmation:
    """Personal data that the user has not confirmed yet."""

    items: tuple[PiiSuggestion, ...]
    texts: tuple[str, ...]


def with_placeholders(text: str, added: Mapping[str, str]) -> str:
    """Put the new placeholders in place of the confirmed items, outside every other token."""

    if not added:
        return text
    token_of = {item: token for token, item in added.items()}
    longest_first = sorted(token_of, key=len, reverse=True)
    words = "|".join(re.escape(item) for item in longest_first)
    pattern = re.compile(rf"{PLACEHOLDER_PATTERN.pattern}|(?<!\w)(?:{words})(?!\w)")
    return pattern.sub(lambda found: token_of.get(found.group(0), found.group(0)), text)


def with_items(text: str, added: Mapping[str, str]) -> str:
    """Put the confirmed items back in place of their new placeholders."""

    for token, item in added.items():
        text = text.replace(token, item)
    return text


def _new_tokens(
    items: Mapping[str, PlaceholderKind], outputs: Mapping[str, object]
) -> dict[str, str]:
    """A placeholder for each item, numbered after the last one of its kind in the review."""

    placeholder = outputs["anonymise"]
    if not isinstance(placeholder, PlaceholderText):
        raise TypeError("the anonymise step did not return placeholder text")
    last: dict[PlaceholderKind, int] = {}
    for entity in placeholder.entities:
        last[entity.kind] = max(last.get(entity.kind, 0), entity.number)
    added: dict[str, str] = {}
    for item, kind in items.items():
        last[kind] = last.get(kind, 0) + 1
        added[placeholder_token(kind, last[kind])] = item
    return added


def _inside_a_placeholder(text: str, item: PiiSuggestion) -> bool:
    """True when the suggestion lies inside a whole placeholder token."""

    return any(
        token.start() <= item.span.start and item.span.end <= token.end()
        for token in PLACEHOLDER_PATTERN.finditer(text)
    )


def gate_text(
    *,
    text: str,
    outputs: Mapping[str, object],
    parties: tuple[Party, ...],
    detector: PiiDetector,
    confirmed: frozenset[str] = frozenset(),
) -> GateClear | GateNeedsConfirmation:
    """Replace the known names, then find the personal data that is still there.

    Input:   the typed text; the outputs of the review, holding `read` and
             `anonymise`; the parties of the review; the detector; the new
             items that the user confirmed, as typed.
    Output:  `GateClear` with the text after the known-name replacement, when
             nothing new is found; else `GateNeedsConfirmation` with the new
             findings.
    Raises:  the errors of `read_pasted_text`, `hide_names` and the detector.
    Effects: none; the detector reads the hidden text only (T1).

    A finding is new when its span is not inside a placeholder token. An empty
    text is clear without a read.
    """

    hidden = hide_names(outputs)(text)
    if text.strip() == "":
        return GateClear(text=hidden)
    contract = _contract_text(outputs)
    new = _new_items(hidden, parties, detector, contract)
    agreed = {item: found.kind for item, found in new if item in confirmed}
    added = _new_tokens(agreed, outputs)
    text_out = with_placeholders(hidden, added)
    left = _new_items(text_out, parties, detector, contract) if added else new
    if not left:
        return GateClear(text=text_out, added=added)
    return GateNeedsConfirmation(
        items=tuple(found for _, found in left), texts=tuple(item for item, _ in left)
    )


def _contract_text(outputs: Mapping[str, object]) -> str:
    """The placeholder text of the review: the words that the AI already has."""

    placeholder = outputs["anonymise"]
    if not isinstance(placeholder, PlaceholderText):
        raise TypeError("the anonymise step did not return placeholder text")
    return placeholder.text


def _is_known_company_word(
    item: PiiSuggestion, text: str, contract: str
) -> bool:
    """A company finding whose words the contract already sends is not new (S12D-M4-T5)."""

    return item.kind is PlaceholderKind.COMPANY and contract_still_has(
        text[item.span.start : item.span.end], contract
    )


def _new_items(
    hidden: str, parties: tuple[Party, ...], detector: PiiDetector, contract: str
) -> tuple[tuple[str, PiiSuggestion], ...]:
    """Each finding outside a placeholder, with its text, that the contract does not send."""

    document = read_pasted_text(hidden)
    clauses = split_clauses(document)
    findings = find_personal_data(
        PrivacyInput(document=document, clauses=clauses, parties=parties, terms=()),
        detector,
        frozenset(),
    )
    return tuple(
        (document.text[item.span.start : item.span.end], item)
        for item in findings
        if not _inside_a_placeholder(document.text, item)
        and not _is_known_company_word(item, document.text, contract)
    )
