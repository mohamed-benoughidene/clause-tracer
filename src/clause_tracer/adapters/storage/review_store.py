"""The ReviewStore on the encrypted SQLCipher file (S6-M3-T6).

Everything of one review is sealed with that review's key: its row, its
AI, raw and derived records and its position checks (open question 4).
Only ids, kinds, step names, cache keys, request hashes, schema
versions, and each review's status and date of last change stay as plain
columns, inside the encrypted file.
"""

import dataclasses
from collections.abc import Mapping
from datetime import UTC, datetime

from clause_tracer.adapters.storage.codec import decode, decode_ai_record, encode
from clause_tracer.adapters.storage.crypto import (
    associated_data,
    new_review_key,
    open_sealed,
    seal,
    unwrap_review_key,
    wrap_review_key,
)
from clause_tracer.adapters.storage.database import Database
from clause_tracer.core import (
    AiRecord,
    AutoDeletePolicy,
    ClauseId,
    Customer,
    CustomerId,
    DerivedRecord,
    DuplicateRecordError,
    MessageState,
    NewClause,
    NotCoveredRead,
    Playbook,
    PlaybookId,
    PositionCheck,
    PositionId,
    PrivacyMode,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewNotFoundError,
    ReviewRow,
    ReviewStatus,
    StarterPlaybookError,
    StepInputs,
    StorageCorruptError,
    Suggestion,
    can_move,
    is_due,
)
from clause_tracer.core.status_moves import PRIVATE_MODE_STATUSES


class SqlCipherReviewStore:
    """Keep reviews encrypted, each under its own key."""

    def __init__(
        self, database: Database, *, input_classes: Mapping[str, type[StepInputs]]
    ) -> None:
        self._database = database
        self._input_classes = input_classes
        with database.transaction():
            stored_tables = {
                str(row[0])
                for row in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            }
            for table in (
                "records",
                "position_checks",
                "suggestions",
                "new_clauses",
                "message_states",
                "not_covered_reads",
                "reviews",
            ):
                if table not in stored_tables:
                    continue
                database.execute(
                    f"DELETE FROM {table} "
                    "WHERE review_id NOT IN (SELECT review_id FROM review_keys)"
                )
        database.checkpoint()

    def create_review(self, row: ReviewRow) -> None:
        """Store a new review; it must start as a Draft (Spec 6.3)."""

        self._check_aware(row.created_at)
        self._check_aware(row.last_change)
        if not can_move(None, row.status):
            raise ValueError("a new review starts as a draft")
        review_id_is_taken = self._has_key(row.review_id) or self._has_row(row.review_id)
        if review_id_is_taken:
            raise DuplicateRecordError({"review_id": row.review_id})
        review_key = new_review_key()
        wrapped = wrap_review_key(self._database.wrap_key, review_key)
        blob = self._seal(
            review_key, "reviews", row.review_id, row.review_id, row.schema_version, row
        )
        with self._database.transaction():
            self._database.execute(
                "INSERT INTO review_keys (review_id, wrapped_key) VALUES (?, ?)",
                (row.review_id, wrapped),
            )
            self._database.execute(
                "INSERT INTO reviews (review_id, schema_version, status, last_change, blob) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    row.review_id,
                    row.schema_version,
                    row.status.value,
                    _last_change_text(row),
                    blob,
                ),
            )

    def load_review(self, review_id: ReviewId) -> ReviewRow | None:
        """Return the stored row, or None."""

        review_key = self._key(review_id)
        if review_key is None:
            return None
        rows = self._database.execute(
            "SELECT schema_version, status, last_change, blob FROM reviews WHERE review_id = ?",
            (review_id,),
        )
        if not rows:
            return None
        schema_version = int(rows[0][0])
        aad = associated_data("reviews", review_id, review_id, schema_version)
        row = decode(open_sealed(review_key, aad, bytes(rows[0][3])), ReviewRow, part="review_row")
        stored_columns = (str(rows[0][1]), str(rows[0][2]))
        if stored_columns != _plain_columns(row):
            raise StorageCorruptError({"part": "review_row"})
        return row

    def save_record(self, record: AiRecord) -> None:
        """Append one AI record; the record id is taken across every review (D1)."""

        review_key = self._require_key(record.review_id)
        if self._has_record_id(record.record_id):
            raise DuplicateRecordError({"record_id": record.record_id})
        blob = self._seal(
            review_key, "records", record.review_id, record.record_id, record.schema_version, record
        )
        self._database.execute(
            "INSERT INTO records "
            "(record_id, review_id, kind, step, request_sha256, schema_version, blob) "
            "VALUES (?, ?, 'ai', ?, ?, ?, ?)",
            (
                record.record_id,
                record.review_id,
                record.step,
                record.request_sha256,
                record.schema_version,
                blob,
            ),
        )

    def load_records(self, review_id: ReviewId) -> tuple[AiRecord, ...]:
        """Return the review's AI records in the order saved, or ()."""

        review_key = self._key(review_id)
        if review_key is None:
            return ()
        rows = self._database.execute(
            "SELECT record_id, schema_version, blob FROM records "
            "WHERE review_id = ? AND kind = 'ai' ORDER BY seq",
            (review_id,),
        )
        return tuple(
            self._open_record(review_key, review_id, str(row[0]), int(row[1]), bytes(row[2]))
            for row in rows
        )

    def set_status(self, review_id: ReviewId, status: ReviewStatus, at: datetime) -> None:
        """Move a review by the Spec 6.3 table; a move into Running restarts the clock."""

        self._check_aware(at)
        with self._database.transaction():
            row = self._require_row(review_id)
            if status is row.status:
                return
            if not can_move(row.status, status):
                raise ValueError(f"cannot move a review from {row.status} to {status}")
            last_change = row.last_change
            if status is ReviewStatus.RUNNING:
                last_change = max(last_change, at)
            new_row = dataclasses.replace(row, status=status, last_change=last_change)
            self._write_row(self._require_key(review_id), new_row)

    def set_privacy_mode(self, review_id: ReviewId, mode: PrivacyMode, at: datetime) -> None:
        """Change the private mode of a Draft or an interrupted review, and restart the clock."""

        self._check_aware(at)
        with self._database.transaction():
            row = self._require_row(review_id)
            if row.status not in PRIVATE_MODE_STATUSES:
                raise ValueError(
                    "only a Draft or an interrupted review can change its private mode"
                )
            new_row = dataclasses.replace(
                row, privacy_mode=mode, last_change=max(row.last_change, at)
            )
            self._write_row(self._require_key(review_id), new_row)

    def set_playbook_id(self, review_id: ReviewId, playbook_id: PlaybookId, at: datetime) -> None:
        """Change the playbook of a Draft, and restart the clock."""

        self._check_aware(at)
        with self._database.transaction():
            row = self._require_row(review_id)
            if row.status is not ReviewStatus.DRAFT:
                raise ValueError("only a Draft can change its playbook")
            new_row = dataclasses.replace(
                row, playbook_id=playbook_id, last_change=max(row.last_change, at)
            )
            self._write_row(self._require_key(review_id), new_row)

    def set_name(self, review_id: ReviewId, name: str, at: datetime) -> None:
        """Change the name of a review, and restart the clock."""

        self._check_aware(at)
        with self._database.transaction():
            row = self._require_row(review_id)
            new_row = dataclasses.replace(row, name=name, last_change=max(row.last_change, at))
            self._write_row(self._require_key(review_id), new_row)

    def mark_changed(self, review_id: ReviewId, at: datetime) -> None:
        """Restart the auto-delete clock, never moving it backwards."""

        self._check_aware(at)
        with self._database.transaction():
            row = self._require_row(review_id)
            new_row = dataclasses.replace(row, last_change=max(row.last_change, at))
            self._write_row(self._require_key(review_id), new_row)

    def save_raw(self, record: RawRecord) -> None:
        """Append one raw record; raw data is append-only (D1)."""

        review_key = self._require_key(record.review_id)
        if self._has_record_id(record.record_id):
            raise DuplicateRecordError({"record_id": record.record_id})
        blob = self._seal(
            review_key, "records", record.review_id, record.record_id, record.schema_version, record
        )
        self._database.execute(
            "INSERT INTO records "
            "(record_id, review_id, kind, raw_kind, schema_version, blob) "
            "VALUES (?, ?, 'raw', ?, ?, ?)",
            (
                record.record_id,
                record.review_id,
                record.kind.value,
                record.schema_version,
                blob,
            ),
        )

    def load_raw(self, review_id: ReviewId, kind: RawKind) -> tuple[RawRecord, ...]:
        """Return the review's raw records of that kind, in the order saved, or ()."""

        review_key = self._key(review_id)
        if review_key is None:
            return ()
        rows = self._database.execute(
            "SELECT record_id, schema_version, blob FROM records "
            "WHERE review_id = ? AND kind = 'raw' AND raw_kind = ? ORDER BY seq",
            (review_id, kind.value),
        )
        return tuple(
            decode(
                open_sealed(
                    review_key,
                    associated_data("records", review_id, str(row[0]), int(row[1])),
                    bytes(row[2]),
                ),
                RawRecord,
                part="raw_record",
            )
            for row in rows
        )

    def save_derived(self, record: DerivedRecord) -> None:
        """Append one derived record; its cache key is unique within its review (D2)."""

        review_key = self._require_key(record.review_id)
        if self._has_record_id(record.record_id):
            raise DuplicateRecordError({"record_id": record.record_id})
        existing = self._database.execute(
            "SELECT 1 FROM records WHERE review_id = ? AND kind = 'derived' AND cache_key = ?",
            (record.review_id, record.cache_key),
        )
        if existing:
            raise DuplicateRecordError(
                {"review_id": record.review_id, "cache_key": record.cache_key}
            )
        blob = self._seal(
            review_key, "records", record.review_id, record.record_id, record.schema_version, record
        )
        self._database.execute(
            "INSERT INTO records "
            "(record_id, review_id, kind, step, cache_key, schema_version, blob) "
            "VALUES (?, ?, 'derived', ?, ?, ?, ?)",
            (
                record.record_id,
                record.review_id,
                record.step,
                record.cache_key,
                record.schema_version,
                blob,
            ),
        )

    def load_derived(self, review_id: ReviewId, cache_key: str) -> DerivedRecord | None:
        """Return the derived record with that cache key, or None."""

        rows = self._derived_rows(review_id, "cache_key = ? ORDER BY seq", (review_id, cache_key))
        return rows[0] if rows else None

    def load_latest_derived(self, review_id: ReviewId, step: str) -> DerivedRecord | None:
        """Return the last saved derived record of that step, or None."""

        rows = self._derived_rows(review_id, "step = ? ORDER BY seq DESC", (review_id, step))
        return rows[0] if rows else None

    def save_position_check(self, check: PositionCheck) -> None:
        """Store the user's check for one position, replacing any stored check."""

        self._check_aware(check.changed_at)
        with self._database.transaction():
            review_key = self._require_key(check.review_id)
            row = self._require_row(check.review_id)
            new_row = dataclasses.replace(row, last_change=max(row.last_change, check.changed_at))
            blob = self._seal(
                review_key,
                "position_checks",
                check.review_id,
                check.position_id,
                check.schema_version,
                check,
            )
            self._database.execute(
                "INSERT INTO position_checks "
                "(review_id, position_id, schema_version, blob) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (review_id, position_id) DO UPDATE SET "
                "schema_version = excluded.schema_version, blob = excluded.blob",
                (check.review_id, check.position_id, check.schema_version, blob),
            )
            self._write_row(review_key, new_row)

    def load_position_checks(self, review_id: ReviewId) -> tuple[PositionCheck, ...]:
        """Return the review's checks, sorted by position id, or ()."""

        review_key = self._key(review_id)
        if review_key is None:
            return ()
        rows = self._database.execute(
            "SELECT position_id, schema_version, blob FROM position_checks WHERE review_id = ?",
            (review_id,),
        )
        checks = [
            decode(
                open_sealed(
                    review_key,
                    associated_data("position_checks", review_id, str(row[0]), int(row[1])),
                    bytes(row[2]),
                ),
                PositionCheck,
                part="position_check",
            )
            for row in rows
        ]
        return tuple(sorted(checks, key=lambda check: check.position_id))

    def save_suggestion(self, suggestion: Suggestion) -> None:
        """Store the AI's rewrite of one clause, replacing any stored one."""

        self._check_aware(suggestion.changed_at)
        with self._database.transaction():
            review_key = self._require_key(suggestion.review_id)
            row = self._require_row(suggestion.review_id)
            new_row = dataclasses.replace(
                row, last_change=max(row.last_change, suggestion.changed_at)
            )
            blob = self._seal(
                review_key,
                "suggestions",
                suggestion.review_id,
                suggestion.clause_id,
                suggestion.schema_version,
                suggestion,
            )
            self._database.execute(
                "INSERT INTO suggestions "
                "(review_id, clause_id, schema_version, blob) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (review_id, clause_id) DO UPDATE SET "
                "schema_version = excluded.schema_version, blob = excluded.blob",
                (suggestion.review_id, suggestion.clause_id, suggestion.schema_version, blob),
            )
            self._write_row(review_key, new_row)

    def load_suggestions(self, review_id: ReviewId) -> tuple[Suggestion, ...]:
        """Return the review's suggestions, sorted by clause id, or ()."""

        review_key = self._key(review_id)
        if review_key is None:
            return ()
        rows = self._database.execute(
            "SELECT clause_id, schema_version, blob FROM suggestions WHERE review_id = ?",
            (review_id,),
        )
        suggestions = [
            decode(
                open_sealed(
                    review_key,
                    associated_data("suggestions", review_id, str(row[0]), int(row[1])),
                    bytes(row[2]),
                ),
                Suggestion,
                part="suggestion",
            )
            for row in rows
        ]
        return tuple(sorted(suggestions, key=lambda suggestion: suggestion.clause_id))

    def save_new_clause(self, clause: NewClause) -> None:
        """Store the AI's new clause for one position, replacing any stored one."""

        self._check_aware(clause.changed_at)
        with self._database.transaction():
            review_key = self._require_key(clause.review_id)
            row = self._require_row(clause.review_id)
            new_row = dataclasses.replace(row, last_change=max(row.last_change, clause.changed_at))
            blob = self._seal(
                review_key,
                "new_clauses",
                clause.review_id,
                clause.position_id,
                clause.schema_version,
                clause,
            )
            self._database.execute(
                "INSERT INTO new_clauses "
                "(review_id, position_id, schema_version, blob) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (review_id, position_id) DO UPDATE SET "
                "schema_version = excluded.schema_version, blob = excluded.blob",
                (clause.review_id, clause.position_id, clause.schema_version, blob),
            )
            self._write_row(review_key, new_row)

    def load_new_clauses(self, review_id: ReviewId) -> tuple[NewClause, ...]:
        """Return the review's new clauses, sorted by position id, or ()."""

        review_key = self._key(review_id)
        if review_key is None:
            return ()
        rows = self._database.execute(
            "SELECT position_id, schema_version, blob FROM new_clauses WHERE review_id = ?",
            (review_id,),
        )
        clauses = [
            decode(
                open_sealed(
                    review_key,
                    associated_data("new_clauses", review_id, str(row[0]), int(row[1])),
                    bytes(row[2]),
                ),
                NewClause,
                part="new_clause",
            )
            for row in rows
        ]
        return tuple(sorted(clauses, key=lambda clause: clause.position_id))

    def delete_new_clause(self, review_id: ReviewId, position_id: PositionId) -> None:
        """Remove that new clause; a missing one or review does nothing (I8)."""

        if not self._has_key(review_id):
            return
        self._database.execute(
            "DELETE FROM new_clauses WHERE review_id = ? AND position_id = ?",
            (review_id, position_id),
        )

    def delete_suggestion(self, review_id: ReviewId, clause_id: ClauseId) -> None:
        """Remove that suggestion; a missing one or review does nothing (I8)."""

        if not self._has_key(review_id):
            return
        self._database.execute(
            "DELETE FROM suggestions WHERE review_id = ? AND clause_id = ?",
            (review_id, clause_id),
        )

    def save_message_state(self, state: MessageState) -> None:
        """Store the review's message state, replacing any stored state."""

        self._check_aware(state.changed_at)
        with self._database.transaction():
            review_key = self._require_key(state.review_id)
            row = self._require_row(state.review_id)
            new_row = dataclasses.replace(row, last_change=max(row.last_change, state.changed_at))
            blob = self._seal(
                review_key,
                "message_states",
                state.review_id,
                "message",
                state.schema_version,
                state,
            )
            self._database.execute(
                "INSERT INTO message_states (review_id, schema_version, blob) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT (review_id) DO UPDATE SET "
                "schema_version = excluded.schema_version, blob = excluded.blob",
                (state.review_id, state.schema_version, blob),
            )
            self._write_row(review_key, new_row)

    def load_message_state(self, review_id: ReviewId) -> MessageState | None:
        """Return the saved message state, or None."""

        review_key = self._key(review_id)
        if review_key is None:
            return None
        rows = self._database.execute(
            "SELECT schema_version, blob FROM message_states WHERE review_id = ?",
            (review_id,),
        )
        if not rows:
            return None
        return decode(
            open_sealed(
                review_key,
                associated_data("message_states", review_id, "message", int(rows[0][0])),
                bytes(rows[0][1]),
            ),
            MessageState,
            part="message_state",
        )

    def save_not_covered_read(self, state: NotCoveredRead) -> None:
        """Store the review's not-covered tick, replacing any stored record."""

        self._check_aware(state.changed_at)
        with self._database.transaction():
            review_key = self._require_key(state.review_id)
            row = self._require_row(state.review_id)
            new_row = dataclasses.replace(row, last_change=max(row.last_change, state.changed_at))
            blob = self._seal(
                review_key,
                "not_covered_reads",
                state.review_id,
                "not_covered_read",
                state.schema_version,
                state,
            )
            self._database.execute(
                "INSERT INTO not_covered_reads (review_id, schema_version, blob) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT (review_id) DO UPDATE SET "
                "schema_version = excluded.schema_version, blob = excluded.blob",
                (state.review_id, state.schema_version, blob),
            )
            self._write_row(review_key, new_row)

    def load_not_covered_read(self, review_id: ReviewId) -> NotCoveredRead | None:
        """Return the not-covered record, or None."""

        review_key = self._key(review_id)
        if review_key is None:
            return None
        rows = self._database.execute(
            "SELECT schema_version, blob FROM not_covered_reads WHERE review_id = ?",
            (review_id,),
        )
        if not rows:
            return None
        return decode(
            open_sealed(
                review_key,
                associated_data(
                    "not_covered_reads", review_id, "not_covered_read", int(rows[0][0])
                ),
                bytes(rows[0][1]),
            ),
            NotCoveredRead,
            part="not_covered_read",
        )

    def delete_not_covered_read(self, review_id: ReviewId) -> None:
        """Remove the record; a missing one or review does nothing (I8), and the clock stays."""

        if not self._has_key(review_id):
            return
        self._database.execute("DELETE FROM not_covered_reads WHERE review_id = ?", (review_id,))

    def save_playbook(self, playbook: Playbook) -> None:
        """Store a playbook; a starter cannot be changed (Q-B5)."""

        stored = self.load_playbook(playbook.id)
        stored_is_starter = stored is not None and stored.starter
        if stored_is_starter:
            if stored != playbook:
                raise StarterPlaybookError({"playbook_id": playbook.id})
            return
        self._database.execute(
            "INSERT INTO playbooks (playbook_id, json) VALUES (?, ?) "
            "ON CONFLICT (playbook_id) DO UPDATE SET json = excluded.json",
            (playbook.id, _checked_bytes(playbook, self._input_classes)),
        )

    def load_playbook(self, playbook_id: PlaybookId) -> Playbook | None:
        """Return the stored playbook, or None."""

        rows = self._database.execute(
            "SELECT json FROM playbooks WHERE playbook_id = ?", (playbook_id,)
        )
        if not rows:
            return None
        return decode(bytes(rows[0][0]), Playbook, part="playbook")

    def list_playbooks(self) -> tuple[Playbook, ...]:
        """Return every playbook, sorted by id."""

        rows = self._database.execute("SELECT playbook_id, json FROM playbooks")
        playbooks = [decode(bytes(row[1]), Playbook, part="playbook") for row in rows]
        return tuple(sorted(playbooks, key=lambda playbook: playbook.id))

    def delete_playbook(self, playbook_id: PlaybookId) -> None:
        """Remove a playbook; a starter cannot be deleted, and a missing id does nothing (I8)."""

        stored = self.load_playbook(playbook_id)
        if stored is None:
            return
        if stored.starter:
            raise StarterPlaybookError({"playbook_id": playbook_id})
        self._database.execute("DELETE FROM playbooks WHERE playbook_id = ?", (playbook_id,))

    def save_customer(self, customer: Customer) -> None:
        """Store a customer, replacing the one with the same id."""

        self._database.execute(
            "INSERT INTO customers (customer_id, json) VALUES (?, ?) "
            "ON CONFLICT (customer_id) DO UPDATE SET json = excluded.json",
            (customer.id, _checked_bytes(customer, self._input_classes)),
        )

    def load_customer(self, customer_id: CustomerId) -> Customer | None:
        """Return the customer, or None."""

        rows = self._database.execute(
            "SELECT json FROM customers WHERE customer_id = ?", (customer_id,)
        )
        if not rows:
            return None
        return decode(bytes(rows[0][0]), Customer, part="customer")

    def list_customers(self) -> tuple[Customer, ...]:
        """Return every customer, sorted by folded name, then by id."""

        rows = self._database.execute("SELECT json FROM customers")
        customers = [decode(bytes(row[0]), Customer, part="customer") for row in rows]
        return tuple(
            sorted(customers, key=lambda customer: (customer.name.casefold(), customer.id))
        )

    def delete_customer(self, customer_id: CustomerId) -> None:
        """Remove the customer and unlink its playbooks; a missing id does nothing (I8)."""

        with self._database.transaction():
            self._database.execute("DELETE FROM customers WHERE customer_id = ?", (customer_id,))
            for playbook in self.list_playbooks():
                if playbook.customer_id == customer_id:
                    self.save_playbook(dataclasses.replace(playbook, customer_id=None))

    def load_auto_delete_policy(self) -> AutoDeletePolicy | None:
        """Return the stored policy, or None when none was saved."""

        rows = self._database.execute("SELECT json FROM auto_delete_policy WHERE slot = 1")
        if not rows:
            return None
        return decode(bytes(rows[0][0]), AutoDeletePolicy, part="auto_delete_policy")

    def save_auto_delete_policy(self, policy: AutoDeletePolicy) -> None:
        """Replace the stored policy."""

        self._database.execute(
            "INSERT INTO auto_delete_policy (slot, json) VALUES (1, ?) "
            "ON CONFLICT (slot) DO UPDATE SET json = excluded.json",
            (_checked_bytes(policy, self._input_classes),),
        )

    def list_reviews(self) -> tuple[ReviewId, ...]:
        """Return the sorted ids of every review that has a key row. It opens no blob."""

        rows = self._database.execute(
            "SELECT reviews.review_id FROM reviews "
            "JOIN review_keys ON review_keys.review_id = reviews.review_id"
        )
        return tuple(sorted(ReviewId(str(row[0])) for row in rows))

    def delete_review(self, review_id: ReviewId) -> None:
        """Remove the review, its records and its checks; a missing review does nothing (I8)."""

        if not self._has_key(review_id):
            return
        with self._database.transaction():
            self._delete_key(review_id)
            self._delete_rows(review_id)
        self._database.checkpoint()

    def purge_expired(self, now: datetime, auto_delete_days: int) -> tuple[ReviewId, ...]:
        """Delete every review due under the auto-delete rules; return their ids, sorted."""

        rows = self._database.execute(
            "SELECT reviews.review_id, reviews.status, reviews.last_change FROM reviews "
            "JOIN review_keys ON review_keys.review_id = reviews.review_id"
        )
        due = [
            ReviewId(str(row[0]))
            for row in rows
            if _is_due_columns(str(row[1]), str(row[2]), now, auto_delete_days)
        ]
        for review_id in due:
            self.delete_review(review_id)
        return tuple(sorted(due))

    def interrupt_running(self) -> tuple[ReviewId, ...]:
        """Move every Running review to Interrupted; return their ids, sorted."""

        with self._database.transaction():
            rows = self._database.execute(
                "SELECT reviews.review_id FROM reviews "
                "JOIN review_keys ON review_keys.review_id = reviews.review_id "
                "WHERE reviews.status = ?",
                (ReviewStatus.RUNNING.value,),
            )
            review_ids = tuple(sorted(ReviewId(str(row[0])) for row in rows))
            for review_id in review_ids:
                try:
                    row = self._require_row(review_id)
                    self._write_row(
                        self._require_key(review_id),
                        dataclasses.replace(row, status=ReviewStatus.INTERRUPTED),
                    )
                except StorageCorruptError as error:
                    if error.context.get("part") == "database":
                        raise
                    self._database.execute(
                        "UPDATE reviews SET status = ? WHERE review_id = ?",
                        (ReviewStatus.INTERRUPTED.value, review_id),
                    )
        return review_ids

    def _delete_key(self, review_id: ReviewId) -> None:
        self._database.execute("DELETE FROM review_keys WHERE review_id = ?", (review_id,))

    def _delete_rows(self, review_id: ReviewId) -> None:
        for table in (
            "records",
            "position_checks",
            "suggestions",
            "new_clauses",
            "message_states",
            "not_covered_reads",
            "reviews",
        ):
            self._database.execute(f"DELETE FROM {table} WHERE review_id = ?", (review_id,))

    def _derived_rows(
        self, review_id: ReviewId, condition: str, parameters: tuple[object, ...]
    ) -> list[DerivedRecord]:
        review_key = self._key(review_id)
        if review_key is None:
            return []
        rows = self._database.execute(
            "SELECT record_id, schema_version, blob FROM records "
            f"WHERE review_id = ? AND kind = 'derived' AND {condition}",
            parameters,
        )
        return [
            decode(
                open_sealed(
                    review_key,
                    associated_data("records", review_id, str(row[0]), int(row[1])),
                    bytes(row[2]),
                ),
                DerivedRecord,
                part="derived_record",
            )
            for row in rows
        ]

    def _open_record(
        self, review_key: bytes, review_id: ReviewId, item_id: str, schema_version: int, blob: bytes
    ) -> AiRecord:
        aad = associated_data("records", review_id, item_id, schema_version)
        return decode_ai_record(open_sealed(review_key, aad, blob), self._input_classes)

    def _write_row(self, review_key: bytes, row: ReviewRow) -> None:
        blob = self._seal(
            review_key, "reviews", row.review_id, row.review_id, row.schema_version, row
        )
        self._database.execute(
            "UPDATE reviews SET schema_version = ?, status = ?, last_change = ?, blob = ? "
            "WHERE review_id = ?",
            (
                row.schema_version,
                row.status.value,
                _last_change_text(row),
                blob,
                row.review_id,
            ),
        )

    def _require_row(self, review_id: ReviewId) -> ReviewRow:
        row = self.load_review(review_id)
        if row is None:
            raise ReviewNotFoundError({"review_id": review_id})
        return row

    def _key(self, review_id: ReviewId) -> bytes | None:
        rows = self._database.execute(
            "SELECT wrapped_key FROM review_keys WHERE review_id = ?", (review_id,)
        )
        if not rows:
            return None
        return unwrap_review_key(self._database.wrap_key, bytes(rows[0][0]))

    def _require_key(self, review_id: ReviewId) -> bytes:
        review_key = self._key(review_id)
        if review_key is None:
            raise ReviewNotFoundError({"review_id": review_id})
        return review_key

    def _has_key(self, review_id: ReviewId) -> bool:
        rows = self._database.execute("SELECT 1 FROM review_keys WHERE review_id = ?", (review_id,))
        return bool(rows)

    def _has_row(self, review_id: ReviewId) -> bool:
        rows = self._database.execute("SELECT 1 FROM reviews WHERE review_id = ?", (review_id,))
        return bool(rows)

    def _has_record_id(self, record_id: object) -> bool:
        rows = self._database.execute("SELECT 1 FROM records WHERE record_id = ?", (record_id,))
        return bool(rows)

    def _seal(
        self,
        review_key: bytes,
        table: str,
        review_id: ReviewId,
        item_id: str,
        schema_version: int,
        shape: object,
    ) -> bytes:
        aad = associated_data(table, review_id, item_id, schema_version)
        return seal(review_key, aad, _checked_bytes(shape, self._input_classes))

    @staticmethod
    def _check_aware(at: datetime) -> None:
        if at.tzinfo is None:
            raise ValueError("datetime must be timezone-aware")


def _last_change_text(row: ReviewRow) -> str:
    """The last change as UTC text, the form of the plain column."""

    return row.last_change.astimezone(UTC).isoformat()


def _plain_columns(row: ReviewRow) -> tuple[str, str]:
    """The status and last change of a row, written as the plain columns hold them."""

    return row.status.value, _last_change_text(row)


def _is_due_columns(status: str, last_change: str, now: datetime, days: int) -> bool:
    """True when a stored review that is not Running is due, read from its plain columns."""

    if status == ReviewStatus.RUNNING.value:
        return False
    return is_due(datetime.fromisoformat(last_change), days, now)


def _checked_bytes(shape: object, input_classes: Mapping[str, type[StepInputs]]) -> bytes:
    """Encode a shape and read the bytes back; a shape that does not read back is refused."""

    data = b""
    does_not_read_back = False
    try:
        data = encode(shape)
        if isinstance(shape, AiRecord):
            decode_ai_record(data, input_classes)
        else:
            decode(data, type(shape), part="shape")
    except (ValueError, TypeError, StorageCorruptError):
        does_not_read_back = True
    if does_not_read_back:
        raise ValueError("the record does not read back")
    return data
