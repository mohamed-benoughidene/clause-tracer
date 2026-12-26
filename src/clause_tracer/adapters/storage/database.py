"""The SQLCipher file, its pragmas and its numbered migrations (S6-M3-T5).

Making a store writes `key-source.json` first, then `reviews.db`. Opening
a store with no key-source file is damage: the adapter never writes a new
one beside an existing database.
"""

import os
import shutil
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

import sqlcipher3

from clause_tracer.adapters.storage.crypto import derive_keys
from clause_tracer.adapters.storage.migrations import MIGRATIONS
from clause_tracer.core import (
    KeySourceRecord,
    SchemaTooNewError,
    StorageCorruptError,
    key_source_from_bytes,
    key_source_to_bytes,
)

DATABASE_FILE: Final = "reviews.db"
KEY_SOURCE_FILE: Final = "key-source.json"
# How long a write waits while another part of the app writes. The library gives up after 5
# seconds, which was too short on a slow disk.
WRITE_WAIT_SECONDS: Final = 30.0


def read_key_source(folder: Path) -> KeySourceRecord | None:
    """Read the key-source record beside the database, or None when absent."""

    path = folder / KEY_SOURCE_FILE
    if not path.exists():
        return None
    return key_source_from_bytes(path.read_bytes())


class Database:
    """One open, keyed SQLCipher file."""

    def __init__(self, path: Path, wrap_key: bytes) -> None:
        self.path = path
        self.wrap_key = wrap_key
        self._connection: Any = None
        self._open = False

    def execute(self, sql: str, parameters: Sequence[object] = ()) -> list[tuple[Any, ...]]:
        """Run one statement and return its rows; damage on disk is `StorageCorruptError`."""

        try:
            return list(self._connection.execute(sql, parameters).fetchall())
        except sqlcipher3.DatabaseError as error:
            if _is_disk_damage(error):
                raise StorageCorruptError({"part": "database"}) from None
            raise

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Run a block in one write transaction, or roll it back."""

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._connection.execute("COMMIT")
        except BaseException:
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")
            raise

    def checkpoint(self) -> None:
        """Move the write-ahead log into the file and truncate it."""

        self.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def close(self) -> None:
        """Checkpoint and close the file; a second call does nothing."""

        if not self._open:
            return
        self.checkpoint()
        self._connection.close()
        self._open = False

    def _abandon(self) -> None:
        """Close the file with no checkpoint, after a failure; a second call does nothing."""

        if not self._open:
            return
        self._connection.close()
        self._open = False

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def create_database(
    folder: Path,
    master_key: bytes,
    key_source: KeySourceRecord,
    *,
    migrations: Sequence[str] = MIGRATIONS,
) -> Database:
    """Write the key-source file and make a new, migrated database."""

    key_source_path = folder / KEY_SOURCE_FILE
    database_path = folder / DATABASE_FILE
    some_file_exists = key_source_path.exists() or database_path.exists()
    if some_file_exists:
        raise FileExistsError(f"{KEY_SOURCE_FILE} or {DATABASE_FILE} already exists")
    temporary = folder / f"{KEY_SOURCE_FILE}.tmp"
    with temporary.open("wb") as handle:
        handle.write(key_source_to_bytes(key_source))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, key_source_path)
    database: Database | None = None
    try:
        database = _connect(database_path, master_key)
        _migrate(database, migrations)
    except BaseException:
        if database is not None:
            database._abandon()
        for name in (
            KEY_SOURCE_FILE,
            DATABASE_FILE,
            f"{DATABASE_FILE}-wal",
            f"{DATABASE_FILE}-shm",
        ):
            (folder / name).unlink(missing_ok=True)
        raise
    return database


def open_database(
    folder: Path,
    master_key: bytes,
    *,
    migrations: Sequence[str] = MIGRATIONS,
) -> Database:
    """Open an existing store and bring it to the last migration."""

    if not (folder / KEY_SOURCE_FILE).exists():
        raise StorageCorruptError({"part": "key_source"})
    database_path = folder / DATABASE_FILE
    if not database_path.exists():
        raise StorageCorruptError({"part": "database"})
    # An empty file is damage: SQLCipher would treat it as a new database
    # and write a header, so this check comes before connecting.
    if database_path.stat().st_size == 0:
        raise StorageCorruptError({"part": "database"})
    database = _connect(database_path, master_key)
    try:
        if _is_unmigrated(database):
            raise StorageCorruptError(
                {"part": "database", "reason": "unfinished", "folder": str(folder)}
            )
        _migrate(database, migrations)
    except BaseException:
        database._abandon()
        raise
    return database


SQLITE_CORRUPT: Final = 11
SQLITE_NOT_A_DATABASE: Final = 26


def _is_disk_damage(error: sqlcipher3.DatabaseError) -> bool:
    """True when SQLite says the file is damaged or is not a database."""

    code = getattr(error, "sqlite_errorcode", None)
    return code in (SQLITE_CORRUPT, SQLITE_NOT_A_DATABASE)


def _is_unmigrated(database: Database) -> bool:
    """True when the file has no schema version, so it cannot be a finished store."""

    return int(database.execute("PRAGMA user_version")[0][0]) == 0


def _connect(path: Path, master_key: bytes) -> Database:
    """Open the file with its page key and the pragmas of ADR 0006."""

    page_key, wrap_key = derive_keys(master_key)
    database = Database(path, wrap_key)
    connection = sqlcipher3.connect(str(path), timeout=WRITE_WAIT_SECONDS, isolation_level=None)
    connection.execute("PRAGMA cipher_log_level = NONE")
    connection.execute(f"PRAGMA key = \"x'{page_key.hex()}'\"")
    try:
        connection.execute("SELECT count(*) FROM sqlite_master").fetchall()
    except sqlcipher3.DatabaseError:
        connection.close()
        raise StorageCorruptError({"part": "database"}) from None
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA temp_store = 2")
        connection.execute("PRAGMA secure_delete = ON")
        connection.execute("PRAGMA journal_size_limit = 0")
    except BaseException:
        connection.close()
        raise
    database._connection = connection
    database._open = True
    return database


def _migrate(database: Database, migrations: Sequence[str]) -> None:
    """Apply every migration after the stored version, with a backup first."""

    current = int(database.execute("PRAGMA user_version")[0][0])
    if current > len(migrations):
        database._abandon()
        raise SchemaTooNewError({"found": current, "known": len(migrations)})
    has_older_schema = 0 < current < len(migrations)
    if has_older_schema:
        database.checkpoint()
        backup = database.path.with_name(f"{database.path.name}.backup-v{current}")
        if not backup.exists():
            _write_backup(database.path, backup)
    for number in range(current + 1, len(migrations) + 1):
        with database.transaction():
            for statement in migrations[number - 1].split(";\n"):
                if statement.strip():
                    database.execute(statement)
            database.execute(f"PRAGMA user_version = {number}")


def _write_backup(source: Path, backup: Path) -> None:
    """Copy the file to a temporary name, flush it to disk, then give it the backup name."""

    temporary = backup.with_name(f"{backup.name}.tmp")
    try:
        shutil.copyfile(source, temporary)
        with temporary.open("r+b") as handle:
            os.fsync(handle.fileno())
        os.replace(temporary, backup)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
