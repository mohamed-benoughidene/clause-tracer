"""The `.ctplaybook` reader (S6-M5-T1)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from clause_tracer.cli.playbook_file import (
    FORMAT_NAME,
    MAX_PLAYBOOK_BYTES,
    read_playbook_file,
)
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
    check_playbook,
)

SAMPLE_FILE = Path(__file__).parents[1] / "samples" / "one-position.ctplaybook"
SAMPLE_BYTES = SAMPLE_FILE.read_bytes()


def _object() -> dict[str, object]:
    data: dict[str, object] = json.loads(SAMPLE_BYTES)
    return data


def _file(**changes: object) -> bytes:
    data = _object()
    data.update(changes)
    return json.dumps(data).encode()


def _position(**changes: object) -> bytes:
    data = _object()
    positions = data["positions"]
    assert isinstance(positions, list)
    position = positions[0]
    assert isinstance(position, dict)
    position.update(changes)
    return json.dumps(data).encode()


def _number_position(**changes: object) -> dict[str, object]:
    data = _object()
    positions = data["positions"]
    assert isinstance(positions, list)
    position = positions[0]
    assert isinstance(position, dict)
    position.update(changes)
    return position


def _words_position(**changes: object) -> dict[str, object]:
    position: dict[str, object] = {
        "type": "words",
        "id": "w1",
        "topic": "Liability",
        "preferred": "At most the fees paid",
        "acceptable": "Above the fees, up to 2x fees",
        "walk_away": "Uncapped",
        "missing_level": "walk_away",
    }
    position.update(changes)
    return position


def _refused(data: bytes, reason: str) -> PlaybookFormatError:
    with pytest.raises(PlaybookFormatError) as caught:
        read_playbook_file(data, playbook_id=PlaybookId("pb-1"))
    assert caught.value.context == {"reason": reason}
    return caught.value


def test_sample_file_reads() -> None:
    playbook = read_playbook_file(SAMPLE_BYTES, playbook_id=PlaybookId("pb-1"))
    expected = Playbook(
        id=PlaybookId("pb-1"),
        schema_version=1,
        name="Sample",
        side="service provider",
        customer_id=None,
        positions=(
            Position(
                id=PositionId("1"),
                topic="Days until I'm paid, from invoice date",
                type=PositionType.NUMBER,
                rule=NumberRule(
                    unit=Unit.DAYS,
                    direction=Direction.LOWER_IS_BETTER,
                    preferred_limit=Decimal("15"),
                    acceptable_limit=Decimal("30"),
                ),
                missing_level=Level.UNSURE,
                why_note=None,
            ),
        ),
        starter=False,
    )
    assert playbook == expected
    assert check_playbook(playbook) == ()


def test_byte_order_mark_is_removed_once() -> None:
    assert read_playbook_file(b"\xef\xbb\xbf" + SAMPLE_BYTES, playbook_id=PlaybookId("pb-1"))
    _refused(b"\xef\xbb\xbf\xef\xbb\xbf" + SAMPLE_BYTES, "not_json")


def test_too_large() -> None:
    _refused(b" " * (MAX_PLAYBOOK_BYTES + 1), "too_large")


def test_duplicate_key() -> None:
    _refused(
        b'{"format": "' + FORMAT_NAME.encode() + b'", "name": "A", "name": "B"}',
        "duplicate_key",
    )


@pytest.mark.parametrize(
    "data",
    [b"{", b"\xff", b'{"format":NaN}', b"[" * 200_000],
)
def test_not_json(data: bytes) -> None:
    _refused(data, "not_json")


def test_wrong_format() -> None:
    _refused(_file(format="other"), "wrong_format")
    data = _object()
    del data["format"]
    _refused(json.dumps(data).encode(), "wrong_format")
    _refused(b"[]", "wrong_format")


def test_version_is_checked_by_hand() -> None:
    _refused(_file(version=True), "bad_content")
    _refused(_file(version=2), "newer_version")
    _refused(_file(version=0), "bad_content")
    _refused(_file(version=1.0), "bad_content")


@pytest.mark.parametrize(
    "limit",
    ["1e2", " 30 ", "30_0", "-1", "NaN", "Infinity", "1234567", "1.234", 30],
)
def test_limit_pattern(limit: object) -> None:
    _refused(_position(preferred_limit=limit), "bad_content")


@pytest.mark.parametrize("limit", ["0", "0.5", "123456.78"])
def test_limit_pattern_accepts(limit: str) -> None:
    playbook = read_playbook_file(
        _position(preferred_limit=limit, acceptable_limit="999999.99"),
        playbook_id=PlaybookId("pb-1"),
    )
    rule = playbook.positions[0].rule
    assert isinstance(rule, NumberRule)
    assert rule.preferred_limit == Decimal(limit)


def test_size_figures() -> None:
    _refused(_file(name="x" * 201), "bad_content")
    _refused(_position(topic="x" * 301), "bad_content")
    _refused(_file(positions=[_words_position(preferred="x" * 1001)]), "bad_content")
    _refused(
        _file(positions=[_number_position(id=str(number)) for number in range(201)]),
        "bad_content",
    )
    _refused(_file(positions=[]), "bad_content")


def test_size_figures_accept() -> None:
    read_playbook_file(_file(name="x" * 200), playbook_id=PlaybookId("pb-1"))
    read_playbook_file(_position(topic="x" * 300), playbook_id=PlaybookId("pb-1"))
    read_playbook_file(
        _file(positions=[_words_position(preferred="x" * 1000)]),
        playbook_id=PlaybookId("pb-1"),
    )
    read_playbook_file(
        _file(positions=[_number_position(id=str(number)) for number in range(200)]),
        playbook_id=PlaybookId("pb-1"),
    )


def test_extra_key() -> None:
    _refused(_file(extra=1), "bad_content")
    _refused(_position(extra=1), "bad_content")


@pytest.mark.parametrize(
    "hidden",
    ["\u202e", "\u200b", "\U000e0041", "\x07", "\u2028"],
)
def test_hidden_characters(hidden: str) -> None:
    _refused(_position(topic="Days" + hidden), "hidden_characters")


def test_plain_letter_reads() -> None:
    read_playbook_file(_position(topic="Délai de paiement"), playbook_id=PlaybookId("pb-1"))


def test_why_notes_only_when_allowed() -> None:
    _refused(_position(why_note="A note"), "why_notes")
    playbook = read_playbook_file(
        _position(why_note="A note"),
        playbook_id=PlaybookId("pb-1"),
        allow_why_notes=True,
    )
    assert playbook.positions[0].why_note == "A note"
    read_playbook_file(_position(why_note=None), playbook_id=PlaybookId("pb-1"))


def test_playbook_problem() -> None:
    position = _number_position()
    _refused(_file(positions=[position, position]), "playbook_problem")
    _refused(_position(preferred_limit="40", acceptable_limit="30"), "playbook_problem")


def test_error_holds_no_file_text() -> None:
    error = _refused(_position(topic="Kestrel7Canary\u202e"), "hidden_characters")
    assert "Kestrel7Canary" not in error.context
    assert "Kestrel7Canary" not in str(error)
