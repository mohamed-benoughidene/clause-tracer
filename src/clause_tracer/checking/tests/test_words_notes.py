"""The notes of a found words position (S10B-M2-T3).

A note is code text and changes no label. The owner's table holds the approved
lines; this file holds the cases that the table does not cover.
"""

from clause_tracer.checking.panel import TEMPLATES_PATH, build_panel, load_templates
from clause_tracer.core import (
    ClauseId,
    Level,
    MatchFound,
    MatchResult,
    NothingFound,
    PanelPart,
    PanelText,
    Position,
    PositionId,
    PositionType,
    ToolLabel,
    WordsRule,
    WrittenBy,
)

C1 = ClauseId("c1")
C2 = ClauseId("c2")
C3 = ClauseId("c3")
C4 = ClauseId("c4")
NUMBERS: dict[ClauseId, str | None] = {C1: "3.1", C2: "4.2", C3: "5.1", C4: "6.4"}
HEADINGS: dict[ClauseId, str | None] = {C1: None, C2: None, C3: None, C4: None}
PLAIN = "Alice pays within 30 days."
WITH_EXCEPTION = "Alice pays within 30 days, except for disputed invoices."
ONE_NOTE = (
    "Clause 4.2 also matched, but didn't set this label. Read it: "
    "an exception can change the result."
)
TWO_NOTE = (
    "Clauses 4.2 and 5.1 also matched, but didn't set this label. Read them: "
    "an exception can change the result."
)
THREE_NOTE = (
    "Clauses 4.2, 5.1, and 6.4 also matched, but didn't set this label. Read them: "
    "an exception can change the result."
)
EXCEPTION_NOTE = "Clause 3.1 also has an exception. Read it: an exception can change the result."


def _position() -> Position:
    return Position(
        id=PositionId("1"),
        topic="Payment terms",
        type=PositionType.WORDS,
        rule=WordsRule(
            preferred="Alice pays within 15 days.",
            acceptable="Alice pays within 30 days.",
            walk_away="Alice pays after 30 days.",
        ),
        missing_level=Level.UNSURE,
        why_note=None,
    )


def _label() -> ToolLabel:
    return ToolLabel(
        position_id=PositionId("1"),
        level=Level.PREFERRED,
        reasons=(),
        evidence=(),
        written_by=WrittenBy.AI,
    )


def _panel_parts(
    clauses: tuple[ClauseId, ...],
    judged: tuple[ClauseId, ...],
    texts: dict[ClauseId, str],
    match: MatchResult | None = None,
    numbers: dict[ClauseId, str | None] = NUMBERS,
    headings: dict[ClauseId, str | None] = HEADINGS,
) -> tuple[PanelText, ...]:
    panel = build_panel(
        position=_position(),
        label=_label(),
        values=(),
        match=match
        if match is not None
        else MatchFound(position_id=PositionId("1"), clause_ids=clauses),
        templates=load_templates(TEMPLATES_PATH),
        snapshot_is_starter=False,
        clause_numbers=numbers,
        clause_headings=headings,
        clause_texts=texts,
        judged_clauses=judged,
    )
    return panel.parts


def _notes(
    clauses: tuple[ClauseId, ...],
    judged: tuple[ClauseId, ...],
    texts: dict[ClauseId, str],
    match: MatchResult | None = None,
    numbers: dict[ClauseId, str | None] = NUMBERS,
    headings: dict[ClauseId, str | None] = HEADINGS,
) -> list[str]:
    return [
        part.text
        for part in _panel_parts(clauses, judged, texts, match, numbers, headings)
        if part.part is PanelPart.NOTE
    ]


def test_one_clause_that_set_no_level_uses_the_singular_note() -> None:
    assert _notes((C1, C2), (C1,), {C1: PLAIN, C2: PLAIN}) == [ONE_NOTE]


def test_two_clauses_that_set_no_level_read_clauses_and_both_numbers() -> None:
    assert _notes((C1, C2, C3), (C1,), {C1: PLAIN, C2: PLAIN, C3: PLAIN}) == [TWO_NOTE]


def test_three_clauses_that_set_no_level_read_a_list_of_numbers() -> None:
    assert _notes((C1, C2, C3, C4), (C1,), {c: PLAIN for c in (C1, C2, C3, C4)}) == [THREE_NOTE]


def test_a_clause_with_no_number_uses_the_law_line_phrase_for_all() -> None:
    numbers: dict[ClauseId, str | None] = {C1: "3.1", C2: None, C3: "5.1"}
    notes = _notes((C1, C2, C3), (C1,), {C1: PLAIN, C2: PLAIN, C3: PLAIN}, numbers=numbers)
    assert notes == [
        "A clause with no number and clause 5.1 also matched, but didn't set this label. "
        "Read them: an exception can change the result."
    ]


def test_a_clause_that_is_only_a_heading_is_not_named() -> None:
    headings: dict[ClauseId, str | None] = {**HEADINGS, C2: "Payment"}
    texts = {C1: PLAIN, C2: "4.2. Payment\n", C3: PLAIN}
    notes = _notes((C1, C2, C3), (C1,), texts, headings=headings)
    assert notes == [ONE_NOTE.replace("4.2", "5.1")]
    assert _notes((C1, C2), (C1,), texts, headings=headings) == []


def test_a_clause_with_a_heading_and_words_is_named() -> None:
    headings: dict[ClauseId, str | None] = {**HEADINGS, C2: "Payment"}
    texts = {C1: PLAIN, C2: "4.2. Payment\nAlice pays late. Payment"}
    assert _notes((C1, C2), (C1,), texts, headings=headings) == [ONE_NOTE]


def test_an_exception_in_the_clause_that_set_the_label_gives_its_note() -> None:
    assert _notes((C1,), (C1,), {C1: WITH_EXCEPTION}) == [EXCEPTION_NOTE]


def test_both_notes_can_show_together() -> None:
    assert _notes((C1, C2), (C1,), {C1: WITH_EXCEPTION, C2: PLAIN}) == [ONE_NOTE, EXCEPTION_NOTE]


def test_no_note_when_every_clause_has_a_level_and_none_has_an_exception() -> None:
    assert _notes((C1, C2), (C1, C2), {C1: PLAIN, C2: PLAIN}) == []


def test_no_clause_note_when_no_clause_was_judged() -> None:
    assert _notes((C1, C2), (), {C1: PLAIN, C2: PLAIN}) == []


def test_an_exception_in_an_unjudged_clause_gives_no_note() -> None:
    assert _notes((C1, C2), (C1,), {C1: PLAIN, C2: WITH_EXCEPTION}) == [ONE_NOTE]


def test_a_position_with_nothing_found_gives_no_note() -> None:
    match = NothingFound(position_id=PositionId("1"), searches=())
    assert _notes((), (), {}, match=match) == []


def test_a_clause_with_no_number_is_named_as_such() -> None:
    parts = _panel_parts((C1, C2), (C1,), {C1: PLAIN, C2: PLAIN}, numbers={C1: None, C2: None})
    assert [part.text for part in parts if part.part is PanelPart.NOTE] == [
        "A clause with no number also matched, but didn't set this label. Read it: "
        "an exception can change the result."
    ]


def test_a_note_is_code_text() -> None:
    notes = [
        part
        for part in _panel_parts((C1, C2), (C1,), {C1: WITH_EXCEPTION, C2: PLAIN})
        if part.part is PanelPart.NOTE
    ]
    assert len(notes) == 2
    assert all(part.written_by is WrittenBy.CODE for part in notes)


def test_a_clause_that_holds_the_quote_gets_no_not_judged_note() -> None:
    notes = _notes((C1, C2), (C1, C2), {C1: PLAIN, C2: PLAIN})
    assert notes == []


def test_a_clause_with_the_quote_keeps_its_exception_note() -> None:
    alone = _notes((C2,), (C2,), {C2: WITH_EXCEPTION})
    assert len(alone) == 1
    assert _notes((C1, C2), (C1, C2), {C1: PLAIN, C2: WITH_EXCEPTION}) == alone
