"""The ports match system design 3.4 exactly, and stubs satisfy them (S1-M4-T1)."""

from datetime import datetime

from clause_tracer.core import (
    AiClient,
    AiRecord,
    AiReply,
    AiRequest,
    AutoDeletePolicy,
    ClauseId,
    Clock,
    Customer,
    CustomerId,
    DerivedRecord,
    MessageState,
    NewClause,
    NotCoveredRead,
    PiiDetector,
    PiiSuggestion,
    Playbook,
    PositionCheck,
    PositionId,
    RawRecord,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    SecretStore,
    Suggestion,
)
from clause_tracer.core.enums import PrivacyMode, RawKind
from clause_tracer.core.ids import PlaybookId, ReviewId

PORT_METHODS: dict[type, frozenset[str]] = {
    AiClient: frozenset({"complete"}),
    PiiDetector: frozenset({"find"}),
    ReviewStore: frozenset(
        {
            "create_review",
            "load_review",
            "save_record",
            "load_records",
            "set_status",
            "set_privacy_mode",
            "set_playbook_id",
            "mark_changed",
            "set_name",
            "save_raw",
            "load_raw",
            "save_derived",
            "load_derived",
            "load_latest_derived",
            "save_position_check",
            "load_position_checks",
            "save_suggestion",
            "load_suggestions",
            "delete_suggestion",
            "save_new_clause",
            "load_new_clauses",
            "delete_new_clause",
            "save_message_state",
            "load_message_state",
            "save_playbook",
            "load_playbook",
            "list_playbooks",
            "delete_playbook",
            "save_customer",
            "load_customer",
            "list_customers",
            "delete_customer",
            "save_not_covered_read",
            "load_not_covered_read",
            "delete_not_covered_read",
            "load_auto_delete_policy",
            "save_auto_delete_policy",
            "list_reviews",
            "delete_review",
            "purge_expired",
            "interrupt_running",
        }
    ),
    SecretStore: frozenset({"get_secret", "put_secret", "delete_secret"}),
    Clock: frozenset({"now"}),
}


def test_ports_have_exactly_the_system_design_methods() -> None:
    for port, expected in PORT_METHODS.items():
        names = {name for name in port.__dict__ if not name.startswith("_")}
        assert names == expected, f"{port.__name__} holds {sorted(names)}"


class _StubAiClient:
    def complete(self, request: AiRequest) -> AiReply:
        raise NotImplementedError


class _StubPiiDetector:
    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        raise NotImplementedError


class _StubReviewStore:
    def create_review(self, row: ReviewRow) -> None:
        raise NotImplementedError

    def load_review(self, review_id: ReviewId) -> ReviewRow | None:
        raise NotImplementedError

    def save_record(self, record: AiRecord) -> None:
        raise NotImplementedError

    def load_records(self, review_id: ReviewId) -> tuple[AiRecord, ...]:
        raise NotImplementedError

    def set_status(self, review_id: ReviewId, status: ReviewStatus, at: datetime) -> None:
        raise NotImplementedError

    def set_privacy_mode(self, review_id: ReviewId, mode: PrivacyMode, at: datetime) -> None:
        raise NotImplementedError

    def set_playbook_id(self, review_id: ReviewId, playbook_id: PlaybookId, at: datetime) -> None:
        raise NotImplementedError

    def set_name(self, review_id: ReviewId, name: str, at: datetime) -> None:
        raise NotImplementedError

    def mark_changed(self, review_id: ReviewId, at: datetime) -> None:
        raise NotImplementedError

    def save_raw(self, record: RawRecord) -> None:
        raise NotImplementedError

    def load_raw(self, review_id: ReviewId, kind: RawKind) -> tuple[RawRecord, ...]:
        raise NotImplementedError

    def save_derived(self, record: DerivedRecord) -> None:
        raise NotImplementedError

    def load_derived(self, review_id: ReviewId, cache_key: str) -> DerivedRecord | None:
        raise NotImplementedError

    def load_latest_derived(self, review_id: ReviewId, step: str) -> DerivedRecord | None:
        raise NotImplementedError

    def save_position_check(self, check: PositionCheck) -> None:
        raise NotImplementedError

    def load_position_checks(self, review_id: ReviewId) -> tuple[PositionCheck, ...]:
        raise NotImplementedError

    def save_suggestion(self, suggestion: Suggestion) -> None:
        raise NotImplementedError

    def load_suggestions(self, review_id: ReviewId) -> tuple[Suggestion, ...]:
        raise NotImplementedError

    def save_new_clause(self, clause: NewClause) -> None:
        raise NotImplementedError

    def load_new_clauses(self, review_id: ReviewId) -> tuple[NewClause, ...]:
        raise NotImplementedError

    def delete_new_clause(self, review_id: ReviewId, position_id: PositionId) -> None:
        raise NotImplementedError

    def delete_suggestion(self, review_id: ReviewId, clause_id: ClauseId) -> None:
        raise NotImplementedError

    def save_message_state(self, state: MessageState) -> None:
        raise NotImplementedError

    def load_message_state(self, review_id: ReviewId) -> MessageState | None:
        raise NotImplementedError

    def save_not_covered_read(self, state: NotCoveredRead) -> None:
        raise NotImplementedError

    def load_not_covered_read(self, review_id: ReviewId) -> NotCoveredRead | None:
        raise NotImplementedError

    def delete_not_covered_read(self, review_id: ReviewId) -> None:
        raise NotImplementedError

    def save_playbook(self, playbook: Playbook) -> None:
        raise NotImplementedError

    def load_playbook(self, playbook_id: PlaybookId) -> Playbook | None:
        raise NotImplementedError

    def list_playbooks(self) -> tuple[Playbook, ...]:
        raise NotImplementedError

    def delete_playbook(self, playbook_id: PlaybookId) -> None:
        raise NotImplementedError

    def save_customer(self, customer: Customer) -> None:
        raise NotImplementedError

    def load_customer(self, customer_id: CustomerId) -> Customer | None:
        raise NotImplementedError

    def list_customers(self) -> tuple[Customer, ...]:
        raise NotImplementedError

    def delete_customer(self, customer_id: CustomerId) -> None:
        raise NotImplementedError

    def load_auto_delete_policy(self) -> AutoDeletePolicy | None:
        raise NotImplementedError

    def save_auto_delete_policy(self, policy: AutoDeletePolicy) -> None:
        raise NotImplementedError

    def list_reviews(self) -> tuple[ReviewId, ...]:
        raise NotImplementedError

    def delete_review(self, review_id: ReviewId) -> None:
        raise NotImplementedError

    def purge_expired(self, now: datetime, auto_delete_days: int) -> tuple[ReviewId, ...]:
        raise NotImplementedError

    def interrupt_running(self) -> tuple[ReviewId, ...]:
        raise NotImplementedError


class _StubSecretStore:
    def get_secret(self, provider_id: str) -> str | None:
        raise NotImplementedError

    def put_secret(self, provider_id: str, secret: str) -> None:
        raise NotImplementedError

    def delete_secret(self, provider_id: str) -> None:
        raise NotImplementedError


class _StubClock:
    def now(self) -> datetime:
        raise NotImplementedError


def test_pii_detector_docstring_names_the_error() -> None:
    docstring = PiiDetector.find.__doc__ or ""
    assert "DetectorError" in docstring
    assert "Raises: None" not in docstring


def test_stubs_satisfy_the_ports() -> None:
    # mypy strict checks these assignments against the port types.
    client: AiClient = _StubAiClient()
    detector: PiiDetector = _StubPiiDetector()
    store: ReviewStore = _StubReviewStore()
    secrets: SecretStore = _StubSecretStore()
    clock: Clock = _StubClock()
    assert client is not None
    assert detector is not None
    assert store is not None
    assert secrets is not None
    assert clock is not None
