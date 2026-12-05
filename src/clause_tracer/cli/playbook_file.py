"""The `.ctplaybook` reader (S6-M5-T1; Q-A2, N14).

A playbook file is untrusted text. Pydantic lives in `cli`, never in
`core` (O-44), and every refusal names a reason and never holds the
file's text (I9).
"""

import unicodedata
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from clause_tracer.cli.strict_json import StrictJsonError, load_strict_json
from clause_tracer.core import (
    Direction,
    Level,
    NumberRule,
    Playbook,
    PlaybookFormatError,
    PlaybookId,
    Position,
    PositionId,
    PositionType,
    Unit,
    WordsRule,
    YesNoRule,
    check_playbook,
)

FORMAT_NAME = "clause-tracer-playbook"
FORMAT_VERSION = 1
MAX_PLAYBOOK_BYTES = 262_144
MAX_POSITIONS = 200
MAX_NAME_CHARS = 200
MAX_TOPIC_CHARS = 300
MAX_LEVEL_CHARS = 1000
LIMIT_PATTERN = r"^(0|[1-9][0-9]{0,5})(\.[0-9]{1,2})?$"
POSITION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,40}$"

HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})

PositionIdText = Annotated[str, StringConstraints(pattern=POSITION_ID_PATTERN)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=MAX_NAME_CHARS)]
Topic = Annotated[str, StringConstraints(min_length=1, max_length=MAX_TOPIC_CHARS)]
Note = Annotated[str, StringConstraints(min_length=1, max_length=MAX_LEVEL_CHARS)]
Limit = Annotated[str, StringConstraints(pattern=LIMIT_PATTERN)]


class _NumberPosition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    type: Literal["number"]
    id: PositionIdText
    topic: Topic
    unit: Unit
    direction: Direction
    preferred_limit: Limit
    acceptable_limit: Limit
    missing_level: Level
    why_note: Note | None = None


class _YesNoPosition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    type: Literal["yes_no"]
    id: PositionIdText
    topic: Topic
    question: Topic
    yes_level: Level
    no_level: Level
    missing_level: Level
    why_note: Note | None = None


class _WordsPosition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    type: Literal["words"]
    id: PositionIdText
    topic: Topic
    preferred: Note
    acceptable: Note
    walk_away: Note
    missing_level: Level
    why_note: Note | None = None


_AnyPosition = Annotated[
    _NumberPosition | _YesNoPosition | _WordsPosition, Field(discriminator="type")
]


class _PlaybookFile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    format: str
    version: int
    name: Name
    side: Name
    positions: Annotated[tuple[_AnyPosition, ...], Field(min_length=1, max_length=MAX_POSITIONS)]


def read_playbook_file(
    data: bytes,
    *,
    playbook_id: PlaybookId,
    starter: bool = False,
    allow_why_notes: bool = False,
) -> Playbook:
    """Read one playbook file, or raise PlaybookFormatError with a reason."""

    if len(data) > MAX_PLAYBOOK_BYTES:
        raise _refusal("too_large")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    plain = _read_plain(data)
    _check_format_and_version(plain)
    file = _read_file(data)
    if _has_hidden_characters(file):
        raise _refusal("hidden_characters")
    if not allow_why_notes and any(position.why_note is not None for position in file.positions):
        raise _refusal("why_notes")
    playbook = _to_playbook(file, playbook_id=playbook_id, starter=starter)
    if check_playbook(playbook):
        raise _refusal("playbook_problem")
    return playbook


def _refusal(reason: str) -> PlaybookFormatError:
    return PlaybookFormatError({"reason": reason})


def _read_plain(data: bytes) -> object:
    try:
        return load_strict_json(data)
    except StrictJsonError as error:
        reason = "duplicate_key" if error.reason == "duplicate_key" else "not_json"
        raise _refusal(reason) from None


def _check_format_and_version(plain: object) -> None:
    if not isinstance(plain, dict):
        raise _refusal("wrong_format")
    format_name = plain.get("format")
    the_format_is_text = isinstance(format_name, str)
    if not the_format_is_text or format_name != FORMAT_NAME:
        raise _refusal("wrong_format")
    version = plain.get("version")
    if type(version) is not int:
        raise _refusal("bad_content")
    if version > FORMAT_VERSION:
        raise _refusal("newer_version")
    if version != FORMAT_VERSION:
        raise _refusal("bad_content")


def _read_file(data: bytes) -> _PlaybookFile:
    try:
        return _PlaybookFile.model_validate_json(data)
    except ValidationError:
        raise _refusal("bad_content") from None


def _has_hidden_characters(file: _PlaybookFile) -> bool:
    texts: list[str] = [file.name, file.side]
    for position in file.positions:
        texts.extend((position.id, position.topic))
        if isinstance(position, _NumberPosition):
            pass
        elif isinstance(position, _YesNoPosition):
            texts.append(position.question)
        else:
            texts.extend((position.preferred, position.acceptable, position.walk_away))
        if position.why_note is not None:
            texts.append(position.why_note)
    return any(_holds_hidden_character(text) for text in texts)


def _holds_hidden_character(text: str) -> bool:
    return any(unicodedata.category(character) in HIDDEN_CATEGORIES for character in text)


def _to_playbook(file: _PlaybookFile, *, playbook_id: PlaybookId, starter: bool) -> Playbook:
    return Playbook(
        id=playbook_id,
        schema_version=1,
        name=file.name,
        side=file.side,
        customer_id=None,
        positions=tuple(_to_position(position) for position in file.positions),
        starter=starter,
    )


def _to_position(position: _NumberPosition | _YesNoPosition | _WordsPosition) -> Position:
    if isinstance(position, _NumberPosition):
        rule: NumberRule | YesNoRule | WordsRule = NumberRule(
            unit=position.unit,
            direction=position.direction,
            preferred_limit=Decimal(position.preferred_limit),
            acceptable_limit=Decimal(position.acceptable_limit),
        )
    elif isinstance(position, _YesNoPosition):
        rule = YesNoRule(
            question=position.question,
            yes_level=position.yes_level,
            no_level=position.no_level,
        )
    else:
        rule = WordsRule(
            preferred=position.preferred,
            acceptable=position.acceptable,
            walk_away=position.walk_away,
        )
    return Position(
        id=PositionId(position.id),
        topic=position.topic,
        type=PositionType(position.type),
        rule=rule,
        missing_level=position.missing_level,
        why_note=position.why_note,
    )
