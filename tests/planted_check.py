"""Read the planted cases through the code finders (S7-M5-T4).

The check runs the privacy steps as the `find`, `group` and `anonymise` steps
of `cli` do, then reads only the sent segments that hold no placeholder. A
token of the planted entity that is still there is a survivor.
"""

import re

from clause_tracer.core import Party, PiiDetector, PlaceholderKind
from clause_tracer.ingest import read_pasted_text, split_clauses
from clause_tracer.links import map_links
from clause_tracer.privacy import (
    PrivacyInput,
    anonymise,
    find_personal_data,
    group_entities,
)
from tests.planted import PlantedCase

SUFFIX_WORDS = frozenset({"Ltd", "Limited", "Inc", "LLC", "LLP"})


def _parties(case: PlantedCase) -> tuple[Party, ...]:
    """The typed party details that a cued template carries, and nothing else."""

    if not case.typed:
        return ()
    if case.kind is PlaceholderKind.ADDRESS:
        return (Party(name="Karim Benali", address=case.entity, yours=False),)
    return (Party(name=case.entity, address=None, yours=False),)


def readable_text(text: str, detector: PiiDetector, parties: tuple[Party, ...]) -> str:
    """Run the privacy steps and return the sent text outside every placeholder."""

    document = read_pasted_text(text)
    clauses = split_clauses(document)
    links = map_links(document, clauses)
    case = PrivacyInput(document=document, clauses=clauses, parties=parties, terms=links.terms)
    entities = group_entities(document, find_personal_data(case, detector))
    planted_text = anonymise(document, entities)
    return "\n".join(
        planted_text.text[segment.sent.start : segment.sent.end]
        for segment in planted_text.segments
        if segment.entity_id is None
    )


def survivors(case: PlantedCase, detector: PiiDetector) -> tuple[str, ...]:
    """Return the tokens of the planted entity that are still readable."""

    readable = readable_text(case.text, detector, _parties(case))
    tokens = (
        token
        for token in re.findall(r"\w+", case.entity)
        if len(token) >= 3 and token not in SUFFIX_WORDS
    )
    return tuple(token for token in tokens if re.search(rf"\b{re.escape(token)}\b", readable))
