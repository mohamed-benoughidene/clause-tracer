"""Reading stored JSON back (S6-M3-T3, Q-A6)."""

import dataclasses
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from clause_tracer.adapters.storage.codec import decode, decode_ai_record, encode
from clause_tracer.core import (
    AutoDeletePolicy,
    Direction,
    Level,
    NumberRule,
    Playbook,
    PlaybookId,
    Position,
    PositionType,
    StepInputs,
    StorageCorruptError,
    Unit,
    Wording,
    WordsRule,
    WrittenBy,
    YesNoRule,
    request_json_bytes,
    request_sha256,
)
from clause_tracer.core.ids import PositionId
from clause_tracer.core.tests.shapes_for_tests import (
    EchoInputs,
    make_derived_record,
    make_position_check,
    make_raw_record,
    make_record,
    make_review_row,
)

NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)
CANARY = "Kestrel7Canary"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class _BytesInputs(StepInputs):
    text: str
    blob: bytes
    limit: Decimal


def test_ai_record_round_trips() -> None:
    base = make_record("rec-1", "review-1", NOW)
    assert base.reply is not None
    reply = dataclasses.replace(base.reply, raw_body=b'{"x":1}\xff')
    record = dataclasses.replace(base, reply=reply)
    assert decode_ai_record(encode(record), {"echo": EchoInputs}) == record


def test_step_inputs_keep_their_class() -> None:
    inputs = _BytesInputs(text="Payé", blob=b"\x00\xff", limit=Decimal("0.0042"))
    base = make_record("rec-1", "review-1", NOW)
    request = dataclasses.replace(base.request, step="split", inputs=inputs)
    record = dataclasses.replace(base, request=request, request_sha256=request_sha256(request))
    read_back = decode_ai_record(encode(record), {"split": _BytesInputs})
    assert isinstance(read_back.request.inputs, _BytesInputs)
    assert read_back.request.inputs == inputs


def test_read_back_request_has_the_same_hash() -> None:
    record = make_record("rec-1", "review-1", NOW)
    read_back = decode_ai_record(encode(record), {"echo": EchoInputs})
    assert request_sha256(read_back.request) == record.request_sha256


def test_record_holds_the_exact_request_bytes() -> None:
    record = make_record("rec-1", "review-1", NOW)
    assert request_json_bytes(record.request) in encode(record)


def test_unknown_step_is_corrupt() -> None:
    record = make_record("rec-1", "review-1", NOW)
    with pytest.raises(StorageCorruptError) as raised:
        decode_ai_record(encode(record), {})
    assert dict(raised.value.context) == {"part": "ai_record", "step": "echo"}


def _playbook_with_every_rule_kind() -> Playbook:
    return Playbook(
        id=PlaybookId("pb-1"),
        schema_version=1,
        name="Freelancer",
        side="service provider",
        customer_id=None,
        starter=False,
        positions=(
            Position(
                id=PositionId("p1"),
                topic="Payment days",
                type=PositionType.NUMBER,
                rule=NumberRule(
                    unit=Unit.DAYS,
                    direction=Direction.LOWER_IS_BETTER,
                    preferred_limit=Decimal("30"),
                    acceptable_limit=Decimal("45"),
                ),
                missing_level=Level.WALK_AWAY,
                why_note=None,
            ),
            Position(
                id=PositionId("p2"),
                topic="Liability cap",
                type=PositionType.YES_NO,
                rule=YesNoRule(
                    question="Is liability capped?",
                    yes_level=Level.PREFERRED,
                    no_level=Level.WALK_AWAY,
                ),
                missing_level=Level.WALK_AWAY,
                why_note=None,
            ),
            Position(
                id=PositionId("p3"),
                topic="Governing law",
                type=PositionType.WORDS,
                rule=WordsRule(
                    preferred="England and Wales",
                    acceptable="Another UK jurisdiction",
                    walk_away="Outside the UK",
                ),
                missing_level=Level.WALK_AWAY,
                why_note=None,
            ),
        ),
    )


def test_playbook_with_every_rule_kind_round_trips() -> None:
    playbook = _playbook_with_every_rule_kind()
    assert decode(encode(playbook), Playbook, part="playbook") == playbook


def test_each_core_store_shape_round_trips() -> None:
    check = dataclasses.replace(
        make_position_check("review-1", "p1", NOW),
        note=Wording(text="Ask about the 60 days.", written_by=WrittenBy.USER),
    )
    shapes: tuple[object, ...] = (
        make_review_row("review-1", NOW),
        make_raw_record("raw-1", "review-1"),
        make_derived_record("der-1", "review-1"),
        check,
        AutoDeletePolicy(schema_version=1, days=7, previous_days=30, lowered_at=NOW),
    )
    for shape in shapes:
        assert decode(encode(shape), type(shape), part="shape") == shape


def test_wrong_type_name_is_corrupt() -> None:
    data = encode(_playbook_with_every_rule_kind()).replace(
        b'"__type__":"NumberRule"', b'"__type__":"WordsRule"'
    )
    with pytest.raises(StorageCorruptError) as raised:
        decode(data, Playbook, part="playbook")
    assert dict(raised.value.context) == {"part": "playbook"}


def test_extra_key_is_corrupt() -> None:
    record = make_raw_record("raw-1", "review-1")
    data = encode(record)
    start = data.index(b"{") + 1
    corrupted = data[:start] + b'"extra":1,' + data[start:]
    with pytest.raises(StorageCorruptError) as raised:
        decode(corrupted, type(record), part="raw_record")
    assert dict(raised.value.context) == {"part": "raw_record"}


def test_bytes_are_read_as_base64() -> None:
    record = dataclasses.replace(make_raw_record("raw-1", "review-1"), payload=b"\x00\xff")
    read_back = decode(encode(record), type(record), part="raw_record")
    assert read_back.payload == b"\x00\xff"


@pytest.mark.parametrize("data", [b"\xff", b"{"])
def test_not_json_is_corrupt(data: bytes) -> None:
    with pytest.raises(StorageCorruptError):
        decode(data, type(make_raw_record("raw-1", "review-1")), part="raw_record")


def test_corrupt_error_holds_no_stored_text() -> None:
    record = dataclasses.replace(make_raw_record("raw-1", "review-1"), payload=CANARY.encode())
    data = encode(record)[:-1]
    with pytest.raises(StorageCorruptError) as raised:
        decode(data, type(record), part="raw_record")
    assert CANARY not in repr(dict(raised.value.context))
    assert CANARY not in str(raised.value)
