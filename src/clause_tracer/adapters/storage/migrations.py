"""The numbered migrations of the SQLCipher file (S6-M3-T5).

A migration is only ever added at the end, never changed (D7).
"""

from typing import Final

MIGRATIONS: Final[tuple[str, ...]] = (
    (
        "CREATE TABLE review_keys (review_id TEXT PRIMARY KEY, wrapped_key BLOB NOT NULL) STRICT;\n"  # noqa: E501
        "CREATE TABLE reviews (review_id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL, status TEXT NOT NULL, last_change TEXT NOT NULL, blob BLOB NOT NULL) STRICT;\n"  # noqa: E501
        "CREATE TABLE records (seq INTEGER PRIMARY KEY, record_id TEXT NOT NULL UNIQUE, review_id TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('ai', 'raw', 'derived')), raw_kind TEXT, step TEXT, cache_key TEXT, request_sha256 TEXT, schema_version INTEGER NOT NULL, blob BLOB NOT NULL) STRICT;\n"  # noqa: E501
        "CREATE INDEX records_by_review ON records (review_id, kind, seq);\n"
        "CREATE UNIQUE INDEX derived_cache_key ON records (review_id, cache_key) WHERE kind = 'derived';\n"  # noqa: E501
        "CREATE TABLE position_checks (review_id TEXT NOT NULL, position_id TEXT NOT NULL, schema_version INTEGER NOT NULL, blob BLOB NOT NULL, PRIMARY KEY (review_id, position_id)) STRICT;\n"  # noqa: E501
        "CREATE TABLE playbooks (playbook_id TEXT PRIMARY KEY, json BLOB NOT NULL) STRICT;\n"
        "CREATE TABLE auto_delete_policy (slot INTEGER PRIMARY KEY CHECK (slot = 1), json BLOB NOT NULL) STRICT;\n"  # noqa: E501
        "CREATE TABLE secrets (provider_id TEXT PRIMARY KEY, secret TEXT NOT NULL) STRICT;\n"
    ),
    (
        "CREATE TABLE suggestions (review_id TEXT NOT NULL, clause_id TEXT NOT NULL, schema_version INTEGER NOT NULL, blob BLOB NOT NULL, PRIMARY KEY (review_id, clause_id)) STRICT;\n"  # noqa: E501
        "CREATE TABLE message_states (review_id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL, blob BLOB NOT NULL) STRICT;\n"  # noqa: E501
    ),
    (
        "CREATE TABLE customers (customer_id TEXT PRIMARY KEY, json BLOB NOT NULL) STRICT;\n"
        "CREATE TABLE not_covered_reads (review_id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL, blob BLOB NOT NULL) STRICT;\n"  # noqa: E501
    ),
    (
        "CREATE TABLE new_clauses (review_id TEXT NOT NULL, position_id TEXT NOT NULL, schema_version INTEGER NOT NULL, blob BLOB NOT NULL, PRIMARY KEY (review_id, position_id)) STRICT;\n"  # noqa: E501
    ),
)
