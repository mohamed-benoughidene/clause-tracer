"""The encrypted ReviewStore on its own (S6-M3-T6)."""

import dataclasses
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from clause_tracer.adapters.storage import (
    Database,
    SqlCipherReviewStore,
    create_database,
    open_database,
)
from clause_tracer.core import (
    AutoDeletePolicy,
    KeySource,
    KeySourceRecord,
    PlaybookId,
    RawKind,
    ReviewId,
    ReviewStatus,
    StorageCorruptError,
    request_sha256,
)
from clause_tracer.core.tests.shapes_for_tests import (
    EchoInputs,
    make_derived_record,
    make_message_state,
    make_not_covered_read,
    make_playbook,
    make_position_check,
    make_raw_record,
    make_record,
    make_review_row,
    make_suggestion,
)

SAMPLE_KEY = bytes(range(32))
KEY_SOURCE = KeySourceRecord(
    schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
)
NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)
POLICY = AutoDeletePolicy(schema_version=1, days=7, previous_days=None, lowered_at=None)


def _store(database: Database) -> SqlCipherReviewStore:
    return SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})


def _fill(database: Database) -> None:
    store = _store(database)
    store.create_review(make_review_row("review-1", NOW))
    store.save_record(make_record("rec-1", "review-1", NOW))
    store.save_raw(make_raw_record("raw-1", "review-1"))
    store.save_derived(make_derived_record("der-1", "review-1"))
    store.save_position_check(make_position_check("review-1", "p1", NOW))
    store.save_playbook(make_playbook("pb-1"))
    store.save_auto_delete_policy(POLICY)


def test_store_survives_close_and_open(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    _fill(database)
    database.close()
    reopened = open_database(tmp_path, SAMPLE_KEY)
    try:
        store = _store(reopened)
        assert store.load_review(ReviewId("review-1")) == make_review_row("review-1", NOW)
        assert store.load_records(ReviewId("review-1")) == (make_record("rec-1", "review-1", NOW),)
        assert store.load_raw(ReviewId("review-1"), RawKind.SOURCE_FILE) == (
            make_raw_record("raw-1", "review-1"),
        )
        assert store.load_derived(ReviewId("review-1"), "key-1") == make_derived_record(
            "der-1", "review-1"
        )
        assert store.load_position_checks(ReviewId("review-1")) == (
            make_position_check("review-1", "p1", NOW),
        )
        assert store.load_playbook(PlaybookId("pb-1")) == make_playbook("pb-1")
        assert store.load_auto_delete_policy() == POLICY
    finally:
        reopened.close()


def test_wrong_input_classes_are_corrupt(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    _fill(database)
    database.close()
    reopened = open_database(tmp_path, SAMPLE_KEY)
    try:
        store = SqlCipherReviewStore(reopened, input_classes={})
        with pytest.raises(StorageCorruptError) as raised:
            store.load_records(ReviewId("review-1"))
        assert dict(raised.value.context) == {"part": "ai_record", "step": "echo"}
    finally:
        reopened.close()


def test_blob_moved_to_another_review_is_corrupt(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        store.create_review(make_review_row("review-1", NOW))
        store.create_review(make_review_row("review-2", NOW))
        store.save_raw(make_raw_record("raw-1", "review-1"))
        store.save_raw(make_raw_record("raw-2", "review-2"))
        first_blob = database.execute("SELECT blob FROM records WHERE record_id = ?", ("raw-1",))[
            0
        ][0]
        database.execute("UPDATE records SET blob = ? WHERE record_id = ?", (first_blob, "raw-2"))
        with pytest.raises(StorageCorruptError) as raised:
            store.load_raw(ReviewId("review-2"), RawKind.SOURCE_FILE)
        assert dict(raised.value.context) == {"part": "blob"}
    finally:
        database.close()


def test_failed_delete_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(_self: SqlCipherReviewStore, _review_id: ReviewId) -> None:
        raise RuntimeError("the delete failed")

    monkeypatch.setattr(SqlCipherReviewStore, "_delete_rows", refuse)
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        store.create_review(make_review_row("review-1", NOW))
        store.save_record(make_record("rec-1", "review-1", NOW))
        with pytest.raises(RuntimeError):
            store.delete_review(ReviewId("review-1"))
        assert store.load_review(ReviewId("review-1")) == make_review_row("review-1", NOW)
        assert store.load_records(ReviewId("review-1")) == (make_record("rec-1", "review-1", NOW),)
        keys = database.execute(
            "SELECT count(*) FROM review_keys WHERE review_id = ?", ("review-1",)
        )
        assert keys[0][0] == 1
    finally:
        database.close()


def test_review_without_its_key_is_swept_at_open(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    store = _store(database)
    store.create_review(make_review_row("review-1", NOW))
    store.save_record(make_record("rec-1", "review-1", NOW))
    store.save_raw(make_raw_record("raw-1", "review-1"))
    store.save_position_check(make_position_check("review-1", "p1", NOW))
    store.save_suggestion(make_suggestion("review-1", "c1", NOW))
    store.save_message_state(make_message_state("review-1", NOW))
    store.save_not_covered_read(make_not_covered_read("review-1", NOW))
    database.execute("DELETE FROM review_keys WHERE review_id = ?", ("review-1",))
    database.close()

    reopened = open_database(tmp_path, SAMPLE_KEY)
    try:
        swept = _store(reopened)
        assert swept.list_reviews() == ()
        for table in (
            "records",
            "position_checks",
            "suggestions",
            "message_states",
            "not_covered_reads",
            "reviews",
        ):
            rows = reopened.execute(
                f"SELECT count(*) FROM {table} WHERE review_id = ?", ("review-1",)
            )
            assert rows[0][0] == 0
    finally:
        reopened.close()


_DAMAGED_BLOB = b"x" * 40


def _damaged_review(database: Database, review_id: str, last_change: datetime) -> None:
    store = _store(database)
    store.create_review(make_review_row(review_id, last_change))
    database.execute("UPDATE reviews SET blob = ? WHERE review_id = ?", (_DAMAGED_BLOB, review_id))


def _plain_columns(database: Database, review_id: str) -> tuple[object, object]:
    rows = database.execute(
        "SELECT status, last_change FROM reviews WHERE review_id = ?", (review_id,)
    )
    return rows[0][0], rows[0][1]


def test_damaged_review_does_not_block_the_list(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        _damaged_review(database, "review-1", NOW)
        assert _store(database).list_reviews() == (ReviewId("review-1"),)
    finally:
        database.close()


def test_damaged_review_is_purged_when_due(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        _damaged_review(database, "review-1", NOW - timedelta(days=31))
        assert _store(database).purge_expired(NOW, 30) == (ReviewId("review-1"),)
        assert _store(database).list_reviews() == ()
    finally:
        database.close()


def test_damaged_review_is_kept_until_due(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        _damaged_review(database, "review-1", NOW - timedelta(days=29))
        assert _store(database).purge_expired(NOW, 30) == ()
        assert _store(database).list_reviews() == (ReviewId("review-1"),)
    finally:
        database.close()


def test_damaged_review_can_be_deleted(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        _damaged_review(database, "review-1", NOW)
        store = _store(database)
        store.delete_review(ReviewId("review-1"))
        assert store.list_reviews() == ()
    finally:
        database.close()


def test_plain_columns_follow_the_row(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        review = ReviewId("review-1")
        store.create_review(make_review_row("review-1", NOW))

        def check_columns() -> None:
            row = store.load_review(review)
            assert row is not None
            assert _plain_columns(database, "review-1") == (
                row.status.value,
                row.last_change.astimezone(UTC).isoformat(),
            )

        check_columns()
        store.set_status(review, ReviewStatus.RUNNING, NOW)
        check_columns()
        store.mark_changed(review, NOW + timedelta(hours=1))
        check_columns()
        store.save_position_check(make_position_check("review-1", "p1", NOW + timedelta(hours=2)))
        check_columns()
    finally:
        database.close()


def test_column_that_disagrees_is_corrupt(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        store.create_review(make_review_row("review-1", NOW))
        database.execute("UPDATE reviews SET status = 'done' WHERE review_id = ?", ("review-1",))
        with pytest.raises(StorageCorruptError) as raised:
            store.load_review(ReviewId("review-1"))
        assert dict(raised.value.context) == {"part": "review_row"}
    finally:
        database.close()


def test_last_change_is_stored_in_utc(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        offset = timezone(timedelta(hours=2))
        row = dataclasses.replace(
            make_review_row("review-1", NOW),
            last_change=datetime(2026, 11, 16, 11, 0, 0, tzinfo=offset),
        )
        store.create_review(row)
        assert _plain_columns(database, "review-1")[1] == "2026-11-16T09:00:00+00:00"
        assert store.load_review(ReviewId("review-1")) == row
    finally:
        database.close()


def test_unknown_step_is_refused_at_save(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        store.create_review(make_review_row("review-1", NOW))
        good = make_record("rec-1", "review-1", NOW)
        store.save_record(good)
        base = make_record("rec-2", "review-1", NOW)
        unknown_request = dataclasses.replace(base.request, step="unknown")
        unknown = dataclasses.replace(
            base,
            step="unknown",
            request=unknown_request,
            request_sha256=request_sha256(unknown_request),
        )
        with pytest.raises(ValueError, match="the record does not read back"):
            store.save_record(unknown)
        assert store.load_records(ReviewId("review-1")) == (good,)
    finally:
        database.close()


def test_text_that_cannot_be_encoded_is_refused(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        row = dataclasses.replace(make_review_row("review-1", NOW), name="a\udcff")
        with pytest.raises(ValueError, match="the record does not read back") as raised:
            store.create_review(row)
        assert raised.value.__context__ is None
        assert raised.value.__cause__ is None
        assert store.load_review(ReviewId("review-1")) is None
        keys = database.execute("SELECT count(*) FROM review_keys")
        assert keys[0][0] == 0
    finally:
        database.close()


def _damaged_running_review(database: Database, review_id: str, last_change: datetime) -> None:
    store = _store(database)
    store.create_review(make_review_row(review_id, last_change))
    store.set_status(ReviewId(review_id), ReviewStatus.RUNNING, last_change)
    database.execute("UPDATE reviews SET blob = ? WHERE review_id = ?", (_DAMAGED_BLOB, review_id))


def test_damaged_running_review_is_interrupted(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        _damaged_running_review(database, "review-1", NOW)
        store = _store(database)
        assert store.interrupt_running() == (ReviewId("review-1"),)
        assert _plain_columns(database, "review-1") == ("interrupted", NOW.isoformat())
        with pytest.raises(StorageCorruptError):
            store.load_review(ReviewId("review-1"))
    finally:
        database.close()


def test_damaged_interrupted_review_is_purged_when_due(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        _damaged_running_review(database, "review-1", NOW - timedelta(days=31))
        store = _store(database)
        assert store.interrupt_running() == (ReviewId("review-1"),)
        assert store.purge_expired(NOW, 30) == (ReviewId("review-1"),)
    finally:
        database.close()


def test_damaged_draft_does_not_stop_the_sweep(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        _damaged_review(database, "review-1", NOW)
        store = _store(database)
        store.create_review(make_review_row("review-2", NOW))
        store.set_status(ReviewId("review-2"), ReviewStatus.RUNNING, NOW)
        assert store.interrupt_running() == (ReviewId("review-2"),)
        assert _plain_columns(database, "review-1")[0] == "draft"
    finally:
        database.close()


def test_running_review_with_a_damaged_key_is_interrupted(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        store.create_review(make_review_row("review-1", NOW))
        store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW)
        database.execute(
            "UPDATE review_keys SET wrapped_key = ? WHERE review_id = ?",
            (_DAMAGED_BLOB, "review-1"),
        )
        assert store.interrupt_running() == (ReviewId("review-1"),)
        assert _plain_columns(database, "review-1")[0] == "interrupted"
    finally:
        database.close()


def test_database_damage_stops_the_sweep(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    try:
        store = _store(database)
        store.create_review(make_review_row("review-1", NOW))
        store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW)

        def refuse(_self: SqlCipherReviewStore, _review_id: ReviewId) -> None:
            raise StorageCorruptError({"part": "database"})

        monkeypatch.setattr(SqlCipherReviewStore, "_require_row", refuse)
        with pytest.raises(StorageCorruptError) as raised:
            store.interrupt_running()
        assert dict(raised.value.context) == {"part": "database"}
        assert _plain_columns(database, "review-1")[0] == "running"
    finally:
        database.close()
