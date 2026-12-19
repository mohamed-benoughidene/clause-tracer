"""One store connection for each thread (S12A-M2-T6).

Input:   the engine of the main thread and the command environment.
Output: one engine for this thread, with its own database connection.
Effects: opens and closes a database connection.
"""

import dataclasses
from collections.abc import Iterator
from contextlib import contextmanager

from clause_tracer.adapters.keyring import KeyringSecretStore
from clause_tracer.adapters.storage import SqlCipherReviewStore, open_database
from clause_tracer.cli._wiring import build_run_deps
from clause_tracer.cli.engine import Engine, _events_to
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.keys import secret_store_for


@contextmanager
def thread_engine(base: Engine, env: CliEnv) -> Iterator[Engine]:
    """Open one connection for this thread, and close it at the end."""

    database = open_database(base.data_dir, base.opened.master_key)
    try:
        store = SqlCipherReviewStore(database, input_classes=env.input_classes)
        secrets = secret_store_for(
            base.opened.key_source,
            keyring_store=KeyringSecretStore(backend=env.password_backend),
            database=database,
        )
        deps = build_run_deps(
            store=store,
            settings=base.settings,
            events=_events_to(env, base.logger),
            ai_client=base.deps.ai_client,
            clock=env.clock,
        )
        opened = dataclasses.replace(base.opened, database=database, store=store, secrets=secrets)
        yield dataclasses.replace(base, opened=opened, deps=deps)
    finally:
        database.close()
