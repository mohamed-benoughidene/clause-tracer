"""Find personal data in clauses and turn it into placeholder text.

Implements Spec section 6.1 steps 3-4; 8.
"""

from clause_tracer.privacy._tokens import placeholder_token
from clause_tracer.privacy.corrections import (
    apply_corrections,
    find_typed,
    kept_rows,
    regroup_entities,
)
from clause_tracer.privacy.doubts import find_doubts
from clause_tracer.privacy.entities import group_entities
from clause_tracer.privacy.finding import find_personal_data
from clause_tracer.privacy.known_names import (
    NameReplacement,
    NamesReplaced,
    contract_still_has,
    replace_known_names,
    without_words_the_contract_sends,
)
from clause_tracer.privacy.opening import OpeningParty, find_opening_parties
from clause_tracer.privacy.placeholder import (
    anonymise,
    map_to_original,
    restore_reply,
    restore_text,
)
from clause_tracer.privacy.places import governing_law_places
from clause_tracer.privacy.render import render_privacy_report
from clause_tracer.privacy.sample_input import (
    PrivacyInput,
    dump_privacy_fixture,
    load_privacy_fixture,
)
from clause_tracer.privacy.signing import find_contact

__all__: list[str] = [
    "NameReplacement",
    "NamesReplaced",
    "OpeningParty",
    "PrivacyInput",
    "anonymise",
    "contract_still_has",
    "apply_corrections",
    "dump_privacy_fixture",
    "find_contact",
    "find_doubts",
    "find_opening_parties",
    "find_personal_data",
    "find_typed",
    "governing_law_places",
    "group_entities",
    "kept_rows",
    "load_privacy_fixture",
    "map_to_original",
    "placeholder_token",
    "regroup_entities",
    "render_privacy_report",
    "replace_known_names",
    "without_words_the_contract_sends",
    "restore_reply",
    "restore_text",
]
