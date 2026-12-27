"""The ports of the engine (system design 3.1 and 3.4).

The five ports are typing.Protocol classes (P4). Adapters are passed in,
never imported (B3, T2). CancelCheck is a stage 1 shape (ADR 0005).
"""

from collections.abc import Callable
from datetime import datetime
from typing import Protocol

from clause_tracer.core.ai import AiRecord, AiReply, AiRequest
from clause_tracer.core.customer import Customer
from clause_tracer.core.enums import PrivacyMode, RawKind, ReviewStatus
from clause_tracer.core.ids import ClauseId, CustomerId, PlaybookId, PositionId, ReviewId
from clause_tracer.core.placeholders import PiiSuggestion
from clause_tracer.core.playbook import Playbook
from clause_tracer.core.store_records import (
    AutoDeletePolicy,
    DerivedRecord,
    PositionCheck,
    RawRecord,
    ReviewRow,
)
from clause_tracer.core.user_state import MessageState, NewClause, NotCoveredRead, Suggestion

# Returns True once the user has cancelled.
CancelCheck = Callable[[], bool]


class AiClient(Protocol):
    """One call to the AI service, so no provider SDK reaches the rules."""

    def complete(self, request: AiRequest) -> AiReply:
        """Send one AI call and return its exact reply.

        Input: the AiRequest of one call, the accepted form (section 6.3).
        Output: the exact AiReply, saved before anything parses it (D8).
        Raises: a model-service error. Network retries live in the adapter; the one
            reask lives in the step (ADR 0005).
        Side effects: a paid AI call, recorded as an AiRecord by the caller.
        """
        ...


class PiiDetector(Protocol):
    """Finds personal data, behind the code finders (ADR 0008)."""

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        """Find personal data in one text.

        Input: the text to scan.
        Output: every suggestion found, as a tuple of PiiSuggestion. Offsets are
            code points of exactly this text. Spans only, never copied text.
        Raises: DetectorError when the detector cannot cover the whole text. It returns
            nothing then, and the caller does not catch it.
        Side effects: None. Sits behind the code finders (ADR 0008).
        """
        ...


class ReviewStore(Protocol):
    """The encrypted store of reviews, their records and user state (ADR 0006)."""

    def create_review(self, row: ReviewRow) -> None:
        """Store a new review.

        Input: the review's row, which must be a Draft.
        Output: None.
        Raises: ValueError("datetime must be timezone-aware") for a naive
            created_at or last_change, checked first, and nothing is stored;
            ValueError("a new review starts as a draft") when the row is not a
            Draft; DuplicateRecordError when a review with that id exists.
            The encrypted store raises ValueError for a value it could not read back.
        Side effects: the row is stored, encrypted (ADR 0006).
        """
        ...

    def load_review(self, review_id: ReviewId) -> ReviewRow | None:
        """Load one review's row.

        Input: the review id.
        Output: the stored row, or None.
        Raises: None.
        Side effects: None.
        """
        ...

    def save_record(self, record: AiRecord) -> None:
        """Append one AI record.

        Input: one AiRecord, raw and append-only (D1). Its review must have a row.
        Output: None.
        Raises: ReviewNotFoundError when the review has no row;
            DuplicateRecordError when a saved record of any kind already holds
            that record_id (append-only, D1).
            ValueError("the record does not read back") when the request hash does not match
            the request; the encrypted store raises it for any record it could not read back.
        Side effects: the record is stored, encrypted (ADR 0006).
        """
        ...

    def load_records(self, review_id: ReviewId) -> tuple[AiRecord, ...]:
        """Load one review's records.

        Input: the review id.
        Output: the review's records in the order saved, or () when it holds none.
        Raises: None.
        Side effects: None. Hides the encrypted store (ADR 0006).
        """
        ...

    def set_status(self, review_id: ReviewId, status: ReviewStatus, at: datetime) -> None:
        """Move a review by the Spec 6.3 table.

        Input: the review id, the new status, and the time of the move.
        Output: None.
        Raises: ReviewNotFoundError when the review has no row; ValueError for a
            naive `at`, or for a move Spec 6.3 does not allow.
        Side effects: stores the new status. A move into Running sets last_change
            to the later of its old value and `at`; the same status changes
            nothing (I8).
        """
        ...

    def set_privacy_mode(self, review_id: ReviewId, mode: PrivacyMode, at: datetime) -> None:
        """Change the private mode of a Draft or an interrupted review (Spec 8.2).

        Input: the review id, the new mode, and the time of the change.
        Output: None.
        Raises: ReviewNotFoundError when the review has no row; ValueError for a
            naive `at`, or when the review is neither a Draft nor interrupted.
        Side effects: stores the new mode and restarts the auto-delete clock, as
            mark_changed does. The same mode changes nothing but the clock.
        """
        ...

    def set_playbook_id(self, review_id: ReviewId, playbook_id: PlaybookId, at: datetime) -> None:
        """Change the playbook of a Draft review.

        Input: the review id, the playbook id, and the time of the change.
        Output: None.
        Raises: ReviewNotFoundError when the review has no row; ValueError for a
            naive `at`, or when the review is not a Draft.
        Side effects: stores the new playbook id and restarts the auto-delete
            clock, as mark_changed does.
        """
        ...

    def set_name(self, review_id: ReviewId, name: str, at: datetime) -> None:
        """Change the name of a review, in any status.

        Input: the review id, the new name, and the time of the change.
        Output: None.
        Raises: ReviewNotFoundError when the review has no row; ValueError for a
            naive `at`.
        Side effects: stores the new name and restarts the auto-delete clock, as
            mark_changed does.
        """
        ...

    def mark_changed(self, review_id: ReviewId, at: datetime) -> None:
        """Restart a review's auto-delete clock.

        Input: the review id, and the time of the change.
        Output: None.
        Raises: ReviewNotFoundError when the review has no row; ValueError for a
            naive `at`.
        Side effects: last_change becomes the later of its old value and `at`, so a
            clock that jumped backwards never makes a review due sooner.
        """
        ...

    def save_raw(self, record: RawRecord) -> None:
        """Append one raw record.

        Input: one RawRecord, raw and append-only (D1).
        Output: None.
        Raises: ReviewNotFoundError when the review has no row;
            DuplicateRecordError when the record id is taken.
            The encrypted store raises ValueError for a value it could not read back.
        Side effects: the record is stored, encrypted (ADR 0006).
        """
        ...

    def load_raw(self, review_id: ReviewId, kind: RawKind) -> tuple[RawRecord, ...]:
        """Load one review's raw records of one kind.

        Input: the review id and the kind.
        Output: those records in the order saved, or ().
        Raises: None.
        Side effects: None.
        """
        ...

    def save_derived(self, record: DerivedRecord) -> None:
        """Append one derived record.

        Input: one DerivedRecord (D2).
        Output: None.
        Raises: ReviewNotFoundError when the review has no row;
            DuplicateRecordError when the record id is taken, or when the review
            already holds a derived record with that cache key.
            The encrypted store raises ValueError for a value it could not read back.
        Side effects: the record is stored, encrypted (ADR 0006).
        """
        ...

    def load_derived(self, review_id: ReviewId, cache_key: str) -> DerivedRecord | None:
        """Load one derived record by its cache key.

        Input: the review id and the cache key.
        Output: the record, or None.
        Raises: None.
        Side effects: None.
        """
        ...

    def load_latest_derived(self, review_id: ReviewId, step: str) -> DerivedRecord | None:
        """Load the last saved derived record of one step.

        Input: the review id and the step name.
        Output: the record, or None.
        Raises: None.
        Side effects: None.
        """
        ...

    def save_position_check(self, check: PositionCheck) -> None:
        """Store the user's check for one position.

        Input: the check.
        Output: None.
        Raises: ValueError("datetime must be timezone-aware") for a naive
            changed_at, checked first, and nothing is stored;
            ReviewNotFoundError when the review has no row.
            The encrypted store raises ValueError for a value it could not read back.
        Side effects: replaces the stored check of the same review and position,
            and sets last_change to the later of its old value and changed_at.
        """
        ...

    def load_position_checks(self, review_id: ReviewId) -> tuple[PositionCheck, ...]:
        """Load one review's checks.

        Input: the review id.
        Output: the checks, sorted by position id, or ().
        Raises: None.
        Side effects: None.
        """
        ...

    def save_suggestion(self, suggestion: Suggestion) -> None:
        """Store the AI's rewrite of one clause.

        Input: the suggestion.
        Output: None.
        Raises: ValueError("datetime must be timezone-aware") for a naive
            changed_at, checked first, and nothing is stored;
            ReviewNotFoundError when the review has no row.
            The encrypted store raises ValueError for a value it could not read back.
        Side effects: replaces the stored suggestion of the same review and clause
            id, and sets last_change to the later of its old value and changed_at.
        """
        ...

    def load_suggestions(self, review_id: ReviewId) -> tuple[Suggestion, ...]:
        """Load one review's suggestions.

        Input: the review id.
        Output: the suggestions, sorted by clause id, or ().
        Raises: None.
        Side effects: None.
        """
        ...

    def save_new_clause(self, clause: NewClause) -> None:
        """Store the AI's new clause for one missing position.

        Input: the new clause.
        Output: None.
        Raises: ValueError("datetime must be timezone-aware") for a naive
            changed_at, checked first, and nothing is stored;
            ReviewNotFoundError when the review has no row.
        Side effects: replaces the stored clause of the same review and position,
            and sets last_change to the later of its old value and changed_at.
        """
        ...

    def load_new_clauses(self, review_id: ReviewId) -> tuple[NewClause, ...]:
        """Load one review's new clauses.

        Input: the review id.
        Output: the new clauses, sorted by position id, or ().
        Raises: None.
        Side effects: None.
        """
        ...

    def delete_new_clause(self, review_id: ReviewId, position_id: PositionId) -> None:
        """Remove one new clause.

        Input: the review id and the position id.
        Output: None.
        Raises: None.
        Side effects: the clause is removed; a missing clause or review does
            nothing (I8). last_change does not change.
        """
        ...

    def delete_suggestion(self, review_id: ReviewId, clause_id: ClauseId) -> None:
        """Remove one suggestion.

        Input: the review id and the clause id.
        Output: None.
        Raises: None.
        Side effects: the suggestion is removed; a missing suggestion or review does
            nothing (I8). last_change does not change.
        """
        ...

    def save_message_state(self, state: MessageState) -> None:
        """Store the review's message state.

        Input: the message state.
        Output: None.
        Raises: ValueError("datetime must be timezone-aware") for a naive
            changed_at, checked first, and nothing is stored;
            ReviewNotFoundError when the review has no row.
            The encrypted store raises ValueError for a value it could not read back.
        Side effects: replaces the stored state of the review, and sets last_change
            to the later of its old value and changed_at.
        """
        ...

    def load_message_state(self, review_id: ReviewId) -> MessageState | None:
        """Load the review's message state.

        Input: the review id.
        Output: the saved state, or None.
        Raises: None.
        Side effects: None.
        """
        ...

    def save_not_covered_read(self, state: NotCoveredRead) -> None:
        """Store the review's not-covered tick.

        Input: the record, which holds the number of parts the user saw.
        Output: None.
        Raises: ValueError("datetime must be timezone-aware") for a naive
            changed_at, checked first, and nothing is stored;
            ReviewNotFoundError when the review has no row.
            The encrypted store raises ValueError for a value it could not read back.
        Side effects: replaces the stored record of the review, and sets last_change
            to the later of its old value and changed_at.
        """
        ...

    def load_not_covered_read(self, review_id: ReviewId) -> NotCoveredRead | None:
        """Load the review's not-covered tick.

        Input: the review id.
        Output: the record, or None when the tick is not set.
        Raises: None.
        Side effects: None.
        """
        ...

    def delete_not_covered_read(self, review_id: ReviewId) -> None:
        """Remove the review's not-covered tick.

        Input: the review id.
        Output: None.
        Raises: None.
        Side effects: the record is removed; a missing record or review does
            nothing (I8). last_change does not change.
        """
        ...

    def save_playbook(self, playbook: Playbook) -> None:
        """Store a playbook.

        Input: the playbook.
        Output: None.
        Raises: StarterPlaybookError when the stored playbook with that id is a
            starter and differs from the new one.
            The encrypted store raises ValueError for a value it could not read back.
        Side effects: replaces a stored playbook with the same id; saving an equal
            playbook again does nothing (I8).
        """
        ...

    def load_playbook(self, playbook_id: PlaybookId) -> Playbook | None:
        """Load one playbook.

        Input: the playbook id.
        Output: the playbook, or None.
        Raises: None.
        Side effects: None.
        """
        ...

    def list_playbooks(self) -> tuple[Playbook, ...]:
        """List every stored playbook.

        Input: None.
        Output: the playbooks, sorted by id.
        Raises: None.
        Side effects: None.
        """
        ...

    def delete_playbook(self, playbook_id: PlaybookId) -> None:
        """Remove one playbook.

        Input: the playbook id.
        Output: None.
        Raises: StarterPlaybookError when the stored playbook is a starter.
        Side effects: the playbook is removed; a missing id does nothing (I8).
            Review rows that name it keep its id.
        """
        ...

    def save_customer(self, customer: Customer) -> None:
        """Store a customer.

        Input: the customer.
        Output: None.
        Raises: The encrypted store raises ValueError for a value it could not read back.
        Side effects: replaces the stored customer with the same id.
        """
        ...

    def load_customer(self, customer_id: CustomerId) -> Customer | None:
        """Load one customer.

        Input: the customer id.
        Output: the customer, or None.
        Raises: None.
        Side effects: None.
        """
        ...

    def list_customers(self) -> tuple[Customer, ...]:
        """List every stored customer.

        Input: None.
        Output: the customers, sorted by name.casefold(), then by id.
        Raises: None.
        Side effects: None.
        """
        ...

    def delete_customer(self, customer_id: CustomerId) -> None:
        """Remove one customer.

        Input: the customer id.
        Output: None.
        Raises: None.
        Side effects: the customer is removed and, in the same step, every stored
            playbook that holds it is saved with customer_id None (the playbooks
            stay). A missing customer does nothing (I8).
        """
        ...

    def load_auto_delete_policy(self) -> AutoDeletePolicy | None:
        """Load the store's auto-delete policy.

        Input: None.
        Output: the stored policy, or None when none was saved.
        Raises: None.
        Side effects: None.
        """
        ...

    def save_auto_delete_policy(self, policy: AutoDeletePolicy) -> None:
        """Store the store's auto-delete policy.

        Input: the policy.
        Output: None.
        Raises: ValueError for a value the encrypted store could not read back.
        Side effects: replaces the stored policy.
        """
        ...

    def list_reviews(self) -> tuple[ReviewId, ...]:
        """List every stored review.

        Input: None.
        Output: the ids of every stored review row, sorted.
        Raises: None.
        Side effects: None.
        """
        ...

    def delete_review(self, review_id: ReviewId) -> None:
        """Remove one review, its records, its checks, its suggestions, its message
        and its not-covered record.

        Input: the review id to remove.
        Output: None.
        Raises: None.
        Side effects: the review, its records, its checks, its suggestions, its
            message state and its not-covered record are removed, and the ids of
            all its records are freed; a missing review does nothing (I8).
        """
        ...

    def purge_expired(self, now: datetime, auto_delete_days: int) -> tuple[ReviewId, ...]:
        """Delete every review that is due under the auto-delete rules.

        Input: the time now, and the auto-delete value in force in days.
        Output: the ids of the reviews deleted, sorted.
        Raises: None.
        Side effects: the due reviews and their data are removed. A review's last
            change is its row's last_change. A Running review is never deleted;
            when it falls due, it waits until it stops (N6).
        """
        ...

    def interrupt_running(self) -> tuple[ReviewId, ...]:
        """Move every Running review to Interrupted.

        Input: None.
        Output: the ids of the reviews moved, sorted.
        Raises: None. The encrypted store raises StorageCorruptError when the
            database file itself is damaged.
        Side effects: each Running review becomes Interrupted and its last_change
            stays; with no Running review nothing changes (I8). The encrypted
            store finds them by their plain status column; for a review it cannot
            open, it changes that column only.
        """
        ...


class SecretStore(Protocol):
    """Stores API keys, encrypted, under a provider id (ADR 0006, ADR 0015)."""

    def get_secret(self, provider_id: str) -> str | None:
        """Read one stored secret.

        Input: the provider id the secret is stored under (ADR 0015).
        Output: the secret, or None when nothing is stored.
        Raises: SecretStoreUnavailableError when the store cannot be reached.
        Side effects: None. The secret never sits in plain text (ADR 0006).
        """
        ...

    def put_secret(self, provider_id: str, secret: str) -> None:
        """Store one secret under a provider id.

        Input: the provider id, and the secret to store.
        Output: None.
        Raises: SecretStoreUnavailableError when the store cannot be reached.
        The keyring adapter also raises ValueError, before it stores anything,
        for a secret longer than 2,560 bytes as UTF-16.
        Side effects: the stored secret is replaced, encrypted (ADR 0006, ADR 0015).
        """
        ...

    def delete_secret(self, provider_id: str) -> None:
        """Remove one stored secret.

        Input: the provider id.
        Output: None.
        Raises: SecretStoreUnavailableError when the store cannot be reached.
        Side effects: the stored secret is removed; a missing id does nothing (I8).
        """
        ...


class Clock(Protocol):
    """The only source of the current time, so time stays testable (T2)."""

    def now(self) -> datetime:
        """Return the current time.

        Input: None.
        Output: a timezone-aware datetime.
        Raises: None.
        Side effects: None. Auto-delete, timestamps and retry pauses stay
            testable (T2).
        """
        ...
