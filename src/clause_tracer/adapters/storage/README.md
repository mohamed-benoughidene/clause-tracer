# adapters/storage

## Purpose
Fit the encrypted SQLCipher file to the `ReviewStore` and `SecretStore` ports.

## Spec
`docs/spec.md` sections 8 and 9.

## Input shape
Calls from `cli`, shaped by the `ReviewStore` and `SecretStore` ports in `core`.

- `create_database(folder, master_key, key_source, *, migrations=MIGRATIONS) -> Database` writes `key-source.json`, then makes `reviews.db`. `open_database(folder, master_key, *, migrations=MIGRATIONS) -> Database` opens one. `read_key_source(folder) -> KeySourceRecord | None` reads the record beside the file. `DATABASE_FILE` is `"reviews.db"` and `KEY_SOURCE_FILE` is `"key-source.json"`. `MIGRATIONS` holds the numbered SQL scripts: the first makes the store's tables, the second adds `suggestions` and `message_states` (each a sealed blob with its schema version, the suggestions by review and clause, the message by review), the third adds `customers` (a sealed customer by its id) and `not_covered_reads` (a sealed record by review), and the fourth adds `new_clauses` (a sealed new clause by review and position, 12d-M3-T2).
- `Database` holds `path` and `wrap_key`, and has `execute(sql, parameters=())`, `transaction()`, `checkpoint()` and `close()`.
- `SqlCipherReviewStore(database, *, input_classes)` implements every method of the `ReviewStore` port. `input_classes` maps a step name to its `StepInputs` class. A Draft's playbook id can change with `set_playbook_id`, which restarts the auto-delete clock.
- `SqlCipherSecretStore(database)` implements the three methods of the `SecretStore` port.
- `encode(value) -> bytes` returns the stored bytes; `decode(data, shape, *, part)` and `decode_ai_record(data, input_classes)` read them back.
- `derive_keys(master_key) -> tuple[bytes, bytes]` makes the page key and the wrap key with HKDF-SHA256. `new_review_key()`, `wrap_review_key(wrap_key, review_key)` and `unwrap_review_key(wrap_key, wrapped)` make and wrap a review key. `associated_data(table, review_id, item_id, schema_version)`, `seal(review_key, aad, plaintext)` and `open_sealed(review_key, aad, blob)` bind and seal a blob. `PAGE_KEY_INFO` and `WRAP_KEY_INFO` are the HKDF info strings.

## Output shape
- `create_database` and `open_database` return an open `Database`. A failed creation leaves no file.
- A stored shape is the canonical JSON of `to_plain`. Reading it rebuilds the shape with Pydantic and compares the bytes again.
- A sealed blob is a fresh 12-byte nonce followed by the AES-GCM output. Its associated data is the compact JSON list `[table, review_id, item_id, schema_version]`.
- `SqlCipherSecretStore` returns a secret `str`, or `None` when none is stored.
- The master key is 32 bytes; a wrapped review key is 40 bytes.
- Each review's status and date of last change are plain columns inside the encrypted file, so auto-delete and "Delete all reviews" work on a review that cannot be read (owner, 4 Dec 2026).

## Files on disk
- `reviews.db`: the SQLCipher file.
- `key-source.json`: the `key_source_to_bytes` record, written once when the store is made. It holds no secret in plain form.
- `reviews.db.backup-v<n>`: a copy made before migration `n + 1` runs. The first copy is kept.

## Errors
- `StorageCorruptError` with `context["part"]`: `"key_source"` for a missing or damaged key-source file; `"database"` for a missing or empty file, a file with no schema version, a wrong key or damage on disk; `"review_key"` for a wrapped key that does not unwrap; `"blob"` for a sealed blob that does not open; and `"review_row"`, `"ai_record"`, `"raw_record"`, `"derived_record"`, `"position_check"`, `"playbook"` or `"auto_delete_policy"` for a shape that does not read back. `decode_ai_record` gives `{"part": "ai_record", "step": <step>}` for an unknown step.
A file with no schema version also gives `reason` `"unfinished"` and `folder`, the data folder.
- `interrupt_running` also moves a damaged Running review: it changes the plain status column only, so auto-delete can remove the review when it is due. The review still does not open.
- `SchemaTooNewError` with `{"found": n, "known": m}` for a database or a key-source file from a newer version.
- `SecretStoreUnavailableError` with `{"provider_id": ..., "reason": "failed"}` when the database is closed.
- `ValueError("the record does not read back")` when a save could not be read back, and `ValueError("the secret is not valid text")` for a secret with a lone surrogate.
- `FileExistsError` when `create_database` finds a key-source file or a database already.

## Known limits
- A backup made before a migration keeps the old keys, so a review deleted later can still be read from it (system design 5.2, the honest claim).
- The review key protects deleted data only where the disk keeps old blocks. The app cannot overwrite a block on an SSD.

## Depends on
`core` only.

## Run alone
`.venv/bin/uv run python -m clause_tracer.adapters.storage`
