"""The person to write to for one party, from the signature lines of a contract (S12D-M4-T7).

It fills in the names of the message, so it never guesses (Spec 5). A company needs
one signature line that names one person. A party counts as a person only when that
name signs for itself, or starts with a title such as "Mr".
"""

import re
from collections.abc import Sequence
from typing import Final

from clause_tracer.core import Span
from clause_tracer.privacy._patterns import TITLE_WORDS
from clause_tracer.privacy.names import (
    SUFFIX_SWAPS,
    company_suffix,
    is_company_name,
    strip_honorific,
)
from clause_tracer.privacy.opening import readable_text
from clause_tracer.privacy.people import LEGAL_STOP_WORDS
from clause_tracer.privacy.soft_breaks import plain_line_ends

MAX_PERSON_WORDS: Final[int] = 4

_SIGNED: Final[str] = r"\b(?:signed|executed)(?:\s+as\s+(?:a\s+deed|an\s+agreement))?\s+"
_FOR: Final[str] = r"(?:for\s+and\s+)?on\s+behalf\s+of\s+"
_FOR_RE: Final = re.compile(r"[\s,]*" + _FOR, re.I)
_SIGNED_BY_RE: Final = re.compile(_SIGNED + r"by:?[ \t]+", re.I)
_BY_RE: Final = re.compile(r"\s*,?\s*(?:\([^()\n]*\)\s*,?\s*)?by:?[ \t]+", re.I)
_TITLE_RE: Final = re.compile(TITLE_WORDS + r"\b", re.I)
# What may stand right after a whole name. A name that could go on the next line is not sure.
_AFTER_NAME_RE: Final = re.compile(
    rf"\.?[ \t]*(?:\Z|\n[ \t]*(?:\n|\Z)|in\s+the\s+presence\s+of\b"
    rf"|\n[ \t]*(?:{TITLE_WORDS}|signed|executed|signature|date|dated|title|witness"
    rf"|in\s+the\s+presence\s+of|schedule)\b)",
    re.I,
)
_WORD_RE: Final = re.compile(r"[ \t]*([^\s,()]+)")
_NAME_WORD_RE: Final = re.compile(r"[^\W\d_](?:[^\W\d_]|['’-](?=[^\W\d_]))+")
_PARTICLES: Final[frozenset[str]] = frozenset(
    {"al", "bin", "da", "de", "del", "della", "den", "der", "di", "dos", "du", "el", "la", "le"}
    | {"ten", "ter", "van", "von"}
)
# A name with one of these can be an organisation, also with no "Ltd" at its end.
_ORGANISATION_WORDS: Final[frozenset[str]] = LEGAL_STOP_WORDS | frozenset(
    {"academy", "agency", "associates", "association", "authority", "bank", "board", "brothers"}
    | {"bureau", "centre", "center", "charity", "church", "city", "club", "collective", "college"}
    | {"consulting", "council", "creative", "design", "designs", "digital", "enterprises"}
    | {"foundation", "fund", "group", "holdings", "hospital", "industries", "institute"}
    | {"international", "lab", "labs", "library", "managing", "media", "ministry", "museum"}
    | {"network", "partners", "partnership", "press", "productions", "school", "society"}
    | {"software", "solutions", "studio", "studios", "systems", "team", "technologies"}
    | {"technology", "trust", "union", "university", "ventures", "works", "the", "name"}
)
_ORGANISATION_KIND: Final[str] = (
    r"(?:company|partnership|corporation|charity|firm|organi[sz]ation|body|association|trust)"
)


def find_contact(text: str, left_out: Sequence[Span], party_name: str) -> str | None:
    """Find the name to write to for one party, or none when it is not sure.

    Input:   the contract text, the hidden and deleted places in it, which are
             never read, and the name of the party.
    Output:  the name of a person, or "Sarah Jones, Brightline Studio Ltd" for a
             company that one person signs for.
    Raises:  nothing.
    Effects: none (T1).
    """

    readable = readable_text(plain_line_ends(text), left_out)
    name = " ".join(party_name.split())
    if is_company_name(name):
        signer = _signer(readable, name)
        return None if signer is None else f"{signer}, {name}"
    return _person(readable, name)


def _signer(text: str, company: str) -> str | None:
    """The one person in every signature line of this company."""

    company_name = _company_pattern(company)
    signers: set[str | None] = set()
    for line in re.finditer(_SIGNED + _FOR + company_name, text, re.I):
        by = _BY_RE.match(text, line.end())
        signers.add(None if by is None else _whole_name(text, by.end()))
    for line in _SIGNED_BY_RE.finditer(text):
        read = _read_name(text, line.end())
        end = line.end() if read is None else _after_title(text, read[1])
        behalf = re.compile(r"[\s,]*" + _FOR + company_name, re.I).match(text, end)
        if read is not None and behalf is not None:
            signers.add(read[0])
    return signers.pop() if len(signers) == 1 else None


def _company_pattern(company: str) -> str:
    """The company in the text: with any gaps, and "Ltd" for "Limited"."""

    words = company.rstrip(".,").split()
    suffix = company_suffix(company)
    swap = SUFFIX_SWAPS.get(suffix or "")
    endings = [re.escape(words[-1]), *([swap] if swap else [])]
    head = r"\s+".join(re.escape(word) for word in words[:-1])
    return rf"{head}\s+(?:{'|'.join(endings)})(?!\w)\.?"


def _person(text: str, party: str) -> str | None:
    """The party's own name, when something shows that it is a person."""

    words = strip_honorific(party.split())
    name = " ".join(words)
    if not _is_person_name(words) or _is_called_an_organisation(text, name):
        return None
    has_title = len(words) < len(party.split())
    signs_alone = any(
        _whole_name(text, line.end()) == name for line in _SIGNED_BY_RE.finditer(text)
    )
    return name if has_title or signs_alone else None


def _is_called_an_organisation(text: str, name: str) -> bool:
    spaced = r"\s+".join(re.escape(word) for word in name.split())
    kind = rf"\b{spaced}\s*,?\s+(?:is\s+)?an?\s+(?:[\w-]+\s+){{0,3}}{_ORGANISATION_KIND}\b"
    return re.search(kind, text, re.I) is not None


def _whole_name(text: str, start: int) -> str | None:
    """The name that starts here and that ends its line, with or without a job title."""

    read = _read_name(text, start)
    if read is None:
        return None
    name, end = read
    after_title = _after_title(text, end)
    is_for_another = _FOR_RE.match(text, after_title) is not None
    is_whole = _AFTER_NAME_RE.match(text, after_title) is not None
    return name if is_whole and not is_for_another else None


def _after_title(text: str, start: int) -> int:
    """The place after ", Director", or the same place when no job title follows."""

    comma = re.compile(r"[ \t]*,[ \t]*").match(text, start)
    title = None if comma is None else _TITLE_RE.match(text, comma.end())
    return start if title is None else title.end()


def _read_name(text: str, start: int) -> tuple[str, int] | None:
    """The words of a person's name from this place, on one line, and the place after them."""

    words: list[str] = []
    place = start
    while (word := _WORD_RE.match(text, place)) is not None:
        bare = word[1].rstrip(".:;")
        is_title = not words and bool(bare) and not strip_honorific([bare])
        is_part = bare in _PARTICLES and bool(words)
        is_name_word = _NAME_WORD_RE.fullmatch(bare) is not None and bare[0].isupper()
        if not (is_title or is_part or is_name_word):
            break
        place = word.start(1) + len(bare)
        if is_title:
            place = word.end()
            words.append(bare)
            continue
        words.append(bare)
        if word[1] != bare:
            break
    name = strip_honorific(words)
    return (" ".join(name), place) if _is_person_name(name) else None


def _is_person_name(words: Sequence[str]) -> bool:
    """Two to four words that look like a first name and a last name, and like nothing else."""

    if not 2 <= len(words) <= MAX_PERSON_WORDS:
        return False
    has_name_ends = all(
        _NAME_WORD_RE.fullmatch(word) and word[0].isupper() for word in (words[0], words[-1])
    )
    has_name_words = all(
        word in _PARTICLES or _NAME_WORD_RE.fullmatch(word) and word[0].isupper() for word in words
    )
    # "SARAH JONES" would give the greeting "Hi SARAH,".
    is_in_capitals = any(len(word) > 2 and word.isupper() for word in words)
    is_an_organisation = any(word.casefold() in _ORGANISATION_WORDS for word in words)
    has_company_ending = is_company_name(" ".join(words))
    is_unsure = is_in_capitals or is_an_organisation or has_company_ending
    return has_name_ends and has_name_words and not is_unsure
