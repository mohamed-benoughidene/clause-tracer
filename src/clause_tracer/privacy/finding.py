"""`find_personal_data`, the step 3 call (S4-M3-T6).

A fixed series of steps (P3): the code finders (with the short names of found
companies) and the detector, the check,
the allow-list, the governing-law place, the overlap resolve, the join of a
left-over company ending and the sentence split. The detector is passed in
(T2) and its error is never caught.
"""

import re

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
    key = match_key(text)
    # Same length as `text`, so every span is a span of `text` too.
    seen = plain_letters(text)
    companies = find_companies(seen)
    party_found = find_party_details(seen, case.parties, case.terms, key=key)
    raw = (
        *party_found,
        *find_patterns(seen),
        *companies,
        *find_short_names(seen, companies, case.parties, case.terms, key=key),
        *find_addresses(seen),
        *find_people(seen, key=key),
        *detector.find(text),
    )
    party_words = frozenset(
        word for party in case.parties for word in re.findall(r"[^\W\d_]+", fold_text(party.name))
    )
    checked = trim_suggestions(
        text,
        release_role_words(
            raw, text, tuple(item.span for item in party_found), side_words, party_words
        ),
    )
    allowed = allowed_term_texts(text, case.terms, checked)
    kept = drop_allowed(text, checked, allowed)
    kept = cut_in_places(text, kept, governing_law_places(text))
    resolved = resolve_overlaps(text, kept)
    joined = join_left_endings(text, resolved)
    return split_at_sentences(text, joined, sentence_starts(case.clauses))
