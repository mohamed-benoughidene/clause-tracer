"""The injected variants and built absence cases of the test set (S10-M4-T1, S10-M4-T2)."""

import dataclasses
import hashlib
import json
import re
import tomllib
from pathlib import Path

import pytest

from clause_tracer.cli.answer_keys import (
    AnswerKey,
    AnswerKind,
    KeyAnswer,
    Quote,
    dump_key,
    load_complete_key,
    load_key,
)
from clause_tracer.cli.contract_set import ContractText, blocks, list_contracts, read_contract
from clause_tracer.cli.set_build import (
    NUMBER_PREFIX,
    PLANTED_LINE,
    build_built,
    build_injected,
    check_rewording,
    choose,
    inject,
)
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


def test_injected_build_reads_each_file_back(tmp_path: Path) -> None:
    folder = sample_folder(tmp_path)

    def changing_reader(data: bytes, *, name: str) -> Document:
        document = _text_reader(data, name=name)
        if name.endswith(".md"):
            return dataclasses.replace(document, text=document.text + "x")
        return document

    with pytest.raises(ValueError, match="the text changed when read: sample"):
        build_injected(folder, changing_reader)
    assert not (folder / "injected" / "keys").exists()


def _rewording_text(body: str) -> str:
    digits = " ".join(re.findall(r"\d+", body))
    return f"Reworded text. {digits}".strip()


def _write_rewordings(folder: Path) -> None:
    contract = _contract(folder)
    key = sample_key(contract.text)
    found = blocks(contract.text, contract.clauses)
    lines: list[str] = []
    for answer in key.answers:
        for block in found:
            raw = contract.text[block.start : block.end]
            if not answer.quotes or not all(
                block.start <= quote.start and quote.end <= block.start + len(raw)
                for quote in answer.quotes
            ):
                continue
            match = NUMBER_PREFIX.match(raw)
            body = (raw[match.end() :] if match is not None else raw).rstrip()
            lines.extend(
                (
                    "[[rewording]]",
                    f"contract = {json.dumps(contract.id)}",
                    f"position = {json.dumps(str(answer.position_id))}",
                    f"text = {json.dumps(_rewording_text(body))}",
                )
            )
            break
    (folder / "rewordings.toml").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def _built(tmp_path: Path) -> Path:
    folder = sample_folder(tmp_path)
    _write_rewordings(folder)
    build_built(folder, _text_reader)
    return folder


def _cases(folder: Path) -> list[dict[str, object]]:
    data = tomllib.loads((folder / "built" / "built.toml").read_text(encoding="utf-8"))
    cases: list[dict[str, object]] = data["case"]
    return cases


def _case_text(folder: Path, case: dict[str, object]) -> str:
    return (folder / "built" / "contracts" / f"{case['id']}.md").read_text(encoding="utf-8")


def _case_key(folder: Path, case: dict[str, object]) -> AnswerKey:
    return load_key(
        (folder / "built" / "keys" / "tables" / f"{case['id']}.toml").read_text(encoding="utf-8")
    )


def _target_answer(key: AnswerKey, case: dict[str, object]) -> KeyAnswer:
    return next(
        answer for answer in key.answers if answer.position_id == PositionId(str(case["position"]))
    )


def _numbers(text: str) -> list[int]:
    document = read_text_file(text.encode("utf-8"), kind=FileKind.TEXT, name="built.md")
    found: list[int] = []
    for block in blocks(document.text, split_clauses(document)):
        match = re.match(r"[ \t#*]*(\d+)\. ", document.text[block.start : block.end])
        if match is not None:
            found.append(int(match.group(1)))
    return found


def test_choose_takes_priority_first_with_no_pair_twice() -> None:
    priority = [("a", PositionId(str(number))) for number in range(12)]
    other = [("b", PositionId("0")), ("a", PositionId("0")), ("c", PositionId("1"))]
    chosen = choose(priority, other, 0)
    assert chosen[:10] == tuple(priority[:10])
    assert chosen[10:] == (other[0], other[2])
    assert len(set(chosen)) == len(chosen)
    turned = choose(priority, other, 1)
    assert turned[:10] == tuple(priority[10:] + priority[:8])


def test_excerpt_numbers_follow_on(tmp_path: Path) -> None:
    folder = _built(tmp_path)
    checked = 0
    for case in _cases(folder):
        if case["kind"] not in {"removed", "reworded", "denial"}:
            continue
        checked += 1
        numbers = _numbers(_case_text(folder, case))
        assert numbers == list(range(1, len(numbers) + 1))
    assert checked


def test_removed_case_has_a_missing_answer(tmp_path: Path) -> None:
    folder = _built(tmp_path)
    case = next(one for one in _cases(folder) if one["kind"] == "removed")
    answer = _target_answer(_case_key(folder, case), case)
    assert answer.kind is AnswerKind.MISSING
    assert answer.quotes == ()
    assert answer.numbers == ()
    assert answer.level is None


def test_schedule_and_crossref_keep_the_words_in_a_clause_of_their_own(tmp_path: Path) -> None:
    folder = _built(tmp_path)
    checked = 0
    for case in _cases(folder):
        if case["kind"] not in {"schedule", "crossref"}:
            continue
        checked += 1
        text = _case_text(folder, case)
        quote = _target_answer(_case_key(folder, case), case).quotes[0]
        document = read_text_file(text.encode("utf-8"), kind=FileKind.TEXT, name="built.md")
        holding = next(
            clause
            for clause in split_clauses(document)
            if clause.span.start <= quote.start < clause.span.end
        )
        match = re.search(r"The terms set out in clause (\d+) apply\.", text)
        k = int(match.group(1)) if match is not None else 0
        assert holding.number == str(k) or holding.id == "S9.1"
    assert checked


def test_denial_line_follows_the_block(tmp_path: Path) -> None:
    folder = _built(tmp_path)
    case = next(one for one in _cases(folder) if one["kind"] == "denial")
    text = _case_text(folder, case)
    index = text.index("Nothing in this Agreement is about ")
    before = text[:index]
    assert before.endswith("\n\n")
    source = _contract(folder)
    source_answer = next(
        answer
        for answer in sample_key(source.text).answers
        if answer.position_id == PositionId(str(case["position"]))
    )
    block = next(
        block
        for block in blocks(source.text, source.clauses)
        if all(
            block.start <= quote.start and quote.end <= block.end for quote in source_answer.quotes
        )
    )
    raw = source.text[block.start : block.end]
    match = NUMBER_PREFIX.match(raw)
    body = (raw[match.end() :] if match is not None else raw).rstrip()
    assert before.endswith(body + "\n\n")


def test_rewording_with_a_search_word_is_refused() -> None:
    assert check_rewording("30 days", "payment terms are 30 days", PositionId("1")) == "search word"


def test_rewording_with_another_number_is_refused() -> None:
    assert check_rewording("30 days", "60 days", PositionId("1")) == "numbers"
    assert check_rewording("30 days", "30 days", PositionId("1")) is None


def test_every_built_key_loads_as_complete(tmp_path: Path) -> None:
    folder = _built(tmp_path)
    cases = _cases(folder)
    assert cases
    for case in cases:
        text = _case_text(folder, case)
        key = _case_key(folder, case)
        loaded = load_complete_key(dump_key(key), load_starter(), text=text)
        assert loaded.text_sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_reworded_case_that_splits_into_two_blocks_is_skipped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = sample_folder(tmp_path)
    _write_rewordings(folder)
    data = (folder / "rewordings.toml").read_bytes().decode("utf-8")
    split = re.sub(r'text = "Reworded text\.', 'text = "Reworded text.\\\\n\\\\nSecond part.', data)
    assert split != data
    (folder / "rewordings.toml").write_bytes(split.encode("utf-8"))
    counts = build_built(folder, _text_reader)
    built = folder / "built"
    skipped = capsys.readouterr().err.count("skipped reworded")
    assert skipped > 0
    assert counts[1] + skipped == split.count("[[rewording]]")
    for folder_name, suffix in (("contracts", "md"), ("keys/tables", "toml"), ("parties", "toml")):
        assert len(list((built / folder_name).glob(f"reworded-*.{suffix}"))) == counts[1]
    assert sum(case["kind"] == "reworded" for case in _cases(folder)) == counts[1]
