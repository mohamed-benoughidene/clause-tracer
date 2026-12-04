"""Adapter for encrypted storage of reviews, playbooks and the API key.

Implements a port defined in core (Spec section 8).
"""

from clause_tracer.adapters.storage.database import (
    DATABASE_FILE,
    KEY_SOURCE_FILE,
    Database,
    create_database,
    open_database,
    read_key_source,
)
from clause_tracer.adapters.storage.review_store import SqlCipherReviewStore
from clause_tracer.adapters.storage.secret_store import SqlCipherSecretStore

__all__: list[str] = [
    "DATABASE_FILE",
    "KEY_SOURCE_FILE",
    "Database",
    "SqlCipherReviewStore",
    "SqlCipherSecretStore",
    "create_database",
    "open_database",
    "read_key_source",
]
