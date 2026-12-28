"""The engine: start, auto-delete and "Delete all reviews" (S6-M5-T7).

Start-up order (planner): settings, the data folder, the engine lock, the
log, the store, the starter, the sweep, then auto-delete.
"""

import dataclasses
import logging
import signal
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from types import FrameType

from clause_tracer.adapters.keyring import KeyringSecretStore
from clause_tracer.cli._wiring import build_run_deps
from clause_tracer.cli.engine_lock import EngineLock
from clause_tracer.cli.env import CancelSwitch, CliEnv
from clause_tracer.cli.events import Event, EventSink, stream_sink
from clause_tracer.cli.keys import OPENROUTER_KEY_ID, OpenedStore, open_or_create_store
from clause_tracer.cli.logs import LOG_DIR_NAME, close_log, log_event, open_log
from clause_tracer.cli.runner import RunDeps, sweep_running
from clause_tracer.cli.settings_file import load_settings
from clause_tracer.cli.starter import load_starter
from clause_tracer.core import (
    AiClient,
    CancelCheck,
    Clock,
    ConfigError,
    InvalidApiKeyError,
    ReviewCancelled,
    ReviewStore,
    Settings,
    apply_auto_delete_setting,
    days_in_force,
)

SLEEP_SLICE_SECONDS = 0.1

# The cancel check of the run in progress, set by `ctrl_c_cancels`.
_RUN_CANCEL: ContextVar[CancelCheck | None] = ContextVar("run_cancel", default=None)


def cancellable_sleep(seconds: float) -> None:
    """The AI client's pause between two tries, which a cancel of the run ends.

    Every new try comes after a pause, so this stops all new tries. The try
    already sent is not stopped. Raises `ReviewCancelled`.
    """

    cancel = _RUN_CANCEL.get()
    left = seconds
    while True:
        if cancel is not None and cancel():
            raise ReviewCancelled({})
        if left <= 0:
            return
        nap = min(left, SLEEP_SLICE_SECONDS)
        time.sleep(nap)
        left -= nap


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class AutoDeleted:
    """What one auto-delete removed: how many reviews, and after how many days of no change."""

    count: int
    days: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Engine:
    """One open engine: the store, its log and the runner's dependencies."""

    settings: Settings
    data_dir: Path
    logger: logging.Logger
    opened: OpenedStore
    deps: RunDeps
    deleted_at_start: AutoDeleted

    @property
    def store(self) -> ReviewStore:
        """The review store of this engine."""

        return self.opened.store


def keyring_store_of(env: CliEnv) -> KeyringSecretStore:
    """The password store of this environment, with its own entry names."""

    return KeyringSecretStore(service_prefix=env.password_prefix, backend=env.password_backend)


@contextmanager
def open_engine(env: CliEnv) -> Iterator[Engine]:
    """Start the engine, and close what it opened in reverse order."""

    settings = load_settings(env.settings_path)
    data_dir = Path(settings.data_dir)
    try:
        data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError:
        raise ConfigError({"setting": "data_dir"}) from None
    with _locked(data_dir) as lock:
        try:
            logger = open_log(data_dir, settings.log_level)
        except OSError:
            raise ConfigError({"setting": "data_dir"}) from None
        opened: OpenedStore | None = None
        try:
            opened = open_or_create_store(
                data_dir,
                keyring_store=keyring_store_of(env),
                ask=env.ask_passphrase,
                say=_say_to(env),
                input_classes=env.input_classes,
            )
            opened.store.save_playbook(load_starter())
            sweep_running(opened.store, lock)
            deleted_at_start = run_auto_delete(opened.store, settings, env.clock, logger)
            deps = build_run_deps(
                store=opened.store,
                settings=settings,
                events=_events_to(env, logger),
                ai_client=_ai_client_for(env, opened),
                clock=env.clock,
            )
            yield Engine(
                settings=settings,
                data_dir=data_dir,
                logger=logger,
                opened=opened,
                deps=deps,
                deleted_at_start=deleted_at_start,
            )
        finally:
            if opened is not None:
                opened.database.close()
            close_log(logger)


@contextmanager
def _locked(data_dir: Path) -> Iterator[EngineLock]:
    """Hold the engine lock; a folder the app cannot use is a settings problem."""

    lock = EngineLock(data_dir)
    try:
        lock.__enter__()
    except OSError:
        raise ConfigError({"setting": "data_dir"}) from None
    try:
        yield lock
    finally:
        lock.__exit__()


def stored_key(opened: OpenedStore) -> str | None:
    """The OpenRouter key in the secret store, or None when none is saved."""

    return opened.secrets.get_secret(OPENROUTER_KEY_ID)


def _ai_client_for(env: CliEnv, opened: OpenedStore) -> AiClient | None:
    """The env's own client, else one built with a key read at each call (ADR 0005)."""

    if env.ai_client is not None or env.make_ai_client is None:
        return env.ai_client

    def key() -> str:
        found = stored_key(opened)
        if found is None:
            raise InvalidApiKeyError({"step": "key_missing"})
        return found

    return env.make_ai_client(key)


def _say_to(env: CliEnv) -> Callable[[str], None]:
    def say(text: str) -> None:
        env.stderr.write(text + "\n")
        env.stderr.flush()

    return say


def _events_to(env: CliEnv, logger: logging.Logger) -> EventSink:
    given = env.event_sink
    if given is not None:

        def to_sink(event: Event) -> None:
            given(event)
            log_event(logger, event)

        return to_sink
    to_stream = stream_sink(env.stderr)

    def sink(event: Event) -> None:
        to_stream(event)
        log_event(logger, event)

    return sink


def run_auto_delete(
    store: ReviewStore,
    settings: Settings,
    clock: Clock,
    logger: logging.Logger,
) -> AutoDeleted:
    """Apply the auto-delete setting, then delete what is due."""

    now = clock.now()
    stored = store.load_auto_delete_policy()
    policy = apply_auto_delete_setting(stored, settings.auto_delete_days, now)
    if policy != stored:
        store.save_auto_delete_policy(policy)
    days = days_in_force(policy, now)
    count = len(store.purge_expired(now, days))
    logger.info("auto_delete count=%d", count)
    return AutoDeleted(count=count, days=days)


def delete_all_reviews(store: ReviewStore, data_dir: Path, logger: logging.Logger) -> int:
    """Delete every review and the log files; keep the playbooks and the key."""

    review_ids = store.list_reviews()
    for review_id in review_ids:
        store.delete_review(review_id)
    close_log(logger)
    log_dir = data_dir / LOG_DIR_NAME
    if log_dir.is_dir():
        for path in log_dir.iterdir():
            if path.is_file():
                path.unlink()
    return len(review_ids)


@contextmanager
def ctrl_c_cancels(flag: CancelSwitch, *, enabled: bool) -> Iterator[None]:
    """Turn Ctrl+C into a cancel of this run, and restore the old handler.

    For the length of the run, `cancellable_sleep` reads the same flag.
    """

    token = _RUN_CANCEL.set(flag)
    try:
        if not enabled:
            yield
            return
        previous = signal.getsignal(signal.SIGINT)

        def handler(signum: int, frame: FrameType | None) -> None:
            flag.set()

        signal.signal(signal.SIGINT, handler)
        try:
            yield
        finally:
            signal.signal(signal.SIGINT, previous)
    finally:
        _RUN_CANCEL.reset(token)
