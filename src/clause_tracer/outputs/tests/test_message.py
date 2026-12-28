"""Tests for the message to the other side (S8-M7-T2, Spec 4.7).

The owner table tables/message_cases.toml is the judge: every case is built
and compared with its exact expected text.
"""

import tomllib
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest

from clause_tracer.core import Level, PositionId, PositionType, Tone, WrittenBy
from clause_tracer.outputs.message import (
    AskItem,
    AskKind,
    Message,
    MessageInput,
    MessageTemplates,
    build_message,
    default_ticked,
    fill_names,
    item_key,
    line_entry_key,
    listed_items,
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
        suggestion=row.get("suggestion"),
        clause_id=row.get("clause_id"),
        kind=AskKind(row["kind"]),
    )


def _input(row: Mapping[str, Any]) -> MessageInput:
    return MessageInput(
        items=tuple(_item(item) for item in row.get("items", [])),
        ticked=frozenset(row["ticked"]),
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
    assert ticked == frozenset({"1", "2", "5::Master Agreement"})


def _ask_item(
    *,
    position_id: str,
    level: Level,
    kind: AskKind,
    document: str | None = None,
    preferred_text: str | None = None,
) -> AskItem:
    return AskItem(
        position_id=PositionId(position_id),
        topic="Some topic",
        clause_number="1.1",
        level=level,
        position_type=PositionType.NUMBER,
        preferred_text=preferred_text,
        document=document,
        kind=kind,
    )


def test_item_key_for_each_kind() -> None:
    label = _ask_item(position_id="7", level=Level.WALK_AWAY, kind=AskKind.LABEL)
    missing = _ask_item(position_id="7", level=Level.ACCEPTABLE, kind=AskKind.MISSING)
    document = _ask_item(
        position_id="7",
        level=Level.ACCEPTABLE,
        kind=AskKind.UNLOADED_DOCUMENT,
        document="Master Agreement",
    )
    assert item_key(label) == "7"
    assert item_key(missing) == "7"
    assert item_key(document) == "7::Master Agreement"


SUGGESTION_TEMPLATES: MessageTemplates = MappingProxyType(
    {
        **load_message_templates(TEMPLATE_PATH),
        "line.suggestion": "{topic} ({clause}): {suggestion}",
        "line.suggestion.no_clause": "{topic}: {suggestion}",
    }
)


def _suggestion_item(**changes: Any) -> AskItem:
    fields: dict[str, Any] = {
        "position_id": PositionId("p"),
        "topic": "Payment terms",
        "clause_number": "5.4",
        "level": Level.WALK_AWAY,
        "position_type": PositionType.NUMBER,
        "suggestion": "Invoices are paid within 30 days.",
        "clause_id": "c5.4",
        "kind": AskKind.SUGGESTION,
    }
    fields.update(changes)
    return AskItem(**fields)


def _built_suggestion(item: AskItem, templates: MessageTemplates = SUGGESTION_TEMPLATES) -> Message:
    return build_message(
        MessageInput(
            items=(item,),
            ticked=frozenset({item_key(item)}),
            tone=Tone.FRIENDLY,
        ),
        templates,
    )


def test_a_suggestion_is_ticked_by_default() -> None:
    item = _suggestion_item()
    assert default_ticked([item]) == frozenset({"c5.4::suggestion"})
    preferred = _suggestion_item(level=Level.PREFERRED)
    assert default_ticked([preferred]) == frozenset({"c5.4::suggestion"})


def test_a_suggestion_is_listed_at_any_level() -> None:
    suggestion = _suggestion_item(level=Level.PREFERRED)
    label = _ask_item(
        position_id="9",
        level=Level.PREFERRED,
        kind=AskKind.LABEL,
        preferred_text="15 days or less",
    )
    items = (suggestion, label)
    ticked = frozenset(item_key(item) for item in items)
    assert listed_items(items, ticked) == (suggestion,)


def test_the_suggestion_key_is_its_clause_id() -> None:
    first = _suggestion_item()
    second = _suggestion_item(clause_id="c5.5")
    assert item_key(first) == "c5.4::suggestion"
    assert item_key(first) != item_key(second)


def test_a_suggestion_line_holds_the_new_wording() -> None:
    message = _built_suggestion(_suggestion_item())
    assert message.lines == ("Payment terms (clause 5.4): Invoices are paid within 30 days.",)


def test_a_suggestion_line_without_a_clause_number_uses_the_twin() -> None:
    message = _built_suggestion(_suggestion_item(clause_number=None))
    assert message.lines == ("Payment terms: Invoices are paid within 30 days.",)


def test_a_suggestion_without_text_raises() -> None:
    with pytest.raises(ValueError) as error:
        _built_suggestion(_suggestion_item(suggestion=None))
    assert str(error.value) == "line line.suggestion needs a suggestion for clause c5.4"


def test_a_suggestion_with_no_entry_raises() -> None:
    templates = MappingProxyType(
        {
            key: text
            for key, text in load_message_templates(TEMPLATE_PATH).items()
            if key != "line.suggestion"
        }
    )
    with pytest.raises(ValueError) as error:
        _built_suggestion(_suggestion_item(), templates)
    assert str(error.value) == "no line for line.suggestion"


def test_acceptable_label_with_a_document_lists_only_the_document_line() -> None:
    label = _ask_item(
        position_id="10",
        level=Level.ACCEPTABLE,
        kind=AskKind.LABEL,
        preferred_text="15 days or less",
    )
    document = _ask_item(
        position_id="10",
        level=Level.ACCEPTABLE,
        kind=AskKind.UNLOADED_DOCUMENT,
        document="Master Agreement",
    )
    items = (label, document)
    ticked = default_ticked(items)
    assert ticked == frozenset({"10::Master Agreement"})
    message = build_message(
        MessageInput(items=items, ticked=ticked, tone=Tone.FRIENDLY), _templates()
    )
    assert len(message.lines) == 1
    assert "Master Agreement" in message.lines[0]
    assert all("15 days or less" not in line for line in message.lines)


def test_unticking_the_label_keeps_the_document_line() -> None:
    label = _ask_item(
        position_id="10",
        level=Level.WALK_AWAY,
        kind=AskKind.LABEL,
        preferred_text="At most the fees paid",
    )
    document = _ask_item(
        position_id="10",
        level=Level.ACCEPTABLE,
        kind=AskKind.UNLOADED_DOCUMENT,
        document="Master Agreement",
    )
    message = build_message(
        MessageInput(
            items=(label, document),
            ticked=frozenset({"10::Master Agreement"}),
            tone=Tone.FRIENDLY,
        ),
        _templates(),
    )
    assert len(message.lines) == 1
    assert "Master Agreement" in message.lines[0]


def test_two_documents_of_one_position_tick_on_their_own() -> None:
    first = _ask_item(
        position_id="10",
        level=Level.ACCEPTABLE,
        kind=AskKind.UNLOADED_DOCUMENT,
        document="Master Agreement",
    )
    second = _ask_item(
        position_id="10",
        level=Level.ACCEPTABLE,
        kind=AskKind.UNLOADED_DOCUMENT,
        document="Statement of Work",
    )
    message = build_message(
        MessageInput(
            items=(first, second),
            ticked=frozenset({"10::Master Agreement"}),
            tone=Tone.FRIENDLY,
        ),
        _templates(),
    )
    assert len(message.lines) == 1
    assert "Master Agreement" in message.lines[0]
    assert "Statement of Work" not in message.lines[0]


def test_markers_are_filled_by_code_only() -> None:
    row = next(case for case in CASE_ROWS if case["id"] == "friendly-walk-away-with-clause")
    message = build_message(_input(row), _templates())
    filled = fill_names(message, "Jane Smith", "Omar Ali", Tone.FRIENDLY)
    assert filled.text == message.text.replace("[TO]", "Jane").replace("[FROM]", "Omar")
    assert "[TO]" not in filled.text
    assert "[FROM]" not in filled.text
    assert filled.written_by is WrittenBy.CODE


def test_a_marker_in_a_topic_is_not_filled() -> None:
    text = "Hi [TO],\n\nAbout the contract.\n\nPay [TO] in 30 days\n\nThanks,\n[FROM]"
    message = Message(text=text, lines=("Pay [TO] in 30 days",), written_by=WrittenBy.CODE)
    filled = fill_names(message, "Jane Smith", "Omar Ali", Tone.FRIENDLY)
    assert filled.text == (
        "Hi Jane,\n\nAbout the contract.\n\nPay [TO] in 30 days\n\nThanks,\nOmar"
    )
    assert filled.lines == ("Pay [TO] in 30 days",)


def test_formal_names_are_the_full_names() -> None:
    row = next(case for case in CASE_ROWS if case["id"] == "formal-missing")
    message = build_message(_input(row), _templates())
    filled = fill_names(message, "Jane Smith", "Omar Ali", Tone.FORMAL)
    assert filled.text.startswith("Dear Jane Smith,")
    assert filled.text.endswith("Kind regards,\nOmar Ali")


def test_the_greeting_leaves_out_the_company_after_the_comma() -> None:
    row = next(case for case in CASE_ROWS if case["id"] == "formal-missing")
    message = build_message(_input(row), _templates())
    to_name, from_name = "Sarah Jones, Brightline Studio Ltd", "Tom Hill, Northgate Media Ltd"
    formal = fill_names(message, to_name, from_name, Tone.FORMAL)
    assert formal.text.startswith("Dear Sarah Jones,\n")
    # The sign-off of a formal message says for whom the person writes.
    assert formal.text.endswith("Kind regards,\nTom Hill, Northgate Media Ltd")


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
            if item_key(item) in message_input.ticked and item.level is not Level.PREFERRED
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
            if item_key(item) in message_input.ticked and item.level is not Level.PREFERRED
        ]
        if listed:
            used.add("intro.points")
        for item in listed:
            used.add(line_entry_key(item, templates))
    # line.new_clause has no row in message_cases.toml; test_message_new_clause.py covers it.
    used.add("line.new_clause")
    assert set(templates) <= used


def test_build_rejects_a_ticked_id_that_is_not_an_item() -> None:
    row = CASE_ROWS[0]
    message_input = _input(row)
    broken = MessageInput(
        items=message_input.items,
        ticked=frozenset({"99"}),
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
