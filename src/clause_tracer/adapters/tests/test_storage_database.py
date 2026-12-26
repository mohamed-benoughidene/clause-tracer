"""The database file, its pragmas and migrations (S6-M3-T5)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlcipher3

from clause_tracer.adapters.storage import SqlCipherReviewStore
from clause_tracer.adapters.storage.crypto import derive_keys
from clause_tracer.adapters.storage.database import (
    DATABASE_FILE,
    KEY_SOURCE_FILE,
    create_database,
    open_database,
    read_key_source,
)
from clause_tracer.adapters.storage.migrations import MIGRATIONS
from clause_tracer.core import (
    KeySource,
    KeySourceRecord,
    PlaybookId,
    ReviewId,
    SchemaTooNewError,
    StorageCorruptError,
    key_source_to_bytes,
)
from clause_tracer.core.tests.shapes_for_tests import (
    EchoInputs,
    make_message_state,
    make_new_clause,
    make_playbook,
    make_position_check,
    make_review_row,
    make_suggestion,
)

SAMPLE_KEY = bytes(range(32))
NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)
KEY_SOURCE = KeySourceRecord(
    schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None
)


def test_create_writes_the_key_source_then_the_database(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
        assert database.path == tmp_path / DATABASE_FILE
    assert (tmp_path / KEY_SOURCE_FILE).exists()
    assert read_key_source(tmp_path) == KEY_SOURCE
    assert (tmp_path / KEY_SOURCE_FILE).read_bytes() == key_source_to_bytes(KEY_SOURCE)
    assert not (tmp_path / f"{KEY_SOURCE_FILE}.tmp").exists()


def test_failed_create_leaves_no_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("the migration failed")

    monkeypatch.setattr("clause_tracer.adapters.storage.database._migrate", refuse)
    with pytest.raises(RuntimeError):
        create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    assert list(tmp_path.iterdir()) == []


def test_create_refuses_an_existing_store(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    before = (tmp_path / KEY_SOURCE_FILE).read_bytes()
    with pytest.raises(FileExistsError):
        create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    assert (tmp_path / KEY_SOURCE_FILE).read_bytes() == before


def test_open_reads_what_create_wrote(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database, database.transaction():
        database.execute(
            "INSERT INTO secrets (provider_id, secret) VALUES (?, ?)",
            ("openrouter", "sk-test"),
        )
    with open_database(tmp_path, SAMPLE_KEY) as reopened:
        rows = reopened.execute("SELECT secret FROM secrets WHERE provider_id = ?", ("openrouter",))
        assert rows == [("sk-test",)]


def test_open_without_key_source_is_corrupt(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    (tmp_path / KEY_SOURCE_FILE).unlink()
    with pytest.raises(StorageCorruptError) as raised:
        open_database(tmp_path, SAMPLE_KEY)
    assert dict(raised.value.context) == {"part": "key_source"}


def test_open_without_database_is_corrupt(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    (tmp_path / DATABASE_FILE).unlink()
    with pytest.raises(StorageCorruptError) as raised:
        open_database(tmp_path, SAMPLE_KEY)
    assert dict(raised.value.context) == {"part": "database"}


def test_wrong_master_key_is_corrupt(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    with pytest.raises(StorageCorruptError) as raised:
        open_database(tmp_path, bytes(32))
    assert dict(raised.value.context) == {"part": "database"}


def test_wrong_key_writes_nothing_to_stderr(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    with pytest.raises(StorageCorruptError):
        open_database(tmp_path, bytes(32))
    assert capfd.readouterr().err == ""


def test_pragmas_read_back(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
        assert database.execute("PRAGMA journal_mode")[0][0] == "wal"
        assert database.execute("PRAGMA temp_store")[0][0] == 2
        assert database.execute("PRAGMA secure_delete")[0][0] == 1
        assert database.execute("PRAGMA journal_size_limit")[0][0] == 0
        assert database.execute("PRAGMA busy_timeout")[0][0] == 30_000
        assert database.execute("PRAGMA cipher_memory_security")[0][0] == "0"


def test_close_truncates_the_log(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    with database.transaction():
        database.execute(
            "INSERT INTO secrets (provider_id, secret) VALUES (?, ?)",
            ("openrouter", "sk-test"),
        )
    database.close()
    log = tmp_path / f"{DATABASE_FILE}-wal"
    assert not log.exists() or log.stat().st_size == 0


def test_delete_truncates_the_log(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
        store = SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})
        store.create_review(make_review_row("review-1", NOW))
        log = tmp_path / f"{DATABASE_FILE}-wal"
        assert log.stat().st_size > 0
        store.delete_review(ReviewId("review-1"))
        assert not log.exists() or log.stat().st_size == 0


def test_new_store_is_at_the_last_version(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
        assert database.execute("PRAGMA user_version")[0][0] == len(MIGRATIONS)
    assert not (tmp_path / f"{DATABASE_FILE}.backup-v1").exists()


_EXTRA_MIGRATION = "CREATE TABLE extra (x TEXT) STRICT;\n"


def test_migration_makes_a_numbered_backup_first(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database, database.transaction():
        database.execute(
            "INSERT INTO secrets (provider_id, secret) VALUES (?, ?)",
            ("openrouter", "sk-test"),
        )
    with open_database(
        tmp_path, SAMPLE_KEY, migrations=(*MIGRATIONS, _EXTRA_MIGRATION)
    ) as database:
        assert database.execute("PRAGMA user_version")[0][0] == 5
        tables = {
            row[0]
            for row in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "extra" in tables

    backup = tmp_path / f"{DATABASE_FILE}.backup-v4"
    assert backup.exists()
    page_key = derive_keys(SAMPLE_KEY)[0]
    connection = sqlcipher3.connect(str(backup), isolation_level=None)
    try:
        connection.execute("PRAGMA cipher_log_level = NONE")
        connection.execute(f"PRAGMA key = \"x'{page_key.hex()}'\"")
        assert connection.execute("PRAGMA user_version").fetchall()[0][0] == 4
        assert connection.execute("SELECT secret FROM secrets").fetchall() == [("sk-test",)]
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "extra" not in tables
    finally:
        connection.close()


def test_existing_backup_is_kept(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    backup = tmp_path / f"{DATABASE_FILE}.backup-v4"
    backup.write_bytes(b"older")
    with open_database(tmp_path, SAMPLE_KEY, migrations=(*MIGRATIONS, _EXTRA_MIGRATION)):
        pass
    assert backup.read_bytes() == b"older"


def test_newer_schema_is_refused(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
        database.execute("PRAGMA user_version = 99")
    before = (tmp_path / DATABASE_FILE).read_bytes()
    with pytest.raises(SchemaTooNewError) as raised:
        open_database(tmp_path, SAMPLE_KEY)
    assert dict(raised.value.context) == {"found": 99, "known": 4}
    assert (tmp_path / DATABASE_FILE).read_bytes() == before
    assert not (tmp_path / f"{DATABASE_FILE}.backup-v3").exists()


def test_failed_migration_changes_nothing(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    broken = "CREATE TABLE extra (x TEXT) STRICT;\nNOT SQL;\n"
    with pytest.raises(sqlcipher3.OperationalError):
        open_database(tmp_path, SAMPLE_KEY, migrations=(*MIGRATIONS, broken))
    with open_database(tmp_path, SAMPLE_KEY) as database:
        assert database.execute("PRAGMA user_version")[0][0] == 4
        tables = {
            row[0]
            for row in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "extra" not in tables


def test_failed_backup_leaves_no_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    backup = tmp_path / f"{DATABASE_FILE}.backup-v4"
    temporary = tmp_path / f"{DATABASE_FILE}.backup-v3.tmp"

    def copy_then_fail(source: object, target: Path, *_args: object) -> None:
        Path(target).write_bytes(b"partial copy")
        raise OSError("the disk failed during the copy")

    with monkeypatch.context() as patch:
        patch.setattr("shutil.copyfile", copy_then_fail)
        with pytest.raises(OSError):
            open_database(tmp_path, SAMPLE_KEY, migrations=(*MIGRATIONS, _EXTRA_MIGRATION))
    assert not backup.exists()
    assert not temporary.exists()

    with open_database(tmp_path, SAMPLE_KEY, migrations=(*MIGRATIONS, _EXTRA_MIGRATION)):
        pass
    assert backup.stat().st_size > 1000


def test_empty_database_file_is_corrupt(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    database_path = tmp_path / DATABASE_FILE
    database_path.write_bytes(b"")
    with pytest.raises(StorageCorruptError) as raised:
        open_database(tmp_path, bytes(32))
    assert dict(raised.value.context) == {"part": "database"}
    assert database_path.stat().st_size == 0


def test_unmigrated_database_is_corrupt(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
        database.execute("PRAGMA user_version = 0")
    with pytest.raises(StorageCorruptError) as raised:
        open_database(tmp_path, SAMPLE_KEY)
    assert dict(raised.value.context) == {
        "part": "database",
        "reason": "unfinished",
        "folder": str(tmp_path),
    }


def test_failed_migration_closes_the_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    recorded: list[object] = []
    real_connect = sqlcipher3.connect

    def record_connect(*args: object, **kwargs: object) -> object:
        connection = real_connect(*args, **kwargs)
        recorded.append(connection)
        return connection

    monkeypatch.setattr(
        "clause_tracer.adapters.storage.database.sqlcipher3.connect", record_connect
    )
    broken = "CREATE TABLE extra (x TEXT) STRICT;\nNOT SQL;\n"
    with pytest.raises(sqlcipher3.OperationalError):
        open_database(tmp_path, SAMPLE_KEY, migrations=(*MIGRATIONS, broken))
    assert len(recorded) == 1
    with pytest.raises(sqlcipher3.ProgrammingError):
        recorded[0].execute("SELECT 1")  # type: ignore[attr-defined]


def test_full_disk_reports_the_real_error(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
        with database.transaction():
            database.execute("CREATE TABLE blobs (payload BLOB) STRICT")
            database.execute("INSERT INTO blobs (payload) VALUES (?)", (b"small",))
        page_count = database.execute("PRAGMA page_count")[0][0]
        database.execute(f"PRAGMA max_page_count = {page_count + 3}")
        with pytest.raises(sqlcipher3.OperationalError, match="full"), database.transaction():
            database.execute("INSERT INTO blobs (payload) VALUES (?)", (bytes(1_000_000),))
        with database.transaction():
            database.execute("INSERT INTO blobs (payload) VALUES (?)", (b"after",))
        assert database.execute("SELECT count(*) FROM blobs")[0][0] == 2


def test_failed_commit_rolls_back(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
        database.execute("PRAGMA foreign_keys = ON")
        database.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY) STRICT")
        database.execute(
            "CREATE TABLE child (parent_id INTEGER REFERENCES parent (id) "
            "DEFERRABLE INITIALLY DEFERRED) STRICT"
        )
        with pytest.raises(sqlcipher3.IntegrityError), database.transaction():
            database.execute("INSERT INTO child (parent_id) VALUES (?)", (1,))
        assert database.execute("SELECT count(*) FROM child")[0][0] == 0
        with database.transaction():
            database.execute("INSERT INTO parent (id) VALUES (?)", (1,))
        assert database.execute("SELECT count(*) FROM parent")[0][0] == 1


def test_changed_bit_on_disk_is_corrupt(tmp_path: Path) -> None:
    database = create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)
    store = SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})
    store.create_review(make_review_row("review-1", NOW))
    page_size = int(database.execute("PRAGMA cipher_page_size")[0][0])
    rootpage = database.execute(
        "SELECT rootpage FROM sqlite_master WHERE type = 'table' AND name = 'reviews'"
    )[0][0]
    database.close()

    database_path = tmp_path / DATABASE_FILE
    offset = (rootpage - 1) * page_size + 100
    damaged = bytearray(database_path.read_bytes())
    damaged[offset] ^= 0x01
    database_path.write_bytes(bytes(damaged))

    reopened = open_database(tmp_path, SAMPLE_KEY)
    try:
        with pytest.raises(StorageCorruptError) as raised:
            reopened.execute("SELECT * FROM reviews")
        assert dict(raised.value.context) == {"part": "database"}
    finally:
        reopened.close()


def test_old_database_upgrades_and_keeps_its_reviews(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE, migrations=MIGRATIONS[:1]) as database:
        store = SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})
        store.create_review(make_review_row("review-1", NOW))
        store.save_position_check(make_position_check("review-1", "p1", NOW))

    with open_database(tmp_path, SAMPLE_KEY) as reopened:
        assert reopened.execute("PRAGMA user_version")[0][0] == 4
        assert (tmp_path / f"{DATABASE_FILE}.backup-v1").exists()
        store = SqlCipherReviewStore(reopened, input_classes={"echo": EchoInputs})
        assert store.load_review(ReviewId("review-1")) == make_review_row("review-1", NOW)
        assert store.load_position_checks(ReviewId("review-1")) == (
            make_position_check("review-1", "p1", NOW),
        )
        assert store.load_suggestions(ReviewId("review-1")) == ()
        assert store.load_message_state(ReviewId("review-1")) is None


def test_version_2_database_upgrades_and_keeps_its_data(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE, migrations=MIGRATIONS[:2]) as database:
        store = SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})
        store.create_review(make_review_row("review-1", NOW))
        store.save_position_check(make_position_check("review-1", "p1", NOW))
        store.save_suggestion(make_suggestion("review-1", "c1", NOW))
        store.save_message_state(make_message_state("review-1", NOW))
        store.save_playbook(make_playbook("pb-1"))

    with open_database(tmp_path, SAMPLE_KEY) as reopened:
        assert reopened.execute("PRAGMA user_version")[0][0] == 4
        assert (tmp_path / f"{DATABASE_FILE}.backup-v2").exists()
        store = SqlCipherReviewStore(reopened, input_classes={"echo": EchoInputs})
        assert store.load_review(ReviewId("review-1")) == make_review_row("review-1", NOW)
        assert store.load_position_checks(ReviewId("review-1")) == (
            make_position_check("review-1", "p1", NOW),
        )
        assert store.load_suggestions(ReviewId("review-1")) == (
            make_suggestion("review-1", "c1", NOW),
        )
        assert store.load_message_state(ReviewId("review-1")) == make_message_state("review-1", NOW)
        assert store.load_playbook(PlaybookId("pb-1")) == make_playbook("pb-1")
        assert store.list_customers() == ()
        assert store.load_not_covered_read(ReviewId("review-1")) is None


def test_version_3_database_upgrades_and_keeps_its_data(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE, migrations=MIGRATIONS[:3]) as database:
        store = SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})
        store.create_review(make_review_row("review-1", NOW))
        store.save_suggestion(make_suggestion("review-1", "c1", NOW))
        store.save_message_state(make_message_state("review-1", NOW))

    with open_database(tmp_path, SAMPLE_KEY) as reopened:
        assert reopened.execute("PRAGMA user_version")[0][0] == 4
        assert (tmp_path / f"{DATABASE_FILE}.backup-v3").exists()
        store = SqlCipherReviewStore(reopened, input_classes={"echo": EchoInputs})
        assert store.load_review(ReviewId("review-1")) == make_review_row("review-1", NOW)
        assert store.load_suggestions(ReviewId("review-1")) == (
            make_suggestion("review-1", "c1", NOW),
        )
        assert store.load_message_state(ReviewId("review-1")) == make_message_state("review-1", NOW)
        assert store.load_new_clauses(ReviewId("review-1")) == ()
        store.save_new_clause(make_new_clause("review-1", "p1", NOW))
        assert store.load_new_clauses(ReviewId("review-1")) == (
            make_new_clause("review-1", "p1", NOW),
        )
