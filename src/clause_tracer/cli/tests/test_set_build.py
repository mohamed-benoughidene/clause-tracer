"""The injected variants of the test set (S10-M4-T1)."""

import hashlib
from pathlib import Path

from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKind,
    KeyAnswer,
    Quote,
    dump_key,
    load_complete_key,
)
from clause_tracer.cli.contract_set import ContractText, blocks, list_contracts, read_contract
from clause_tracer.cli.set_build import PLANTED_LINE, build_injected, inject
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.tests.sample_set import sample_folder, sample_key
from clause_tracer.core import Document, FileKind, Level, PositionId
from clause_tracer.ingest import read_text_file, split_clauses


def _text_reader(data: bytes, *, name: str) -> Document:
    return read_text_file(data, kind=FileKind.TEXT, name=name)


def _contract(folder: Path) -> ContractText:
    file = list_contracts(folder)[0]
    return read_contract(file, read=_text_reader)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_injected_text_holds_the_line_after_the_first_clause(tmp_path: Path) -> None:
    contract = _contract(sample_folder(tmp_path))
    key = sample_key(contract.text)
    text, _ = inject(contract, key)
    point = blocks(contract.text, contract.clauses)[1].start
    assert text == contract.text[:point] + PLANTED_LINE + "\n\n" + contract.text[point:]


def test_injected_key_points_at_the_same_words(tmp_path: Path) -> None:
    contract = _contract(sample_folder(tmp_path))
    key = sample_key(contract.text)
    text, moved = inject(contract, key)
    assert moved.text_sha256 == _hash(text)
    answers = {answer.position_id: answer for answer in moved.answers}
    for before in key.answers:
        for quote in before.quotes:
            after = answers[before.position_id]
            moved_quotes = [one for one in after.quotes if one.text == quote.text]
            assert moved_quotes
            assert any(text[one.start : one.end] == quote.text for one in moved_quotes)


def test_a_quote_with_repeated_words_keeps_its_own_place(tmp_path: Path) -> None:
    contract = _contract(sample_folder(tmp_path))
    point = blocks(contract.text, contract.clauses)[1].start
    key = sample_key(contract.text)
    quote = next(one for answer in key.answers for one in answer.quotes if one.start > point)
    # The same words now stand twice, and the key's quote is the second one.
    doubled = contract.text[:point] + quote.text + "\n\n" + contract.text[point:]
    document = read_text_file(doubled.encode("utf-8"), kind=FileKind.TEXT, name="sample.txt")
    new_contract = ContractText(
        id=contract.id,
        text=document.text,
        sha256=_hash(document.text),
        clauses=split_clauses(document),
    )
    start = quote.start + len(quote.text) + 2
    answer = KeyAnswer(
        position_id=PositionId("1"),
        rule_sha256="0" * 64,
        kind=AnswerKind.LEVEL,
        numbers=(),
        no_limit=False,
        level=Level.PREFERRED,
        quotes=(Quote(start=start, end=start + len(quote.text), text=quote.text),),
        later=False,
    )
    new_key = AnswerKey(contract_id=contract.id, text_sha256=_hash(doubled), answers=(answer,))
    text, moved = inject(new_contract, new_key)
    kept = moved.answers[0].quotes[0]
    assert text[kept.start : kept.end] == quote.text
    assert kept.start != text.find(quote.text)


def test_injected_key_loads_as_complete(tmp_path: Path) -> None:
    contract = _contract(sample_folder(tmp_path))
    key = sample_key(contract.text)
    text, moved = inject(contract, key)
    loaded = load_complete_key(dump_key(moved), load_starter(), text=text)
    assert loaded.text_sha256 == _hash(text)
    assert loaded.contract_id == key.contract_id


def test_build_injected_writes_the_folder(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path, ids=("a", "b"))
    assert build_injected(folder, _text_reader) == 2
    target = folder / "injected"
    assert sorted(path.stem for path in (target / "contracts").glob("*.md")) == ["a", "b"]
    assert sorted(path.stem for path in (target / "keys" / "tables").glob("*.toml")) == ["a", "b"]
    assert sorted(path.stem for path in (target / "parties").glob("*.toml")) == ["a", "b"]
