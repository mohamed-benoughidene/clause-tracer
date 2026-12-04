"""The encrypted ReviewStore on its own (S6-M3-T6)."""

from datetime import UTC, datetime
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
    StorageCorruptError,
)
from clause_tracer.core.tests.shapes_for_tests import (
    EchoInputs,
    make_derived_record,
    make_playbook,
    make_position_check,
    make_raw_record,
    make_record,
    make_review_row,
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
    database.execute("DELETE FROM review_keys WHERE review_id = ?", ("review-1",))
    database.close()

    reopened = open_database(tmp_path, SAMPLE_KEY)
    try:
        swept = _store(reopened)
        assert swept.list_reviews() == ()
        for table in ("records", "position_checks", "reviews"):
            rows = reopened.execute(
                f"SELECT count(*) FROM {table} WHERE review_id = ?", ("review-1",)
            )
            assert rows[0][0] == 0
    finally:
        reopened.close()
