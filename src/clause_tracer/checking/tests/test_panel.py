"""The panel builder: the owner table and the template rules (S8-M6-T3)."""

import string
import tomllib
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.checking.panel import build_panel, law_line, load_templates
from clause_tracer.core import (
    CheckedValue,
    ClauseId,
    Direction,
    Evidence,
    GoverningLaw,
    Level,
    MatchFound,
    MatchResult,
    NothingFound,
    NumberRule,
    PanelPart,
    PanelText,
    Position,
    PositionId,
    PositionPanel,
    PositionType,
    ReasonCode,
    SentenceId,
    Span,
    ToolLabel,
    Unit,
    WordsRule,
    WrittenBy,
    YesNoRule,
)

MODULE = Path(__file__).parents[1]
PANEL_TOML = MODULE / "templates" / "panel.toml"
TABLE = Path(__file__).parent / "tables" / "panel_sentences.toml"

CLOSED_SLOTS = frozenset(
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


def _templates() -> Mapping[str, str]:
    return load_templates(PANEL_TOML)


def _rows() -> list[dict[str, Any]]:
    data = tomllib.loads(TABLE.read_text(encoding="utf-8"))
    return list(data["case"])


def _position(row: dict[str, Any]) -> Position:
    kind = PositionType(row["position_type"])
    if kind is PositionType.NUMBER:
        number_text, _, _unit = str(row["limit"]).partition(" ")
        rule: NumberRule | YesNoRule | WordsRule = NumberRule(
            unit=Unit(row["rule_unit"]),
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=Decimal(number_text) / 2,
            acceptable_limit=Decimal(number_text),
        )
    elif kind is PositionType.YES_NO:
        rule = YesNoRule(
            question=str(row["topic"]),
            yes_level=Level.PREFERRED,
            no_level=Level.ACCEPTABLE,
        )
    else:
        rule = WordsRule(preferred="a", acceptable="b", walk_away="c")
    return Position(
        id=PositionId("1"),
        topic=str(row["topic"]),
        type=kind,
        rule=rule,
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _label(row: dict[str, Any], position: Position) -> ToolLabel:
    judged = (
        position.type is PositionType.WORDS
        and row["level"] != Level.UNSURE.value
        and not row["missing"]
    )
    return ToolLabel(
        position_id=position.id,
        level=Level(row["level"]),
        reasons=tuple(ReasonCode(reason) for reason in row["reasons"]),
        evidence=(),
        written_by=WrittenBy.AI if judged else WrittenBy.CODE,
    )


def _value(row: dict[str, Any], position: Position) -> CheckedValue:
    value_text = str(row["value"])
    unlimited = value_text == "unlimited"
    return CheckedValue(
        position_id=position.id,
        clause_id=ClauseId("c1"),
        evidence=None,
        raw_value=str(row["quote_word"]),
        number=None if unlimited else Decimal(value_text),
        range_high=None,
        unit_as_written=str(row["unit"]),
        start_point_as_written=None,
        answer=None,
        condition=None,
        vague=False,
        amount=None,
        total=None,
        reasons=(),
        unlimited=unlimited,
    )


def _match(row: dict[str, Any], position: Position) -> MatchResult:
    if row["missing"]:
        searches = ("word_list",) if row["word_list"] else ()
        return NothingFound(position_id=position.id, searches=searches)
    return MatchFound(position_id=position.id, clause_ids=(ClauseId("c1"),))


def _build(
    row: dict[str, Any],
    templates: Mapping[str, str],
    ai_parts: Mapping[PanelPart, str] | None = None,
) -> tuple[PositionPanel, Position]:
    position = _position(row)
    clause = str(row["clause"])
    heading = str(row["heading"]) if row.get("heading") else None
    panel = build_panel(
        position=position,
        label=_label(row, position),
        values=(_value(row, position),),
        match=_match(row, position),
        templates=templates,
        snapshot_is_starter=bool(row["starter"]),
        clause_numbers={ClauseId("c1"): clause.removeprefix("clause ") if clause else None},
        clause_headings={ClauseId("c1"): heading},
        ai_parts=ai_parts,
    )
    return panel, position


@pytest.mark.parametrize("row", _rows(), ids=[str(row["id"]) for row in _rows()])
def test_panel_table(row: dict[str, Any]) -> None:
    panel, _ = _build(row, _templates())
    part = PanelPart[str(row["part"])]
    texts = [item.text for item in panel.parts if item.part is part]
    assert str(row["expected"]) in texts


def test_every_reason_code_has_a_template() -> None:
    templates = _templates()
    for code in ReasonCode:
        assert f"lead.{code.value}.any" in templates
        assert f"source_line.{code.value}.any" in templates


def test_every_template_slot_is_filled_or_the_entry_is_refused(tmp_path: Path) -> None:
    templates = _templates()
    for text in templates.values():
        for slot in _slot_names(text):
            assert slot in CLOSED_SLOTS
    refused = tmp_path / "panel.toml"
    refused.write_text(
        '[entry."lead.preferred.number"]\ntext = "A {heading}."\nsource = "test"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_templates(refused)


def _slot_names(text: str) -> tuple[str, ...]:
    return tuple(
        field.split(".")[0].split("[")[0]
        for _, field, _, _ in string.Formatter().parse(text)
        if field is not None
    )


def test_no_slot_holds_ai_text() -> None:
    canary = "CANARY-FROM-THE-AI"
    row = _rows()[0]
    panel, _ = _build(row, _templates(), ai_parts={PanelPart.REASON: canary})
    lead = [item.text for item in panel.parts if item.part is PanelPart.LEAD]
    assert lead
    assert all(canary not in text for text in lead)


def test_code_parts_are_written_by_code_and_ai_parts_by_ai() -> None:
    row = {
        "id": "words",
        "entry": "lead.preferred.words",
        "part": "LEAD",
        "level": "preferred",
        "position_type": "words",
        "reasons": [],
        "value": "10",
        "unit": "days",
        "limit": "30 days",
        "rule_unit": "days",
        "clause": "clause 5.4",
        "topic": "Payment terms",
        "quote_word": "reasonable",
        "starter": False,
        "missing": False,
        "word_list": True,
        "expected": "This one meets your preferred level, judged from the wording in clause 5.4.",
    }
    ai_parts = {
        PanelPart.REASON: "A reason.",
        PanelPart.READING_1: "A first reading.",
        PanelPart.READING_2: "A second reading.",
        PanelPart.QUESTION: "A question?",
    }
    panel, _ = _build(row, _templates(), ai_parts=ai_parts)
    by_part = {item.part: item for item in panel.parts}
    for part in ai_parts:
        assert by_part[part].written_by is WrittenBy.AI
    assert by_part[PanelPart.LEAD].written_by is WrittenBy.CODE


def test_every_entry_has_a_row() -> None:
    # The law line has its own tests (S8-M7-T3), so its entries have no table row.
    entries = {str(row["entry"]) for row in _rows()}
    templates = {key for key in _templates() if not key.startswith("law.")}
    assert templates == entries


def test_load_templates_accepts_the_lookalike_key(tmp_path: Path) -> None:
    accepted = tmp_path / "panel.toml"
    accepted.write_text(
        '[entry."lead.lookalike_text.any"]\ntext = "This one is unsure."\nsource = "test"\n'
        '[entry."source_line.lookalike_text.any"]'
        '\ntext = "Unsure: this wording."\nsource = "test"\n',
        encoding="utf-8",
    )
    loaded = load_templates(accepted)
    assert {"lead.lookalike_text.any", "source_line.lookalike_text.any"} <= set(loaded)


def test_load_templates_accepts_the_law_part(tmp_path: Path) -> None:
    accepted = tmp_path / "panel.toml"
    accepted.write_text(
        '[entry."law.found.any"]\ntext = "The law is in {place}."\nsource = "test"\n'
        '[entry."law.two.any"]\ntext = "Two laws."\nsource = "test"\n'
        '[entry."law.none.any"]\ntext = "No law."\nsource = "test"\n',
        encoding="utf-8",
    )
    loaded = load_templates(accepted)
    assert {"law.found.any", "law.two.any", "law.none.any"} <= set(loaded)
    refused = tmp_path / "refused.toml"
    refused.write_text(
        '[entry."laws.found.any"]\ntext = "The law is in {place}."\nsource = "test"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_templates(refused)


def _law(place: str = "England and Wales") -> GoverningLaw:
    return GoverningLaw(
        clause_id=ClauseId("c1"),
        place=place,
        evidence=Evidence(
            clause_id=ClauseId("c1"),
            sentence_ids=(SentenceId("c1.s1"),),
            quote=Span(start=0, end=5),
            placed=True,
        ),
    )


def test_law_line_names_the_place() -> None:
    line = law_line(_law(), _templates())
    assert line == PanelText(
        part=PanelPart.LAW,
        text=(
            "This contract follows England and Wales law. "
            "If there's a dispute, England and Wales law settles it."
        ),
        written_by=WrittenBy.CODE,
    )


def test_no_law_gives_the_none_line() -> None:
    line = law_line(None, _templates())
    assert line.text == (
        "This contract doesn't say which place's law applies. "
        "If there's a dispute, the two sides could argue over it. "
        "Ask for a governing-law clause."
    )


def test_law_line_is_written_by_code() -> None:
    assert law_line(_law(), _templates()).written_by is WrittenBy.CODE
    assert law_line(None, _templates()).written_by is WrittenBy.CODE


def test_the_law_part_is_loaded_from_the_real_file() -> None:
    assert {"law.found.any", "law.two.any", "law.none.any"} <= set(_templates())


def test_the_clause_slot_writes_the_word_clause() -> None:
    row = next(row for row in _rows() if row["entry"] == "what_to_check.any.number")
    panel, _ = _build(row, _templates())
    texts = [item.text for item in panel.parts if item.part is PanelPart.WHAT_TO_CHECK]
    assert any("in clause 5.4" in text for text in texts)
    assert all("clause clause" not in text for text in texts)


def _build_clause(
    row_id: str,
    *,
    clause_number: str | None,
    heading: str | None,
    templates: Mapping[str, str] | None = None,
) -> PositionPanel:
    row = next(row for row in _rows() if row["id"] == row_id)
    position = _position(row)
    return build_panel(
        position=position,
        label=_label(row, position),
        values=(_value(row, position),),
        match=_match(row, position),
        templates=templates if templates is not None else _templates(),
        snapshot_is_starter=bool(row["starter"]),
        clause_numbers={ClauseId("c1"): clause_number},
        clause_headings={ClauseId("c1"): heading},
    )


def _what_to_check(panel: PositionPanel) -> list[str]:
    return [item.text for item in panel.parts if item.part is PanelPart.WHAT_TO_CHECK]


def test_a_heading_of_more_than_60_characters_is_not_used() -> None:
    panel = _build_clause(
        "what-to-check-any-number-no-number-heading", clause_number=None, heading="H" * 61
    )
    texts = _what_to_check(panel)
    assert any("in this clause" in text for text in texts)
    assert all("headed" not in text for text in texts)


def test_a_heading_of_60_characters_is_used() -> None:
    panel = _build_clause(
        "what-to-check-any-number-no-number-heading", clause_number=None, heading="H" * 60
    )
    assert any(f"in the clause headed ‘{'H' * 60}’" in text for text in _what_to_check(panel))


def test_a_blank_heading_is_not_used() -> None:
    panel = _build_clause(
        "what-to-check-any-number-no-number-heading", clause_number=None, heading="   "
    )
    texts = _what_to_check(panel)
    assert any("in this clause" in text for text in texts)
    assert all("headed" not in text for text in texts)


def test_the_capital_rule() -> None:
    templates = dict(_templates())
    templates["lead.preferred.number"] = (
        "{clause} needs a look. Read {clause}. Then {clause} again. {clause} is done."
    )

    def lead(clause_number: str | None, heading: str | None) -> str:
        panel = _build_clause(
            "lead-preferred-number",
            clause_number=clause_number,
            heading=heading,
            templates=templates,
        )
        return next(item.text for item in panel.parts if item.part is PanelPart.LEAD)

    assert lead("5.4", None) == (
        "Clause 5.4 needs a look. Read clause 5.4. Then clause 5.4 again. Clause 5.4 is done."
    )
    assert lead(None, "Payment") == (
        "The clause headed ‘Payment’ needs a look. Read the clause headed ‘Payment’. "
        "Then the clause headed ‘Payment’ again. The clause headed ‘Payment’ is done."
    )
    assert lead(None, None) == (
        "This clause needs a look. Read this clause. Then this clause again. This clause is done."
    )
