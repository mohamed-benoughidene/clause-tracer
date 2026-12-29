"""The parties that the opening lines of a contract name (S12D-M4-T9).

The finder fills in the party card, so it never guesses (Spec 5). It reads two
forms only: a "Parties" block with one numbered entry for each party, and
"between X ... and Y ...". Each party must have a quoted role, such as
("the Agency"). When one party of the opening can't be read, it returns none.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from clause_tracer.core import DefinedTerm, Span
from clause_tracer.privacy._patterns import MONTHS, START_TOKEN_RE
from clause_tracer.privacy.names import EXTENDED_COMPANY_SUFFIXES, fold_text
from clause_tracer.privacy.soft_breaks import plain_line_ends

MAX_OPENING: Final[int] = 6_000
MAX_PARTY: Final[int] = 700
MAX_ADDRESS: Final[int] = 200
MAX_NAME_WORDS: Final[int] = 12

# One character that no contract holds. It marks a place that must not be read.
_LEFT_OUT: Final[str] = "\x00"
_LEFT_OUT_LINE_RE: Final = re.compile(rf"^[ \t]*{_LEFT_OUT}[ \t{_LEFT_OUT}]*(?:\n|\Z)", re.M)
_LEFT_OUT_BY_A_SPACE_RE: Final = re.compile(rf"(?<=\s){_LEFT_OUT}+|{_LEFT_OUT}+(?=\s|\Z)")

_FIRST_CLAUSE_RE: Final = re.compile(
    rf"^[ \t#*]*(?:(?:clause|section|article)[ \t]+(?:1|I|one)\b|1(?:\.[01])?[.):][ \t]*\S"
    rf"|1(?:\.[01])?[ \t]+(?!{MONTHS}\b)[A-Z])",
    re.M | re.I,
)
_MARK: Final[str] = r"(?P<open>\(?)(?P<mark>[0-9]{1,2}|[A-Za-z])(?P<close>[.)])[ \t]+"
_MARK_RE: Final = re.compile(_MARK)
_BLOCK_RE: Final = re.compile(
    r"^[ \t#*]*(?:the[ \t]+)?parties\b[ \t:*]*\s*(?=" + _MARK + ")", re.M | re.I
)
_BETWEEN_RE: Final = re.compile(r"\bbetween\b[ \t:]*\s*", re.I)
_ROLE_RE: Final = re.compile(
    r"\((?P<lead>[^()\"“”‘’]{0,60})[\"“‘](?P<role>[^()\"“”‘’]{1,60})[\"”’][^()]{0,60}\)"
)
_JOINED_RE: Final = re.compile(r"\b(?:each|both|together|collectively|jointly)\b", re.I)
_ARTICLE_RE: Final = re.compile(r"^(?:the|a|an)\s+", re.I)
_ENTRY_END_RE: Final = re.compile(r"[ \t]*[.,;]?(?:[ \t]*\band\b)?[ \t]*(?=\n|\Z|\()", re.I)
_AND_RE: Final = re.compile(r"\s*[.,;]?\s*(?:-\s*)?\band\b(?:\s*-)?\s*", re.I)
_COMMA_RE: Final = re.compile(r"\s*[,;]\s*")

_BLANK_CHARACTERS: Final[frozenset[str]] = frozenset('[]{}<>_…•"“”:;@' + _LEFT_OUT)
_JOINING_WORDS: Final[frozenset[str]] = frozenset({"and", "or", "of", "between", "to", "by"})
_NAME_PARTICLES: Final[frozenset[str]] = frozenset(
    {"&", "al", "bin", "da", "de", "del", "della", "den", "der", "di", "dos", "du", "el", "la"}
    | {"le", "ten", "ter", "van", "von", "y"}
)
_FINAL_SUFFIXES: Final[frozenset[str]] = frozenset({"ltd", "limited", "llc", "llp", "plc", "inc"})
_BLANK_NAME_WORDS: Final[frozenset[str]] = EXTENDED_COMPANY_SUFFIXES | frozenset(
    {"name", "full", "legal", "insert", "company", "client", "customer", "contractor", "supplier"}
    | {"provider", "service", "consultant", "freelancer", "developer", "designer", "agency"}
    | {"party", "first", "second", "the", "a", "b", "x", "xx", "xxx", "xxxx", "tbc", "tbd"}
    | {"individual", "organisation", "organization", "business", "employer", "vendor", "buyer"}
)
_DESCRIBING: Final[str] = (
    r"(?:a|an|whose|with|having|incorporated|registered|company|being|residing|resident|located"
    r"|established|organi[sz]ed|represented|acting|domiciled|living)"
)
_DESCRIBING_RE: Final = re.compile(_DESCRIBING + r"\b")
_AND_IN_A_DESCRIPTION_RE: Final = re.compile(
    r"\band\s+(?:Wales|Scotland|Northern Ireland|(?:whose|with|having|registered|company|its)\b)"
)
_ADDRESS_CUE_RE: Final = re.compile(
    r"(?:^|,\s*)of\s+"
    r"|\b(?:residing|resident|located|living|domiciled)\s+at\s+"
    r"|\b(?:office|address|place of business)(?:\s+(?:is|being))?"
    r"(?:\s+(?:located\s+|situated\s+)?at)?:?\s+(?=[A-Z0-9])"
)
_ADDRESS_END_RE: Final = re.compile(
    rf"\s*(?:;|\(|,?\s+(?=(?:and\s+)?(?:{_DESCRIBING}|hereinafter|trading|its)\b))"
)


@dataclass(frozen=True, slots=True, kw_only=True)
class OpeningParty:
    """One party as the opening lines name it. The role is the text inside the quotes."""

    name: str
    address: str | None
    role: str


def find_opening_parties(
    text: str, left_out: Sequence[Span], terms: Sequence[DefinedTerm]
) -> tuple[OpeningParty, ...]:
    """Find the parties that the opening lines name, or none when it is not sure.

    Input:   the contract text, the hidden and deleted places in it, which are
             never read, and the defined terms: a role must be one of them.
    Output:  every party in the order of the contract, or an empty tuple.
    Raises:  nothing.
    Effects: none (T1).
    """

    # A "\r\n" reads as a space and a "\n", so both give the same parties (S12D-M4-T8).
    opening = readable_text(plain_line_ends(text)[:MAX_OPENING], left_out)
    roles = frozenset(_role_key(term.term) for term in terms)
    block = _BLOCK_RE.search(opening)
    first_clause = _FIRST_CLAUSE_RE.search(opening)
    # The first entry of a block can look like clause 1, so it is allowed to be that line.
    is_block_first = block is not None and (
        first_clause is None or block.end() <= first_clause.end()
    )
    if block is not None and is_block_first:
        found = _read_block(opening, block.end(), roles)
    else:
        limit = len(opening) if first_clause is None else first_clause.start()
        found = _read_between(opening[:limit], roles)
    names = {fold_text(party.name) for party in found}
    found_roles = {_role_key(party.role) for party in found}
    is_sure = len(found) >= 2 and len(names) == len(found) == len(found_roles)
    return found if is_sure else ()


def readable_text(text: str, left_out: Sequence[Span]) -> str:
    """The text with the places that must not be read marked, so that no pattern crosses them."""

    characters = list(text)
    for span in left_out:
        for place in range(span.start, min(span.end, len(characters))):
            if characters[place] != "\n":
                characters[place] = _LEFT_OUT
    # A place left out beside a space takes nothing from a word, so it is only a gap.
    readable = _LEFT_OUT_LINE_RE.sub("", "".join(characters))
    return _LEFT_OUT_BY_A_SPACE_RE.sub(" ", readable)


def _role_key(role: str) -> str:
    return fold_text(_ARTICLE_RE.sub("", role.strip())).strip()


def _read_block(opening: str, start: int, roles: frozenset[str]) -> tuple[OpeningParty, ...]:
    """The entries of a "Parties" block. An entry that can't be read gives none."""

    parties: list[OpeningParty] = []
    place = start
    expected: tuple[str, str, str] | None = None
    while (mark := _MARK_RE.match(opening, place)) is not None:
        style = (mark["open"], mark["mark"], mark["close"])
        if expected is None and mark["mark"] not in ("1", "a", "A"):
            return ()
        if expected is not None and style != expected:
            break
        read = _read_party(opening, mark.end(), roles)
        if read is None:
            return ()
        party, after = read
        end = _ENTRY_END_RE.match(opening, after)
        if end is None:
            return ()
        parties.append(party)
        expected = (mark["open"], _next_mark(mark["mark"]), mark["close"])
        place = end.end()
        while place < len(opening) and opening[place].isspace():
            place += 1
    if expected is None:
        return ()
    # The next number further on is an entry that was not reached.
    first_clause = _FIRST_CLAUSE_RE.search(opening, place)
    limit = len(opening) if first_clause is None else first_clause.start()
    missed = re.compile(r"^[ \t]*" + re.escape("".join(expected)) + r"[ \t]", re.M)
    return () if missed.search(opening[place:limit]) else tuple(parties)


def _next_mark(mark: str) -> str:
    return str(int(mark) + 1) if mark.isdigit() else chr(ord(mark) + 1)


def _read_between(opening: str, roles: frozenset[str]) -> tuple[OpeningParty, ...]:
    """The parties of "between X ... and Y ...", from the first one that gives a role."""

    places = list(_BETWEEN_RE.finditer(opening))
    for index, between in enumerate(places):
        next_start = places[index + 1].start() if index + 1 < len(places) else len(opening)
        role = _ROLE_RE.search(opening, between.end(), between.end() + MAX_PARTY)
        if role is None or role.start() > next_start:
            continue
        return _read_list(opening, between.end(), roles)
    return ()


def _read_list(opening: str, start: int, roles: frozenset[str]) -> tuple[OpeningParty, ...]:
    parties: list[OpeningParty] = []
    place = start
    has_and = False
    while True:
        mark = _MARK_RE.match(opening, place)
        # "A. Smith" is a name, so only a mark in brackets counts here.
        is_numbered = mark is not None and mark["open"] == "("
        read = _read_party(opening, mark.end() if mark and is_numbered else place, roles)
        if read is None:
            return ()
        party, place = read
        parties.append(party)
        joined = _AND_RE.match(opening, place)
        comma = _COMMA_RE.match(opening, place)
        if joined is not None:
            has_and = True
            place = joined.end()
        elif has_and:
            return tuple(parties)
        elif comma is not None:
            place = comma.end()
        else:
            return ()


def _read_party(opening: str, start: int, roles: frozenset[str]) -> tuple[OpeningParty, int] | None:
    """The party that starts here and the place after its role, or None when it is not sure."""

    bracket = _ROLE_RE.search(opening, start, start + MAX_PARTY)
    if bracket is None:
        return None
    role = " ".join(bracket["role"].split())
    is_for_several = _JOINED_RE.search(bracket["lead"] + " " + role) is not None
    if is_for_several or _role_key(role) not in roles:
        return None
    words = opening[start : bracket.start()].split()
    count = _name_length(words)
    if count == 0:
        return None
    name = " ".join(words[:count]).rstrip(",")
    rest = " ".join(words[count:])
    ends_at_a_comma = words[count - 1].endswith(",")
    if not _is_a_name(name.split()) or not _is_a_description(rest, ends_at_a_comma):
        return None
    return OpeningParty(name=name, address=_address(rest), role=role), bracket.end()


def _name_length(words: Sequence[str]) -> int:
    """How many words, from the first, can belong to a name."""

    count = 0
    for index, word in enumerate(words):
        bare = word.rstrip(",")
        if not _is_name_word(bare, is_first=index == 0):
            break
        count += 1
        following = words[index + 1] if index + 1 < len(words) else ""
        if word.endswith(",") and _suffix_key(following) not in EXTENDED_COMPANY_SUFFIXES:
            break
    return count


def _suffix_key(word: str) -> str:
    return word.rstrip(",").replace(".", "").casefold()


def _is_name_word(word: str, *, is_first: bool) -> bool:
    if not word or not _BLANK_CHARACTERS.isdisjoint(word) or word.casefold() in _JOINING_WORDS:
        return False
    is_short_bracket = re.fullmatch(r"\([^\W\d_]{2,12}\)", word) is not None and word[1].isupper()
    is_middle_part = word in _NAME_PARTICLES or is_short_bracket
    if is_middle_part:
        return not is_first
    return "(" not in word and ")" not in word and (word[0].isupper() or word[0].isdigit())


def _is_a_name(words: Sequence[str]) -> bool:
    keys = [_suffix_key(word) for word in words]
    has_a_letter = any(character.isalpha() for word in words for character in word)
    ends_as_a_company = keys[-1] in EXTENDED_COMPANY_SUFFIXES
    has_a_number = any(word[0].isdigit() for word in words)
    goes_on_after_a_company = any(key in _FINAL_SUFFIXES for key in keys[:-1])
    is_blank = all(key in _BLANK_NAME_WORDS for key in keys)
    is_too_long = len(words) > MAX_NAME_WORDS
    is_unsure = goes_on_after_a_company or is_blank or is_too_long
    return has_a_letter and not is_unsure and (ends_as_a_company or not has_a_number)


def _is_a_description(rest: str, ends_at_a_comma: bool) -> bool:
    """Whether the words after a name only describe it, so that the name is whole."""

    if _AND_IN_A_DESCRIPTION_RE.sub("", rest).casefold().count(" and "):
        return False
    if not rest or _DESCRIBING_RE.match(rest):
        return True
    if rest.startswith("("):
        return len(rest) > 1 and (rest[1].islower() or rest[1].isdigit())
    if rest.startswith("of "):
        # "University of Leeds" and "Karim Benali of Leeds" look the same without a number.
        return ends_at_a_comma or _starts_an_address(rest[3:])
    return ends_at_a_comma and _starts_an_address(rest)


def _starts_an_address(text: str) -> bool:
    return text[:1].isdigit() or START_TOKEN_RE.match(text) is not None


def _address(rest: str) -> str | None:
    """The whole address after clear words such as "whose registered office is at"."""

    cue = _ADDRESS_CUE_RE.search(rest)
    if cue is None:
        return None
    found = rest[cue.end() :]
    end = _ADDRESS_END_RE.search(found)
    address = (found if end is None else found[: end.start()]).rstrip(" ,;")
    if end is not None and end.group().endswith("("):
        after = found[end.end() :].partition(")")[2].lstrip(" ,")
        if after and _DESCRIBING_RE.match(after) is None:
            return None
    has_a_digit = any(character.isdigit() for character in address)
    is_readable = _BLANK_CHARACTERS.isdisjoint(address) and " and " not in address
    return address if has_a_digit and is_readable and len(address) <= MAX_ADDRESS else None
