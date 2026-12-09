"""Tests for the message to the other side (S8-M7-T2, Spec 4.7).

The owner table tables/message_cases.toml is the judge: every case is built
and compared with its exact expected text.
"""

import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.core import Level, PositionId, PositionType, WrittenBy
from clause_tracer.outputs.message import (
    AskItem,
    AskKind,
    MessageInput,
    MessageTemplates,
    Tone,
    build_message,
    default_ticked,
    fill_names,
    line_entry_key,
    load_message_templates,
)

HERE = Path(__file__).resolve().parent
CASES_PATH = HERE / "tables" / "message_cases.toml"
TEMPLATE_PATH = HERE.parent / "templates" / "message.toml"


def _cases() -> list[Mapping[str, Any]]:
    data = tomllib.loads(CASES_PATH.read_text(encoding="utf-8"))
    cases: list[Mapping[str, Any]] = data["case"]
    return cases


def _item(row: Mapping[str, Any]) -> AskItem:
    return AskItem(
        position_id=PositionId(row["position_id"]),
        topic=row["topic"],
        clause_number=row.get("clause_number"),
        level=Level(row["level"]),
        position_type=PositionType(row["position_type"]),
        preferred_text=row.get("preferred_text"),
        document=row.get("document"),
        kind=AskKind(row["kind"]),
    )


def _input(row: Mapping[str, Any]) -> MessageInput:
    return MessageInput(
        items=tuple(_item(item) for item in row.get("items", [])),
        ticked=frozenset(PositionId(value) for value in row["ticked"]),
        tone=Tone(row["tone"]),
        to_name=None,
        from_name=None,
        contract_name=row.get("contract_name"),
    )


def _templates() -> MessageTemplates:
    return load_message_templates(TEMPLATE_PATH)


CASE_ROWS = _cases()


@pytest.mark.parametrize("row", CASE_ROWS, ids=[row["id"] for row in CASE_ROWS])
def test_message_table(row: Mapping[str, Any]) -> None:
    message = build_message(_input(row), _templates())
    assert message.text == row["expected"]
    assert message.written_by is WrittenBy.CODE


def test_default_ticked_follows_spec_4_7() -> None:
    walk_away = AskItem(
        position_id=PositionId("1"),
        topic="a",
        clause_number="1.1",
        level=Level.WALK_AWAY,
        position_type=PositionType.NUMBER,
        preferred_text="15 days or less",
        kind=AskKind.LABEL,
    )
    unsure = AskItem(
        position_id=PositionId("2"),
        topic="b",
        level=Level.UNSURE,
        position_type=PositionType.WORDS,
        kind=AskKind.LABEL,
    )
    acceptable = AskItem(
        position_id=PositionId("3"),
        topic="c",
        level=Level.ACCEPTABLE,
        position_type=PositionType.YES_NO,
        preferred_text="yes",
        kind=AskKind.LABEL,
    )
    preferred = AskItem(
        position_id=PositionId("4"),
        topic="d",
        level=Level.PREFERRED,
        position_type=PositionType.NUMBER,
        preferred_text="30 days or less",
        kind=AskKind.LABEL,
    )
    unloaded = AskItem(
        position_id=PositionId("5"),
        topic="e",
        level=Level.ACCEPTABLE,
        position_type=PositionType.WORDS,
        document="Master Agreement",
        kind=AskKind.UNLOADED_DOCUMENT,
    )
    ticked = default_ticked([walk_away, unsure, acceptable, preferred, unloaded])
    assert ticked == frozenset({PositionId("1"), PositionId("2"), PositionId("5")})


def test_markers_are_filled_by_code_only() -> None:
    row = next(case for case in CASE_ROWS if case["id"] == "friendly-walk-away-with-clause")
    message = build_message(_input(row), _templates())
    filled = fill_names(message, "Jane Smith", "Omar Ali", Tone.FRIENDLY)
    assert filled.text == message.text.replace("[TO]", "Jane").replace("[FROM]", "Omar")
    assert "[TO]" not in filled.text
    assert "[FROM]" not in filled.text
    assert filled.written_by is WrittenBy.CODE


def test_formal_names_are_the_full_names() -> None:
    row = next(case for case in CASE_ROWS if case["id"] == "formal-missing")
    message = build_message(_input(row), _templates())
    filled = fill_names(message, "Jane Smith", "Omar Ali", Tone.FORMAL)
    assert filled.text.startswith("Dear Jane Smith,")
    assert filled.text.endswith("Kind regards,\nOmar Ali")


def test_a_name_with_a_marker_is_not_replaced_twice() -> None:
    row = next(case for case in CASE_ROWS if case["id"] == "friendly-no-ticked-item")
    message = build_message(_input(row), _templates())
    filled = fill_names(message, "[FROM] Ann", "Bo", Tone.FRIENDLY)
    assert filled.text.startswith("Hi [FROM],")
    assert filled.text.endswith("Thanks,\nBo")


def test_no_line_holds_a_placeholder_or_a_quote() -> None:
    for row in CASE_ROWS:
        message = build_message(_input(row), _templates())
        for line in message.lines:
            assert "⟦" not in line
            assert "[TO]" not in line
            assert "[FROM]" not in line


def test_unchecked_positions_are_never_marked_in_the_message() -> None:
    for row in CASE_ROWS:
        message_input = _input(row)
        listed = [
            item
            for item in message_input.items
            if item.position_id in message_input.ticked and item.level is not Level.PREFERRED
        ]
        message = build_message(message_input, _templates())
        assert len(message.lines) == len(listed)


def test_every_template_entry_is_used_by_some_case() -> None:
    templates = _templates()
    used: set[str] = set()
    for row in CASE_ROWS:
        message_input = _input(row)
        used.add(f"greeting.{message_input.tone.value}")
        used.add(f"signoff.{message_input.tone.value}")
        used.add("intro" if message_input.contract_name else "intro.no_name")
        listed = [
            item
            for item in message_input.items
            if item.position_id in message_input.ticked and item.level is not Level.PREFERRED
        ]
        if listed:
            used.add("intro.points")
        for item in listed:
            used.add(line_entry_key(item, templates))
    assert set(templates) <= used


def test_build_rejects_a_ticked_id_that_is_not_an_item() -> None:
    row = CASE_ROWS[0]
    message_input = _input(row)
    broken = MessageInput(
        items=message_input.items,
        ticked=frozenset({PositionId("99")}),
        tone=message_input.tone,
        to_name=None,
        from_name=None,
        contract_name=message_input.contract_name,
    )
    with pytest.raises(ValueError):
        build_message(broken, _templates())


def test_load_rejects_an_unknown_slot(tmp_path: Path) -> None:
    broken = TEMPLATE_PATH.read_text(encoding="utf-8").replace(
        'text = "Hi [TO],"', 'text = "Hi {first_name},"'
    )
    path = tmp_path / "message.toml"
    path.write_text(broken, encoding="utf-8")
    with pytest.raises(ValueError):
        load_message_templates(path)


def test_load_rejects_a_missing_entry(tmp_path: Path) -> None:
    broken = TEMPLATE_PATH.read_text(encoding="utf-8").replace(
        '[entry."intro.points"]', '[entry."intro.other"]'
    )
    path = tmp_path / "message.toml"
    path.write_text(broken, encoding="utf-8")
    with pytest.raises(ValueError):
        load_message_templates(path)
