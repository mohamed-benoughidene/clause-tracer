"""The panel builder: the owner table and the template rules (S8-M6-T3)."""

import dataclasses
import itertools
import string
import tomllib
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.checking.panel import build_panel, law_line, load_templates
from clause_tracer.core import (
    Answer,
    CallFailed,
    CheckedValue,
    ClauseId,
    Direction,
    Evidence,
    GoverningLaw,
    JudgedLevel,
    LabelInput,
    Level,
    MatchFound,
    MatchResult,
    MatchUnconfirmed,
    NothingFound,
    NumberRule,
    OutsideDocument,
    PanelPart,
    Position,
    PositionId,
    PositionPanel,
    PositionType,
    ReasonCode,
    SentenceId,
    Span,
    ToolLabel,
    Unit,
    UnreadableSpans,
    WordsRule,
    WrittenBy,
    YesNoRule,
    judged_deciding_first,
    label_position,
    values_deciding_first,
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
    # A row whose reasons hold conditional_yes is a conditional yes (S10B-M1-T5).
    conditional = "conditional_yes" in row["reasons"]
    return CheckedValue(
        position_id=position.id,
        clause_id=ClauseId("c1"),
        evidence=None,
        raw_value=str(row["quote_word"]),
        number=None if unlimited else Decimal(value_text),
        range_high=None,
        unit_as_written=str(row["unit"]),
        start_point_as_written=None,
        answer=Answer.CONDITIONAL_YES if conditional else None,
        condition=None,
        vague=False,
        amount=None,
        total=None,
        reasons=(),
        unlimited=unlimited,
    )


def _other_clauses(row: dict[str, Any]) -> dict[ClauseId, str]:
    """The other found clauses of a row, as id to printed number (S10B-M2-T3).

    The first clause is c1; the others are c2, c3 and so on, in row order.
    """

    others = row.get("other_clauses") or []
    return {
        ClauseId(f"c{index}"): str(text).removeprefix("clause ")
        for index, text in enumerate(others, start=2)
    }


def _match(row: dict[str, Any], position: Position) -> MatchResult:
    if row["entry"] == "lead.missing_near.any":
        # S10B-M1-T6: the clause to read does not answer the point (two "no" answers).
        return MatchUnconfirmed(position_id=position.id, clauses_to_read=(ClauseId("c1"),))
    if row["missing"]:
        searches = ("word_list",) if row["word_list"] else ()
        return NothingFound(position_id=position.id, searches=searches)
    clauses = (ClauseId("c1"), *_other_clauses(row))
    return MatchFound(position_id=position.id, clause_ids=clauses)


def _build(
    row: dict[str, Any],
    templates: Mapping[str, str],
    ai_parts: Mapping[PanelPart, str] | None = None,
) -> tuple[PositionPanel, Position]:
    position = _position(row)
    clause = str(row["clause"])
    heading = str(row["heading"]) if row.get("heading") else None
    others = _other_clauses(row)
    match = _match(row, position)
    panel = build_panel(
        position=position,
        label=_label(row, position),
        values=(_value(row, position),),
        match=match,
        templates=templates,
        snapshot_is_starter=bool(row["starter"]),
        clause_numbers={
            ClauseId("c1"): clause.removeprefix("clause ") if clause else None,
            **others,
        },
        clause_headings={ClauseId("c1"): heading, **dict.fromkeys(others)},
        ai_parts=ai_parts,
        clause_texts={ClauseId("c1"): str(row["clause_text"])} if row.get("clause_text") else {},
        judged_clauses=(ClauseId("c1"),) if isinstance(match, MatchFound) else (),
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
        if code is ReasonCode.CONDITION_CLEAR:
            # Never on a label (S10B-M1-T5): it only lets a conditional yes be firm.
            continue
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


def _law(place: str = "England and Wales", clause_id: str = "c1") -> GoverningLaw:
    return GoverningLaw(
        clause_id=ClauseId(clause_id),
        place=place,
        evidence=Evidence(
            clause_id=ClauseId(clause_id),
            sentence_ids=(SentenceId(f"{clause_id}.s1"),),
            quote=Span(start=0, end=5),
            placed=True,
        ),
    )


LAW_NUMBERS: dict[ClauseId, str | None] = {
    ClauseId("c1"): "14.6",
    ClauseId("c2"): "2.1",
    ClauseId("c3"): "18.2",
    ClauseId("c4"): "19.1",
    ClauseId("c5"): None,
}
LAW_HEADINGS: dict[ClauseId, str | None] = {clause_id: None for clause_id in LAW_NUMBERS}


def _law_text(laws: tuple[GoverningLaw, ...], unconfirmed: tuple[str, ...] = ()) -> str:
    line = law_line(
        laws,
        tuple(ClauseId(clause_id) for clause_id in unconfirmed),
        _templates(),
        LAW_NUMBERS,
        LAW_HEADINGS,
    )
    assert line.part is PanelPart.LAW
    assert line.written_by is WrittenBy.CODE
    return line.text


def test_law_line_names_the_place() -> None:
    assert _law_text((_law(),)) == (
        "This contract follows England and Wales law. "
        "If there's a dispute, England and Wales law settles it."
    )


def test_no_law_gives_the_none_line() -> None:
    assert _law_text(()) == (
        "This contract doesn't say which place's law applies. "
        "If there's a dispute, the two sides could argue over it. "
        "Ask for a governing-law clause."
    )


def test_the_same_place_in_two_clauses_gives_one_follows_line() -> None:
    laws = (_law("England and Wales", "c1"), _law("england and wales", "c3"))
    assert _law_text(laws) == (
        "This contract follows England and Wales law. "
        "If there's a dispute, England and Wales law settles it."
    )


def test_two_places_name_the_first_clause_of_each() -> None:
    laws = (_law("England and Wales", "c1"), _law("Algeria", "c2"), _law("England and Wales", "c3"))
    assert _law_text(laws) == (
        "This contract names two places' law: England and Wales in clause 14.6, "
        "and Algeria in clause 2.1. Ask which one applies before you sign."
    )


def test_three_places_give_the_several_line() -> None:
    laws = (_law("England and Wales", "c1"), _law("Algeria", "c2"), _law("France", "c3"))
    assert _law_text(laws) == (
        "This contract names several places' law: England and Wales in clause 14.6, "
        "Algeria in clause 2.1, and France in clause 18.2. "
        "Ask which one applies before you sign."
    )


def test_one_clause_that_is_not_confirmed() -> None:
    assert _law_text((), ("c1",)) == (
        "Clause 14.6 appears to say which place's law applies, "
        "but the app couldn't confirm the place. Read that clause before you sign."
    )


def test_two_clauses_that_are_not_confirmed() -> None:
    assert _law_text((), ("c1", "c3")) == (
        "Clause 14.6 and clause 18.2 appear to say which place's law applies, "
        "but the app couldn't confirm the place. Read each of those clauses before you sign."
    )


def test_a_confirmed_clause_beside_one_that_is_not() -> None:
    assert _law_text((_law(),), ("c3",)) == (
        "Clause 14.6 names England and Wales law. "
        "Clause 18.2 also appears to say which place's law applies, "
        "but the app couldn't confirm the place. Read both clauses before you sign."
    )


def test_a_confirmed_clause_beside_two_that_are_not() -> None:
    assert _law_text((_law(),), ("c3", "c4")) == (
        "Clause 14.6 names England and Wales law. "
        "Clause 18.2 and clause 19.1 also appear to say which place's law applies, "
        "but the app couldn't confirm the place. Read each of those clauses before you sign."
    )


def test_a_clause_with_no_number_is_named_as_such() -> None:
    assert _law_text((), ("c5", "c1")).startswith(
        "A clause with no number and clause 14.6 appear to say"
    )


def test_a_heading_names_a_clause_with_no_number() -> None:
    line = law_line(
        (),
        (ClauseId("c5"),),
        _templates(),
        LAW_NUMBERS,
        {**LAW_HEADINGS, ClauseId("c5"): "Governing law"},
    )
    assert line.text.startswith("The clause headed ‘Governing law’ appears to say")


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


# --- Stage 9, milestone 3: no sentence is dropped without a trace (S9-M3-T7) ---

_C1 = ClauseId("c1")
_C2 = ClauseId("c2")
_NO_HIDDEN = UnreadableSpans(hidden=(), undecodable=())


def _matrix_position(kind: PositionType, unit: Unit, missing: Level = Level.UNSURE) -> Position:
    rule: NumberRule | YesNoRule | WordsRule
    if kind is PositionType.NUMBER:
        rule = NumberRule(
            unit=unit,
            direction=Direction.LOWER_IS_BETTER,
            preferred_limit=Decimal(10),
            acceptable_limit=Decimal(20),
        )
    elif kind is PositionType.YES_NO:
        rule = YesNoRule(
            question="Is there a cap?", yes_level=Level.PREFERRED, no_level=Level.ACCEPTABLE
        )
    else:
        rule = WordsRule(preferred="a", acceptable="b", walk_away="c")
    return Position(
        id=PositionId("1"),
        topic="Topic",
        type=kind,
        rule=rule,
        missing_level=missing,
        why_note=None,
    )


def _matrix_value(
    *,
    clause: ClauseId,
    number: Decimal | None,
    raw: str | None,
    answer: Answer | None,
    amount: Decimal | None,
    total: Decimal | None,
    vague: bool,
    unlimited: bool,
    reasons: tuple[ReasonCode, ...],
) -> CheckedValue:
    return CheckedValue(
        position_id=PositionId("1"),
        clause_id=clause,
        evidence=Evidence(
            clause_id=clause,
            sentence_ids=(SentenceId(f"{clause}.s1"),),
            quote=Span(start=0, end=5),
            placed=True,
        ),
        raw_value=raw,
        number=number,
        range_high=None,
        unit_as_written="days",
        start_point_as_written=None,
        answer=answer,
        condition=None,
        vague=vague,
        amount=amount,
        total=total,
        reasons=reasons,
        unlimited=unlimited,
    )


def _matrix_inputs() -> list[LabelInput]:
    inputs: list[LabelInput] = []
    matches: list[MatchResult] = [
        MatchFound(position_id=PositionId("1"), clause_ids=(_C1,)),
        MatchFound(position_id=PositionId("1"), clause_ids=(_C1, _C2)),
        MatchUnconfirmed(position_id=PositionId("1"), clauses_to_read=(_C1, _C2)),
        NothingFound(position_id=PositionId("1"), searches=("word_list",)),
        NothingFound(position_id=PositionId("1"), searches=()),
        CallFailed(code="model_reply_invalid"),
    ]
    outside = (OutsideDocument(name="Master Agreement", evidence=Span(start=0, end=0)),)
    number_kinds: list[dict[str, Any]] = [
        {"number": Decimal(5), "raw": "5 days"},
        {"number": Decimal(15), "raw": "15 days"},
        {"number": Decimal(90), "raw": "90 days"},
        {"number": None, "raw": "soon", "vague": True},
        {"number": None, "raw": None, "vague": True},
        {"number": None, "raw": "", "vague": True},
        {"number": None, "raw": "unlimited", "unlimited": True},
        {"number": None, "raw": None, "amount": Decimal(1), "total": Decimal(8)},
    ]
    # CONDITION_CLEAR is never on a label (S10B-M1-T5), so no label has it.
    label_codes = [code for code in ReasonCode if code is not ReasonCode.CONDITION_CLEAR]
    reason_sets: list[tuple[ReasonCode, ...]] = [(), *((code,) for code in label_codes)]
    for kind, missing in itertools.product(PositionType, (Level.UNSURE, Level.WALK_AWAY)):
        unit = Unit.PERCENT if kind is PositionType.NUMBER else Unit.DAYS
        position = _matrix_position(kind, unit, missing)
        for match in matches:
            for docs in ((), outside):
                for reasons in reason_sets:
                    groups: list[tuple[CheckedValue, ...]]
                    if kind is PositionType.NUMBER:
                        values = tuple(
                            _matrix_value(
                                clause=_C1,
                                number=extra.get("number"),
                                raw=extra.get("raw"),
                                answer=None,
                                amount=extra.get("amount"),
                                total=extra.get("total"),
                                vague=extra.get("vague", False),
                                unlimited=extra.get("unlimited", False),
                                reasons=reasons,
                            )
                            for extra in number_kinds
                        )
                        groups = [(value,) for value in values]
                        groups.append((values[0], values[2]))
                    elif kind is PositionType.YES_NO:
                        groups = [
                            (
                                _matrix_value(
                                    clause=_C1,
                                    number=None,
                                    raw=raw,
                                    answer=answer,
                                    amount=None,
                                    total=None,
                                    vague=False,
                                    unlimited=False,
                                    # Extraction clears every number read for a yes/no
                                    # position, so such a value has no reasons.
                                    reasons=(),
                                ),
                            )
                            for answer in Answer
                            for raw in ("yes", None)
                        ]
                    else:
                        groups = [()]
                    judged_sets: list[tuple[JudgedLevel, ...]] = [()]
                    if kind is PositionType.WORDS:
                        judged_sets += [
                            (
                                JudgedLevel(
                                    position_id=PositionId("1"),
                                    clause_id=_C1,
                                    evidence=None,
                                    level=level,
                                ),
                            )
                            for level in Level
                        ]
                    for group in groups:
                        for judged in judged_sets:
                            inputs.append(
                                LabelInput(
                                    position=position,
                                    match=match,
                                    values=group,
                                    judged=judged,
                                    outside_documents=docs,
                                )
                            )
    return inputs


def test_no_label_that_code_can_produce_loses_a_panel_sentence() -> None:
    templates = load_templates(PANEL_TOML)
    clause_numbers = {_C1: "1", _C2: None}
    clause_headings: dict[ClauseId, str | None] = {_C1: None, _C2: None}
    built = 0
    for item in _matrix_inputs():
        try:
            label = label_position(item, _NO_HIDDEN)
        except ValueError:
            continue
        values = values_deciding_first(item, _NO_HIDDEN)
        build_panel(
            position=item.position,
            label=label,
            values=values,
            match=item.match,
            templates=templates,
            snapshot_is_starter=False,
            clause_numbers=clause_numbers,
            clause_headings=clause_headings,
        )
        built += 1
    assert built > 1000


def _pair_value(
    clause: ClauseId, extra: dict[str, Any], reasons: tuple[ReasonCode, ...] = ()
) -> CheckedValue:
    value = _matrix_value(
        clause=clause,
        number=extra.get("number"),
        raw=extra.get("raw"),
        answer=None,
        amount=extra.get("amount"),
        total=extra.get("total"),
        vague=extra.get("vague", False),
        unlimited=extra.get("unlimited", False),
        reasons=reasons,
    )
    return dataclasses.replace(value, unit_as_written=extra.get("unit", "days"))


_PAIR_KINDS: tuple[dict[str, Any], ...] = (
    {"number": Decimal(5), "raw": "5"},
    {"number": Decimal(50), "raw": "50"},
    {"raw": ""},
    {"raw": "soon", "vague": True},
    {"raw": "unlimited", "unlimited": True},
    {"number": Decimal(5), "raw": "5 business days", "unit": "business days"},
    {"number": Decimal(5), "raw": "5 bananas", "unit": "bananas"},
)


def _built_panel(position: Position, item: LabelInput) -> tuple[ToolLabel, str]:
    """The label and the lead of one item, built as the text step builds them."""

    label = label_position(item, _NO_HIDDEN)
    judged = judged_deciding_first(item, _NO_HIDDEN)
    panel = build_panel(
        position=position,
        label=label,
        values=values_deciding_first(item, _NO_HIDDEN),
        first_clause=judged[0].clause_id if judged else None,
        match=item.match,
        templates=load_templates(PANEL_TOML),
        snapshot_is_starter=False,
        clause_numbers={_C1: "1", _C2: "2"},
        clause_headings={_C1: None, _C2: None},
    )
    return label, panel.parts[0].text


def _two_clause_item(
    position: Position,
    values: tuple[CheckedValue, ...] = (),
    judged: tuple[JudgedLevel, ...] = (),
) -> LabelInput:
    match = MatchFound(position_id=position.id, clause_ids=(_C1, _C2))
    return LabelInput(
        position=position, match=match, values=values, judged=judged, outside_documents=()
    )


def test_no_pair_of_values_that_code_can_produce_breaks_a_panel() -> None:
    position = _matrix_position(PositionType.NUMBER, Unit.DAYS)
    # Only the unit conversion gives these two reasons, never a value itself.
    conversion_only = {ReasonCode.BUSINESS_DAYS, ReasonCode.UNIT_UNKNOWN}
    # CONDITION_CLEAR is never on a label (S10B-M1-T5).
    injected = (
        code
        for code in ReasonCode
        if code not in conversion_only and code is not ReasonCode.CONDITION_CLEAR
    )
    reason_sets: list[tuple[ReasonCode, ...]] = [(), *((code,) for code in injected)]
    built = 0
    for first, second in itertools.permutations(_PAIR_KINDS, 2):
        for reasons in reason_sets:
            for first_reasons, second_reasons in ((reasons, ()), ((), reasons)):
                values = (
                    _pair_value(_C1, first, first_reasons),
                    _pair_value(_C2, second, second_reasons),
                )
                try:
                    _built_panel(position, _two_clause_item(position, values=values))
                except ValueError:
                    continue
                built += 1
    assert built > 1000


def test_the_business_days_value_is_read_when_the_first_value_has_no_number() -> None:
    position = _matrix_position(PositionType.NUMBER, Unit.DAYS)
    values = (_pair_value(_C1, _PAIR_KINDS[2]), _pair_value(_C2, _PAIR_KINDS[5]))

    _, lead = _built_panel(position, _two_clause_item(position, values=values))

    assert "5 business days" in lead


def test_the_vague_lead_quotes_the_vague_value() -> None:
    position = _matrix_position(PositionType.NUMBER, Unit.DAYS)
    values = (_pair_value(_C1, _PAIR_KINDS[5]), _pair_value(_C2, _PAIR_KINDS[3]))

    _, lead = _built_panel(position, _two_clause_item(position, values=values))

    assert "soon" in lead
    assert "business" not in lead


def test_the_lead_of_an_unsure_label_names_the_clause_of_its_first_reason() -> None:
    position = _matrix_position(PositionType.NUMBER, Unit.DAYS)
    ranged = dataclasses.replace(
        _pair_value(_C2, {"number": Decimal(5), "raw": "5 to 9 days"}), range_high=Decimal(9)
    )
    values = (_pair_value(_C1, _PAIR_KINDS[2]), ranged)

    label, lead = _built_panel(position, _two_clause_item(position, values=values))

    assert label.reasons[0] is ReasonCode.RANGE
    assert "clause 2" in lead.lower()


def test_a_wording_position_names_the_clause_of_the_deciding_level() -> None:
    position = _matrix_position(PositionType.WORDS, Unit.DAYS)
    judged = tuple(
        JudgedLevel(
            position_id=position.id,
            clause_id=clause,
            evidence=Evidence(
                clause_id=clause,
                sentence_ids=(SentenceId(f"{clause}.s1"),),
                quote=Span(start=0, end=5),
                placed=True,
            ),
            level=level,
        )
        for clause, level in ((_C1, Level.PREFERRED), (_C2, Level.WALK_AWAY))
    )

    label, lead = _built_panel(position, _two_clause_item(position, judged=judged))

    assert label.level is Level.WALK_AWAY
    assert "clause 2" in lead.lower()
    assert "clause 1" not in lead.lower()


@pytest.mark.parametrize(("amount", "expected"), [("10004", "10.004"), ("10000", "10")])
def test_a_computed_percentage_keeps_its_difference_from_the_preferred_limit(
    amount: str, expected: str
) -> None:
    value = _percent_value(amount, "100000")

    assert f"{expected} percent" in _percent_panel(value, Level.ACCEPTABLE)


def _percent_value(amount: str, total: str) -> CheckedValue:
    return _matrix_value(
        clause=_C1,
        number=None,
        raw=None,
        answer=None,
        amount=Decimal(amount),
        total=Decimal(total),
        vague=False,
        unlimited=False,
        reasons=(),
    )


def _percent_panel(value: CheckedValue, label_level: Level) -> str:
    position = _matrix_position(PositionType.NUMBER, Unit.PERCENT)
    label = ToolLabel(
        position_id=position.id,
        level=label_level,
        reasons=(),
        evidence=(),
        written_by=WrittenBy.CODE,
    )
    panel = build_panel(
        position=position,
        label=label,
        values=(value,),
        match=MatchFound(position_id=position.id, clause_ids=(_C1,)),
        templates=load_templates(PANEL_TOML),
        snapshot_is_starter=False,
        clause_numbers={_C1: "1"},
        clause_headings={_C1: None},
    )
    return next(item.text for item in panel.parts if item.part is PanelPart.LEAD)


def test_a_computed_percentage_is_shown_in_percent() -> None:
    text = _percent_panel(_percent_value("1", "8"), Level.PREFERRED)
    assert "13 percent" in text


def test_a_computed_percentage_shows_the_decimals_that_keep_a_difference() -> None:
    # 20.04 percent against a limit of 20: "20" would hide the difference.
    text = _percent_panel(_percent_value("2004", "10000"), Level.WALK_AWAY)
    assert "20.04 percent" in text


def test_a_computed_percentage_equal_to_the_limit_is_shown_whole() -> None:
    text = _percent_panel(_percent_value("2000", "10000"), Level.ACCEPTABLE)
    assert "20 percent" in text
    assert "20.0" not in text


def _firm_conditional_lead(*, yes_level: Level, no_level: Level) -> str:
    """The lead of a firm conditional yes on a yes/no position with these two levels."""

    position = Position(
        id=PositionId("1"),
        topic="Paid if cancelled",
        type=PositionType.YES_NO,
        rule=YesNoRule(question="Paid if cancelled", yes_level=yes_level, no_level=no_level),
        missing_level=Level.UNSURE,
        why_note=None,
    )
    evidence = Evidence(
        clause_id=ClauseId("c1"),
        sentence_ids=(SentenceId("c1.s1"),),
        quote=Span(start=0, end=10),
        placed=True,
    )
    value = CheckedValue(
        position_id=PositionId("1"),
        clause_id=ClauseId("c1"),
        evidence=evidence,
        raw_value=None,
        number=None,
        range_high=None,
        unit_as_written=None,
        start_point_as_written=None,
        answer=Answer.CONDITIONAL_YES,
        condition=Span(start=20, end=40),
        vague=False,
        amount=None,
        total=None,
        reasons=(ReasonCode.CONDITION_CLEAR,),
    )
    label = ToolLabel(
        position_id=PositionId("1"),
        level=yes_level,
        reasons=(ReasonCode.CONDITIONAL_YES, ReasonCode.CONDITION_CLEAR),
        evidence=(evidence,),
        written_by=WrittenBy.CODE,
    )
    panel = build_panel(
        position=position,
        label=label,
        values=(value,),
        match=MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"),)),
        templates=_templates(),
        snapshot_is_starter=False,
        clause_numbers={ClauseId("c1"): "11.1"},
        clause_headings={ClauseId("c1"): None},
    )
    return next(part.text for part in panel.parts if part.part is PanelPart.LEAD)


def test_the_acceptable_lead_needs_an_acceptable_no_level() -> None:
    # S10B-M1-T5: "accepts a no here" only when the no level is acceptable.
    lead = _firm_conditional_lead(yes_level=Level.ACCEPTABLE, no_level=Level.ACCEPTABLE)
    assert lead.startswith("Yes, but only with a condition.")


def test_a_firm_conditional_yes_with_a_walk_away_no_gets_the_preferred_lead() -> None:
    lead = _firm_conditional_lead(yes_level=Level.ACCEPTABLE, no_level=Level.WALK_AWAY)
    assert lead.startswith("Yes, with a condition.")
    assert "accepts a no" not in lead


def test_a_preferred_conditional_yes_never_says_it_is_acceptable() -> None:
    # The acceptable lead ends "so this one is acceptable": only true at an acceptable level.
    lead = _firm_conditional_lead(yes_level=Level.PREFERRED, no_level=Level.ACCEPTABLE)
    assert lead.startswith("Yes, with a condition.")


def _unsure_conditional_lead(
    *, reasons: tuple[ReasonCode, ...], values: tuple[CheckedValue, ...]
) -> str:
    """The lead of an unsure label on a yes/no position whose values hold these reasons."""

    position = Position(
        id=PositionId("1"),
        topic="Paid if cancelled",
        type=PositionType.YES_NO,
        rule=YesNoRule(
            question="Paid if cancelled", yes_level=Level.PREFERRED, no_level=Level.WALK_AWAY
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )
    evidence = tuple(value.evidence for value in values if value.evidence is not None)
    label = ToolLabel(
        position_id=PositionId("1"),
        level=Level.UNSURE,
        reasons=reasons,
        evidence=evidence,
        written_by=WrittenBy.CODE,
    )
    panel = build_panel(
        position=position,
        label=label,
        values=values,
        match=MatchFound(position_id=PositionId("1"), clause_ids=(ClauseId("c1"), ClauseId("c2"))),
        templates=_templates(),
        snapshot_is_starter=False,
        clause_numbers={ClauseId("c1"): "11.1", ClauseId("c2"): "11.2"},
        clause_headings={ClauseId("c1"): None, ClauseId("c2"): None},
    )
    return next(part.text for part in panel.parts if part.part is PanelPart.LEAD)


def _clear_conditional_value(clause: str) -> CheckedValue:
    evidence = Evidence(
        clause_id=ClauseId(clause),
        sentence_ids=(SentenceId(f"{clause}.s1"),),
        quote=Span(start=0, end=10),
        placed=True,
    )
    return CheckedValue(
        position_id=PositionId("1"),
        clause_id=ClauseId(clause),
        evidence=evidence,
        raw_value=None,
        number=None,
        range_high=None,
        unit_as_written=None,
        start_point_as_written=None,
        answer=Answer.CONDITIONAL_YES,
        condition=Span(start=20, end=40),
        vague=False,
        amount=None,
        total=None,
        reasons=(ReasonCode.CONDITION_CLEAR,),
    )


def test_a_clear_conditional_yes_does_not_name_a_document_that_is_not_loaded_as_unsure() -> None:
    # S10B-M1-T5 (item C, scenario 1): the label is unsure because of the document.
    lead = _unsure_conditional_lead(
        reasons=(ReasonCode.CONDITIONAL_YES, ReasonCode.UNLOADED_DOCUMENT),
        values=(_clear_conditional_value("c1"),),
    )
    assert lead == _templates()["lead.unloaded_document.any"]


def test_a_clear_conditional_yes_beside_a_value_with_no_answer_names_the_no_value() -> None:
    # S10B-M1-T5 (item C, scenario 2): the label is unsure because of the other clause.
    no_answer = CheckedValue(
        position_id=PositionId("1"),
        clause_id=ClauseId("c2"),
        evidence=None,
        raw_value=None,
        number=None,
        range_high=None,
        unit_as_written=None,
        start_point_as_written=None,
        answer=None,
        condition=None,
        vague=False,
        amount=None,
        total=None,
        reasons=(),
    )
    lead = _unsure_conditional_lead(
        reasons=(ReasonCode.CONDITIONAL_YES, ReasonCode.NO_VALUE),
        values=(_clear_conditional_value("c1"), no_answer),
    )
    assert lead.startswith("This one is unsure. No value or answer could be read from")
