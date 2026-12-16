"""The public sample as a test set, for the build tests (S10-M4-T1).

The end-to-end runner test in `tests/` imports it too, so it lives here and
not in a `conftest.py`. `sample_key` builds the owner's key of the sample
from the Spec 14.5 and stage 8 tables, and `sample_folder` writes one run
folder with the sample under each id.
"""

import hashlib
from decimal import Decimal
from pathlib import Path

import clause_tracer.ingest
from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKind,
    KeyAnswer,
    Quote,
    dump_key,
    rule_sha256,
)
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import Level, NumberRule, Position, WordsRule, YesNoRule
from clause_tracer.core.scans import NUMBER_PATTERN
from clause_tracer.core.tests.owner_tables import as_enum, as_str, load_table

ROOT = Path(__file__).resolve().parents[4]
SAMPLE = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
SPEC_TABLE = ROOT / "src" / "clause_tracer" / "core" / "tests" / "tables" / "spec_14_5.toml"
EVIDENCE_TABLE = ROOT / "tests" / "tables" / "stage8_evidence.toml"
PARTY = "Zebulon Quillfeather"


def _levels() -> dict[str, Level]:
    table = load_table(
        SPEC_TABLE,
        case_keys=frozenset({"id", "position", "level", "reasons", "written_by"}),
        required=frozenset({"id", "position", "level"}),
    )
    return {
        as_str(row["position"], "position"): as_enum(Level, row["level"], "level")
        for row in table.cases
    }


def _quotes() -> dict[str, str]:
    table = load_table(
        EVIDENCE_TABLE,
        case_keys=frozenset({"id", "kind", "position", "clause", "quote", "type", "place"}),
        required=frozenset({"id", "kind"}),
    )
    quotes: dict[str, str] = {}
    for row in table.cases:
        if row["kind"] != "position":
            continue
        quote = as_str(row["quote"], "quote")
        if quote:
            quotes[as_str(row["position"], "position")] = quote
    return quotes


def _answer(
    position: Position,
    kind: AnswerKind,
    *,
    numbers: tuple[Decimal, ...] = (),
    level: Level | None = None,
    quotes: tuple[Quote, ...] = (),
) -> KeyAnswer:
    return KeyAnswer(
        position_id=position.id,
        rule_sha256=rule_sha256(position),
        kind=kind,
        numbers=numbers,
        no_limit=False,
        level=level,
        quotes=quotes,
        later=False,
    )


def sample_key(text: str) -> AnswerKey:
    """The owner's key of the sample, with the values of Spec 14.5."""

    levels = _levels()
    quotes = _quotes()
    answers: list[KeyAnswer] = []
    for position in load_starter().positions:
        quote = quotes.get(position.id, "")
        start = text.find(quote) if quote else -1
        if start < 0:
            answers.append(_answer(position, AnswerKind.MISSING))
            continue
        spans = (Quote(start=start, end=start + len(quote), text=quote),)
        rule = position.rule
        if isinstance(rule, NumberRule):
            numbers = tuple(
                Decimal(found.group(0).replace(",", "")) for found in NUMBER_PATTERN.finditer(quote)
            )
            if numbers:
                answers.append(_answer(position, AnswerKind.NUMBERS, numbers=numbers, quotes=spans))
            else:
                answers.append(_answer(position, AnswerKind.MISSING))
        elif isinstance(rule, YesNoRule):
            kind = AnswerKind.YES if levels[position.id] == rule.yes_level else AnswerKind.NO
            answers.append(_answer(position, kind, quotes=spans))
        elif isinstance(rule, WordsRule):
            answers.append(
                _answer(position, AnswerKind.LEVEL, level=levels[position.id], quotes=spans)
            )
        else:
            raise AssertionError("a position has a known rule")
    return AnswerKey(
        contract_id="sample",
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        answers=tuple(answers),
    )


def sample_folder(tmp_path: Path, *, ids: tuple[str, ...] = ("sample",)) -> Path:
    """One run folder: the public sample under each id, with its key and parties."""

    folder = tmp_path / "set"
    (folder / "contracts").mkdir(parents=True)
    (folder / "keys" / "tables").mkdir(parents=True)
    (folder / "parties").mkdir()
    text = SAMPLE.read_text(encoding="utf-8")
    key = dump_key(sample_key(text))
    for one in ids:
        # Bytes, not write_text: on Windows write_text turns "\n" into "\r\n", and then
        # the contract no longer matches the hash in the key.
        (folder / "contracts" / f"{one}.txt").write_bytes(text.encode("utf-8"))
        (folder / "keys" / "tables" / f"{one}.toml").write_bytes(key.encode("utf-8"))
        (folder / "parties" / f"{one}.toml").write_bytes(f'your_name = "{PARTY}"\n'.encode())
    return folder
