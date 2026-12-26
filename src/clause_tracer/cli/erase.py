"""Delete everything that the app keeps on this computer (S12C-M7-T3, Spec 8.3).

Input:   the settings file, the default data folder, the password store, and the folder that
         the caller holds the engine lock of, if any.
Output:  nothing, or an error that names what is left.
Effects: deletes the reviews, playbooks, customers, logs, keys and settings.

It opens no review, so it also works on a damaged store and needs no passphrase. The user can
pick the data folder, and it may hold files of their own: only files with the app's own names
are deleted, and a folder goes only when it is empty.
"""

import contextlib
from collections.abc import Callable
from pathlib import Path

from clause_tracer.adapters.keyring import MASTER_KEY_ID, KeyringSecretStore
from clause_tracer.adapters.storage import DATABASE_FILE, KEY_SOURCE_FILE
from clause_tracer.cli.engine_lock import LOCK_FILE_NAME, EngineLock
from clause_tracer.cli.keys import OPENROUTER_KEY_ID
from clause_tracer.cli.logs import LOG_DIR_NAME, LOG_FILE_NAME
from clause_tracer.cli.settings_file import default_data_dir, load_settings
from clause_tracer.core import ConfigError, KeyStoreState, SecretStoreUnavailableError


class EraseFailed(Exception):
    """Something is left: `part` is "files" or "keys"."""

    def __init__(self, part: str) -> None:
        super().__init__(part)
        self.part = part


def erase_everything(
    *,
    settings_path: Path,
    default_dir: Path | None,
    secrets: KeyringSecretStore,
    held: Path | None = None,
    before_delete: Callable[[], None] = lambda: None,
) -> None:
    """Check first that nothing is in the way, then delete the reviews before their key.

    `before_delete` runs between the checks and the first deletion: the engine closes its files
    there. The caller deletes the lock file of `held` with `tidy`, after it let the lock go.
    """

    folders = _folders(settings_path, default_dir, held)
    with contextlib.ExitStack() as locks:
        for folder in folders:
            if folder != held:
                locks.enter_context(EngineLock(folder))
        state = secrets.state()
        if state is KeyStoreState.LOCKED:
            raise SecretStoreUnavailableError({"provider_id": MASTER_KEY_ID, "reason": "locked"})
        before_delete()
        try:
            for folder in folders:
                _delete_files(folder)
        except OSError:
            raise EraseFailed("files") from None
        if state is KeyStoreState.READY:
            _delete_keys(secrets)
        try:
            settings_path.unlink(missing_ok=True)
            settings_path.with_name(settings_path.name + ".tmp").unlink(missing_ok=True)
        except OSError:
            raise EraseFailed("files") from None
    for folder in folders:
        if folder != held:
            tidy(folder)
    _remove_if_empty(settings_path.parent)


def tidy(folder: Path) -> None:
    """Delete the lock file, then the folder when nothing else is in it."""

    with contextlib.suppress(OSError):
        (folder / LOCK_FILE_NAME).unlink(missing_ok=True)
    _remove_if_empty(folder)


def _folders(settings_path: Path, default_dir: Path | None, held: Path | None) -> list[Path]:
    """Every folder that may hold reviews: the open one, the saved one and the default one."""

    named = [] if held is None else [held]
    # A broken settings file names no folder. The default one and the keys still go.
    with contextlib.suppress(ConfigError):
        named.append(Path(load_settings(settings_path).data_dir))
    if default_dir is not None:
        named.append(default_dir)
    elif default_data_dir() in named:
        raise RuntimeError("the caller did not name the default data folder")
    folders: list[Path] = []
    for folder in named:
        is_new = all(folder.resolve() != known.resolve() for known in folders)
        if is_new and folder.is_dir():
            folders.append(folder)
    return folders


def _delete_files(folder: Path) -> None:
    """Delete the app's own files, the reviews first.

    A store opens only with both the database and its key source, so these two go one after
    the other: when a later file can't go, the next start makes a new store and can try again.
    """

    logs = folder / LOG_DIR_NAME
    for path in (
        *(folder / f"{DATABASE_FILE}{end}" for end in ("-wal", "-shm", "-journal")),
        folder / DATABASE_FILE,
        folder / KEY_SOURCE_FILE,
        *sorted(folder.glob(f"{DATABASE_FILE}.backup-v*")),
        folder / f"{KEY_SOURCE_FILE}.tmp",
        *sorted(logs.glob(f"{LOG_FILE_NAME}*")),
    ):
        path.unlink(missing_ok=True)
    _remove_if_empty(logs)


def _delete_keys(secrets: KeyringSecretStore) -> None:
    """Delete both keys, and read them back: the store is silent when a delete fails."""

    try:
        for key_id in (OPENROUTER_KEY_ID, MASTER_KEY_ID):
            secrets.delete_secret(key_id)
            if secrets.get_secret(key_id) is not None:
                raise EraseFailed("keys")
    except SecretStoreUnavailableError:
        raise EraseFailed("keys") from None


def _remove_if_empty(folder: Path) -> None:
    with contextlib.suppress(OSError):
        folder.rmdir()
