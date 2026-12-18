"""The name gate of a rewrite (S11-M3-T4).

Before an instruction or a rewritten clause is sent, it passes the same
name gate as a sent review: the known names of the review become their
placeholders, and any personal data that is still found needs the user's
confirmation.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from clause_tracer.cli.names import hide_names
from clause_tracer.core import Party, PiiDetector, PiiSuggestion
from clause_tracer.core.scans import PLACEHOLDER_PATTERN
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.privacy import PrivacyInput, find_personal_data


@dataclass(frozen=True, slots=True, kw_only=True)
class GateClear:
    """The text with every known name replaced by its placeholder."""

    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class GateNeedsConfirmation:
    """Personal data that the user has not confirmed yet."""

    items: tuple[PiiSuggestion, ...]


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
) -> GateClear | GateNeedsConfirmation:
    """Replace the known names, then find the personal data that is still there.

    Input:   the typed text; the outputs of the review, holding `read` and
             `anonymise`; the parties of the review; the detector.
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
    document = read_pasted_text(hidden)
    clauses = split_clauses(document)
    findings = find_personal_data(
        PrivacyInput(document=document, clauses=clauses, parties=parties, terms=()),
        detector,
        frozenset(),
    )
    new = tuple(item for item in findings if not _inside_a_placeholder(document.text, item))
    if not new:
        return GateClear(text=hidden)
    return GateNeedsConfirmation(items=new)
