"""The code-written sentences of a position's panel (S8-M6-T3).

Templates are data: `checking/templates/panel.toml` holds one entry for each
sentence, keyed by part, level or reason, and position type. The builder
picks the entries and fills the slots only from checked values. A slot never
holds text from the AI (Spec 6.1 step 10, ADR 0011).
"""

import string
import tomllib
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Final

from clause_tracer.checking.values import holds_exception_word
from clause_tracer.core import (
    Answer,
    CheckedValue,
    ClauseId,
    GoverningLaw,
    Level,
    MatchFound,
    MatchResult,
    MatchUnconfirmed,
    NothingFound,
    NumberRule,
    PanelPart,
    PanelText,
    Position,
    PositionPanel,
    PositionType,
    ReasonCode,
    ToolLabel,
    Unit,
    WrittenBy,
    YesNoRule,
    clauses_deciding_first,
    counts_as_missing,
    explaining_reason,
    unsure_by_condition,
)

type Templates = Mapping[str, str]

TEMPLATES_PATH: Final[Path] = Path(__file__).parent / "templates" / "panel.toml"

# The closed slot list of panel.toml's first comment.
SLOT_NAMES: frozenset[str] = frozenset(
    {
        "value",
        "unit",
        "limit",
        "clause",
        "heading",
        "topic",
        "place",
        "count",
        "other_clause",
        "quote_word",
        "subject",
        "playbook",
        "limit_name",
        "places",
        "clauses",
    }
)

# A slot with no source in stage 8: no entry may use it.
_NO_SOURCE_SLOTS: frozenset[str] = frozenset({"heading"})

_PARTS: frozenset[str] = frozenset(
    {
        "lead",
        "source_line",
        "other_level",
        "what_to_check",
        "missing_text",
        "pencilled_line",
        "note",
        "reason",
        "question",
        "law",
    }
)

_NAMES: frozenset[str] = frozenset(
    {
        *(level.value for level in Level),
        *(f"missing_{level.value}" for level in Level),
        "missing_unloaded",
        # The lead of a firm conditional yes (S10B-M1-T5).
        "conditional_yes_acceptable",
        "conditional_yes_preferred",
        # The lead when the clause that was read does not answer (S10B-M1-T6).
        "missing_near",
        # The note of a firm number that an unloaded document could change (S10B-M1-T7).
        "number_unloaded",
        *(code.value for code in ReasonCode),
        # The names panel.toml uses that are not a level or a reason.
        "any",
        "judged",
        "range_unsure",
        "missing",
        "searched",
        "no_word_list",
        # The words for a vague value with no quoted word.
        "vague_no_quote",
        # The law line's keys: one place, two places, no law.
        "found",
        "two",
        "none",
        # The law line when there are more places or clauses that are not confirmed.
        "several",
        "unconfirmed",
        "unconfirmed_many",
        "mixed_named",
        "mixed_one",
        "mixed_many",
        "mixed_end_two",
        "mixed_end_many",
        # The notes of a found words position (S10B-M2-T3).
        "clauses_not_judged",
        "clause_not_judged",
        "clause_has_exception",
    }
)

_KINDS: frozenset[str] = frozenset({*(kind.value for kind in PositionType), "any"})

_AI_PARTS: tuple[PanelPart, ...] = (
    PanelPart.REASON,
    PanelPart.READING_1,
    PanelPart.READING_2,
    PanelPart.QUESTION,
)


class _Slots(dict[str, str]):
    """The slot values; a missing name raises KeyError."""

    def __missing__(self, key: str) -> str:
        raise KeyError(key)


def _slot_names(template: str) -> tuple[str, ...]:
    """The slot names of one template text, in order."""

    return tuple(
        field.split(".")[0].split("[")[0]
        for _, field, _, _ in string.Formatter().parse(template)
        if field is not None
    )


def _check_key(key: str) -> None:
    pieces = key.split(".")
    follows_grammar = (
        len(pieces) == 3 and pieces[0] in _PARTS and pieces[1] in _NAMES and pieces[2] in _KINDS
    )
    if not follows_grammar:
        raise ValueError(f"panel key does not follow the grammar: {key}")


def load_templates(path: Path) -> Templates:
    """Read the panel templates, or raise ValueError for a broken entry.

    Input:   the path of a TOML file with one [entry."<key>"] table for each
             sentence; a key is `<part>.<level or reason>.<position type or any>`.
    Output:  a frozen mapping from key to the entry's text.
    Raises:  ValueError for a key that does not follow the grammar, a slot name
             outside the closed list, or the slot `heading`, which has no source
             in stage 8.
    Effects: reads the file (T2).
    """

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    entries = data.get("entry")
    if not isinstance(entries, dict):
        raise ValueError(f"no entry table in {path.name}")
    loaded: dict[str, str] = {}
    for key, entry in entries.items():
        _check_key(key)
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
            raise ValueError(f"entry {key} has no text")
        text = entry["text"]
        slots = set(_slot_names(text))
        unknown = slots - SLOT_NAMES
        if unknown:
            raise ValueError(f"entry {key} uses an unknown slot: {min(unknown)}")
        no_source = slots & _NO_SOURCE_SLOTS
        if no_source:
            raise ValueError(f"entry {key} uses a slot with no source: {min(no_source)}")
        loaded[key] = text
    return MappingProxyType(loaded)


def _plain(number: Decimal) -> str:
    """A number without trailing zeros, for the words of a panel."""

    text = format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _is_computed_percent(value: CheckedValue, position: Position) -> bool:
    """True for a share worked out from an amount and a total (Spec 5, Rule 1)."""

    return (
        isinstance(position.rule, NumberRule)
        and position.rule.unit is Unit.PERCENT
        and value.amount is not None
        and value.total is not None
        and value.total != 0
    )


def _percent_text(value: CheckedValue, limits: tuple[Decimal, ...]) -> str:
    """The computed share with the fewest decimals (0 to 4) that still shows
    a difference from each limit when the exact share differs from it."""

    assert value.amount is not None and value.total is not None
    exact = value.amount * 100 / value.total
    shown = exact
    for decimals in range(5):
        shown = exact.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
        keeps_each_difference = all((shown == limit) == (exact == limit) for limit in limits)
        if keeps_each_difference:
            break
    return _plain(shown)


def _first_reason(label: ToolLabel, *, conditional_unsure: bool) -> ReasonCode | None:
    return explaining_reason(label.reasons, conditional_unsure=conditional_unsure)


def _clause_ids(match: MatchResult) -> tuple[ClauseId, ...]:
    if isinstance(match, MatchFound):
        return match.clause_ids
    if isinstance(match, MatchUnconfirmed):
        return match.clauses_to_read
    return ()


_CLAUSE_SLOT_INDEX: Final[Mapping[str, int]] = MappingProxyType({"clause": 0, "other_clause": 1})
_HEADING_MAX_LENGTH: Final = 60


_THIS_CLAUSE: Final = "this clause"
_NO_NUMBER_CLAUSE: Final = "a clause with no number"


def _clause_phrase(
    clause_id: ClauseId,
    clause_numbers: Mapping[ClauseId, str | None],
    clause_headings: Mapping[ClauseId, str | None],
    no_number: str = _THIS_CLAUSE,
) -> str:
    """The words for one clause: its number, else its heading, else `no_number`."""

    number = clause_numbers.get(clause_id)
    if number:
        return f"clause {number}"
    heading = clause_headings.get(clause_id)
    stripped = heading.strip() if heading is not None else ""
    if 1 <= len(stripped) <= _HEADING_MAX_LENGTH:
        return f"the clause headed ‘{stripped}’"
    return no_number


# Word slots that start with a capital when they begin a sentence (S10B-M1-T5).
_CAPITAL_AT_SENTENCE_START: Final[frozenset[str]] = frozenset({"clauses", "playbook"})


def _fill(
    template: str,
    slots: Mapping[str, str],
    clause_ids: tuple[ClauseId, ...],
    clause_numbers: Mapping[ClauseId, str | None],
    clause_headings: Mapping[ClauseId, str | None],
    no_number: str = _THIS_CLAUSE,
) -> str:
    """Fill one template; an empty unit drops the space after it.

    The phrase starts with a capital when it begins a sentence: at the start of
    the text, or directly after ". ". Only its first letter changes.
    """

    if slots.get("unit") == "":
        template = template.replace("{value} {unit}", "{value}")
    filled = _Slots(slots)
    pieces: list[str] = []
    for literal, field, _, _ in string.Formatter().parse(template):
        pieces.append(literal)
        if field is None:
            continue
        index = _CLAUSE_SLOT_INDEX.get(field)
        text_so_far = "".join(pieces)
        starts_sentence = text_so_far == "" or text_so_far.endswith(". ")
        if index is None:
            word = filled[field]
            if field in _CAPITAL_AT_SENTENCE_START and starts_sentence:
                word = word[0].upper() + word[1:]
            pieces.append(word)
            continue
        if index >= len(clause_ids):
            raise KeyError(field)
        phrase = _clause_phrase(clause_ids[index], clause_numbers, clause_headings, no_number)
        if starts_sentence:
            phrase = phrase[0].upper() + phrase[1:]
        pieces.append(phrase)
    return "".join(pieces)


_FIRM_LEVELS_OF_A_CONDITION: Final[frozenset[Level]] = frozenset(
    {Level.PREFERRED, Level.ACCEPTABLE}
)


def _conditional_lead_key(position: Position, level: Level) -> str:
    """The lead of a firm conditional yes.

    The acceptable lead says "accepts a no here, so this one is acceptable". That holds
    only when the no level of the rule is acceptable and the label is acceptable.
    Any other firm conditional yes gets the preferred lead.
    """

    rule = position.rule
    no_is_acceptable = isinstance(rule, YesNoRule) and rule.no_level is Level.ACCEPTABLE
    is_acceptable = no_is_acceptable and level is Level.ACCEPTABLE
    name = "acceptable" if is_acceptable else "preferred"
    return f"lead.conditional_yes_{name}.any"


def _lead_key(
    part: PanelPart,
    label: ToolLabel,
    position: Position,
    match: MatchResult,
    templates: Templates,
    *,
    has_quote_word: bool,
    deciding_conditional: bool,
    deciding_missing: bool,
    conditional_unsure: bool,
) -> str | None:
    first = _first_reason(label, conditional_unsure=conditional_unsure)
    if isinstance(match, NothingFound) or counts_as_missing(position, match):
        if first is ReasonCode.UNLOADED_DOCUMENT:
            return f"{part.value}.missing_unloaded.any"
        if part is PanelPart.LEAD:
            if isinstance(match, MatchUnconfirmed):
                # S10B-M1-T6: the clause to read does not answer the point.
                return "lead.missing_near.any"
            return f"lead.missing_{label.level.value}.any"
        if label.level is not Level.UNSURE:
            return f"source_line.{label.level.value}.any"
        if first is not None:
            return f"source_line.{first.value}.any"
        return None
    if label.level is Level.UNSURE:
        if first is None:
            raise KeyError(f"{part.value}.<reason>.any")
        if first is ReasonCode.VAGUE_WORDING and not has_quote_word:
            return f"{part.value}.vague_no_quote.any"
        return f"{part.value}.{first.value}.any"
    is_lead = part is PanelPart.LEAD
    is_firm_level = label.level in _FIRM_LEVELS_OF_A_CONDITION
    if is_lead and deciding_conditional and is_firm_level:
        # S10B-M1-T5: a firm conditional yes names its condition in the lead.
        key = _conditional_lead_key(position, label.level)
        if key in templates:
            return key
    if part is PanelPart.LEAD and deciding_missing:
        # S10B-M1-T6: a yes/no answer of "missing" on a found clause. The unsure
        # branch above has returned already, so the level is not unsure here.
        return "lead.missing_near.any"
    for key in (
        f"{part.value}.{label.level.value}.{position.type.value}",
        f"{part.value}.{label.level.value}.any",
    ):
        if key in templates:
            return key
    raise KeyError(f"{part.value}.{label.level.value}.{position.type.value}")


def _other_level_key(
    label: ToolLabel, position: Position, templates: Templates, *, has_quote_word: bool
) -> str | None:
    if position.type is not PositionType.NUMBER or label.level is not Level.UNSURE:
        return None
    first = _first_reason(label, conditional_unsure=False)
    if first is None:
        return None
    name = (
        "vague_no_quote"
        if first is ReasonCode.VAGUE_WORDING and not has_quote_word
        else first.value
    )
    key = f"other_level.{name}.number"
    return key if key in templates else None


def _what_to_check_key(
    label: ToolLabel,
    position: Position,
    match: MatchResult,
    templates: Templates,
    *,
    conditional_unsure: bool,
) -> str:
    first = _first_reason(label, conditional_unsure=conditional_unsure)
    if isinstance(match, MatchUnconfirmed) and counts_as_missing(position, match):
        return "what_to_check.match_unconfirmed.any"
    if isinstance(match, NothingFound):
        if first is ReasonCode.UNLOADED_DOCUMENT:
            return "what_to_check.unloaded_document.any"
        return "what_to_check.missing.any"
    if label.level is Level.UNSURE:
        if first is not None and f"what_to_check.{first.value}.any" in templates:
            return f"what_to_check.{first.value}.any"
        return "what_to_check.unsure.any"
    return f"what_to_check.any.{position.type.value}"


def _missing_text_key(match: MatchResult) -> str | None:
    if not isinstance(match, NothingFound):
        return None
    if "word_list" in match.searches:
        return "missing_text.searched.any"
    return "missing_text.no_word_list.any"


def _note_keys(label: ToolLabel, position: Position, templates: Templates) -> tuple[str, ...]:
    keys: list[str] = []
    seen: set[ReasonCode] = set()
    for index, reason in enumerate(label.reasons):
        if reason in seen:
            continue
        seen.add(reason)
        if index == 0 and label.level is Level.UNSURE:
            continue
        is_firm_number_unloaded = (
            reason is ReasonCode.UNLOADED_DOCUMENT
            and label.level is not Level.UNSURE
            and position.type is PositionType.NUMBER
        )
        if is_firm_number_unloaded:
            # S10B-M1-T7: a firm number that an unloaded document could change.
            keys.append("note.number_unloaded.number")
            continue
        key = (
            "note.range_unsure.any"
            if reason is ReasonCode.RANGE and label.level is Level.UNSURE
            else f"note.{reason.value}.any"
        )
        if key in templates:
            keys.append(key)
    return tuple(keys)


def _join(items: Sequence[str]) -> str:
    """ "a", "a and b", "a, b, and c"."""

    if len(items) <= 2:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _unjudged_phrase(
    clause_ids: Sequence[ClauseId],
    clause_numbers: Mapping[ClauseId, str | None],
    clause_headings: Mapping[ClauseId, str | None],
) -> str:
    """The words for the clauses that set no level (S10B-M2-T3).

    Two or more numbered clauses read "Clauses 9.3 and 12.3", with one word
    "Clauses". When any of them has no number, every clause uses the phrase of
    the law line.
    """

    numbers = [clause_numbers.get(clause_id) for clause_id in clause_ids]
    if len(clause_ids) > 1 and all(numbers):
        return "Clauses " + _join([str(number) for number in numbers])
    return _join(
        [
            _clause_phrase(clause_id, clause_numbers, clause_headings, _NO_NUMBER_CLAUSE)
            for clause_id in clause_ids
        ]
    )


def _is_heading_only(text: str, number: str | None, heading: str | None) -> bool:
    """Whether the clause holds its number and its heading and nothing to read."""

    words = text.strip()
    if not heading or not words.endswith(heading):
        return False
    before_heading = words[: -len(heading)].replace(number or "", "", 1)
    return not before_heading.strip(" .():\t\u00a0")


def _words_notes(
    *,
    position: Position,
    match: MatchResult,
    judged: Sequence[ClauseId],
    clause_texts: Mapping[ClauseId, str],
    clause_numbers: Mapping[ClauseId, str | None],
    clause_headings: Mapping[ClauseId, str | None],
    templates: Templates,
) -> tuple[str, ...]:
    """The code notes of a found words position (S10B-M2-T3).

    One note names the clauses of the match that set no level, when at least
    one clause set a level. A clause that is only a heading is left out: it
    holds nothing to read. One note for each judged clause holds an exception
    word. A note changes no label.
    """

    if position.type is not PositionType.WORDS or not isinstance(match, MatchFound):
        return ()
    texts: list[str] = []
    unjudged = tuple(
        clause_id
        for clause_id in match.clause_ids
        if clause_id not in judged
        and not _is_heading_only(
            clause_texts.get(clause_id, ""),
            clause_numbers.get(clause_id),
            clause_headings.get(clause_id),
        )
    )
    if judged and unjudged:
        key = (
            "note.clause_not_judged.words"
            if len(unjudged) == 1
            else "note.clauses_not_judged.words"
        )
        if key not in templates:
            raise KeyError(key)
        slots = {"clauses": _unjudged_phrase(unjudged, clause_numbers, clause_headings)}
        texts.append(_fill(templates[key], slots, (), clause_numbers, clause_headings))
    for clause_id in judged:
        if holds_exception_word(clause_texts.get(clause_id, "")):
            key = "note.clause_has_exception.words"
            if key not in templates:
                raise KeyError(key)
            texts.append(_fill(templates[key], {}, (clause_id,), clause_numbers, clause_headings))
    return tuple(texts)


def law_line(
    laws: Sequence[GoverningLaw],
    unconfirmed: Sequence[ClauseId],
    templates: Templates,
    clause_numbers: Mapping[ClauseId, str | None],
    clause_headings: Mapping[ClauseId, str | None],
) -> PanelText:
    """The law line of the panel, written by code.

    Input:   the confirmed governing laws, one for each clause; the governing-law
             clauses whose place was not confirmed; the panel templates; the
             printed number and the heading of each clause.
    Output:  PanelText with part LAW and written_by CODE. The rule is that the
             line says one law governs only when every law clause is confirmed:
             no law clause gives `law.none.any`; confirmed clauses that name one
             place (spelling compared without case) give `law.found.any`, two
             places `law.two.any`, three or more `law.several.any`. When some
             clause is not confirmed, a confirmed clause gets `law.mixed_named.any`
             and each unconfirmed one is told apart: `law.unconfirmed.any` or
             `law.unconfirmed_many.any` when none is confirmed, else
             `law.mixed_one.any` or `law.mixed_many.any` and then
             `law.mixed_end_two.any` or `law.mixed_end_many.any`. The first
             clause that gives a place names it. A clause with no number and no
             short heading is "a clause with no number". It never changes a label.
    Raises:  KeyError for a missing template key.
    Effects: none (T1, S9-M3-T6).
    """

    def phrase(clause_id: ClauseId) -> str:
        return _clause_phrase(clause_id, clause_numbers, clause_headings, _NO_NUMBER_CLAUSE)

    def fill(key: str, slots: Mapping[str, str] = {}, clause_ids: tuple[ClauseId, ...] = ()) -> str:
        if key not in templates:
            raise KeyError(key)
        return _fill(
            templates[key], slots, clause_ids, clause_numbers, clause_headings, _NO_NUMBER_CLAUSE
        )

    first_of_place: dict[str, GoverningLaw] = {}
    for law in laws:
        first_of_place.setdefault(law.place.casefold(), law)
    named = tuple(first_of_place.values())
    sentences: list[str] = []
    if not laws and not unconfirmed:
        sentences.append(fill("law.none.any"))
    elif not unconfirmed and len(named) == 1:
        sentences.append(fill("law.found.any", {"place": named[0].place}))
    elif not unconfirmed and len(named) == 2:
        sentences.append(
            fill(
                "law.two.any",
                {"place": named[0].place, "subject": named[1].place},
                (named[0].clause_id, named[1].clause_id),
            )
        )
    elif not unconfirmed:
        places = _join([f"{law.place} in {phrase(law.clause_id)}" for law in named])
        sentences.append(fill("law.several.any", {"places": places}))
    elif not laws:
        if len(unconfirmed) == 1:
            sentences.append(fill("law.unconfirmed.any", {}, (unconfirmed[0],)))
        else:
            sentences.append(
                fill(
                    "law.unconfirmed_many.any", {"clauses": _join([phrase(c) for c in unconfirmed])}
                )
            )
    else:
        for law in laws:
            sentences.append(fill("law.mixed_named.any", {"place": law.place}, (law.clause_id,)))
        if len(unconfirmed) == 1:
            sentences.append(fill("law.mixed_one.any", {}, (unconfirmed[0],)))
        else:
            sentences.append(
                fill("law.mixed_many.any", {"clauses": _join([phrase(c) for c in unconfirmed])})
            )
        both = len(laws) + len(unconfirmed) == 2
        sentences.append(fill("law.mixed_end_two.any" if both else "law.mixed_end_many.any"))
    return PanelText(part=PanelPart.LAW, text=" ".join(sentences), written_by=WrittenBy.CODE)


def build_panel(
    *,
    position: Position,
    label: ToolLabel,
    values: Sequence[CheckedValue],
    match: MatchResult,
    templates: Templates,
    snapshot_is_starter: bool,
    clause_numbers: Mapping[ClauseId, str | None],
    clause_headings: Mapping[ClauseId, str | None],
    ai_parts: Mapping[PanelPart, str] | None = None,
    first_clause: ClauseId | None = None,
    clause_texts: Mapping[ClauseId, str] = {},
    judged_clauses: Sequence[ClauseId] = (),
) -> PositionPanel:
    """Every sentence of one position's panel, with its author.

    Input:   the position; its label; its checked values; its match result; the
             panel templates; whether the playbook is the starter; the printed
             number of each clause, or None; the heading of each clause, or None;
             and the parts the AI wrote.
    Output:  PositionPanel: the code-written parts, in reading order, and the
             AI-written parts when there are any. A clause with no number is
             named by its heading, else "this clause"; a phrase starts with a
             capital when it begins a sentence: at the start of the text, or
             directly after ". ".
    `first_clause` is the deciding clause of a words position, which has no
             values; the panel names it first. `clause_texts` holds the words of
             each clause of the original document, and `judged_clauses` the
             clauses that set a level; a found words position gets its notes
             from them (S10B-M2-T3).
    Raises:  KeyError for a template key or a slot with no value. No entry is
             dropped without a trace: a label that code can produce always
             finds the slots of its entries.
    Effects: none (T1).
    """

    clause_ids = clauses_deciding_first(
        _clause_ids(match), values[0].clause_id if values else first_clause
    )
    slots: dict[str, str] = {
        "topic": position.topic,
        "playbook": "the example playbook" if snapshot_is_starter else "your playbook",
        "limit_name": "the example limit" if snapshot_is_starter else "your limit",
        "count": str(len(clause_ids)),
    }
    if position.type is PositionType.NUMBER and isinstance(position.rule, NumberRule):
        slots["limit"] = f"{_plain(position.rule.acceptable_limit)} {position.rule.unit.value}"
    if values:
        value = values[0]
        slots["unit"] = value.unit_as_written or ""
        if value.unlimited and value.number is None:
            slots["value"] = "unlimited"
        elif value.number is not None:
            slots["value"] = _plain(value.number)
        elif _is_computed_percent(value, position):
            assert isinstance(position.rule, NumberRule)
            limits = (position.rule.preferred_limit, position.rule.acceptable_limit)
            slots["value"] = _percent_text(value, limits)
            slots["unit"] = Unit.PERCENT.value
        if value.raw_value is not None and value.raw_value.strip():
            slots["quote_word"] = value.raw_value
    has_quote_word = "quote_word" in slots

    parts: list[PanelText] = []

    def add(part: PanelPart, key: str | None) -> None:
        if key is None:
            return
        if key not in templates:
            raise KeyError(key)
        text = _fill(templates[key], slots, clause_ids, clause_numbers, clause_headings)
        parts.append(PanelText(part=part, text=text, written_by=WrittenBy.CODE))

    deciding_conditional = bool(values) and values[0].answer is Answer.CONDITIONAL_YES
    deciding_missing = (
        bool(values) and values[0].answer is Answer.MISSING and position.type is PositionType.YES_NO
    )
    conditional_unsure = isinstance(position.rule, YesNoRule) and any(
        unsure_by_condition(position.rule, value) for value in values
    )
    add(
        PanelPart.LEAD,
        _lead_key(
            PanelPart.LEAD,
            label,
            position,
            match,
            templates,
            has_quote_word=has_quote_word,
            deciding_conditional=deciding_conditional,
            deciding_missing=deciding_missing,
            conditional_unsure=conditional_unsure,
        ),
    )
    add(
        PanelPart.SOURCE_LINE,
        _lead_key(
            PanelPart.SOURCE_LINE,
            label,
            position,
            match,
            templates,
            has_quote_word=has_quote_word,
            deciding_conditional=deciding_conditional,
            deciding_missing=deciding_missing,
            conditional_unsure=conditional_unsure,
        ),
    )
    add(
        PanelPart.OTHER_LEVEL,
        _other_level_key(label, position, templates, has_quote_word=has_quote_word),
    )
    add(
        PanelPart.WHAT_TO_CHECK,
        _what_to_check_key(
            label, position, match, templates, conditional_unsure=conditional_unsure
        ),
    )
    add(PanelPart.MISSING_TEXT, _missing_text_key(match))
    if position.type is PositionType.WORDS and label.written_by is WrittenBy.AI:
        add(PanelPart.PENCILLED_LINE, "pencilled_line.judged.words")
    for key in _note_keys(label, position, templates):
        add(PanelPart.NOTE, key)
    for note in _words_notes(
        position=position,
        match=match,
        judged=judged_clauses,
        clause_texts=clause_texts,
        clause_numbers=clause_numbers,
        clause_headings=clause_headings,
        templates=templates,
    ):
        parts.append(PanelText(part=PanelPart.NOTE, text=note, written_by=WrittenBy.CODE))

    has_ai_parts = bool(ai_parts)
    if (
        position.type is PositionType.WORDS
        and not has_ai_parts
        and not counts_as_missing(position, match)
    ):
        for key in (
            f"reason.{label.level.value}.words",
            f"question.{label.level.value}.words",
        ):
            if key in templates:
                add(PanelPart.REASON if key.startswith("reason.") else PanelPart.QUESTION, key)
    vague_needs_question = (
        ReasonCode.VAGUE_WORDING in label.reasons
        and (not ai_parts or PanelPart.QUESTION not in ai_parts)
        and "question.vague_wording.any" in templates
    )
    if vague_needs_question:
        add(
            PanelPart.QUESTION,
            "question.vague_wording.any" if has_quote_word else "question.vague_no_quote.any",
        )
    if ReasonCode.CONDITIONAL_YES in label.reasons:
        add(PanelPart.QUESTION, "question.conditional_yes.any")

    if ai_parts:
        for part in _AI_PARTS:
            text = ai_parts.get(part)
            if text is not None:
                parts.append(PanelText(part=part, text=text, written_by=WrittenBy.AI))

    return PositionPanel(position_id=position.id, parts=tuple(parts))
