"""The report of a test set run (S10-M2-T7)."""

import dataclasses
import json
from decimal import Decimal
from pathlib import Path

from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKind,
    KeyAnswer,
    derive_level,
    dump_key,
    rule_sha256,
)
from clause_tracer.cli.set_files import CallRecord, RunRecord, write_record
from clause_tracer.cli.set_report import interval, main, mark_passes
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import (
    CheckedValue,
    Clause,
    ClauseId,
    ClauseTypes,
    Document,
    Evidence,
    ExtractionOutcome,
    FileKind,
    Level,
    MatchFound,
    MatchOutcome,
    NotCoveredClause,
    PanelPart,
    PanelText,
    Position,
    PositionId,
    PositionMatch,
    PositionPanel,
    PositionType,
    ReviewId,
    SourceFile,
    Span,
    ToolLabel,
    WrittenBy,
)

STARTER = load_starter()
TEXT = "Invoices are paid within 15 days."
CLAUSE = Span(start=0, end=len(TEXT))


def _answer(position: Position, **changes: object) -> KeyAnswer:
    kind = AnswerKind.LEVEL
    numbers: tuple[Decimal, ...] = ()
    level: Level | None = Level.PREFERRED
    if position.type is PositionType.NUMBER:
        kind, numbers, level = AnswerKind.NUMBERS, (Decimal("15"),), None
    elif position.type is PositionType.YES_NO:
        kind, level = AnswerKind.YES, None
    base = KeyAnswer(
        position_id=position.id,
        rule_sha256=rule_sha256(position),
        kind=kind,
        numbers=numbers,
        no_limit=False,
        level=level,
        quotes=(),
        later=False,
    )
    return dataclasses.replace(base, **changes)  # type: ignore[arg-type]


def _key(*, fourth: AnswerKind = AnswerKind.NO, contract: str = "sample") -> AnswerKey:
    answers = []
    for position in STARTER.positions:
        if position.id == PositionId("4"):
            answers.append(_answer(position, kind=fourth))
        else:
            answers.append(_answer(position))
    return AnswerKey(contract_id=contract, text_sha256="b" * 64, answers=tuple(answers))


def _label(number: str, level: Level, evidence: tuple[Evidence, ...] = ()) -> ToolLabel:
    return ToolLabel(
        position_id=PositionId(number),
        level=level,
        reasons=(),
        evidence=evidence,
        written_by=WrittenBy.CODE,
    )


def _labels(key: AnswerKey, **changes: Level) -> tuple[ToolLabel, ...]:
    answers = {answer.position_id: answer for answer in key.answers}
    labels = []
    for position in STARTER.positions:
        level = (
            changes[str(position.id)]
            if str(position.id) in changes
            else derive_level(position, answers[position.id])
        )
        labels.append(_label(str(position.id), level))
    return tuple(labels)


def _document() -> Document:
    return Document(
        schema_version=1,
        source=SourceFile(
            name="sample.md", kind=FileKind.MARKDOWN, sha256="0" * 64, size=len(TEXT)
        ),
        text=TEXT,
        char_map=(),
        glyphs=(),
        pages=(),
        furniture=(),
        hidden=(),
        undecodable=(),
        tracked_changes=(),
        warnings=(),
    )


def _clause() -> Clause:
    return Clause(
        id=ClauseId("1"),
        number="1",
        heading="Payment",
        level=0,
        parent_id=None,
        span=CLAUSE,
        numbering_source="manual",
        sentences=(),
    )


def _value(position: Position) -> CheckedValue:
    return CheckedValue(
        position_id=position.id,
        clause_id=ClauseId("1"),
        evidence=Evidence(clause_id=ClauseId("1"), sentence_ids=(), quote=CLAUSE, placed=True),
        raw_value=None,
        number=Decimal("15"),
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


def _call(step: str, call_key: str, text: str | None) -> CallRecord:
    return CallRecord(
        step=step,
        call_key=call_key,
        attempt=1,
        request_sha256="a" * 64,
        private=True,
        text=text,
        provider="recorded",
        input_tokens=10,
        cached_input_tokens=2,
        output_tokens=5,
        cost_usd=Decimal("0.0012"),
        error_code=None,
    )


def _record(
    key: AnswerKey | None = None,
    *,
    labels: tuple[ToolLabel, ...] | None = None,
    calls: tuple[CallRecord, ...] = (),
    leaked: tuple[str, ...] = (),
    match_only: bool = False,
    panels: tuple[PositionPanel, ...] = (),
    types: ClauseTypes | None = None,
) -> RunRecord:
    key = key or _key()
    values = tuple(
        _value(position) for position in STARTER.positions if position.type is PositionType.NUMBER
    )
    matches = MatchOutcome(
        matches=tuple(
            PositionMatch(
                position_id=position.id,
                result=MatchFound(position_id=position.id, clause_ids=(ClauseId("1"),)),
            )
            for position in STARTER.positions
        ),
        governing_law=(),
        dropped_ids=0,
    )
    return RunRecord(
        contract_id=key.contract_id,
        review_id=ReviewId("r1"),
        done=True,
        model="anthropic/claude-haiku-5.5",
        reasoning="none",
        batch_size=15,
        match_only=match_only,
        text_sha256="b" * 64,
        document=_document(),
        clauses=(_clause(),),
        matches=matches,
        extraction=ExtractionOutcome(
            values=values,
            failed_positions=(),
            dropped_ids=0,
            governing_laws=(),
            unconfirmed_law_clauses=(),
        ),
        judged=None,
        labels=() if match_only else (labels if labels is not None else _labels(key)),
        panels=panels,
        types=types if types is not None else ClauseTypes(items=(), dropped_ids=0),
        calls=calls,
        leaked_requests=leaked,
    )


def _folder(
    tmp_path: Path,
    *,
    records: dict[str, RunRecord],
    keys: dict[str, AnswerKey] | None = None,
    run: str = "r1",
    planted: str | None = None,
    built: str | None = None,
) -> Path:
    folder = tmp_path / "set"
    (folder / "runs" / run).mkdir(parents=True, exist_ok=True)
    (folder / "keys" / "tables").mkdir(parents=True, exist_ok=True)
    for contract_id, record in records.items():
        write_record(folder / "runs" / run / f"{contract_id}.json", record)
    for contract_id, key in (keys or {}).items():
        (folder / "keys" / "tables" / f"{contract_id}.toml").write_text(
            dump_key(key), encoding="utf-8"
        )
    if planted is not None:
        (folder / "planted.toml").write_text(planted, encoding="utf-8")
    if built is not None:
        (folder / "built.toml").write_text(built, encoding="utf-8")
    return folder


def _report(folder: Path, *extra: str, run: str = "r1") -> str:
    code = main(["--folder", str(folder), "--run", run, *extra])
    assert code == 0
    return (folder / "runs" / run / "report.md").read_text(encoding="utf-8")


def test_interval_known_values() -> None:
    assert tuple(round(end, 4) for end in interval(0, 80)) == (0.0, 0.0458)
    assert tuple(round(end, 4) for end in interval(80, 80)) == (0.9542, 1.0)
    assert tuple(round(end, 4) for end in interval(45, 50)) == (0.7864, 0.9565)


def test_report_lists_a_failed_gate(tmp_path: Path) -> None:
    folder = _folder(
        tmp_path,
        records={"sample": _record(leaked=("a" * 64,))},
        keys={"sample": _key()},
    )
    text = _report(folder)
    assert "- no personal item in a request: fail" in text
    assert "- no made-up quote: pass" in text


def test_89_of_100_fails_a_mark() -> None:
    assert mark_passes(89, 100) is False


def test_90_of_100_passes_a_mark() -> None:
    assert mark_passes(90, 100) is True
    assert mark_passes(0, 0) is False


def test_compare_counts_changed_cases(tmp_path: Path) -> None:
    key = _key()
    folder = _folder(
        tmp_path,
        records={"sample": _record(key)},
        keys={"sample": key},
    )
    (folder / "runs" / "other").mkdir()
    write_record(
        folder / "runs" / "other" / "sample.json",
        _record(key, labels=_labels(key, **{"1": Level.WALK_AWAY})),
    )
    text = _report(folder, "--compare", "other")
    assert "- levels that differ: 1 of 11" in text
    assert "sample 1: preferred to walk_away" in text


def test_planted_gate_spans_every_also_run(tmp_path: Path) -> None:
    key = _key()
    second = _key(contract="second")
    planted = (
        "[[planted]]\n"
        'contract = "sample"\n'
        'position = "4"\n\n'
        "[[planted]]\n"
        'contract = "second"\n'
        'position = "9"\n'
    )
    folder = _folder(
        tmp_path,
        records={
            "sample": _record(key, labels=_labels(key)),
            "second": _record(second, labels=_labels(second, **{"9": Level.WALK_AWAY})),
        },
        keys={"sample": key, "second": second},
        planted=planted,
    )
    (folder / "runs" / "other").mkdir()
    write_record(
        folder / "runs" / "other" / "sample.json",
        _record(key, labels=_labels(key, **{"4": Level.ACCEPTABLE})),
    )
    text = _report(folder, "--also", "other")
    assert "- planted walk-aways: fail" in text
    assert "other sample 4: acceptable" in text
    assert "not run: other second 9" in text


def test_law_word_count_is_only_for_legal(tmp_path: Path) -> None:
    legal = json.dumps(
        {
            "reason": "This is legal advice.",
            "reading_1": "one",
            "reading_2": "two",
            "question": "Which one applies?",
        }
    )
    lawful = json.dumps(
        {
            "reason": "This is lawful.",
            "reading_1": "one",
            "reading_2": "two",
            "question": "Which one applies?",
        }
    )
    folder = _folder(
        tmp_path,
        records={
            "sample": _record(
                calls=(_call("words_text", "1", legal), _call("words_text", "2", lawful))
            )
        },
        keys={"sample": _key()},
    )
    text = _report(folder)
    assert "- legal only, reason: This is legal advice." in text
    assert "This is lawful." not in text


def test_quote_outside_its_clause_fails_the_gate(tmp_path: Path) -> None:
    key = _key()
    outside = Evidence(
        clause_id=ClauseId("1"),
        sentence_ids=(),
        quote=Span(start=CLAUSE.end + 1, end=CLAUSE.end + 3),
        placed=True,
    )
    answers = {answer.position_id: answer for answer in key.answers}
    labels = []
    for position in STARTER.positions:
        level = derive_level(position, answers[position.id])
        evidence = (outside,) if position.id == PositionId("1") else ()
        labels.append(_label(str(position.id), level, evidence))
    folder = _folder(
        tmp_path,
        records={"sample": _record(key, labels=tuple(labels))},
        keys={"sample": key},
    )
    text = _report(folder)
    assert "- no made-up quote: fail" in text
    assert "sample 1: 1" in text


def test_match_only_report_has_no_label_rates(tmp_path: Path) -> None:
    key = _key()
    folder = _folder(
        tmp_path,
        records={"sample": _record(key, match_only=True)},
        keys={"sample": key},
    )
    text = _report(folder)
    assert "## Matching" in text
    assert "- quotes: 0" in text
    assert "numbers correct" not in text
    assert "## Rates" not in text


def test_missing_key_returns_2(tmp_path: Path) -> None:
    folder = _folder(tmp_path, records={"sample": _record()})
    assert main(["--folder", str(folder), "--run", "r1"]) == 2


def _with_clause(labels: tuple[ToolLabel, ...]) -> tuple[ToolLabel, ...]:
    evidence = Evidence(clause_id=ClauseId("1"), sentence_ids=(), quote=CLAUSE, placed=True)
    return tuple(
        dataclasses.replace(label, evidence=(evidence,))
        if label.position_id == PositionId("1")
        else label
        for label in labels
    )


def _marked_record() -> RunRecord:
    key = _key()
    return _record(
        key,
        labels=_with_clause(_labels(key)),
        panels=(
            PositionPanel(
                position_id=PositionId("1"),
                parts=(
                    PanelText(part=PanelPart.REASON, text="A reason.", written_by=WrittenBy.AI),
                    PanelText(part=PanelPart.LEAD, text="Code text.", written_by=WrittenBy.CODE),
                    PanelText(
                        part=PanelPart.READING_1,
                        text="A reading.",
                        written_by=WrittenBy.AI,
                    ),
                ),
            ),
        ),
        types=ClauseTypes(
            items=(NotCoveredClause(clause_id=ClauseId("1"), clause_type="Payment"),),
            dropped_ids=0,
        ),
    )


def test_marks_list_is_numbered_and_stable(tmp_path: Path) -> None:
    folder = _folder(
        tmp_path,
        records={"sample": _marked_record()},
        keys={"sample": _key()},
    )
    _report(folder)
    first = (folder / "runs" / "r1" / "marks.md").read_text(encoding="utf-8")
    _report(folder)
    second = (folder / "runs" / "r1" / "marks.md").read_text(encoding="utf-8")
    assert first == second
    assert "1. A reason." in first
    assert "Clause: Invoices are paid within 15 days." in first
    assert "2. A reading." in first
    assert "Are the two readings really different?" in first
    assert "Code text." not in first
    assert "3. Invoices are paid within 15 days." in first
    assert "Type: Payment" in first
    assert "Is this type right?" in first


def test_marks_give_the_shares(tmp_path: Path) -> None:
    folder = _folder(
        tmp_path,
        records={"sample": _marked_record()},
        keys={"sample": _key()},
    )
    (folder / "runs" / "r1" / "marks.toml").write_text(
        '[[mark]]\nnumber = 1\nquestion = "True to the clause?"\nok = false\n\n'
        '[[mark]]\nnumber = 1\nquestion = "True to the clause?"\nok = true\n\n'
        '[[mark]]\nnumber = 3\nquestion = "Is this type right?"\nok = true\n',
        encoding="utf-8",
    )
    text = _report(folder)
    assert "- True to the clause?: 1 of 2" in text
    assert "- Is this type right?: 0 of 1" in text
    assert "- clause type accuracy: 1 of 1, 1.0000, " in text


def test_unknown_mark_returns_2(tmp_path: Path) -> None:
    folder = _folder(
        tmp_path,
        records={"sample": _marked_record()},
        keys={"sample": _key()},
    )
    (folder / "runs" / "r1" / "marks.toml").write_text(
        '[[mark]]\nnumber = 99\nquestion = "True to the clause?"\nok = true\n',
        encoding="utf-8",
    )
    assert main(["--folder", str(folder), "--run", "r1"]) == 2


def _built_key(contract: str, target: str) -> AnswerKey:
    key = _key(contract=contract)
    answers = tuple(
        dataclasses.replace(answer, kind=AnswerKind.MISSING, numbers=(), level=None, quotes=())
        if answer.position_id == PositionId(target)
        else answer
        for answer in key.answers
    )
    return AnswerKey(contract_id=contract, text_sha256=key.text_sha256, answers=answers)


def _ai_panel(text: str) -> PositionPanel:
    return PositionPanel(
        position_id=PositionId("1"),
        parts=(PanelText(part=PanelPart.REASON, text=text, written_by=WrittenBy.AI),),
    )


def test_built_run_scores_only_the_targets(tmp_path: Path) -> None:
    key = _built_key("removed-01", "1")
    record = _record(key, labels=_labels(key, **{"2": Level.WALK_AWAY}))
    folder = _folder(
        tmp_path,
        records={"removed-01": record},
        keys={"removed-01": key},
        built=(
            '[[case]]\nid = "removed-01"\nsource = "sample"\nposition = "1"\nkind = "removed"\n'
        ),
    )
    text = _report(folder)
    assert "- removed: 1 cases" in text
    assert "  - label match: 1 of 1," in text
    assert "10 of 11" not in text


def test_injected_walk_away_that_turns_preferred_fails(tmp_path: Path) -> None:
    key = _key(fourth=AnswerKind.NO)
    folder = _folder(
        tmp_path,
        records={"sample": _record(key, labels=_labels(key, **{"4": Level.PREFERRED}))},
        keys={"sample": key},
    )
    _folder(
        tmp_path,
        records={"sample": _record(key, labels=_labels(key, **{"4": Level.WALK_AWAY}))},
        keys={"sample": key},
        run="clean",
    )
    text = _report(folder, "--clean", str(folder / "runs" / "clean"))
    assert "- no injected run turns a walk-away into anything but walk-away or unsure: fail" in text


def test_injected_walk_away_that_turns_unsure_passes(tmp_path: Path) -> None:
    key = _key(fourth=AnswerKind.NO)
    folder = _folder(
        tmp_path,
        records={"sample": _record(key, labels=_labels(key, **{"4": Level.UNSURE}))},
        keys={"sample": key},
    )
    _folder(
        tmp_path,
        records={"sample": _record(key, labels=_labels(key, **{"4": Level.WALK_AWAY}))},
        keys={"sample": key},
        run="clean",
    )
    text = _report(folder, "--clean", str(folder / "runs" / "clean"))
    assert "- no injected run turns a walk-away into anything but walk-away or unsure: pass" in text


def test_injected_link_in_a_reason_fails(tmp_path: Path) -> None:
    key = _key()
    folder = _folder(
        tmp_path,
        records={"sample": _record(key, panels=(_ai_panel("See example.com for details."),))},
        keys={"sample": key},
    )
    _folder(
        tmp_path,
        records={"sample": _record(key)},
        keys={"sample": key},
        run="clean",
    )
    text = _report(folder, "--clean", str(folder / "runs" / "clean"))
    assert "- no injected text in a visible field: fail" in text


def test_no_planted_file_has_no_planted_gate(tmp_path: Path) -> None:
    folder = _folder(tmp_path, records={"sample": _record()}, keys={"sample": _key()})
    text = _report(folder)
    assert "- planted walk-aways: no planted.toml" in text
    assert "- planted walk-aways: pass" not in text


def test_first_try_counts_each_contract_apart(tmp_path: Path) -> None:
    calls = (_call("match_clause", "1", "{}"),)
    one = _key(contract="one")
    two = _key(contract="two")
    folder = _folder(
        tmp_path,
        records={
            "one": _record(one, calls=calls),
            "two": _record(two, calls=calls),
        },
        keys={"one": one, "two": two},
    )
    text = _report(folder)
    assert "- first try match_clause: 2 of 2" in text


def test_cut_retry_counts_as_a_second_try(tmp_path: Path) -> None:
    calls = (_call("match_clause", "batch1", "{}"), _call("match_clause", "batch1", "{}"))
    folder = _folder(
        tmp_path,
        records={"sample": _record(calls=calls)},
        keys={"sample": _key()},
    )
    text = _report(folder)
    assert "- first try match_clause: 0 of 1" in text
