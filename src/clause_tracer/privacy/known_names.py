"""Known names replaced in typed text (S8-M3-T2).

The position text and the rewrite instruction are typed by the user, so
they are not the contract text: a name there may be written in any case.
One-word names therefore match without regard to case (D19). The names
come from the confirmed entities and the contract text, so every variant
of one name maps to the same placeholder. A well-formed placeholder in
the text is left whole: it is not escaped and no name is read inside it,
so running this on its own output changes nothing.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from clause_tracer.core import MatchKey, PlaceholderEntity, Span
from clause_tracer.privacy._match import match_key
from clause_tracer.privacy._tokens import ESCAPES, placeholder_token
from clause_tracer.privacy.placeholder import TOKEN_RE


@dataclass(frozen=True, slots=True, kw_only=True)
class NameReplacement:
    """One name replaced: where in the new text, the name, and its placeholder."""

    span: Span
    name: str
    placeholder: str


@dataclass(frozen=True, slots=True, kw_only=True)
class NamesReplaced:
    """The new text, and every name replaced in it."""

    text: str
    replacements: tuple[NameReplacement, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Match:
    """One place where a name was found, before overlaps are resolved."""

    span: Span
    name: str
    placeholder: str


def replace_known_names(
    text: str,
    entities: Sequence[PlaceholderEntity],
    original_text: str,
) -> NamesReplaced:
    """Replace every known name in typed text with its placeholder.

    Input:   the typed text; the confirmed entities; the contract text that
             the entity spans point into.
    Output:  the new text, and every replacement with its span in the new
             text, the name as written there and the placeholder.
    Raises:  nothing.
    Effects: none (T1).

    The names are the contract text at each entity span, so every variant
    counts. A longer name wins over a shorter name that it contains.
    Marker characters outside a well-formed placeholder are escaped as
    `anonymise` escapes them, so the text can never forge a placeholder.
    """

    names: dict[str, str] = {}
    for entity in entities:
        token = placeholder_token(entity.kind, entity.number)
        for entity_span in entity.spans:
            name = original_text[entity_span.start : entity_span.end]
            if name:
                names.setdefault(name, token)

    key = match_key(text)
    tokens = tuple((match.start(), match.end()) for match in TOKEN_RE.finditer(text))
    matches = _find_matches(key, names, tokens)
    chosen = _without_overlaps(matches)

    pieces: list[str] = []
    replacements: list[NameReplacement] = []
    written = 0
    index = 0
    chosen_at = {match.span.start: match for match in chosen}
    tokens_at = dict(tokens)
    while index < len(text):
        found = chosen_at.get(index)
        if found is not None:
            pieces.append(found.placeholder)
            replacements.append(
                NameReplacement(
                    span=Span(start=written, end=written + len(found.placeholder)),
                    name=found.name,
                    placeholder=found.placeholder,
                )
            )
            written += len(found.placeholder)
            index = found.span.end
            continue
        token_end = tokens_at.get(index)
        if token_end is not None:
            pieces.append(text[index:token_end])
            written += token_end - index
            index = token_end
            continue
        piece = ESCAPES.get(text[index], text[index])
        pieces.append(piece)
        written += len(piece)
        index += 1
    return NamesReplaced(text="".join(pieces), replacements=tuple(replacements))


def _find_matches(
    key: MatchKey,
    names: dict[str, str],
    tokens: tuple[tuple[int, int], ...],
) -> tuple[_Match, ...]:
    """Every whole-word hit of every name, outside the placeholders."""

    found: list[_Match] = []
    for name, placeholder in names.items():
        folded = match_key(name).text
        if not folded:
            continue
        position = 0
        while True:
            index = key.text.find(folded, position)
            if index < 0:
                break
            end = index + len(folded)
            starts_a_word = index == 0 or not key.text[index - 1].isalnum()
            ends_a_word = end == len(key.text) or not key.text[end].isalnum()
            span = Span(start=key.to_canonical[index], end=key.to_canonical[end])
            is_a_whole_word = starts_a_word and ends_a_word
            if is_a_whole_word and not _touches(tokens, span):
                found.append(_Match(span=span, name=name, placeholder=placeholder))
            position = index + 1
    return tuple(found)


def _touches(tokens: tuple[tuple[int, int], ...], span: Span) -> bool:
    """True when the span overlaps a well-formed placeholder."""

    return any(span.start < end and start < span.end for start, end in tokens)


def _without_overlaps(matches: tuple[_Match, ...]) -> tuple[_Match, ...]:
    """Keep the longer name at each place, in text order."""

    chosen: list[_Match] = []
    ordered = sorted(matches, key=lambda match: (match.span.start, -match.span.end))
    for match in ordered:
        if chosen and match.span.start < chosen[-1].span.end:
            continue
        chosen.append(match)
    return tuple(chosen)
