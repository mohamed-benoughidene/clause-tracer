"""Read the contracts of the test set (S10-M1-T4).

The folder holds one file for each contract. The id of a contract is its
file stem, so a request can name a contract and never reaches the file
system with a path (Spec 8.4).
"""

import hashlib
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from clause_tracer.cli.child_runner import read_file_in_child
from clause_tracer.core import Clause, ClauseId, Document
from clause_tracer.ingest import split_clauses

CONTRACT_SUFFIXES = frozenset({".md", ".txt", ".docx", ".pdf"})
CONTRACT_ID_PATTERN = r"^[a-z0-9-]{1,60}$"

_ID = re.compile(CONTRACT_ID_PATTERN)


@dataclass(frozen=True, slots=True, kw_only=True)
class ContractFile:
    """One contract file in the test set."""

    id: str
    path: Path


@dataclass(frozen=True, slots=True, kw_only=True)
class ContractText:
    """One contract, read and split, with the hash of its text."""

    id: str
    text: str
    sha256: str
    clauses: tuple[Clause, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Block:
    """One clause, or one visible stretch between clauses."""

    clause_id: ClauseId | None
    number: str | None
    heading: str | None
    start: int
    end: int


def list_contracts(folder: Path) -> tuple[ContractFile, ...]:
    """List the contract files of a test set, sorted by id."""

    found: list[ContractFile] = []
    for path in (folder / "contracts").iterdir():
        if path.suffix not in CONTRACT_SUFFIXES or not _ID.fullmatch(path.stem):
            continue
        found.append(ContractFile(id=path.stem, path=path))
    found.sort(key=lambda file: file.id)
    for before, after in zip(found, found[1:], strict=False):
        if before.id == after.id:
            raise ValueError("two files for one contract id")
    return tuple(found)


def read_contract(
    file: ContractFile, *, read: Callable[..., Document] = read_file_in_child
) -> ContractText:
    """Read one contract file and split it into clauses."""

    document = read(file.path.read_bytes(), name=file.path.name)
    return ContractText(
        id=file.id,
        text=document.text,
        sha256=hashlib.sha256(document.text.encode("utf-8")).hexdigest(),
        clauses=split_clauses(document),
    )


def blocks(text: str, clauses: Sequence[Clause]) -> tuple[Block, ...]:
    """One block for each clause and one for each visible gap between clauses."""

    found: list[Block] = []
    cursor = 0
    for clause in clauses:
        _add_gap(found, text, cursor, clause.span.start)
        found.append(
            Block(
                clause_id=clause.id,
                number=clause.number,
                heading=clause.heading,
                start=clause.span.start,
                end=clause.span.end,
            )
        )
        cursor = clause.span.end
    _add_gap(found, text, cursor, len(text))
    return tuple(found)


def _add_gap(found: list[Block], text: str, start: int, end: int) -> None:
    if start < end and text[start:end].strip():
        found.append(Block(clause_id=None, number=None, heading=None, start=start, end=end))
