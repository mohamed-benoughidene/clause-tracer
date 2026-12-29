"""`find_personal_data`, the step 3 call (S4-M3-T6).

A fixed series of steps (P3): the code finders (with the short names of found
companies) on the text and on its soft-break copy, the detector on the text,
the check, the allow-list, the governing-law place, the overlap resolve, the
join of a left-over company ending and the sentence split. The detector is
passed in (T2) and its error is never caught.
"""

import re
from collections.abc import Sequence

from clause_tracer.core import (
    PiiDetector,
    PiiSuggestion,
    plain_letters,
)
from clause_tracer.privacy._match import match_key
from clause_tracer.privacy.addresses import find_addresses
from clause_tracer.privacy.companies import find_companies
from clause_tracer.privacy.names import fold_text
from clause_tracer.privacy.party import find_party_details
from clause_tracer.privacy.patterns import find_patterns
from clause_tracer.privacy.people import find_people
from clause_tracer.privacy.places import governing_law_places
from clause_tracer.privacy.resolve import (
    allowed_term_texts,
    cut_in_places,
    drop_allowed,
    join_left_endings,
    resolve_overlaps,
    sentence_starts,
    split_at_sentences,
    trim_suggestions,
)
from clause_tracer.privacy.role_words import release_role_words
from clause_tracer.privacy.sample_input import PrivacyInput
from clause_tracer.privacy.short_names import find_short_names
from clause_tracer.privacy.soft_breaks import plain_line_ends, soft_break_copy


def _code_finds(
    view: str, case: PrivacyInput
) -> tuple[tuple[PiiSuggestion, ...], tuple[PiiSuggestion, ...]]:
    """The party-details finds and the other code finds of one view of the text."""

    key = match_key(view)
    companies = find_companies(view)
    party_found = find_party_details(view, case.parties, case.terms, key=key)
    others = (
        *find_patterns(view),
        *companies,
        *find_short_names(view, companies, case.parties, case.terms, key=key),
        *find_addresses(view),
        *find_people(view, key=key),
    )
    return party_found, others


def _added(
    found: Sequence[PiiSuggestion], existing: Sequence[PiiSuggestion]
) -> list[PiiSuggestion]:
    """The finds that `existing` does not hold yet, in their order."""

    held = set(existing)
    return [item for item in found if item not in held]


def find_personal_data(
    case: PrivacyInput,
    detector: PiiDetector,
    side_words: frozenset[str] = frozenset(),
) -> tuple[PiiSuggestion, ...]:
    """Find every suggestion of personal data in one privacy input.

    Input:   the privacy input, the detector to run once over the whole text,
             and the words of the playbook's side.
    Output:  the kept suggestions, sorted and with no overlap.
    Raises:  ValueError from a part, and any error from the detector.
    Effects: none (T1).
    """

    text = case.document.text
    # Same length as `text`, so every span is a span of `text` too. A "\r\n" reads as a
    # space and a "\n", so the finders see the same text for every line end (S12D-M4-T8).
    lines = plain_line_ends(text)
    seen = plain_letters(lines)
    starts = frozenset(clause.span.start for clause in case.clauses)
    copy = soft_break_copy(seen, starts)
    views = (seen,) if copy == seen else (seen, copy)
    per_view = [_code_finds(view, case) for view in views]
    party_found, other_found = per_view[0]
    for extra_party, extra_other in per_view[1:]:
        party_found = (*party_found, *_added(extra_party, party_found))
        other_found = (*other_found, *_added(extra_other, other_found))
    raw = (*party_found, *other_found, *detector.find(text))
    party_words = frozenset(
        word for party in case.parties for word in re.findall(r"[^\W\d_]+", fold_text(party.name))
    )
    checked = trim_suggestions(
        lines,
        release_role_words(
            raw, lines, tuple(item.span for item in party_found), side_words, party_words
        ),
    )
    allowed = allowed_term_texts(lines, case.terms, checked)
    kept = drop_allowed(lines, checked, allowed)
    kept = cut_in_places(lines, kept, governing_law_places(lines))
    resolved = resolve_overlaps(lines, kept)
    joined = join_left_endings(lines, resolved)
    return split_at_sentences(lines, joined, sentence_starts(case.clauses))
