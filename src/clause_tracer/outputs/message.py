"""The message to the other side, built by code (ADR 0011, Spec 4.7).

Input:   the ask items of a review, the ticked item keys, the tone and the
         contract name; the names come later, in fill_names.
Output:  a Message with the [TO] and [FROM] markers. Code writes every word.
Effects: load_message_templates reads one file (Constitution T2); the rest is pure.
"""

import re
import string
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Final

from clause_tracer.core import Level, PositionId, PositionType, Tone, WrittenBy

type MessageTemplates = Mapping[str, str]

SLOT_NAMES: Final[frozenset[str]] = frozenset(
    {"topic", "clause", "preferred", "document", "contract", "suggestion"}
)
REQUIRED_ENTRIES: Final[frozenset[str]] = frozenset(
    {
        "greeting.friendly",
        "greeting.formal",
        "signoff.friendly",
        "signoff.formal",
        "intro",
        "intro.points",
        "intro.no_name",
        "line.label.unsure.any",
        "line.missing.number",
        "line.missing.yes_no",
        "line.missing.words",
        "line.unloaded_document",
    }
)
NO_CLAUSE_SUFFIX: Final[str] = ".no_clause"
MARKER_PATTERN: Final[re.Pattern[str]] = re.compile(r"\[TO\]|\[FROM\]")


class AskKind(StrEnum):
    """What an ask item asks about."""

    LABEL = "label"
    MISSING = "missing"
    UNLOADED_DOCUMENT = "unloaded_document"
    SUGGESTION = "suggestion"
    NEW_CLAUSE = "new_clause"


@dataclass(frozen=True, slots=True, kw_only=True)
class AskItem:
    """One line of the checklist: a label, a missing position or an outside document."""

    position_id: PositionId
    topic: str
    clause_number: str | None = None
    level: Level
    position_type: PositionType
    preferred_text: str | None = None
    document: str | None = None
    suggestion: str | None = None
    clause_id: str | None = None
    kind: AskKind


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageInput:
    """Everything the message needs. The names are not used here (see fill_names)."""

    items: tuple[AskItem, ...]
    ticked: frozenset[str]
    tone: Tone
    to_name: str | None = None
    from_name: str | None = None
    contract_name: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Message:
    """The message text, its lines (the ticked items only) and who wrote it."""

    text: str
    lines: tuple[str, ...]
    written_by: WrittenBy


def _is_listed(item: AskItem) -> bool:
    """Preferred labels are never listed (Spec 4.7); a suggestion or a new clause always is."""

    is_always_listed = item.kind in (AskKind.SUGGESTION, AskKind.NEW_CLAUSE)
    return is_always_listed or item.level is not Level.PREFERRED


def _is_ticked_by_default(item: AskItem) -> bool:
    """Walk-away and unsure labels and unloaded documents are ticked (Spec 4.7)."""

    if item.kind in (AskKind.UNLOADED_DOCUMENT, AskKind.SUGGESTION, AskKind.NEW_CLAUSE):
        return True
    return item.level in (Level.WALK_AWAY, Level.UNSURE)


def item_key(item: AskItem) -> str:
    """Return the key of an item in the ticked set.

    A label or a missing position is keyed by its position id. A document
    is keyed by its position id and its name, because one position can have
    a label item and several document items. A suggestion is keyed by its
    clause id, because one clause has one suggestion (Spec 4.6).
    """

    if item.kind is AskKind.SUGGESTION:
        return f"{item.clause_id}::suggestion"
    if item.kind is AskKind.NEW_CLAUSE:
        return f"{item.position_id}::new_clause"
    if item.kind is AskKind.UNLOADED_DOCUMENT:
        return f"{item.position_id}::{item.document}"
    return str(item.position_id)


def listed_items(items: Sequence[AskItem], ticked: frozenset[str]) -> tuple[AskItem, ...]:
    """The items that become a line of the message: ticked, and listed (Spec 4.7)."""

    return tuple(item for item in items if item_key(item) in ticked and _is_listed(item))


def default_ticked(items: Sequence[AskItem]) -> frozenset[str]:
    """Return the item keys that the checklist ticks by default."""

    return frozenset(item_key(item) for item in items if _is_ticked_by_default(item))


def _slot_names(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def load_message_templates(path: Path) -> MessageTemplates:
    """Read the message templates, or raise ValueError for a broken file.

    Input:   the path of a TOML file with one [entry."<key>"] table for each line.
    Output:  a frozen mapping from key to the entry's text.
    Raises:  ValueError for an entry with no text, a slot outside the closed list,
             or a required entry that is missing.
    Effects: reads the file (T2).
    """

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    entries = data.get("entry")
    if not isinstance(entries, dict):
        raise ValueError(f"no entry table in {path.name}")
    loaded: dict[str, str] = {}
    for key, entry in entries.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str):
            raise ValueError(f"entry {key} has no text")
        text: str = entry["text"]
        unknown = _slot_names(text) - SLOT_NAMES
        if unknown:
            raise ValueError(f"entry {key} uses an unknown slot: {min(unknown)}")
        loaded[key] = text
    missing = REQUIRED_ENTRIES - set(loaded)
    if missing:
        raise ValueError(f"missing entry: {min(missing)}")
    return MappingProxyType(loaded)


def _typed_or_any_key(
    templates: MessageTemplates, prefix: str, level: Level, kind: PositionType
) -> str:
    """The key with the position type, else the key with `any` (the owner file's rule)."""

    typed = f"{prefix}.{level.value}.{kind.value}"
    if typed in templates:
        return typed
    any_key = f"{prefix}.{level.value}.any"
    if any_key in templates:
        return any_key
    raise ValueError(f"no line for {typed}")


def _base_key(item: AskItem, templates: MessageTemplates) -> str:
    """The key of the line before the `.no_clause` twin is chosen."""

    if item.kind is AskKind.UNLOADED_DOCUMENT:
        return "line.unloaded_document"
    if item.kind is AskKind.SUGGESTION:
        if "line.suggestion" not in templates:
            raise ValueError("no line for line.suggestion")
        return "line.suggestion"
    if item.kind is AskKind.NEW_CLAUSE:
        if "line.new_clause" not in templates:
            raise ValueError("no line for line.new_clause")
        return "line.new_clause"
    if item.kind is AskKind.MISSING and item.preferred_text is not None:
        key = f"line.missing.{item.position_type.value}"
        if key not in templates:
            raise ValueError(f"no line for {key}")
        return key
    # A yes/no item with no preferred answer, and any missing item with none, asks the unsure line.
    has_no_preferred = item.preferred_text is None
    unsure_by_missing = item.kind is AskKind.MISSING and has_no_preferred
    unsure_by_yes_no = item.position_type is PositionType.YES_NO and has_no_preferred
    if item.level is Level.UNSURE or unsure_by_missing or unsure_by_yes_no:
        return _typed_or_any_key(templates, "line.label", Level.UNSURE, item.position_type)
    if has_no_preferred:
        raise ValueError(f"preferred_text is missing for position {item.position_id}")
    return _typed_or_any_key(templates, "line.label", item.level, item.position_type)


def line_entry_key(item: AskItem, templates: MessageTemplates) -> str:
    """Return the key of the line for one item, with the `.no_clause` twin when no clause number."""

    base = _base_key(item, templates)
    twin = f"{base}{NO_CLAUSE_SUFFIX}"
    if item.clause_number is None and twin in templates:
        return twin
    return base


def _line(item: AskItem, templates: MessageTemplates) -> str:
    key = line_entry_key(item, templates)
    text = templates[key]
    if "{clause}" in text and item.clause_number is None:
        raise ValueError(f"line {key} needs a clause number for position {item.position_id}")
    if "{suggestion}" in text and item.suggestion is None:
        raise ValueError(f"line {key} needs a suggestion for clause {item.clause_id}")
    clause = f"clause {item.clause_number}" if item.clause_number is not None else ""
    return text.format(
        topic=item.topic,
        clause=clause,
        preferred=item.preferred_text or "",
        document=item.document or "",
        suggestion=item.suggestion or "",
    )


def _intro(contract_name: str | None, templates: MessageTemplates) -> str:
    if contract_name is None:
        return templates["intro.no_name"]
    return templates["intro"].format(contract=contract_name)


def build_message(data: MessageInput, templates: MessageTemplates) -> Message:
    """Build the message: greeting, intro, the ticked lines, sign-off.

    Raises: ValueError when a ticked key is not an item, or a line has no entry.
    """

    item_keys = {item_key(item) for item in data.items}
    unknown_ticks = data.ticked - item_keys
    if unknown_ticks:
        raise ValueError(f"ticked id is not an item: {min(unknown_ticks)}")
    listed = listed_items(data.items, data.ticked)
    tone = data.tone.value
    greeting = templates[f"greeting.{tone}"]
    signoff = templates[f"signoff.{tone}"]
    intro = _intro(data.contract_name, templates)
    lines = tuple(_line(item, templates) for item in listed)
    if lines:
        intro = f"{intro} {templates['intro.points']}"
    blocks = [greeting, intro]
    if lines:
        blocks.append("\n".join(lines))
    blocks.append(signoff)
    return Message(text="\n\n".join(blocks), lines=lines, written_by=WrittenBy.CODE)


def _display_name(name: str, tone: Tone, *, in_greeting: bool) -> str:
    stripped = name.strip()
    if not stripped:
        raise ValueError("a name is empty")
    # "Sarah Jones, Brightline Studio Ltd": the person comes before the comma.
    person = stripped.partition(",")[0].strip() or stripped
    if tone is Tone.FRIENDLY:
        return person.split()[0]
    return person if in_greeting else stripped


def fill_names(message: Message, to_name: str, from_name: str, tone: Tone) -> Message:
    """Replace [TO] and [FROM] in one pass: a friendly message gets the first word of each name.

    The greeting leaves out what stands after a comma, such as a company.

    Only the greeting (the first block) and the sign-off (the last block) are
    filled. A marker in a topic, a clause or a contract name stays as it is, and
    `lines` is returned unchanged (S9-M3-T8).
    """

    values = {
        "[TO]": _display_name(to_name, tone, in_greeting=True),
        "[FROM]": _display_name(from_name, tone, in_greeting=False),
    }

    def replace(text: str) -> str:
        return MARKER_PATTERN.sub(lambda match: values[match.group(0)], text)

    blocks = message.text.split("\n\n")
    blocks[0] = replace(blocks[0])
    blocks[-1] = replace(blocks[-1])
    return Message(text="\n\n".join(blocks), lines=message.lines, written_by=message.written_by)
