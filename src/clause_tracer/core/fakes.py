"""Fakes of the five ports (system design 3.4, decided 14 Nov 2026).

Standard library and core only, exported from core. Tests use them, and
so does every module's run-alone command. Every real adapter must later
pass the same contract suite in tests/contracts/ (ADR 0013, T12).
"""

import dataclasses
from collections.abc import Mapping
from datetime import datetime, timedelta

from clause_tracer.core.ai import AiRecord, AiReply, AiRequest
from clause_tracer.core.auto_delete import is_due
from clause_tracer.core.customer import Customer
from clause_tracer.core.enums import PrivacyMode, RawKind, ReviewStatus
from clause_tracer.core.errors import (
    DuplicateRecordError,
    ModelServiceError,
    ReviewNotFoundError,
    SecretStoreUnavailableError,
    StarterPlaybookError,
)
from clause_tracer.core.ids import ClauseId, CustomerId, PlaybookId, PositionId, RecordId, ReviewId
from clause_tracer.core.placeholders import PiiSuggestion
from clause_tracer.core.playbook import Playbook
from clause_tracer.core.request_hash import request_sha256
from clause_tracer.core.status_moves import PRIVATE_MODE_STATUSES, can_move
from clause_tracer.core.store_records import (
    AutoDeletePolicy,
    DerivedRecord,
    PositionCheck,
    RawRecord,
    ReviewRow,
)
from clause_tracer.core.user_state import MessageState, NewClause, NotCoveredRead, Suggestion


class UnrecordedRequest(AssertionError):
    """The replay fake was asked for a request it does not know.

    It is a test failure, not a project error, so code under test that
    catches ClauseTracerError cannot swallow it.
    """


class ReplayAiClient:
    """An AiClient fake that replays recorded replies, keyed by request hash."""

    def __init__(self, recordings: Mapping[str, AiReply]) -> None:
        self._recordings: dict[str, AiReply] = dict(recordings)
        self._used: set[str] = set()
        self._pending_failure: type[ModelServiceError] | None = None

    def complete(self, request: AiRequest) -> AiReply:
        """Return the recorded reply for this exact request."""

        if self._pending_failure is not None:
            error_type = self._pending_failure
            self._pending_failure = None
            raise error_type({"step": request.step})
        key = request_sha256(request)
        if key not in self._recordings:
            raise UnrecordedRequest(f"unrecorded request: step={request.step} sha256={key}")
        self._used.add(key)
        return self._recordings[key]

    def unused_keys(self) -> tuple[str, ...]:
        """Return the sorted keys never asked for."""

        return tuple(sorted(set(self._recordings) - self._used))

    def fail_next(self, error_type: type[ModelServiceError]) -> None:
        """Make the next complete call raise this model-service error, once."""

        self._pending_failure = error_type


def assert_all_used(client: ReplayAiClient) -> None:
    """Fail the test when any recording was never asked for."""

    unused = client.unused_keys()
    if unused:
        raise AssertionError(f"unused recordings: {unused}")


class FakePiiDetector:
    """A PiiDetector fake that returns planted suggestions, keyed by text."""

    def __init__(self, planted: Mapping[str, tuple[PiiSuggestion, ...]]) -> None:
        self._planted: dict[str, tuple[PiiSuggestion, ...]] = dict(planted)

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        """Return the suggestions planted for this text, or ()."""

        return self._planted.get(text, ())


class InMemorySecretStore:
    """A SecretStore fake that keeps secrets in a dict."""

    def __init__(self, *, available: bool = True) -> None:
        self._available = available
        self._secrets: dict[str, str] = {}

    def set_available(self, available: bool) -> None:
        """Make the store available or unavailable, to test the error path."""

        self._available = available

    def get_secret(self, provider_id: str) -> str | None:
        """Return the stored secret, or None when nothing is stored."""

        self._raise_when_unavailable(provider_id)
        return self._secrets.get(provider_id)

    def put_secret(self, provider_id: str, secret: str) -> None:
        """Store the secret under the provider id, replacing any stored one."""

        self._raise_when_unavailable(provider_id)
        self._secrets[provider_id] = secret

    def delete_secret(self, provider_id: str) -> None:
        """Remove the stored secret; a missing id does nothing (I8)."""

        self._raise_when_unavailable(provider_id)
        self._secrets.pop(provider_id, None)

    def _raise_when_unavailable(self, provider_id: str) -> None:
        if not self._available:
            raise SecretStoreUnavailableError({"provider_id": provider_id})


class InMemoryReviewStore:
    """A ReviewStore fake that keeps every review in memory."""

    def __init__(self) -> None:
        self._rows: dict[ReviewId, ReviewRow] = {}
        self._records: dict[ReviewId, list[AiRecord]] = {}
        self._raw: dict[ReviewId, list[RawRecord]] = {}
        self._derived: dict[ReviewId, list[DerivedRecord]] = {}
        self._checks: dict[ReviewId, dict[PositionId, PositionCheck]] = {}
        self._suggestions: dict[ReviewId, dict[ClauseId, Suggestion]] = {}
        self._new_clauses: dict[ReviewId, dict[PositionId, NewClause]] = {}
        self._messages: dict[ReviewId, MessageState] = {}
        self._record_ids: set[RecordId] = set()
        self._playbooks: dict[PlaybookId, Playbook] = {}
        self._customers: dict[CustomerId, Customer] = {}
        self._not_covered: dict[ReviewId, NotCoveredRead] = {}
        self._auto_delete_policy: AutoDeletePolicy | None = None

    def create_review(self, row: ReviewRow) -> None:
        """Store a new review; it must start as a Draft (Spec 6.3)."""

        self._check_aware(row.created_at)
        self._check_aware(row.last_change)
        if not can_move(None, row.status):
            raise ValueError("a new review starts as a draft")
        if row.review_id in self._rows:
            raise DuplicateRecordError({"review_id": row.review_id})
        self._rows[row.review_id] = row

    def load_review(self, review_id: ReviewId) -> ReviewRow | None:
        """Return the stored row, or None."""

        return self._rows.get(review_id)

    def save_record(self, record: AiRecord) -> None:
        """Append one AI record; the record id is taken across every review (D1)."""

        self._require_review(record.review_id)
        if record.record_id in self._record_ids:
            raise DuplicateRecordError({"record_id": record.record_id})
        if request_sha256(record.request) != record.request_sha256:
            raise ValueError("the record does not read back")
        self._record_ids.add(record.record_id)
        self._records.setdefault(record.review_id, []).append(record)

    def load_records(self, review_id: ReviewId) -> tuple[AiRecord, ...]:
        """Return the review's records in the order saved, or ()."""

        return tuple(self._records.get(review_id, ()))

    def set_status(self, review_id: ReviewId, status: ReviewStatus, at: datetime) -> None:
        """Move a review by the Spec 6.3 table; a move into Running restarts the clock."""

        self._check_aware(at)
        row = self._require_review(review_id)
        if status is row.status:
            return
        if not can_move(row.status, status):
            raise ValueError(f"cannot move a review from {row.status} to {status}")
        last_change = row.last_change
        if status is ReviewStatus.RUNNING:
            last_change = max(last_change, at)
        self._rows[review_id] = dataclasses.replace(row, status=status, last_change=last_change)

    def set_privacy_mode(self, review_id: ReviewId, mode: PrivacyMode, at: datetime) -> None:
        """Change the private mode of a Draft or an interrupted review, and restart the clock."""

        self._check_aware(at)
        row = self._require_review(review_id)
        if row.status not in PRIVATE_MODE_STATUSES:
            raise ValueError("only a Draft or an interrupted review can change its private mode")
        self._rows[review_id] = dataclasses.replace(
            row, privacy_mode=mode, last_change=max(row.last_change, at)
        )

    def set_playbook_id(self, review_id: ReviewId, playbook_id: PlaybookId, at: datetime) -> None:
        """Change the playbook of a Draft, and restart the clock."""

        self._check_aware(at)
        row = self._require_review(review_id)
        if row.status is not ReviewStatus.DRAFT:
            raise ValueError("only a Draft can change its playbook")
        self._rows[review_id] = dataclasses.replace(
            row, playbook_id=playbook_id, last_change=max(row.last_change, at)
        )

    def set_name(self, review_id: ReviewId, name: str, at: datetime) -> None:
        """Change the name of a review, and restart the clock."""

        self._check_aware(at)
        row = self._require_review(review_id)
        self._rows[review_id] = dataclasses.replace(
            row, name=name, last_change=max(row.last_change, at)
        )

    def mark_changed(self, review_id: ReviewId, at: datetime) -> None:
        """Restart the auto-delete clock, never moving it backwards."""

        self._check_aware(at)
        row = self._require_review(review_id)
        self._rows[review_id] = dataclasses.replace(row, last_change=max(row.last_change, at))

    def save_raw(self, record: RawRecord) -> None:
        """Append one raw record; raw data is append-only (D1)."""

        self._require_review(record.review_id)
        if record.record_id in self._record_ids:
            raise DuplicateRecordError({"record_id": record.record_id})
        self._record_ids.add(record.record_id)
        self._raw.setdefault(record.review_id, []).append(record)

    def load_raw(self, review_id: ReviewId, kind: RawKind) -> tuple[RawRecord, ...]:
        """Return the review's raw records of that kind, in the order saved, or ()."""

        return tuple(record for record in self._raw.get(review_id, ()) if record.kind is kind)

    def save_derived(self, record: DerivedRecord) -> None:
        """Append one derived record; its cache key is unique within its review (D2)."""

        self._require_review(record.review_id)
        if record.record_id in self._record_ids:
            raise DuplicateRecordError({"record_id": record.record_id})
        if any(
            stored.cache_key == record.cache_key
            for stored in self._derived.get(record.review_id, ())
        ):
            raise DuplicateRecordError(
                {"review_id": record.review_id, "cache_key": record.cache_key}
            )
        self._record_ids.add(record.record_id)
        self._derived.setdefault(record.review_id, []).append(record)

    def load_derived(self, review_id: ReviewId, cache_key: str) -> DerivedRecord | None:
        """Return the derived record with that cache key, or None."""

        for record in self._derived.get(review_id, ()):
            if record.cache_key == cache_key:
                return record
        return None

    def load_latest_derived(self, review_id: ReviewId, step: str) -> DerivedRecord | None:
        """Return the last saved derived record of that step, or None."""

        found: DerivedRecord | None = None
        for record in self._derived.get(review_id, ()):
            if record.step == step:
                found = record
        return found

    def save_position_check(self, check: PositionCheck) -> None:
        """Store the user's check for one position, replacing any stored check."""

        self._check_aware(check.changed_at)
        row = self._require_review(check.review_id)
        self._checks.setdefault(check.review_id, {})[check.position_id] = check
        self._rows[check.review_id] = dataclasses.replace(
            row, last_change=max(row.last_change, check.changed_at)
        )

    def load_position_checks(self, review_id: ReviewId) -> tuple[PositionCheck, ...]:
        """Return the review's checks, sorted by position id, or ()."""

        checks = self._checks.get(review_id, {})
        return tuple(checks[position_id] for position_id in sorted(checks))

    def save_suggestion(self, suggestion: Suggestion) -> None:
        """Store a suggestion, replacing the one for the same review and clause id."""

        self._check_aware(suggestion.changed_at)
        row = self._require_review(suggestion.review_id)
        self._suggestions.setdefault(suggestion.review_id, {})[suggestion.clause_id] = suggestion
        self._rows[suggestion.review_id] = dataclasses.replace(
            row, last_change=max(row.last_change, suggestion.changed_at)
        )

    def load_suggestions(self, review_id: ReviewId) -> tuple[Suggestion, ...]:
        """Return the review's suggestions, sorted by clause id, or ()."""

        suggestions = self._suggestions.get(review_id, {})
        return tuple(suggestions[clause_id] for clause_id in sorted(suggestions))

    def save_new_clause(self, clause: NewClause) -> None:
        """Store a new clause, replacing the one for the same review and position."""

        self._check_aware(clause.changed_at)
        row = self._require_review(clause.review_id)
        self._new_clauses.setdefault(clause.review_id, {})[clause.position_id] = clause
        self._rows[clause.review_id] = dataclasses.replace(
            row, last_change=max(row.last_change, clause.changed_at)
        )

    def load_new_clauses(self, review_id: ReviewId) -> tuple[NewClause, ...]:
        """Return the review's new clauses, sorted by position id, or ()."""

        clauses = self._new_clauses.get(review_id, {})
        return tuple(clauses[position_id] for position_id in sorted(clauses))

    def delete_new_clause(self, review_id: ReviewId, position_id: PositionId) -> None:
        """Remove that new clause; a missing one or review does nothing (I8)."""

        clauses = self._new_clauses.get(review_id)
        if clauses is not None:
            clauses.pop(position_id, None)

    def delete_suggestion(self, review_id: ReviewId, clause_id: ClauseId) -> None:
        """Remove that suggestion; a missing one or review does nothing (I8)."""

        suggestions = self._suggestions.get(review_id)
        if suggestions is not None:
            suggestions.pop(clause_id, None)

    def save_message_state(self, state: MessageState) -> None:
        """Store the review's message state, replacing any stored state."""

        self._check_aware(state.changed_at)
        row = self._require_review(state.review_id)
        self._messages[state.review_id] = state
        self._rows[state.review_id] = dataclasses.replace(
            row, last_change=max(row.last_change, state.changed_at)
        )

    def load_message_state(self, review_id: ReviewId) -> MessageState | None:
        """Return the saved message state, or None."""

        return self._messages.get(review_id)

    def save_not_covered_read(self, state: NotCoveredRead) -> None:
        """Store the review's not-covered tick, replacing any stored record."""

        self._check_aware(state.changed_at)
        row = self._require_review(state.review_id)
        self._not_covered[state.review_id] = state
        self._rows[state.review_id] = dataclasses.replace(
            row, last_change=max(row.last_change, state.changed_at)
        )

    def load_not_covered_read(self, review_id: ReviewId) -> NotCoveredRead | None:
        """Return the not-covered record, or None."""

        return self._not_covered.get(review_id)

    def delete_not_covered_read(self, review_id: ReviewId) -> None:
        """Remove the record; a missing one or review does nothing (I8), and the clock stays."""

        self._not_covered.pop(review_id, None)

    def save_playbook(self, playbook: Playbook) -> None:
        """Store a playbook; a starter cannot be changed (Q-B5)."""

        stored = self._playbooks.get(playbook.id)
        if stored is not None and stored.starter:
            if stored != playbook:
                raise StarterPlaybookError({"playbook_id": playbook.id})
            return
        self._playbooks[playbook.id] = playbook

    def load_playbook(self, playbook_id: PlaybookId) -> Playbook | None:
        """Return the stored playbook, or None."""

        return self._playbooks.get(playbook_id)

    def list_playbooks(self) -> tuple[Playbook, ...]:
        """Return every stored playbook, sorted by id."""

        return tuple(self._playbooks[playbook_id] for playbook_id in sorted(self._playbooks))

    def delete_playbook(self, playbook_id: PlaybookId) -> None:
        """Remove a playbook; a starter cannot be deleted, and a missing id does nothing (I8)."""

        stored = self._playbooks.get(playbook_id)
        if stored is None:
            return
        if stored.starter:
            raise StarterPlaybookError({"playbook_id": playbook_id})
        del self._playbooks[playbook_id]

    def save_customer(self, customer: Customer) -> None:
        """Store a customer, replacing the one with the same id."""

        self._customers[customer.id] = customer

    def load_customer(self, customer_id: CustomerId) -> Customer | None:
        """Return the customer, or None."""

        return self._customers.get(customer_id)

    def list_customers(self) -> tuple[Customer, ...]:
        """Return every customer, sorted by folded name, then by id."""

        return tuple(
            sorted(self._customers.values(), key=lambda item: (item.name.casefold(), item.id))
        )

    def delete_customer(self, customer_id: CustomerId) -> None:
        """Remove the customer and unlink its playbooks; a missing id does nothing (I8)."""

        self._customers.pop(customer_id, None)
        for playbook_id, playbook in list(self._playbooks.items()):
            if playbook.customer_id == customer_id:
                self._playbooks[playbook_id] = dataclasses.replace(playbook, customer_id=None)

    def load_auto_delete_policy(self) -> AutoDeletePolicy | None:
        """Return the stored policy, or None when none was saved."""

        return self._auto_delete_policy

    def save_auto_delete_policy(self, policy: AutoDeletePolicy) -> None:
        """Replace the stored auto-delete policy."""

        self._auto_delete_policy = policy

    def list_reviews(self) -> tuple[ReviewId, ...]:
        """Return the sorted ids of every stored review row."""

        return tuple(sorted(self._rows))

    def delete_review(self, review_id: ReviewId) -> None:
        """Remove the review, its records and its checks; a missing review does nothing (I8)."""

        self._rows.pop(review_id, None)
        for record in self._records.pop(review_id, []):
            self._record_ids.discard(record.record_id)
        for raw in self._raw.pop(review_id, []):
            self._record_ids.discard(raw.record_id)
        for derived in self._derived.pop(review_id, []):
            self._record_ids.discard(derived.record_id)
        self._checks.pop(review_id, None)
        self._suggestions.pop(review_id, None)
        self._new_clauses.pop(review_id, None)
        self._messages.pop(review_id, None)
        self._not_covered.pop(review_id, None)

    def purge_expired(self, now: datetime, auto_delete_days: int) -> tuple[ReviewId, ...]:
        """Delete every review due under the auto-delete rules; return their ids, sorted.

        A review's last change is its row's last_change (stage 6). A Running
        review is never deleted; when it falls due, it waits until it stops (N6).
        """

        due = [
            review
            for review, row in self._rows.items()
            if row.status is not ReviewStatus.RUNNING
            and is_due(row.last_change, auto_delete_days, now)
        ]
        for review in due:
            self.delete_review(review)
        return tuple(sorted(due))

    def interrupt_running(self) -> tuple[ReviewId, ...]:
        """Move every Running review to Interrupted; return their ids, sorted."""

        moved = sorted(
            review for review, row in self._rows.items() if row.status is ReviewStatus.RUNNING
        )
        for review in moved:
            self._rows[review] = dataclasses.replace(
                self._rows[review], status=ReviewStatus.INTERRUPTED
            )
        return tuple(moved)

    def _require_review(self, review_id: ReviewId) -> ReviewRow:
        row = self._rows.get(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        return row

    @staticmethod
    def _check_aware(at: datetime) -> None:
        if at.tzinfo is None:
            raise ValueError("datetime must be timezone-aware")


class FixedClock:
    """A Clock fake that stands still until the test moves it."""

    def __init__(self, now: datetime) -> None:
        if now.tzinfo is None:
            raise ValueError("datetime must be timezone-aware")
        self._now = now

    def now(self) -> datetime:
        """Return the fixed time."""

        return self._now

    def set(self, when: datetime) -> None:
        """Set the fixed time."""

        if when.tzinfo is None:
            raise ValueError("datetime must be timezone-aware")
        self._now = when

    def advance(self, delta: timedelta) -> None:
        """Move the fixed time by delta; a negative delta moves it back."""

        self._now += delta
