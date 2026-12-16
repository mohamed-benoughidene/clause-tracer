"""The files of one run folder (S10-M2-T3).

A run folder holds the contracts, the owner's answer keys and party details,
the planted walk-aways, and one record for each contract that the runner
wrote. This module reads the party and planted files, writes and reads the
record, and finds a redaction fault before a record is saved (D1, D4).
"""

import os
import re
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.core import (
    AiRecord,
    AiRequest,
    CallInputs,
    Clause,
    ClauseTypes,
    Document,
    ExtractionOutcome,
    JudgeOutcome,
    MatchOutcome,
    Party,
    PositionId,
    PositionPanel,
    ReviewId,
    ToolLabel,
)

KEY_MARKER = "sk-or-"
HEADER_MARKER = "Authorization"
PARTY_FIELDS = frozenset({"your_name", "your_address", "other"})
OTHER_FIELDS = frozenset({"name", "address"})
PLANTED_FIELDS = frozenset({"contract", "position"})


@dataclass(frozen=True, slots=True, kw_only=True)
class CallRecord:
    """One AI call of one contract, as the report needs it."""

    step: str
    call_key: str
    attempt: int
    request_sha256: str
    private: bool
    text: str | None
    provider: str | None
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    cost_usd: Decimal | None
    error_code: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RunRecord:
    """Everything one run wrote about one contract."""

    contract_id: str
    review_id: ReviewId
    done: bool
    model: str
    reasoning: str
    batch_size: int
    match_only: bool
    text_sha256: str
    document: Document | None
    clauses: tuple[Clause, ...]
    matches: MatchOutcome | None
    extraction: ExtractionOutcome | None
    judged: JudgeOutcome | None
    labels: tuple[ToolLabel, ...]
    panels: tuple[PositionPanel, ...]
    types: ClauseTypes | None
    calls: tuple[CallRecord, ...]
    leaked_requests: tuple[str, ...]


def call_key_of(request: AiRequest) -> str:
    """The call key of one request; every input of this app is a CallInputs."""

    inputs = request.inputs
    if not isinstance(inputs, CallInputs):
        raise ValueError("not a call input")
    return inputs.call_key


def _bad_parties() -> ValueError:
    return ValueError("bad parties file")


def _party_name(table: dict[str, object], field: str) -> str:
    value = table.get(field)
    if not isinstance(value, str) or not value:
        raise _bad_parties()
    return value


def _party_address(table: dict[str, object], field: str) -> str | None:
    if field not in table:
        return None
    value = table[field]
    if not isinstance(value, str):
        raise _bad_parties()
    return value if value else None


def load_parties(data: str) -> tuple[Party, ...]:
    """Read one parties file: your party first, then the others in file order."""

    try:
        plain = tomllib.loads(data)
    except tomllib.TOMLDecodeError:
        raise _bad_parties() from None
    if not isinstance(plain, dict) or set(plain) - PARTY_FIELDS:
        raise _bad_parties()
    parties = [
        Party(
            name=_party_name(plain, "your_name"),
            address=_party_address(plain, "your_address"),
            yours=True,
        )
    ]
    others = plain.get("other", [])
    if not isinstance(others, list):
        raise _bad_parties()
    for item in others:
        if not isinstance(item, dict) or set(item) - OTHER_FIELDS:
            raise _bad_parties()
        parties.append(
            Party(
                name=_party_name(item, "name"),
                address=_party_address(item, "address"),
                yours=False,
            )
        )
    return tuple(parties)


def _bad_planted() -> ValueError:
    return ValueError("bad planted file")


def load_planted(data: str) -> tuple[tuple[str, PositionId], ...]:
    """Read the planted walk-aways as (contract id, position id) pairs."""

    try:
        plain = tomllib.loads(data)
    except tomllib.TOMLDecodeError:
        raise _bad_planted() from None
    if not isinstance(plain, dict) or set(plain) - {"planted"}:
        raise _bad_planted()
    items = plain.get("planted", [])
    if not isinstance(items, list):
        raise _bad_planted()
    pairs: list[tuple[str, PositionId]] = []
    for item in items:
        if not isinstance(item, dict) or set(item) != PLANTED_FIELDS:
            raise _bad_planted()
        contract = item["contract"]
        position = item["position"]
        if not isinstance(contract, str) or not isinstance(position, str):
            raise _bad_planted()
        pairs.append((contract, PositionId(position)))
    return tuple(pairs)


def write_record(path: Path, record: RunRecord) -> None:
    """Write one run record through a `.tmp` file, then replace the old one."""

    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(encode(record))
    os.replace(temporary, path)


def read_record(path: Path) -> RunRecord:
    """Read one run record back, or raise StorageCorruptError."""

    return decode(path.read_bytes(), RunRecord, part="run_record")


def _holds(text: str, item: str) -> bool:
    """True when the item is a whole word of the text, in any case."""

    if not item:
        return False
    return re.search(r"(?<!\w)" + re.escape(item) + r"(?!\w)", text, re.IGNORECASE) is not None


def redaction_kind(text: str, secrets: Sequence[str]) -> str | None:
    """The kind of the first personal or secret item in a text, or None."""

    if KEY_MARKER in text:
        return "key"
    if HEADER_MARKER in text:
        return "header"
    if any(_holds(text, item) for item in secrets):
        return "party"
    return None


def check_redaction(record: RunRecord, secrets: Sequence[str]) -> None:
    """Raise ValueError("redaction: {kind}") for the first call text with a fault."""

    for call in record.calls:
        if call.text is None:
            continue
        kind = redaction_kind(call.text, secrets)
        if kind is not None:
            raise ValueError(f"redaction: {kind}")


def leaked_requests(records: Sequence[AiRecord], items: Sequence[str]) -> tuple[str, ...]:
    """The hash of every request record whose messages hold one of the items."""

    found: list[str] = []
    for record in records:
        text = "\n".join(message.text for message in record.request.messages)
        if any(_holds(text, item) for item in items):
            found.append(record.request_sha256)
    return tuple(found)
