"""The ReviewStore behaviour suite (S1-M4-T7, T3, ADR 0006).

Run against the in-memory fake and the real encrypted store in a
temporary folder.
"""

import dataclasses
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest

from clause_tracer.adapters.storage import SqlCipherReviewStore, create_database
from clause_tracer.core import (
    AutoDeletePolicy,
    CheckDecision,
    ClauseId,
    CustomerId,
    DuplicateRecordError,
    InMemoryReviewStore,
    KeySource,
    KeySourceRecord,
    Level,
    PlaybookId,
    PositionId,
    PrivacyMode,
    RawKind,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    ReviewStore,
    StarterPlaybookError,
    SuggestionFlag,
    SuggestionState,
    Wording,
    WrittenBy,
)
from clause_tracer.core.tests.shapes_for_tests import (
    EchoInputs,
    make_customer,
    make_derived_record,
    make_message_state,
    make_new_clause,
    make_not_covered_read,
    make_playbook,
    make_position_check,
    make_raw_record,
    make_record,
    make_review_row,
    make_suggestion,
)

NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)
SAMPLE_KEY = bytes(range(32))
KEY_SOURCE = KeySourceRecord(
    schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
)


@pytest.fixture(params=["in_memory", "sqlcipher"])
def review_store(request: pytest.FixtureRequest) -> Iterator[ReviewStore]:
    if request.param == "in_memory":
        yield InMemoryReviewStore()
        return
    if request.param == "sqlcipher":
        tmp_path = request.getfixturevalue("tmp_path")
        database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
        yield SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})
        database.close()
        return
    raise AssertionError(f"unknown review store param {request.param}")


def _add_review(store: ReviewStore, review_id: str, last_change: datetime = NOW) -> None:
    store.create_review(make_review_row(review_id, last_change))


def test_saved_record_loads_back_equal(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    record = make_record("rec-1", "review-1", NOW)
    review_store.save_record(record)
    assert review_store.load_records(ReviewId("review-1")) == (record,)


def test_records_load_in_save_order(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    first = make_record("rec-1", "review-1", NOW)
    second = make_record("rec-2", "review-1", NOW + timedelta(minutes=1))
    review_store.save_record(second)
    review_store.save_record(first)
    assert review_store.load_records(ReviewId("review-1")) == (second, first)


def test_duplicate_record_id_raises(review_store: ReviewStore) -> None:
    # Append-only (D1): the id is taken across every review.
    _add_review(review_store, "review-1")
    _add_review(review_store, "review-2")
    review_store.save_record(make_record("rec-1", "review-1", NOW))
    with pytest.raises(DuplicateRecordError) as raised:
        review_store.save_record(make_record("rec-1", "review-2", NOW))
    assert raised.value.context["record_id"] == "rec-1"


def test_unknown_review_has_no_records(review_store: ReviewStore) -> None:
    assert review_store.load_records(ReviewId("no-such-review")) == ()


def test_list_reviews_is_sorted(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-2")
    _add_review(review_store, "review-10")
    _add_review(review_store, "review-1")
    expected = (ReviewId("review-1"), ReviewId("review-10"), ReviewId("review-2"))
    assert review_store.list_reviews() == expected


def test_delete_review_twice_succeeds(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_record(make_record("rec-1", "review-1", NOW))
    review_store.delete_review(ReviewId("review-1"))
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.list_reviews() == ()


def test_delete_removes_the_records(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_record(make_record("rec-1", "review-1", NOW))
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_records(ReviewId("review-1")) == ()


def test_purge_removes_only_due_reviews(review_store: ReviewStore) -> None:
    # A review's last change is its row's last_change (stage 6).
    _add_review(review_store, "review-late", NOW - timedelta(days=31))
    _add_review(review_store, "review-early", NOW - timedelta(days=29))
    assert review_store.purge_expired(NOW, 30) == (ReviewId("review-late"),)
    assert review_store.list_reviews() == (ReviewId("review-early"),)


def test_purge_with_nothing_due_returns_empty(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1", NOW - timedelta(days=29))
    assert review_store.purge_expired(NOW, 30) == ()
    assert review_store.list_reviews() == (ReviewId("review-1"),)


def test_purge_with_clock_behind_removes_nothing(review_store: ReviewStore) -> None:
    # Spec 9: a clock behind the last change deletes nothing.
    _add_review(review_store, "review-1", NOW)
    before = NOW - timedelta(days=365)
    assert review_store.purge_expired(before, 7) == ()
    assert review_store.list_reviews() == (ReviewId("review-1"),)


def test_save_record_for_unknown_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError) as raised:
        review_store.save_record(make_record("rec-1", "review-1", NOW))
    assert raised.value.context["review_id"] == "review-1"


def test_created_review_loads_back_equal(review_store: ReviewStore) -> None:
    row = make_review_row("review-1", NOW)
    review_store.create_review(row)
    assert review_store.load_review(ReviewId("review-1")) == row


def test_load_unknown_review_is_none(review_store: ReviewStore) -> None:
    assert review_store.load_review(ReviewId("review-1")) is None


def test_create_twice_raises(review_store: ReviewStore) -> None:
    review_store.create_review(make_review_row("review-1", NOW))
    with pytest.raises(DuplicateRecordError) as raised:
        review_store.create_review(make_review_row("review-1", NOW))
    assert raised.value.context["review_id"] == "review-1"


def test_new_review_must_be_a_draft(review_store: ReviewStore) -> None:
    running = dataclasses.replace(make_review_row("review-1", NOW), status=ReviewStatus.RUNNING)
    with pytest.raises(ValueError, match="a new review starts as a draft"):
        review_store.create_review(running)


def test_list_reviews_includes_a_review_with_no_records(
    review_store: ReviewStore,
) -> None:
    _add_review(review_store, "review-1")
    assert review_store.list_reviews() == (ReviewId("review-1"),)


def test_delete_removes_the_row(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_review(ReviewId("review-1")) is None


def test_status_moves_follow_the_table(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW)
    running = review_store.load_review(ReviewId("review-1"))
    assert running is not None and running.status is ReviewStatus.RUNNING
    review_store.set_status(ReviewId("review-1"), ReviewStatus.READY_TO_CHECK, NOW)
    ready = review_store.load_review(ReviewId("review-1"))
    assert ready is not None and ready.status is ReviewStatus.READY_TO_CHECK


def test_illegal_move_raises_and_changes_nothing(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    before = review_store.load_review(ReviewId("review-1"))
    with pytest.raises(ValueError, match="cannot move a review from draft to ready_to_check"):
        review_store.set_status(ReviewId("review-1"), ReviewStatus.READY_TO_CHECK, NOW)
    assert review_store.load_review(ReviewId("review-1")) == before


def test_same_status_changes_nothing(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    before = review_store.load_review(ReviewId("review-1"))
    review_store.set_status(ReviewId("review-1"), ReviewStatus.DRAFT, NOW + timedelta(days=5))
    assert review_store.load_review(ReviewId("review-1")) == before


def test_set_status_of_unknown_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW)


def test_move_into_running_restarts_the_clock(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW + timedelta(days=5))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=5)


def test_other_moves_keep_the_clock(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW + timedelta(days=1))
    review_store.set_status(
        ReviewId("review-1"), ReviewStatus.READY_TO_CHECK, NOW + timedelta(days=2)
    )
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=1)

    _add_review(review_store, "review-2")
    review_store.set_status(ReviewId("review-2"), ReviewStatus.RUNNING, NOW + timedelta(days=1))
    review_store.set_status(ReviewId("review-2"), ReviewStatus.INTERRUPTED, NOW + timedelta(days=2))
    second = review_store.load_review(ReviewId("review-2"))
    assert second is not None and second.last_change == NOW + timedelta(days=1)


def test_mark_changed_restarts_the_clock(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.mark_changed(ReviewId("review-1"), NOW + timedelta(days=3))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=3)


def test_private_mode_of_a_draft_can_change(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.set_privacy_mode(ReviewId("review-1"), PrivacyMode.OFF, NOW + timedelta(days=1))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None
    assert row.privacy_mode is PrivacyMode.OFF
    assert row.last_change == NOW + timedelta(days=1)


def test_private_mode_of_a_review_that_has_started_is_refused(
    review_store: ReviewStore,
) -> None:
    _add_review(review_store, "review-1")
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW)
    with pytest.raises(ValueError, match="only a Draft"):
        review_store.set_privacy_mode(ReviewId("review-1"), PrivacyMode.OFF, NOW)
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.privacy_mode is PrivacyMode.ON


def _move_along(store: ReviewStore, review_id: str, path: tuple[ReviewStatus, ...]) -> None:
    for status in path:
        store.set_status(ReviewId(review_id), status, NOW)


def test_private_mode_of_an_interrupted_review_can_change(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    _move_along(review_store, "review-1", (ReviewStatus.RUNNING, ReviewStatus.INTERRUPTED))
    review_store.set_privacy_mode(ReviewId("review-1"), PrivacyMode.OFF, NOW + timedelta(days=1))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None
    assert row.privacy_mode is PrivacyMode.OFF
    assert row.status is ReviewStatus.INTERRUPTED
    assert row.last_change == NOW + timedelta(days=1)


@pytest.mark.parametrize(
    "path",
    [
        (ReviewStatus.RUNNING, ReviewStatus.READY_TO_CHECK),
        (ReviewStatus.RUNNING, ReviewStatus.READY_TO_CHECK, ReviewStatus.DONE),
        (ReviewStatus.RUNNING, ReviewStatus.FAILED),
    ],
    ids=["ready", "done", "failed"],
)
def test_private_mode_of_a_review_in_another_status_is_refused(
    review_store: ReviewStore, path: tuple[ReviewStatus, ...]
) -> None:
    _add_review(review_store, "review-1")
    _move_along(review_store, "review-1", path)
    with pytest.raises(ValueError, match="only a Draft"):
        review_store.set_privacy_mode(ReviewId("review-1"), PrivacyMode.OFF, NOW)
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.privacy_mode is PrivacyMode.ON


def test_private_mode_of_unknown_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.set_privacy_mode(ReviewId("review-1"), PrivacyMode.OFF, NOW)


def test_set_playbook_id_changes_the_row(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.set_playbook_id(ReviewId("review-1"), PlaybookId("playbook-2"), NOW)
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.playbook_id == PlaybookId("playbook-2")


def test_set_playbook_id_restarts_the_clock(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.set_playbook_id(
        ReviewId("review-1"), PlaybookId("playbook-2"), NOW + timedelta(days=2)
    )
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=2)


def test_set_playbook_id_of_a_missing_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.set_playbook_id(ReviewId("review-1"), PlaybookId("playbook-2"), NOW)


def test_set_playbook_id_of_a_review_that_is_not_a_draft_raises(
    review_store: ReviewStore,
) -> None:
    _add_review(review_store, "review-1")
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW)
    with pytest.raises(ValueError, match="only a Draft can change its playbook"):
        review_store.set_playbook_id(ReviewId("review-1"), PlaybookId("playbook-2"), NOW)
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.playbook_id == make_review_row("review-1", NOW).playbook_id


def test_set_playbook_id_with_a_naive_time_raises(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    naive = NOW.replace(tzinfo=None)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.set_playbook_id(ReviewId("review-1"), PlaybookId("playbook-2"), naive)


def test_set_name_changes_the_row_in_any_status(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW)
    review_store.set_name(ReviewId("review-1"), "Atlas retainer", NOW + timedelta(days=2))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None
    assert (row.name, row.status) == ("Atlas retainer", ReviewStatus.RUNNING)
    assert row.last_change == NOW + timedelta(days=2)


def test_set_name_of_a_missing_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.set_name(ReviewId("review-1"), "Atlas retainer", NOW)


def test_set_name_with_a_naive_time_raises(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.set_name(ReviewId("review-1"), "Atlas retainer", NOW.replace(tzinfo=None))


def test_clock_behind_never_moves_the_last_change_back(
    review_store: ReviewStore,
) -> None:
    _add_review(review_store, "review-1")
    review_store.mark_changed(ReviewId("review-1"), NOW - timedelta(days=10))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW - timedelta(days=10))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW


def test_mark_changed_of_unknown_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.mark_changed(ReviewId("review-1"), NOW)


def test_naive_time_raises(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    naive = NOW.replace(tzinfo=None)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, naive)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.mark_changed(ReviewId("review-1"), naive)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.set_privacy_mode(ReviewId("review-1"), PrivacyMode.OFF, naive)


def test_purge_skips_a_running_review(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1", NOW - timedelta(days=40))
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW - timedelta(days=40))
    assert review_store.purge_expired(NOW, 30) == ()
    assert review_store.list_reviews() == (ReviewId("review-1"),)


def test_purge_reads_the_row_not_the_records(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1", NOW - timedelta(days=40))
    review_store.save_record(make_record("rec-1", "review-1", NOW - timedelta(days=40)))
    review_store.mark_changed(ReviewId("review-1"), NOW - timedelta(days=1))
    assert review_store.purge_expired(NOW, 30) == ()


def test_purge_removes_a_due_review_with_no_records(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1", NOW - timedelta(days=31))
    assert review_store.purge_expired(NOW, 30) == (ReviewId("review-1"),)


def test_raw_record_loads_back_equal(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    record = make_raw_record("raw-1", "review-1")
    review_store.save_raw(record)
    assert review_store.load_raw(ReviewId("review-1"), RawKind.SOURCE_FILE) == (record,)


def test_raw_records_load_by_kind_in_save_order(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    first = make_raw_record("raw-1", "review-1")
    second = make_raw_record("raw-2", "review-1")
    confirmed = make_raw_record("raw-3", "review-1", RawKind.CONFIRMED_PLACEHOLDERS)
    for record in (second, confirmed, first):
        review_store.save_raw(record)
    assert review_store.load_raw(ReviewId("review-1"), RawKind.SOURCE_FILE) == (
        second,
        first,
    )


def test_raw_for_unknown_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.save_raw(make_raw_record("raw-1", "review-1"))


def test_record_ids_are_one_space(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_record(make_record("rec-1", "review-1", NOW))
    with pytest.raises(DuplicateRecordError) as raw_raised:
        review_store.save_raw(make_raw_record("rec-1", "review-1"))
    assert raw_raised.value.context["record_id"] == "rec-1"
    with pytest.raises(DuplicateRecordError) as derived_raised:
        review_store.save_derived(make_derived_record("rec-1", "review-1"))
    assert derived_raised.value.context["record_id"] == "rec-1"


def test_derived_record_loads_by_cache_key(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    record = make_derived_record("der-1", "review-1")
    review_store.save_derived(record)
    assert review_store.load_derived(ReviewId("review-1"), "key-1") == record


def test_missing_derived_record_is_none(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    assert review_store.load_derived(ReviewId("review-1"), "key-1") is None


def test_same_cache_key_twice_raises(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_derived(make_derived_record("der-1", "review-1"))
    with pytest.raises(DuplicateRecordError) as raised:
        review_store.save_derived(make_derived_record("der-2", "review-1"))
    assert raised.value.context["review_id"] == "review-1"
    assert raised.value.context["cache_key"] == "key-1"


def test_same_cache_key_in_two_reviews_is_allowed(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    _add_review(review_store, "review-2")
    review_store.save_derived(make_derived_record("der-1", "review-1"))
    review_store.save_derived(make_derived_record("der-2", "review-2"))


def test_latest_derived_is_the_last_saved(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    first = make_derived_record("der-1", "review-1", cache_key="key-1")
    second = make_derived_record("der-2", "review-1", cache_key="key-2")
    review_store.save_derived(first)
    review_store.save_derived(second)
    assert review_store.load_latest_derived(ReviewId("review-1"), "split") == second


def test_missing_latest_derived_is_none(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    assert review_store.load_latest_derived(ReviewId("review-1"), "split") is None


def test_derived_for_unknown_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.save_derived(make_derived_record("der-1", "review-1"))


def test_delete_removes_raw_and_derived(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_raw(make_raw_record("raw-1", "review-1"))
    review_store.save_derived(make_derived_record("der-1", "review-1"))
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_raw(ReviewId("review-1"), RawKind.SOURCE_FILE) == ()
    assert review_store.load_derived(ReviewId("review-1"), "key-1") is None


def test_deleted_review_frees_its_record_ids(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_record(make_record("rec-1", "review-1", NOW))
    review_store.save_raw(make_raw_record("raw-1", "review-1"))
    review_store.save_derived(make_derived_record("der-1", "review-1"))
    review_store.delete_review(ReviewId("review-1"))
    _add_review(review_store, "review-2")
    review_store.save_record(make_record("rec-1", "review-2", NOW))
    review_store.save_raw(make_raw_record("raw-1", "review-2"))
    review_store.save_derived(make_derived_record("der-1", "review-2"))


def test_position_check_loads_back_equal(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    check = make_position_check("review-1", "p1", NOW)
    review_store.save_position_check(check)
    assert review_store.load_position_checks(ReviewId("review-1")) == (check,)


def test_saving_a_check_again_replaces_it(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_position_check(make_position_check("review-1", "p1", NOW))
    changed = dataclasses.replace(
        make_position_check("review-1", "p1", NOW + timedelta(days=1)),
        decision=CheckDecision.CHANGED,
        your_label=Level.WALK_AWAY,
    )
    review_store.save_position_check(changed)
    assert review_store.load_position_checks(ReviewId("review-1")) == (changed,)


def test_checks_load_sorted_by_position_id(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    for position_id in ("p2", "p10", "p1"):
        review_store.save_position_check(make_position_check("review-1", position_id, NOW))
    loaded = review_store.load_position_checks(ReviewId("review-1"))
    assert tuple(check.position_id for check in loaded) == ("p1", "p10", "p2")


def test_check_note_keeps_written_by(review_store: ReviewStore) -> None:
    # Promise test: every stored text keeps a written-by value.
    _add_review(review_store, "review-1")
    note = Wording(text="Ask about the 60 days.", written_by=WrittenBy.USER)
    check = dataclasses.replace(
        make_position_check("review-1", "p1", NOW),
        decision=CheckDecision.ASK_ABOUT_IT,
        note=note,
    )
    review_store.save_position_check(check)
    loaded = review_store.load_position_checks(ReviewId("review-1"))
    assert loaded[0].note is not None
    assert loaded[0].note.written_by is WrittenBy.USER


def test_check_restarts_the_clock(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_position_check(make_position_check("review-1", "p1", NOW + timedelta(days=2)))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=2)


def test_check_for_unknown_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.save_position_check(make_position_check("review-1", "p1", NOW))


def test_delete_removes_the_checks(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_position_check(make_position_check("review-1", "p1", NOW))
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_position_checks(ReviewId("review-1")) == ()


def test_suggestion_loads_back_equal(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    suggestion = make_suggestion("review-1", "c1", NOW)
    review_store.save_suggestion(suggestion)
    assert review_store.load_suggestions(ReviewId("review-1")) == (suggestion,)


def test_saving_a_suggestion_again_replaces_it(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_suggestion(make_suggestion("review-1", "c1", NOW))
    changed = dataclasses.replace(
        make_suggestion("review-1", "c1", NOW + timedelta(minutes=1)),
        state=SuggestionState.UNSURE,
        flags=(SuggestionFlag.REFERENCE_DROPPED,),
    )
    review_store.save_suggestion(changed)
    assert review_store.load_suggestions(ReviewId("review-1")) == (changed,)


def test_suggestions_load_sorted_by_clause_id(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    for clause_id in ("c2", "c10", "c1"):
        review_store.save_suggestion(make_suggestion("review-1", clause_id, NOW))
    loaded = review_store.load_suggestions(ReviewId("review-1"))
    assert tuple(item.clause_id for item in loaded) == ("c1", "c10", "c2")


def test_suggestion_keeps_written_by(review_store: ReviewStore) -> None:
    # Promise test: every stored text keeps a written-by value.
    _add_review(review_store, "review-1")
    review_store.save_suggestion(make_suggestion("review-1", "c1", NOW))
    loaded = review_store.load_suggestions(ReviewId("review-1"))[0]
    assert loaded.instruction is not None
    assert loaded.instruction.written_by is WrittenBy.USER
    assert loaded.after.written_by is WrittenBy.AI


def test_suggestion_restarts_the_clock(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_suggestion(make_suggestion("review-1", "c1", NOW + timedelta(days=2)))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=2)


def test_delete_suggestion_removes_only_that_one(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    first = make_suggestion("review-1", "c1", NOW)
    second = make_suggestion("review-1", "c2", NOW)
    review_store.save_suggestion(first)
    review_store.save_suggestion(second)
    review_store.delete_suggestion(ReviewId("review-1"), ClauseId("c1"))
    assert review_store.load_suggestions(ReviewId("review-1")) == (second,)


def test_delete_missing_suggestion_does_nothing(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.delete_suggestion(ReviewId("review-1"), ClauseId("c1"))
    review_store.delete_suggestion(ReviewId("no-such-review"), ClauseId("c1"))
    assert review_store.load_suggestions(ReviewId("review-1")) == ()


def test_suggestion_for_a_missing_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.save_suggestion(make_suggestion("review-1", "c1", NOW))


def test_suggestion_with_a_naive_time_raises(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    before = review_store.load_review(ReviewId("review-1"))
    naive = NOW.replace(tzinfo=None)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.save_suggestion(make_suggestion("review-1", "c1", naive))
    assert review_store.load_suggestions(ReviewId("review-1")) == ()
    assert review_store.load_review(ReviewId("review-1")) == before


def test_message_state_loads_back_equal(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    state = make_message_state("review-1", NOW)
    review_store.save_message_state(state)
    assert review_store.load_message_state(ReviewId("review-1")) == state


def test_missing_message_state_is_none(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    assert review_store.load_message_state(ReviewId("review-1")) is None


def test_saving_a_message_state_again_replaces_it(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_message_state(make_message_state("review-1", NOW))
    changed = dataclasses.replace(
        make_message_state("review-1", NOW + timedelta(minutes=1)),
        text=Wording(text="Goodbye.", written_by=WrittenBy.USER),
    )
    review_store.save_message_state(changed)
    assert review_store.load_message_state(ReviewId("review-1")) == changed


def test_message_state_keeps_written_by(review_store: ReviewStore) -> None:
    # Promise test: every stored text keeps a written-by value.
    _add_review(review_store, "review-1")
    state = dataclasses.replace(
        make_message_state("review-1", NOW),
        text=Wording(text="Hello.", written_by=WrittenBy.AI),
        original=Wording(text="Hello.", written_by=WrittenBy.CODE),
    )
    review_store.save_message_state(state)
    loaded = review_store.load_message_state(ReviewId("review-1"))
    assert loaded is not None
    assert loaded.text.written_by is WrittenBy.AI
    assert loaded.original is not None and loaded.original.written_by is WrittenBy.CODE


def test_message_state_restarts_the_clock(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_message_state(make_message_state("review-1", NOW + timedelta(days=2)))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=2)


def test_message_state_for_a_missing_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.save_message_state(make_message_state("review-1", NOW))


def test_message_state_with_a_naive_time_raises(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    before = review_store.load_review(ReviewId("review-1"))
    naive = NOW.replace(tzinfo=None)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.save_message_state(make_message_state("review-1", naive))
    assert review_store.load_message_state(ReviewId("review-1")) is None
    assert review_store.load_review(ReviewId("review-1")) == before


def test_delete_review_removes_suggestions_and_message(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_suggestion(make_suggestion("review-1", "c1", NOW))
    review_store.save_message_state(make_message_state("review-1", NOW))
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_suggestions(ReviewId("review-1")) == ()
    assert review_store.load_message_state(ReviewId("review-1")) is None


def test_saved_playbook_loads_back_equal(review_store: ReviewStore) -> None:
    playbook = make_playbook("pb-1")
    review_store.save_playbook(playbook)
    assert review_store.load_playbook(PlaybookId("pb-1")) == playbook


def test_missing_playbook_is_none(review_store: ReviewStore) -> None:
    assert review_store.load_playbook(PlaybookId("pb-1")) is None


def test_saving_again_replaces_a_user_playbook(review_store: ReviewStore) -> None:
    review_store.save_playbook(make_playbook("pb-1"))
    review_store.save_playbook(make_playbook("pb-1", name="Freelancer 2"))
    loaded = review_store.load_playbook(PlaybookId("pb-1"))
    assert loaded is not None and loaded.name == "Freelancer 2"


def test_list_playbooks_is_sorted(review_store: ReviewStore) -> None:
    for playbook_id in ("pb-2", "pb-10", "pb-1"):
        review_store.save_playbook(make_playbook(playbook_id))
    loaded = review_store.list_playbooks()
    assert tuple(playbook.id for playbook in loaded) == ("pb-1", "pb-10", "pb-2")


def test_changing_a_starter_raises(review_store: ReviewStore) -> None:
    starter = make_playbook("pb-1", starter=True)
    review_store.save_playbook(starter)
    with pytest.raises(StarterPlaybookError) as raised:
        review_store.save_playbook(make_playbook("pb-1", name="Changed"))
    assert raised.value.context["playbook_id"] == "pb-1"
    assert review_store.load_playbook(PlaybookId("pb-1")) == starter


def test_equal_starter_save_does_nothing(review_store: ReviewStore) -> None:
    starter = make_playbook("pb-1", starter=True)
    review_store.save_playbook(starter)
    review_store.save_playbook(starter)
    assert review_store.load_playbook(PlaybookId("pb-1")) == starter


def test_deleting_a_starter_raises(review_store: ReviewStore) -> None:
    review_store.save_playbook(make_playbook("pb-1", starter=True))
    with pytest.raises(StarterPlaybookError):
        review_store.delete_playbook(PlaybookId("pb-1"))


def test_delete_playbook_twice_succeeds(review_store: ReviewStore) -> None:
    review_store.save_playbook(make_playbook("pb-1"))
    review_store.delete_playbook(PlaybookId("pb-1"))
    review_store.delete_playbook(PlaybookId("pb-1"))
    assert review_store.list_playbooks() == ()


def test_review_keeps_the_id_of_a_deleted_playbook(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_playbook(make_playbook("playbook-1"))
    review_store.delete_playbook(PlaybookId("playbook-1"))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.playbook_id == PlaybookId("playbook-1")
    assert review_store.load_playbook(PlaybookId("playbook-1")) is None


def test_playbook_survives_deleting_a_review(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    playbook = dataclasses.replace(make_playbook("pb-1"), customer_id=CustomerId("cust-1"))
    review_store.save_playbook(playbook)
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_playbook(PlaybookId("pb-1")) == playbook


def test_missing_policy_is_none(review_store: ReviewStore) -> None:
    assert review_store.load_auto_delete_policy() is None


def test_saved_policy_loads_back_equal(review_store: ReviewStore) -> None:
    policy = AutoDeletePolicy(schema_version=1, days=7, previous_days=30, lowered_at=NOW)
    review_store.save_auto_delete_policy(policy)
    assert review_store.load_auto_delete_policy() == policy


def test_saving_a_policy_again_replaces_it(review_store: ReviewStore) -> None:
    first = AutoDeletePolicy(schema_version=1, days=7, previous_days=None, lowered_at=None)
    second = AutoDeletePolicy(schema_version=1, days=30, previous_days=None, lowered_at=None)
    review_store.save_auto_delete_policy(first)
    review_store.save_auto_delete_policy(second)
    assert review_store.load_auto_delete_policy() == second


def test_policy_survives_deleting_a_review(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    policy = AutoDeletePolicy(schema_version=1, days=7, previous_days=None, lowered_at=None)
    review_store.save_auto_delete_policy(policy)
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_auto_delete_policy() == policy


def _fill_review(store: ReviewStore, review_id: str, at: datetime) -> None:
    _add_review(store, review_id, at)
    store.save_record(make_record(f"{review_id}-ai", review_id, at))
    store.save_raw(make_raw_record(f"{review_id}-raw", review_id))
    store.save_derived(make_derived_record(f"{review_id}-der", review_id))
    store.save_position_check(make_position_check(review_id, "p1", at))


def _assert_holds_everything(store: ReviewStore, review_id: str, at: datetime) -> None:
    review = ReviewId(review_id)
    raw = make_raw_record(f"{review_id}-raw", review_id)
    derived = make_derived_record(f"{review_id}-der", review_id)
    assert store.load_review(review) is not None
    assert store.load_records(review) == (make_record(f"{review_id}-ai", review_id, at),)
    assert store.load_raw(review, RawKind.SOURCE_FILE) == (raw,)
    assert store.load_derived(review, "key-1") == derived
    assert store.load_latest_derived(review, "split") == derived
    assert store.load_position_checks(review) == (make_position_check(review_id, "p1", at),)


def _assert_holds_nothing(store: ReviewStore, review_id: str) -> None:
    review = ReviewId(review_id)
    assert store.load_review(review) is None
    assert store.load_records(review) == ()
    assert store.load_raw(review, RawKind.SOURCE_FILE) == ()
    assert store.load_derived(review, "key-1") is None
    assert store.load_latest_derived(review, "split") is None
    assert store.load_position_checks(review) == ()


def test_purge_removes_all_data_of_a_due_review_only(review_store: ReviewStore) -> None:
    _fill_review(review_store, "review-1", NOW - timedelta(days=31))
    _fill_review(review_store, "review-2", NOW - timedelta(days=29))
    assert review_store.purge_expired(NOW, 30) == (ReviewId("review-1"),)
    _assert_holds_nothing(review_store, "review-1")
    _assert_holds_everything(review_store, "review-2", NOW - timedelta(days=29))


def test_delete_review_leaves_the_other_reviews(review_store: ReviewStore) -> None:
    _fill_review(review_store, "review-1", NOW)
    _fill_review(review_store, "review-2", NOW)
    review_store.delete_review(ReviewId("review-1"))
    _assert_holds_nothing(review_store, "review-1")
    _assert_holds_everything(review_store, "review-2", NOW)


def test_loads_return_only_the_named_review(review_store: ReviewStore) -> None:
    _fill_review(review_store, "review-1", NOW)
    _fill_review(review_store, "review-2", NOW)
    _assert_holds_everything(review_store, "review-1", NOW)
    _assert_holds_everything(review_store, "review-2", NOW)


def test_latest_derived_keeps_steps_apart(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    split = make_derived_record("der-1", "review-1", step="split", cache_key="key-1")
    links = make_derived_record("der-2", "review-1", step="links", cache_key="key-2")
    review_store.save_derived(split)
    review_store.save_derived(links)
    assert review_store.load_latest_derived(ReviewId("review-1"), "split") == split
    assert review_store.load_latest_derived(ReviewId("review-1"), "links") == links


def test_older_check_never_moves_the_last_change_back(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    check = make_position_check("review-1", "p1", NOW - timedelta(days=10))
    review_store.save_position_check(check)
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW
    assert review_store.load_position_checks(ReviewId("review-1")) == (check,)


def test_naive_check_time_raises_and_saves_nothing(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    before = review_store.load_review(ReviewId("review-1"))
    check = make_position_check("review-1", "p1", NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.save_position_check(check)
    assert review_store.load_position_checks(ReviewId("review-1")) == ()
    assert review_store.load_review(ReviewId("review-1")) == before


def test_naive_row_time_raises_and_saves_nothing(review_store: ReviewStore) -> None:
    row = make_review_row("review-1", NOW)
    naive = NOW.replace(tzinfo=None)
    for bad in (
        dataclasses.replace(row, created_at=naive),
        dataclasses.replace(row, last_change=naive),
    ):
        with pytest.raises(ValueError, match="datetime must be timezone-aware"):
            review_store.create_review(bad)
    assert review_store.list_reviews() == ()


def test_save_record_with_wrong_hash_raises(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    record = dataclasses.replace(make_record("rec-1", "review-1", NOW), request_sha256="0" * 64)
    with pytest.raises(ValueError, match="the record does not read back"):
        review_store.save_record(record)
    assert review_store.load_records(ReviewId("review-1")) == ()


def test_interrupt_running_moves_only_running_reviews(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    _add_review(review_store, "review-2")
    _add_review(review_store, "review-3")
    later = NOW + timedelta(hours=1)
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, later)
    review_store.set_status(ReviewId("review-2"), ReviewStatus.RUNNING, later)
    assert review_store.interrupt_running() == (ReviewId("review-1"), ReviewId("review-2"))
    first = review_store.load_review(ReviewId("review-1"))
    second = review_store.load_review(ReviewId("review-2"))
    third = review_store.load_review(ReviewId("review-3"))
    assert first is not None and first.status is ReviewStatus.INTERRUPTED
    assert first.last_change == later
    assert second is not None and second.status is ReviewStatus.INTERRUPTED
    assert second.last_change == later
    assert third is not None and third.status is ReviewStatus.DRAFT
    assert third.last_change == NOW


def test_interrupt_running_twice_moves_nothing_more(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.set_status(ReviewId("review-1"), ReviewStatus.RUNNING, NOW)
    assert review_store.interrupt_running() == (ReviewId("review-1"),)
    assert review_store.interrupt_running() == ()
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.status is ReviewStatus.INTERRUPTED


def test_customer_loads_back_equal(review_store: ReviewStore) -> None:
    customer = make_customer("c1")
    review_store.save_customer(customer)
    assert review_store.load_customer(CustomerId("c1")) == customer


def test_saving_a_customer_again_replaces_it(review_store: ReviewStore) -> None:
    review_store.save_customer(make_customer("c1"))
    changed = dataclasses.replace(make_customer("c1"), name="Atlas Media 2")
    review_store.save_customer(changed)
    assert review_store.load_customer(CustomerId("c1")) == changed


def test_missing_customer_is_none(review_store: ReviewStore) -> None:
    assert review_store.load_customer(CustomerId("c1")) is None


def test_customers_list_sorted_by_name_then_id(review_store: ReviewStore) -> None:
    for customer_id, name in (("c3", "beta"), ("c2", "Alpha"), ("c1", "alpha")):
        review_store.save_customer(dataclasses.replace(make_customer(customer_id), name=name))
    assert tuple(customer.id for customer in review_store.list_customers()) == (
        CustomerId("c1"),
        CustomerId("c2"),
        CustomerId("c3"),
    )


def test_delete_customer_unlinks_its_playbooks_and_keeps_them(
    review_store: ReviewStore,
) -> None:
    review_store.save_customer(make_customer("c1"))
    review_store.save_customer(make_customer("c2"))
    first = dataclasses.replace(make_playbook("pb-1"), customer_id=CustomerId("c1"))
    second = dataclasses.replace(make_playbook("pb-2"), customer_id=CustomerId("c1"))
    other = dataclasses.replace(make_playbook("pb-3"), customer_id=CustomerId("c2"))
    for playbook in (first, second, other):
        review_store.save_playbook(playbook)

    review_store.delete_customer(CustomerId("c1"))

    for playbook in (first, second):
        loaded = review_store.load_playbook(PlaybookId(str(playbook.id)))
        assert loaded is not None and loaded.customer_id is None
        assert dataclasses.replace(loaded, customer_id=playbook.customer_id) == playbook
    assert review_store.load_playbook(PlaybookId("pb-3")) == other


def test_delete_missing_customer_does_nothing(review_store: ReviewStore) -> None:
    review_store.delete_customer(CustomerId("c1"))
    assert review_store.list_customers() == ()


def test_delete_customer_keeps_other_customers(review_store: ReviewStore) -> None:
    first = make_customer("c1")
    second = make_customer("c2")
    review_store.save_customer(first)
    review_store.save_customer(second)
    review_store.delete_customer(CustomerId("c1"))
    assert review_store.list_customers() == (second,)


def test_not_covered_read_loads_back_equal(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    state = make_not_covered_read("review-1", NOW)
    review_store.save_not_covered_read(state)
    assert review_store.load_not_covered_read(ReviewId("review-1")) == state


def test_missing_not_covered_read_is_none(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    assert review_store.load_not_covered_read(ReviewId("review-1")) is None


def test_saving_a_not_covered_read_again_replaces_it(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_not_covered_read(make_not_covered_read("review-1", NOW))
    changed = dataclasses.replace(
        make_not_covered_read("review-1", NOW + timedelta(minutes=1)), count=36
    )
    review_store.save_not_covered_read(changed)
    assert review_store.load_not_covered_read(ReviewId("review-1")) == changed


def test_not_covered_read_restarts_the_clock(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_not_covered_read(make_not_covered_read("review-1", NOW + timedelta(days=2)))
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=2)


def test_not_covered_read_for_a_missing_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.save_not_covered_read(make_not_covered_read("review-1", NOW))


def test_not_covered_read_with_a_naive_time_raises(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    before = review_store.load_review(ReviewId("review-1"))
    naive = NOW.replace(tzinfo=None)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        review_store.save_not_covered_read(make_not_covered_read("review-1", naive))
    assert review_store.load_not_covered_read(ReviewId("review-1")) is None
    assert review_store.load_review(ReviewId("review-1")) == before


def test_delete_not_covered_read_removes_it_and_keeps_the_clock(
    review_store: ReviewStore,
) -> None:
    _add_review(review_store, "review-1")
    review_store.save_not_covered_read(make_not_covered_read("review-1", NOW + timedelta(days=2)))
    review_store.delete_not_covered_read(ReviewId("review-1"))
    assert review_store.load_not_covered_read(ReviewId("review-1")) is None
    row = review_store.load_review(ReviewId("review-1"))
    assert row is not None and row.last_change == NOW + timedelta(days=2)


def test_delete_missing_not_covered_read_does_nothing(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    before = review_store.load_review(ReviewId("review-1"))
    review_store.delete_not_covered_read(ReviewId("review-1"))
    review_store.delete_not_covered_read(ReviewId("no-such-review"))
    assert review_store.load_review(ReviewId("review-1")) == before


def test_delete_review_removes_the_not_covered_read(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_not_covered_read(make_not_covered_read("review-1", NOW))
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_not_covered_read(ReviewId("review-1")) is None


def test_new_clause_loads_back_equal(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    clause = make_new_clause("review-1", "p1", NOW)
    review_store.save_new_clause(clause)
    assert review_store.load_new_clauses(ReviewId("review-1")) == (clause,)


def test_saving_a_new_clause_again_replaces_it(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_new_clause(make_new_clause("review-1", "p1", NOW))
    changed = dataclasses.replace(
        make_new_clause("review-1", "p1", NOW + timedelta(minutes=1)),
        state=SuggestionState.UNSURE,
        flags=(SuggestionFlag.NOT_MISSING,),
        level=None,
    )
    review_store.save_new_clause(changed)
    assert review_store.load_new_clauses(ReviewId("review-1")) == (changed,)


def test_new_clauses_load_sorted_by_position_id(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    for position_id in ("p3", "p1", "p2"):
        review_store.save_new_clause(make_new_clause("review-1", position_id, NOW))
    loaded = review_store.load_new_clauses(ReviewId("review-1"))
    assert [clause.position_id for clause in loaded] == ["p1", "p2", "p3"]


def test_delete_new_clause_removes_only_that_one(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    first = make_new_clause("review-1", "p1", NOW)
    second = make_new_clause("review-1", "p2", NOW)
    review_store.save_new_clause(first)
    review_store.save_new_clause(second)
    review_store.delete_new_clause(ReviewId("review-1"), PositionId("p1"))
    assert review_store.load_new_clauses(ReviewId("review-1")) == (second,)


def test_delete_missing_new_clause_does_nothing(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.delete_new_clause(ReviewId("review-1"), PositionId("p1"))
    review_store.delete_new_clause(ReviewId("no-such-review"), PositionId("p1"))
    assert review_store.load_new_clauses(ReviewId("review-1")) == ()


def test_new_clause_for_a_missing_review_raises(review_store: ReviewStore) -> None:
    with pytest.raises(ReviewNotFoundError):
        review_store.save_new_clause(make_new_clause("review-1", "p1", NOW))


def test_delete_review_removes_new_clauses(review_store: ReviewStore) -> None:
    _add_review(review_store, "review-1")
    review_store.save_new_clause(make_new_clause("review-1", "p1", NOW))
    review_store.delete_review(ReviewId("review-1"))
    assert review_store.load_new_clauses(ReviewId("review-1")) == ()
