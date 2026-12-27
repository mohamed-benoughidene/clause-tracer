"""Test-only shapes and builders for the core tests. Not exported from core."""

import dataclasses
from datetime import UTC, datetime, timedelta

from clause_tracer.core.ai import AiRecord, AiReply, AiRequest, PromptMessage, StepInputs, Usage
from clause_tracer.core.checks import ScanContext
from clause_tracer.core.customer import Customer
from clause_tracer.core.enums import (
    CheckDecision,
    Level,
    PositionType,
    PrivacyMode,
    RawKind,
    ReviewStatus,
    Tone,
    WrittenBy,
)
from clause_tracer.core.ids import (
    ClauseId,
    CustomerId,
    PlaybookId,
    PositionId,
    RecordId,
    ReviewId,
)
from clause_tracer.core.playbook import Playbook, Position, WordsRule
from clause_tracer.core.request_hash import request_sha256
from clause_tracer.core.store_records import (
    DerivedRecord,
    PositionCheck,
    RawRecord,
    ReviewRow,
)
from clause_tracer.core.user_state import (
    MessageState,
    NewClause,
    NotCoveredRead,
    Suggestion,
    SuggestionLevel,
    SuggestionState,
)
from clause_tracer.core.wording import Wording


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class EchoInputs(StepInputs):
    """A test-only step input shape (system design 3.4, S1-M2-T6)."""

    clause_id: ClauseId
    text: str


def make_request(**changes: object) -> AiRequest:
    """One fixed AiRequest, with any field replaced by name."""

    request = AiRequest(
        step="echo",
        prompt_id="echo",
        prompt_version=1,
        inputs=EchoInputs(clause_id=ClauseId("4.2"), text="Pay in 30 days."),
        messages=(PromptMessage(role="user", text="Quote the clause."),),
        schema_id="echo-reply",
        json_schema={"type": "object"},
        model="test-model",
        privacy_mode=PrivacyMode.ON,
        max_tokens=200,
    )
    # The plan fixes this signature as **changes: object, a deliberate bag of
    # replacements. dataclasses.replace is typed per-field, so mypy cannot
    # verify the values through the bag; the call is checked at the AiRequest
    # constructor itself (recorded in the plan's change log, 16 Nov 2026).
    return dataclasses.replace(request, **changes)  # type: ignore[arg-type]


def make_scan_context(**changes: object) -> ScanContext:
    """One empty ScanContext, with any field replaced by name."""

    context = ScanContext(
        label=None,
        allowed_numbers=(),
        acceptable_limits=(),
        known_placeholders=(),
        defined_roles=(),
        clause_numbers=(),
        quote=None,
        source_text=None,
        instruction_given=False,
    )
    # The plan fixes this signature as **changes: object, a deliberate bag of
    # replacements; the call is checked at the ScanContext constructor itself.
    return dataclasses.replace(context, **changes)  # type: ignore[arg-type]


def make_reply(text: str = "{}") -> AiReply:
    """One fixed AiReply, with the body text replaced by name."""

    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="test-model",
        provider_used="test-provider",
        usage=Usage(input_tokens=10, cached_input_tokens=0, output_tokens=5, cost_usd=None),
        generation_id="gen-1",
    )


def make_customer(customer_id: str) -> Customer:
    """One fixed Customer."""

    return Customer(
        id=CustomerId(customer_id),
        schema_version=1,
        name="Atlas Media",
    )


def make_review_row(review_id: str, last_change: datetime) -> ReviewRow:
    """One fixed ReviewRow in the Draft status."""

    return ReviewRow(
        review_id=ReviewId(review_id),
        schema_version=1,
        name="Sample review",
        status=ReviewStatus.DRAFT,
        playbook_id=PlaybookId("playbook-1"),
        privacy_mode=PrivacyMode.ON,
        created_at=last_change,
        last_change=last_change,
    )


def make_raw_record(
    record_id: str, review_id: str, kind: RawKind = RawKind.SOURCE_FILE
) -> RawRecord:
    """One fixed RawRecord holding the sample sentence."""

    return RawRecord(
        record_id=RecordId(record_id),
        schema_version=1,
        review_id=ReviewId(review_id),
        kind=kind,
        payload=b"Payment is due in 30 days.",
        saved_at=datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC),
    )


def make_derived_record(
    record_id: str,
    review_id: str,
    *,
    step: str = "split",
    cache_key: str = "key-1",
) -> DerivedRecord:
    """One fixed DerivedRecord of a code step."""

    return DerivedRecord(
        record_id=RecordId(record_id),
        schema_version=1,
        review_id=ReviewId(review_id),
        step=step,
        step_version=1,
        cache_key=cache_key,
        output=b'{"clauses":[]}',
        finished_at=datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC),
    )


def make_position_check(review_id: str, position_id: str, changed_at: datetime) -> PositionCheck:
    """One fixed PositionCheck that looks right, with no note."""

    return PositionCheck(
        review_id=ReviewId(review_id),
        position_id=PositionId(position_id),
        schema_version=1,
        decision=CheckDecision.LOOKS_RIGHT,
        your_label=None,
        note=None,
        changed_at=changed_at,
    )


def make_suggestion(review_id: str, clause_id: str, changed_at: datetime) -> Suggestion:
    """One fixed re-checked Suggestion for one position."""

    return Suggestion(
        review_id=ReviewId(review_id),
        clause_id=ClauseId(clause_id),
        schema_version=1,
        instruction=Wording(text="Make it 30 days.", written_by=WrittenBy.USER),
        after=Wording(text="Payment is due in 30 days.", written_by=WrittenBy.AI),
        affected=(PositionId("p1"),),
        levels=(SuggestionLevel(position_id=PositionId("p1"), level=Level.PREFERRED),),
        state=SuggestionState.CHECKED,
        flags=(),
        changed_at=changed_at,
    )


def make_new_clause(review_id: str, position_id: str, changed_at: datetime) -> NewClause:
    """One fixed checked NewClause for one missing position."""

    return NewClause(
        review_id=ReviewId(review_id),
        position_id=PositionId(position_id),
        schema_version=1,
        instruction=Wording(text="Add a 30 day term.", written_by=WrittenBy.USER),
        after=Wording(text="Payment is due in 30 days.", written_by=WrittenBy.AI),
        level=Level.PREFERRED,
        state=SuggestionState.CHECKED,
        flags=(),
        changed_at=changed_at,
    )


def make_message_state(review_id: str, changed_at: datetime) -> MessageState:
    """One fixed friendly MessageState with no names and no original."""

    return MessageState(
        review_id=ReviewId(review_id),
        schema_version=1,
        ticked=("p1",),
        tone=Tone.FRIENDLY,
        to_name=None,
        from_name=None,
        text=Wording(text="Hello.", written_by=WrittenBy.CODE),
        original=None,
        labels_digest="0" * 64,
        changed_at=changed_at,
    )


def make_not_covered_read(review_id: str, changed_at: datetime) -> NotCoveredRead:
    """One fixed NotCoveredRead of 37 parts."""

    return NotCoveredRead(
        review_id=ReviewId(review_id),
        schema_version=1,
        count=37,
        changed_at=changed_at,
    )


def make_playbook(playbook_id: str, *, starter: bool = False, name: str = "Freelancer") -> Playbook:
    """One fixed one-position playbook."""

    return Playbook(
        id=PlaybookId(playbook_id),
        schema_version=1,
        name=name,
        side="service provider",
        customer_id=None,
        starter=starter,
        positions=(
            Position(
                id=PositionId("p1"),
                topic="My liability is capped",
                type=PositionType.WORDS,
                rule=WordsRule(
                    preferred="At most the fees paid",
                    acceptable="Up to 2x fees",
                    walk_away="Above 2x fees",
                ),
                missing_level=Level.WALK_AWAY,
                why_note=None,
            ),
        ),
    )


def make_record(record_id: str, review_id: str, finished_at: datetime) -> AiRecord:
    """One fixed AiRecord of the echo step, finished at the given time."""

    request = make_request()
    return AiRecord(
        record_id=RecordId(record_id),
        schema_version=1,
        review_id=ReviewId(review_id),
        step="echo",
        attempt=1,
        request_sha256=request_sha256(request),
        request=request,
        reply=make_reply(),
        error_code=None,
        started_at=finished_at - timedelta(seconds=1),
        finished_at=finished_at,
    )
