"""Read the contracts of the test set (S10-M1-T4)."""

import hashlib
from pathlib import Path

import pytest

from clause_tracer.cli.contract_set import (
    Block,
    ContractFile,
    ContractText,
    blocks,
    list_contracts,
    read_contract,
)
from clause_tracer.core import Document, FileKind
from clause_tracer.ingest import read_text_file, split_clauses


def _write(folder: Path, name: str) -> None:
    (folder / "contracts").mkdir(parents=True, exist_ok=True)
    (folder / "contracts" / name).write_text("Text.\n", encoding="utf-8")


def test_lists_contracts_sorted_and_skips_others(tmp_path: Path) -> None:
    for name in ("b.md", "a.txt", ".gitkeep", "Bad Name.md"):
        _write(tmp_path, name)
    found = list_contracts(tmp_path)
    assert [file.id for file in found] == ["a", "b"]
    assert [file.path.name for file in found] == ["a.txt", "b.md"]


def test_two_files_one_id_raises(tmp_path: Path) -> None:
    _write(tmp_path, "a.md")
    _write(tmp_path, "a.txt")
    with pytest.raises(ValueError, match="two files for one contract id"):
        list_contracts(tmp_path)


def _text_reader(data: bytes, *, name: str) -> Document:
    return read_text_file(data, kind=FileKind.TEXT, name=name)


def test_read_contract_hashes_the_text(tmp_path: Path) -> None:
    _write(tmp_path, "sample.txt")
    file = ContractFile(id="sample", path=tmp_path / "contracts" / "sample.txt")
    read = read_contract(file, read=_text_reader)
    document = _text_reader(file.path.read_bytes(), name="sample.txt")
    assert isinstance(read, ContractText)
    assert read.sha256 == hashlib.sha256(document.text.encode("utf-8")).hexdigest()
    assert read.text == document.text


TEXT = """Title

Preamble words.

1. First clause.
 1.1 Nested clause.

2. Second clause.
"""


def test_blocks_cover_every_visible_character() -> None:
    document = read_text_file(TEXT.encode("utf-8"), kind=FileKind.TEXT, name="x.txt")
    clauses = split_clauses(document)
    found = blocks(document.text, clauses)
    counts = [0] * len(document.text)
    for block in found:
        assert isinstance(block, Block)
        for index in range(block.start, block.end):
            counts[index] += 1
    for index, char in enumerate(document.text):
        if char.isspace():
            continue
        assert counts[index] == 1
