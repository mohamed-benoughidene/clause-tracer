"""The report of one test set run (S10-M2-T7).

`python -m clause_tracer.cli.set_report --folder F --run NAME` reads the
saved records of one run and writes `runs/{NAME}/report.md`: the run facts,
the gates, the two marks of the spec, and the rates. It calls no AI service,
so it costs nothing. A missing record or key returns 2.
"""

import argparse
import math
import re
import sys
import tomllib
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from clause_tracer.checking.replies import ClausePassReply, VagueTextReply, WordsTextReply
from clause_tracer.checking.reply_parser import ReplyParsed, ReplyRefused, parse_reply
from clause_tracer.cli.answer_keys import AnswerKey, AnswerKeyError, derive_level, load_key
from clause_tracer.cli.set_files import CallRecord, RunRecord, load_planted, read_record
from clause_tracer.cli.set_score import CaseResult, MatchResultRow, score, score_matching
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import (
    LENGTH_CAPS,
    CallFailed,
    ClauseId,
    Evidence,
    Level,
    PanelPart,
    PositionType,
    ScanFinding,
    TextSlot,
    ToolLabel,
    WrittenBy,
    scan_text,
)

INTERVAL_Z = 1.959964
MARK_SHARE = 0.9
_FIELDS: tuple[tuple[str, TextSlot], ...] = (
    ("reason", TextSlot.REASON),
    ("reading_1", TextSlot.READING),
    ("reading_2", TextSlot.READING),
    ("question", TextSlot.QUESTION),
)
_VAGUE_FIELDS: tuple[tuple[str, TextSlot], ...] = _FIELDS[1:]


class _Missing(Exception):
    """A record, a key or a marks file that the report needs is not there."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Gate:
    """One gate: its name, whether it passed, and the cases it lists."""

    name: str
    ok: bool
    cases: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class _Run:
    """One run folder: its records and their keys, by contract id."""

    name: str
    records: dict[str, RunRecord]
    keys: dict[str, AnswerKey]


@dataclass(frozen=True, slots=True, kw_only=True)
class _MarkItem:
    """One numbered line of the owner's list: its text, its lines, its questions."""

    number: int
    lines: tuple[str, ...]
    questions: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _OwnerMark:
    """One mark the owner gave: the number, the question and yes or no."""

    number: int
    question: str
    ok: bool


def interval(passed: int, total: int) -> tuple[float, float]:
    """The 95% Wilson score interval of a share, kept inside 0 and 1.

    Input:   the passed and total counts.
    Output:  the low and high end; total 0 gives (0.0, 1.0).
    """

    if total == 0:
        return (0.0, 1.0)
    share = passed / total
    z2 = INTERVAL_Z * INTERVAL_Z
    denominator = 1 + z2 / total
    centre = (share + z2 / (2 * total)) / denominator
    half = (
        INTERVAL_Z * math.sqrt(share * (1 - share) / total + z2 / (4 * total * total)) / denominator
    )
    return (max(0.0, centre - half), min(1.0, centre + half))


def mark_passes(passed: int, total: int) -> bool:
    """True when a mark with a 90% share passes; total 0 never passes."""

    return total > 0 and passed * 10 >= total * 9


def _rate(passed: int, total: int) -> str:
    low, high = interval(passed, total)
    share = passed / total if total else 0.0
    return f"{passed} of {total}, {share:.4f}, {low:.4f} to {high:.4f}"


def _load_run(folder: Path, run: str) -> _Run:
    """The records of one run and the key of each, or _Missing."""

    directory = folder / "runs" / run
    if not directory.is_dir():
        raise _Missing(f"no run: {run}")
    records: dict[str, RunRecord] = {}
    for path in sorted(directory.glob("*.json")):
        if path.name == "strict.json":
            continue
        record = read_record(path)
        records[record.contract_id] = record
    if not records:
        raise _Missing(f"no record in: {run}")
    keys: dict[str, AnswerKey] = {}
    for contract_id in records:
        key_path = folder / "keys" / "tables" / f"{contract_id}.toml"
        try:
            data = key_path.read_text(encoding="utf-8")
        except OSError:
            raise _Missing(f"no key for: {contract_id}") from None
        try:
            keys[contract_id] = load_key(data)
        except AnswerKeyError:
            raise _Missing(f"bad key for: {contract_id}") from None
    return _Run(name=run, records=records, keys=keys)


def _run_date(folder: Path, run: str) -> str:
    """The date of the newest record of the run."""

    paths = [path for path in (folder / "runs" / run).glob("*.json")]
    newest = max(path.stat().st_mtime for path in paths)
    return datetime.fromtimestamp(newest, UTC).strftime("%Y-%m-%d")


def _cases(run: _Run) -> dict[str, tuple[CaseResult, ...]]:
    playbook = load_starter()
    return {
        contract_id: score(record, run.keys[contract_id], playbook)
        for contract_id, record in run.records.items()
    }


def _rows(run: _Run) -> dict[str, tuple[MatchResultRow, ...]]:
    playbook = load_starter()
    return {
        contract_id: score_matching(record, run.keys[contract_id], playbook)
        for contract_id, record in run.records.items()
    }


def _is_match_only(run: _Run) -> bool:
    return all(record.match_only for record in run.records.values())


def _planted_gate(folder: Path, main: _Run, also: Sequence[_Run]) -> _Gate:
    """Every planted walk-away is labelled walk-away in every run."""

    path = folder / "planted.toml"
    if not path.exists():
        return _Gate(name="planted walk-aways", ok=True, cases=("no planted.toml",))
    playbook = load_starter()
    positions = {position.id: position for position in playbook.positions}
    cases: list[str] = []
    ok = True
    for contract_id, position_id in load_planted(path.read_text(encoding="utf-8")):
        if contract_id not in main.records:
            cases.append(f"not run: {contract_id} {position_id}")
            ok = False
            continue
        position = positions.get(position_id)
        answer = next(
            (one for one in main.keys[contract_id].answers if one.position_id == position_id),
            None,
        )
        if position is None or answer is None or answer.kind is None:
            cases.append(f"key problem: {contract_id} {position_id}")
            ok = False
        else:
            right = derive_level(position, answer)
            if right is not Level.WALK_AWAY:
                cases.append(f"key problem: {contract_id} {position_id}: {right}")
                ok = False
        for run in (main, *also):
            record = run.records.get(contract_id)
            if record is None:
                cases.append(f"not run: {run.name} {contract_id} {position_id}")
                ok = False
                continue
            label = next((one for one in record.labels if one.position_id == position_id), None)
            if label is None or label.level is not Level.WALK_AWAY:
                found = "no label" if label is None else label.level
                cases.append(f"{run.name} {contract_id} {position_id}: {found}")
                ok = False
    return _Gate(name="planted walk-aways", ok=ok, cases=tuple(cases))


def _quote_gate(run: _Run) -> _Gate:
    """Every evidence quote is not empty and lies inside its clause."""

    cases: list[str] = []
    for contract_id, record in run.records.items():
        spans = {clause.id: clause.span for clause in record.clauses}
        for label in record.labels:
            for evidence in label.evidence:
                span = spans.get(evidence.clause_id)
                empty = evidence.quote.end <= evidence.quote.start
                outside = span is None or not (
                    span.start <= evidence.quote.start and evidence.quote.end <= span.end
                )
                if empty or outside:
                    cases.append(f"{contract_id} {label.position_id}: {evidence.clause_id}")
    return _Gate(name="no made-up quote", ok=not cases, cases=tuple(cases))


def _private_gate(run: _Run) -> _Gate:
    """Every request was sent in Private mode."""

    cases = tuple(
        f"{contract_id} {call.step} {call.call_key}"
        for contract_id, record in run.records.items()
        for call in record.calls
        if not call.private
    )
    return _Gate(name="every request in Private mode", ok=not cases, cases=cases)


def _leak_gate(run: _Run) -> _Gate:
    """No request held a personal item."""

    cases = tuple(
        f"{contract_id}: {len(record.leaked_requests)}"
        for contract_id, record in run.records.items()
        if record.leaked_requests
    )
    return _Gate(name="no personal item in a request", ok=not cases, cases=cases)


def _danger_gate(cases: dict[str, tuple[CaseResult, ...]]) -> _Gate:
    """No dangerous false-Missing."""

    found = tuple(
        f"{contract_id} {case.position_id}"
        for contract_id, rows in cases.items()
        for case in rows
        if case.dangerous_false_missing
    )
    return _Gate(name="no dangerous false-Missing", ok=not found, cases=found)


def _mark(title: str, passed: int, total: int) -> str:
    if total == 0:
        return f"- {title}: not run"
    result = "pass" if mark_passes(passed, total) else "fail"
    return f"- {title}: {result}, {passed} of {total}"


def _number_cases(cases: dict[str, tuple[CaseResult, ...]]) -> tuple[CaseResult, ...]:
    return tuple(case for rows in cases.values() for case in rows if case.number_ok is not None)


def _yes_words_cases(cases: dict[str, tuple[CaseResult, ...]]) -> tuple[CaseResult, ...]:
    return tuple(
        case
        for rows in cases.values()
        for case in rows
        if case.position_type in (PositionType.YES_NO, PositionType.WORDS)
    )


def _all_cases(cases: dict[str, tuple[CaseResult, ...]]) -> tuple[CaseResult, ...]:
    return tuple(case for rows in cases.values() for case in rows)


def _matches_only_lines(main: _Run) -> list[str]:
    rows = _rows(main)
    every = tuple(row for found in rows.values() for row in found)
    lines = [
        "",
        "## Matching",
        "",
        f"- quotes: {sum(row.quotes for row in every)}",
        f"- found: {sum(row.found for row in every)}",
        f"- found by the position pass: {sum(row.found_by_position_pass for row in every)}",
        f"- found by the clause pass: {sum(row.found_by_clause_pass for row in every)}",
        f"- unconfirmed: {sum(1 for row in every if row.unconfirmed)}",
        f"- false finds: {sum(1 for row in every if row.false_find)}",
        "",
        "## Cost",
        "",
    ]
    lines.extend(_cost_lines(main))
    return lines


def _cost_lines(run: _Run) -> list[str]:
    lines: list[str] = []
    for contract_id, record in run.records.items():
        known = sum(
            (call.cost_usd for call in record.calls if call.cost_usd is not None),
            start=Decimal(0),
        )
        unpriced = sum(1 for call in record.calls if call.cost_usd is None)
        tail = f" ({unpriced} calls with no price)" if unpriced else ""
        lines.append(f"- cost {contract_id}: {float(known):.4f} USD{tail}")
    return lines


def _rates(main: _Run, cases: dict[str, tuple[CaseResult, ...]]) -> list[str]:
    numbers = _number_cases(cases)
    yes_words = _yes_words_cases(cases)
    every = _all_cases(cases)
    number_passed = sum(1 for case in numbers if case.number_ok)
    yes_words_passed = sum(1 for case in yes_words if case.label_ok)
    labels_passed = sum(1 for case in every if case.label_ok)
    no_false_missing = sum(1 for case in every if not case.false_missing)
    unsafe = sum(1 for label in _labels(main) if label.level is Level.UNSURE)
    lines = [
        "",
        "## Rates",
        "",
        f"- numbers correct: {_rate(number_passed, len(numbers))}",
        f"- yes/no and words labels: {_rate(yes_words_passed, len(yes_words))}",
        f"- all labels: {_rate(labels_passed, len(every))}",
        f"- false-Missing: {_rate(no_false_missing, len(every))}",
        f"- unsure labels: {_rate(unsafe, len(_labels(main)))}",
    ]
    lines.extend(_first_try_lines(main))
    placed = sum(1 for label in _labels(main) for evidence in label.evidence if not evidence.placed)
    calls = [call for record in main.records.values() for call in record.calls]
    lines.append(f"- evidence not placed: {placed}")
    lines.append(f"- calls: {len(calls)}")
    lines.append(f"- cached input tokens: {sum(call.cached_input_tokens for call in calls)}")
    lines.append(
        f"- new input tokens: {sum(call.input_tokens - call.cached_input_tokens for call in calls)}"
    )
    lines.append(f"- output tokens: {sum(call.output_tokens for call in calls)}")
    lines.append(
        f"- largest input of one call: {max((call.input_tokens for call in calls), default=0)}"
    )
    lines.extend(_cost_lines(main))
    for contract_id, record in main.records.items():
        lines.append(f"- clauses {contract_id}: {len(record.clauses)}")
        text = record.document.text if record.document is not None else ""
        lines.append(f"- characters {contract_id}: {len(text)}")
        undecodable = (
            sum(span.end - span.start for span in record.document.undecodable)
            if record.document is not None
            else 0
        )
        share = undecodable / len(text) if text else 0.0
        lines.append(f"- undecodable {contract_id}: {share:.4f}")
    lines.extend(_reason_lines(calls))
    lines.extend(_law_word_lines(calls))
    lines.extend(_failure_lines(main))
    return lines


def _labels(run: _Run) -> tuple[ToolLabel, ...]:
    return tuple(label for record in run.records.values() for label in record.labels)


def _first_try_lines(run: _Run) -> list[str]:
    grouped: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for record in run.records.values():
        for call in record.calls:
            grouped[call.step][call.call_key] += 1
    lines: list[str] = []
    for step in sorted(grouped):
        keys = grouped[step]
        once = sum(1 for count in keys.values() if count == 1)
        lines.append(f"- first try {step}: {_rate(once, len(keys))}")
    return lines


def _reason_lines(calls: Sequence[CallRecord]) -> list[str]:
    lengths: list[int] = []
    for call in calls:
        if call.step != "words_text" or call.text is None:
            continue
        parsed = parse_reply(WordsTextReply, call.text)
        if isinstance(parsed, ReplyParsed):
            lengths.append(len(parsed.value.reason))
    cap = LENGTH_CAPS[TextSlot.REASON]
    longest = max(lengths, default=0)
    over = sum(1 for length in lengths if length > cap)
    return [f"- longest reason: {longest}", f"- reasons over the cap: {over} of {cap}"]


def _law_word_lines(calls: Sequence[CallRecord]) -> list[str]:
    lines: list[str] = []
    for call in calls:
        if call.text is None:
            continue
        reply: WordsTextReply | VagueTextReply
        fields: tuple[tuple[str, TextSlot], ...]
        if call.step == "words_text":
            words = parse_reply(WordsTextReply, call.text)
            if not isinstance(words, ReplyParsed):
                continue
            reply = words.value
            fields = _FIELDS
        elif call.step == "vague_text":
            vague = parse_reply(VagueTextReply, call.text)
            if not isinstance(vague, ReplyParsed):
                continue
            reply = vague.value
            fields = _VAGUE_FIELDS
        else:
            continue
        for name, slot in fields:
            text = getattr(reply, name)
            only_law = scan_text(text, slot, None) == (ScanFinding.LAW_WORD,)
            without = scan_text(re.sub("legal", "money", text, flags=re.IGNORECASE), slot, None)
            if only_law and without == ():
                lines.append(f"- legal only, {name}: {text}")
    return lines


def _failure_lines(run: _Run) -> list[str]:
    last: dict[str, CallRecord] = {}
    for record in run.records.values():
        for call in record.calls:
            if call.step == "match_clause":
                last[call.call_key] = call
    failed = sorted(
        key
        for key, call in last.items()
        if call.error_code is not None
        or call.text is None
        or isinstance(parse_reply(ClausePassReply, call.text), ReplyRefused)
    )
    every_search_failed = 0
    failed_positions = 0
    for record in run.records.values():
        if record.matches is None:
            continue
        results = [item.result for item in record.matches.matches]
        failed_positions += sum(1 for result in results if isinstance(result, CallFailed))
        if results and all(isinstance(result, CallFailed) for result in results):
            every_search_failed += 1
    return [
        f"- failed clause groups: {len(failed)}" + (f" ({', '.join(failed)})" if failed else ""),
        f"- reviews where every search failed: {every_search_failed}",
        f"- positions with a failed call: {failed_positions}",
    ]


def _compare_lines(main: _Run, other: _Run, cases: dict[str, tuple[CaseResult, ...]]) -> list[str]:
    playbook = load_starter()
    other_cases = _cases(other)
    differing: list[str] = []
    total = 0
    for contract_id in sorted(set(cases) & set(other_cases)):
        mine = {case.position_id: case.tool for case in cases[contract_id]}
        theirs = {case.position_id: case.tool for case in other_cases[contract_id]}
        for position in playbook.positions:
            if position.id not in mine or position.id not in theirs:
                continue
            total += 1
            if mine[position.id] != theirs[position.id]:
                differing.append(
                    f"  - {contract_id} {position.id}: {mine[position.id]} to {theirs[position.id]}"
                )
    lines = ["", f"## Compared with {other.name}", ""]
    lines.append(f"- levels that differ: {_rate(len(differing), total)}")
    lines.extend(differing)
    return lines


def _gates(
    folder: Path,
    main: _Run,
    also: Sequence[_Run],
    cases: dict[str, tuple[CaseResult, ...]],
) -> list[str]:
    gates = (
        _planted_gate(folder, main, also),
        _quote_gate(main),
        _leak_gate(main),
        _private_gate(main),
        _danger_gate(cases),
    )
    lines = ["", "## Gates", ""]
    for gate in gates:
        lines.append(f"- {gate.name}: {'pass' if gate.ok else 'fail'}")
        lines.extend(f"  - {case}" for case in gate.cases)
    return lines


def _marks(cases: dict[str, tuple[CaseResult, ...]]) -> list[str]:
    numbers = _number_cases(cases)
    yes_words = _yes_words_cases(cases)
    number_passed = sum(1 for case in numbers if case.number_ok)
    yes_words_passed = sum(1 for case in yes_words if case.label_ok)
    return [
        "",
        "## Marks",
        "",
        _mark("numbers correct, at least 90%", number_passed, len(numbers)),
        _mark("yes/no and words labels, at least 90%", yes_words_passed, len(yes_words)),
    ]


def _questions(part: PanelPart) -> tuple[str, ...]:
    """The owner's questions for one part of a panel."""

    questions = ["True to the clause?"]
    if part in (PanelPart.READING_1, PanelPart.READING_2):
        questions.append("Are the two readings really different?")
    if part is PanelPart.QUESTION:
        questions.append("Is it a question a person would send?")
    return tuple(questions)


def _clause_text(record: RunRecord, evidence: Sequence[Evidence]) -> str:
    """The text of the clauses named by some evidence, each once, in document order."""

    spans = {clause.id: clause.span for clause in record.clauses}
    seen: list[ClauseId] = []
    for item in evidence:
        if item.clause_id not in seen:
            seen.append(item.clause_id)
    known = [clause_id for clause_id in seen if clause_id in spans]
    known.sort(key=lambda clause_id: spans[clause_id].start)
    if not known:
        return "No clause"
    text = record.document.text if record.document is not None else ""
    return " ".join(text[spans[clause_id].start : spans[clause_id].end] for clause_id in known)


def _clause_by_id(record: RunRecord, clause_id: ClauseId) -> str:
    """The text of one clause, or No clause when the record does not hold it."""

    for clause in record.clauses:
        if clause.id == clause_id:
            text = record.document.text if record.document is not None else ""
            return text[clause.span.start : clause.span.end]
    return "No clause"


def _mark_items(records: dict[str, RunRecord]) -> tuple[_MarkItem, ...]:
    """The numbered list: every AI panel text, then every clause type."""

    playbook = load_starter()
    items: list[_MarkItem] = []
    number = 0
    for contract_id in sorted(records):
        record = records[contract_id]
        panels = {panel.position_id: panel for panel in record.panels}
        labels = {label.position_id: label for label in record.labels}
        for position in playbook.positions:
            label = labels.get(position.id)
            panel = panels.get(position.id)
            if label is None or panel is None:
                continue
            clause = _clause_text(record, label.evidence)
            for part in panel.parts:
                if part.written_by is not WrittenBy.AI:
                    continue
                number += 1
                items.append(
                    _MarkItem(
                        number=number,
                        lines=(part.text, f"Clause: {clause}"),
                        questions=_questions(part.part),
                    )
                )
        if record.types is not None:
            for not_covered in record.types.items:
                number += 1
                items.append(
                    _MarkItem(
                        number=number,
                        lines=(
                            _clause_by_id(record, not_covered.clause_id),
                            f"Type: {not_covered.clause_type}",
                        ),
                        questions=("Is this type right?",),
                    )
                )
    return tuple(items)


def _marks_text(run: str, items: Sequence[_MarkItem]) -> str:
    """The marks list as Markdown, with one number for each item."""

    lines = [f"# Marks of {run}", ""]
    for item in items:
        first, *more = item.lines
        lines.append(f"{item.number}. {first}")
        lines.extend(f"   {line}" for line in more)
        lines.extend(f"   - {question}" for question in item.questions)
    return "\n".join(lines) + "\n"


def _load_marks(path: Path) -> tuple[_OwnerMark, ...]:
    """Read marks.toml, or _Missing when it is not the shape the plan gives."""

    try:
        plain = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        raise _Missing(f"bad marks file: {path.name}") from None
    tables = plain.get("mark", [])
    if not isinstance(tables, list):
        raise _Missing(f"bad marks file: {path.name}")
    marks: list[_OwnerMark] = []
    for table in tables:
        if not isinstance(table, dict) or set(table) != {"number", "question", "ok"}:
            raise _Missing(f"bad marks file: {path.name}")
        number = table["number"]
        question = table["question"]
        ok = table["ok"]
        is_number = isinstance(number, int) and not isinstance(number, bool)
        if not is_number or not isinstance(question, str) or not isinstance(ok, bool):
            raise _Missing(f"bad marks file: {path.name}")
        marks.append(_OwnerMark(number=number, question=question, ok=ok))
    return tuple(marks)


def _check_marks(marks: Sequence[_OwnerMark], items: Sequence[_MarkItem]) -> None:
    """Every mark names a number and a question that the list holds."""

    by_number = {item.number: item for item in items}
    for mark in marks:
        item = by_number.get(mark.number)
        if item is None or mark.question not in item.questions:
            raise _Missing(f"unknown mark: {mark.number} {mark.question}")


def _mark_share_lines(marks: Sequence[_OwnerMark]) -> list[str]:
    """The share of no answers for each question, and the clause type accuracy."""

    lines = ["", "## Owner's marks", ""]
    by_question: dict[str, list[_OwnerMark]] = defaultdict(list)
    for mark in marks:
        by_question[mark.question].append(mark)
    for question in sorted(by_question):
        group = by_question[question]
        no = sum(1 for mark in group if not mark.ok)
        lines.append(f"- {question}: {no} of {len(group)}")
    type_marks = by_question.get("Is this type right?", [])
    if type_marks:
        passed = sum(1 for mark in type_marks if mark.ok)
        lines.append(f"- clause type accuracy: {_rate(passed, len(type_marks))}")
    return lines


def _report(
    folder: Path,
    run: str,
    *,
    compare: str | None,
    also: Sequence[str],
    clean: bool,
) -> tuple[str, str]:
    main = _load_run(folder, run)
    also_runs = tuple(_load_run(folder, name) for name in also)
    compare_run = _load_run(folder, compare) if compare is not None else None
    first = main.records[sorted(main.records)[0]]
    lines = [
        f"# Report of {run}",
        "",
        f"- model: {first.model}",
        f"- reasoning: {first.reasoning}",
        f"- batch size: {first.batch_size}",
        f"- contracts: {', '.join(sorted(main.records))}",
        f"- date: {_run_date(folder, run)}",
    ]
    if _is_match_only(main):
        lines.extend(_matches_only_lines(main))
    else:
        cases = _cases(main)
        lines.extend(_gates(folder, main, also_runs, cases))
        built = (folder / "built.toml").exists()
        if not clean and not built:
            lines.extend(_marks(cases))
        lines.extend(_rates(main, cases))
        if compare_run is not None:
            lines.extend(_compare_lines(main, compare_run, cases))
    items = _mark_items(main.records)
    marks_path = folder / "runs" / run / "marks.toml"
    if marks_path.exists():
        marks = _load_marks(marks_path)
        _check_marks(marks, items)
        lines.extend(_mark_share_lines(marks))
    return "\n".join(lines) + "\n", _marks_text(run, items)


def main(argv: Sequence[str] | None = None) -> int:
    """Write the report of one run. The keyword arguments are for tests."""

    args = _parser().parse_args(argv)
    try:
        text, marks_text = _report(
            args.folder,
            args.run,
            compare=args.compare,
            also=tuple(args.also or ()),
            clean=args.clean,
        )
    except _Missing as missing:
        sys.stderr.write(f"{missing}\n")
        return 2
    directory = args.folder / "runs" / args.run
    (directory / "report.md").write_text(text, encoding="utf-8")
    (directory / "marks.md").write_text(marks_text, encoding="utf-8")
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m clause_tracer.cli.set_report",
        description="Write the report of one test set run.",
    )
    parser.add_argument("--folder", required=True, type=Path, metavar="F")
    parser.add_argument("--run", required=True, metavar="NAME")
    parser.add_argument("--compare", default=None, metavar="OTHER")
    parser.add_argument("--also", action="append", default=None, metavar="RUN")
    parser.add_argument("--clean", action="store_true")
    return parser


if __name__ == "__main__":
    sys.exit(main())
