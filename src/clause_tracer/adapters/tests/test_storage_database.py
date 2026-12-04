"""The database file, its pragmas and migrations (S6-M3-T5)."""

from pathlib import Path

import pytest
import sqlcipher3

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
    SchemaTooNewError,
    StorageCorruptError,
    key_source_to_bytes,
)

SAMPLE_KEY = bytes(range(32))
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
        assert database.execute("PRAGMA user_version")[0][0] == 2
        tables = {
            row[0]
            for row in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "extra" in tables

    backup = tmp_path / f"{DATABASE_FILE}.backup-v1"
    assert backup.exists()
    page_key = derive_keys(SAMPLE_KEY)[0]
    connection = sqlcipher3.connect(str(backup), isolation_level=None)
    try:
        connection.execute("PRAGMA cipher_log_level = NONE")
        connection.execute(f"PRAGMA key = \"x'{page_key.hex()}'\"")
        assert connection.execute("PRAGMA user_version").fetchall()[0][0] == 1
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
    backup = tmp_path / f"{DATABASE_FILE}.backup-v1"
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
    assert dict(raised.value.context) == {"found": 99, "known": 1}
    assert (tmp_path / DATABASE_FILE).read_bytes() == before
    assert not (tmp_path / f"{DATABASE_FILE}.backup-v1").exists()


def test_failed_migration_changes_nothing(tmp_path: Path) -> None:
    with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE):
        pass
    broken = "CREATE TABLE extra (x TEXT) STRICT;\nNOT SQL;\n"
    with pytest.raises(sqlcipher3.OperationalError):
        open_database(tmp_path, SAMPLE_KEY, migrations=(*MIGRATIONS, broken))
    with open_database(tmp_path, SAMPLE_KEY) as database:
        assert database.execute("PRAGMA user_version")[0][0] == 1
        tables = {
            row[0]
            for row in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        assert "extra" not in tables
