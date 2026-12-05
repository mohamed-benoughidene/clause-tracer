# Stage 6 plan: the encrypted store, secrets, the runner and the first commands

| | |
| --- | --- |
| Stage | 6: `core` (store contract), `adapters/storage`, `adapters/keyring`, `cli` |
| Status | Done |
| Branch | One branch for each milestone: `feat/core-m1-store-contract`, `feat/adapters-m2-keyring`, `feat/adapters-m3-encrypted-store`, `feat/cli-m4-runner`, `feat/cli-m5-commands`, `feat/cli-m6-checks-and-close`. See [the README](README.md), "Branches and pull requests" |
| Accepted on | 4 Dec 2026 |
| Stage outline | [System design section 15.6](../system-design.md#156-stage-6-the-encrypted-store-secrets-the-runner-and-the-first-commands) |

**Writing status.** This plan is written one milestone at a time (3 Dec 2026). Milestone 1 has its tasks; the owner approved its shapes and rules on 3 Dec 2026. Milestone 2 has its tasks; the owner approved its shapes and rules on 3 Dec 2026. Milestone 3 has its tasks; the owner approved its rules and answered open questions 4 and 5 on 3 Dec 2026. Milestone 4 has its tasks; the owner approved its rules and answered open questions 1, 6, 7 and 8 on 3 Dec 2026. Milestone 5 has its tasks; the owner approved its rules and answered open questions 3 and 9 to 13 on 4 Dec 2026. Milestone 6 has its tasks; the owner approved its rules and answered open question 14 on 4 Dec 2026. The owner accepted the whole plan on 4 Dec 2026, after the hand-over check.

**Stage 6 changes stage 1 code.** Milestone 1 changes `core`, the module of build stage 1: new store methods and shapes, a new playbook check code (N15) and a new test. S6-M3-T2 adds the canonical JSON bytes to `core`'s request hash, with the hash value unchanged. S6-M4-T1 adds `EngineBusyError` to `core`'s error tree. The stage 1 plan is done and stays unchanged; this plan holds the work.

## 1. Goal

A review of the Spec 14.5 sample runs through the steps built so far, is saved encrypted on disk, can be interrupted and resumed with no step run twice, and is deleted on schedule by a fixed clock. The command line has `review`, `privacy`, `send`, `resume` and `list`.

## 2. Scope

### Builds

- **The store contract (M1).** New `ReviewStore` methods and `core` shapes for a review's own row, raw records, derived records, position checks, playbooks and the auto-delete policy; the Spec 6.3 transition table; the cost total; the written-by schema test; the suite-wide socket block.
- **Secrets (M2).** The `keyring` adapter with its backend pinned per system, the 32-byte master key, and the Argon2id passphrase fallback.
- **The encrypted store (M3).** `sqlcipher3` with a key per review, associated data, the pragmas, numbered migrations with a backup first; a `SecretStore` backed by the store for when there is no system key store.
- **The runner (M4).** The hand-written runner in `cli` with `StepSpec`, cache keys, the call and parse split, statuses, cancel, events, settings, exit codes, logs with no contract text, and the command-line words.
- **Playbook files and the commands (M5).** The `.ctplaybook` reader and export; `review`, `privacy`, `send`, `resume` and `list`; auto-delete at start-up and while the engine runs.
- **Close (M6).** Coverage floors, architecture tests, the static host-string test, and the docs.

### Leaves to later stages

The [plans README](README.md#work-moved-from-stage-6-to-a-later-stage) repeats this list, so that the planners of stages 8, 9, 11 and 12 see it.

- The four privacy fixes (untick, merge, split, replace text) and computing doubt marks: the first milestone of stage 9, before anything is sent (N10, N20).
- Re-run: stage 8. Done and Undo: stage 12 (Q-B2).
- Fixing a wrong clause split by hand: stage 12 (Q-B4).
- Customers and the Customers screen: stage 12. No stage 6 command makes a customer.
- The message's ticks and tone, the message itself and suggestions, kept as user state: stage 11.
- The cost estimate shown before sending, the spend ledger and the cap: stage 9.
- `keyring` inside the frozen app: stage 12 (Q-B7).
- The "Copy error details" button, the auto-delete warning, its confirm window and the count of affected reviews: stage 12 (Q-B1, Q-B3).
- Auto-delete on a timer while the engine runs: stage 12, with `serve`. A stage 6 command runs auto-delete at its start and after each sent run (S6-M5-T7).

## 3. Read first

- [Spec](../spec.md) sections 3, 4.1, 4.4, 6.2, 6.3, 8.3, 8.4, 9 and 13.
- [System design](../system-design.md) sections 3.4, 5, 6.1, 6.2, 6.4, 7, 8.1, 8.3, 9.1 and 15.6.
- [Testing strategy](../testing-strategy.md) sections 1, 2, 3, 4 (`adapters` and `cli` rows), 8, 10, 11, 12 and 13.
- [ADR 0005](../adr/0005-engine-runner-shapes-and-ports.md) with every amendment, [ADR 0006](../adr/0006-encrypted-storage-and-secrets.md) with every amendment, [ADR 0015](../adr/0015-provider-ready-seam.md), [ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md).
- [Stage 5, section 9](stage-05-ingest-word-pdf.md#9-notes-for-the-next-stage), and the "Decide before stage 6" list in [the README](README.md#decide-before-stage-6).
- [The owner's answers for stage 6](../../reports/Stage%206%20owner%20question%20answers.md). The ids in this plan point to its sections. The table below gives the answer the owner accepted for each id that milestone 1 uses, and where it is recorded; where the report gives options, the table wins.

**Owner decisions used by milestone 1** (all 3 Dec 2026):

| Id | Decision | Recorded in |
| --- | --- | --- |
| Q-B2 | Stage 6 builds Draft, Running, Ready to check, Interrupted, Failed, Resume and Retry; one pure Spec 6.3 table in `core`. Re-run: stage 8; Done and Undo: stage 12 | System design 15.6, 15.8, 15.12 (S6-M1-T3) |
| Q-B6, N18 | A review's cost is the sum of its stored AI records; the total keeps the count of calls with no price, never an estimate | System design 6.1, 15.6 (S6-M1-T4) |
| Q-B5 | The store refuses any change to a starter; a Draft whose playbook was deleted cannot be sent | System design 15.6 (S6-M1-T14) |
| N5 | Resume keeps every finished step whatever the current model, so the store finds a finished step by review and step name | System design 7 (S6-M1-T12 method) |
| N6 | Send, Resume and Retry restart the auto-delete clock; a Running review is never deleted | Spec 9 (S6-M1-T10, T11) |
| N7 | Rule (ii): the store keeps the last value applied; a lowered value waits 3 days, during which the old value applies | Spec 9, system design 15.6 (S6-M1-T8) |
| Open question 15 | While the clock is behind the last lowering, a lower value is not applied (owner, 4 Dec 2026) | Spec 9, system design 15.6 (S6-M1-T19, T20) |
| N19 | "Keep it" sets the last change to now (here: to the later of the stored value and now) | Spec 9 (S6-M1-T10) |
| Q-B1 | Stage 6 builds the engine rules of auto-delete; the warning, its confirm window and the count of affected reviews are stage 12 | System design 15.6 (S6-M1-T8) |
| N15 | `check_playbook` reports a non-finite limit with a new problem code instead of raising | `core` README, system design 3.4 (S6-M1-T2) |
| Q-D4 | Testing strategy 4 names `InMemoryReviewStore`; the code is not renamed | Testing strategy 4 (S6-M1-T9) |
| Q-B11 | The default suite blocks every socket, Unix sockets too | Testing strategy 13 (S6-M1-T1) |
| Q-F2 | The planner defines the new `core` shapes; the owner approves them with this plan | ADR 0005, amendment of 14 Nov 2026 |

**Owner decisions used by milestone 2** (all 3 Dec 2026):

| Id | Decision | Recorded in |
| --- | --- | --- |
| Q-A4 | The passphrase comes only from a terminal prompt (milestone 5) and only wraps the random 32-byte master key; the store records its key source once and never switches silently | System design 5.2 (S6-M2-T6) |
| Q-A5 | Argon2id from `cryptography` 50.0.2: 64 MiB, 3 passes, 4 lanes, 16-byte salt, 32-byte key; the settings and salt are stored beside the wrapped key | ADR 0006, system design 5.2 (S6-M2-T6) |
| Q-B7 | The adapter builds the backend class for each system directly; a test checks the 2,560-byte Windows limit; the frozen-app check moves to stage 12 | ADR 0006 (S6-M2-T6) |
| N3 | On Windows the secrets are saved for this computer only (`CRED_PERSIST_LOCAL_MACHINE`) | ADR 0006 (S6-M2-T6) |
| N13 (a) | A closed unlock window, or a closed window that creates a first password store (owner, 4 Dec 2026), is not "no password store": the command stops with exit 5 and never asks for a passphrase | ADR 0006 (S6-M2-T6) |
| Q-B10 | `MIT-0` joins the allowed licences (for `cffi`) | Testing strategy 8 (S6-M2-T1) |
| Q-B11 | Real-password-store tests are marked and run in their own CI step, which fails and never skips; each test asserts its backend class | Testing strategy 12 (S6-M2-T5) |
| Q-D5 | `adapters` stays one module; each adapter folder has its own README and `__main__` and shares `tests/` and `samples/` | Testing strategy 12 (S6-M2-T6) |
| Q-F4 | The real adapter's "unavailable" contract case uses a backend that raises, with no D-Bus trick | `tests/contracts/` (S6-M2-T5) |

**Owner decisions used by milestone 3** (all 3 Dec 2026):

| Id | Decision | Recorded in |
| --- | --- | --- |
| Q-A6 | Each request is stored as the exact JSON bytes that `request_sha256` hashes, with the hash beside it; `cli` passes the map from step name to input class; the read-back request has the stored hash | System design 15.6 (S6-M3-T9) |
| Open question 2 | The key-source record lives in `key-source.json` beside the encrypted file, written once when the store is made | System design 5.2 (S6-M3-T9) |
| N13 (b) | With no system password store, the API key lives inside the encrypted file, never in a plain or second file | `adapters/storage` README (S6-M3-T7) |
| Q-B10 | `sqlcipher3` is allowed by the SHA-256 of its LICENSE file; a mypy override for `sqlcipher3` | `scripts/README.md` (S6-M3-T1) |
| N2 | One notices file with the full SQLCipher (BSD-3-Clause) and OpenSSL (Apache-2.0) texts, in the change that adds `sqlcipher3` | `THIRD_PARTY_NOTICES.md` (S6-M3-T1) |
| N4 | `cipher_memory_security` stays off, with the reasons written down | ADR 0006 (S6-M3-T9) |
| Open question 4 | The review key seals everything of one review: its row, its AI, raw and derived records and its position checks. Changed 4 Dec 2026: each review's status and date of last change are also plain columns (S6-M3-T12). | System design 5.2 (S6-M3-T9) |
| Open question 5 | HKDF-SHA256 makes two keys from the master key: one opens the SQLCipher file, one wraps the review keys | System design 5.2, ADR 0006 (S6-M3-T9) |

**Owner decisions used by milestone 4** (all 3 Dec 2026):

| Id | Decision | Recorded in |
| --- | --- | --- |
| Q-A1 | One engine per data folder, held by an OS lock that the system frees when the process dies; a second command stops with exit 5; the runner works per review; at start-up every Running review becomes Interrupted. How many reviews run at once, and closed tabs: stage 12 | System design 6.1, 8.1, 15.6, 15.12; Spec 13; ADR 0009 note (S6-M4-T13, T16) |
| N16 | Every event and every cancel carries `review_id` | System design 6.1 (S6-M4-T9) |
| Q-D3 | Settings read once at start-up; the runner calls a getter before each AI call; a review keeps its own privacy mode | ADR 0005, amendment of 3 Dec 2026; Spec 6.2; system design 7 (already written) |
| N5 | Resume keeps every finished step whatever the current model | ADR 0005 amendment, system design 7 (S6-M4-T16) |
| N8 | The code steps run while the review is a Draft; it becomes Running only when it is sent | `cli/README.md` (S6-M4-T16) |
| N22 | `DuplicateRecordError` gives exit 1, with a log entry of codes and ids only | System design 6.2 (S6-M4-T16) |
| Q-B3 | "Copy error details" holds the app version, the step and the code; the command line prints it on errors; the button is stage 12 | `cli/README.md` (S6-M4-T14) |
| Q-B6, N18 | The cost so far is the sum of the stored AI records, with the count of calls with no price | System design 6.1 (S6-M1-T4; used by S6-M4-T13) |
| Q-C0 to Q-C6 | Words plus the code on each line, from one table in `cli`; the accepted words of Q-C1 to Q-C6 | ux-copy 4.19; Spec 13; plans README one-list rows 8 to 11 (S6-M4-T7) |
| Q-F1 | The cache key is the SHA-256 of one canonical JSON object of named fields; unused fields are `null` (planner detail, with open question 6) | ADR 0005 amendment (S6-M4-T16) |
| Q-F3 | The map from error to exit code is an owner table | `cli/tests/tables/exit_codes.toml` (S6-M4-T2, T3) |
| Open question 1 | `ReviewNotFoundError` gives exit 2, `StarterPlaybookError` exit 1, `WrongPassphraseError` exit 5 | System design 6.2 (S6-M4-T16) |
| Open question 6 | A code-only step's key has `null` for `prompt_hash`, `model` and `privacy_mode`; after a model change, a half-finished AI step sends its calls again | ADR 0005 amendment, `cli/README.md` (S6-M4-T16) |
| Open question 7 | The command-line words in the ux-copy 4.19 box, and the copy-lint allow-list line for "unlock" | ux-copy 4.19, `scripts/copy_lint_allow.txt` (S6-M4-T7) |
| Open question 8 | `settings.json` in the config folder; the default data folder per system; Spec 14.3 defaults when the file is missing | `cli/README.md` (S6-M4-T5, T16) |

**Owner decisions used by milestone 5** (3 Dec 2026 for the Q and N ids; 4 Dec 2026 for the planner rules and open questions 3 and 9 to 13):

| Id | Decision | Recorded in |
| --- | --- | --- |
| Q-A2, N14 | Strict JSON `.ctplaybook` read and written in `cli`, with the N14 size figures, no hidden characters, no imported "why" notes, ids from the file, one BOM removed; export drops the customer and the notes | `cli/README.md`; system design 15.6; Spec 13 (S6-M5-T1, T3, T14) |
| Q-A3, N8, N9, N10, N11, Q-G1, N21 | `review` stops at a Draft with exit 0; `privacy` shows and confirms, real names only on a terminal; `send` takes the snapshot and runs; `resume` also retries; `list`; no privacy edits in stage 6 | System design 6.2, 15.6; `cli/README.md` (S6-M5-T8 to T11, T14) |
| Q-A4, N12, N13 a | Passphrase only from a terminal, asked twice at creation; a locked password store stops with exit 5; the source in `key-source.json` is the only one used | `cli/README.md` (S6-M5-T5) |
| Q-B5 | A Draft whose playbook was deleted cannot be sent (`pick_playbook`) | `cli/README.md` (S6-M5-T10) |
| Q-B8, Q-B9 | `cli` chains find, group, confirm and `anonymise`; the doubt slot is empty until stage 9 | `cli/README.md` (S6-M5-T6, T9) |
| Planner rules | Versioned starter id; `privacy` continues a Draft; the `read` step takes the review's name; `NoDetector` until stage 7; refusals in `cli`; Ctrl+C caught only during a run; sweep before auto-delete; auto-delete at start-up and after each sent run; export and "Delete all reviews" with no command yet | `cli/README.md` (S6-M5-T14) |
| Open question 3 | The API key lives in the system password store when it works, else in the encrypted file | ADR 0006 (S6-M5-T5, T14) |
| Open question 9 | No party details in stage 6; first milestone of stage 9 | Plans README "Work moved" (S6-M5-T14) |
| Open question 10 | Refusals: exit 2 for state, 5 for passphrase, 6 for Ctrl+C outside a run | System design 6.2 (S6-M5-T4, T14) |
| Open question 11 | One-line import preview; name as in the file; an equal saved playbook is used again | `cli/README.md` (S6-M5-T8) |
| Open question 12 | Read the files before the store opens or a review is made | `cli/README.md` (S6-M5-T8) |
| Open question 13 | The command-line words of S6-M5-T4, and four quieted lint warnings | ux-copy 4.19 (S6-M5-T4) |
| Key reuse | A new store uses a master key that the password store already holds, and never writes over it (owner, 5 Dec 2026) | ADR 0006, system design 5.2 (S6-M5-T14) |
| Three messages | The words for a damaged review in `list`, a store that was never finished and a passphrase that cannot be read (owner, 5 Dec 2026) | ux-copy 4.19 (S6-M5-T4) |

**Owner decisions used by milestone 6** (all 4 Dec 2026):

| Id | Decision | Recorded in |
| --- | --- | --- |
| Planner rules | Architecture tests across modules; a "not built yet" `__main__` in the `presidio` and `openrouter` folders (Q-D5 as written); floors `adapters` 70% and `cli` 60%, counting each package's own tests, checked on both CI runners; the "Decide before stage 6" table emptied with its heading kept; the owner accepts the stage | Testing strategy 11, 12; plans README (S6-M6-T1, T3, T4, T5) |
| Open question 14 | The host test allows the four Word XML namespace names by exact text, reads only the strings of the package's `.py` files outside `tests/`, and records its known limit | Testing strategy 8 (S6-M6-T2) |

## 4. Checks before starting

Each check names the milestone that needs it. If one fails, stop and bring it to the owner.

- [x] **(M1)** The whole free suite passes with all sockets blocked on Windows. Checked on Linux (Python 3.13.5, 3 Dec 2026: 3,250 passed, 1 skipped, 1 xfailed). Windows is checked by the CI run of S6-M1-T1. Both CI jobs passed on that pull request (#265, head `1b3249b`, run 47321825204).
- [x] **(M2)** Argon2id derives a key and `aes_key_wrap` wraps one, with `cryptography` 50.0.2, on both CI runners. Ticked when the milestone 2 pull request passes CI: S6-M2-T3's tests run in the default suite on both runners. Context7, 3 Dec 2026: `Argon2id(*, salt, length, iterations, lanes, memory_cost, ad=None, secret=None)`, `memory_cost` in KiB (64 MiB is `65536`), and it raises `UnsupportedAlgorithm` when the OpenSSL build lacks it; a wrong key in `aes_key_unwrap` raises `InvalidUnwrap`. Both CI jobs passed on that pull request (#266, head `cf6c38f`, run 47363417527).
- [x] **(M2)** Whether `keyring` ships type hints (`py.typed`), for mypy strict. Yes: `keyring` 25.7.0 ships `py.typed`, and its base class `KeyringBackend` types `get_password`, `set_password` and `delete_password` (installed package read, 3 Dec 2026). `pywin32-ctypes` has none: S6-M2-T1 adds a mypy override.
- [x] **(M2)** The 2,560-byte limit of a Windows credential, in Microsoft's documentation (not in the keyring docs). Microsoft Learn, `CREDENTIALW`, read 3 Dec 2026: `CredentialBlobSize` "cannot be larger than CRED_MAX_CREDENTIAL_BLOB_SIZE (5*512) bytes"; `CRED_PERSIST_LOCAL_MACHINE` is "not visible to logon sessions for this user on other computers".
- [x] **(M2)** In the installed `keyring` 25.7.0: `WinVaultKeyring().persist` accepts `"local machine"`, and SecretService raises `KeyringLocked` when the unlock prompt is dismissed. Source read 3 Dec 2026: the `persist` setter maps `"local machine"` to `win32cred.CRED_PERSIST_LOCAL_MACHINE` (default `CRED_PERSIST_ENTERPRISE`); `get_preferred_collection` and `unlock` raise `KeyringLocked`; `KeyringBackend.__init__` copies every `KEYRING_PROPERTY_*` environment variable onto the backend (S6-M2-T4 clears them).
- [x] **(M3)** The order of `PRAGMA key` and `PRAGMA cipher_log_level`, run locally (3 Dec 2026, `sqlcipher3` 0.6.5 in a scratch environment: SQLCipher 4.20.0 community, OpenSSL 3.6.0, Linux). Both orders work and read back `NONE`; the plan sets `cipher_log_level` first. The pragmas read back `wal`, `2`, `1`, `0`, and `cipher_memory_security` reads back the string `'0'`. A wrong key and no key raise `DatabaseError("file is not a database")` and wrote nothing to standard error. Windows is checked by the CI of the milestone 3 pull request.
- [x] **(M3)** Pydantic 2.14.4 (the locked version) reads back the exact JSON of a stored request, base64 bytes included (Q-A6). Local run and Context7, 3 Dec 2026: a plain `TypeAdapter` reads base64 text into the wrong bytes; a `BaseModel` box with `val_json_bytes="base64"` reads an `AiRecord` (with a step-input subclass holding bytes and a `Decimal`) and a `Playbook` back equal, and their JSON bytes equal the stored bytes. mypy strict passes on the box with one `type: ignore[valid-type]`.
- [x] **(M3)** The licence files (3 Dec 2026). The LICENSE inside the `sqlcipher3` 0.6.5 Linux wheel is the zlib licence, SHA-256 `fa23cf250126548e90008fe92de4ee76d485bfbb3592f5be8aa731775892a960` (read from the Linux wheel only; the Windows wheel is checked by CI after LF normalising). The wheel ships no `py.typed`. The OpenSSL 3.6.0 source has `LICENSE.txt` and `AUTHORS.md` and no NOTICE file (GitHub API, tag `openssl-3.6.0`), so Apache-2.0 section 4(d) asks for nothing more (N2). SQLCipher's licence is `LICENSE.md` at tag `v4.20.0` (BSD-3-Clause). `uv add sqlcipher3==0.6.5` resolves on a copy of the lock.
- [x] **(M3)** The version 1 schema of S6-M3-T5, run as written (3 Dec 2026): `sqlcipher3` 0.6.5 (SQLite 3.54.1) accepts every `STRICT` table and refuses a text in an `INTEGER` column; the partial unique index refuses a second derived row with the same cache key in one review and allows a raw row with it; a repeated `record_id` raises `IntegrityError`; the `ON CONFLICT ... DO UPDATE` upsert keeps the last secret; `NOT SQL` raises `OperationalError`; `ROLLBACK` undoes a `CREATE TABLE` and a `PRAGMA user_version` set inside `BEGIN IMMEDIATE`. The stdlib `sqlite3` (SQLite 3.46.1 in the project environment) runs the same script with `executescript`, for the positive control.
- [x] **(M4)** The engine lock on Linux and Windows (Q-A1). The lock is a lock file, `engine.lock`, not a `sqlcipher3` locking mode, so the store does not change. Linux, local run, 3 Dec 2026 (Python 3.13.5): `fcntl.flock(fd, LOCK_EX | LOCK_NB)` refuses a second open of the same file in the same process with `BlockingIOError` (errno 11), and the system frees the lock when the holding process is killed. Context7, CPython docs, 3 Dec 2026: `msvcrt.locking(fd, LK_NBLCK, n)` locks `n` bytes from the current position and raises `OSError` when they are locked. Windows is checked by the CI of the milestone 4 pull request (S6-M4-T8). Windows CI passed on that pull request (#268, head `f5a8c61`, 5 Dec 2026).

## 5. Milestones and tasks

### M1: Core shapes, the store contract and the socket block

When this milestone is done, the extended `ReviewStore` contract suite passes against `InMemoryReviewStore`, and the whole free suite runs with every socket blocked, on Linux and Windows CI. No real adapter exists yet.

**What changes in the store contract.** Every review now has a `ReviewRow`. Records of any kind can be saved only for a review that has a row. `list_reviews` lists the reviews that have a row. `purge_expired` reads the row's `last_change`, so the stage 1 stand-in (the latest `finished_at` of a review's records) is gone. The ten stage 1 contract tests keep their expected values; each gains the setup line that makes the row, and the three purge tests get a new comment, because their last change now comes from the row.

**What restarts the auto-delete clock** (Spec 9, N6, N19, Q-B1). A move into Running (send, resume, retry), "Keep it", the privacy confirmation, and a position check. Each sets `last_change` to the later of its old value and the time given, so a clock that jumped backwards never makes a review due sooner. Other status moves, and saving records, do not restart it.

**Shared names used by every task below.** `NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)`, as in the existing contract file. "Builders" are test-only functions in `src/clause_tracer/core/tests/shapes_for_tests.py`, never exported from `core`.

- [x] **S6-M1-T1: The suite-wide socket block**
  - **Build:** Run `.venv/bin/uv add --dev pytest-socket==0.8.1`. In `pyproject.toml`, set `addopts = ["--import-mode=importlib", "-m", "not timing", "--disable-socket"]`. Do not add `--allow-unix-socket` (Q-B11: the default suite blocks Unix sockets too). Create `tests/test_socket_block.py`, which imports `SocketBlockedError` with `from pytest_socket import SocketBlockedError` (pytest-socket 0.8.1 source, read 3 Dec 2026: `SocketBlockedError` is a `RuntimeError` in `src/pytest_socket/__init__.py`, and `--allow-unix-socket` is the flag that would allow Unix sockets).
  - **Files:** `pyproject.toml`, `uv.lock`, `tests/test_socket_block.py`, `docs/testing-strategy.md` (section 13: delete the row "No suite-wide socket block (`pytest-socket`)"), `docs/plans/README.md` (in "Decide before stage 6", change the last row's text to "No storage, deletion or leak tests yet").
  - **Tests first:** in `tests/test_socket_block.py`: `test_inet_socket_is_blocked` (`socket.socket(socket.AF_INET, socket.SOCK_STREAM)` raises `SocketBlockedError`); `test_name_lookup_is_blocked` (`socket.getaddrinfo("localhost", 80)` raises `SocketBlockedError`); `test_unix_socket_is_blocked` (when `hasattr(socket, "AF_UNIX")`, `socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)` raises `SocketBlockedError`; otherwise assert `sys.platform == "win32"`, so the test never skips quietly). Run them once without `--disable-socket` in `addopts` and see all three fail.
  - **Done when:** `.venv/bin/uv run pytest tests/test_socket_block.py` reports 3 passed, and `scripts/check.sh` exits 0. The Windows result is the first check in section 4, ticked when the CI of the milestone 1 pull request passes.
  - **Rules:** T7, T8, [testing strategy 2, 8, 12](../testing-strategy.md#2-principles), [ADR 0005](../adr/0005-engine-runner-shapes-and-ports.md) amendment of 12 Nov 2026, Q-B11.
  - **Depends on:** None.

- [x] **S6-M1-T2: A non-finite playbook limit is a problem (N15)**
  - **Build:** In `src/clause_tracer/core/enums.py`, append `LIMIT_NOT_FINITE = "limit_not_finite"` as the last member of `PlaybookProblemCode` (D5: add, never rename). In `src/clause_tracer/core/playbook_checks.py`, at the start of `_number_problems`, set `limits_are_finite = rule.preferred_limit.is_finite() and rule.acceptable_limit.is_finite()`; when it is false, return `[PlaybookProblem(position_id=position.id, code=PlaybookProblemCode.LIMIT_NOT_FINITE)]` and run no other number check for that position (a NaN cannot be compared).
  - **Files:** `src/clause_tracer/core/enums.py`, `src/clause_tracer/core/playbook_checks.py`, `src/clause_tracer/core/tests/test_playbook_checks.py`, `src/clause_tracer/core/tests/test_enums.py` (append `"LIMIT_NOT_FINITE"` to the `PlaybookProblemCode` tuple), `src/clause_tracer/core/README.md` (the `PlaybookProblemCode` row and the `check_playbook` row: "a NaN or infinite limit gives only `LIMIT_NOT_FINITE` for that position"), `docs/system-design.md` (section 3.4, the `PlaybookProblemCode` row: add `LIMIT_NOT_FINITE`).
  - **Tests first:** in `test_playbook_checks.py`, add the helper `_number_playbook(preferred: Decimal, acceptable: Decimal, unit: Unit) -> Playbook`, which returns `Playbook(id=PlaybookId("pb-1"), schema_version=1, name="Test", side="service provider", customer_id=None, starter=False, positions=(Position(id=PositionId("p1"), topic="Days until I'm paid", type=PositionType.NUMBER, rule=NumberRule(unit=unit, direction=Direction.LOWER_IS_BETTER, preferred_limit=preferred, acceptable_limit=acceptable), missing_level=Level.UNSURE, why_note=None),))`. Each test below expects `check_playbook(...) == (PlaybookProblem(position_id=PositionId("p1"), code=PlaybookProblemCode.LIMIT_NOT_FINITE),)`: `test_nan_limit_is_a_problem` (`Decimal("NaN")`, `Decimal("30")`, `Unit.DAYS`); `test_signalling_nan_limit_is_a_problem` (`Decimal("15")`, `Decimal("sNaN")`, `Unit.DAYS`); `test_infinite_limit_is_a_problem` (`Decimal("15")`, `Decimal("Infinity")`, `Unit.DAYS`); `test_negative_infinite_limit_is_a_problem` (`Decimal("-Infinity")`, `Decimal("30")`, `Unit.PERCENT`).
  - **Done when:** the four tests pass, the owner table `playbook_checks.toml` is unchanged and its test still passes, and `scripts/check.sh` exits 0.
  - **Rules:** D4, D5, S3, T1; N15 (the stage 1 plan stays unchanged).
  - **Depends on:** None.

- [x] **S6-M1-T3: The Spec 6.3 transition table (Q-B2)**
  - **Build:** Create `src/clause_tracer/core/status_moves.py` with `ALLOWED_MOVES: frozenset[tuple[ReviewStatus | None, ReviewStatus]]` holding exactly these 11 pairs, where `None` stands for "(new)": `(None, DRAFT)`, `(DRAFT, RUNNING)`, `(RUNNING, READY_TO_CHECK)`, `(RUNNING, INTERRUPTED)`, `(RUNNING, FAILED)`, `(INTERRUPTED, RUNNING)`, `(FAILED, RUNNING)`, `(READY_TO_CHECK, DONE)`, `(DONE, READY_TO_CHECK)`, `(READY_TO_CHECK, RUNNING)`, `(DONE, RUNNING)` (all `ReviewStatus` members). Add `def can_move(current: ReviewStatus | None, new: ReviewStatus) -> bool`, which returns `(current, new) in ALLOWED_MOVES`. Deleting is not a status and is not in the table. Export `ALLOWED_MOVES` and `can_move` from `clause_tracer.core`.
  - **Files:** `src/clause_tracer/core/status_moves.py`, `src/clause_tracer/core/__init__.py`, `src/clause_tracer/core/tests/test_status_moves.py`, `src/clause_tracer/core/README.md` ("Functions": `can_move`, and `ALLOWED_MOVES` with its 11 pairs), `docs/system-design.md` (section 15.6, add a bullet under "Builds": "**Statuses** (owner, 3 Dec 2026): stage 6 builds Draft, Running, Ready to check, Interrupted and Failed, with Resume and Retry (Retry is Resume on a Failed review). The whole Spec 6.3 table is one pure table in `core` (`ALLOWED_MOVES`). Re-run comes in stage 8, Done and Undo in stage 12."; section 15.8, add "Re-run (Spec 6.3) is built here (owner, 3 Dec 2026)."; section 15.12, add "Done and Undo (Spec 6.3) are built here (owner, 3 Dec 2026).").
  - **Tests first:** in `test_status_moves.py`: `test_allowed_moves_match_spec_6_3` (`ALLOWED_MOVES` equals the 11 pairs, written out in the test); `test_every_other_move_is_refused` (over every `current` in `(None, *ReviewStatus)` and every `new` in `ReviewStatus`, `can_move` is true for exactly the 11 pairs and false for the other 31); `test_same_status_is_not_a_move` (`can_move(status, status)` is false for each member); `test_only_a_new_review_becomes_a_draft` (`can_move(current, ReviewStatus.DRAFT)` is true only for `current=None`).
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/core/tests/test_status_moves.py` reports 4 passed, and `scripts/check.sh` exits 0.
  - **Rules:** T1, S3, [Spec 6.3](../spec.md#63-review-statuses), Q-B2.
  - **Depends on:** None.

- [x] **S6-M1-T4: The cost total (N18, Q-B6)**
  - **Build:** In `src/clause_tracer/core/checks.py`, add `@dataclass(frozen=True, slots=True, kw_only=True) class CostTotal` with exactly `known_usd: Decimal` and `unpriced_calls: int`. In `src/clause_tracer/core/cost.py`, add `def total_cost(records: tuple[AiRecord, ...]) -> CostTotal`. A record counts as priced when `record.reply is not None and record.reply.usage.cost_usd is not None`; `known_usd` is `Decimal("0")` plus the sum of the priced costs, with no rounding; `unpriced_calls` is the number of the other records (a failed call with no reply counts as unpriced, because its cost is not known). A missing price is never estimated. Export both from `clause_tracer.core`.
  - **Files:** `src/clause_tracer/core/checks.py`, `src/clause_tracer/core/cost.py`, `src/clause_tracer/core/__init__.py`, `src/clause_tracer/core/tests/test_cost.py`, `src/clause_tracer/core/tests/test_shapes.py` (add `CostTotal: ("known_usd", "unpriced_calls")` to `EXPECTED_FIELDS`), `src/clause_tracer/core/README.md` (shape and function rows), `docs/system-design.md` (section 3.4: after the "Shapes for the stage 1 functions" table, add the heading line "**Shapes added in stage 6** (the owner approves them with the stage 6 plan):" and a table with the columns Shape, Fields, Why, holding one row: `CostTotal` | `known_usd: Decimal`, `unpriced_calls: int` | A review's cost: the sum of known prices, and the number of AI calls with no price (N18); section 6.1, after the events list: "A review's cost is the sum of the cost of its stored AI records, never a separate counter (`total_cost`). The total keeps the number of calls with no price; when it is more than 0, the sum is shown as \"at least\" (owner, 3 Dec 2026)."; section 15.6, under "Builds": "**Cost:** the cost total of a review from its stored AI records. The ledger and the cap are stage 9.").
  - **Tests first:** in `test_cost.py`, add the helper `_record_with_cost(record_id: str, cost: Decimal | None) -> AiRecord`, which returns `dataclasses.replace(make_record(record_id, "review-1", NOW), reply=dataclasses.replace(make_reply(), usage=Usage(input_tokens=10, cached_input_tokens=0, output_tokens=5, cost_usd=cost)))`. Tests: `test_total_of_no_records_is_complete_zero` (`total_cost(())` is `CostTotal(known_usd=Decimal("0"), unpriced_calls=0)`); `test_total_sums_known_prices` (costs `Decimal("0.0012")` and `Decimal("0.0030")` give `known_usd == Decimal("0.0042")`, `unpriced_calls == 0`); `test_call_without_price_is_counted` (costs `Decimal("0.0012")` and `None` give `Decimal("0.0012")` and 1); `test_failed_call_is_counted_as_unpriced` (`dataclasses.replace(make_record("rec-1", "review-1", NOW), reply=None, error_code="model_timeout")` gives `Decimal("0")` and 1).
  - **Done when:** the four tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** T1, D1, S3, Q-B6, N18, [Spec 9](../spec.md#9-running-the-app) (cost recorded per review).
  - **Depends on:** None.

- [x] **S6-M1-T5: The stage 6 store shapes, enums and errors**
  - **Build:**
    - In `src/clause_tracer/core/enums.py`, add two `StrEnum` classes after `PrivacyMode`. `RawKind` (Spec 6.3 and system design 5.1, the raw data other than AI records): `SOURCE_FILE`, `PASTED_TEXT`, `PARTY_DETAILS`, `CONFIRMED_PLACEHOLDERS`, `PLAYBOOK_SNAPSHOT`, `DETECTOR_FINDINGS`. `CheckDecision` (Spec 4.4): `LOOKS_RIGHT` (the tick, "Looks right", or "Yes, it's a walk-away"), `ASK_ABOUT_IT`, `CHANGED` ("Change it" or "No, change the label…"), `DOES_NOT_MATTER`.
    - In `src/clause_tracer/core/errors.py`, add `class ReviewNotFoundError(LocalError)` with `code = "review_not_found"`, and `class StarterPlaybookError(LocalError)` with `code = "starter_playbook"`. Their exit codes are open question 1 (section 6), for milestone 4.
    - Create `src/clause_tracer/core/store_records.py` with these frozen, slotted, keyword-only dataclasses, fields in this order and no more:
      - `ReviewRow`: `review_id: ReviewId`, `schema_version: int`, `name: str`, `status: ReviewStatus`, `playbook_id: PlaybookId`, `privacy_mode: PrivacyMode`, `created_at: datetime`, `last_change: datetime`. `playbook_id` is a reference: a deleted playbook leaves it in place, and `send` refuses (Q-B5). The privacy mode is the review's own (ADR 0005, amendment of 3 Dec 2026).
      - `RawRecord`: `record_id: RecordId`, `schema_version: int`, `review_id: ReviewId`, `kind: RawKind`, `payload: bytes`, `saved_at: datetime`. Append-only (D1). The payload of `SOURCE_FILE` and `PASTED_TEXT` is the exact input bytes; the other kinds hold the JSON of a `core` shape, written by `cli`.
      - `DerivedRecord`: `record_id: RecordId`, `schema_version: int`, `review_id: ReviewId`, `step: str`, `step_version: int`, `cache_key: str`, `output: bytes`, `finished_at: datetime`. `derived_by` is `f"{step}@{step_version}"` (system design 5.1). The output is the JSON of a `core` shape, written by `cli`.
      - `PositionCheck`: `review_id: ReviewId`, `position_id: PositionId`, `schema_version: int`, `decision: CheckDecision | None`, `your_label: Level | None`, `note: Wording | None`, `changed_at: datetime`. `decision=None` means unchecked (Undo, Spec 4.4). Add `def __post_init__(self) -> None` that raises, in this order: `ValueError("a changed decision needs your_label")` when `decision is CheckDecision.CHANGED` and `your_label is None`; `ValueError("your_label is set only for a changed decision")` when `decision is not CheckDecision.CHANGED` and `your_label is not None`; `ValueError("a note is written by the user")` when `note is not None` and `note.written_by is not WrittenBy.USER`.
      - `AutoDeletePolicy`: `schema_version: int`, `days: int`, `previous_days: int | None`, `lowered_at: datetime | None`. One per store: the auto-delete value last applied, and the higher value held for 3 days after it was lowered (N7, rule ii).
    - Export the two enums, the two errors and the five shapes from `clause_tracer.core`.
  - **Files:** `src/clause_tracer/core/enums.py`, `src/clause_tracer/core/errors.py`, `src/clause_tracer/core/store_records.py`, `src/clause_tracer/core/__init__.py`, `src/clause_tracer/core/tests/test_shapes.py`, `src/clause_tracer/core/tests/test_enums.py`, `src/clause_tracer/core/tests/test_errors.py`, `src/clause_tracer/core/README.md` (every new name, in backticks, in "Ids and enums", "Errors" and "Shapes"), `docs/system-design.md` (section 3.4: add the two enums to the "Ids and enums" table; add the two errors to the "Errors" paragraph; add five rows to the "Shapes added in stage 6" table made in S6-M1-T4, fields as above, with these Why texts: `ReviewRow` "A review's own row: its status, playbook, privacy mode and real last change (Spec 6.3, 9)"; `RawRecord` "Raw data other than AI records, append-only (section 5.1, D1)"; `DerivedRecord` "A step's output, rebuildable from raw, found by cache key or by step (section 7, D2)"; `PositionCheck` "The user's decision, label and note for one position, kept apart from derived data (section 5.1, Spec 4.4)"; `AutoDeletePolicy` "The auto-delete value last applied, and the higher value held for 3 days after a lowering (Spec 9)". In "Left to later stages", replace the user-state row with two rows: `PositionCheck` | 6 | "Built with the store: the decision, your label and the note of one position"; and "The message's ticks and tone, the message itself, and suggestions" | 11 | "They belong to the message and `writing`". Change the `Customer` part of that table to its own row: `Customer` | 12 | "Built with the Customers screen; no stage 6 command makes a customer").
  - **Tests first:**
    - `test_shapes.py`, `EXPECTED_FIELDS`: add the five shapes with their field names in the order above.
    - `test_enums.py`, `EXPECTED_MEMBERS`: add `RawKind` and `CheckDecision` with their member names in the order above.
    - `test_errors.py`: add both errors to `LEAVES` and to `EXPECTED_CODES`; change `len(set(codes)) == 22` to `== 24`. `test_every_leaf_is_in_exactly_one_group` then checks that both sit in `LocalError` only.
    - New tests in `test_shapes.py`, each building a `PositionCheck` with `review_id=ReviewId("review-1")`, `position_id=PositionId("p1")`, `schema_version=1`, `changed_at=NOW` and the fields named: `test_changed_check_needs_your_label` (`decision=CheckDecision.CHANGED, your_label=None, note=None` raises `ValueError("a changed decision needs your_label")`); `test_your_label_only_for_a_changed_decision` (`decision=CheckDecision.LOOKS_RIGHT, your_label=Level.ACCEPTABLE, note=None` raises the second message); `test_note_is_written_by_the_user` (`decision=None, your_label=None, note=Wording(text="Ask about it.", written_by=WrittenBy.AI)` raises the third message); `test_unchecked_position_keeps_a_note` (`decision=None, your_label=None, note=Wording(text="Ask about it.", written_by=WrittenBy.USER)` builds).
  - **Done when:** `scripts/check.sh` exits 0. The architecture tests pass: every new class is frozen, slotted and keyword-only, every enum value is its name in lower case, and every new public name is in the `core` README.
  - **Rules:** D1, D2, D5, D6, I7, S3, T1; [system design 5.1](../system-design.md#51-three-kinds-of-data); ADR 0016; Q-B5, N7, N19; Q-F2 (the owner approves these shapes with the plan).
  - **Depends on:** S6-M1-T4 (the system design table).

- [x] **S6-M1-T6: Empty owner table for the auto-delete policy**
  - **Build:** Create `src/clause_tracer/core/tests/tables/auto_delete_policy.toml` holding exactly two lines: the `HEADER` line of `owner_tables.py` (`# Expected answers. Only the owner edits this file. Constitution T11.`), then `# Format: docs/plans/stage-06-store-secrets-runner.md, task S6-M1-T7.` This commit holds the file and the plan tick, and no code, so the owner-table guard passes.
  - **Files:** `src/clause_tracer/core/tests/tables/auto_delete_policy.toml`.
  - **Tests first:** None. The file has no rows yet.
  - **Done when:** `scripts/check.sh` exits 0, and the commit touches no `.py` file.
  - **Rules:** T11, [testing strategy 10](../testing-strategy.md#10-keeping-agent-written-tests-honest).
  - **Depends on:** None.

- [x] **S6-M1-T7: Auto-delete policy table (Owner)**
  - **Build:** Owner only. The rows of `auto_delete_policy.toml`. Columns: `id` (str); the stored policy before the change, all three optional and absent when nothing is stored yet: `before_days` (int), `before_previous_days` (int), `before_lowered_at` (offset datetime, written like `2026-11-01T09:00:00Z`); `setting` (int, the auto-delete value in Settings: 7, 30 or 90); `now` (offset datetime); and the expected answers: `after_days` (int), `after_previous_days` (int, absent for none), `after_lowered_at` (offset datetime, absent for none), `in_force` (int, the value auto-delete uses at `now`), `later` (offset datetime), `in_force_later` (int, the value it uses at `later`). Cases to cover, proposed, owner to check: nothing stored yet; the same value again; a raised value; a lowered value, with `later` exactly 3 days after `now` and one second before that; a value lowered twice within 3 days (90 to 30, then 30 to 7 a day later: the 90 is held for 3 days from the second change); a value raised during the 3 days, above and below the held value; a value lowered again after the 3 days ended; a clock behind `lowered_at`. The rules the code follows are in S6-M1-T8. The AI agent does not write or change it (T11).
  - **Files:** `src/clause_tracer/core/tests/tables/auto_delete_policy.toml`.
  - **Tests first:** None. The owner's values are the expected answers.
  - **Done when:** The owner has written the rows and said so. `scripts/check.sh` exits 0.
  - **Rules:** T11, [Spec 9](../spec.md#9-running-the-app) (auto-delete), N7.
  - **Depends on:** S6-M1-T6.

- [x] **S6-M1-T8: Auto-delete policy rules (N7, rule ii)**
  - **Build:** In `src/clause_tracer/core/auto_delete.py`, add two pure functions. Each raises `ValueError("datetime must be timezone-aware")` for a naive `now` and, for `apply_auto_delete_setting`, `ValueError("days must be 1 or more")` when `setting_days < 1` (the existing `_check_datetime` and `_check_days`).
    - `def apply_auto_delete_setting(policy: AutoDeletePolicy | None, setting_days: int, now: datetime) -> AutoDeletePolicy`. Let `held` be `policy.previous_days` when `policy` is not `None`, `policy.previous_days` is not `None`, `policy.lowered_at` is not `None` and `now < policy.lowered_at + LOWERING_GRACE`; otherwise `held` is `None`. Then, in this order:
      1. `policy is None`: return `AutoDeletePolicy(schema_version=1, days=setting_days, previous_days=None, lowered_at=None)`.
      2. `setting_days == policy.days`: return `policy` unchanged.
      3. `setting_days > policy.days` (raised): when `held` is not `None` and `held > setting_days`, return `AutoDeletePolicy(schema_version=1, days=setting_days, previous_days=held, lowered_at=policy.lowered_at)`; otherwise return `AutoDeletePolicy(schema_version=1, days=setting_days, previous_days=None, lowered_at=None)`.
      4. `setting_days < policy.days` (lowered): return `AutoDeletePolicy(schema_version=1, days=setting_days, previous_days=max(policy.days, held or 0), lowered_at=now)`.
    - `def days_in_force(policy: AutoDeletePolicy, now: datetime) -> int`: `policy.previous_days` when `policy.previous_days` is not `None`, `policy.lowered_at` is not `None` and `now < policy.lowered_at + LOWERING_GRACE`; otherwise `policy.days`. A clock behind `lowered_at` therefore keeps the higher value.
    - Export both from `clause_tracer.core`. The stage 1 functions `due_at`, `is_due`, `in_warning_window` and `protected_until_after_lowering` stay as they are (D5).
  - **Files:** `src/clause_tracer/core/auto_delete.py`, `src/clause_tracer/core/__init__.py`, `src/clause_tracer/core/tests/test_auto_delete_policy.py`, `src/clause_tracer/core/README.md` ("Functions"), `docs/spec.md` (section 9, "Auto-delete": after "deletes nothing sooner than 3 days later.", add "For those 3 days the old value still applies, so only reviews it had already made due are deleted; then the new value applies to every review (owner, 3 Dec 2026)."), `docs/system-design.md` (section 15.6, under "Builds", a bullet "**Auto-delete rules** (owner, 3 Dec 2026): the store keeps the last auto-delete value applied (`AutoDeletePolicy`); a lowered value waits 3 days (`apply_auto_delete_setting`, `days_in_force`). The warning, its confirm window and the count of affected reviews are stage 12.").
  - **Tests first:** in `test_auto_delete_policy.py`, load the table with `load_table(TABLES_DIR / "auto_delete_policy.toml", case_keys=frozenset({"id", "before_days", "before_previous_days", "before_lowered_at", "setting", "now", "after_days", "after_previous_days", "after_lowered_at", "in_force", "later", "in_force_later"}), required=frozenset({"id", "setting", "now", "after_days", "in_force", "later", "in_force_later"}))`. The stored policy is `None` when `before_days` is absent, else `AutoDeletePolicy(schema_version=1, days=before_days, previous_days=before_previous_days or None, lowered_at=before_lowered_at or None)`. Tests: `test_auto_delete_policy_table`, one case per row (`after = apply_auto_delete_setting(before, setting, now)`; compare `after.days`, `after.previous_days`, `after.lowered_at` with the row, absent meaning `None`; `days_in_force(after, now) == in_force`; `days_in_force(after, later) == in_force_later`); `test_auto_delete_policy_table_has_rows`; the property `test_lowering_holds_the_old_value_for_three_days` (**promise test**, "auto-delete runs on schedule", Spec 9: `old` and `new` from `sampled_from([7, 30, 90])` with `new < old` (use `assume`), `now` from `datetimes(min_value=datetime(2000, 1, 1), max_value=datetime(2100, 1, 1), timezones=just(UTC))` (naive bounds: Context7, 3 Dec 2026, Hypothesis takes aware bounds only from 6.158.0), `offset` from `timedeltas(min_value=timedelta(0), max_value=timedelta(days=4))`; with `after = apply_auto_delete_setting(AutoDeletePolicy(schema_version=1, days=old, previous_days=None, lowered_at=None), new, now)`, `days_in_force(after, now + offset)` is `old` when `offset < LOWERING_GRACE` and `new` otherwise); `test_setting_below_one_raises` (`apply_auto_delete_setting(None, 0, NOW)`); `test_naive_now_raises` (both functions, with `NOW.replace(tzinfo=None)`).
  - **Done when:** every row passes, `scripts/check.sh` exits 0, and the owner table is unchanged in the commit.
  - **Rules:** T1, T2, T11, T13, [Spec 9](../spec.md#9-running-the-app), N7.
  - **Depends on:** S6-M1-T5, S6-M1-T7.

- [x] **S6-M1-T9: Every review has a row**
  - **Build:** Change `ReviewStore` in `src/clause_tracer/core/ports.py` and `InMemoryReviewStore` in `src/clause_tracer/core/fakes.py`. Each new port method has a docstring with `Input`, `Output`, `Raises` and `Side effects`, as the existing ones do. `purge_expired` does not change in this task (S6-M1-T11 changes it).
    - New `def create_review(self, row: ReviewRow) -> None`. Raises `ValueError("a new review starts as a draft")` when `can_move(None, row.status)` is false; `DuplicateRecordError({"review_id": row.review_id})` when a row with that id exists. Stores the row.
    - New `def load_review(self, review_id: ReviewId) -> ReviewRow | None`. The stored row, or `None`.
    - `save_record`: raises `ReviewNotFoundError({"review_id": record.review_id})` when the review has no row, checked before the duplicate check.
    - `list_reviews`: returns the ids of every stored row, sorted.
    - `delete_review`: also removes the row. Still idempotent (I8).
    - In `InMemoryReviewStore`, keep rows in `self._rows: dict[ReviewId, ReviewRow]`.
  - **Files:** `src/clause_tracer/core/ports.py`, `src/clause_tracer/core/fakes.py`, `src/clause_tracer/core/tests/shapes_for_tests.py`, `src/clause_tracer/core/tests/test_ports.py` (add `create_review` and `load_review` to `PORT_METHODS[ReviewStore]`, and the two methods to `_StubReviewStore`, each raising `NotImplementedError`), `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md` (the `ReviewStore` port row and the `InMemoryReviewStore` fake row), `docs/system-design.md` (section 3.4, the `ReviewStore` row: the two methods, the `save_record` rule and the new `list_reviews` rule), `docs/testing-strategy.md` (section 4, the `adapters` row: `FakeReviewStore` becomes `InMemoryReviewStore`, Q-D4).
  - **Tests first:**
    - Builder `make_review_row(review_id: str, last_change: datetime) -> ReviewRow` in `shapes_for_tests.py`: `ReviewRow(review_id=ReviewId(review_id), schema_version=1, name="Sample review", status=ReviewStatus.DRAFT, playbook_id=PlaybookId("playbook-1"), privacy_mode=PrivacyMode.ON, created_at=last_change, last_change=last_change)`.
    - In the contract file, the helper `_add_review(store: ReviewStore, review_id: str, last_change: datetime = NOW) -> None`, which calls `store.create_review(make_review_row(review_id, last_change))`.
    - The ten stage 1 tests keep their names, calls and expected values, with these setup changes only: `test_saved_record_loads_back_equal`, `test_records_load_in_save_order`, `test_delete_review_twice_succeeds` and `test_delete_removes_the_records` call `_add_review(review_store, "review-1")` first; `test_duplicate_record_id_raises` adds `review-1` and `review-2`; `test_list_reviews_is_sorted` adds `review-2`, `review-10` and `review-1`; `test_purge_removes_only_due_reviews` adds `review-late` with `NOW - timedelta(days=31)` and `review-early` with `NOW - timedelta(days=29)`; `test_purge_with_nothing_due_returns_empty` adds `review-1` with `NOW - timedelta(days=29)`; `test_purge_with_clock_behind_removes_nothing` adds `review-1` with `NOW`; `test_unknown_review_has_no_records` is unchanged.
    - New contract tests: `test_save_record_for_unknown_review_raises` (no row; `ReviewNotFoundError`, `context["review_id"] == "review-1"`); `test_created_review_loads_back_equal`; `test_load_unknown_review_is_none`; `test_create_twice_raises` (`DuplicateRecordError`, `context["review_id"] == "review-1"`); `test_new_review_must_be_a_draft` (a row with `status=ReviewStatus.RUNNING` raises `ValueError("a new review starts as a draft")`); `test_list_reviews_includes_a_review_with_no_records`; `test_delete_removes_the_row` (`load_review` is `None`).
  - **Done when:** `.venv/bin/uv run pytest tests/contracts/test_review_store_contract.py` passes every test, and `scripts/check.sh` exits 0.
  - **Rules:** D1, D5, I8, T3, S3; Q-D4.
  - **Depends on:** S6-M1-T3, S6-M1-T5.

- [x] **S6-M1-T10: Status moves and the clock**
  - **Build:** Add to `ReviewStore` and `InMemoryReviewStore`. Both raise `ValueError("datetime must be timezone-aware")` for a naive `at`, and `ReviewNotFoundError({"review_id": review_id})` when no row exists. In the fake, update a row with `dataclasses.replace`.
    - `def set_status(self, review_id: ReviewId, status: ReviewStatus, at: datetime) -> None`. When `status` equals the stored status, nothing changes (I8). Otherwise raises `ValueError(f"cannot move a review from {current} to {status}")` (the two `StrEnum` values, such as `draft` and `ready_to_check`) when `can_move(current, status)` is false. Otherwise stores the new status, and when `status is ReviewStatus.RUNNING` sets `last_change` to `max(last_change, at)`.
    - `def mark_changed(self, review_id: ReviewId, at: datetime) -> None`. Sets `last_change` to `max(last_change, at)`. Used for "Keep it" and the privacy confirmation.
  - **Files:** `src/clause_tracer/core/ports.py`, `src/clause_tracer/core/fakes.py`, `src/clause_tracer/core/tests/test_ports.py` (the two names and stubs), `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md`, `docs/system-design.md` (section 3.4, the `ReviewStore` row), `docs/spec.md` (section 9, "Auto-delete": after ""Keep it" restarts the clock.", add "Sending a review, Resume and Retry also restart it (owner, 3 Dec 2026).").
  - **Tests first:** contract tests: `test_status_moves_follow_the_table` (draft, then running, then ready_to_check; `load_review` shows each); `test_illegal_move_raises_and_changes_nothing` (draft to ready_to_check raises `ValueError("cannot move a review from draft to ready_to_check")`; the loaded row equals the row before); `test_same_status_changes_nothing` (`set_status` to `DRAFT` at `NOW + timedelta(days=5)` leaves the loaded row equal to the row before); `test_set_status_of_unknown_review_raises`; `test_move_into_running_restarts_the_clock` (created at `NOW`; running at `NOW + timedelta(days=5)`; `last_change == NOW + timedelta(days=5)`); `test_other_moves_keep_the_clock` (running at `NOW + timedelta(days=1)`, ready_to_check at `NOW + timedelta(days=2)`: `last_change == NOW + timedelta(days=1)`; a second review: running at `NOW + timedelta(days=1)`, interrupted at `NOW + timedelta(days=2)`: the same); `test_mark_changed_restarts_the_clock` (`NOW + timedelta(days=3)`); `test_clock_behind_never_moves_the_last_change_back` (`mark_changed` at `NOW - timedelta(days=10)`, and running at `NOW - timedelta(days=10)`: `last_change == NOW` after each); `test_mark_changed_of_unknown_review_raises`; `test_naive_time_raises` (`set_status` and `mark_changed` with `NOW.replace(tzinfo=None)`).
  - **Done when:** the contract suite passes, and `scripts/check.sh` exits 0.
  - **Rules:** I8, T2, T3, S3; [Spec 6.3](../spec.md#63-review-statuses), [Spec 9](../spec.md#9-running-the-app); N6, N19, Q-B1, Q-B2.
  - **Depends on:** S6-M1-T9.

- [x] **S6-M1-T11: Auto-delete reads the row**
  - **Build:** Change `purge_expired(now, auto_delete_days)` in `ReviewStore` and `InMemoryReviewStore`. It keeps its signature (D5). `auto_delete_days` is the value in force (`days_in_force`). It deletes every review whose row's status is not `RUNNING` and for which `is_due(row.last_change, auto_delete_days, now)` is true, and returns their ids, sorted (N6: a due Running review waits until it stops). Remove the stand-in (the latest `finished_at` of a review's records) from the code and from every docstring.
  - **Files:** `src/clause_tracer/core/ports.py`, `src/clause_tracer/core/fakes.py`, `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md`, `docs/system-design.md` (section 3.4, the `ReviewStore` row: remove "Until stage 6 adds user state, a review's last change is the latest `finished_at` of its records" and state the new rule; section 3.4, "Decided for stage 1", the line on `ReviewStore` stays), `docs/spec.md` (section 9, "Auto-delete": after the sentence added in S6-M1-T10, add "A running review is never deleted; when it falls due, it waits until it stops (owner, 3 Dec 2026).").
  - **Tests first:** in the three stage 1 purge tests, replace the stand-in comment with "A review's last change is its row's last_change (stage 6)."; their expected values do not change. New contract tests: `test_purge_skips_a_running_review` (created at `NOW - timedelta(days=40)`, running at `NOW - timedelta(days=40)`: `purge_expired(NOW, 30) == ()`, and the review is still listed); `test_purge_reads_the_row_not_the_records` (created at `NOW - timedelta(days=40)`, a record finished at `NOW - timedelta(days=40)`, `mark_changed` at `NOW - timedelta(days=1)`: `purge_expired(NOW, 30) == ()`); `test_purge_removes_a_due_review_with_no_records` (created at `NOW - timedelta(days=31)`, no record: `purge_expired(NOW, 30)` returns its id).
  - **Done when:** the contract suite passes, and `scripts/check.sh` exits 0.
  - **Rules:** D5, T2, T3, T13, S3; [Spec 9](../spec.md#9-running-the-app); N6, N7.
  - **Depends on:** S6-M1-T10.

- [x] **S6-M1-T12: Raw and derived records in the store**
  - **Build:** Add to `ReviewStore` and `InMemoryReviewStore`. Record ids are one space across `AiRecord`, `RawRecord` and `DerivedRecord`: an id saved as one kind cannot be saved as another (system design 5.2: the id is part of each blob's associated data in milestone 3).
    - `def save_raw(self, record: RawRecord) -> None`. Raises `ReviewNotFoundError({"review_id": record.review_id})` when the review has no row, then `DuplicateRecordError({"record_id": record.record_id})` when the id is taken. Append-only (D1).
    - `def load_raw(self, review_id: ReviewId, kind: RawKind) -> tuple[RawRecord, ...]`. The review's raw records of that kind, in the order saved, or `()`.
    - `def save_derived(self, record: DerivedRecord) -> None`. Raises `ReviewNotFoundError` as above, then `DuplicateRecordError({"record_id": record.record_id})` when the id is taken, then `DuplicateRecordError({"review_id": record.review_id, "cache_key": record.cache_key})` when the review already holds a derived record with that cache key.
    - `def load_derived(self, review_id: ReviewId, cache_key: str) -> DerivedRecord | None`.
    - `def load_latest_derived(self, review_id: ReviewId, step: str) -> DerivedRecord | None`. The last saved derived record of that step, or `None` (N5: Resume keeps a finished step whatever the current model).
    - `save_record` now raises `DuplicateRecordError` when the id is taken by a record of any kind. `delete_review` also removes the review's raw and derived records, and frees the ids of all its records of every kind, as the stage 1 fake already does for AI records; milestone 3 follows the same rule.
  - **Files:** `src/clause_tracer/core/ports.py`, `src/clause_tracer/core/fakes.py`, `src/clause_tracer/core/tests/shapes_for_tests.py`, `src/clause_tracer/core/tests/test_ports.py` (the five names and stubs), `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md`, `docs/system-design.md` (section 3.4, the `ReviewStore` row; section 5.1, after the table: "Record ids are one space across AI, raw and derived records (stage 6).").
  - **Tests first:** Builders in `shapes_for_tests.py`: `make_raw_record(record_id: str, review_id: str, kind: RawKind = RawKind.SOURCE_FILE) -> RawRecord` (`schema_version=1`, `payload=b"Payment is due in 30 days."`, `saved_at=datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)`); `make_derived_record(record_id: str, review_id: str, *, step: str = "split", cache_key: str = "key-1") -> DerivedRecord` (`schema_version=1`, `step_version=1`, `output=b'{"clauses":[]}'`, `finished_at` as above). Contract tests: `test_raw_record_loads_back_equal`; `test_raw_records_load_by_kind_in_save_order` (two `SOURCE_FILE` and one `CONFIRMED_PLACEHOLDERS`: loading `SOURCE_FILE` gives the two in save order); `test_raw_for_unknown_review_raises`; `test_record_ids_are_one_space` (an `AiRecord` `rec-1` is saved; `save_raw` and `save_derived` with `rec-1` each raise `DuplicateRecordError` with `context["record_id"] == "rec-1"`); `test_derived_record_loads_by_cache_key`; `test_missing_derived_record_is_none`; `test_same_cache_key_twice_raises` (`context["review_id"] == "review-1"` and `context["cache_key"] == "key-1"`); `test_same_cache_key_in_two_reviews_is_allowed`; `test_latest_derived_is_the_last_saved` (step `split` with `key-1`, then `key-2`: the `key-2` record); `test_missing_latest_derived_is_none`; `test_derived_for_unknown_review_raises`; `test_delete_removes_raw_and_derived`; `test_deleted_review_frees_its_record_ids` (after `delete_review`, a new review saves an AI, a raw and a derived record with the deleted ids, and no error is raised).
  - **Done when:** the contract suite passes, and `scripts/check.sh` exits 0.
  - **Rules:** D1, D2, D5, I8, T3, S3; [system design 5.1, 7](../system-design.md#51-three-kinds-of-data); N5, Q-A3 (the confirmation is a raw record).
  - **Depends on:** S6-M1-T9.

- [x] **S6-M1-T13: Position checks in the store**
  - **Build:** Add to `ReviewStore` and `InMemoryReviewStore`:
    - `def save_position_check(self, check: PositionCheck) -> None`. Raises `ReviewNotFoundError({"review_id": check.review_id})` when the review has no row. Replaces the stored check of the same `(review_id, position_id)`; user state is not append-only (system design 5.1). Sets the row's `last_change` to `max(last_change, check.changed_at)` (Spec 9: a check is a change; the same rule as `mark_changed`).
    - `def load_position_checks(self, review_id: ReviewId) -> tuple[PositionCheck, ...]`. Sorted by `position_id`, or `()`.
    - `delete_review` also removes the review's checks.
  - **Files:** `src/clause_tracer/core/ports.py`, `src/clause_tracer/core/fakes.py`, `src/clause_tracer/core/tests/shapes_for_tests.py`, `src/clause_tracer/core/tests/test_ports.py` (the two names and stubs), `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md`, `docs/system-design.md` (section 3.4, the `ReviewStore` row).
  - **Tests first:** Builder `make_position_check(review_id: str, position_id: str, changed_at: datetime) -> PositionCheck` (`schema_version=1`, `decision=CheckDecision.LOOKS_RIGHT`, `your_label=None`, `note=None`). Contract tests: `test_position_check_loads_back_equal`; `test_saving_a_check_again_replaces_it` (then `decision=CheckDecision.CHANGED, your_label=Level.WALK_AWAY`); `test_checks_load_sorted_by_position_id` (`p2`, `p10`, `p1` give `p1`, `p10`, `p2`); `test_check_note_keeps_written_by` (**promise test**, "every stored text keeps a written-by value", store part: a note `Wording(text="Ask about the 60 days.", written_by=WrittenBy.USER)` loads back with `written_by == WrittenBy.USER`); `test_check_restarts_the_clock` (`changed_at=NOW + timedelta(days=2)`: `last_change` follows); `test_check_for_unknown_review_raises`; `test_delete_removes_the_checks`.
  - **Done when:** the contract suite passes, and `scripts/check.sh` exits 0.
  - **Rules:** D5, I8, T3, T13, S3; ADR 0016; [Spec 4.4](../spec.md#44-checking), [Spec 9](../spec.md#9-running-the-app).
  - **Depends on:** S6-M1-T10.

- [x] **S6-M1-T14: Playbooks in the store, with the starter guard (Q-B5)**
  - **Build:** Add to `ReviewStore` and `InMemoryReviewStore`:
    - `def save_playbook(self, playbook: Playbook) -> None`. Stores it, replacing a stored playbook with the same id. Raises `StarterPlaybookError({"playbook_id": playbook.id})` when the stored playbook with that id has `starter=True` and differs from the new one; saving an equal playbook again does nothing (I8).
    - `def load_playbook(self, playbook_id: PlaybookId) -> Playbook | None`.
    - `def list_playbooks(self) -> tuple[Playbook, ...]`. Sorted by id.
    - `def delete_playbook(self, playbook_id: PlaybookId) -> None`. Raises `StarterPlaybookError({"playbook_id": playbook_id})` when the stored playbook is a starter. A missing id does nothing (I8). Review rows that name the playbook keep its id (Spec 6.3: such a Draft cannot be sent until a playbook is picked).
  - **Files:** `src/clause_tracer/core/ports.py`, `src/clause_tracer/core/fakes.py`, `src/clause_tracer/core/tests/shapes_for_tests.py`, `src/clause_tracer/core/tests/test_ports.py` (the four names and stubs), `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md`, `docs/system-design.md` (section 3.4, the `ReviewStore` row; section 15.6, under "Builds": "**Starters and deleted playbooks** (owner, 3 Dec 2026): the store refuses any change to a starter playbook. A Draft whose playbook was deleted cannot be sent; `send` asks for a playbook."). Spec 4.1 already says "Starters are read-only and must be copied to edit", and Spec 6.3 already holds "Pick a playbook", so the spec does not change.
  - **Tests first:** Builder `make_playbook(playbook_id: str, *, starter: bool = False, name: str = "Freelancer") -> Playbook` (`schema_version=1`, `side="service provider"`, `customer_id=None`, one position `Position(id=PositionId("p1"), topic="My liability is capped", type=PositionType.WORDS, rule=WordsRule(preferred="At most the fees paid", acceptable="Up to 2x fees", walk_away="Above 2x fees"), missing_level=Level.WALK_AWAY, why_note=None)`). Contract tests: `test_saved_playbook_loads_back_equal`; `test_missing_playbook_is_none`; `test_saving_again_replaces_a_user_playbook` (`name="Freelancer 2"`); `test_list_playbooks_is_sorted` (`pb-2`, `pb-10`, `pb-1` give `pb-1`, `pb-10`, `pb-2`); `test_changing_a_starter_raises` (`StarterPlaybookError`, `context["playbook_id"] == "pb-1"`; the loaded playbook is still the first); `test_equal_starter_save_does_nothing`; `test_deleting_a_starter_raises`; `test_delete_playbook_twice_succeeds`; `test_review_keeps_the_id_of_a_deleted_playbook` (row with `playbook-1`; save and delete `playbook-1`: `load_review(...).playbook_id == PlaybookId("playbook-1")` and `load_playbook(PlaybookId("playbook-1")) is None`); `test_playbook_survives_deleting_a_review` (`delete_review` leaves every playbook).
  - **Done when:** the contract suite passes, and `scripts/check.sh` exits 0.
  - **Rules:** D5, I8, T3, S3; [Spec 4.1](../spec.md#41-playbooks), [Spec 6.3](../spec.md#63-review-statuses), [Spec 8.3](../spec.md#83-stored-data) (playbooks are stored encrypted, milestone 3); Q-B5.
  - **Depends on:** S6-M1-T9.

- [x] **S6-M1-T15: The auto-delete policy in the store**
  - **Build:** Add to `ReviewStore` and `InMemoryReviewStore`: `def load_auto_delete_policy(self) -> AutoDeletePolicy | None` (the stored policy, or `None` when none was saved) and `def save_auto_delete_policy(self, policy: AutoDeletePolicy) -> None` (replaces the stored one). The policy belongs to the whole store, so `delete_review` leaves it.
  - **Files:** `src/clause_tracer/core/ports.py`, `src/clause_tracer/core/fakes.py`, `src/clause_tracer/core/tests/test_ports.py` (the two names and stubs), `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md`, `docs/system-design.md` (section 3.4, the `ReviewStore` row).
  - **Tests first:** contract tests: `test_missing_policy_is_none`; `test_saved_policy_loads_back_equal` (`AutoDeletePolicy(schema_version=1, days=7, previous_days=30, lowered_at=NOW)`); `test_saving_a_policy_again_replaces_it`; `test_policy_survives_deleting_a_review`.
  - **Done when:** the contract suite passes, and `scripts/check.sh` exits 0.
  - **Rules:** D5, T3, S3, N7.
  - **Depends on:** S6-M1-T5, S6-M1-T9.

- [x] **S6-M1-T16: The written-by schema test (ADR 0016 action item 3)**
  - **Build:** Create `src/clause_tracer/core/tests/test_written_by.py` with the helper `def plain_text_fields(shapes: Iterable[type]) -> frozenset[str]`. For each dataclass, it reads `typing.get_type_hints(shape)` and returns `"Shape.field"` for every field whose type holds `str`: the type is `str`, or any argument from `typing.get_args` holds `str`, checked again inside each argument. A `NewType` id (`ReviewId` and the others) and a `Wording` field do not hold `str` by this rule. Add `PLAIN_TEXT_FIELDS: frozenset[str]`, exactly these 64 names, each with the reason it is not wording:
    - Ids, codes, hashes and names of steps, prompts and schemas: `AiRecord.step`, `AiRecord.request_sha256`, `AiRecord.error_code`, `AiRequest.step`, `AiRequest.prompt_id`, `AiRequest.schema_id`, `AiReply.generation_id`, `CallFailed.code`, `InputWarning.code`, `PlaceholderEntity.id`, `Segment.entity_id`, `SourceFile.sha256`, `DerivedRecord.step`, `DerivedRecord.cache_key`, `NotCoveredClause.clause_type`, `Clause.numbering_source`, `SideText.ref`.
    - Models, providers and settings: `AiRequest.model`, `AiReply.model_used`, `AiReply.provider_used`, `Settings.default_model`, `Settings.step_models`, `Settings.data_dir`, `Settings.log_level`.
    - The AI's raw reply and the prompt, kept exactly (D8): `AiReply.text`, `PromptMessage.role`, `PromptMessage.text`, `AiRequest.json_schema`.
    - Contract text, or text read from the contract file: `Document.text`, `PlaceholderText.text`, `QuoteFold.text`, `MatchKey.text`, `Clause.number`, `Clause.heading`, `DefinedTerm.term`, `OutsideDocument.name`, `SideText.text`, `SideText.author`, `TrackedChange.earlier`, `TrackedChange.new`, `TrackedChange.author`, `CheckedValue.raw_value`, `CheckedValue.unit_as_written`, `CheckedValue.start_point_as_written`, `ValueVerdict.readable_value`, `NothingFound.searches`, `SourceFile.name`.
    - Inputs of the output scans, never stored: `ScanContext.known_placeholders`, `ScanContext.defined_roles`, `ScanContext.clause_numbers`, `ScanContext.quote`, `ScanContext.source_text`.
    - Playbook text, which carries no written-by value (ADR 0005, amendment of 13 Nov 2026): `Playbook.name`, `Playbook.side`, `Position.topic`, `Position.why_note`, `WordsRule.preferred`, `WordsRule.acceptable`, `WordsRule.walk_away`, `YesNoRule.question`.
    - Names the user typed, or a file name: `Party.name`, `Party.address`, `ReviewRow.name`.
    - The wording itself: `Wording.text`.
  - **Files:** `src/clause_tracer/core/tests/test_written_by.py`, `src/clause_tracer/core/README.md` (one line under "Shapes": "`test_written_by.py` fails when a new text field is not a `Wording` and is not on its allow-list (ADR 0016)").
  - **Tests first:** `test_every_text_field_is_wording_or_listed` (**promise test**, "every stored text keeps a written-by value", schema part: `plain_text_fields` over every dataclass exported from `clause_tracer.core` equals `PLAIN_TEXT_FIELDS`, so a new text field and a removed one both fail); `test_helper_flags_a_plain_note` (positive control: a test-only `@dataclass(frozen=True, slots=True, kw_only=True) class _NoteShape` with `note: str | None` gives `frozenset({"_NoteShape.note"})`); `test_helper_passes_a_wording_note` (`_WordingShape` with `note: Wording | None` gives `frozenset()`); `test_helper_reads_inside_tuples` (`_TupleShape` with `notes: tuple[str, ...]` gives `frozenset({"_TupleShape.notes"})`).
  - **Done when:** the four tests pass, and `scripts/check.sh` exits 0. If `test_every_text_field_is_wording_or_listed` shows a name not in the list above, stop and ask the owner; do not add it.
  - **Known gap, closed in milestone 4:** `RawRecord.payload` and `DerivedRecord.output` are bytes, so this test cannot see text inside them. Milestone 4 adds a runner task in which each step declares the `core` shape of its output, and the runner writes only that shape.
  - **Rules:** T13, S3; ADR 0016 action item 3; [testing strategy 1](../testing-strategy.md#1-what-the-tests-must-prove).
  - **Depends on:** S6-M1-T4, S6-M1-T5.

- [x] **S6-M1-T17: The contract suite checks what is deleted and what is loaded (M1 code review)**
  - **Build:** Tests only. No code in `src` changes. Append the code below, as it is, to the end of `tests/contracts/test_review_store_contract.py`, with two blank lines before it. No import changes.
  - **Files:** `tests/contracts/test_review_store_contract.py`.
  - **Tests first:** the five tests below. **They pass at once against `InMemoryReviewStore`, and that is expected:** the fake is already right, and these tests are for the real store of milestone 3. Do not change the fake or a test to make one fail. On 4 Dec 2026 the planner checked in a scratch copy that each of these broken stores fails at least one of them: a purge that removes only the row; a delete that also removes other reviews' data; a load of AI records that returns every review's records; a latest-derived load that ignores the step; a position check that moves `last_change` back.

    ```python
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
    ```

  - **Done when:** `.venv/bin/uv run pytest tests/contracts/test_review_store_contract.py` reports 69 passed, and `scripts/check.sh` exits 0.
  - **Rules:** D1, I8, T3, T13; [Spec 8.3](../spec.md#83-stored-data), [Spec 9](../spec.md#9-running-the-app); N5, N6.
  - **Depends on:** S6-M1-T12, S6-M1-T13, S6-M1-T14.

- [x] **S6-M1-T18: The store refuses a time with no time zone (M1 code review)**
  - **Build:** In `src/clause_tracer/core/fakes.py`, in `InMemoryReviewStore`:
    - `create_review`: add these two lines as the first statements, before the draft check. The order of the checks is then: `created_at`, `last_change`, draft, duplicate.

    ```python
    self._check_aware(row.created_at)
    self._check_aware(row.last_change)
    ```

    - `save_position_check`: add this line as the first statement, before `_require_review`.

    ```python
    self._check_aware(check.changed_at)
    ```

    - The check sits in the store and not in `ReviewRow` or `PositionCheck`, because `set_status` and `mark_changed` already check there.
    - In `src/clause_tracer/core/ports.py`, replace the whole `Raises:` entry of the docstring of `create_review` with:

    ```text
    Raises: ValueError("datetime must be timezone-aware") for a naive
        created_at or last_change, checked first, and nothing is stored;
        ValueError("a new review starts as a draft") when the row is not a
        Draft; DuplicateRecordError when a review with that id exists.
    ```

    - In the same file, replace the whole `Raises:` entry of the docstring of `save_position_check` with:

    ```text
    Raises: ValueError("datetime must be timezone-aware") for a naive
        changed_at, checked first, and nothing is stored;
        ReviewNotFoundError when the review has no row.
    ```

    - In `src/clause_tracer/core/README.md`, in the `ReviewStore` port row, after the sentence that starts "A new review must be a Draft", add: "`create_review` and `save_position_check` raise `ValueError("datetime must be timezone-aware")` for a naive time and store nothing."
    - In `docs/system-design.md`, section 3.4, in the `ReviewStore` row, after the sentence that starts "Every record must belong to a review that has a row", add the same sentence.
  - **Files:** `src/clause_tracer/core/fakes.py`, `src/clause_tracer/core/ports.py`, `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md`, `docs/system-design.md`.
  - **Tests first:** append the code below, as it is, to the end of `tests/contracts/test_review_store_contract.py`, with two blank lines before it. Run it before you change the fake and see both tests fail.

    ```python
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
    ```

  - **Done when:** `.venv/bin/uv run pytest tests/contracts/test_review_store_contract.py` reports 71 passed, and `scripts/check.sh` exits 0.
  - **Rules:** D5, I8, T2, T3, S3; [Spec 9](../spec.md#9-running-the-app).
  - **Depends on:** S6-M1-T17.

- [x] **S6-M1-T19: Table rows for a lowering with the clock behind (Owner)**
  - **Build:** Owner only, or the lead agent with the owner's leave for these rows. Append the two rows below to the end of `src/clause_tracer/core/tests/tables/auto_delete_policy.toml`, with one blank line before them. **Do not commit them yet:** the first row fails until S6-M1-T20 is built, and a commit must pass `scripts/check.sh`.

    ```toml
    [[case]]
    id = "lowered_clock_behind_refused"
    before_days = 30
    before_previous_days = 90
    before_lowered_at = 2026-11-10T09:00:00Z
    setting = 7
    now = 2026-11-01T09:00:00Z
    after_days = 30
    after_previous_days = 90
    after_lowered_at = 2026-11-10T09:00:00Z
    in_force = 90
    later = 2026-11-02T09:00:00Z
    in_force_later = 90

    [[case]]
    id = "lowered_clock_right_again"
    before_days = 30
    before_previous_days = 90
    before_lowered_at = 2026-11-10T09:00:00Z
    setting = 7
    now = 2026-11-11T09:00:00Z
    after_days = 7
    after_previous_days = 90
    after_lowered_at = 2026-11-11T09:00:00Z
    in_force = 90
    later = 2026-11-14T09:00:00Z
    in_force_later = 7
    ```

  - **Files:** `src/clause_tracer/core/tests/tables/auto_delete_policy.toml`.
  - **Tests first:** None. The owner's values are the expected answers. On today's code, only `lowered_clock_behind_refused` fails.
  - **Done when:** the owner has approved the rows and they are in the file. The commit and the tick come at the end of S6-M1-T20.
  - **Rules:** T11, [Spec 9](../spec.md#9-running-the-app); open question 15.
  - **Depends on:** S6-M1-T18.

- [x] **S6-M1-T20: A lower value waits while the clock is behind (open question 15)**
  - **Build:** In `src/clause_tracer/core/auto_delete.py`, in `apply_auto_delete_setting`:
    - Add the lines below directly after `if setting_days == policy.days: return policy` (the two lines of that check), before the raise branch.

    ```python
    if setting_days < policy.days and policy.previous_days is not None:
        clock_is_behind = policy.lowered_at is not None and now < policy.lowered_at
        if clock_is_behind:
            return policy
    ```

    - In the docstring, add this line after the sentence that ends "keeps the held value.": "A lower value is not applied while the clock is behind the last lowering."
    - In `src/clause_tracer/core/README.md`, in the `apply_auto_delete_setting` row, add at the end of the last cell: "While the clock is behind `lowered_at`, a lower setting is not applied and the policy is returned unchanged."
    - In `docs/system-design.md`, section 15.6, add at the end of the "Auto-delete rules" bullet: "While the clock is behind the last lowering, a lower value is not applied (owner, 4 Dec 2026); a later start applies it, because `run_auto_delete` applies `settings.auto_delete_days` at every start and after each sent run (S6-M5-T7)."
    - Do not change the test file. Do not change the table.
  - **Files:** `src/clause_tracer/core/auto_delete.py`, `src/clause_tracer/core/README.md`, `docs/system-design.md`.
  - **Tests first:** the rows of S6-M1-T19 are in the working tree. Run `.venv/bin/uv run pytest src/clause_tracer/core/tests/test_auto_delete_policy.py` before the change and see only `test_auto_delete_policy_table[lowered_clock_behind_refused]` fail.
  - **Done when:** that test file reports 17 passed, and `scripts/check.sh` exits 0. Then make two commits. First: the three files above and this task's tick, with the footer `Task: S6-M1-T20`; the table stays out of it. Second: `auto_delete_policy.toml` and the tick of S6-M1-T19, with the footer `Task: S6-M1-T19` and no `.py` file.
  - **Rules:** T1, T2, T11, S3; [Spec 9](../spec.md#9-running-the-app); N7, open question 15. The rule needs `run_auto_delete` (S6-M5-T7) to apply the setting at every start and after each sent run.
  - **Depends on:** S6-M1-T19.

### M2: Secrets, keys and the key store

When this milestone is done, the `SecretStore` contract suite passes against the fake, against the `keyring` adapter with an in-memory backend in the default suite, and against the real system password store in a marked CI step on both runners (Linux under `dbus-run-session` with gnome-keyring; Windows with no setup). A 32-byte master key can be made, saved and read back, or wrapped by a passphrase. The record of where the master key comes from has its shape and its bytes; where that record is saved is open question 2, for milestone 3.

**What this milestone decides** (the owner approves it with the plan, Q-F2):

- The adapter builds the backend class for its system itself and never asks `keyring` to find one (Q-B7). On Windows it saves for this computer only (N3).
- The adapter takes any object with `get_password`, `set_password` and `delete_password` (the `PasswordBackend` protocol below). Tests and `__main__` pass an in-memory backend that is not a `keyring` backend class, so `keyring` can never pick it.
- Each secret is saved under the service `"<prefix>:<provider id>"` with the user name `<provider id>`, so on Windows every secret has its own credential. The prefix is `clause-tracer`; tests use a unique prefix.
- The adapter tells three failures apart, and the error context says which: `"locked"` (the user closed the unlock window, N13a, or the window that creates a first password store, S6-M2-T7), `"absent"` (no password store on this computer), `"failed"` (anything else). It never falls back to a passphrase by itself (Q-A4 (4)).
- The master key is saved in the password store as 64 lower-case hex characters, under the provider id `master-key`.
- The passphrase is normalised to Unicode NFC before Argon2id, so the same passphrase typed on two systems gives the same key.
- A wrong passphrase raises a new error, `WrongPassphraseError`. Its exit code joins open question 1.
- Saving a secret first deletes the old one, so Windows keeps no old copy. If the app stops between the two, that secret is lost; so the master key is saved only once, when a store is made.

**Shared names used by every task below.** `SAMPLE_KEY = bytes(range(32))` (32 bytes, `00` to `1f`), `SAMPLE_SALT = bytes(range(100, 116))` (16 bytes), `SAMPLE_PASSPHRASE = "sample passphrase"`. These are invented test values, never a real key (AGENTS.md). Each test file that uses one of them defines it at its top, with exactly this value; `PROVIDER_ID = "openrouter"` likewise, as in the existing contract file.

- [x] **S6-M2-T1: The new packages and the licence rule (Q-B10)**
  - **Build:** In `scripts/check_licences.py`, add `"MIT-0"` to `ALLOWED`, after `"MIT License"`. MIT-0 is MIT without the attribution clause, so it is more permissive than MIT; `cffi` 2.1.1, which `cryptography` needs on both systems, declares `License-Expression: MIT-0` (finding 1, owner's Q-B10 answer). Then run `.venv/bin/uv add cryptography==50.0.2 keyring==25.7.0`. Do not add `keyrings.alt` or any other keyring backend package. In `pyproject.toml`, add a mypy override after the `lxml` one: `module = ["win32ctypes", "win32ctypes.*"]`, `ignore_missing_imports = true`. `keyring` ships `py.typed` and needs no override; `pywin32-ctypes` has no type hints and is installed only on Windows, where CI runs mypy too.
  - **Files:** `scripts/check_licences.py`, `tests/test_check_licences.py`, `pyproject.toml`, `uv.lock`, `docs/testing-strategy.md` (section 8, "Dependencies" row: change "outside MIT, BSD and Apache" to "outside MIT, MIT-0, BSD and Apache"), `scripts/README.md` (the `check_licences.py` row: change "MIT, BSD or Apache" to "MIT, MIT-0, BSD or Apache").
  - **Tests first:** in `tests/test_check_licences.py`, add one case to the parameters of `test_is_allowed`: `("cffi", "MIT-0", True)`. Run it and see it fail before the `ALLOWED` change.
  - **Done when:** `scripts/check.sh` exits 0 on Linux. `scripts/check_licences.py` prints `licences: ok (<n> packages)` and no offender, with `cffi`, `cryptography`, `keyring`, `secretstorage` and `jeepney` now installed. On the milestone's pull request, the Windows job passes too (it installs `pywin32-ctypes`, which declares `BSD-3-Clause`).
  - **Rules:** ADR 0006 (never `keyrings.alt`), ADR 0016, [testing strategy 8](../testing-strategy.md#8-privacy-and-security-tests); Q-B10, finding 1.
  - **Depends on:** milestone 1 merged.

- [x] **S6-M2-T2: The key-source shapes, their bytes and the wrong-passphrase error**
  - **Build:**
    - In `src/clause_tracer/core/enums.py`, add three `StrEnum` classes after `CheckDecision`: `KeySource` with `SYSTEM_KEY_STORE` and `PASSPHRASE` (where the master key comes from, Q-A4); `KeyStoreState` with `READY`, `ABSENT` and `LOCKED` (what the system password store said when asked, N13a); `KeyDerivation` with `ARGON2ID` (Q-A5).
    - In `src/clause_tracer/core/errors.py`, add `class WrongPassphraseError(LocalError)` with `code = "wrong_passphrase"`. Its exit code is open question 1.
    - Create `src/clause_tracer/core/key_records.py` with two frozen, slotted, keyword-only dataclasses, fields in this order and no more:
      - `PassphraseWrap`: `schema_version: int`, `derivation: KeyDerivation`, `memory_cost_kib: int`, `iterations: int`, `lanes: int`, `salt: bytes`, `wrapped_key: bytes`. The Argon2id settings are stored beside the wrapped key, so a later release can raise them at the next unlock (Q-A5). `def __post_init__(self) -> None` raises, in this order: `ValueError("the salt is 16 bytes")` when `len(self.salt) != 16`; `ValueError("a wrapped master key is 40 bytes")` when `len(self.wrapped_key) != 40`.
      - `KeySourceRecord`: `schema_version: int`, `source: KeySource`, `passphrase_wrap: PassphraseWrap | None`. `def __post_init__(self) -> None` raises, in this order: `ValueError("a passphrase source needs its wrapped key")` when `source is KeySource.PASSPHRASE` and `passphrase_wrap is None`; `ValueError("a key store source has no wrapped key")` when `source is KeySource.SYSTEM_KEY_STORE` and `passphrase_wrap is not None`.
    - In the same file, add two pure functions:
      - `def key_source_to_bytes(record: KeySourceRecord) -> bytes`. It builds a dict with the keys `schema_version`, `source` (the enum value) and `passphrase_wrap` (`None`, or a dict with the keys `schema_version`, `derivation` (the enum value), `memory_cost_kib`, `iterations`, `lanes`, `salt` and `wrapped_key`, the two bytes fields as standard base64 text from `base64.b64encode(...).decode("ascii")`). It returns `json.dumps(that_dict, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")`.
      - `def key_source_from_bytes(data: bytes) -> KeySourceRecord`. It reverses `key_source_to_bytes`. It raises `StorageCorruptError({"part": "key_source"})` when: the bytes are not UTF-8; the JSON does not parse; a JSON object has a repeated key (use `json.loads(..., object_pairs_hook=...)` with a hook that raises on a repeated key, finding 8); a number is `NaN` or `Infinity` (`parse_constant` raises); an object has a missing or an extra key; an `int` field is not exactly an `int` (`type(value) is int`, so `true` is refused); `source` or `derivation` is not a member value; a base64 field fails `base64.b64decode(text, validate=True)`; or a `__post_init__` check raises `ValueError`. Raise it `from` the original error.
    - Export the three enums, the error, the two shapes and the two functions from `clause_tracer.core`. Where the bytes are saved is open question 2 (section 6), for milestone 3.
  - **Files:** `src/clause_tracer/core/enums.py`, `src/clause_tracer/core/errors.py`, `src/clause_tracer/core/key_records.py`, `src/clause_tracer/core/__init__.py`, `src/clause_tracer/core/tests/test_key_records.py` (new), `src/clause_tracer/core/tests/test_shapes.py`, `src/clause_tracer/core/tests/test_enums.py`, `src/clause_tracer/core/tests/test_errors.py`, `src/clause_tracer/core/README.md` (every new name, in backticks, in "Ids and enums", "Errors", "Shapes" and "Functions"), `docs/system-design.md` (section 3.4: add the three enums to the "Ids and enums" table; add `WrongPassphraseError` to the "Errors" paragraph; add two rows to the "Shapes added in stage 6" table, fields as above, with these Why texts: `PassphraseWrap` "The master key wrapped by a passphrase, with the Argon2id settings and salt that unwrap it (section 5.2, ADR 0006)"; `KeySourceRecord` "Where the master key comes from, recorded once when the store is made and never switched silently (section 5.2)").
  - **Tests first:**
    - `test_shapes.py`, `EXPECTED_FIELDS`: add the two shapes with their field names in the order above.
    - `test_enums.py`, `EXPECTED_MEMBERS`: add the three enums with their member names in the order above.
    - `test_errors.py`: add `WrongPassphraseError` to `LEAVES` and to `EXPECTED_CODES`; change `len(set(codes)) == 24` to `== 25`.
    - In `test_key_records.py`, with the builder `_wrap(**changes)` that returns `PassphraseWrap(schema_version=1, derivation=KeyDerivation.ARGON2ID, memory_cost_kib=65536, iterations=3, lanes=4, salt=SAMPLE_SALT, wrapped_key=bytes(40))` with `changes` applied by `dataclasses.replace`:
      - `test_salt_must_be_16_bytes` (`salt=bytes(15)` raises the first message); `test_wrapped_key_must_be_40_bytes` (`wrapped_key=bytes(32)` raises the second message);
      - `test_passphrase_source_needs_a_wrap` and `test_key_store_source_has_no_wrap` (the two `KeySourceRecord` messages);
      - `test_passphrase_record_round_trips` (`key_source_from_bytes(key_source_to_bytes(record)) == record` for `KeySourceRecord(schema_version=1, source=KeySource.PASSPHRASE, passphrase_wrap=_wrap())`); `test_key_store_record_round_trips` (the same for `source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None`);
      - `test_key_store_record_bytes` (the bytes of the key store record equal `b'{"passphrase_wrap":null,"schema_version":1,"source":"system_key_store"}'`);
      - `test_records_hold_no_text_field` (every field of `PassphraseWrap` and `KeySourceRecord` is an `int`, `bytes`, an enum or a nested record, so no field can carry a passphrase; the promise test with a real wrap is in S6-M2-T3);
      - `test_repeated_key_is_refused`, `test_nan_is_refused`, `test_extra_key_is_refused`, `test_missing_key_is_refused`, `test_bool_is_not_an_int`, `test_unknown_source_is_refused`, `test_bad_base64_is_refused`, `test_short_salt_in_bytes_is_refused`, `test_not_utf8_is_refused`: each edits the bytes of the passphrase record in one place (for the repeated key, add a second `"schema_version":1` inside the outer object; for `NaN`, set `"iterations":NaN`; for the bool, set `"lanes":true`; for the base64, set `"salt":"***"`; for the short salt, use the base64 of 15 bytes; for UTF-8, prepend `b"\xff"`) and asserts `StorageCorruptError` with `context["part"] == "key_source"`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/core/tests/test_key_records.py` passes, and `scripts/check.sh` exits 0. `test_written_by.py` (S6-M1-T16) still passes with no new name: the new shapes hold no `str` field.
  - **Rules:** D6, I7, S3, T1, T13; Spec 8.3; [system design 5.2](../system-design.md#52-where-it-is-stored); ADR 0006; Q-A4 (4), Q-A5, N13a, finding 8; Q-F2.
  - **Depends on:** S6-M2-T1.

- [x] **S6-M2-T3: The master key and the passphrase wrap**
  - **Build:** Create `src/clause_tracer/adapters/keyring/master_key.py`. It imports `Argon2id` from `cryptography.hazmat.primitives.kdf.argon2`, and `aes_key_wrap`, `aes_key_unwrap` and `InvalidUnwrap` from `cryptography.hazmat.primitives.keywrap` (Context7, `cryptography` 50.0.2 docs, 3 Dec 2026).
    - Constants: `MASTER_KEY_BYTES = 32`, `SALT_BYTES = 16`, `MASTER_KEY_ID = "master-key"`, `ARGON2_MEMORY_COST_KIB = 65536` (64 MiB), `ARGON2_ITERATIONS = 3`, `ARGON2_LANES = 4` (RFC 9106's second recommended option, Q-A5).
    - `def new_master_key() -> bytes`: `secrets.token_bytes(MASTER_KEY_BYTES)`.
    - `def new_salt() -> bytes`: `secrets.token_bytes(SALT_BYTES)`.
    - `def encode_master_key(key: bytes) -> str`: raises `ValueError("a master key is 32 bytes")` when `len(key) != 32`; returns `key.hex()` (64 lower-case hex characters, 128 bytes in UTF-16).
    - `def decode_master_key(text: str) -> bytes`: raises `StorageCorruptError({"part": "master_key"})` unless `re.fullmatch(r"[0-9a-f]{64}", text)`; returns `bytes.fromhex(text)`.
    - `def wrap_master_key(master_key: bytes, passphrase: str, salt: bytes) -> PassphraseWrap`: raises `ValueError("a master key is 32 bytes")` when `len(master_key) != 32`, and `ValueError("the passphrase is empty")` when `passphrase == ""`. It derives a 32-byte key with `Argon2id(salt=salt, length=32, iterations=ARGON2_ITERATIONS, lanes=ARGON2_LANES, memory_cost=ARGON2_MEMORY_COST_KIB, ad=None, secret=None).derive(_passphrase_bytes(passphrase))` and returns `PassphraseWrap(schema_version=1, derivation=KeyDerivation.ARGON2ID, memory_cost_kib=ARGON2_MEMORY_COST_KIB, iterations=ARGON2_ITERATIONS, lanes=ARGON2_LANES, salt=salt, wrapped_key=aes_key_wrap(derived, master_key))`. The salt is a parameter so tests can fix it; `cli` passes `new_salt()`.
    - `def unwrap_master_key(wrap: PassphraseWrap, passphrase: str) -> bytes`: derives with the settings stored in `wrap` (not the constants), then returns `aes_key_unwrap(derived, wrap.wrapped_key)`. On `InvalidUnwrap` it raises `WrongPassphraseError()` from it. A wrong passphrase and a damaged wrapped key look the same (C7-02), so both give this error.
    - `def _passphrase_bytes(passphrase: str) -> bytes`: `unicodedata.normalize("NFC", passphrase).encode("utf-8")`.
    - The passphrase is never logged, never in an error context, and never stored.
  - **Files:** `src/clause_tracer/adapters/keyring/master_key.py`, `src/clause_tracer/adapters/tests/test_keyring_master_key.py` (new; adapter tests share `adapters/tests/`, Q-D5).
  - **Tests first:** in `test_keyring_master_key.py` (fixed examples only; no Hypothesis, because each derive uses 64 MiB):
    - `test_new_master_key_is_32_random_bytes` (length 32, and two calls differ); `test_new_salt_is_16_bytes`;
    - `test_master_key_hex_round_trips` (`decode_master_key(encode_master_key(SAMPLE_KEY)) == SAMPLE_KEY`, and the text is `SAMPLE_KEY.hex()`); `test_encode_refuses_a_short_key` (`bytes(31)`); `test_decode_refuses_upper_case_or_short_text` (`SAMPLE_KEY.hex().upper()` and `"00" * 31` each raise `StorageCorruptError` with `context["part"] == "master_key"`);
    - `test_wrap_then_unwrap_gives_the_key` (`unwrap_master_key(wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT), SAMPLE_PASSPHRASE) == SAMPLE_KEY`);
    - `test_wrap_records_the_settings` (the wrap has `memory_cost_kib == 65536`, `iterations == 3`, `lanes == 4`, `derivation is KeyDerivation.ARGON2ID`, `salt == SAMPLE_SALT`, `len(wrapped_key) == 40`, and `SAMPLE_KEY not in wrapped_key`);
    - `test_wrong_passphrase_raises` (unwrap with `"sample passphrasE"` raises `WrongPassphraseError`, and its context is empty, so the passphrase is not in it);
    - `test_damaged_wrap_raises` (flip the last byte of `wrapped_key` with `dataclasses.replace`; raises `WrongPassphraseError`);
    - `test_same_passphrase_in_two_unicode_forms` (wrap with `"café"`, unwrap with `"café"`: gives the key);
    - `test_empty_passphrase_is_refused`;
    - `test_saved_bytes_hold_no_plain_secret` (**promise test**, "nothing is saved in plain text", Spec 8.3: build `KeySourceRecord(schema_version=1, source=KeySource.PASSPHRASE, passphrase_wrap=wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT))`; `key_source_to_bytes` of it contains none of `SAMPLE_PASSPHRASE.encode("utf-8")`, `SAMPLE_KEY`, `SAMPLE_KEY.hex().encode("ascii")` and `base64.b64encode(SAMPLE_KEY)`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0. Tick the second check in section 4 when the milestone's pull request passes CI on both runners: this file runs in the default suite there, so it proves that Argon2id and key wrap work on Windows and on Python 3.12.
  - **Rules:** Spec 8.3; ADR 0006; [system design 5.2](../system-design.md#52-where-it-is-stored); Q-A4 (3), Q-A5, C7-01, C7-02.
  - **Depends on:** S6-M2-T2.

- [x] **S6-M2-T4: The `keyring` adapter**
  - **Build:** Create `src/clause_tracer/adapters/keyring/store.py` and `src/clause_tracer/adapters/keyring/memory_backend.py`.
    - In `store.py`, `class PasswordBackend(Protocol)` with `def get_password(self, service: str, username: str) -> str | None`, `def set_password(self, service: str, username: str, password: str) -> None` and `def delete_password(self, service: str, username: str) -> None`. `keyring.backend.KeyringBackend` matches it (its three methods carry these types in `keyring` 25.7.0).
    - `WINDOWS_CREDENTIAL_LIMIT_BYTES = 2560` (Microsoft Learn, `CREDENTIALW`: `CredentialBlobSize` "cannot be larger than CRED_MAX_CREDENTIAL_BLOB_SIZE (5*512) bytes", read 3 Dec 2026). `DEFAULT_SERVICE_PREFIX = "clause-tracer"`. `STATE_PROBE_ID = "state-probe"`.
    - `def pinned_backend() -> PasswordBackend`, by direct import, never `keyring.get_keyring()` (Q-B7):
      - when `sys.platform == "win32"`: `from keyring.backends.Windows import WinVaultKeyring`; build `WinVaultKeyring()`;
      - when `sys.platform == "linux"`: `from keyring.backends.SecretService import Keyring`; build `Keyring()`;
      - otherwise: `from keyring.backends.fail import Keyring as FailKeyring`; build `FailKeyring()` (every call raises `NoKeyringError`, so the store reads as absent).
      - Then call `vars(backend).clear()`. `keyring` 25.7.0 copies every `KEYRING_PROPERTY_*` environment variable onto a new backend in `KeyringBackend.__init__` (`set_properties_from_env`, source read 3 Dec 2026), which could change Windows persistence or the Linux collection (`preferred_collection`) and scheme. Clearing them restores the class defaults.
      - On Windows, then set `backend.persist = "local machine"` (N3). In `keyring` 25.7.0 the setter turns the text into `win32cred.CRED_PERSIST_LOCAL_MACHINE`, which is `2`; the default is `CRED_PERSIST_ENTERPRISE` (`3`), which roams (source read 3 Dec 2026; Microsoft Learn, `CREDENTIALW`, "Persist").
    - The errors that the backends raise, in a function `def _classify(error: Exception) -> str | None` that returns `"locked"`, `"absent"`, `"failed"` or `None` (not a backend error, so it is not caught):
      - `"locked"`: `keyring.errors.KeyringLocked` (SecretService raises it when the user dismisses the unlock prompt for the collection or the item; source read 3 Dec 2026).
      - `"absent"`: `keyring.errors.NoKeyringError`; on Linux also `secretstorage.exceptions.SecretServiceNotAvailableException` (raised by `secretstorage.dbus_init()` when `DBUS_SESSION_BUS_ADDRESS` is unset or the bus cannot be reached; Context7, SecretStorage docs, 3 Dec 2026; seen in the CI trial of 3 Dec 2026).
      - `"failed"`: any other `keyring.errors.KeyringError`, `OSError` or `RuntimeError` (the test socket block raises `SocketBlockedError`, a `RuntimeError`); on Linux any other `secretstorage.exceptions.SecretStorageException`; on Windows `win32ctypes.pywin32.pywintypes.error` (pywin32-ctypes 0.2.3 source on GitHub, read 3 Dec 2026; it has no Context7 entry).
      - Import the Linux and Windows error classes only under `if sys.platform == "linux":` and `if sys.platform == "win32":`, so each system type-checks only its own imports. Check `NoKeyringError` before `RuntimeError`, because it is both a `KeyringError` and a `RuntimeError`.
    - `class KeyringSecretStore` (satisfies `SecretStore`):
      - `def __init__(self, *, service_prefix: str = DEFAULT_SERVICE_PREFIX, backend: PasswordBackend | None = None) -> None`. When `backend is None`, it uses `pinned_backend()`. A given backend is used as it is.
      - `@property def backend(self) -> PasswordBackend`.
      - Each secret is saved with `service = f"{service_prefix}:{provider_id}"` and `username = provider_id`.
      - `get_secret`, `put_secret` and `delete_secret` call the backend. A backend error with a reason (from `_classify`) becomes `SecretStoreUnavailableError({"provider_id": provider_id, "reason": reason})`, raised `from` it.
      - `put_secret` first raises `ValueError("the secret is longer than a Windows credential allows (2,560 bytes)")` when `len(secret.encode("utf-16-le")) > WINDOWS_CREDENTIAL_LIMIT_BYTES`, on every system, so the limit is the same everywhere. `keyring`'s Windows backend writes the secret as UTF-16 (pywin32-ctypes 0.2.3 builds the blob with `ctypes.create_unicode_buffer`, 2 bytes per code unit on Windows).
      - `put_secret` then calls the backend's `delete_password` for the same service and user name, ignoring `keyring.errors.PasswordDeleteError`, and only then `set_password`. Reason: `keyring` 25.7.0's Windows backend, when a credential already exists under the service, first copies the old value to a second credential named `"<user name>@<service>"` (source read 3 Dec 2026), so a plain `set_password` would leave the old secret in Credential Manager. Deleting first removes both. On Linux it does no harm (SecretService replaces the item). **Known cost:** if the app stops between the delete and the set, the secret is lost. For the API key the user types it again. The master key is put **once**, when a store is made (milestone 5), and never put again; a new passphrase rewraps it and does not touch the password store (Q-A4 (3)).
      - `delete_secret` catches `keyring.errors.PasswordDeleteError` first and returns: both pinned backends raise it only when nothing is stored (source read 3 Dec 2026), and a missing id does nothing (I8).
      - `def state(self) -> KeyStoreState`: calls `get_password` with `STATE_PROBE_ID`. It returns `READY` when the call returns, `LOCKED` for the reason `"locked"`, `ABSENT` for `"absent"`, and raises `SecretStoreUnavailableError({"provider_id": STATE_PROBE_ID, "reason": "failed"})` for `"failed"`. `cli` asks this only when it makes a new store (milestone 5); after that it trusts the key-source record and never switches silently (Q-A4 (4), N13a).
    - In `memory_backend.py`, `class InMemoryPasswordBackend`: a plain class, **not** a subclass of `keyring.backend.KeyringBackend`, because `keyring` registers every subclass and could pick it. It keeps a `dict[tuple[str, str], str]`; `delete_password` raises `keyring.errors.PasswordDeleteError("No such password!")` when the pair is missing, as the real backends do. Used by tests and `__main__`.
    - Export `KeyringSecretStore`, `PasswordBackend`, `InMemoryPasswordBackend`, `pinned_backend` and the `master_key.py` names from `clause_tracer.adapters.keyring`.
  - **Files:** `src/clause_tracer/adapters/keyring/store.py`, `src/clause_tracer/adapters/keyring/memory_backend.py`, `src/clause_tracer/adapters/keyring/__init__.py`, `src/clause_tracer/adapters/tests/test_keyring_store.py` (new).
  - **Tests first:** in `test_keyring_store.py`, all in the default suite (no real password store; sockets blocked). Test backends are plain classes in the test file: `_RaisingBackend(error: Exception)` raises the given error from all three methods.
    - `test_saves_under_prefix_and_provider` (with an `InMemoryPasswordBackend`, `put_secret("openrouter", "sk-test")` stores the pair `("clause-tracer:openrouter", "openrouter")`);
    - `test_delete_missing_does_nothing` (with `InMemoryPasswordBackend`);
    - `test_put_deletes_before_it_sets` (a test backend that records its calls: `put_secret("openrouter", "second")` calls `delete_password` and then `set_password`, both with `("clause-tracer:openrouter", "openrouter")`; a `PasswordDeleteError` from the delete is ignored);
    - `test_size_limit` (a secret of 1,280 `"a"` characters is stored; 1,281 raises the `ValueError`; a secret of 640 `"\U0001F600"` characters, 4 bytes each in UTF-16, is stored, and 641 raises);
    - `test_locked_is_unavailable_and_says_locked` (`_RaisingBackend(KeyringLocked("x"))`: each of the three calls raises `SecretStoreUnavailableError` with `context == {"provider_id": "openrouter", "reason": "locked"}`); `test_no_keyring_is_absent` (`keyring.backends.fail.Keyring()`: reason `"absent"`); `test_os_error_is_failed` (`_RaisingBackend(OSError("x"))`: reason `"failed"`); `test_other_errors_are_not_caught` (`_RaisingBackend(ValueError("x"))` raises `ValueError`);
    - `test_state` (`InMemoryPasswordBackend` gives `READY`; `KeyringLocked` gives `LOCKED`; the fail backend gives `ABSENT`; `OSError` raises `SecretStoreUnavailableError` with reason `"failed"`). On Linux also `test_secret_service_not_available_is_absent` (`_RaisingBackend(SecretServiceNotAvailableException("x"))` gives `ABSENT`); on Windows, assert `sys.platform == "win32"` instead, so the test never skips quietly.
    - `test_pinned_backend_class` (**promise test**, "never a plain-text backend", O-70): on Linux, `type(pinned_backend())` is `keyring.backends.SecretService.Keyring`; on Windows, `WinVaultKeyring`; otherwise `keyring.backends.fail.Keyring`. Also `importlib.util.find_spec("keyrings") is None`, so `keyrings.alt` is not installed.
    - `test_pinned_backend_ignores_keyring_env` (monkeypatch `KEYRING_PROPERTY_PREFERRED_COLLECTION=/org/freedesktop/secrets/collection/other`, `KEYRING_PROPERTY_SCHEME=KeePassXC` and `KEYRING_PROPERTY_PERSIST=enterprise`; build `pinned_backend()`. On Linux, `vars(backend) == {}` and `backend.scheme == "default"`. On Windows, `vars(backend) == {"_persist": 2}`.)
    - `test_windows_saves_for_this_computer_only` (N3): on Windows, `pinned_backend().persist == 2`; otherwise assert `sys.platform != "win32"`.
    - `test_never_asks_keyring_to_find_a_backend` (monkeypatch `keyring.get_keyring` and `keyring.core.get_keyring` to raise `AssertionError`; `KeyringSecretStore()` builds, and a round trip through `KeyringSecretStore(backend=InMemoryPasswordBackend())` works).
    - Building `SecretService.Keyring()` and `WinVaultKeyring()` makes no D-Bus or Windows call, so these tests pass with every socket blocked; only the three read, write and delete calls reach the system.
  - **Done when:** the tests pass on Linux, and `scripts/check.sh` exits 0. The Windows lines run on the milestone's pull request.
  - **Rules:** I3, I5, I8; ADR 0006 (pinned backend, never `keyrings.alt`); Q-A4 (4), Q-B7, N3, N13a, O-70, finding 3.
  - **Depends on:** S6-M2-T3.

- [x] **S6-M2-T5: The contract suite and the marked CI step (Q-B11, Q-F4)**
  - **Build:**
    - In `pyproject.toml`, `[tool.pytest.ini_options]`: change the `-m` value in `addopts` to `"not timing and not real_keyring"`, and add the marker `"real_keyring: uses this computer's real password store; run only with -m real_keyring and CLAUSE_TRACER_REAL_KEYRING=1 (S6-M2-T5)"`. A later `-m` on the command line wins over the one in `addopts` (pytest source: `-m` is a `store` option and `addopts` is put before the command line; Context7, 3 Dec 2026; seen in this repo with `-m timing`).
    - In `tests/contracts/test_secret_store_contract.py`:
      - `secret_store` gets the params `"in_memory"`, `"keyring_memory"` (`KeyringSecretStore(backend=InMemoryPasswordBackend())`) and `pytest.param("keyring_real", marks=pytest.mark.real_keyring)`. It becomes a generator fixture returning `Iterator[SecretStore]`.
      - For `"keyring_real"`: when `os.environ.get("CLAUSE_TRACER_REAL_KEYRING") != "1"`, call `pytest.fail("set CLAUSE_TRACER_REAL_KEYRING=1 to use the real password store")`. Otherwise build `KeyringSecretStore(service_prefix=f"clause-tracer-test-{uuid.uuid4().hex}")`, assert its backend class as in `test_pinned_backend_class` (Q-B11: each test asserts the backend it got), yield it, and after the test call `delete_secret(PROVIDER_ID)`.
      - `unavailable_secret_store` gets the params `"in_memory"` and `"keyring_fail"` (`KeyringSecretStore(backend=keyring.backends.fail.Keyring())`), so the real adapter's unavailable case runs in the default suite with no D-Bus trick (Q-F4).
      - Update the module docstring: "Run against the fake, the keyring adapter with an in-memory backend, and the real password store (marked `real_keyring`)."
    - Create `tests/test_real_keyring.py`, every test marked `@pytest.mark.real_keyring`, with the same environment-variable guard in a fixture `real_store` (unique prefix, cleanup):
      - `test_real_backend_is_pinned` (the backend class for this system, as in S6-M2-T4);
      - `test_real_store_holds_the_largest_secret` (a secret of 1,280 `"a"` characters round-trips);
      - `test_real_master_key_round_trips` (`put_secret(MASTER_KEY_ID, encode_master_key(SAMPLE_KEY))`, then `decode_master_key(get_secret(MASTER_KEY_ID)) == SAMPLE_KEY`);
      - `test_real_put_leaves_no_old_copy` (on Windows: after `put_secret(PROVIDER_ID, "first")` and `put_secret(PROVIDER_ID, "second")`, `win32cred.CredRead(Type=win32cred.CRED_TYPE_GENERIC, TargetName=f"{PROVIDER_ID}@{prefix}:{PROVIDER_ID}")` raises `win32ctypes.pywin32.pywintypes.error` with `winerror == 1168` (not found); on Linux, assert `sys.platform == "linux"`);
      - `test_real_windows_credential_stays_on_this_computer` (on Windows: after a put, `win32ctypes.pywin32.win32cred.CredRead(Type=win32cred.CRED_TYPE_GENERIC, TargetName=f"{prefix}:{PROVIDER_ID}")["Persist"] == win32cred.CRED_PERSIST_LOCAL_MACHINE`, where `prefix` is the fixture's unique prefix (pywin32-ctypes 0.2.3 returns the `Persist` field; source read 3 Dec 2026); on Linux, assert `sys.platform == "linux"`).
    - In `.github/workflows/check.yml`, after the `scripts/check.sh` step of the `check` job, add two steps, copied from the CI trial of 3 Dec 2026 (run 47150097939), with an invented unlock password:
      - `- run: sudo apt-get update && sudo apt-get install -y gnome-keyring dbus-x11`
      - `- run: dbus-run-session -- sh -c 'eval "$(printf "ci-test-only" | gnome-keyring-daemon --unlock --components=secrets)"; export GNOME_KEYRING_CONTROL; uv run pytest -m real_keyring --allow-unix-socket -p no:cacheprovider'` with `env: CLAUSE_TRACER_REAL_KEYRING: "1"`.
      - In the `windows` job, after its `scripts/check.sh` step: `- run: uv run pytest -m real_keyring -p no:cacheprovider` with `shell: bash` and `env: CLAUSE_TRACER_REAL_KEYRING: "1"`.
      - The step fails and never skips: no test in it skips, and if no test is selected, pytest exits with code 5, which fails the step. Unix sockets are allowed only in this Linux step; they cannot reach the network.
  - **Files:** `pyproject.toml`, `tests/contracts/test_secret_store_contract.py`, `tests/test_real_keyring.py` (new), `.github/workflows/check.yml`, `docs/testing-strategy.md` (section 12, "Every pull request" row: add "From build stage 6, a marked step runs the real-password-store tests: on Linux under `dbus-run-session` with an unlocked gnome-keyring and Unix sockets allowed, on Windows with no setup. It fails and never skips.").
  - **Tests first:** run `.venv/bin/uv run pytest tests/contracts/test_secret_store_contract.py` before the fixture change and see 6 passed; after it, 12 passed (the 5 tests that use `secret_store` × 2 default params, and the unavailable test × 2 params) and 5 deselected (the `keyring_real` cases). Run `.venv/bin/uv run pytest -m real_keyring` locally **without** the environment variable and see every selected test error at setup with the message above (a `pytest.fail` inside a fixture shows as an error, not a failure). Do not set the variable on the owner's computer: it would use the owner's own password store.
  - **Done when:** `scripts/check.sh` exits 0 on Linux. On the milestone's pull request, both new CI steps pass, and their logs show the `real_keyring` tests passed, with the expected backend class on each system. Ask the owner before the first push of the branch.
  - **Rules:** T7, T8; [testing strategy 3, 8 and 12](../testing-strategy.md#3-five-layers); ADR 0006; Q-B11, Q-F4, O-51, O-108, finding 3.
  - **Depends on:** S6-M2-T4.

- [x] **S6-M2-T6: The adapter's README, `__main__` and the docs**
  - **Build:** Create `src/clause_tracer/adapters/keyring/__main__.py` with `def main() -> int`. It needs no real key and no password store (Q-D5, Constitution S1). It wraps the master key `bytes(range(32))` with the salt `bytes(range(100, 116))` and the passphrase `"sample passphrase"` (invented values, defined in the file), unwraps it, and does a put, get and delete through `KeyringSecretStore(backend=InMemoryPasswordBackend())`. It prints exactly these lines and returns 0:
    - `pinned backend on this system: <module>.<class>` (the class of `pinned_backend()`, which makes no system call);
    - `master key: 32 bytes; wrapped: 40 bytes; unwrapped: matches`;
    - `in-memory key store: put, get and delete work`.
  - **Files:** `src/clause_tracer/adapters/keyring/__main__.py`, `src/clause_tracer/adapters/tests/test_keyring_main.py` (new: `main()` returns 0 and prints the last two lines exactly), `src/clause_tracer/adapters/keyring/README.md` (rewrite: Purpose "Fit the system password store to the `SecretStore` port, and make, wrap and unwrap the master key"; Input and Output shapes with every public name of S6-M2-T3 and T4; "Errors" with the three reasons `locked`, `absent` and `failed`; "Known limits": the frozen app is checked in stage 12 (Q-B7), the passphrase path is used only where Linux has no password store but its crypto is tested on both systems, and the real Secret Service is tested on CI with gnome-keyring only, not on a KDE or other desktop; "Run alone": `.venv/bin/uv run python -m clause_tracer.adapters.keyring`), `src/clause_tracer/adapters/README.md` (Purpose: name `keyring` as built), and these docs:
    - `docs/adr/0006-encrypted-storage-and-secrets.md`: tick action item 2 ("Argon2id from `cryptography` 50.0.2, 64 MiB, 3 passes, 4 lanes; owner, 3 Dec 2026"); in action item 3 say the size half is done (a test against 2,560 bytes) and the frozen-app half moves to stage 12. In the Options text, after "treat the two as near-equal until action item 2 is done", add "(done: Argon2id, 3 Dec 2026)". Add an amendment dated on the day of the change, "the secrets adapter (stage 6)": the backend class is built directly for each system and never found by `keyring` (Q-B7); environment properties are cleared; Windows saves for this computer only (N3); a closed unlock window is not "no password store" and never leads to a passphrase (N13a); the Linux CI step (Q-B11). Do **not** change the sentence "It stores only a random 32-byte master key": that is open question 3.
    - `docs/system-design.md`: section 5.2, replace "The passphrase fallback uses Argon2id or scrypt; that choice is still open (ADR 0006 action item 2)." with "The passphrase fallback uses Argon2id (64 MiB, 3 passes, 4 lanes, a 16-byte salt) and AES key wrap. The salt, the settings and the wrapped key are kept in a `KeySourceRecord`, which says once, when the store is made, where the master key comes from; the app never switches source silently (owner, 3 Dec 2026)."; section 15.6, under "Builds", the **Secrets** bullet: add "(built in stage 6, milestone 2: the backend pinned by direct import, Windows saves for this computer only, a closed unlock window stops with exit 5)".
    - `docs/testing-strategy.md` section 12, after the "Architecture tests" paragraph: "A module is one of the nine packages of ADR 0004. Inside `adapters`, each adapter folder also has its own README and `__main__`, and shares `tests/` and `samples/` (owner, 3 Dec 2026)."
    - `docs/plans/README.md`, "Decide before stage 6": delete the rows "Argon2id or scrypt for the passphrase" and "`keyring` under PyInstaller, and the size limits of the Windows key store". The frozen-app check is already in "Work moved from stage 6 to a later stage".
  - **Tests first:** `test_keyring_main.py`, written before `__main__.py`.
  - **Done when:** `.venv/bin/uv run python -m clause_tracer.adapters.keyring` prints the three lines and exits 0 with no password store running; `scripts/check.sh` exits 0; every link added to a doc resolves; `scripts/copy_lint.py` shows 0 FAIL.
  - **Rules:** S1, S3; Q-D5, Q-A5, Q-B7, N3, N13a; [WRITING_DOCS.md](../../WRITING_DOCS.md) section 9.
  - **Depends on:** S6-M2-T5.

- [x] **S6-M2-T7: Read the Linux password store errors correctly (review of 4 Dec 2026)**
  - **Why:** `keyring` 25.7.0 wraps a SecretStorage error from `get_default_collection` in `InitError`, so "no password store" and a closed "create a password store" window were both `"failed"`. A D-Bus error that SecretStorage does not convert was not caught at all. Seen in a run on a private, empty message bus, 4 Dec 2026.
  - **Build:** In `src/clause_tracer/adapters/keyring/store.py`, add `InitError,` as the first name of the `from keyring.errors import (...)` list, and add `_SERVICE_UNKNOWN = "org.freedesktop.DBus.Error.ServiceUnknown"` on the line after `STATE_PROBE_ID`. Replace the whole function `_classify` with these two functions. This replaces the S6-M2-T4 rule for the three reasons: `"absent"` means no password store answers on this computer; a service that is there but fails or does not answer in time is `"failed"`; a window the user closed is `"locked"`.

      ```python
      def _classify_secret_service(error: Exception) -> str | None:
          """Return the reason for a Secret Service error, or None for any other (Linux)."""
          if sys.platform == "linux":
              from jeepney.wrappers import DBusErrorResponse
              from secretstorage.exceptions import (
                  PromptDismissedException,
                  SecretServiceNotAvailableException,
                  SecretStorageException,
              )

              cause = error.__cause__ if isinstance(error, InitError) else error
              if isinstance(cause, PromptDismissedException):
                  return "locked"
              if isinstance(cause, SecretServiceNotAvailableException):
                  reply = cause.__cause__
                  service_failed = isinstance(reply, DBusErrorResponse) and reply.name != _SERVICE_UNKNOWN
                  return "failed" if service_failed else "absent"
              if isinstance(cause, (SecretStorageException, DBusErrorResponse)):
                  return "failed"
          return None


      def _classify(error: Exception) -> str | None:
          """Return locked, absent, failed, or None when it is not a backend error."""
          if isinstance(error, KeyringLocked):
              return "locked"
          if isinstance(error, NoKeyringError):
              return "absent"
          secret_service_reason = _classify_secret_service(error)
          if secret_service_reason is not None:
              return secret_service_reason
          if isinstance(error, (KeyringError, OSError, RuntimeError)):
              return "failed"
          if sys.platform == "win32":
              from win32ctypes.pywin32.pywintypes import error as Win32Error

              if isinstance(error, Win32Error):
                  return "failed"
          return None
      ```

    - In `pyproject.toml`, after the `win32ctypes` mypy override, add `[[tool.mypy.overrides]]` with `module = ["jeepney", "jeepney.*"]` and `ignore_missing_imports = true` (`jeepney` has no `py.typed`; it comes with `secretstorage` on Linux only). Do not add a dependency.
    - `src/clause_tracer/adapters/keyring/README.md`, "Errors": change "`"locked"` when the user closed the unlock window (N13a)" to "`"locked"` when the user closed the unlock window or the window that creates a first password store (N13a; owner, 4 Dec 2026)", and change "`"absent"` when there is no password store" to "`"absent"` when no password store answers on this computer". "Known limits": add "- If a computer cannot show the password store window, making a new store may stop every time with `"locked"`. This was not tested."
    - `docs/adr/0006-encrypted-storage-and-secrets.md`, the amendment of 4 Dec 2026: after the bullet that starts "A closed unlock window", add "- A closed window that creates a first password store is treated the same way: `LOCKED`, never a passphrase (owner, 4 Dec 2026)."
  - **Files:** `src/clause_tracer/adapters/keyring/store.py`, `pyproject.toml`, `src/clause_tracer/adapters/tests/test_keyring_store.py`, `tests/test_real_keyring.py`, `src/clause_tracer/adapters/keyring/README.md`, `docs/adr/0006-encrypted-storage-and-secrets.md`.
  - **Tests first:** in `test_keyring_store.py`, add these before `test_pinned_backend_class`. They use the real Linux backend with SecretStorage patched, so they open no socket. Keep each `secretstorage` and `jeepney` import inside its `if sys.platform == "linux":` block: Windows does not install them, and mypy checks the tests there too. Before the code change, `test_no_secret_service_on_the_bus_is_absent`, `test_closed_create_window_is_locked` and `test_other_dbus_error_is_failed` fail.

      ```python
      def _state_when_the_service_raises(monkeypatch: pytest.MonkeyPatch, error: Exception) -> object:
          """Ask the real Linux backend for its state, with SecretStorage patched."""
          if sys.platform == "linux":
              import secretstorage

              def refused(connection: object, session: object = None) -> None:
                  raise error

              monkeypatch.setattr(secretstorage, "dbus_init", object)
              monkeypatch.setattr(secretstorage, "get_default_collection", refused)
              try:
                  return KeyringSecretStore().state()
              except SecretStoreUnavailableError as raised:
                  return raised.context["reason"]
          raise AssertionError("the Secret Service is on Linux only")


      def _unavailable_after(reply_name: str) -> Exception:
          """Build the error SecretStorage raises from a D-Bus error reply (Linux)."""
          if sys.platform == "linux":
              from jeepney.wrappers import DBusErrorResponse
              from secretstorage.exceptions import SecretServiceNotAvailableException

              reply = DBusErrorResponse.__new__(DBusErrorResponse)
              reply.name = reply_name
              reply.data = ()
              error = SecretServiceNotAvailableException("x")
              error.__cause__ = reply
              return error
          raise AssertionError("the Secret Service is on Linux only")


      def test_no_secret_service_on_the_bus_is_absent(monkeypatch: pytest.MonkeyPatch) -> None:
          if sys.platform == "linux":
              error = _unavailable_after("org.freedesktop.DBus.Error.ServiceUnknown")
              assert _state_when_the_service_raises(monkeypatch, error) is KeyStoreState.ABSENT
          else:
              assert sys.platform == "win32"


      @pytest.mark.parametrize(
          "reply_name",
          ["org.freedesktop.DBus.Error.NoReply", "org.freedesktop.DBus.Error.Spawn.ExecFailed"],
      )
      def test_a_service_that_fails_is_not_absent(
          monkeypatch: pytest.MonkeyPatch, reply_name: str
      ) -> None:
          if sys.platform == "linux":
              error = _unavailable_after(reply_name)
              assert _state_when_the_service_raises(monkeypatch, error) == "failed"
          else:
              assert sys.platform == "win32"


      def test_closed_create_window_is_locked(monkeypatch: pytest.MonkeyPatch) -> None:
          if sys.platform == "linux":
              from secretstorage.exceptions import PromptDismissedException

              error = PromptDismissedException("Prompt dismissed.")
              assert _state_when_the_service_raises(monkeypatch, error) is KeyStoreState.LOCKED
          else:
              assert sys.platform == "win32"


      def test_other_dbus_error_is_failed() -> None:
          if sys.platform == "linux":
              from jeepney.wrappers import DBusErrorResponse

              reply = DBusErrorResponse.__new__(DBusErrorResponse)
              reply.name = "org.freedesktop.DBus.Error.AccessDenied"
              reply.data = ()
              store = KeyringSecretStore(backend=_RaisingBackend(reply))
              with pytest.raises(SecretStoreUnavailableError) as raised:
                  store.get_secret(PROVIDER_ID)
              assert raised.value.context == {"provider_id": PROVIDER_ID, "reason": "failed"}
          else:
              assert sys.platform == "win32"
      ```

    - In `tests/test_real_keyring.py`, add `from clause_tracer.core import KeyStoreState` after the adapter import, and add this before `test_real_store_holds_the_largest_secret`. Do not run it on the owner's computer; the CI steps run it.

      ```python
      def test_real_store_state_is_ready(
          real_store: tuple[KeyringSecretStore, str],
      ) -> None:
          store, _prefix = real_store
          assert store.state() is KeyStoreState.READY
      ```

  - **Done when:** the tests pass, and `scripts/check.sh` exits 0. After the push, both GitHub jobs and both real-password-store steps are green.
  - **Rules:** I3, I5, T13; Spec 8.3; ADR 0006; N13a.
  - **Depends on:** S6-M2-T6.

- [x] **S6-M2-T8: Refuse a damaged or newer key-source file (review of 4 Dec 2026)**
  - **Build:** In `src/clause_tracer/core/key_records.py`:
    - Change the errors import to `from clause_tracer.core.errors import SchemaTooNewError, StorageCorruptError`.
    - Before `_RECORD_KEYS`, add the limits (owner, 4 Dec 2026):

      ```python
      _KNOWN_VERSION: Final = 1
      _MIN_MEMORY_COST_KIB: Final = 65_536
      _MAX_MEMORY_COST_KIB: Final = 1_048_576
      _MIN_ITERATIONS: Final = 3
      _MAX_ITERATIONS: Final = 10
      _LANES: Final = 4
      ```

    - Replace `PassphraseWrap.__post_init__` with:

      ```python
      def __post_init__(self) -> None:
          if len(self.salt) != 16:
              raise ValueError("the salt is 16 bytes")
          if len(self.wrapped_key) != 40:
              raise ValueError("a wrapped master key is 40 bytes")
          memory_is_allowed = _MIN_MEMORY_COST_KIB <= self.memory_cost_kib <= _MAX_MEMORY_COST_KIB
          if not memory_is_allowed:
              raise ValueError("the memory cost is outside 65,536 to 1,048,576 KiB")
          iterations_are_allowed = _MIN_ITERATIONS <= self.iterations <= _MAX_ITERATIONS
          if not iterations_are_allowed:
              raise ValueError("the iterations are outside 3 to 10")
          if self.lanes != _LANES:
              raise ValueError("the lanes are not 4")
      ```

    - Replace `KeySourceRecord.__post_init__` with:

      ```python
      def __post_init__(self) -> None:
          has_wrap = self.passphrase_wrap is not None
          wrap_is_missing = self.source is KeySource.PASSPHRASE and not has_wrap
          if wrap_is_missing:
              raise ValueError("a passphrase source needs its wrapped key")
          wrap_is_unexpected = self.source is KeySource.SYSTEM_KEY_STORE and has_wrap
          if wrap_is_unexpected:
              raise ValueError("a key store source has no wrapped key")
      ```

    - Replace `key_source_from_bytes` and `_parse` with these. `SchemaTooNewError` is not a `ValueError`, so it passes out as it is; do not add it to the `except` list.

      ```python
      def key_source_from_bytes(data: bytes) -> KeySourceRecord:
          """Read the record back, or raise StorageCorruptError or SchemaTooNewError."""
          try:
              return _parse(data)
          except (
              binascii.Error,
              json.JSONDecodeError,
              RecursionError,
              TypeError,
              UnicodeDecodeError,
              ValueError,
          ) as error:
              raise StorageCorruptError({"part": "key_source"}) from error


      def _parse(data: bytes) -> KeySourceRecord:
          parsed = json.loads(
              data.decode("utf-8"),
              object_pairs_hook=_no_repeated_keys,
              parse_constant=_reject_constant,
          )
          record = _object(parsed)
          _check_version(record)
          _check_keys(record, _RECORD_KEYS)
          raw_wrap = record["passphrase_wrap"]
          wrap: PassphraseWrap | None = None
          if raw_wrap is not None:
              wrap_object = _object(raw_wrap)
              _check_version(wrap_object)
              _check_keys(wrap_object, _WRAP_KEYS)
              wrap = PassphraseWrap(
                  schema_version=_int(wrap_object, "schema_version"),
                  derivation=KeyDerivation(_text(wrap_object, "derivation")),
                  memory_cost_kib=_int(wrap_object, "memory_cost_kib"),
                  iterations=_int(wrap_object, "iterations"),
                  lanes=_int(wrap_object, "lanes"),
                  salt=_bytes(wrap_object, "salt"),
                  wrapped_key=_bytes(wrap_object, "wrapped_key"),
              )
          return KeySourceRecord(
              schema_version=_int(record, "schema_version"),
              source=KeySource(_text(record, "source")),
              passphrase_wrap=wrap,
          )
      ```

    - Before `_check_keys`, add:

      ```python
      def _check_version(value: dict[str, object]) -> None:
          """Refuse a version this code does not know, before the keys are checked."""
          if "schema_version" not in value:
              raise ValueError("a key source object has no schema_version")
          found = _int(value, "schema_version")
          if found > _KNOWN_VERSION:
              raise SchemaTooNewError({"part": "key_source", "found": found, "known": _KNOWN_VERSION})
          if found < _KNOWN_VERSION:
              raise ValueError("the schema version is below 1")
      ```

    - `src/clause_tracer/core/README.md`: in the `key_source_from_bytes` row, change "bad base64, or a shape check that raises `ValueError`" to "bad base64, nesting too deep to read, a `schema_version` below 1, or a shape check that raises `ValueError`. Raises `SchemaTooNewError({"part": "key_source", "found": n, "known": 1})` for a `schema_version` above 1 in either object, checked before the keys". In the `PassphraseWrap` row, add at the end of its last cell ". `memory_cost_kib` 65,536 to 1,048,576, `iterations` 3 to 10, `lanes` 4".
  - **Files:** `src/clause_tracer/core/key_records.py`, `src/clause_tracer/core/tests/test_key_records.py`, `src/clause_tracer/core/README.md`.
  - **Tests first:** in `test_key_records.py`, add `SchemaTooNewError,` to the `clause_tracer.core` import, before `StorageCorruptError,`, and add this at the end of the file. Run it and see failures before the code change.

      ```python
      @pytest.mark.parametrize(
          ("changes", "message"),
          [
              ({"memory_cost_kib": 65_535}, "the memory cost is outside"),
              ({"memory_cost_kib": 1_048_577}, "the memory cost is outside"),
              ({"iterations": 2}, "the iterations are outside"),
              ({"iterations": 11}, "the iterations are outside"),
              ({"lanes": 3}, "the lanes are not 4"),
              ({"lanes": 5}, "the lanes are not 4"),
          ],
      )
      def test_settings_outside_the_limits_are_refused(changes: dict[str, int], message: str) -> None:
          with pytest.raises(ValueError, match=message):
              _wrap(**changes)


      def test_settings_at_the_largest_limits_are_accepted() -> None:
          wrap = _wrap(memory_cost_kib=1_048_576, iterations=10)
          assert wrap.iterations == 10


      def test_setting_outside_the_limits_in_bytes_is_damaged() -> None:
          _refused(
              _corrupt(key_source_to_bytes(_passphrase_record()), b'"iterations":3', b'"iterations":-1')
          )


      def _too_new(data: bytes) -> None:
          with pytest.raises(SchemaTooNewError) as raised:
              key_source_from_bytes(data)
          assert raised.value.context == {"part": "key_source", "found": 2, "known": 1}


      _RECORD_VERSION = b'"schema_version":1,"source"'
      _WRAP_VERSION = b'"salt":"ZGVmZ2hpamtsbW5vcHFycw==","schema_version":1'


      def test_newer_record_with_a_new_key_is_too_new() -> None:
          data = _corrupt(
              key_source_to_bytes(_passphrase_record()),
              _RECORD_VERSION,
              b'"schema_version":2,"added":0,"source"',
          )
          _too_new(data)


      def test_newer_wrap_with_a_new_key_is_too_new() -> None:
          data = _corrupt(
              key_source_to_bytes(_passphrase_record()),
              _WRAP_VERSION,
              b'"salt":"ZGVmZ2hpamtsbW5vcHFycw==","schema_version":2,"added":0',
          )
          _too_new(data)


      @pytest.mark.parametrize("version", [b"0", b"true", b'"1"'])
      def test_version_below_1_or_not_an_int_is_damaged(version: bytes) -> None:
          _refused(
              _corrupt(
                  key_source_to_bytes(_passphrase_record()),
                  _RECORD_VERSION,
                  b'"schema_version":' + version + b',"source"',
              )
          )


      def test_deeply_nested_bytes_are_damaged() -> None:
          _refused(b"[" * 200_000)
      ```

  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** D6, I5, I7, T13; AGENTS.md (named conditions); owner, 4 Dec 2026.
  - **Depends on:** S6-M2-T7.

- [x] **S6-M2-T9: The run-alone command checks its results, and the port names the size limit (review of 4 Dec 2026)**
  - **Build:** In `src/clause_tracer/adapters/keyring/__main__.py`, replace `main` with:

      ```python
      def main() -> int:
          """Show the pinned backend and the key and secret paths, with no real key."""
          backend = pinned_backend()
          backend_name = f"{type(backend).__module__}.{type(backend).__qualname__}"
          print(f"pinned backend on this system: {backend_name}")
          wrap = wrap_master_key(SAMPLE_MASTER_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT)
          unwrapped = unwrap_master_key(wrap, SAMPLE_PASSPHRASE)
          unwrapped_matches = unwrapped == SAMPLE_MASTER_KEY
          unwrapped_note = "matches" if unwrapped_matches else "does not match"
          print(
              f"master key: {len(SAMPLE_MASTER_KEY)} bytes; "
              f"wrapped: {len(wrap.wrapped_key)} bytes; unwrapped: {unwrapped_note}"
          )
          store = KeyringSecretStore(backend=InMemoryPasswordBackend())
          store.put_secret(SAMPLE_PROVIDER_ID, SAMPLE_SECRET)
          stored = store.get_secret(SAMPLE_PROVIDER_ID)
          store.delete_secret(SAMPLE_PROVIDER_ID)
          was_deleted = store.get_secret(SAMPLE_PROVIDER_ID) is None
          store_works = stored == SAMPLE_SECRET and was_deleted
          store_note = "work" if store_works else "do not work"
          print(f"in-memory key store: put, get and delete {store_note}")
          all_passed = unwrapped_matches and store_works
          return 0 if all_passed else 1
      ```

    - In `src/clause_tracer/core/ports.py`, the docstring of `SecretStore.put_secret` reads, from `Input:` on:

      ```text
              Input: the provider id, and the secret to store.
              Output: None.
              Raises: SecretStoreUnavailableError when the store cannot be reached.
              The keyring adapter also raises ValueError, before it stores anything,
              for a secret longer than 2,560 bytes as UTF-16.
              Side effects: the stored secret is replaced, encrypted (ADR 0006, ADR 0015).
      ```

  - **Files:** `src/clause_tracer/adapters/keyring/__main__.py`, `src/clause_tracer/core/ports.py`, `src/clause_tracer/adapters/tests/test_keyring_main.py`.
  - **Tests first:** in `test_keyring_main.py`, add `from clause_tracer.adapters.keyring import InMemoryPasswordBackend` before the `__main__` import, and add this at the end of the file. It fails before the code change.

      ```python
      def test_main_returns_one_when_the_store_does_not_work(
          capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
      ) -> None:
          monkeypatch.setattr(InMemoryPasswordBackend, "get_password", lambda *_: None)
          assert main() == 1
          assert capsys.readouterr().out.splitlines()[-1] == (
              "in-memory key store: put, get and delete do not work"
          )
      ```

  - **Done when:** the test passes, `.venv/bin/uv run python -m clause_tracer.adapters.keyring` prints the same three lines as before and exits 0, and `scripts/check.sh` exits 0.
  - **Rules:** S1, S3, T13.
  - **Depends on:** S6-M2-T8.

- [x] **S6-M2-T10: A passphrase that is not valid text is refused cleanly (owner, 4 Dec 2026)**
  - **Build:** In `src/clause_tracer/adapters/keyring/master_key.py`, replace `_passphrase_bytes` with the code below. The check comes before the encode, so no error object ever holds the passphrase.

      ```python
      def _passphrase_bytes(passphrase: str) -> bytes:
          holds_a_surrogate = re.search(r"[\ud800-\udfff]", passphrase) is not None
          if holds_a_surrogate:
              raise ValueError("the passphrase is not valid text")
          return unicodedata.normalize("NFC", passphrase).encode("utf-8")
      ```

    - `src/clause_tracer/adapters/keyring/README.md`, "Errors": change "`ValueError(\"the passphrase is empty\")` and" to "`ValueError(\"the passphrase is empty\")`, `ValueError(\"the passphrase is not valid text\")` and".
  - **Files:** `src/clause_tracer/adapters/keyring/master_key.py`, `src/clause_tracer/adapters/tests/test_keyring_master_key.py`, `src/clause_tracer/adapters/keyring/README.md`.
  - **Tests first:** in `test_keyring_master_key.py`, add this at the end of the file. It fails before the code change.

      ```python
      def test_passphrase_that_is_not_valid_text_is_refused() -> None:
          wrap = wrap_master_key(SAMPLE_KEY, SAMPLE_PASSPHRASE, SAMPLE_SALT)
          with pytest.raises(ValueError, match="the passphrase is not valid text") as raised:
              wrap_master_key(SAMPLE_KEY, "bad\udcff", SAMPLE_SALT)
          assert type(raised.value) is ValueError
          assert raised.value.__context__ is None
          with pytest.raises(ValueError, match="the passphrase is not valid text"):
              unwrap_master_key(wrap, "bad\udcff")
      ```

  - **Done when:** the test passes, and `scripts/check.sh` exits 0.
  - **Rules:** I5, T13; Spec 8.3.
  - **Depends on:** S6-M2-T9.

### M3: The encrypted store

When this milestone is done, the `ReviewStore` contract suite passes against the real `sqlcipher3` store in a temporary folder on both CI runners; the `SecretStore` contract suite passes against the store-backed secret store; and the encryption-at-rest, delete and pragma tests pass.

**What this milestone decides** (the owner approved it on 3 Dec 2026, with open questions 4 and 5):

- The storage adapter takes the raw 32-byte master key. It never imports `adapters/keyring` and never asks for a passphrase: `cli` gets the master key and passes it in (milestone 5). So the "never switch silently" flow is tested in milestone 5; this milestone gives it the files to check.
- Two files sit in the data folder: `reviews.db` (the SQLCipher file) and `key-source.json` (the bytes of `key_source_to_bytes`, open question 2). Making a store writes `key-source.json` first, then `reviews.db`. Opening a store with no `key-source.json` is `StorageCorruptError`; the adapter never writes a new one beside an existing database.
- Two keys come from the master key with HKDF-SHA256: one opens the SQLCipher file, the other wraps the review keys (open question 5).
- Each review has its own random 32-byte key, wrapped by the second key with AES key wrap. Everything that belongs to one review is sealed with that key: its row, its AI, raw and derived records, and its position checks (open question 4). Only ids, kinds, step names, cache keys, request hashes and schema versions stay as plain columns, inside the encrypted file. Changed 4 Dec 2026: each review's status and date of last change are also plain columns (S6-M3-T12).
- A sealed blob is a random 12-byte nonce followed by the AES-GCM output. The associated data is the compact JSON list `[table, review_id, item_id, schema_version]`, encoded UTF-8, so an id that contains `|` cannot make two places look alike (system design 5.2 names `review_id | record_id | schema_version`; the table name is added so a blob cannot move between tables).
- Every stored shape is the canonical JSON of `core`'s `to_plain` form. Reading one back rebuilds it with Pydantic, writes it again, and compares the bytes: any difference is `StorageCorruptError`. That one check covers the `__type__` names at every level (Q-A6), the union of the three rule kinds, dropped keys and loose type changes.
- Deleting a review removes its key row and all its rows in one transaction, then truncates the write-ahead log. At open, rows whose review has no key row are removed.
- Migrations are numbered from 1; `PRAGMA user_version` holds the last one applied. Before a migration of an existing file, the file is copied to `reviews.db.backup-v<n>`, where `<n>` is the version before the migration. A brand-new file gets no backup.
- The store-backed `SecretStore` keeps API keys in a `secrets` table inside the encrypted file (N13 b). It is "unavailable" when its database is closed, with the reason `"failed"`.

**Shared names used by every task below.** `SAMPLE_KEY = bytes(range(32))`; `NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)`; `KEY_SOURCE = KeySourceRecord(schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None)`; `CANARY = "Kestrel7Canary"`. These are invented test values (AGENTS.md). Each test file that uses one of them defines it at its top, with exactly this value.

**Facts this milestone rests on** (section 4 gives the sources):

- `sqlcipher3` 0.6.5 bundles SQLCipher 4.20.0 community and OpenSSL 3.6.0. It ships no type hints.
- `PRAGMA key = "x'<64 hex digits>'"` takes the 32 bytes as the key with no key derivation, and returns the row `('ok',)`. A wrong key, or no key, raises `sqlcipher3.DatabaseError("file is not a database")` at the first read.
- `PRAGMA cipher_log_level = NONE` works before and after `PRAGMA key`; this plan sets it first.
- Read-back values: `journal_mode` gives `'wal'`, `temp_store` gives `2` (setting it returns no row), `secure_delete` gives `1`, `journal_size_limit` gives `0`, and `cipher_memory_security` gives the **string** `'0'`.
- A use after `close()` raises `sqlcipher3.ProgrammingError`; a repeated primary key raises `sqlcipher3.IntegrityError`; both are subclasses of `sqlcipher3.Error`.
- A plain Pydantic `TypeAdapter` reads a base64 text into `bytes` as its UTF-8 bytes, which is wrong. A `BaseModel` box with `val_json_bytes="base64"` reads it correctly, and the setting reaches the standard dataclasses inside it. `TypeAdapter(dataclass, config=...)` raises `PydanticUserError` (`type-adapter-config-unused`).
- AES-GCM (`cryptography`): `AESGCM(key).encrypt(nonce, data, associated_data)` returns the ciphertext with a 16-byte tag at the end; `decrypt` raises `cryptography.exceptions.InvalidTag` for a wrong key, nonce, associated data or a changed byte. HKDF: `HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=...)`; `salt=None` uses a zero salt, which suits a key that is already random (Context7, 3 Dec 2026).

- [x] **S6-M3-T1: The `sqlcipher3` package, its licence and the notices file (Q-B10, N2)**
  - **Build:**
    - Run `.venv/bin/uv add sqlcipher3==0.6.5`. The lock resolves (checked 3 Dec 2026 on a copy of `pyproject.toml` and `uv.lock`: 42 packages).
    - In `pyproject.toml`, add a mypy override after the `lxml` one: `module = ["sqlcipher3", "sqlcipher3.*"]`, `ignore_missing_imports = true`. Every value read from `sqlcipher3` is then `Any`: convert each one where it is read (`int(row[0])`, `str(row[0])`, `bytes(row[0])`), so mypy strict passes without `cast`.
    - In `scripts/check_licences.py`:
      - Add `"sqlcipher3": "Zlib"` to `NAMED_EXCEPTIONS`.
      - Add `LICENCE_FILE_SHA256: Final[Mapping[str, str]] = {"sqlcipher3": "fa23cf250126548e90008fe92de4ee76d485bfbb3592f5be8aa731775892a960"}`, with the comment "SHA-256 of the package's LICENSE file, line endings normalised to LF (the zlib licence; read from the 0.6.5 wheel, 3 Dec 2026)".
      - Add `def _licence_file_matches(name: str) -> bool`: for each value of `distribution.metadata.get_all("License-File")`, read `distribution.read_text(f"licenses/{value}")`; when that text is not `None`, replace `"\r\n"` with `"\n"`, encode UTF-8, and return true if its SHA-256 hex digest equals `LICENCE_FILE_SHA256[name]`. Return false otherwise.
      - In `licence_text`, just before `return "unknown"`: when `name in LICENCE_FILE_SHA256 and _licence_file_matches(name)`, return `NAMED_EXCEPTIONS[name]`. So a changed LICENSE file gives "unknown" and fails.
      - Add to the module docstring: "A package that declares no licence may be named with the SHA-256 of its licence file."
    - Create `THIRD_PARTY_NOTICES.md` at the repo root. Its text: a heading `# Third-party notices`, the line "Clause Tracer ships these components inside the `sqlcipher3` package. Their licences ask that these texts travel with the app.", then two sections, each holding the full licence text in a fenced `text` block, copied byte for byte:
      - `## SQLCipher 4.20.0 community (BSD-3-Clause)`: the output of `gh api 'repos/sqlcipher/sqlcipher/contents/LICENSE.md?ref=v4.20.0' --jq .content | base64 -d`.
      - `## OpenSSL 3.6.0 (Apache-2.0)`: the output of `gh api 'repos/openssl/openssl/contents/LICENSE.txt?ref=openssl-3.6.0' --jq .content | base64 -d`. The OpenSSL 3.6.0 source has no NOTICE file (read 3 Dec 2026), so Apache-2.0 section 4(d) asks for nothing more.
    - In `README.md`, section "License", add one line after the first paragraph, exactly: `The licences of bundled third-party components are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).`
  - **Files:** `pyproject.toml`, `uv.lock`, `scripts/check_licences.py`, `tests/test_check_licences.py`, `THIRD_PARTY_NOTICES.md` (new), `README.md`, `scripts/README.md` (the `check_licences.py` row: add "or names it by the SHA-256 of its licence file").
  - **Tests first:** in `tests/test_check_licences.py`, a helper `_fake_with_licence_file(text: str | None)` that builds a fake distribution whose `metadata` is a `Message` with one `License-File: LICENSE` header and whose `read_text(path)` returns `text` for `"licenses/LICENSE"` and `None` otherwise (the same monkeypatch of `licences.importlib.metadata.distribution` as `test_licence_text_reads_a_classifier`). The zlib text is read from the installed package in the test: `importlib.metadata.distribution("sqlcipher3").read_text("licenses/LICENSE")`. Tests: `test_sqlcipher3_licence_file_is_zlib` (the real installed package: `licence_text("sqlcipher3") == "Zlib"` and `is_allowed("sqlcipher3", "Zlib")`); `test_crlf_licence_file_still_matches` (the zlib text with `"\n"` replaced by `"\r\n"` gives `"Zlib"`); `test_changed_licence_file_is_unknown` (the zlib text plus `"Extra term.\n"` gives `"unknown"`); `test_missing_licence_file_is_unknown` (`None` gives `"unknown"`); `test_hash_applies_only_to_named_packages` (the zlib text under the name `"other"` gives `"unknown"`).
  - **Done when:** `.venv/bin/uv run python scripts/check_licences.py` prints `licences: ok (<n> packages)`; `.venv/bin/uv run python -c "import sqlcipher3; print(sqlcipher3.sqlite_version)"` runs; `scripts/check.sh` exits 0. On the pull request, the licence check passes on Windows too (the same hash after LF normalising).
  - **Rules:** [testing strategy 8](../testing-strategy.md#8-privacy-and-security-tests) (Dependencies); ADR 0006, ADR 0007; Q-B10, N2, O-107.
  - **Depends on:** None.

- [x] **S6-M3-T2: The canonical JSON bytes in `core`**
  - **Build:** This changes stage 1 code. In `src/clause_tracer/core/request_hash.py`:
    - Add `def canonical_json_bytes(value: object) -> bytes`: `json.dumps(to_plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")`. Docstring: "The one serialised form of a shape: what the store saves and what the request hash reads."
    - Add `def request_json_bytes(request: AiRequest) -> bytes`, which returns `canonical_json_bytes(request)`.
    - Change `request_sha256` to `return hashlib.sha256(request_json_bytes(request)).hexdigest()`, and its docstring to "Hash the exact request: sha256 of `request_json_bytes`." The hash value does not change.
    - Export `canonical_json_bytes` and `request_json_bytes` from `clause_tracer.core`.
  - **Files:** `src/clause_tracer/core/request_hash.py`, `src/clause_tracer/core/__init__.py`, `src/clause_tracer/core/tests/test_request_hash.py`, `src/clause_tracer/core/README.md` ("Functions": the two names).
  - **Tests first:** before the change, run `.venv/bin/uv run python -c "from clause_tracer.core import request_sha256; from clause_tracer.core.tests.shapes_for_tests import make_request; print(request_sha256(make_request()))"` and write the printed value into `test_hash_of_the_fixed_request_is_unchanged` as a literal. Tests: that test; `test_hash_reads_the_request_bytes` (`request_sha256(r) == hashlib.sha256(request_json_bytes(r)).hexdigest()` for `r = make_request()`); `test_canonical_bytes_sort_keys_and_keep_unicode` (`canonical_json_bytes({"b": "é", "a": 1}) == '{"a":1,"b":"é"}'.encode("utf-8")`); `test_canonical_bytes_refuse_nan` (`canonical_json_bytes(float("nan"))` raises `ValueError`).
  - **Done when:** every existing test of `test_request_hash.py` passes unchanged, the four new tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** D5, D8, T1, S3; Q-A6.
  - **Depends on:** None.

- [x] **S6-M3-T3: Reading stored JSON back (Q-A6)**
  - **Build:** Create `src/clause_tracer/adapters/storage/codec.py`:
    - `class _Box[T](BaseModel)` with `model_config = ConfigDict(val_json_bytes="base64")` and one field `value: T`. Pydantic lives here, never in `core` (O-44).
    - `def encode(value: object) -> bytes`: returns `canonical_json_bytes(value)`.
    - `def decode[T](data: bytes, shape: type[T], *, part: str) -> T`. Steps: `plain = json.loads(data.decode("utf-8"))`; `stripped = _strip_type_names(plain)`; `value = cast(T, _Box[shape].model_validate({"value": stripped}).value)` (write the line exactly as `_Box[shape].model_validate({"value": stripped})  # type: ignore[valid-type]`; mypy strict passes with it, checked 3 Dec 2026); then when `encode(value) != data`, raise `StorageCorruptError({"part": part})`. Catch `UnicodeDecodeError`, `ValueError`, `TypeError` and `pydantic.ValidationError` from these steps and raise `StorageCorruptError({"part": part}) from None`; the context never holds stored text.
    - `def _strip_type_names(plain: object) -> object`: a dict loses its `"__type__"` key and each value is stripped; a list has each item stripped; anything else is returned as it is.
    - `def decode_ai_record(data: bytes, input_classes: Mapping[str, type[StepInputs]]) -> AiRecord`. Steps: parse as in `decode`; take `step = plain["request"]["step"]`; when `step` is not a key of `input_classes`, raise `StorageCorruptError({"part": "ai_record", "step": step})`; move `plain["request"]["inputs"]` aside and put `{}` in its place; validate the record and the inputs, each through `_Box` as above; `record = dataclasses.replace(record, request=dataclasses.replace(record.request, inputs=inputs))`; then the same byte comparison with `part="ai_record"`, and also raise `StorageCorruptError({"part": "ai_record"})` when `request_sha256(record.request) != record.request_sha256`. A missing key or a wrong type while reading `plain` is the same error.
  - **Files:** `src/clause_tracer/adapters/storage/codec.py`, `src/clause_tracer/adapters/tests/test_storage_codec.py` (new).
  - **Tests first:** in `test_storage_codec.py`, with a test-only `@dataclass(frozen=True, slots=True, kw_only=True) class _BytesInputs(StepInputs)` holding `text: str`, `blob: bytes` and `limit: Decimal`:
    - `test_ai_record_round_trips` (`make_record("rec-1", "review-1", NOW)` with its reply's `raw_body` replaced by `b'{"x":1}\xff'`: `decode_ai_record(encode(r), {"echo": EchoInputs}) == r`);
    - `test_step_inputs_keep_their_class` (a record whose request has `step="split"` and `inputs=_BytesInputs(text="Payé", blob=b"\x00\xff", limit=Decimal("0.0042"))`: the read-back `inputs` is a `_BytesInputs` equal to the original; this is the stage 1 finding F-30, now closed);
    - `test_read_back_request_has_the_same_hash` (**promise test**, Q-A6: `request_sha256(read_back.request) == original.request_sha256`);
    - `test_record_holds_the_exact_request_bytes` (**promise test**, Q-A6: `request_json_bytes(r.request) in encode(r)` for `r = make_record("rec-1", "review-1", NOW)`; the nested request is written exactly as the hashed form);
    - `test_unknown_step_is_corrupt` (`{}` as `input_classes`: `StorageCorruptError`, `context == {"part": "ai_record", "step": "echo"}`);
    - `test_playbook_with_every_rule_kind_round_trips` (a `Playbook` with one position of each of `NumberRule`, `YesNoRule` and `WordsRule`: `decode(encode(p), Playbook, part="playbook") == p`);
    - `test_each_core_store_shape_round_trips` (one each of `ReviewRow`, `RawRecord`, `DerivedRecord`, `PositionCheck` with a note, `AutoDeletePolicy`, from the builders of S6-M1-T9 to T13);
    - `test_wrong_type_name_is_corrupt` (take the encoded playbook of the rule test and replace `b'"__type__":"NumberRule"'` with `b'"__type__":"WordsRule"'`: `decode` raises `StorageCorruptError`, `context == {"part": "playbook"}`);
    - `test_extra_key_is_corrupt` (insert `"extra":1,` after the first `{`: corrupt);
    - `test_bytes_are_read_as_base64` (positive control for the box: a `RawRecord` with `payload=b"\x00\xff"` reads back with `payload == b"\x00\xff"`);
    - `test_not_json_is_corrupt` (`b"\xff"` and `b"{"`);
    - `test_corrupt_error_holds_no_stored_text` (a `RawRecord` with `payload=CANARY.encode()`, its bytes cut short by one: the raised error's `context` and `str(error)` hold no `CANARY`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** D4, I9, I7, T1; [system design 3.4](../system-design.md#34-core-shapes-for-stage-1) (Pydantic at the edge); Q-A6, O-44, O-76, F-30.
  - **Depends on:** S6-M3-T2; milestone 1 (the store shapes).

- [x] **S6-M3-T4: Keys and sealed blobs (open questions 4 and 5)**
  - **Build:** Create `src/clause_tracer/adapters/storage/crypto.py`:
    - `PAGE_KEY_INFO: Final = b"clause-tracer/sqlcipher-page-key/v1"` and `WRAP_KEY_INFO: Final = b"clause-tracer/review-key-wrap/v1"`.
    - `def derive_keys(master_key: bytes) -> tuple[bytes, bytes]`: raises `ValueError("the master key is 32 bytes")` when `len(master_key) != 32`; returns `(page_key, wrap_key)`, each `HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=<info>).derive(master_key)` with the two infos above (a new `HKDF` object for each; one object derives once).
    - `def new_review_key() -> bytes`: `AESGCM.generate_key(bit_length=256)`.
    - `def wrap_review_key(wrap_key: bytes, review_key: bytes) -> bytes`: `aes_key_wrap(wrap_key, review_key)` (40 bytes).
    - `def unwrap_review_key(wrap_key: bytes, wrapped: bytes) -> bytes`: `aes_key_unwrap(wrap_key, wrapped)`; `InvalidUnwrap` becomes `StorageCorruptError({"part": "review_key"}) from None`.
    - `def associated_data(table: str, review_id: ReviewId, item_id: str, schema_version: int) -> bytes`: `json.dumps([table, review_id, item_id, schema_version], separators=(",", ":"), ensure_ascii=False).encode("utf-8")`.
    - `def seal(review_key: bytes, aad: bytes, plaintext: bytes) -> bytes`: `nonce = os.urandom(12)`; returns `nonce + AESGCM(review_key).encrypt(nonce, plaintext, aad)`.
    - `def open_sealed(review_key: bytes, aad: bytes, blob: bytes) -> bytes`: `AESGCM(review_key).decrypt(blob[:12], blob[12:], aad)`; `InvalidTag`, and a blob shorter than 28 bytes, become `StorageCorruptError({"part": "blob"}) from None`.
  - **Files:** `src/clause_tracer/adapters/storage/crypto.py`, `src/clause_tracer/adapters/tests/test_storage_crypto.py` (new).
  - **Tests first:** `test_derive_keys_gives_two_different_keys` (both 32 bytes, not equal, neither equal to `SAMPLE_KEY`, and the same on a second call); `test_short_master_key_raises` (`bytes(31)`); `test_review_key_wraps_and_unwraps` (40 bytes wrapped; unwraps equal); `test_wrong_wrap_key_is_corrupt` (`context == {"part": "review_key"}`); `test_sealed_blob_opens` (round trip; the blob is 12 + 16 + `len(plaintext)` bytes, and holds no `CANARY` when the plaintext is `CANARY.encode()`); `test_two_seals_differ` (same key, same plaintext: different blobs); `test_each_part_of_the_associated_data_is_checked` (seal with `associated_data("records", ReviewId("review-1"), "rec-1", 1)`; opening with each of `"position_checks"` for the table, `"review-2"`, `"rec-2"` and `2` in turn raises `StorageCorruptError`, `context == {"part": "blob"}`); `test_ids_with_a_bar_do_not_collide` (`associated_data("records", ReviewId("a|b"), "c", 1) != associated_data("records", ReviewId("a"), "b|c", 1)`); `test_changed_byte_is_corrupt` (flip the last byte); `test_short_blob_is_corrupt` (`bytes(27)`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I7, T1; ADR 0006; [system design 5.2](../system-design.md#52-where-it-is-stored); O-02, O-03, O-21; open questions 4 and 5.
  - **Depends on:** S6-M3-T1.

- [x] **S6-M3-T5: The database file, its pragmas and migrations**
  - **Build:**
    - Create `src/clause_tracer/adapters/storage/migrations.py` with `MIGRATIONS: Final[tuple[str, ...]]`, holding one entry, the SQL script of version 1, exactly:
      ```sql
      CREATE TABLE review_keys (review_id TEXT PRIMARY KEY, wrapped_key BLOB NOT NULL) STRICT;
      CREATE TABLE reviews (review_id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL, blob BLOB NOT NULL) STRICT;
      CREATE TABLE records (seq INTEGER PRIMARY KEY, record_id TEXT NOT NULL UNIQUE, review_id TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('ai', 'raw', 'derived')), raw_kind TEXT, step TEXT, cache_key TEXT, request_sha256 TEXT, schema_version INTEGER NOT NULL, blob BLOB NOT NULL) STRICT;
      CREATE INDEX records_by_review ON records (review_id, kind, seq);
      CREATE UNIQUE INDEX derived_cache_key ON records (review_id, cache_key) WHERE kind = 'derived';
      CREATE TABLE position_checks (review_id TEXT NOT NULL, position_id TEXT NOT NULL, schema_version INTEGER NOT NULL, blob BLOB NOT NULL, PRIMARY KEY (review_id, position_id)) STRICT;
      CREATE TABLE playbooks (playbook_id TEXT PRIMARY KEY, json BLOB NOT NULL) STRICT;
      CREATE TABLE auto_delete_policy (slot INTEGER PRIMARY KEY CHECK (slot = 1), json BLOB NOT NULL) STRICT;
      CREATE TABLE secrets (provider_id TEXT PRIMARY KEY, secret TEXT NOT NULL) STRICT;
      ```
      From the first merge, a migration is only ever added at the end, never changed (D7; S6-M3-T12).
    - Create `src/clause_tracer/adapters/storage/database.py`:
      - `DATABASE_FILE: Final = "reviews.db"`, `KEY_SOURCE_FILE: Final = "key-source.json"`.
      - `def read_key_source(folder: Path) -> KeySourceRecord | None`: `None` when `folder / KEY_SOURCE_FILE` does not exist; otherwise `key_source_from_bytes` of its bytes (which raises `StorageCorruptError({"part": "key_source"})` for bad bytes, and `SchemaTooNewError` for a newer format, S6-M2-T8).
      - `class Database` with `path: Path` (the database file) and `wrap_key: bytes`, built only by the two functions below. Methods: `def execute(self, sql: str, parameters: Sequence[object] = ()) -> list[tuple[Any, ...]]` (runs one statement and returns `fetchall()`); `@contextmanager def transaction(self) -> Iterator[None]` (runs `BEGIN IMMEDIATE`, yields, runs `COMMIT`; on any exception runs `ROLLBACK` and raises it again); `def checkpoint(self) -> None` (runs `PRAGMA wal_checkpoint(TRUNCATE)`); `def close(self) -> None` (when open: `checkpoint()`, then closes the connection; a second call does nothing); `__enter__` returns `self`, and `__exit__` calls `close()`.
      - `def create_database(folder: Path, master_key: bytes, key_source: KeySourceRecord, *, migrations: Sequence[str] = MIGRATIONS) -> Database`. Raises `FileExistsError` when `folder / KEY_SOURCE_FILE` or `folder / DATABASE_FILE` exists (`cli` checks first; this is a fault). Writes `key_source_to_bytes(key_source)` to `key-source.json.tmp`, flushes, calls `os.fsync`, then `os.replace` to `key-source.json`. Then connects and migrates as below (version 0, so no backup). On any exception after `key-source.json` is written, it closes the connection when one is open, removes `key-source.json`, `reviews.db`, `reviews.db-wal` and `reviews.db-shm` where they exist, and raises the exception again, so a failed creation leaves no half store that can never be opened.
      - `def open_database(folder: Path, master_key: bytes, *, migrations: Sequence[str] = MIGRATIONS) -> Database`. Raises `StorageCorruptError({"part": "key_source"})` when `key-source.json` is missing and `StorageCorruptError({"part": "database"})` when `reviews.db` is missing. Then connects and migrates.
      - Connecting (`_connect`): `page_key, wrap_key = derive_keys(master_key)`; `connection = sqlcipher3.connect(str(path), isolation_level=None)`; then, in this order: `PRAGMA cipher_log_level = NONE`; `PRAGMA key = "x'<page_key.hex()>'"`; `SELECT count(*) FROM sqlite_master` (a `sqlcipher3.DatabaseError` here closes the connection and raises `StorageCorruptError({"part": "database"}) from None`); `PRAGMA journal_mode = WAL`; `PRAGMA temp_store = 2`; `PRAGMA secure_delete = ON`; `PRAGMA journal_size_limit = 0`. Never send `PRAGMA cipher_memory_security` (N4). The key string is never logged, never put in an error context, and never kept after the pragma runs.
      - Migrating (`_migrate`): `current = int(PRAGMA user_version)`. When `current > len(migrations)`, close and raise `SchemaTooNewError({"found": current, "known": len(migrations)})`, changing nothing. When `0 < current < len(migrations)`, run `checkpoint()` and copy the file with `shutil.copyfile` to `reviews.db.backup-v<current>` in the same folder, unless that file exists (then keep the older one). Then for each migration after `current`, in one transaction each: `executescript` is not used (it commits on its own); split the script on `";\n"`, run each part that is not empty after `strip()` with `execute`, then `PRAGMA user_version = <its number>`.
  - **Files:** `src/clause_tracer/adapters/storage/migrations.py`, `src/clause_tracer/adapters/storage/database.py`, `src/clause_tracer/adapters/tests/test_storage_database.py` (new).
  - **Tests first:** every test uses `tmp_path` and closes each `Database` it makes (`with`), so Windows can remove the folder.
    - `test_create_writes_the_key_source_then_the_database` (both files exist; `read_key_source(tmp_path) == KEY_SOURCE`; `key-source.json` holds exactly `key_source_to_bytes(KEY_SOURCE)`; no `.tmp` file is left);
    - `test_failed_create_leaves_no_files` (monkeypatch `clause_tracer.adapters.storage.database._migrate` to raise `RuntimeError`: `create_database` raises it, and `tmp_path` holds no file afterwards);
    - `test_create_refuses_an_existing_store` (a second `create_database` raises `FileExistsError`, and `key-source.json` is unchanged);
    - `test_open_reads_what_create_wrote` (a row put in `secrets` with `execute` inside `transaction()` is read back after close and `open_database`);
    - `test_open_without_key_source_is_corrupt` (delete `key-source.json`: `context == {"part": "key_source"}`); `test_open_without_database_is_corrupt` (`{"part": "database"}`);
    - `test_wrong_master_key_is_corrupt` (`open_database(tmp_path, bytes(32))`: `{"part": "database"}`);
    - `test_wrong_key_writes_nothing_to_stderr` (**ADR 0006 amendment**, O-69: `capfd`, not `capsys`, because SQLCipher writes from C to file descriptor 2; after the wrong-key open, `capfd.readouterr().err == ""`);
    - `test_pragmas_read_back` (**promise test**, "nothing readable is left in side files", O-61: `journal_mode` is `"wal"`, `temp_store` is `2`, `secure_delete` is `1`, `journal_size_limit` is `0`, `cipher_memory_security` is `"0"`);
    - `test_close_truncates_the_log` (after a write and `close()`, `reviews.db-wal` is missing or 0 bytes);
    - `test_new_store_is_at_the_last_version` (`user_version == len(MIGRATIONS)`, and no backup file exists);
    - `test_migration_makes_a_numbered_backup_first` (create with `migrations=MIGRATIONS`; write a `secrets` row; close; open with `migrations=(*MIGRATIONS, "CREATE TABLE extra (x TEXT) STRICT;\n")`: `reviews.db.backup-v1` exists, opens through `sqlcipher3` with `PRAGMA key` set to the raw form of `derive_keys(SAMPLE_KEY)[0]`, has `user_version == 1`, holds the row and has no `extra` table; the live file has `user_version == 2` and the `extra` table);
    - `test_existing_backup_is_kept` (a file `reviews.db.backup-v1` holding `b"older"` is unchanged after that migration);
    - `test_newer_schema_is_refused` (set `user_version = 99` by hand; `open_database` raises `SchemaTooNewError` with `context == {"found": 99, "known": 1}`; the file's bytes are unchanged and no backup is made);
    - `test_failed_migration_changes_nothing` (open with a second migration `"CREATE TABLE extra (x TEXT) STRICT;\nNOT SQL;\n"`: raises `sqlcipher3.OperationalError`; reopening with `MIGRATIONS` shows `user_version == 1` and no `extra` table).
  - **Done when:** the tests pass on Linux, and `scripts/check.sh` exits 0. The Windows result comes from the pull request.
  - **Rules:** D6, D7, D8, I5, I7, T4; ADR 0006 (pragmas, action item 4), its amendment of 12 Nov 2026 (stderr); O-01, O-04, O-05, O-06, O-61, O-69; N4; open question 2.
  - **Depends on:** S6-M3-T4; milestone 2 (`KeySourceRecord`, `key_source_to_bytes`, `key_source_from_bytes`).

- [x] **S6-M3-T6: The encrypted `ReviewStore`**
  - **Build:** Create `src/clause_tracer/adapters/storage/review_store.py` with `class SqlCipherReviewStore`, built as `SqlCipherReviewStore(database: Database, *, input_classes: Mapping[str, type[StepInputs]])`. It has every method of the `ReviewStore` port after milestone 1, with the same rules, errors and messages as `InMemoryReviewStore`; the contract suite is the judge. How each part is stored:
    - **Review keys.** `create_review` makes a review key, and in one transaction inserts `(review_id, wrap_review_key(database.wrap_key, key))` into `review_keys` and the sealed row into `reviews`. Every other per-review method reads and unwraps that key; a review with no key row is a review with no row (`ReviewNotFoundError` where the fake raises it).
    - **Sealed blobs.** The plaintext is `encode(shape)`. The associated data is `associated_data(table, review_id, item_id, schema_version)` with: `reviews` and the review id as `item_id`; `records` and the record id; `position_checks` and the position id. Reading opens the blob, then `decode` (or `decode_ai_record`) with `part` set to `"review_row"`, `"ai_record"`, `"raw_record"`, `"derived_record"` or `"position_check"`.
    - **Plain columns of `records`.** `kind` is `'ai'`, `'raw'` or `'derived'`; `raw_kind` is the `RawKind` value for raw records; `step` for AI and derived; `cache_key` for derived; `request_sha256` for AI. Save order is `seq`.
    - **Ids.** A repeated `record_id` (`sqlcipher3.IntegrityError` on the `UNIQUE` column) raises `DuplicateRecordError({"record_id": ...})`, and a repeated derived cache key raises `DuplicateRecordError({"review_id": ..., "cache_key": ...})`, in the order the fake checks them: look the id up first, then the cache key, then insert.
    - **Changes to a row.** `set_status`, `mark_changed` and `save_position_check` read the row, build the new one with `dataclasses.replace`, and write it sealed again, in one transaction.
    - **Playbooks and the policy.** `playbooks.json` and `auto_delete_policy.json` hold `encode(shape)`, read with `decode(..., part="playbook")` and `decode(..., part="auto_delete_policy")`. They are not per review, so the SQLCipher key alone protects them (Spec 8.3).
    - **`list_reviews` and `purge_expired`** read and open every row; a store holds few reviews.
    - **Deleting** (`delete_review`, and each review that `purge_expired` removes): in one transaction, delete the `review_keys` row first, then the review's `records`, `position_checks` and `reviews` rows; after the commit, run `database.checkpoint()`. Write the transaction as two private methods, `_delete_key(review_id)` then `_delete_rows(review_id)`, so a test can make the second one fail.
    - **The sweep at start.** `__init__` runs, in one transaction, `DELETE FROM <table> WHERE review_id NOT IN (SELECT review_id FROM review_keys)` for `records`, `position_checks` and `reviews`, then `database.checkpoint()`.
  - **Files:** `src/clause_tracer/adapters/storage/review_store.py`, `src/clause_tracer/adapters/storage/__init__.py` (export `SqlCipherReviewStore`, `create_database`, `open_database`, `read_key_source`, `Database`, `DATABASE_FILE`, `KEY_SOURCE_FILE`), `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/adapters/tests/test_storage_review_store.py` (new).
  - **Tests first:**
    - In the contract file, `review_store` gets the param `"sqlcipher"` and becomes a generator fixture returning `Iterator[ReviewStore]`: for `"sqlcipher"` it takes `tmp_path` through `request.getfixturevalue("tmp_path")`, builds `SqlCipherReviewStore(create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE), input_classes={"echo": EchoInputs})`, yields it, and closes the database after the test. Update the module docstring: "Run against the in-memory fake and the real encrypted store in a temporary folder." Every contract test of milestone 1 then runs twice.
    - In `test_storage_review_store.py`: `test_store_survives_close_and_open` (a review with one record of each kind, a check, a playbook and a policy; close; `open_database` and a new store: all load back equal);
    - `test_wrong_input_classes_are_corrupt` (reopen with `input_classes={}`: `load_records` raises `StorageCorruptError` with `context == {"part": "ai_record", "step": "echo"}`);
    - `test_blob_moved_to_another_review_is_corrupt` (two reviews; copy one raw record's `blob` onto the other review's raw record with `execute`: `load_raw` of the second raises `StorageCorruptError`, `context == {"part": "blob"}`);
    - `test_failed_delete_changes_nothing` (O-60, first half: monkeypatch `SqlCipherReviewStore._delete_rows` to raise `RuntimeError`; `delete_review` raises it; the review, its key row and its records are all still there);
    - `test_review_without_its_key_is_swept_at_open` (O-60, second half: delete the review's `review_keys` row by hand with `execute`, as a crash would leave it if the two deletes were ever split; close; reopen: `list_reviews() == ()`, and `records`, `position_checks` and `reviews` hold no row for that id).
  - **Done when:** `.venv/bin/uv run pytest tests/contracts/test_review_store_contract.py` passes every test for both params, the tests above pass, and `scripts/check.sh` exits 0.
  - **Rules:** D1, D2, D5, D6, I8, T3, T4; ADR 0006; [system design 5.1, 5.2](../system-design.md#51-three-kinds-of-data); O-02, O-03, O-07, O-08, O-09, O-10, O-21, O-45, O-50, O-60, O-91; Q-A6; open question 4.
  - **Depends on:** S6-M3-T3, S6-M3-T5; milestone 1.

- [x] **S6-M3-T7: The `SecretStore` inside the encrypted file (N13 b)**
  - **Build:** Create `src/clause_tracer/adapters/storage/secret_store.py` with `class SqlCipherSecretStore`, built as `SqlCipherSecretStore(database: Database)`. `get_secret` reads `secrets.secret` for the provider id, or `None`; `put_secret` runs `INSERT INTO secrets (provider_id, secret) VALUES (?, ?) ON CONFLICT (provider_id) DO UPDATE SET secret = excluded.secret`; `delete_secret` deletes the row (a missing one does nothing, I8). Any `sqlcipher3.Error` becomes `SecretStoreUnavailableError({"provider_id": provider_id, "reason": "failed"}) from None`, the same context shape as the keyring adapter. This class is used only when there is no system password store (milestone 5 wires it; Spec 8.3).
  - **Files:** `src/clause_tracer/adapters/storage/secret_store.py`, `src/clause_tracer/adapters/storage/__init__.py` (export `SqlCipherSecretStore`), `tests/contracts/test_secret_store_contract.py`, `src/clause_tracer/adapters/tests/test_storage_secret_store.py` (new).
  - **Tests first:** in the contract file, `secret_store` gets the param `"sqlcipher"` (a `SqlCipherSecretStore` on `create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE)`, closed after the test), and `unavailable_secret_store` gets the param `"sqlcipher_closed"` (the same, with its database closed before the test). Update the docstring to name the store-backed adapter. In `test_storage_secret_store.py`: `test_secret_survives_close_and_open`; `test_secret_is_not_in_the_file` (after `put_secret(PROVIDER_ID, CANARY)` and close, no file in `tmp_path` holds `CANARY` in UTF-8); `test_unavailable_reason_is_failed` (`context == {"provider_id": "openrouter", "reason": "failed"}`).
  - **Done when:** the contract suite passes for every param, and `scripts/check.sh` exits 0.
  - **Rules:** I5, I8, T3, T4; ADR 0006, ADR 0015; [Spec 8.3](../spec.md#83-stored-data); N13 (b).
  - **Depends on:** S6-M3-T5.

- [x] **S6-M3-T8: Encryption at rest and deletion (testing strategy 8)**
  - **Build:** Create `src/clause_tracer/adapters/tests/test_storage_at_rest.py`, with these helpers in the file:
    - `def canary_forms(text: str) -> tuple[bytes, ...]`: `text.encode("utf-8")`, `text.encode("utf-16-le")`, `text.encode("utf-16-be")`, `text.casefold().encode("utf-8")`.
    - `def files_holding(folder: Path, text: str) -> list[str]`: walks every file under `folder` (`rglob("*")`, files only) and returns the sorted relative paths of those whose bytes, or whose bytes in lower case (`data.lower()`), contain any of `canary_forms(text)`.
    - A fixture `side_folders(tmp_path, monkeypatch) -> tuple[Path, Path]` that makes `tmp_path / "data"` and `tmp_path / "temp"`, and points `TMPDIR`, `TEMP`, `TMP` and `SQLITE_TMPDIR` at the temp folder (`monkeypatch.setenv`) and `tempfile.tempdir` at it (`monkeypatch.setattr`), so the scan never reads the shared system temp folder.
    - `fill_store`, `MASTER_KEY` and `KEY_SOURCE` are imported from `at_rest_child.py` (below), so the crash child never imports a test module.
  - **Files:** `src/clause_tracer/adapters/tests/test_storage_at_rest.py` (new), `src/clause_tracer/adapters/tests/at_rest_child.py` (new). It defines `CANARY = "Kestrel7Canary"`, `MASTER_KEY = bytes(range(32))`, `KEY_SOURCE` (as in the shared names), and `def fill_store(folder: Path) -> Database`, which creates a store in `folder` and saves `CANARY` in each of eight places: the review name (review `review-1`), a `SOURCE_FILE` raw record's payload, a derived record's output, an AI record's request message text, the same record's reply `raw_body` and `text`, a position check note (`WrittenBy.USER`), a playbook's name and topic (`pb-1`), and an API key under `"openrouter"` through `SqlCipherSecretStore`. It returns the open database and does not close it. Its `if __name__ == "__main__":` block calls `fill_store(Path(sys.argv[1]))`, then `os._exit(0)`.
  - **Tests first:**
    - `test_scan_finds_every_form_in_plain_sqlite` (**positive control**, written first: in a third folder `tmp_path / "control"`, for each index `i` and form of `canary_forms(CANARY)`, the stdlib `sqlite3` module makes `control-<i>.db` with no encryption, runs the version 1 schema from `MIGRATIONS[0]` with `executescript`, and inserts the form's bytes as `playbooks.json` with `playbook_id` `"pb-1"`; `files_holding(control, CANARY)` lists all four files. If this test fails, the scan proves nothing);
    - `test_no_canary_after_a_clean_close` (**promise test**, "encrypted at rest", O-57: `fill_store` in the data folder, then close; `files_holding` of the data folder and of the temp folder are both `[]`; then `open_database` and a new store show each of the eight places holding `CANARY`, so the scan looked at real data);
    - `test_no_canary_after_a_crash` (O-57: run `subprocess.run([sys.executable, "-m", "clause_tracer.adapters.tests.at_rest_child", str(data)], env=<os.environ with the four temp variables>, check=False)`; the child runs `fill_store` and then `os._exit(0)` without closing, so `reviews.db-wal` and `reviews.db-shm` may stay; assert its return code is 0, then `files_holding` of both folders is `[]`; then `open_database` works and the review loads, so the writes were committed);
    - `test_deleted_review_cannot_be_read` (**promise test**, "deleting a review destroys its key", O-58: read the review's wrapped key and one raw record's `blob` with `execute` before the delete; unwrap and `open_sealed` it, which works (control); `delete_review`; the `review_keys` row is gone; `open_sealed` of the copied blob with a new review key raises `StorageCorruptError`).
  - **Done when:** the tests pass on Linux, and `scripts/check.sh` exits 0. The Windows result comes from the pull request.
  - **Rules:** T4, T13; [testing strategy 8](../testing-strategy.md#8-privacy-and-security-tests) (Encryption at rest, Deleting a review); ADR 0006 action item 4; O-21, O-47, O-57, O-58.
  - **Depends on:** S6-M3-T6, S6-M3-T7.

- [x] **S6-M3-T9: The storage README, `__main__` and the docs**
  - **Build:** Create `src/clause_tracer/adapters/storage/__main__.py` with `def main() -> int`. In a `tempfile.TemporaryDirectory()`, it creates a store with the invented master key `bytes(range(32))` (defined in the file) and `KeySourceRecord(schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None)`, saves one review row and one raw record holding `b"Payment is due in 30 days."`, closes, opens again, loads the record, and prints exactly these lines, then returns 0:
    - `SQLCipher <PRAGMA cipher_version>; <PRAGMA cipher_provider_version>`;
    - `store made: reviews.db and key-source.json`;
    - `one review saved, closed, opened and read back`;
    - `sample text found in the files on disk: no`.
    The last line comes from a scan of the temporary folder for the sample text in UTF-8.
  - **Files:** `src/clause_tracer/adapters/storage/__main__.py`, `src/clause_tracer/adapters/tests/test_storage_main.py` (new: `main()` returns 0 and prints the last three lines exactly), `src/clause_tracer/adapters/storage/README.md` (rewrite: Purpose "Fit the encrypted SQLCipher file to the `ReviewStore` and `SecretStore` ports"; Input and Output shapes with every public name of T3 to T7; "Files on disk": `reviews.db`, `key-source.json`, `reviews.db.backup-v<n>`; "Errors": `StorageCorruptError` with each `part`, `SchemaTooNewError`, `SecretStoreUnavailableError` with reason `failed`; "Known limits": a backup made before a migration keeps the old keys, so a review deleted later can still be read from it (system design 5.2, the honest claim); the review key protects deleted data only where the disk keeps old blocks; "Run alone": `.venv/bin/uv run python -m clause_tracer.adapters.storage`), `src/clause_tracer/adapters/README.md` (Purpose: name `storage` as built), and these docs:
    - `docs/adr/0006-encrypted-storage-and-secrets.md`: tick action item 4. Add an amendment dated on the day of the change, "the encrypted store (stage 6)": the raw-key form of `PRAGMA key`; `cipher_log_level = NONE` set first; the pragma values and their read-back test; `cipher_memory_security` never sent, because system design 5.3 does not cover malware in the user's account and the contract text also sits in the process's memory (N4); a wrong key wrote nothing to standard error in the stage 6 test (3 Dec 2026), and a test keeps it so; the two HKDF keys, and the per-review key that seals everything of one review (owner, 3 Dec 2026); the delete in one transaction and the sweep at open.
    - `docs/system-design.md`: section 5.2, in the diagram's last box, replace "AES-GCM blobs: contract bytes, placeholder map, AI replies" with "AES-GCM blobs: everything of one review" and, after the bullet "Blobs are bound to their place.", add the bullet "**Files.** `reviews.db` is the encrypted file; `key-source.json` beside it says, once, where the master key comes from, and holds no secret in plain form. HKDF makes two keys from the master key: one opens the file, one wraps the review keys (owner, 3 Dec 2026)." Section 15.6, "Not yet decided": delete the item "How a stored `AiRecord` is read back with its step's own input shape" and add under "Builds", after the **Store** bullet: "**Read-back** (owner, 3 Dec 2026): a stored shape is the canonical JSON of `to_plain`; reading it rebuilds it with Pydantic and compares the bytes again; `cli` passes the map from step name to input class (Q-A6)."
    - `docs/testing-strategy.md`: section 13, delete the row "No storage, deletion or leak tests".
    - `docs/plans/README.md`, "Decide before stage 6": delete the rows "How a stored `AiRecord` is read back with the input shape of its step" and "No storage, deletion or leak tests yet" (its text after S6-M1-T1).
  - **Tests first:** `test_storage_main.py`, written before `__main__.py`.
  - **Done when:** `.venv/bin/uv run python -m clause_tracer.adapters.storage` prints the four lines and exits 0; `scripts/check.sh` exits 0; every link added to a doc resolves; `scripts/copy_lint.py` shows 0 FAIL.
  - **Rules:** S1, S3; Q-D5, N4; [WRITING_DOCS.md](../../WRITING_DOCS.md) section 9; O-66.
  - **Depends on:** S6-M3-T8.

**Fix tasks from the code review of 4 Dec 2026.** They change behaviour that T5 to T9 describe; where they differ, these tasks win. They quote no code.

- [x] **S6-M3-T10: The database file survives failures**
  - **Build:** In `src/clause_tracer/adapters/storage/database.py`:
    - `transaction()`: `COMMIT` runs inside the same `try` as the yielded block. On any exception, run `ROLLBACK` only when `self._connection.in_transaction` is true, then raise the first error again. (On a full disk SQLite has already rolled back.)
    - Add `Database._abandon()`: when open, close the connection with no checkpoint and mark it closed. Use it on every failure path: `create_database` (in place of its inline close), `open_database` (any exception from `_migrate`) and `_migrate` (`SchemaTooNewError`, in place of `close()`).
    - `_connect`: when any statement after the successful key check raises, close the raw connection, then raise.
    - `open_database`: when `reviews.db` has size 0, raise `StorageCorruptError({"part": "database"})` before connecting, so nothing is written. After `_connect`, when `PRAGMA user_version` is 0, abandon and raise the same error. `create_database` is unchanged: version 0 is normal there.
    - The migration backup: copy to `<backup name>.tmp`, open that file with mode `"r+b"`, `os.fsync` it, then `os.replace` it to the backup name. On any exception remove the `.tmp` file (`missing_ok=True`) and raise. An existing backup is still kept.
    - Give each `if` condition that joins two tests a well-named boolean (AGENTS.md).
  - **Files:** `database.py`, `src/clause_tracer/adapters/tests/test_storage_database.py`.
  - **Tests first:** `test_failed_backup_leaves_no_backup` (patch `shutil.copyfile` to write some bytes to its target and raise `OSError`; no backup and no `.tmp` file remain; a second open with the real function makes a backup that is larger than 1000 bytes); `test_empty_database_file_is_corrupt` (empty the file, open with `bytes(32)`: `{"part": "database"}`, and the size is still 0); `test_unmigrated_database_is_corrupt` (after `create_database`, set `PRAGMA user_version = 0`, close, open: the same error); `test_failed_migration_closes_the_connection` (wrap `database.sqlcipher3.connect` to record the real connection; after a failing migration, `execute("SELECT 1")` on it raises `sqlcipher3.ProgrammingError`); `test_full_disk_reports_the_real_error` (set `PRAGMA max_page_count` to the page count plus 3, insert a 1,000,000-byte blob into a test table inside `transaction()`: `sqlcipher3.OperationalError` whose text holds `full`; the next transaction works); `test_failed_commit_rolls_back` (`PRAGMA foreign_keys = ON` and a `DEFERRABLE INITIALLY DEFERRED` reference that the block breaks: `sqlcipher3.IntegrityError`; the next transaction works).
  - **Done when:** the tests pass and `scripts/check.sh` exits 0.
  - **Depends on:** S6-M3-T5.

- [x] **S6-M3-T11: Disk damage is `StorageCorruptError`**
  - **Build:** In `Database.execute`, catch `sqlcipher3.DatabaseError`. When `getattr(error, "sqlite_errorcode", None)` is 11 (`SQLITE_CORRUPT`) or 26 (`SQLITE_NOTADB`), raise `StorageCorruptError({"part": "database"}) from None`. Otherwise raise the same error unchanged: `IntegrityError` and `OperationalError` are subclasses and other code relies on them. (`sqlcipher3` 0.6.5 gives `sqlite_errorcode`; local run, 4 Dec 2026.)
  - **Files:** `database.py`, `test_storage_database.py`.
  - **Tests first:** `test_changed_bit_on_disk_is_corrupt` (create a review; read `PRAGMA cipher_page_size` and the `rootpage` of table `reviews` from `sqlite_master`; close; flip one bit at offset `(rootpage - 1) * page_size + 100`; open, then reading that table raises `StorageCorruptError` with `{"part": "database"}`).
  - **Done when:** the tests pass, the full-disk test of T10 still passes, and `scripts/check.sh` exits 0.
  - **Depends on:** S6-M3-T10.

- [x] **S6-M3-T12: Date and status as plain columns (owner, 4 Dec 2026)**
  - **Build:**
    - `migrations.py`: table `reviews` gets `status TEXT NOT NULL, last_change TEXT NOT NULL` before `blob`. Version 1 is changed in place, because nothing is released or merged yet; from the first merge, a migration is only added at the end.
    - `review_store.py`: `create_review` and `_write_row` write both columns: `row.status.value` and `row.last_change.astimezone(UTC).isoformat()`.
    - `load_review` compares both columns with the opened row, written the same way; a difference is `StorageCorruptError({"part": "review_row"})`.
    - `list_reviews` returns the sorted ids of `reviews` rows that have a `review_keys` row. It opens no blob.
    - `purge_expired` reads `review_id, status, last_change` of those rows and opens no blob. A review is due when `status != ReviewStatus.RUNNING.value` and `is_due(datetime.fromisoformat(last_change), auto_delete_days, now)`. Replace `_is_due` to match. Never compare dates in SQL.
    - Docs: system design 5.2, the bullet "Blobs are bound to their place." reads "The compact list `[table, review_id, item_id, schema_version]` is passed as associated data, so a blob cannot be swapped for another." Add after it the bullet "**Two values stay unsealed.** Each review's status and date of last change are plain columns inside the encrypted file, so auto-delete and \"Delete all reviews\" work on a review that cannot be read (owner, 4 Dec 2026)." Add the same sentence without the heading to the ADR 0006 amendment "the encrypted store (stage 6)", and to the storage README under "Output shape". In this plan, add to the M3 decides bullet about review keys: "Changed 4 Dec 2026: each review's status and date of last change are also plain columns (S6-M3-T12)." Add the same sentence at the end of the answer cell of open question 4.
  - **Files:** `migrations.py`, `review_store.py`, `src/clause_tracer/adapters/tests/test_storage_review_store.py`, `docs/system-design.md`, `docs/adr/0006-encrypted-storage-and-secrets.md`, the storage `README.md`, this plan.
  - **Tests first:** damage a review in a test by setting its `reviews.blob` to 40 bytes of `b"x"`. `test_damaged_review_does_not_block_the_list`; `test_damaged_review_is_purged_when_due`; `test_damaged_review_is_kept_until_due`; `test_damaged_review_can_be_deleted`; `test_plain_columns_follow_the_row` (after each of `set_status`, `mark_changed` and `save_position_check`, both columns match the loaded row); `test_column_that_disagrees_is_corrupt` (change `status` by hand); `test_last_change_is_stored_in_utc` (a row with a +02:00 offset: the column ends `+00:00` and `load_review` works). If the last one fails because the row itself does not read back, stop and report.
  - **Done when:** the tests and the contract suite pass, and `scripts/check.sh` exits 0.
  - **Depends on:** S6-M3-T6.

- [x] **S6-M3-T13: A save that cannot be read back is refused (owner, 4 Dec 2026)**
  - **Build:**
    - `review_store.py`: one helper makes the bytes of every shape the store saves (sealed shapes, playbooks and the policy). It encodes, then reads the bytes back (`decode_ai_record` with the store's `input_classes` for an `AiRecord`, else `decode` with the shape's own class). When `ValueError`, `TypeError` or `StorageCorruptError` happens (`UnicodeEncodeError` is a `ValueError`), raise `ValueError("the record does not read back")` **after** the `except` block has ended, so the new error has no `__context__` or `__cause__` that holds saved text. No call to `encode` stays outside the helper.
    - `secret_store.py`: `put_secret` first checks for a lone surrogate (a character from U+D800 to U+DFFF) and raises `ValueError("the secret is not valid text")`, as the passphrase check of S6-M2-T10 does.
    - `core/fakes.py`: `InMemoryReviewStore.save_record` raises `ValueError("the record does not read back")` when `request_sha256(record.request) != record.request_sha256`, after its present checks.
    - `core/ports.py`: in `ReviewStore.save_record`, add to `Raises`: "ValueError(\"the record does not read back\") when the request hash does not match the request; the encrypted store raises it for any record it could not read back." In `create_review`, `save_raw`, `save_derived`, `save_position_check`, `save_playbook` and `save_auto_delete_policy`, add: "The encrypted store raises ValueError for a value it could not read back."
  - **Files:** `review_store.py`, `secret_store.py`, `fakes.py`, `ports.py`, `tests/contracts/test_review_store_contract.py`, `test_storage_review_store.py`, `test_storage_secret_store.py`.
  - **Tests first:** contract: `test_save_record_with_wrong_hash_raises` (nothing is saved). Store: `test_unknown_step_is_refused_at_save` (an earlier good record still loads); `test_text_that_cannot_be_encoded_is_refused` (`create_review` with name `"a\udcff"`: `ValueError`, its `__context__` and `__cause__` are `None`, and no review or key row is stored). Secret store: `test_surrogate_secret_is_refused`. If an existing test now fails, stop and report; do not change it.
  - **Done when:** the tests pass and `scripts/check.sh` exits 0.
  - **Depends on:** S6-M3-T12.

- [x] **S6-M3-T14: The run-alone check, the delete test and two small points**
  - **Build:**
    - `__main__.py`: compare the loaded raw records with the one saved. Print "one review saved, closed, opened and read back" when equal, else "one review saved, closed, opened: the record read back differs". Return 1 when they differ or the scan finds the sample text, else 0.
    - `codec.py`: put the two tests of the last `if` of `decode_ai_record` in well-named booleans. Do the same for any other `if` in `adapters/storage/` that joins two tests.
    - `test_deleted_review_cannot_be_read`: make a second review before the delete. In place of the last assertion with a new random key: after the delete, exactly one `wrapped_key` is left, and the key unwrapped from it raises `StorageCorruptError` on the copied blob.
  - **Files:** `__main__.py`, `codec.py`, other storage modules, `test_storage_main.py`, `test_storage_at_rest.py`.
  - **Tests first:** `test_main_returns_one_when_the_read_back_differs` (patch `SqlCipherReviewStore.load_raw` to return `()`); `test_main_returns_one_when_the_text_is_found` (patch the module's `SAMPLE_TEXT` to `b"schema_version"`, which `key-source.json` holds in plain form).
  - **Done when:** the tests pass and `scripts/check.sh` exits 0.
  - **Depends on:** S6-M3-T13.

### M4: The runner, settings, errors and words

When this milestone is done, the runner, with fakes and a test-only stand-in AI step, runs steps, saves each one, stops on cancel, resumes with no paid call made twice, and maps every error code to its exit code and its words.

**Decisions this milestone builds on** (owner, 3 Dec 2026, unless marked "planner"):

- **One engine per data folder** (Q-A1): a lock file, `engine.lock`, held with an operating-system lock that the system frees when the process dies. It is not a `sqlcipher3` locking mode, so the store's connection settings of milestone 3 do not change. The file is never deleted. The start-up sweep (Running becomes Interrupted) runs only while the lock is held.
- **The runner works per review** (Q-A1 (2), N16): each run gets its review id, its own cancel check and its dependencies, and keeps no module-level state. Every event carries `review_id`.
- **Settings** (Q-D3): the file is read once at start-up; the runner calls a getter before each AI call; a review's privacy mode comes from its own row.
- **Code steps run while the review is a Draft; the AI steps run while it is Running** (N8). `run_steps` changes no status; `run_sent_review` moves a Running review to Ready to check, Interrupted or Failed.
- **Every run gets the whole ordered step list** (planner). Steps that already finished are found in the store, so a sent run reads the outputs of the Draft steps through the same lookup. "Step [n]" in the words is the 1-based place of the step in that list.
- **A finished step is found by its cache key** (ADR 0005). **A finished AI step is also kept while its inputs are unchanged**, whatever the current model, so a model change never repays it (N5; S6-M4-T19, 5 Dec 2026). A code step is found by its key only, so a changed input always runs it again.
- **The cache key** (Q-F1, planner, with open question 6): SHA-256 of the canonical JSON of `step`, `version`, `prompt_hash`, `model`, `privacy_mode` and `inputs`. A field a step does not use is `null`: a code step has `null` for `prompt_hash`, `model` and `privacy_mode`.
- **A step's output is one shape exported from `clause_tracer.core`, or a tuple of one such shape** (planner; closes the gap of S6-M1-T16). The runner writes nothing else. `split_clauses`, `find_personal_data` and `group_entities` return tuples, so the tuple form is needed in milestone 5. Local check, 3 Dec 2026: a `tuple[Clause, ...]` from `split_clauses` and a `Document` from `read_pasted_text` read back equal through the milestone 3 box, with the same bytes.
- **The call and the parse** (ADR 0005): a call is found again by the hash of its exact request. A call already saved with a reply is never sent again. The step owns the one reask.
- **Errors** (system design 6.4, N22, Q-B3): model-service errors and cancel make a sent review Interrupted; other project errors make it Failed with their code; any other exception makes it Failed with code `internal`. The log and the "Copy error details" text hold codes, class names, ids, counts and costs only, never an error message or a traceback.
- **Words** (Q-C0 to Q-C6, with open question 7): one table in `cli/words.py`, equal to the new ux-copy section 4.19.

**Shared names used by the tasks below.** `NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)`. The test helpers of S6-M4-T11 to T13 live in `src/clause_tracer/cli/tests/steps_for_tests.py`, so that milestone 5's end-to-end test in `tests/` can import them. Canaries: `CONTRACT_CANARY = "Kestrel7Canary"`, `REVIEW_NAME_CANARY = "Osprey4Canary"`, `ERROR_CANARY = "Heron9Canary"`.

- [x] **S6-M4-T1: The second-engine error in `core`**
  - **Build:** This changes stage 1 code. In `src/clause_tracer/core/errors.py`, add `class EngineBusyError(LocalError)` with `code = "engine_busy"`, after `DuplicateRecordError`. Export it from `clause_tracer.core`.
  - **Files:** `src/clause_tracer/core/errors.py`, `src/clause_tracer/core/__init__.py`, `src/clause_tracer/core/tests/test_errors.py`, `src/clause_tracer/core/README.md` ("Errors"), `docs/system-design.md` (section 3.4, the "Errors" paragraph: add `EngineBusyError`).
  - **Tests first:** in `test_errors.py`, add `EngineBusyError` to `LEAVES` and to `EXPECTED_CODES`; change `len(set(codes)) == 25` to `== 26`.
  - **Done when:** `scripts/check.sh` exits 0.
  - **Rules:** I5, I6, S3; Q-A1.
  - **Depends on:** milestone 2 (the count of 25).

- [x] **S6-M4-T2: Empty owner table for the exit codes**
  - **Build:** Create `src/clause_tracer/cli/tests/tables/exit_codes.toml` holding exactly two lines: the `HEADER` line of `clause_tracer/core/tests/owner_tables.py` (`# Expected answers. Only the owner edits this file. Constitution T11.`), then `# Format: docs/plans/stage-06-store-secrets-runner.md, task S6-M4-T3.` This commit holds the file and the plan tick, and no code, so the owner-table guard passes.
  - **Files:** `src/clause_tracer/cli/tests/tables/exit_codes.toml`.
  - **Tests first:** None. The file has no rows yet.
  - **Done when:** `scripts/check.sh` exits 0, and the commit touches no `.py` file.
  - **Rules:** T11, [testing strategy 10](../testing-strategy.md#10-keeping-agent-written-tests-honest); Q-F3.
  - **Depends on:** None.

- [x] **S6-M4-T3: Exit-code table (Owner)**
  - **Build:** Owner only. The `[[case]]` rows of `exit_codes.toml`, one per error. Columns: `id` (str); `error` (str, the name of an error class exported from `clause_tracer.core`, or `RuntimeError` for an error that is not the project's); `exit` (int, 0 to 6). Every leaf error class of `core` needs a row, with `ReviewCancelled`, and one `RuntimeError` row. The fixed codes are in system design 6.2: 1 internal bug, 2 usage, 3 input file, 4 model service, 5 local storage or secrets, 6 interrupted and resumable. Settled already: `DuplicateRecordError` is 1 (N22); `EngineBusyError`, `ConfigError`, `SecretStoreUnavailableError`, `StorageCorruptError` and `SchemaTooNewError` are 5 (Q-C6); `ReviewCancelled` is 6; a model-service error is 4, even though it also leaves the review Interrupted. Open question 1 settles `ReviewNotFoundError`, `StarterPlaybookError` and `WrongPassphraseError`. The AI agent does not write or change it (T11).
  - **Files:** `src/clause_tracer/cli/tests/tables/exit_codes.toml`.
  - **Tests first:** None. The owner's values are the expected answers.
  - **Done when:** The owner has written the rows and said so. `scripts/check.sh` exits 0.
  - **Rules:** T11, I12; [system design 6.2](../system-design.md#62-the-command-line); open question 1.
  - **Depends on:** S6-M4-T2.

- [x] **S6-M4-T4: The strict JSON gate**
  - **Build:** Create `src/clause_tracer/cli/strict_json.py`. Milestone 5's `.ctplaybook` reader uses it too (Q-A2).
    - `class StrictJsonError(ValueError)`: `def __init__(self, reason: str) -> None` calls `super().__init__(reason)` and sets `self.reason = reason`. The message is the reason only, never the data.
    - `def load_strict_json(data: bytes) -> object`. Steps, in order: decode with `data.decode("utf-8")` (a `UnicodeDecodeError` raises `StrictJsonError("not_utf8")`); when the text starts with `"﻿"`, raise `StrictJsonError("not_json")`; then `json.loads(text, object_pairs_hook=_no_duplicate_keys, parse_constant=_refuse_constant, parse_float=_finite_float)`. Catch `json.JSONDecodeError` and raise `StrictJsonError("not_json")`, and catch `RecursionError` and raise `StrictJsonError("too_deep")`, each `from None`.
    - `_no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]` raises `StrictJsonError("duplicate_key")` when a key repeats. `_refuse_constant(name: str) -> object` always raises `StrictJsonError("not_finite")` (Python's `json` calls it for `NaN`, `Infinity` and `-Infinity`). `_finite_float(text: str) -> float` returns `float(text)`, or raises `StrictJsonError("not_finite")` when `math.isfinite` is false (`1e999` reads as infinity without it).
  - **Files:** `src/clause_tracer/cli/strict_json.py`, `src/clause_tracer/cli/tests/test_strict_json.py` (new).
  - **Tests first:** `test_reads_plain_json` (`b'{"a":[1,1.5,"x",true,null]}'`); `test_duplicate_key_is_refused` (`b'{"a":1,"a":2}'`, reason `duplicate_key`); `test_nested_duplicate_key_is_refused` (`b'{"a":{"b":1,"b":1}}'`); `test_not_finite_is_refused` (each of `b"NaN"`, `b'{"a":Infinity}'`, `b"[-Infinity]"` and `b"[1e999]"`: reason `not_finite`); `test_deep_nesting_is_refused` (`b"[" * 200_000`: reason `too_deep`); `test_bad_utf8_is_refused` (`b'{"a":"\xff"}'`: `not_utf8`); `test_byte_order_mark_is_refused` (`b'\xef\xbb\xbf{}'`: `not_json`); `test_not_json_is_refused` (`b"{"`); `test_error_holds_no_data` (`b'{"Kestrel7Canary":1,"Kestrel7Canary":2}'`: `str(error) == "duplicate_key"`). All checked locally on 3 Dec 2026 with Python 3.13.5.
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** D4, I9, T1; [Spec 8.4](../spec.md#84-security); Q-A2; report finding 8.
  - **Depends on:** None.

- [x] **S6-M4-T5: The settings file (open question 8)**
  - **Build:** Create `src/clause_tracer/cli/settings_file.py`.
    - `SETTINGS_FILE_NAME = "settings.json"`. `MAX_SETTINGS_BYTES = 1_048_576`.
    - `def config_dir() -> Path`. On Windows (`sys.platform == "win32"`): `Path(os.environ["APPDATA"]) / "Clause Tracer"` when `APPDATA` is set and absolute, else `Path.home() / "AppData" / "Roaming" / "Clause Tracer"`. Elsewhere: `Path(os.environ["XDG_CONFIG_HOME"]) / "clause-tracer"` when it is set and absolute, else `Path.home() / ".config" / "clause-tracer"`.
    - `def default_data_dir() -> Path`. On Windows: `LOCALAPPDATA`, else `Path.home() / "AppData" / "Local"`, then `/ "Clause Tracer"`. Elsewhere: `XDG_DATA_HOME`, else `Path.home() / ".local" / "share"`, then `/ "clause-tracer"`. The same "set and absolute" rule.
    - `def settings_path() -> Path`: `config_dir() / SETTINGS_FILE_NAME`.
    - `class _SettingsFile(BaseModel)` with `model_config = ConfigDict(extra="forbid", strict=True, frozen=True)` and these fields and defaults: `default_model: str = ""` (no model is chosen before stage 9); `step_models: dict[str, str] = {}`; `private_mode_default: bool = True`; `send_why_notes: bool = False`; `auto_delete_days: Literal[7, 30, 90] = 30`; `data_dir: str | None = None`; `log_level: Literal["error", "warning", "info", "debug"] = "info"` (Spec 14.3 defaults). `Settings` is a `core` dataclass, so it is not validated directly (C7-05).
    - `def load_settings(path: Path) -> Settings`. Steps: when the file does not exist, use `_SettingsFile()`; otherwise read the bytes (an `OSError`, or more than `MAX_SETTINGS_BYTES`, raises `ConfigError({"reason": "unreadable"})`); `load_strict_json` (a `StrictJsonError` raises `ConfigError({"reason": "unreadable"})`); a top level that is not a `dict` raises `ConfigError({"reason": "unreadable"})`; `_SettingsFile.model_validate(plain)`. A `pydantic.ValidationError` raises `ConfigError({"setting": str(error.errors()[0]["loc"][0])})`. When `data_dir` is given and `Path(data_dir).is_absolute()` is false, raise `ConfigError({"setting": "data_dir"})`. Each is raised `from None`, and no context ever holds a value from the file. Then return `Settings(default_model=..., step_models=tuple(sorted(file.step_models.items())), private_mode_default=..., send_why_notes=..., auto_delete_days=..., data_dir=file.data_dir or str(default_data_dir()), log_level=...)`.
    - `SettingsGetter = Callable[[], Settings]`. `def fixed_settings(settings: Settings) -> SettingsGetter` returns a function that returns `settings` (ADR 0005, amendment of 3 Dec 2026: on the command line the getter returns the copy read at start-up).
    - Nothing here writes a log: the log opens after the settings load (S6-M4-T14), so a settings error goes to standard error only.
  - **Files:** `src/clause_tracer/cli/settings_file.py`, `src/clause_tracer/cli/tests/test_settings_file.py` (new).
  - **Tests first:** each test writes its file under `tmp_path` and sets, with `monkeypatch`, `XDG_CONFIG_HOME` to `tmp_path / "config"`, `XDG_DATA_HOME` to `tmp_path / "data"`, `APPDATA` to `tmp_path / "roaming"` and `LOCALAPPDATA` to `tmp_path / "local"`. `test_missing_file_gives_the_defaults` (`private_mode_default is True`, `send_why_notes is False`, `auto_delete_days == 30`, `default_model == ""`, `step_models == ()`, `log_level == "info"`, `data_dir == str(default_data_dir())`); `test_values_are_read` (every field set; `step_models` `{"match": "m2", "extract": "m1"}` gives `(("extract", "m1"), ("match", "m2"))`); `test_unknown_setting_is_refused` (`{"colour": "red"}`: `context == {"setting": "colour"}`); `test_wrong_type_is_refused` (`{"auto_delete_days": "30"}`: `{"setting": "auto_delete_days"}`, strict mode); `test_value_not_offered_is_refused` (`{"auto_delete_days": 14}`); `test_relative_data_dir_is_refused`; `test_broken_file_is_unreadable` (`b"{"`, a duplicate key, `NaN`, and `b"[]"`: each `context == {"reason": "unreadable"}`); `test_error_holds_no_value_from_the_file` (`{"auto_delete_days": "Kestrel7Canary"}`: `context == {"setting": "auto_delete_days"}`, and `Kestrel7Canary` is not in `str(error)`); `test_folders_follow_the_system` (on Windows, `config_dir() == tmp_path / "roaming" / "Clause Tracer"`; elsewhere `tmp_path / "config" / "clause-tracer"`; `default_data_dir()` is `tmp_path / "local" / "Clause Tracer"` on Windows and `tmp_path / "data" / "clause-tracer"` elsewhere); `test_relative_folder_variable_is_ignored` (`XDG_CONFIG_HOME="relative"` on Linux gives `Path.home() / ".config" / "clause-tracer"`; on Windows assert `sys.platform == "win32"` and do the same with `APPDATA`); `test_getter_returns_the_same_copy`.
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I13, D4, I9, T2, S3; [Spec 14.3](../spec.md#143-settings); Q-D3; open question 8.
  - **Depends on:** S6-M4-T4; open question 8.

- [x] **S6-M4-T6: Exit codes**
  - **Build:** Create `src/clause_tracer/cli/exit_codes.py`.
    - `class ExitCode(IntEnum)`: `OK = 0`, `BUG = 1`, `USAGE = 2`, `INPUT_FILE = 3`, `MODEL_SERVICE = 4`, `LOCAL = 5`, `INTERRUPTED = 6` (system design 6.2, I12).
    - `def exit_code_for(error: BaseException) -> ExitCode`, checked in this order: `ReviewCancelled` gives 6; `ModelServiceError` 4; `InputError` 3; `ReviewNotFoundError` 2; `StarterPlaybookError` 1; `DuplicateRecordError` 1; `LocalError` 5 (this covers `WrongPassphraseError`); anything else 1. The three rows of open question 1 follow the owner's answer (3 Dec 2026); if the owner's table says otherwise, stop and ask.
  - **Files:** `src/clause_tracer/cli/exit_codes.py`, `src/clause_tracer/cli/tests/test_exit_codes.py` (new).
  - **Tests first:** `test_exit_codes_match_the_owner_table` (**promise test**, "each error code maps to its exit code", testing strategy 4: load `exit_codes.toml` with `clause_tracer.core.tests.owner_tables.load_table(path, case_keys=frozenset({"id", "error", "exit"}), required=frozenset({"id", "error", "exit"}))`; for each case, build the error with `RuntimeError()` or `getattr(clause_tracer.core, case["error"])()`, and assert `exit_code_for(error) == case["exit"]`); `test_every_error_has_a_row` (the set of `error` names equals the names of every class under `ClauseTracerError` that has no subclass, found by walking `__subclasses__()` and counting only classes whose `__module__` is `"clause_tracer.core.errors"`, plus `"RuntimeError"`; a test-only subclass never counts); `test_values_are_fixed` (the seven members and their numbers).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I12, T11, T13; [system design 6.2](../system-design.md#62-the-command-line); N22; open question 1.
  - **Depends on:** S6-M4-T1, S6-M4-T3.

- [x] **S6-M4-T7: The words of the command line (Q-C0 to Q-C6, open question 7)**
  - **Build:**
    - In `docs/ux-copy.md`, before "## 5. Localisation notes", add the section "### 4.19 Command line (`clause-tracer`, build stage 6)" exactly as written in the box at the end of this task.
    - In `scripts/copy_lint_allow.txt`, at the end, add the two lines `# ---- Command line (ux-copy 4.19)` and `banned-word | docs/ux-copy.md | re:password store | "Unlock" is the literal act of opening the system password store, not a marketing verb (owner, 3 Dec 2026, Q-C6).`. Checked 3 Dec 2026 on a copy of the repo: with the section and this line, `copy_lint.py` gives 0 FAIL and the same 76 WARN as before.
    - Create `src/clause_tracer/cli/words.py`:
      - `WORDS: Mapping[tuple[str, str | None], str]`, a `MappingProxyType`, with one entry for each key and each variant of the section, the text written as in the Copy cell with each `[name]` written as `{name}` and the backticks removed. A row that lists several variants gives one entry per variant with the same text. Curly apostrophes stay curly.
      - `def variant_of(error: ClauseTracerError) -> str | None`. For `InputTooLargeError`, by the first context key present in this order: `hidden_items` gives `"hidden_items"`, `chars` gives `"chars"`, `pages` gives `"pages"`, `words` gives `"words"`, `part` or `paragraphs` gives `"part"`, otherwise `"size"`. For any other error: `context["reason"]` when it is a `str`, else `None`.
      - `def words_key(error: BaseException, *, draft: bool = False) -> tuple[str, str | None]`. Not a `ClauseTracerError`, a `DuplicateRecordError` or a `StarterPlaybookError` gives `("internal", None)`. `ReviewCancelled` gives `("review_cancelled", "draft")` when `draft` is true, else `("review_cancelled", None)`. Otherwise `(error.code, variant_of(error))`.
      - `def words_for(key: str, variant: str | None, values: Mapping[str, str | int]) -> str`. Takes `WORDS[(key, variant)]` when present, else `WORDS[(key, None)]` (a `KeyError` is a bug), then `text.format_map(values)`.
      - `def shown_code(key: str, variant: str | None) -> str`: `key` when `variant` is `None`, else `f"{key}:{variant}"`.
      - `def message_line(key: str, variant: str | None, values: Mapping[str, str | int]) -> str`: `words_for(...)`, then, when the chosen text holds no `{code}`, `" Code: " + shown_code(key, variant)` (Q-C0: every line holds its code). When it holds `{code}`, `values` gets `code=shown_code(key, variant)` first.
  - **Files:** `docs/ux-copy.md`, `scripts/copy_lint_allow.txt`, `src/clause_tracer/cli/words.py`, `src/clause_tracer/cli/tests/test_words.py` (new), `docs/spec.md` (section 13: on each line about the words for `word_alt_chunk`, `word_symbol_unread`, the four warnings of Q-C3, `too_slow` and `child_crashed`, and the four PDF items of Q-C5, add "Decided 3 Dec 2026: ux-copy 4.19."), `docs/plans/README.md` (the one-list rows 8 to 11: mark each "Closed by S6-M4-T7, ux-copy 4.19").
  - **Tests first:** in `test_words.py`, the helper `_deck_rows() -> dict[tuple[str, str | None], str]` reads `Path(__file__).parents[4] / "docs" / "ux-copy.md"`, takes the table under "### 4.19", and for each row takes the backticked names of the Key cell (the first is the key, any others are variants), and the Copy cell with each `[name]` turned into `{name}` and the backticks removed. Tests: `test_words_match_ux_copy` (**promise test**, "the deck and the code match": `_deck_rows() == dict(WORDS)`); `test_every_stage_6_code_has_words` (leaf classes found by walking `__subclasses__()` and counting only classes whose `__module__` is `"clause_tracer.core.errors"`; for every leaf class under `InputError` other than `PlaybookFormatError` (its words come with the reader in milestone 5), every leaf class under `LocalError`, and `ReviewCancelled`, built with an empty context: `words_for(*words_key(error), values)` returns text, with `values` holding `id`, `n`, `file`, `setting`, `status` and `code`; and for each `WARNING_*` constant of `clause_tracer.ingest`, `(code, None)` is in `WORDS`); `test_only_named_slots` (every `{name}` in every text, found with `string.Formatter().parse`, is one of `id`, `n`, `file`, `setting`, `status` and `code`, so no row can carry contract text); `test_too_large_variants` (these contexts, the shapes that `ingest` raises, give these variants: `{"size_bytes": 1, "limit_bytes": 1}` gives `size`; `{"size_chars": 1, "limit_bytes": 1}` gives `size`; `{"pages": 1, "limit_pages": 1}` gives `pages`; `{"words": 1, "limit_words": 1}` gives `words`; `{"chars": 1, "limit_chars": 1}` gives `chars`; `{"hidden_items": 1, "limit_hidden_items": 1}` gives `hidden_items`; `{"part": "word/document.xml", "size_bytes": 1, "limit_bytes": 1}` gives `part`; `{"paragraphs": 1, "limit_paragraphs": 1}` gives `part`); `test_unreadable_reason_falls_back` (`UnreadableFileError({"reason": "zip_invalid"})` gives the general `unreadable_file` text; `{"reason": "too_slow"}` gives the "Reading this file stopped" text); `test_cancelled_draft_has_its_own_words`; `test_no_model_service_words_yet` (no key of `WORDS` is the code of a leaf class under `ModelServiceError`: those words come in stage 9, so stage 9 sees the gap); `test_line_adds_the_code` (`message_line("word_notes", None, {})` ends with `" Code: word_notes"`; `message_line("internal", None, {})` ends with `"Code: internal"` and holds `"Code:"` once; `message_line("review_cancelled", None, {"id": "review-1", "n": 2})` is `"Review review-1 stopped at step 2. Finished steps are kept. Run clause-tracer resume --review review-1 to carry on. Code: review_cancelled"`).
  - **Done when:** the tests pass, `scripts/copy_lint.py` shows 0 FAIL, and `scripts/check.sh` exits 0.
  - **Rules:** I7, S3, T13; [ux-copy 1.1](../ux-copy.md#11-signs-of-machine-made-text); Q-C0 to Q-C6; open question 7.
  - **Depends on:** S6-M4-T1, milestone 2 (`WrongPassphraseError`); open question 7.

  The section to add to `docs/ux-copy.md`:

  ````markdown
  ### 4.19 Command line (`clause-tracer`, build stage 6)

  The command line prints one line per error or warning: these words, then the code. Square brackets are filled in by code. Commands in backticks are printed without the backticks. argparse's own usage text (exit 2) is not app copy and stays as argparse writes it. The model-service words (exit 4) come in build stage 9, from section 4.6. The playbook-file words come with the playbook reader in build stage 6, milestone 5.

  | Key | When | Copy |
  | --- | --- | --- |
  | `internal` | Exit 1, a fault in the app; also `duplicate_record` and `starter_playbook` | Clause Tracer stopped because of a fault in the app. Your saved reviews are safe. Report the code below on GitHub. Code: [code] |
  | `config` | Exit 5, one setting is wrong | A setting in [file] isn’t usable: [setting]. Fix it, then run the command again. |
  | `config` `unreadable` | Exit 5, the settings file can’t be read at all | [file] isn’t a settings file Clause Tracer can read. Fix it or remove it, then run the command again. |
  | `secret_store_unavailable` | Exit 5 | The system’s password store didn’t answer, so the key that unlocks your reviews can’t be read. Nothing is lost. Unlock your password store, then run the command again. |
  | `secret_store_unavailable` `locked` | Exit 5 | The password store is locked or not set up yet, so the key for your reviews can’t be used. Unlock it or set it up, then run the command again. |
  | `wrong_passphrase` | Exit 5 | That passphrase doesn’t open your reviews. Run the command again and type the passphrase you chose when your reviews were first saved. |
  | `storage_corrupt` | Exit 5 | The review store on this computer can’t be read. Report the code below on GitHub. Code: [code] |
  | `schema_too_new` | Exit 5 | These reviews were saved by a newer version of Clause Tracer. Install that version to open them. Nothing was changed. |
  | `engine_busy` | Exit 5 | Another Clause Tracer command is using your reviews. Wait for it to finish, then run this command again. |
  | `review_not_found` | Exit 2 | No review has the id [id]. Run `clause-tracer list` to see your reviews. |
  | `review_cancelled` | Exit 6, a sent review stopped | Review [id] stopped at step [n]. Finished steps are kept. Run `clause-tracer resume --review [id]` to carry on. |
  | `review_cancelled` `draft` | Exit 6, a draft stopped before its privacy check | Review [id] stopped before its privacy check. Finished steps are kept. |
  | `not_interrupted` | `resume` on a review that isn’t interrupted | Review [id] isn’t interrupted, so there’s nothing to resume. Its status is [status]. |
  | `unreadable_file` | Exit 3, any reason not listed below | This file is damaged or isn’t a kind Clause Tracer can read, so it can’t be checked. Save a fresh copy from the program that made it and load that, or save the text as a .txt file and load that. |
  | `unreadable_file` `too_slow` `child_crashed` `memory` `child_reply_invalid` `child_reply_too_large` `child_reply_unencodable` `child_error_code_unknown` | Exit 3 | Reading this file stopped before it finished, so it can’t be checked. Save a fresh copy from the program that made it and load that, or save the text as a .txt file and load that. |
  | `unreadable_file` `page_too_slow` | Exit 3 | Reading page [n] of this file took too long, so the file can’t be checked. Save a fresh copy from the program that made it and load that, or save the text as a .txt file and load that. |
  | `unreadable_file` `word_alt_chunk` | Exit 3 | This Word file holds content pulled in from another file, which Word shows but Clause Tracer can’t read. Open it in Word, save a copy as PDF, then load that PDF. |
  | `scanned_pdf` | Exit 3 | This PDF is pictures of pages, so its text can’t be read. Load a Word version, or save the text as a .txt file and load that. |
  | `old_word_file` | Exit 3 | This Word file can’t be read. It is an old Word file (.doc), or it is protected by a password. Open it in Word, remove any password, save it as .docx, then load that. |
  | `encrypted_pdf` | Exit 3 | This PDF is locked, so its text can’t be read. Load a copy that has no password. |
  | `empty_input` | Exit 3 | This file has no text. Load another file, or save the text as a .txt file and load that. |
  | `not_text` | Exit 3 | This file doesn’t look like text. Load another file. |
  | `not_utf8` | Exit 3 | This text file isn’t saved as UTF-8, so it can’t be read. Save it again as UTF-8 text, then load it. |
  | `input_too_large` `size` | Exit 3 | This file is more than 20 MB. The limit is 20 MB. Load a copy with only the pages you want reviewed. |
  | `input_too_large` `words` | Exit 3 | This file has more than 50,000 words. The limit is 50,000. Load a copy with only the pages you want reviewed. |
  | `input_too_large` `chars` | Exit 3 | This PDF has more than 400,000 characters of text. The limit is 400,000. Load a copy with only the pages you want reviewed. |
  | `input_too_large` `pages` | Exit 3 | This PDF has more than 1,000 pages. The limit is 1,000. Load a copy with only the pages you want reviewed. |
  | `input_too_large` `hidden_items` | Exit 3 | This file has more than 50,000 pieces of hidden text, such as invisible characters or text that can’t be seen. The limit is 50,000. Load a clean copy, such as a PDF saved again from the program that made it, or a .txt file of the text. |
  | `input_too_large` `part` | Exit 3, one part of a Word file is too large, or it has too many paragraphs | This Word file holds more than Clause Tracer can read. Save the text as a .txt file and load that. |
  | `word_symbol_unread` | Warning | This Word file uses symbols that may be missing or read as the wrong character, such as ticks or boxes from a symbol font. Check any tick box or symbol in the main text yourself. |
  | `word_numbering_unknown` | Warning | Some list numbers in this Word file use a style Clause Tracer can’t rebuild, so those items have no number. Clauses near them may be split wrongly. |
  | `word_notes` | Warning | This Word file has footnotes or endnotes. Their words aren’t checked against your playbook, so read them yourself. |
  | `contrast_not_checked` | Warning, per page | Page [n] is too large to check for text the same colour as the page, so hidden text on it may be missed. Read page [n] yourself. |
  | `layers_not_checked` | Warning | The layers of this PDF couldn’t be read, so text in a hidden layer may be missed. Check the PDF in a PDF reader that shows its layers. |
  | `pdf_form_fields` | Warning, per page | Page [n] has filled form fields. Text typed into them isn’t read, so check those fields yourself. |
  | `pdf_annotations` | Warning, per page | Page [n] has comments or other additions, such as text boxes or stamps. Their words aren’t read, so check them yourself. |
  | `pdf_copy_off` | Warning | This PDF asks for its text not to be copied. Clause Tracer reads it to check it. |
  | `scanned_page` | Warning, per page | Page [n] is a picture, not text, so it is skipped. Read page [n] yourself. |
  | `undecodable_page` | Warning, per page | Some text on page [n] can’t be read as letters, so it is left out. Read page [n] yourself. |
  | `not_english` | Warning | This contract doesn’t look like it’s in English. Clause Tracer is built and tested for English contracts only. Fewer names and addresses are found for you, and more labels may be wrong or unsure. Check the privacy list carefully. |
  ````

- [x] **S6-M4-T8: The engine lock (Q-A1)**
  - **Build:** Create `src/clause_tracer/cli/engine_lock.py`. At the top, `if sys.platform == "win32": import msvcrt` and `else: import fcntl`, so each system type-checks only its own import.
    - `LOCK_FILE_NAME = "engine.lock"`.
    - `class EngineLock`: `def __init__(self, data_dir: Path) -> None` stores the path `data_dir / LOCK_FILE_NAME` and holds no file. `@property def held(self) -> bool`. `def __enter__(self) -> "EngineLock"` and `def __exit__(self, *args: object) -> None`.
    - `__enter__`: `fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)`; `os.lseek(fd, 0, os.SEEK_SET)` (on Windows the lock covers bytes from the current position, so it must be 0; Context7, CPython `msvcrt.locking`, 3 Dec 2026); on Windows `msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)`, elsewhere `fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)`. On Windows any `OSError` from `locking` means "held by another engine"; elsewhere a `BlockingIOError`, or an `OSError` whose `errno` is `EACCES` or `EAGAIN`, does. In that case close `fd` and raise `EngineBusyError()` from `None`. Any other `OSError` closes `fd` and is raised as it is.
    - `__exit__`: on Windows `os.lseek(fd, 0, os.SEEK_SET)` and `msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)`; then `os.close(fd)` on every system. The file is never deleted: milestone 5's "Delete all reviews" leaves it.
    - The caller makes the data folder; `EngineLock` does not (milestone 5).
  - **Files:** `src/clause_tracer/cli/engine_lock.py`, `src/clause_tracer/cli/tests/test_engine_lock.py` (new).
  - **Tests first:** `test_second_lock_is_refused` (**promise test**, "one engine per data folder": two `EngineLock(tmp_path)`; the second `__enter__` raises `EngineBusyError` with an empty context while the first is held; a lock is per open file, so this works in one process; local check on Linux, 3 Dec 2026); `test_lock_is_free_after_exit`; `test_lock_file_stays`; `test_killed_holder_frees_the_lock` (start `[sys.executable, "-I", "-c", script]`, where `script` enters `EngineLock(Path(sys.argv[1]))`, prints `locked`, flushes and sleeps 60 seconds, with `tmp_path` as `sys.argv[1]`; read the `locked` line; assert a lock here raises `EngineBusyError`; `kill()` and `wait()` the child; assert a lock here now works. Local check on Linux, 3 Dec 2026: the system frees a `flock` lock when its process is killed. Windows is checked by the CI of the milestone 4 pull request); `test_held_follows_enter_and_exit`.
  - **Done when:** the tests pass on both CI runners, and `scripts/check.sh` exits 0.
  - **Rules:** T2, T4, I8; [system design 6.1](../system-design.md#61-the-engine-protocol); Q-A1 (1).
  - **Depends on:** S6-M4-T1.

- [x] **S6-M4-T9: Events (N16)**
  - **Build:** Create `src/clause_tracer/cli/events.py` with these frozen, slotted, keyword-only dataclasses, fields in this order:
    - `StepStarted`: `review_id: ReviewId`, `step: str`, `index: int`, `total: int`.
    - `CallFinished`: `review_id: ReviewId`, `step: str`, `attempt: int`, `cost_usd: Decimal | None`, `input_tokens: int`, `cached_input_tokens: int`, `output_tokens: int`.
    - `StepFinished`: `review_id: ReviewId`, `step: str`, `index: int`, `total: int`, `from_store: bool`.
    - `ReviewInterrupted` and `ReviewFailed`, each: `review_id: ReviewId`, `code: str`, `step: str | None`, `index: int | None`, `known_usd: Decimal`, `unpriced_calls: int`. The cost is the cost so far (system design 8.3).
    - `Event = StepStarted | CallFinished | StepFinished | ReviewInterrupted | ReviewFailed`. `EventSink = Callable[[Event], None]`.
    - `EVENT_NAMES: Mapping[type, str]`: `step_started`, `call_finished`, `step_finished`, `review_interrupted`, `review_failed`.
    - `def event_json(event: Event) -> str`: a dict with `"event"` (its name) and every field, where a `Decimal` becomes its `str`; `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)`.
    - `def stream_sink(stream: TextIO) -> EventSink`: writes `event_json(event) + "\n"` and flushes. The command line passes `sys.stderr` (system design 6.1).
  - **Files:** `src/clause_tracer/cli/events.py`, `src/clause_tracer/cli/tests/test_events.py` (new), `docs/system-design.md` (section 6.1: replace the events sentence with "The engine sends **events** on the same channel. Every event carries `review_id` (owner, 3 Dec 2026, N16): `StepStarted(review_id, step, index, total)`, `CallFinished(review_id, step, attempt, cost_usd, input_tokens, cached_input_tokens, output_tokens)`, `StepFinished(review_id, step, index, total, from_store)`, `ReviewInterrupted(review_id, code, step, index, known_usd, unpriced_calls)` and `ReviewFailed(...)` with the same fields. Cancel names a review. The command-line tool prints the same events to standard error, one JSON object per line.").
  - **Tests first:** `test_every_event_starts_with_review_id` (the first field of each class is `review_id`); `test_event_json_is_one_sorted_line` (`event_json(StepStarted(review_id=ReviewId("review-1"), step="count", index=1, total=2)) == '{"event":"step_started","index":1,"review_id":"review-1","step":"count","total":2}'`); `test_cost_is_written_as_text` (`CallFinished` with `cost_usd=Decimal("0.0010")` gives `"cost_usd":"0.0010"`, and `None` gives `"cost_usd":null`); `test_stream_sink_writes_lines` (two events into an `io.StringIO`: two lines).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** T1, S3; [system design 6.1](../system-design.md#61-the-engine-protocol); N16, Q-B6.
  - **Depends on:** None.

- [x] **S6-M4-T10: `StepSpec` and the cache key (Q-F1, open question 6)**
  - **Build:** Create `src/clause_tracer/cli/steps.py`.
    - `@dataclass(frozen=True, slots=True, kw_only=True) class CallSettings` with `model: str` and `privacy_mode: PrivacyMode`.
    - `class AiCaller(Protocol)` with `def call(self, build: Callable[[CallSettings], AiRequest], *, attempt: int) -> AiReply`.
    - `@dataclass(frozen=True, slots=True, kw_only=True) class StepCall` with `review_id: ReviewId`, `raw: Mapping[RawKind, tuple[bytes, ...]]`, `outputs: Mapping[str, object]` (the outputs of earlier steps, by step name), `ai: AiCaller | None` and `cancel: CancelCheck`.
    - `@dataclass(frozen=True, slots=True, kw_only=True) class StepSpec` with, in this order: `name: str`, `version: int`, `output_shape: type`, `output_many: bool` (the output is `tuple[output_shape, ...]`), `prompt_hash: str | None` (`None` for a code-only step), `raw_inputs: tuple[RawKind, ...]`, `step_inputs: tuple[str, ...]` and `run: Callable[[StepCall], object]`. `__post_init__` raises, in this order: `ValueError("a step name is lower-case letters, digits and _")` unless `re.fullmatch(r"[a-z][a-z0-9_]*", name)`; `ValueError("a step version is 1 or more")`; `ValueError("a step's output is a shape exported from clause_tracer.core")` unless `dataclasses.is_dataclass(output_shape)` and `getattr(clause_tracer.core, output_shape.__name__, None) is output_shape`; `ValueError("a prompt hash is 64 lower-case hex digits")` unless it is `None` or `re.fullmatch(r"[0-9a-f]{64}", prompt_hash)`.
    - `def model_for(settings: Settings, step: str) -> str`: `dict(settings.step_models).get(step, settings.default_model)`.
    - `def input_hashes(spec: StepSpec, raw: Mapping[RawKind, tuple[bytes, ...]], output_bytes: Mapping[str, bytes]) -> dict[str, str | tuple[str, ...]]`: for each kind in `spec.raw_inputs`, the key `f"raw:{kind.value}"` holds the tuple of `hashlib.sha256(payload).hexdigest()` of its payloads in save order; for each name in `spec.step_inputs`, the key `f"step:{name}"` holds `hashlib.sha256(output_bytes[name]).hexdigest()`.
    - `def cache_key(spec: StepSpec, *, model: str | None, privacy_mode: PrivacyMode | None, inputs: Mapping[str, str | tuple[str, ...]]) -> str`: `hashlib.sha256(canonical_json_bytes({"step": spec.name, "version": spec.version, "prompt_hash": spec.prompt_hash, "model": model, "privacy_mode": privacy_mode, "inputs": dict(inputs)})).hexdigest()`. The runner passes `model=None` and `privacy_mode=None` for a code-only step (open question 6).
  - **Files:** `src/clause_tracer/cli/steps.py`, `src/clause_tracer/cli/tests/test_steps.py` (new).
  - **Tests first:** `test_key_hashes_the_named_fields` (the key equals the SHA-256 of `canonical_json_bytes` of the dict written out in the test); `test_key_changes_when_any_input_changes` (**promise test**, testing strategy 4: from one base key, each of these changes the key: the step name, the version, the prompt hash, the model, the privacy mode, one input hash, one more input); `test_null_and_empty_differ` (`model=None` and `model=""` give different keys; `prompt_hash=None` and an `"0" * 64` prompt hash too); `test_input_hashes_keep_save_order` (two payloads in order give a tuple in that order, and swapped give another key); `test_spec_refuses_a_bad_name`, `test_spec_refuses_version_0`, `test_spec_refuses_an_outside_shape` (a test-only dataclass), `test_spec_refuses_a_bad_prompt_hash`; `test_model_for_uses_the_step_model` (`step_models=(("echo", "m2"),)`, `default_model="m1"`: `"echo"` gives `"m2"`, `"count"` gives `"m1"`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** T1, S3, D2; [system design 7](../system-design.md#7-caching-resume-and-cost); ADR 0005; Q-F1; open question 6.
  - **Depends on:** milestone 3 (`canonical_json_bytes`).

- [x] **S6-M4-T11: The runner runs and saves steps**
  - **Build:** Create `src/clause_tracer/cli/runner.py`. It imports `encode` and `decode` from `clause_tracer.adapters.storage.codec` (the one Pydantic box, S6-M3-T3).
    - `@dataclass(frozen=True, slots=True, kw_only=True) class RunDeps` with `store: ReviewStore`, `clock: Clock`, `events: EventSink`, `get_settings: SettingsGetter`, `ai_client: AiClient | None` and `new_record_id: Callable[[], RecordId]`.
    - `def run_steps(review_id: ReviewId, steps: Sequence[StepSpec], deps: RunDeps, cancel: CancelCheck) -> Mapping[str, object]`. It changes no status (N8). Steps:
      1. When `deps.store.load_review(review_id)` is `None`, raise `ReviewNotFoundError({"review_id": review_id})`. When two steps share a name, raise `ValueError("two steps have the same name")`. When a name in `step_inputs` is not the name of an earlier step, raise `ValueError(f"step {spec.name} needs {name}, which does not run before it")`. When a step has a prompt hash and `deps.ai_client` is `None`, raise `ValueError("an AI step needs an AI client")`. All checks come before any step runs.
      2. `ran_again = False`. For each `index, spec` in `enumerate(steps, start=1)`, with `total = len(steps)`:
         - When `cancel()` is true, raise `ReviewCancelled({"review_id": review_id, "step": spec.name, "index": index})`.
         - Send `StepStarted`.
         - `raw` holds `tuple(record.payload for record in deps.store.load_raw(review_id, kind))` for each kind in `spec.raw_inputs`. `inputs = input_hashes(spec, raw, output_bytes)`.
         - A code-only step (`prompt_hash is None`): `model = None`, `privacy_mode = None`. An AI step: `model = model_for(deps.get_settings(), spec.name)`, `privacy_mode` from the review's row.
         - `found = deps.store.load_derived(review_id, cache_key(...))`. When `found` is `None`, the step is an AI step and `ran_again` is false: `latest = deps.store.load_latest_derived(review_id, spec.name)`, and `found = latest` when `latest` is not `None` and `latest.step_version == spec.version` (N5).
         - When `found` is not `None`: `value = decode(found.output, shape, part="derived")`, where `shape: Any` is `tuple[spec.output_shape, ...]` when `output_many`, else `output_shape` (typed `Any`, because a tuple form is not a `type[T]` for mypy); `data = found.output`; `from_store = True`.
         - Otherwise: `ran_again = True`; `value = spec.run(StepCall(review_id=..., raw=raw, outputs=dict(outputs), ai=..., cancel=cancel))`, where `ai` is the caller of S6-M4-T12 for an AI step and `None` for a code-only step. Then check the shape: with `output_many`, `value` is a `tuple` and every item's `type` is `output_shape`; otherwise `type(value) is output_shape`. A wrong shape raises `TypeError(f"step {spec.name} returned the wrong shape")` and nothing is saved. `data = encode(value)`; save `DerivedRecord(record_id=deps.new_record_id(), schema_version=1, review_id=review_id, step=spec.name, step_version=spec.version, cache_key=key, output=data, finished_at=deps.clock.now())`; `from_store = False`.
         - Keep `outputs[spec.name] = value` and `output_bytes[spec.name] = data`; send `StepFinished`.
      3. Return `MappingProxyType(outputs)`.
    - The runner keeps no module-level state (Q-A1 (2)).
  - **Files:** `src/clause_tracer/cli/runner.py`, `src/clause_tracer/cli/tests/steps_for_tests.py` (new), `src/clause_tracer/cli/tests/test_runner.py` (new).
  - **Tests first:** in `steps_for_tests.py`: `def make_row(review_id: str, *, name: str = "Sample review", status: ReviewStatus = ReviewStatus.DRAFT, privacy_mode: PrivacyMode = PrivacyMode.ON) -> ReviewRow` (as the M1 builder, `created_at=last_change=NOW`); `class RecordingSink` (a list of events, and `__call__`); `def make_deps(store: ReviewStore, *, ai_client: AiClient | None = None, settings: Settings | None = None, events: EventSink | None = None) -> RunDeps` (a `FixedClock(NOW)`; record ids `rec-1`, `rec-2` and so on from a counter; by default `Settings(default_model="m1", step_models=(), private_mode_default=True, send_why_notes=False, auto_delete_days=30, data_dir="unused", log_level="info")` through `fixed_settings`); `def count_step(*, version: int = 1, runs: list[str] | None = None) -> StepSpec` (name `count`, code-only, `raw_inputs=(RawKind.PASTED_TEXT,)`, output `Wording` one at a time: `Wording(text=str(sum(len(p) for p in call.raw[RawKind.PASTED_TEXT])), written_by=WrittenBy.CODE)`; each run appends `"count"` to `runs`); `def upper_step(*, runs: list[str] | None = None) -> StepSpec` (name `upper`, code-only, `step_inputs=("count",)`, output `Wording(text=call.outputs["count"].text + "!", written_by=WrittenBy.CODE)`). Each test saves the review row and one `RawRecord` of kind `PASTED_TEXT` with payload `b"Payment is due in 30 days."` first. Tests in `test_runner.py`: `test_steps_run_in_order_and_save_each` (two derived records, events `step_started`, `step_finished`, `step_started`, `step_finished` with `index` 1 and 2 and `total` 2); `test_second_run_loads_from_the_store` (**promise test**, "no step run twice": the second run appends nothing to `runs`, and both `StepFinished` have `from_store=True`); `test_new_version_runs_again`; `test_changed_input_runs_again` (a second `PASTED_TEXT` record: `count` and `upper` run again, because a code step is found by its key only); `test_status_does_not_change` (the row is still a Draft, N8); `test_later_input_is_refused` (`upper` before `count`: `ValueError`, nothing runs); `test_same_name_twice_is_refused`; `test_wrong_shape_is_refused` (a step that returns a `str`: `TypeError`, no derived record); `test_cancel_stops_before_the_next_step` (cancel true after `count` finished: `ReviewCancelled` with `context == {"review_id": "review-1", "step": "upper", "index": 2}`; one derived record); `test_unknown_review_raises`; `test_reviews_share_nothing` (the same step list on `review-1` and `review-2`: each runs once, and each holds its own output).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** D1, D2, T2, T3, S3, B3; [system design 7](../system-design.md#7-caching-resume-and-cost); ADR 0005; N5, N8, Q-A1 (2); closes the known gap of S6-M1-T16.
  - **Depends on:** S6-M4-T5, S6-M4-T9, S6-M4-T10; milestone 3.

- [x] **S6-M4-T12: The AI call, and the stand-in AI step**
  - **Build:** In `runner.py`, `class _StepAiCaller` (satisfies `AiCaller`), built by `run_steps` for each AI step with the review id, the step name, `deps` and `cancel`. `def call(self, build: Callable[[CallSettings], AiRequest], *, attempt: int) -> AiReply`:
    1. `settings = deps.get_settings()`, once for this call (Q-D3). `row = deps.store.load_review(review_id)`. `call_settings = CallSettings(model=model_for(settings, step), privacy_mode=row.privacy_mode)`.
    2. `request = build(call_settings)`. When `request.step`, `request.model` or `request.privacy_mode` differs from the step and `call_settings`, raise `ValueError("the request does not match its step and settings")`.
    3. `sha = request_sha256(request)`. When a record in `deps.store.load_records(review_id)` has `request_sha256 == sha`, a reply that is not `None` and `error_code is None`, return that reply: the call is already paid for, and no event is sent.
    4. When `cancel()` is true, raise `ReviewCancelled({"review_id": review_id, "step": step})`.
    5. `started = deps.clock.now()`. Call `deps.ai_client.complete(request)`. A `ModelServiceError` is saved first, as `AiRecord(..., attempt=attempt, request_sha256=sha, request=request, reply=None, error_code=error.code, started_at=started, finished_at=deps.clock.now())`, and then raised again (system design 8.3: retry records are written before the pause).
    6. Save the `AiRecord` with the reply and `error_code=None`; send `CallFinished` with the reply's usage; return the reply.
    - Each record keeps the model and privacy mode of its request and the provider of its reply (Spec 6.2). The step owns the one reask: it calls again with `attempt=2` (ADR 0005).
    - In `steps_for_tests.py`: `ECHO_PROMPT_HASH = hashlib.sha256(b"echo prompt v1").hexdigest()`. `def echo_step(*, parts: int = 3, version: int = 1) -> StepSpec` (name `echo`, AI step, `prompt_hash=ECHO_PROMPT_HASH`, `raw_inputs=(RawKind.PASTED_TEXT,)`, `output_shape=Wording`, `output_many=True`): for `i` in `1..parts` it calls `call.ai.call(build, attempt=1)`, where `build` returns `AiRequest(step="echo", prompt_id="echo", prompt_version=1, inputs=EchoInputs(clause_id=ClauseId(str(i)), text=f"Part {i}."), messages=(PromptMessage(role="user", text=f"Echo part {i}."),), schema_id="echo-reply", json_schema={"type": "object"}, model=settings.model, privacy_mode=settings.privacy_mode, max_tokens=64)`; it returns the tuple of `Wording(text=reply.text, written_by=WrittenBy.AI)`. `class CountingClient` (satisfies `AiClient`): `requests: list[AiRequest]`; `fail_at: dict[int, ModelServiceError]`, keyed by the 1-based number of the call; `on_call: Callable[[int], None] | None`; each call appends the request, calls `on_call`, raises the error for its number if there is one, else returns `AiReply(raw_body=b"{}", text=request.messages[-1].text, model_used=request.model, provider_used="test", usage=Usage(input_tokens=10, cached_input_tokens=0, output_tokens=5, cost_usd=Decimal("0.0010")), generation_id=f"gen-{n}")`.
  - **Files:** `src/clause_tracer/cli/runner.py`, `src/clause_tracer/cli/tests/steps_for_tests.py`, `src/clause_tracer/cli/tests/test_runner_ai.py` (new).
  - **Tests first:** `test_one_record_and_event_per_call` (3 records, 3 `CallFinished` with `attempt=1` and `cost_usd=Decimal("0.0010")`); `test_resume_pays_for_no_call_twice` (**promise test**, testing strategy 4 and O-53: `fail_at={3: NetworkUnavailableError()}`; the run raises `NetworkUnavailableError`; the store holds 2 records with replies and 1 with `error_code="network_unavailable"`; a second run with a new `CountingClient` sends exactly 1 request, for part 3); `test_failed_call_is_saved_before_the_error`; `test_cancel_between_calls` (`on_call` sets the cancel flag after call 1: `ReviewCancelled` before call 2; a second run sends calls 2 and 3 only); `test_settings_are_read_before_each_call` (a getter that returns `default_model` `m0`, `m1`, `m2` and `m3` in turn; the first is read for the step's key: the three requests carry `m1`, `m2` and `m3`, and the getter is called 4 times); `test_privacy_mode_comes_from_the_review` (row `PrivacyMode.OFF`, `Settings.private_mode_default=True`: every request has `PrivacyMode.OFF`); `test_finished_ai_step_is_kept_after_a_model_change` (**promise test**, N5: a full run with `m1`, then a run with `m2`: 0 requests, `from_store=True`); `test_unfinished_step_after_a_model_change_sends_its_calls_again` (open question 6: fail at call 3 with `m1`, then a run with `m2`: 3 requests, all with `m2`); `test_a_new_version_runs_the_ai_step_again`; `test_request_must_match_its_settings` (a `build` that sets `model="other"`: `ValueError`); `test_records_name_model_privacy_and_provider`.
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** D1, D8, T3, T7, T13; [system design 7, 8.2, 8.3](../system-design.md#7-caching-resume-and-cost); ADR 0005; [Spec 6.2](../spec.md#62-rules-for-every-ai-step); Q-D3, N5; open question 6.
  - **Depends on:** S6-M4-T11.

- [x] **S6-M4-T17: The store moves Running reviews to Interrupted (build before S6-M4-T13)**
  - **Why:** the sweep of S6-M4-T13 would open every review to read its status, so one damaged review in any status would stop every start. A damaged review must also not survive auto-delete (`SECURITY.md`). Owner, 5 Dec 2026.
  - **Build:** This changes stage 1 code and the milestone 3 store.
    - `src/clause_tracer/core/ports.py`, in `ReviewStore`, after `purge_expired`: `def interrupt_running(self) -> tuple[ReviewId, ...]`. Docstring, in the form of the other methods: "Move every Running review to Interrupted." Input: None. Output: the ids of the reviews moved, sorted. Raises: None. The encrypted store raises StorageCorruptError when the database file itself is damaged. Side effects: each Running review becomes Interrupted and its last_change stays; with no Running review nothing changes (I8). The encrypted store finds them by their plain status column; for a review it cannot open, it changes that column only.
    - `src/clause_tracer/core/fakes.py`, `InMemoryReviewStore.interrupt_running`: for every row whose status is `RUNNING`, store `dataclasses.replace(row, status=ReviewStatus.INTERRUPTED)`; return those ids, sorted.
    - `src/clause_tracer/adapters/storage/review_store.py`, `SqlCipherReviewStore.interrupt_running`. All of it is inside one `with self._database.transaction():`.
      1. Select `reviews.review_id` of the rows that have a `review_keys` row (the same join as `list_reviews`) and whose `reviews.status` equals `ReviewStatus.RUNNING.value`.
      2. For each id: in a `try`, `row = self._require_row(review_id)`, then `self._write_row(self._require_key(review_id), dataclasses.replace(row, status=ReviewStatus.INTERRUPTED))`.
      3. `except StorageCorruptError as error`: when `error.context.get("part") == "database"`, raise it again. Otherwise run `UPDATE reviews SET status = ? WHERE review_id = ?` with `ReviewStatus.INTERRUPTED.value`. Do not read or write the blob, `last_change` or `schema_version`.
      4. After the transaction, return every id of step 1, sorted.
  - **Files:** `src/clause_tracer/core/ports.py`, `src/clause_tracer/core/fakes.py`, `src/clause_tracer/core/tests/test_ports.py`, `src/clause_tracer/adapters/storage/review_store.py`, `src/clause_tracer/adapters/tests/test_storage_review_store.py`, `tests/contracts/test_review_store_contract.py`, `src/clause_tracer/core/README.md` (in the `ReviewStore` row add `interrupt_running() -> tuple[ReviewId, ...]` to the methods, and the sentence "`interrupt_running` moves every Running review to Interrupted, keeps its `last_change`, and returns the ids, sorted."; add "`interrupt_running` moves Running reviews to Interrupted" to the `InMemoryReviewStore` row), `docs/system-design.md` (section 3.4, the `ReviewStore` row: the same method, written with `self`, and the same sentence), `src/clause_tracer/adapters/storage/README.md` (after the line about `StorageCorruptError`, add "`interrupt_running` also moves a damaged Running review: it changes the plain status column only, so auto-delete can remove the review when it is due. The review still does not open.").
  - **Tests first:**
    - `test_ports.py`: add `"interrupt_running"` to the `ReviewStore` set of `PORT_METHODS`, and the method to `_StubReviewStore` (it raises `NotImplementedError`).
    - Contract suite, both stores: `test_interrupt_running_moves_only_running_reviews` (add `review-1`, `review-2` and `review-3` with `_add_review`; `set_status` the first two to `RUNNING` at `NOW + timedelta(hours=1)`; the call returns `(ReviewId("review-1"), ReviewId("review-2"))`; those two are `INTERRUPTED` with `last_change == NOW + timedelta(hours=1)`; `review-3` is still `DRAFT` with `last_change == NOW`) and `test_interrupt_running_twice_moves_nothing_more` (one Running review; the second call returns `()`).
    - `test_storage_review_store.py`: add the helper `_damaged_running_review(database, review_id, last_change)`: with `store = _store(database)` as in `_damaged_review`, `store.create_review(make_review_row(review_id, last_change))`, `store.set_status(ReviewId(review_id), ReviewStatus.RUNNING, last_change)`, then set `reviews.blob` to `_DAMAGED_BLOB`. Tests: `test_damaged_running_review_is_interrupted` (`last_change=NOW`; the call returns `(ReviewId("review-1"),)`; `_plain_columns` is `("interrupted", NOW.isoformat())`; `load_review` still raises `StorageCorruptError`); `test_damaged_interrupted_review_is_purged_when_due` (`last_change=NOW - timedelta(days=31)`; after the call, `purge_expired(NOW, 30)` returns `(ReviewId("review-1"),)`); `test_damaged_draft_does_not_stop_the_sweep` (`_damaged_review` for `review-1`, and a healthy Running `review-2`; the call returns `(ReviewId("review-2"),)`; the status column of `review-1` is still `"draft"`); `test_running_review_with_a_damaged_key_is_interrupted` (a healthy Running review whose `review_keys.wrapped_key` is set to `_DAMAGED_BLOB`; the call returns its id and the status column is `"interrupted"`); `test_database_damage_stops_the_sweep` (a healthy Running review; `monkeypatch.setattr(SqlCipherReviewStore, "_require_row", ...)` with a function that raises `StorageCorruptError({"part": "database"})`; the call raises it, and the status column is still `"running"`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0. If a test cannot pass as written, stop and report.
  - **Rules:** D5, I8, S3, T12; ADR 0006; `SECURITY.md`.
  - **Depends on:** milestone 3.

- [x] **S6-M4-T13: A sent run, its status and the start-up sweep**
  - **Build:** In `runner.py`:
    - `@dataclass(frozen=True, slots=True, kw_only=True) class RunResult` with `status: ReviewStatus`, `error: BaseException | None`, `step: str | None`, `index: int | None` and `cost: CostTotal`.
    - `def run_sent_review(review_id: ReviewId, steps: Sequence[StepSpec], deps: RunDeps, cancel: CancelCheck) -> RunResult`. When the row is missing, raise `ReviewNotFoundError({"review_id": review_id})`; when its status is not `RUNNING`, raise `ValueError("a sent review runs only while it is running")`. Run `run_steps` with a sink that passes each event on to `deps.events` and remembers the `step` and `index` of the last `StepStarted`. The step and index of the result are those of a `ReviewCancelled` context when it holds them, else those remembered. Then:
      - no error: `set_status(READY_TO_CHECK)`;
      - `ModelServiceError` or `ReviewCancelled`: `set_status(INTERRUPTED)` and send `ReviewInterrupted`;
      - any other `ClauseTracerError`: `set_status(FAILED)` and send `ReviewFailed` with its code;
      - any other `Exception`: `set_status(FAILED)` and send `ReviewFailed` with code `"internal"` (O-94: the stage 7 detector raises, and lands here).
      - Each `set_status` uses `deps.clock.now()`. `cost = total_cost(deps.store.load_records(review_id))`, read after the status is written, and put in the event and the result. The error is returned in `RunResult.error`, never raised, so the command line maps it to its exit code and words.
    - `def sweep_running(store: ReviewStore, lock: EngineLock) -> tuple[ReviewId, ...]`. When `lock.held` is false, raise `ValueError("the sweep needs the engine lock")`. Otherwise return `store.interrupt_running()` (S6-M4-T17). It opens no review itself, so a damaged review does not stop the start (Q-A1 (4); system design 8.1). This move does not restart the auto-delete clock.
  - **Files:** `src/clause_tracer/cli/runner.py`, `src/clause_tracer/cli/tests/test_review_run.py` (new), `docs/system-design.md` (section 8.1: replace "The runner writes the status row after each step, so a crash leaves the review Interrupted, never half-finished." with "The runner saves each step's output when the step finishes. A review stays Running until its last step finishes; a crash leaves it Running, and at the next start-up, while it holds the engine lock, the engine moves every Running review to Interrupted (owner, 3 Dec 2026, Q-A1). For a review it cannot open, it changes the plain status only, so auto-delete still removes it (owner, 5 Dec 2026).").
  - **Tests first:** each test makes a row with `status=ReviewStatus.RUNNING` through `create_review` and `set_status`. `test_finished_run_is_ready_to_check` (steps `count` and `echo`); `test_model_error_interrupts` (`fail_at={2: NoCreditError()}`: `INTERRUPTED`, a `review_interrupted` event with `code="no_credit"`, `index=2`, `known_usd=Decimal("0.0010")`, `unpriced_calls=1`); `test_rate_limit_interrupts_and_keeps_the_wait` (`RateLimitedError(retry_after_seconds=30)`: `INTERRUPTED`, and `result.error.retry_after_seconds == 30`); `test_cancel_interrupts_with_the_cost_so_far`; `test_project_error_fails_with_its_code` (a step that raises `EmptyInputError()`: `FAILED`, `review_failed` with `code="empty_input"`); `test_other_error_fails_as_internal` (a step that raises `RuntimeError(ERROR_CANARY)`: `FAILED`, `code="internal"`, and no event line holds `ERROR_CANARY`); `test_resume_after_interrupt_finishes` (after the model error, `set_status(RUNNING)` and a new run with a client that does not fail: `READY_TO_CHECK`, and the client got only the unsent calls); `test_draft_review_is_refused`; `test_sweep_moves_running_reviews` (two Running and one Draft: the two become `INTERRUPTED`, the Draft stays, and each `last_change` is unchanged); `test_sweep_needs_the_lock` (an `EngineLock` that was never entered).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I5, I6, I8, T13; [Spec 6.3](../spec.md#63-review-statuses); [system design 6.4, 8.1, 8.3](../system-design.md#64-errors); Q-A1 (4), Q-B2, Q-B6, N6, O-94.
  - **Depends on:** S6-M4-T8, S6-M4-T12, S6-M4-T17.

- [x] **S6-M4-T14: Logs, "Copy error details" and the leak tests (Q-B3)**
  - **Build:** Create `src/clause_tracer/cli/logs.py`.
    - `LOG_DIR_NAME = "logs"`, `LOG_FILE_NAME = "clause-tracer.log"`, `LOG_MAX_BYTES = 1_000_000` and `LOG_BACKUPS = 3`, each marked `[Assumption]` in a comment. `LOGGER_NAME = "clause_tracer"`.
    - `def open_log(data_dir: Path, level: str) -> logging.Logger`: makes `data_dir / LOG_DIR_NAME` with `mode=0o700` and `exist_ok=True`; takes `logging.getLogger(LOGGER_NAME)`, removes and closes its handlers, sets `propagate = False` and the level (`level.upper()`); adds `logging.handlers.RotatingFileHandler(path, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8", delay=True)` with the format `"%(asctime)s %(levelname)s %(message)s"` (Context7, CPython `RotatingFileHandler`, 3 Dec 2026).
    - `def close_log(logger: logging.Logger) -> None`: removes and closes every handler of the logger. Every test that calls `open_log` calls `close_log` at its end, in a `try`/`finally` or a fixture, because the shared logger keeps its files open on Windows.
    - `def log_event(logger: logging.Logger, event: Event) -> None`: `logger.info("%s", event_json(event))`.
    - `def log_error(logger: logging.Logger, *, error: BaseException, exit_code: ExitCode, review_id: ReviewId | None, step: str | None) -> None`: `logger.error("error code=%s class=%s exit=%d review=%s step=%s", code, type(error).__name__, int(exit_code), review_id or "-", step or "-")`, where `code` is `shown_code(*words_key(error))`. It never logs `str(error)`, `error.args`, the context or a traceback, because they can hold contract text.
    - `def error_details(*, version: str, step: str | None, code: str) -> str`: exactly `f"Clause Tracer {version}\nStep: {step or 'none'}\nCode: {code}"` (Spec 8.3: the app version, the step and the error code only).
    - `def report_error(error: BaseException, *, stream: TextIO, logger: logging.Logger | None, version: str, values: Mapping[str, str | int], review_id: ReviewId | None = None, step: str | None = None, draft: bool = False) -> ExitCode`: `exit_code = exit_code_for(error)`; `key, variant = words_key(error, draft=draft)`; write `message_line(key, variant, values) + "\n"` to `stream`; for exit codes 1, 3, 4 and 5, also write `"\n" + error_details(version=version, step=step, code=shown_code(key, variant)) + "\n"`; when `logger` is not `None`, call `log_error`; return `exit_code`. Milestone 5's `main` calls it inside its own `except Exception`, so Python's default hook never prints a traceback.
  - **Files:** `src/clause_tracer/cli/logs.py`, `src/clause_tracer/cli/tests/test_logs.py` (new), `tests/test_leaks.py` (new).
  - **Tests first:** in `test_logs.py`: `test_log_lives_in_the_data_folder`; `test_log_rotates` (with `LOG_MAX_BYTES` patched to 200 and enough lines: `clause-tracer.log.1` exists and no more than 4 files); `test_error_entry_holds_codes_only` (`RuntimeError("Heron9Canary")`: the line holds `code=internal class=RuntimeError exit=1` and no `Heron9Canary`); `test_error_details_text` (the exact three lines); `test_report_error_prints_words_details_and_logs` (`StorageCorruptError({"part": "database"})` with `values={}`, `version="0.0.0"`, `step=None`: exit 5, the stream holds the ux-copy words, `Code: storage_corrupt` and the details block; the log has one error line); `test_interrupt_prints_no_details` (`ReviewCancelled()` with `values={"id": "review-1", "n": 2}`: exit 6, no `Step:` line); `test_no_log_before_settings` (`logger=None` works). In `tests/test_leaks.py` (**promise test**, testing strategy 8, "Leaks in requests and logs", log and error-details part; O-55; the request-body part waits for stage 9): with an `InMemoryReviewStore`, a review row named `REVIEW_NAME_CANARY`, a `PASTED_TEXT` raw record holding `CONTRACT_CANARY`, events sent to both a `stream_sink(io.StringIO())` and `log_event`, with `open_log(tmp_path, "info")` (and `close_log` at the end), run three sent reviews: one that fails with a step raising `RuntimeError(f"{ERROR_CANARY} {CONTRACT_CANARY}")`, one interrupted by `NoCreditError({"step": "echo"})`, and one cancelled. Call `report_error` into a second `io.StringIO` for the failed run (`values={}`) and the cancelled run (`values={"id": "review-1", "n": 2}`) only; a model-service error has no words before stage 9, so the `NoCreditError` run counts for the log and the events only. Join every log file, the event stream and the error stream into one text. Assert that no canary appears in it, compared after `casefold()` and again with every white-space character removed. **Positive controls:** the raw record loaded from the store holds `CONTRACT_CANARY` (the data was there), and the joined text holds `"review-1"` and `"code=internal"` (the logs were written).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I7, T13, D4; [Spec 8.3](../spec.md#83-stored-data); [system design 9.1](../system-design.md#91-trust-boundaries) ("Engine → logs"); [testing strategy 8](../testing-strategy.md#8-privacy-and-security-tests); Q-B3, O-33, O-34, O-55, O-89.
  - **Depends on:** S6-M4-T6, S6-M4-T7, S6-M4-T13.

- [x] **S6-M4-T15: The composition root**
  - **Build:** Create `src/clause_tracer/cli/_wiring.py` (ADR 0005: the one place that builds adapters):
    - `class SystemClock` (satisfies `Clock`): `now()` returns `datetime.now(UTC)` (system design 3.1: the real clock is standard library, in `cli`).
    - `class CancelFlag`: holds a `threading.Event`; `def set(self) -> None`; `def __call__(self) -> bool` returns whether it is set. One flag per run, so a cancel names one review (N16). Milestone 5 sets it from Ctrl+C.
    - `def new_record_id() -> RecordId`: `RecordId(uuid.uuid4().hex)`.
    - `def build_run_deps(*, store: ReviewStore, settings: Settings, events: EventSink, ai_client: AiClient | None, clock: Clock | None = None) -> RunDeps`: `get_settings=fixed_settings(settings)`, `clock=clock or SystemClock()`, `new_record_id=new_record_id`. The steps and the AI client are passed in, so milestone 5 adds the real steps and its end-to-end test passes the stand-in step without changing this function.
  - **Files:** `src/clause_tracer/cli/_wiring.py`, `src/clause_tracer/cli/tests/test_wiring.py` (new).
  - **Tests first:** `test_system_clock_is_utc`; `test_cancel_flag`; `test_record_ids_are_new` (two calls differ; each is 32 hex digits); `test_built_deps_run_the_stand_in_step` (an `InMemoryReviewStore`, a Running review, `count_step()` and `echo_step()`, a `CountingClient`: `run_sent_review` gives `READY_TO_CHECK`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** B3, T2, I13; ADR 0005; O-105.
  - **Depends on:** S6-M4-T13.

- [x] **S6-M4-T18: The killed-holder test waits for Windows to free the lock**
  - **Why:** `test_killed_holder_frees_the_lock` failed once on the Windows runner (5 Dec 2026, commit `5ec3f6d`): it asked for the lock right after `child.wait()` and got `EngineBusyError`. Neither the lock code nor the test had changed since they passed. Microsoft, `LockFileEx`, "Remarks" (read 5 Dec 2026): when a process ends with a file locked, Windows unlocks it, but the time that takes depends on available system resources.
  - **Build:** Only the test file changes. `engine_lock.py` does not change.
    - In `src/clause_tracer/cli/tests/test_engine_lock.py`, import `time` and add the helper `_enter_within(lock: EngineLock, seconds: float) -> None`. It takes a deadline of `time.monotonic()` plus `seconds`, then calls `lock.__enter__()` in a loop and returns when the call works. When the call raises `EngineBusyError`, it raises that error again if `time.monotonic()` has reached the deadline, and otherwise sleeps 0.1 seconds and tries again.
    - In `test_killed_holder_frees_the_lock`, replace the final `with` block (after the `finally` that kills the child) with: make `lock = EngineLock(tmp_path)`, call `_enter_within(lock, 10.0)`, then assert `lock.held` inside a `try` whose `finally` calls `lock.__exit__(None, None, None)`.
  - **Files:** `src/clause_tracer/cli/tests/test_engine_lock.py`.
  - **Tests first:** the change above. No other test changes, and the check that a held lock is refused stays as it is.
  - **Done when:** the test passes here and both CI runners pass.
  - **Rules:** T2, I8; Q-A1.
  - **Depends on:** S6-M4-T8.

- [x] **S6-M4-T16: The `cli` README and the docs**
  - **Build:** Docs only.
    - `src/clause_tracer/cli/README.md`: new sections "The runner" (`StepSpec`, `run_steps`, `run_sent_review`, `sweep_running`, `RunDeps`, `RunResult`; the output rule; N8), "The cache key" (the six fields, `null` for unused fields, the input hashes, and the rule that a finished AI step is kept by name while nothing before it ran again; this closes ADR 0005 action item 3), "The call and the parse" (found again by request hash; a failed call is saved before its error; the step owns the reask; after a model change, an unfinished AI step sends its calls again), "Events", "Exit codes" (the table of S6-M4-T6), "Words" (`words.py` equals ux-copy 4.19), "Settings" (the file, its folders and defaults, and the getter), "The engine lock" (with the Windows limit of S6-M4-T18: a command started just after an engine crashed can get `engine_busy` for a short time), "Logs and error details" (what a log line may hold). Every new public name in backticks.
    - `docs/adr/0005-engine-runner-shapes-and-ports.md`: tick action item 3, and add "## Amendment (3 Dec 2026): the runner's step shape and key" with four bullets: `StepSpec` also carries `output_shape`, `output_many`, `prompt_hash`, `raw_inputs` and `step_inputs`, and a step's output is a shape of `core` or a tuple of one; the key is the SHA-256 of the canonical JSON of six named fields, and a field a step does not use is `null` (Q-F1, open question 6); a finished AI step is kept by its name while nothing before it ran again, whatever the current model (N5); one engine per data folder holds a lock file (Q-A1).
    - `docs/system-design.md`: section 6.2, after the exit-code sentence, add "`ReviewNotFoundError` gives 2, `StarterPlaybookError` and `DuplicateRecordError` give 1, `WrongPassphraseError` and `EngineBusyError` give 5 (owner, 3 Dec 2026)."; section 6.4, at the end, add "The log and the \"Copy error details\" text hold the code, the class name, ids, counts and costs, never an error's message or a traceback (owner, 3 Dec 2026, Q-B3)."; section 7, after the first paragraph, add "A finished AI step is also kept by its name while nothing before it ran again, so Resume never pays again for a finished step after a model change (owner, 3 Dec 2026, N5). A field of the key that a step does not use is `null`."; section 15.6, under "Not yet decided", replace the "Several reviews open at once" bullet with "**Several reviews open at once:** the engine part is decided (owner, 3 Dec 2026, Q-A1): one engine per data folder, held by a lock; the runner works per review; every event carries the review id; a Running review left by a crash becomes Interrupted at start-up. How many reviews run at once, and what a closed tab does, is decided in stage 12 (Spec 13)."; section 15.12, under "Builds", add "How many reviews run at once and what closing a tab does (Q-A1, interface part)."
    - `docs/spec.md` section 13: on the line "Several reviews open at once", add "The engine part is decided (3 Dec 2026, system design 15.6); the interface part stays open for stage 12."
    - `docs/adr/0009-desktop-shell-protocol-and-packaging.md`: at the end, add "## Note (3 Dec 2026)" with one line: "Terminating the engine after a timeout applies only when the whole app closes; a cancel stops one review (stage 6 plan, Q-A1)."
  - **Files:** the five files above.
  - **Done when:** every link added resolves; `scripts/copy_lint.py` shows 0 FAIL; `scripts/check.sh` exits 0.
  - **Rules:** S3; [WRITING_DOCS.md](../../WRITING_DOCS.md) section 9; O-67; Q-A1, N16.
  - **Depends on:** S6-M4-T1 to S6-M4-T15, S6-M4-T17 and S6-M4-T18.

**Fix tasks after the milestone 4 code review (owner, 5 Dec 2026).** Build S6-M4-T19 to T25 in this order, one commit each, with the footer `Task: S6-M4-Tn`. For each task, write the tests first and see the new ones fail (a test marked "guard" passes before and after), then change the code. **Done when, for every one of these tasks:** `.venv/bin/ruff check`, `.venv/bin/ruff format --check`, `.venv/bin/mypy src`, `.venv/bin/lint-imports`, `.venv/bin/python scripts/copy_lint.py` and the touched test files pass; GitHub runs the full check. Do not run `scripts/check.sh` on the owner's computer. If a test cannot pass as written, stop and report.

- [x] **S6-M4-T19: A finished AI step is kept only while its inputs are unchanged**
  - **Why:** the runner remembered "an earlier step ran again" for one run only. After an interrupted run, the next run kept an AI output that was made from older inputs. This task replaces the `ran_again` rule of S6-M4-T11.
  - **Build:**
    - `steps.py`: `def input_key(spec: StepSpec, inputs: Mapping[str, str | tuple[str, ...]]) -> str` returns `cache_key(spec, model=None, privacy_mode=None, inputs=inputs)`. Docstring: "The key of an AI output without its model and privacy mode (N5)."
    - `runner.py`, `run_steps`: remove `ran_again` and the call of `load_latest_derived`. After `found = deps.store.load_derived(review_id, key)`, set `is_missing_ai_output = found is None and spec.prompt_hash is not None`; when it is true, `found = deps.store.load_derived(review_id, input_key(spec, inputs))`.
    - `runner.py`, when the step runs: after the shape check and `data = encode(value)`, a code step saves one `DerivedRecord` under `key`, as now. An AI step (`prompt_hash is not None`) saves two, in this order: first under `input_key(spec, inputs)`, then under `key`. Each has its own `deps.new_record_id()` and `deps.clock.now()`, and the same other fields. A code step never uses `input_key`: its two keys are the same.
  - **Files:** `src/clause_tracer/cli/steps.py`, `src/clause_tracer/cli/runner.py`, `src/clause_tracer/cli/tests/steps_for_tests.py`, `src/clause_tracer/cli/tests/test_runner_ai.py`, `src/clause_tracer/core/ports.py`, `src/clause_tracer/cli/README.md`, `docs/adr/0005-engine-runner-shapes-and-ports.md`, `docs/system-design.md`.
  - **Tests first:**
    - In `steps_for_tests.py`: `def judge_step() -> StepSpec`: name `judge`, version 1, `output_shape=Wording`, `output_many=False`, `prompt_hash=hashlib.sha256(b"judge prompt v1").hexdigest()`, `raw_inputs=()`, `step_inputs=("count",)`. Its run raises `TypeError` when `call.ai` is `None` or `call.outputs["count"]` is not a `Wording`. It calls `call.ai.call(build, attempt=1)` once; `build` returns `AiRequest(step="judge", prompt_id="judge", prompt_version=1, inputs=EchoInputs(clause_id=ClauseId("1"), text=count.text), messages=(PromptMessage(role="user", text=f"Judge {count.text}."),), schema_id="echo-reply", json_schema={"type": "object"}, model=settings.model, privacy_mode=settings.privacy_mode, max_tokens=64)`. It returns `Wording(text=reply.text, written_by=WrittenBy.AI)`.
    - `test_old_answer_is_not_kept_after_an_interrupted_run`: run `[count_step(), judge_step()]` (the judge output is `"Judge 26."`). Save a second `PASTED_TEXT` record `raw-2` with payload `b"Second text."`. Run again with a client whose `fail_at={1: NetworkUnavailableError()}`: it raises. Run a third time with a new client: that client got exactly 1 request, with message `"Judge 38."`, and the judge output is `"Judge 38."`.
    - `test_ai_step_is_kept_when_an_earlier_step_gives_the_same_output`: run `[count_step(), judge_step()]`; then run `[count_step(version=2), judge_step()]` with a new client, settings with model `m2` and a new sink: 0 requests, and the two `StepFinished` have `from_store` `[False, True]`.
    - `test_ai_step_runs_again_when_its_raw_input_changes`: run `[echo_step()]`; save `raw-2` as above; run again with a new client and sink: the `StepFinished` has `from_store=False`, and the client got 0 requests, because each call is found by its request hash.
    - `test_step_is_kept_after_the_settings_changed_during_it` (guard): run `[echo_step()]` with the getter of `test_settings_are_read_before_each_call` (`m0` to `m3`); then run with a new client and `get_settings` that returns model `m9`: 0 requests and `from_store=True`.
    - The tests that exist stay unchanged and pass.
  - **Docs:**
    - `ports.py`, `load_latest_derived`: the "Side effects" line becomes "Side effects: None."
    - `cli/README.md`, "The cache key": replace the sentence that starts "A finished AI step is also found by its name" with: "A finished AI step is kept while its inputs are unchanged, whatever the current model or privacy mode, so Resume never pays again for a finished step after a model change (N5). Its output is saved twice: under its full key, and under its input key, which is the same six fields with `model` and `privacy_mode` null (`input_key`). A run tries the full key first, then the input key. A changed input, step version or prompt hash runs the step again. This closes ADR 0005 action item 3."
    - ADR 0005, the amendment "the runner's step shape and key": replace the bullet "A finished AI step is kept by its name while nothing before it ran again" with "- **A finished AI step is kept while its inputs are unchanged**, whatever the current model or privacy mode (N5; changed 5 Dec 2026). Its output is also saved under an input key: the same six fields with `model` and `privacy_mode` null."
    - `system-design.md` section 7, first paragraph: replace "**The runner** is about 200 lines of plain Python in `cli`" with "**The runner** is plain Python in `cli`"; replace `StepSpec(name, version, run)` with `StepSpec(name, version, output_shape, output_many, prompt_hash, raw_inputs, step_inputs, run)`; replace the sentence that starts "A finished AI step is also kept by its name" with "A finished AI step is also saved under a key with no model and no privacy mode, so it is kept while its inputs are unchanged and Resume never pays again for it after a model change (owner, 3 Dec 2026, N5; changed 5 Dec 2026)."
  - **Rules:** D2, T13; N5; open question 6; ADR 0005.
  - **Depends on:** S6-M4-T12.

- [x] **S6-M4-T20: The strict JSON gate refuses long numbers and lone surrogates**
  - **Build:**
    - `strict_json.py`: `MAX_INT_DIGITS = 100  # [Assumption]`. Pass `parse_int=_bounded_int` to `json.loads`. `_bounded_int(text: str) -> int` raises `StrictJsonError("number_too_long")` when `len(text.lstrip("-")) > MAX_INT_DIGITS`, else returns `int(text)`.
    - `strict_json.py`: after `json.loads` succeeds, call `_refuse_lone_surrogates(value)` and then return the value. `_refuse_lone_surrogates(value: object) -> None` walks with an explicit list used as a stack (no recursion): for a `str`, call `.encode()` and turn `UnicodeEncodeError` into `StrictJsonError("lone_surrogate") from None`; for a `dict`, add its keys and its values; for a `list`, add its items.
    - `settings_file.py`, `except ValidationError`: when `error.errors()[0]["loc"]` is empty, raise `ConfigError({"reason": "unreadable"}) from None`; otherwise as now.
  - **Files:** `src/clause_tracer/cli/strict_json.py`, `src/clause_tracer/cli/settings_file.py`, `src/clause_tracer/cli/tests/test_strict_json.py`, `src/clause_tracer/cli/tests/test_settings_file.py`, `src/clause_tracer/cli/README.md` (section "Settings", add: "The strict JSON gate also refuses a whole number of more than 100 digits and text with a lone surrogate.").
  - **Tests first:** `test_very_long_number_is_refused` (`b'{"a":' + b"9" * 5000 + b"}"` gives `number_too_long`); `test_lone_surrogate_is_refused` (`b'"\\ud800"'`, `b'{"a":["x","\\udfff"]}'` and `b'{"\\ud800":1}'` give `lone_surrogate`); `test_surrogate_pair_is_read` (guard: `b'"\\ud83d\\ude00"'` gives `"\U0001f600"`); in `test_settings_file.py`, `test_values_the_gate_refuses_are_unreadable` (the file bytes `b'{"auto_delete_days": ' + b"9" * 5000 + b"}"`, `b'{"data_dir": "/x/\\ud800"}'` and `b'{"\\ud800": 1}'` each give the context `{"reason": "unreadable"}`) and `test_error_with_no_place_is_unreadable` (the file holds `{}`; `monkeypatch.setattr("clause_tracer.cli.settings_file.load_strict_json", lambda data: {"\ud800": 1})`; the context is `{"reason": "unreadable"}`).
  - **Rules:** I9; [Spec 8.4](../spec.md); Q-A2.
  - **Depends on:** S6-M4-T5.

- [x] **S6-M4-T21: An unreadable settings folder and a NUL in `data_dir` are settings errors**
  - **Build:** in `settings_file.py`:
    - `load_settings` starts with `file = _read_file(path)` and no longer calls `path.exists()`.
    - `_read_file`: in the `try` around `path.read_bytes()`, `except (FileNotFoundError, NotADirectoryError): return _SettingsFile()` comes first; `except OSError` raises `ConfigError({"reason": "unreadable"}) from None`, as now.
    - In `load_settings`: `is_bad_data_dir = file.data_dir is not None and ("\x00" in file.data_dir or not Path(file.data_dir).is_absolute())`; when true, raise `ConfigError({"setting": "data_dir"})`.
  - **Files:** `src/clause_tracer/cli/settings_file.py`, `src/clause_tracer/cli/tests/test_settings_file.py`.
  - **Tests first:** `test_file_that_may_not_be_read_is_unreadable` (`monkeypatch.setattr(Path, "read_bytes", ...)` with a function that raises `PermissionError`; `load_settings(folders / SETTINGS_FILE_NAME)` gives `{"reason": "unreadable"}`); `test_file_in_place_of_the_folder_gives_the_defaults` (guard: `folders / "plain"` is a file; `load_settings(folders / "plain" / SETTINGS_FILE_NAME) == _defaults()`); `test_nul_in_data_dir_is_refused` (`data_dir` is `str(folders) + "\x00"`: the context is `{"setting": "data_dir"}`).
  - **Rules:** I9; open question 8.
  - **Depends on:** S6-M4-T20.

- [x] **S6-M4-T22: A sent run that started always returns its result**
  - **Why:** an error while the status or the cost was written or read escaped `run_sent_review`, and no last event was sent.
  - **Build:**
    - `events.py`: in `ReviewInterrupted` and `ReviewFailed`, `known_usd: Decimal | None` and `unpriced_calls: int | None`.
    - `runner.py`: `RunResult.cost: CostTotal | None`. In `run_sent_review`, the run itself, the choice of `step` and `index` and the choice of `status` stay as now. Then:
      1. `set_status` inside `try`; `except Exception as caught:` set `error = caught` (it replaces the run's error) and `status = ReviewStatus.RUNNING`, which the store still holds.
      2. `cost: CostTotal | None = None`; inside `with contextlib.suppress(Exception):`, `cost = total_cost(deps.store.load_records(review_id))`. A failure here changes neither `error` nor `status`. The cost is never reported as zero when it cannot be read (N18).
      3. Choose the last event from `error` as now. `known_usd` and `unpriced_calls` are `None` when `cost` is `None`. Send it inside `with contextlib.suppress(Exception):`.
      4. Return the `RunResult`. The function now raises only before the run starts (no row, or not Running). An event that fails during the run still fails the run, as now.
  - **Files:** `src/clause_tracer/cli/runner.py`, `src/clause_tracer/cli/events.py`, `src/clause_tracer/cli/tests/test_review_run.py`, `src/clause_tracer/cli/README.md`, `docs/system-design.md`.
  - **Tests first:** in `test_review_run.py`, add `class _BreakingStore(InMemoryReviewStore)` with `break_records = False` and `break_status = False`; `load_records` raises `StorageCorruptError({"part": "ai_record"})` when `break_records`, `set_status` raises `StorageCorruptError({"part": "review_row"})` when `break_status`, else each calls the parent. Give `_store` the parameter `store: InMemoryReviewStore | None = None`, filled instead of a new one when given. Call `_store(breaking)`, then `_running(breaking)`, then set the flag.
    - `test_unreadable_ai_records_give_no_cost` (`break_records`, steps `[echo_step()]` with a `CountingClient`: status `FAILED`, the error is a `StorageCorruptError`, `cost is None`, the last event is a `ReviewFailed` with `code="storage_corrupt"`, `known_usd is None`, `unpriced_calls is None`).
    - `test_failed_status_write_after_a_good_run` (`break_status`, `[count_step()]`: result status `RUNNING`, the error is a `StorageCorruptError`, the last event is a `ReviewFailed`, the stored row is still `RUNNING`).
    - `test_failed_status_write_replaces_the_run_error` (`break_status`, a step that raises `RuntimeError`: the error is a `StorageCorruptError`).
    - `test_last_event_that_fails_is_dropped` (a sink that raises `BrokenPipeError` for `ReviewInterrupted` only; `[echo_step()]` with `fail_at={1: NoCreditError()}`: status `INTERRUPTED`, the error is the `NoCreditError`).
    - `test_event_that_fails_during_the_run_fails_it` (a sink that raises `BrokenPipeError` for every event; `[count_step()]`: the call returns, status `FAILED`, the error is a `BrokenPipeError`).
    - mypy: add the line `assert result.cost is not None` before the first use of `result.cost` in `test_finished_run_is_ready_to_check` and in `test_cancel_interrupts_with_the_cost_so_far`. No expected value changes.
  - **Docs:** `cli/README.md`, the `run_sent_review` paragraph: replace "It returns the error in `RunResult.error` and never raises it" with "Once the run has started it returns the error in `RunResult.error` and does not raise it. When the status cannot be written, the result's status is Running, which the next start-up sweep moves to Interrupted, and that store error replaces the run's error. When the AI records cannot be read, `cost` and the event's cost fields are null. A last event the sink cannot take is dropped". `system-design.md` section 6.1, after "and `ReviewFailed(...)` with the same fields.": add "Their cost fields are null when the stored AI records cannot be read (owner, 5 Dec 2026)."
  - **Rules:** I5, I6, I8, N18, T13.
  - **Depends on:** S6-M4-T19.

- [x] **S6-M4-T23: A code with no words yet gets the general words**
  - **Why:** the words of the model-service codes come in stage 9. Until then `report_error` raised `KeyError` for them.
  - **Build:** in `words.py`, `_text_for` returns the row `(key, variant)`, else the row `(key, None)`, else `_WORDS[("internal", None)]`. The code shown stays the error's own code, and its exit code does not change.
  - **Files:** `src/clause_tracer/cli/words.py`, `src/clause_tracer/cli/tests/test_words.py`, `src/clause_tracer/cli/tests/test_logs.py`, `docs/ux-copy.md` (section 4.19, the `internal` row, "When" cell: add "; also, for now, any code that has no words yet").
  - **Tests first:** `test_code_with_no_words_gets_the_general_words` (`message_line("no_credit", None, {})` equals `message_line("internal", None, {}).replace("Code: internal", "Code: no_credit")`); in `test_logs.py`, `test_report_error_for_a_code_with_no_words` (`report_error(NoCreditError(), stream=..., logger=None, version="0.0.0", values={})` returns `ExitCode.MODEL_SERVICE`, and the stream holds `Code: no_credit`). In `test_every_stage_6_code_has_words`, so that the fallback cannot hide a missing row, add before the `words_for` line: `key, variant = words_key(leaf())`, `has_row = (key, variant) in WORDS or (key, None) in WORDS`, `assert has_row, key` (guard). `test_no_model_service_words_yet` stays.
  - **Rules:** I7, T13; open question 7.
  - **Depends on:** S6-M4-T7, S6-M4-T14.

- [x] **S6-M4-T24: The leak test uses the plan's canaries**
  - **Build:** in `tests/test_leaks.py` set `CONTRACT_CANARY = "Kestrel7Canary"`, `REVIEW_NAME_CANARY = "Osprey4Canary"` and `ERROR_CANARY = "Heron9Canary"` (the shared names of this milestone). Nothing else changes.
  - **Files:** `tests/test_leaks.py`.
  - **Tests first:** none new; `tests/test_leaks.py` passes.
  - **Rules:** T13.
  - **Depends on:** S6-M4-T14.

- [x] **S6-M4-T25: Name the compound conditions**
  - **Build:** behaviour does not change.
    - `runner.py`, `_StepAiCaller.call`: replace `if record.reply is None or record.error_code is not None: continue` with two simple guards, in this order: `if record.reply is None: continue`, then `if record.error_code is not None: continue`. The next line stays `return record.reply`.
    - `cli/README.md`, the `run_sent_review` paragraph: replace "does not raise it. When the status" with "does not raise it, so the command line maps it to its exit code and words. When the status", and replace "A last event the sink cannot take is dropped, so the command line maps the error to its exit code and words." with "A last event the sink cannot take is dropped."
    - `docs/system-design.md` section 6.1: replace "when the stored AI records cannot be read (owner, 5 Dec 2026)." with "when the stored AI records cannot be read (S6-M4-T22, 5 Dec 2026)."
    - `runner.py`, `_check_steps`: `is_missing_client = needs_ai and deps.ai_client is None`.
    - `words.py`, `variant_of`: `names_a_part = "part" in error.context or "paragraphs" in error.context`.
    - `words.py`, `words_key`: first `if not isinstance(error, ClauseTracerError): return ("internal", None)`; then `is_app_fault = isinstance(error, (DuplicateRecordError, StarterPlaybookError))` and `if is_app_fault: return ("internal", None)`. This keeps the type narrowing that mypy needs.
  - **Files:** `src/clause_tracer/cli/runner.py`, `src/clause_tracer/cli/words.py`, `src/clause_tracer/cli/README.md`, `docs/system-design.md`.
  - **Tests first:** none new; the `cli` tests pass.
  - **Rules:** `AGENTS.md` ("Put complex conditions into well-named boolean variables").
  - **Depends on:** S6-M4-T19, S6-M4-T23.

### M5: Playbook files and the commands

When this milestone is done, on the Spec 14.5 sample `clause-tracer review` saves an encrypted Draft; `privacy --review <id>` shows the list and `--confirm` confirms it; `send --review <id>` takes the snapshot and moves it through Running to Ready to check; `list` shows the review; and a fixed clock deletes it on schedule. An end-to-end test in `tests/` proves interrupt and resume with a test-only stand-in step; a user cannot do this from the command line in stage 6, because stage 6 has no AI step.

**Decisions this milestone builds on** (owner, 3 Dec 2026, unless marked "planner" or "open question"; the owner approved the planner ones and answered the open questions on 4 Dec 2026):

- **The playbook file** (Q-A2, N14): strict UTF-8 JSON, `.ctplaybook`, read and written in `cli`. The size figures, the hidden-character rule, no "why" notes in an imported file, ids from the file and one BOM removed are N14's. The JSON field names below are the planner's.
- **The starter** (Q-A2, planner): shipped as `cli/starters/freelancer-v1.ctplaybook`, read by the same reader with its "why" notes, and saved in the store at each start under the id `starter-freelancer-v1`. A later release that changes the starter ships a new file with a new id (`-v2`); it never changes a saved starter, which the store refuses (Q-B5). Which old starters the app still shows is a stage 12 question.
- **Two steps over the store** (Q-A3, N8, N9, N10, N11, Q-G1, N21): `review` stops at a Draft and exits 0; `privacy` shows and confirms; `send` takes the snapshot and runs; `resume` also retries a Failed review; `list` shows every review. No command edits the privacy list in stage 6.
- **A Draft is continued by `privacy`** (planner): `privacy --review <id>` first runs the Draft steps that have not finished (the app's "Continue", ux-copy 4.2), then shows the list. So a Draft stopped by Ctrl+C is carried on by `privacy`, and its words say so (open question 13).
- **The steps** (planner, with Q-B8, O-87, O-88, O-90): code steps `read`, `split`, `links`, `find`, `group` while the review is a Draft (N8); `anonymise` after the privacy check, when it is sent. Each is version 1. `cli` passes `LinkMap.terms` into `privacy`. Each step's output is a `core` shape (S6-M4-T11).
- **The `read` step reads the file in the child process** (O-90). The file's name decides between text and Markdown, so the step takes it from the review's name, which is the file's name. Stage 6 has no rename command, so the name never changes; stage 12, which adds rename, must keep the file name apart first (a note for stage 12). When Ctrl+C reaches the child too, the child ends; the step then reports a cancel, not a damaged file.
- **No detector in stage 6** (planner): Presidio is stage 7. The `find` step passes `NoDetector`, which finds nothing, so the list holds only what the code finders find. Stage 7 stores the detector's findings as a raw record (`DETECTOR_FINDINGS`) and raises the `find` step's version.
- **Party details** (open question 9): no command takes them in stage 6, so `find` gets no parties.
- **Refusals stay in `cli`** (planner): "not a draft", "not confirmed", "pick a playbook", "not interrupted", the passphrase refusals and Ctrl+C outside a run are not `core` errors. Each is a `CommandRefused` with a fixed exit code (open question 10), so the M4 owner table and its leaf tests do not change.
- **Reading first** (open question 12): `review` reads the file in the child and reads the playbook file before it opens the store or makes a review. A file that cannot be read leaves nothing behind.
- **Imports** (open question 11): `review --playbook <file>` imports the file. If a saved playbook that is not a starter is equal to it apart from its id, that one is used; otherwise it is saved with a new id and its own name. The command prints one line, "Playbook “[name]” · Side: [side] · Positions: [n]", before it reads the contract.
- **Real names on standard output** (N11, extended by the planner to the review name): the privacy list shows real names, and `list` shows the review's name, only when standard output is a terminal. Events, logs and errors never hold them.
- **Keys** (Q-A4, N12, N13 a): a new store asks the system password store once. Ready: a new master key is saved there. Locked: the command stops with exit 5, and never asks for a passphrase. Absent: a passphrase, typed twice in a terminal. An existing store reads `key-source.json` and takes the master key only from the source it names, never from the other one.
- **The API key's home** (open question 3): with the system password store, the API key is saved there too; with a passphrase, inside the encrypted file. One function, `secret_store_for`, holds the choice. No stage 6 command reads or writes an API key.
- **Ctrl+C** (planner): during a run (`run_steps` or `run_sent_review`), Ctrl+C sets the run's `CancelFlag`, so the run stops before its next step or call. Anywhere else (the passphrase prompt, reading the file, opening the store), Ctrl+C stops the command with the `stopped_by_user` words and exit 6.
- **Start-up order** (planner): settings, the data folder, the engine lock, the log, the store, the starter, `sweep_running`, then auto-delete. The sweep comes first, so a review that a crash left Running can be deleted in the same start.
- **Auto-delete** (Q-B1, N6, N7, O-15, O-16): runs at start-up of every command, and again after each sent run. A command-line engine lives for one command; `serve` (stage 12) adds a timer. Nothing is printed when reviews are deleted; the notice is stage 12. The log gets one line with the count.
- **"Delete all reviews"** (O-20, planner): a function in `cli` with its test, and no command in stage 6 (the Settings screen is stage 12). In stage 6 the only temporary files are the log files: the child reads through pipes, and SQLCipher keeps temporary data in memory (S6-M3-T5). It deletes every review and the log files, and keeps the playbooks, the auto-delete policy, the key, the settings and `engine.lock`.
- **Export** (Q-A2, O-40, planner): a function in `cli` with its round-trip test, and no command in stage 6 (the Playbooks screen is stage 12).
- **Owner tables** (O-113): no new one. The auto-delete boundaries are `core/tests/tables/auto_delete.toml` (stage 1) and `auto_delete_policy.toml` (S6-M1-T7); the exit codes of errors are `exit_codes.toml` (S6-M4-T3). The refusal exit codes are fixed in the plan by open question 10.
- **Words** (Q-C0, Q-C6, open question 13): new rows in ux-copy 4.19, read by `cli/words.py`. Output lines and prompts carry no code; error and refusal lines do.
- **One saved key** (owner, 5 Dec 2026): the password store holds one master key for every data folder. A new store uses the key that is there, and never writes over it, because a new key would close every older folder.
- **Three more messages** (owner, 5 Dec 2026): `storage_corrupt` `unfinished`, `passphrase_unreadable` and `list_row` `damaged` (the box of S6-M5-T4).
- **Text from a file on the screen** (planner, 5 Dec 2026): a contract, a file name and a stored row are untrusted (Spec 8.4). Before such text is printed, each control, format, separator or surrogate character becomes one space.
- **No command** (planner, 5 Dec 2026): `clause-tracer` with no command keeps printing the help with exit 0, as in earlier stages.

**Shared names used by the tasks below.** `NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)`. `SAMPLE_KEY = bytes(range(32))` and `SAMPLE_PASSPHRASE = "sample passphrase"` (invented, as in milestone 2). `SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"`. The test helper `make_env` of S6-M5-T12 lives in `src/clause_tracer/cli/tests/env_for_tests.py`, so the end-to-end test in `tests/` can import it.

- [x] **S6-M5-T1: The `.ctplaybook` reader (Q-A2, N14)**
  - **Build:** Create `src/clause_tracer/cli/playbook_file.py`.
    - Constants: `FORMAT_NAME = "clause-tracer-playbook"`, `FORMAT_VERSION = 1`, `MAX_PLAYBOOK_BYTES = 262_144` (256 KiB), `MAX_POSITIONS = 200`, `MAX_NAME_CHARS = 200` (name and side), `MAX_TOPIC_CHARS = 300` (topic and yes/no question), `MAX_LEVEL_CHARS = 1000` (each words-rule sentence and a "why" note), `LIMIT_PATTERN = r"^(0|[1-9][0-9]{0,5})(\.[0-9]{1,2})?$"` (up to 6 digits and 2 decimal places; no sign, exponent, space, underscore, NaN or Infinity), `POSITION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,40}$"`.
    - File-only Pydantic models, each `BaseModel` with `model_config = ConfigDict(extra="forbid", strict=True, frozen=True)` (Pydantic lives in `cli`, never in `core`; local check 3 Dec 2026, Pydantic 2.14.4: strict `model_validate_json` reads the `core` enums `Unit`, `Direction` and `Level` by value and refuses `"DAYS"` and `1`; it refuses `"1e2"`, `" 30 "` and `"30_0"` for the limit pattern, a JSON number for a text field, and an extra key):
      - `_NumberPosition`: `type: Literal["number"]`, `id`, `topic`, `unit: Unit`, `direction: Direction`, `preferred_limit: Limit`, `acceptable_limit: Limit`, `missing_level: Level`, `why_note: Note | None = None`.
      - `_YesNoPosition`: `type: Literal["yes_no"]`, `id`, `topic`, `question: Topic`, `yes_level: Level`, `no_level: Level`, `missing_level: Level`, `why_note: Note | None = None`.
      - `_WordsPosition`: `type: Literal["words"]`, `id`, `topic`, `preferred: Note`, `acceptable: Note`, `walk_away: Note`, `missing_level: Level`, `why_note: Note | None = None`.
      - `_PlaybookFile`: `format: str`, `version: int`, `name: Name`, `side: Name`, `positions: Annotated[tuple[Annotated[_NumberPosition | _YesNoPosition | _WordsPosition, Field(discriminator="type")], ...], Field(min_length=1, max_length=MAX_POSITIONS)]`.
      - Here `id` is `Annotated[str, StringConstraints(pattern=POSITION_ID_PATTERN)]`, `Name` is `Annotated[str, StringConstraints(min_length=1, max_length=MAX_NAME_CHARS)]`, `Topic` the same with `MAX_TOPIC_CHARS`, `Note` the same with `MAX_LEVEL_CHARS`, and `Limit` is `Annotated[str, StringConstraints(pattern=LIMIT_PATTERN)]`.
    - `def read_playbook_file(data: bytes, *, playbook_id: PlaybookId, starter: bool = False, allow_why_notes: bool = False) -> Playbook`. Every failure raises `PlaybookFormatError({"reason": <reason>}) from None`; the context never holds text from the file. Steps, in this order:
      1. `len(data) > MAX_PLAYBOOK_BYTES`: reason `too_large`.
      2. When `data` starts with `b"\xef\xbb\xbf"`, remove those 3 bytes, once (N14 (5)).
      3. `plain = load_strict_json(data)` (S6-M4-T4). `StrictJsonError` with reason `duplicate_key` gives `duplicate_key`; any other reason gives `not_json`.
      4. The format and version, checked by hand before Pydantic, because a `Literal[1]` lets `true` pass (local check, 3 Dec 2026): `plain` is a `dict`, `plain.get("format") == FORMAT_NAME` and `type(plain.get("format")) is str`, else `wrong_format`. `version = plain.get("version")`: when `type(version) is not int`, `bad_content`; when `version > FORMAT_VERSION`, `newer_version`; when `version != FORMAT_VERSION`, `bad_content`.
      5. `file = _PlaybookFile.model_validate_json(data)` on the same bytes (strict `model_validate` refuses a JSON list for a tuple, so the bytes are read twice; the size cap keeps it cheap). A `pydantic.ValidationError` gives `bad_content`.
      6. The hidden-character pass, `_has_hidden_characters(file) -> bool`: true when any text field of the file or of a position (`name`, `side`, `id`, `topic`, `question`, `preferred`, `acceptable`, `walk_away`, `why_note`) holds a character whose `unicodedata.category` is `Cc`, `Cf`, `Zl` or `Zp` (control, format, which holds the bidi, zero-width and tag characters, and the two separators). True gives `hidden_characters`.
      7. The why-note pass: when `allow_why_notes` is false and any position's `why_note` is not `None`, `why_notes`.
      8. Map to `Playbook(id=playbook_id, schema_version=1, name=file.name, side=file.side, customer_id=None, positions=..., starter=starter)`. Each position: `Position(id=PositionId(p.id), topic=p.topic, type=PositionType(p.type), rule=..., missing_level=p.missing_level, why_note=p.why_note)`, the rule a `NumberRule` with `Decimal(p.preferred_limit)` and `Decimal(p.acceptable_limit)`, a `YesNoRule` or a `WordsRule`.
      9. `check_playbook(playbook)` (O-39). Any problem gives `playbook_problem`.
  - **Files:** `src/clause_tracer/cli/playbook_file.py`, `src/clause_tracer/cli/tests/test_playbook_file.py` (new), `src/clause_tracer/cli/samples/one-position.ctplaybook` (new: `format`, `version`, the name `"Sample"`, the side `"service provider"`, and position 1 of the starter without its note), `src/clause_tracer/cli/samples/README.md` (new: one table row for the file: "A one-position playbook file. Read by `test_playbook_file.py`.").
  - **Tests first:** the helper `_file(**changes: object) -> bytes` returns `json.dumps({...}).encode()` of the sample file's object with `changes` applied at the top level; `_position(**changes)` does the same for its one position. Each refusal asserts `PlaybookFormatError` with `context == {"reason": "<reason>"}`.
    - `test_sample_file_reads` (the sample gives a `Playbook` with id `pb-1`, `starter=False`, `customer_id=None`, one `NumberRule` with `Decimal("15")` and `Decimal("30")`);
    - `test_byte_order_mark_is_removed_once` (the sample with one BOM reads; with two, `not_json`);
    - `test_too_large` (`MAX_PLAYBOOK_BYTES + 1` bytes of spaces);
    - `test_duplicate_key` (a second `"name"` key, written by hand in the bytes);
    - `test_not_json` (`b"{"`, `b"\xff"`, `b'{"format":NaN}'` and `b"[" * 200_000`);
    - `test_wrong_format` (`format="other"`, no `format` key, and a top-level list);
    - `test_version_is_checked_by_hand` (`version=true` gives `bad_content`, `version=2` gives `newer_version`, `version=0` and `version=1.0` give `bad_content`);
    - `test_limit_pattern` (each of `"1e2"`, `" 30 "`, `"30_0"`, `"-1"`, `"NaN"`, `"Infinity"`, `"1234567"`, `"1.234"` and the number `30` gives `bad_content`; `"0"`, `"0.5"` and `"123456.78"` read);
    - `test_size_figures` (a name of 201 characters, a topic of 301, a words sentence of 1,001, 201 positions and 0 positions each give `bad_content`; 200, 300, 1,000 and 200 positions read);
    - `test_extra_key` (at the top level and in a position);
    - `test_hidden_characters` (each of `"‮"`, `"​"`, `"\U000e0041"`, `"\x07"` and `" "` inside the topic gives `hidden_characters`; a plain `"é"` reads);
    - `test_why_notes_only_when_allowed` (a position with `why_note` gives `why_notes`; the same bytes with `allow_why_notes=True` read and keep the note; `"why_note": null` reads either way);
    - `test_playbook_problem` (two positions with the id `"1"`, and a number rule whose preferred limit is worse than its acceptable one, each give `playbook_problem`);
    - `test_error_holds_no_file_text` (a topic of `"Kestrel7Canary‮"`: the error's `context` and `str(error)` hold no `Kestrel7Canary`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** D4, I9, I7, T1, S3; [Spec 8.4](../spec.md#84-security); Q-A2, N14, O-38, O-39, O-72; report findings 8 and 9.
  - **Depends on:** milestone 4 (`load_strict_json`).

- [x] **S6-M5-T2: The starter as a `.ctplaybook` (O-37)**
  - **Build:** Create `src/clause_tracer/cli/starters/freelancer-v1.ctplaybook`, written by hand in the format of S6-M5-T1: the name `"Freelancer receiving a service agreement from the other side"`, the side `"service provider"`, and the 11 positions of `core/samples/spec-14-5.toml` in its order, with the same ids, types, rules and missing levels. A yes/no position writes its `missing_level` (Spec 7, "Missing level"). Each position has its `why_note`: the text of its `<span class="why">` in `prototype/starter-preview.html`, without the leading `Why this matters: ` (ux-copy 4.10 says these notes are the starter's). Create `src/clause_tracer/cli/starter.py` with `STARTER_ID = PlaybookId("starter-freelancer-v1")`, `STARTER_FILE = Path(__file__).parent / "starters" / "freelancer-v1.ctplaybook"` and `def load_starter() -> Playbook`, which returns `read_playbook_file(STARTER_FILE.read_bytes(), playbook_id=STARTER_ID, starter=True, allow_why_notes=True)`.
  - **Files:** `src/clause_tracer/cli/starters/freelancer-v1.ctplaybook` (new), `src/clause_tracer/cli/starter.py` (new), `src/clause_tracer/cli/tests/test_starter.py` (new).
  - **Tests first:** `test_starter_matches_the_sample` (drift test, Q-A2: `tomllib` reads `core/samples/spec-14-5.toml`; `parse_playbook(data["playbook"], schema_version=1)` from `clause_tracer.core.sample_input`; it equals `load_starter()` after `dataclasses.replace(..., id=STARTER_ID)` on the sample and `why_note=None` on every position of both); `test_starter_notes_match_the_prototype` (the 11 notes, in order, equal the 11 `<span class="why">` texts of `prototype/starter-preview.html` without `Why this matters: `, read with `re.findall(r'<span class="why">Why this matters: (.*?)</span>', text)` and `html.unescape`); `test_starter_is_a_starter` (`starter is True`, 11 positions, `check_playbook` gives `()`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** T1, S3; [Spec 7](../spec.md#7-starter-playbook); Q-A2, Q-B5, O-37.
  - **Depends on:** S6-M5-T1.

- [x] **S6-M5-T3: Export, and the round trip (Q-A2, O-40)**
  - **Build:** In `playbook_file.py`, `def playbook_file_bytes(playbook: Playbook) -> bytes`. It builds a `dict` with the keys `format`, `version`, `name`, `side` and `positions`, in that order; each position holds `type`, `id`, `topic`, then the rule's keys in the order of the models of S6-M5-T1, then `missing_level`. It never writes `id` of the playbook, `customer_id`, `starter` or a `why_note` (Spec 4.1). Each limit is written with `format(limit, "f")`. It returns `(json.dumps(that_dict, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")`. When `read_playbook_file` of the result raises, `playbook_file_bytes` raises `ValueError("this playbook cannot be written as a playbook file")` instead, so a file it writes can always be read back.
  - **Files:** `src/clause_tracer/cli/playbook_file.py`, `src/clause_tracer/cli/tests/test_playbook_file.py`.
  - **Tests first:** `test_export_drops_customer_notes_and_starter` (the starter of S6-M5-T2, with a `customer_id` of `CustomerId("cust-1")` put in by `dataclasses.replace`: the bytes hold no `why_note`, `customer_id`, `starter` or `starter-freelancer-v1`); `test_export_reads_back` (**promise test**, Spec 4.1: `read_playbook_file(playbook_file_bytes(p), playbook_id=p.id) == dataclasses.replace(p, customer_id=None, starter=False, positions=<each position with why_note=None>)` for the starter); `test_export_writes_plain_limits` (`Decimal("1E+2")` is written as `"100"`); `test_export_refuses_what_it_cannot_read` (a limit of `Decimal("1234567")` raises the `ValueError`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** D4, T1, T13; [Spec 4.1](../spec.md#41-playbooks); Q-A2, O-40.
  - **Depends on:** S6-M5-T1, S6-M5-T2.

- [x] **S6-M5-T4: The command-line words of milestone 5 (open question 13)**
  - **Build:**
    - In `docs/ux-copy.md`, section 4.19: in its first paragraph, replace "The playbook-file words come with the playbook reader in build stage 6, milestone 5." with "Output lines and prompts carry no code; the When cell says \"no code\"."; in the row `review_cancelled` `draft`, add " Run `clause-tracer privacy --review [id]` to carry on." at the end of the Copy cell; and add, at the end of the table, the rows of the box at the end of this task, exactly. Checked 3 Dec 2026, and again 5 Dec 2026 with the three rows added that day, on a copy of the repo: `copy_lint.py` gives 0 FAIL and no new WARN. Five `deck-prototype-mismatch` warnings go away. One is a real match ("Ready to check"). Four are not: the label rows `Address [number]`, `Email [number]` and `ID [number]` act as wildcards and match the prototype's privacy rows (such as "Address 1 14 Harbour Street, Leeds LS1 4AB 1 place"). The owner accepts this with open question 13.
    - In `src/clause_tracer/cli/words.py`: add `def plain_words(key: str, variant: str | None, values: Mapping[str, str | int]) -> str`, which returns `words_for(key, variant, values)` with no code. `message_line` stays for errors, warnings and refusals.
    - Create `src/clause_tracer/cli/refusals.py`: `class CommandRefused(Exception)` with `def __init__(self, key: str, values: Mapping[str, str | int]) -> None`, which calls `super().__init__(key)` and sets `self.key = key`, `self.values = dict(values)` and `self.exit_code = REFUSAL_EXIT[key]`. `REFUSAL_EXIT: Mapping[str, ExitCode]` (a `MappingProxyType`): `not_a_draft`, `not_confirmed`, `pick_playbook` and `not_interrupted` give `USAGE` (2); `passphrase_mismatch`, `passphrase_empty`, `passphrase_unreadable` and `no_terminal` give `LOCAL` (5); `stopped_by_user` gives `INTERRUPTED` (6) (owner, 4 Dec 2026, open question 10; `passphrase_unreadable`: owner, 5 Dec 2026).
  - **Files:** `docs/ux-copy.md`, `src/clause_tracer/cli/words.py`, `src/clause_tracer/cli/refusals.py` (new), `src/clause_tracer/cli/tests/test_words.py`, `src/clause_tracer/cli/tests/test_refusals.py` (new).
  - **Tests first:** in `test_words.py`, change these milestone 4 tests: `test_every_stage_6_code_has_words` no longer leaves out `PlaybookFormatError`, and also checks `PlaybookFormatError({"reason": r})` for each reason of S6-M5-T1, `UnreadableFileError({"reason": "cannot_open"})` and `StorageCorruptError({"part": "database", "reason": "unfinished"})`; `test_only_named_slots` allows the slots `id`, `n`, `file`, `setting`, `status`, `code`, `row`, `number`, `placeholder`, `variants`, `places`, `count`, `clauses`, `items`, `warnings`, `name`, `side`, `positions`, `date` and `folder`, with three more rules: `folder` appears only in the `storage_corrupt` `unfinished` row; `variants` appears only in the `privacy_row` rows, and `name` only in the `list_row` row with no variant and in `playbook_imported` (contract text and names stay out of every other row); the expected text of `test_cancelled_draft_has_its_own_words` gains the new sentence. New tests: `test_plain_words_have_no_code` (`plain_words("list_empty", None, {}) == "No reviews yet."`); `test_every_status_has_words` (for each `ReviewStatus`, `("status", status.value)` is in `WORDS`); `test_placeholder_labels_match_privacy` (for each `PlaceholderKind` `k`, with `document = read_pasted_text("Pay Karim Benali now.")` and the entity `PlaceholderEntity(id="e-1", kind=k, number=1, spans=(Span(start=4, end=16),))`, `plain_words("placeholder_label", k.value, {"number": 1})` is in `anonymise(document, (entity,)).text`). In `test_refusals.py`: `test_every_refusal_has_words_and_a_code` (each key of `REFUSAL_EXIT` has a row in `WORDS`); `test_refusal_exit_codes` (the nine pairs above); `test_refusal_message_is_the_key` (`str(CommandRefused("not_a_draft", {"id": "review-1"})) == "not_a_draft"`).
  - **Done when:** the tests pass, `scripts/copy_lint.py` shows 0 FAIL, and `scripts/check.sh` exits 0.
  - **Rules:** I7, I12, S3, T13; [ux-copy 1.1](../ux-copy.md#11-signs-of-machine-made-text); Q-C0, Q-C6; open questions 10 and 13.
  - **Depends on:** milestone 4 (`words.py`); S6-M5-T1 (the reasons).

  The rows to add at the end of the ux-copy 4.19 table:

  ````markdown
  | `unreadable_file` `cannot_open` | Exit 3, the file named on the command line can’t be opened | This file can’t be opened. Check its name and folder, then run the command again. |
  | `playbook_format` `wrong_format` `not_json` `unreadable` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. Playbook files end in .ctplaybook. |
  | `playbook_format` `too_large` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It is larger than 256 KB, the limit for a playbook file. |
  | `playbook_format` `duplicate_key` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It names the same field twice, so what it says isn’t clear. |
  | `playbook_format` `newer_version` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It was saved by a newer version of Clause Tracer. Install that version to use it. |
  | `playbook_format` `bad_content` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. A field is missing, too long, or holds a value Clause Tracer doesn’t accept. |
  | `playbook_format` `hidden_characters` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It holds hidden characters, which can change what its text says. |
  | `playbook_format` `why_notes` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. It holds “why this matters” notes, and only the starter playbook may have them. |
  | `playbook_format` `playbook_problem` | Exit 3 | That file isn’t a Clause Tracer playbook, so it can’t be used. One of its positions can’t be checked, such as two positions with the same id or limits in the wrong order. |
  | `storage_corrupt` `unfinished` | Exit 5, the app stopped while it made the store | The review store was not finished when it was made, so it holds no reviews. Delete reviews.db and key-source.json in [folder], then run the command again. |
  | `not_a_draft` | Exit 2, `privacy` or `send` on a review that was already sent | Review [id] was already sent, so it can’t change here. Its status is [status]. |
  | `not_confirmed` | Exit 2, `send` before the privacy check is confirmed | Review [id] has no confirmed privacy check, so it can’t be sent. Run `clause-tracer privacy --review [id]`, check the list, then confirm it. |
  | `pick_playbook` | Exit 2, `send` on a draft whose playbook was deleted | The playbook of review [id] was deleted, so the review can’t be sent. Start a new review with another playbook. |
  | `passphrase_mismatch` | Exit 5 | The two passphrases don’t match. Run the command again and type the same passphrase twice. |
  | `passphrase_empty` | Exit 5 | The passphrase is empty. Run the command again and type a passphrase. |
  | `passphrase_unreadable` | Exit 5 | The passphrase holds characters Clause Tracer can’t read. Run the command again and type it again. |
  | `no_terminal` | Exit 5, a passphrase is needed and standard input isn’t a terminal | Your reviews are kept safe with a passphrase, and it can only be typed in a terminal. Run the command in a terminal. |
  | `stopped_by_user` | Exit 6, Ctrl+C outside a run | Clause Tracer stopped because you pressed Ctrl+C. |
  | `draft_saved` | Output of `review`, no code | Review [id] is saved as a draft. Clauses: [clauses] · Personal details found: [items] · Warnings: [warnings] |
  | `next_privacy` | Output, no code | Next, check the personal details: run `clause-tracer privacy --review [id]`. |
  | `privacy_heading` | Output, no code | What gets replaced in review [id] · Items: [count] |
  | `privacy_row` | Output, no code, standard output is a terminal | Item [row]: [placeholder], shown as [variants], in [places] places |
  | `privacy_row` `hidden` | Output, no code, standard output isn’t a terminal | Item [row]: [placeholder], in [places] places |
  | `privacy_row` `one` | Output, no code, standard output is a terminal, one place | Item [row]: [placeholder], shown as [variants], in 1 place |
  | `privacy_row` `hidden_one` | Output, no code, standard output isn’t a terminal, one place | Item [row]: [placeholder], in 1 place |
  | `privacy_hidden_note` | Output, no code, standard output isn’t a terminal | Real names are shown only on the screen, so this list shows placeholders only. |
  | `privacy_caution` | Output, no code | The check can miss things. Read the contract for any name or detail it missed. |
  | `privacy_empty` | Output, no code | No personal details were found in review [id]. |
  | `next_confirm` | Output, no code | If the list is right, confirm it: run `clause-tracer privacy --review [id] --confirm`. |
  | `privacy_confirmed` | Output, no code | The privacy check of review [id] is confirmed. Next, send it: run `clause-tracer send --review [id]`. |
  | `review_ready` | Output of `send` and `resume`, no code | Review [id] ran every step and is ready to check. |
  | `list_row` | Output of `list`, no code, standard output is a terminal | Review [id]: [name], [status], last changed [date] |
  | `list_row` `hidden` | Output of `list`, no code, standard output isn’t a terminal | Review [id]: [status], last changed [date] |
  | `list_row` `damaged` | Output of `list`, no code | Review [id]: this review is damaged, so it can’t be shown. |
  | `list_empty` | Output of `list`, no code | No reviews yet. |
  | `status` `draft` | A status, no code | Draft |
  | `status` `running` | A status, no code | Running |
  | `status` `ready_to_check` | A status, no code | Ready to check |
  | `status` `interrupted` | A status, no code | Interrupted |
  | `status` `failed` | A status, no code | Failed |
  | `status` `done` | A status, no code | Done |
  | `placeholder_label` `person` | A placeholder, no code | Person [number] |
  | `placeholder_label` `company` | A placeholder, no code | Company [number] |
  | `placeholder_label` `address` | A placeholder, no code | Address [number] |
  | `placeholder_label` `email` | A placeholder, no code | Email [number] |
  | `placeholder_label` `phone` | A placeholder, no code | Phone [number] |
  | `placeholder_label` `id` | A placeholder, no code | ID [number] |
  | `placeholder_label` `bank` | A placeholder, no code | Bank [number] |
  | `playbook_imported` | Output of `review --playbook`, no code | Playbook “[name]” · Side: [side] · Positions: [positions] |
  | `passphrase_intro` | Before the first passphrase prompt, no code | This computer has no password store, so a passphrase keeps your reviews safe. If you forget it, your reviews can’t be opened again. |
  | `passphrase_new` | Prompt, no code; a space follows | Choose a passphrase: |
  | `passphrase_again` | Prompt, no code; a space follows | Type the passphrase again: |
  | `passphrase_ask` | Prompt, no code; a space follows | Passphrase for your reviews: |
  ````

- [x] **S6-M5-T5: Keys, the passphrase and opening the store (Q-A4, N13 a, open question 3)**
  - **Build:** Create `src/clause_tracer/cli/keys.py`.
    - `PassphraseSource = Callable[[str], str]`: takes the prompt text and returns what was typed.
    - `def terminal_passphrase(prompt: str) -> str`: an `EOFError` from `getpass.getpass` (Ctrl+D) raises `CommandRefused("passphrase_empty", {})` from `None` (planner, 5 Dec 2026). When `sys.stdin.isatty()` is false, raise `CommandRefused("no_terminal", {})`. Otherwise, inside `warnings.catch_warnings()` with `warnings.simplefilter("error", getpass.GetPassWarning)`, return `getpass.getpass(prompt)`; a `getpass.GetPassWarning` raises `CommandRefused("no_terminal", {})` from `None`. `getpass` falls back to echoed input with only that warning when it cannot turn echo off (C7-06), so the warning must stop it.
    - `@dataclass(frozen=True, slots=True, kw_only=True) class OpenedStore` with `database: Database`, `store: SqlCipherReviewStore`, `secrets: SecretStore` and `key_source: KeySourceRecord`.
    - `def secret_store_for(key_source: KeySourceRecord, *, keyring_store: KeyringSecretStore, database: Database) -> SecretStore`: `keyring_store` for `KeySource.SYSTEM_KEY_STORE`, `SqlCipherSecretStore(database)` for `KeySource.PASSPHRASE` (owner, 4 Dec 2026, open question 3: Spec 8.3).
    - `def open_or_create_store(data_dir: Path, *, keyring_store: KeyringSecretStore, ask: PassphraseSource, say: Callable[[str], None], input_classes: Mapping[str, type[StepInputs]]) -> OpenedStore`:
      - A new store is one where neither `data_dir / KEY_SOURCE_FILE` nor `data_dir / DATABASE_FILE` exists. Then `state = keyring_store.state()`:
        - `READY`: `saved = keyring_store.get_secret(MASTER_KEY_ID)`. When `saved` is `None`: `key = new_master_key()` and `keyring_store.put_secret(MASTER_KEY_ID, encode_master_key(key))`. Otherwise `key = decode_master_key(saved)` and nothing is written to the password store; a saved key that does not decode raises `StorageCorruptError({"part": "master_key"})`, and no file is made (owner, 5 Dec 2026). The record is `KeySourceRecord(schema_version=1, source=KeySource.SYSTEM_KEY_STORE, passphrase_wrap=None)`. The key is saved before the database is made, so a store is never named after a key that was not saved.
        - `LOCKED`: raise `SecretStoreUnavailableError({"provider_id": MASTER_KEY_ID, "reason": "locked"})` (N13 a: never a passphrase).
        - `ABSENT`, in this order (owner words of 3 and 5 Dec 2026):
          1. `say(plain_words("passphrase_intro", None, {}))`.
          2. `first = ask(plain_words("passphrase_new", None, {}) + " ")`.
          3. When `first == ""`, raise `CommandRefused("passphrase_empty", {})`.
          4. `_check_passphrase(first)`.
          5. `second = ask(plain_words("passphrase_again", None, {}) + " ")`.
          6. `_check_passphrase(second)`.
          7. When `second != first`, raise `CommandRefused("passphrase_mismatch", {})`.
          8. `key = new_master_key()`; the record is `KeySourceRecord(schema_version=1, source=KeySource.PASSPHRASE, passphrase_wrap=wrap_master_key(key, first, new_salt()))`.
        - Then `database = create_database(data_dir, key, record)`.
      - Otherwise `record = read_key_source(data_dir)`; `None` raises `StorageCorruptError({"part": "key_source"})`; the errors of `read_key_source` pass up, and nothing is written to the store before it. For `SYSTEM_KEY_STORE`: `text = keyring_store.get_secret(MASTER_KEY_ID)` (its `SecretStoreUnavailableError` passes up); `None` raises `StorageCorruptError({"part": "master_key"})`; `key = decode_master_key(text)`. For `PASSPHRASE`: `typed = ask(plain_words("passphrase_ask", None, {}) + " ")`; `_check_passphrase(typed)`; `key = unwrap_master_key(record.passphrase_wrap, typed)` (a wrong one raises `WrongPassphraseError`). The source named in the file is the only one used (Q-A4 (4)). Then `database = open_database(data_dir, key)`.
      - Return `OpenedStore(database=database, store=SqlCipherReviewStore(database, input_classes=input_classes), secrets=secret_store_for(record, keyring_store=keyring_store, database=database), key_source=record)`. The master key is not kept.
    - `def _check_passphrase(typed: str) -> None`: when `typed.encode("utf-8")` raises `UnicodeEncodeError`, raise `CommandRefused("passphrase_unreadable", {})` from `None` (owner, 5 Dec 2026). The check in `master_key.py` stays as it is.
    - In `src/clause_tracer/adapters/storage/database.py`, `open_database`: only the branch where `_is_unmigrated(database)` is true changes. It raises `StorageCorruptError({"part": "database", "reason": "unfinished", "folder": str(folder)})`. Every other `StorageCorruptError` keeps its context: the new words tell the user to delete the store, so they must never show for a missing file, an empty file, a wrong key or damage (owner, 5 Dec 2026). In `src/clause_tracer/adapters/storage/README.md`, after the sentence that lists the `context["part"]` values, add: "A file with no schema version also gives `reason` `\"unfinished\"` and `folder`, the data folder."
  - **Files:** `src/clause_tracer/cli/keys.py` (new), `src/clause_tracer/cli/tests/test_keys.py` (new), `src/clause_tracer/adapters/storage/database.py`, `src/clause_tracer/adapters/storage/README.md`, `src/clause_tracer/adapters/tests/test_storage_database.py`.
  - **Tests first:** every test uses `tmp_path`, an `ask` that records its prompts and returns from a list, and closes each database. Backends: `InMemoryPasswordBackend()` (ready), a test `_LockedBackend` that raises `KeyringLocked("x")` from all three methods, and `keyring.backends.fail.Keyring()` (absent).
    - `test_new_store_with_a_ready_key_store` (the key is in the backend under `("clause-tracer:master-key", "master-key")`, `read_key_source` gives `SYSTEM_KEY_STORE`, `ask` was never called, and `secrets` is the keyring store);
    - `test_new_store_with_a_locked_key_store_stops` (`SecretStoreUnavailableError`, `context["reason"] == "locked"`, `ask` never called, and `tmp_path` holds no file);
    - `test_new_store_with_no_key_store_asks_twice` (answers `SAMPLE_PASSPHRASE` twice: the record is `PASSPHRASE`, the prompts are the `passphrase_new` and `passphrase_again` words, `say` got the intro, and `secrets` is a `SqlCipherSecretStore`);
    - `test_passphrases_must_match` and `test_passphrase_must_not_be_empty` (`CommandRefused` with keys `passphrase_mismatch` and `passphrase_empty`; no file made);
    - `test_existing_store_opens_from_its_key_store`;
    - `test_existing_passphrase_store_asks_once` (one prompt, the `passphrase_ask` words);
    - `test_wrong_passphrase` (`WrongPassphraseError`);
    - `test_never_switches_to_a_passphrase` (**promise test**, Q-A4 (4): a store made with the in-memory backend, then opened with the fail backend: `SecretStoreUnavailableError` with `context["reason"] == "absent"`, and `ask` was never called);
    - `test_never_switches_to_the_key_store` (a passphrase store, opened with a ready backend that holds a different master key under `master-key`: it still asks for the passphrase and opens);
    - `test_missing_master_key_is_corrupt` (`StorageCorruptError`, `context == {"part": "master_key"}`);
    - `test_no_terminal_is_refused` (monkeypatch `sys.stdin` with an object whose `isatty()` is false: `terminal_passphrase("x")` raises `CommandRefused` with key `no_terminal`);
    - `test_echo_warning_is_refused` (monkeypatch `sys.stdin.isatty` to true and `getpass.getpass` to a function that calls `warnings.warn("x", getpass.GetPassWarning)` and returns `"typed"`: `CommandRefused`, key `no_terminal`);
    - `test_second_store_keeps_the_first_key` (**promise test**, owner, 5 Dec 2026: with one backend, a store in `tmp_path / "a"` and then one in `tmp_path / "b"`, both folders made first; the value under `("clause-tracer:master-key", "master-key")` is the same after the second; the store in `a` opens again);
    - `test_damaged_saved_key_is_never_replaced` (the backend holds `"xx"` under that entry: `StorageCorruptError` with `context == {"part": "master_key"}`; the entry is still `"xx"`; `tmp_path` holds no file);
    - `test_unreadable_new_passphrase` (the `keyring.backends.fail.Keyring()` backend; the first answer is `"ab\udcff"`: `CommandRefused`, key `passphrase_unreadable`; one prompt; no file made);
    - `test_unreadable_passphrase_for_a_store` (a passphrase store, then the answer `"ab\udcff"`: the same refusal);
    - `test_ctrl_d_at_the_passphrase` (monkeypatch `sys.stdin.isatty` to true and `getpass.getpass` to raise `EOFError`: `CommandRefused`, key `passphrase_empty`).
    - In `test_storage_database.py`, `test_unmigrated_database_is_corrupt` now expects `{"part": "database", "reason": "unfinished", "folder": str(tmp_path)}`. The other context tests of that file stay as they are.
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I5, I13, T2, T13; [Spec 8.3](../spec.md#83-stored-data); [system design 5.2](../system-design.md#52-where-it-is-stored); ADR 0006; Q-A4, N12, N13 a, C7-06; open question 3.
  - **Depends on:** milestones 2 and 3; S6-M5-T4.

- [x] **S6-M5-T6: The steps of a review (O-46, O-87, O-88, O-90, Q-B8)**
  - **Build:** Create `src/clause_tracer/cli/pipeline.py`.
    - `Reader = Callable[..., Document]`, called as `reader(data, name=name)`; the real one is `read_file_in_child`.
    - `class NoDetector` (satisfies `PiiDetector`): `find(text)` returns `()`. Stage 7 replaces it.
    - Step builders, each version 1, each code-only (`prompt_hash=None`):
      - `def read_step(*, source_name: str, reader: Reader, already_read: Document | None = None) -> StepSpec`: name `read`, `output_shape=Document`, `raw_inputs=(RawKind.SOURCE_FILE,)`. Its `run`: `payloads = call.raw[RawKind.SOURCE_FILE]`; when `len(payloads) != 1`, raise `ValueError("a review has one source file")`; when `already_read` is not `None`, return it; otherwise return `reader(payloads[0], name=source_name)`, and when that raises `UnreadableFileError` while `call.cancel()` is true, raise `ReviewCancelled({"review_id": call.review_id, "step": "read"}) from None` instead (Ctrl+C reaches the child too).
      - `split_step()`: name `split`, `step_inputs=("read",)`, `output_shape=Clause`, `output_many=True`; `split_clauses(outputs["read"])`.
      - `links_step()`: name `links`, `step_inputs=("read", "split")`, `output_shape=LinkMap`; `map_links(outputs["read"], outputs["split"])`.
      - `def find_step(*, detector: PiiDetector) -> StepSpec`: name `find`, `step_inputs=("read", "split", "links")`, `output_shape=PiiSuggestion`, `output_many=True`; `find_personal_data(PrivacyInput(document=outputs["read"], clauses=outputs["split"], parties=(), terms=outputs["links"].terms), detector)` (O-88; no parties, open question 9).
      - `group_step()`: name `group`, `step_inputs=("read", "find")`, `output_shape=PlaceholderEntity`, `output_many=True`; `group_entities(outputs["read"], outputs["find"])`.
      - `anonymise_step()`: name `anonymise`, `raw_inputs=(RawKind.CONFIRMED_PLACEHOLDERS,)`, `step_inputs=("read",)`, `output_shape=PlaceholderText`; it decodes the last payload with `decode(payloads[-1], shape, part="confirmed_placeholders")`, where `shape: Any = tuple[PlaceholderEntity, ...]`, and returns `anonymise(outputs["read"], entities)`. An empty tuple of payloads raises `ValueError("a sent review has a confirmed privacy check")`.
    - `def draft_steps(*, source_name: str, reader: Reader, detector: PiiDetector, already_read: Document | None = None) -> tuple[StepSpec, ...]`: `read`, `split`, `links`, `find`, `group`.
    - `def sent_steps(*, source_name: str, reader: Reader, detector: PiiDetector, extra: Sequence[StepSpec] = ()) -> tuple[StepSpec, ...]`: the draft steps, `anonymise`, then `extra` (the end-to-end test passes the stand-in AI step there).
  - **Files:** `src/clause_tracer/cli/pipeline.py` (new), `src/clause_tracer/cli/tests/test_pipeline.py` (new).
  - **Tests first:** with an `InMemoryReviewStore`, `make_deps` (S6-M4-T11), a Draft row named `developer-agreement.txt`, and one `SOURCE_FILE` raw record holding `SAMPLE_CONTRACT.read_bytes()`. A counting reader wraps `read_file` from `clause_tracer.ingest` (the child is tested in stage 5; these tests stay in process):
    - `test_draft_steps_run_on_the_sample` (**promise test**, O-46: `run_steps` returns 5 outputs; `group` holds 7 entities and `links.terms` is not empty, as in `python -m clause_tracer.privacy`);
    - `test_draft_steps_run_once` (a second `run_steps` calls the reader 0 times, and every `StepFinished` has `from_store=True`);
    - `test_already_read_document_is_used` (the reader is never called);
    - `test_terms_reach_privacy` (O-88: a `find` step with a recording detector-free check: monkeypatch `clause_tracer.cli.pipeline.find_personal_data` to record its `PrivacyInput`; its `terms` equal `outputs["links"].terms`);
    - `test_anonymise_reads_the_confirmed_list` (save `encode(outputs["group"])` as a `CONFIRMED_PLACEHOLDERS` raw record; `sent_steps` gives a `PlaceholderText` that holds `Person 1` and not `Karim Benali`);
    - `test_crashed_child_with_cancel_is_a_cancel` (a reader that raises `UnreadableFileError({"reason": "child_crashed"})`, and a cancel check that turns true inside the reader: `ReviewCancelled` with `context["step"] == "read"`);
    - `test_crashed_child_without_cancel_is_an_input_error` (the same reader, cancel false: `UnreadableFileError`);
    - `test_no_detector_finds_nothing`.
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** B3, P3, D2, T1, T2; [system design 4.1](../system-design.md#41-the-fixed-pipeline); Q-B8, N8, O-46, O-87, O-88, O-90.
  - **Depends on:** milestone 4 (the runner).

- [x] **S6-M5-T7: The engine: start, auto-delete and "Delete all reviews"**
  - **Build:** Create `src/clause_tracer/cli/env.py` and `src/clause_tracer/cli/engine.py`.
    - In `env.py`, which imports nothing from `_wiring`, `commands` or `engine` (so `_wiring` can build it with no import loop): `@dataclass(frozen=True, slots=True, kw_only=True) class CliEnv`, the things the commands need from outside: `settings_path: Path`, `clock: Clock`, `password_backend: PasswordBackend | None` (`None` means `pinned_backend()`), `ask_passphrase: PassphraseSource`, `stdout: TextIO`, `stderr: TextIO`, `stdout_is_terminal: bool`, `reader: Reader`, `detector: PiiDetector`, `extra_steps: tuple[StepSpec, ...]`, `ai_client: AiClient | None`, `input_classes: Mapping[str, type[StepInputs]]`, `new_cancel_flag: Callable[[], CancelFlag]`, `catch_ctrl_c: bool`.
    - In `engine.py`, which imports `open_or_create_store` by name with `from clause_tracer.cli.keys import ...`, so a test can replace it there: `class Engine` with `settings: Settings`, `data_dir: Path`, `logger: logging.Logger`, `opened: OpenedStore`, `deps: RunDeps`, built only by `open_engine`. `@property def store(self) -> ReviewStore`.
    - `@contextmanager def open_engine(env: CliEnv) -> Iterator[Engine]`. In this order: `settings = load_settings(env.settings_path)`; `data_dir = Path(settings.data_dir)`; `data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)`, where an `OSError` raises `ConfigError({"setting": "data_dir"}) from None` (planner, 5 Dec 2026); enter `EngineLock(data_dir)`; `logger = open_log(data_dir, settings.log_level)`; `opened = open_or_create_store(data_dir, keyring_store=KeyringSecretStore(backend=env.password_backend), ask=env.ask_passphrase, say=<writes the text and a new line to env.stderr>, input_classes=env.input_classes)`; `opened.store.save_playbook(load_starter())`; `sweep_running(opened.store, lock)`; `run_auto_delete(opened.store, settings, env.clock, logger)`. The events go to `stream_sink(env.stderr)` and to `log_event(logger, ...)`; `deps = build_run_deps(store=opened.store, settings=settings, events=<both>, ai_client=env.ai_client, clock=env.clock)`. On leaving, in reverse: `opened.database.close()`, `close_log(logger)`, then the lock's `__exit__`. A failure part-way closes what was opened, in the same reverse order, and is raised again.
    - `def run_auto_delete(store: ReviewStore, settings: Settings, clock: Clock, logger: logging.Logger) -> tuple[ReviewId, ...]`: `now = clock.now()`; `policy = apply_auto_delete_setting(store.load_auto_delete_policy(), settings.auto_delete_days, now)`; save it when it differs from the stored one; `deleted = store.purge_expired(now, days_in_force(policy, now))`; `logger.info("auto_delete count=%d", len(deleted))`; return `deleted`. It never logs an id with a name.
    - `def delete_all_reviews(store: ReviewStore, data_dir: Path, logger: logging.Logger) -> int`: deletes every id of `list_reviews()`, then `close_log(logger)`, then removes every file in `data_dir / LOG_DIR_NAME`; returns the count. It keeps playbooks, the auto-delete policy, secrets, `settings.json` and `engine.lock` (Spec 8.3, ux-copy 4.14 "Your playbooks, customers and key stay").
    - `@contextmanager def ctrl_c_cancels(flag: CancelFlag, *, enabled: bool) -> Iterator[None]`: when `enabled`, sets `signal.signal(signal.SIGINT, <a handler that calls flag.set()>)` and restores the previous handler on leaving (Context7, CPython `signal.signal`, 3 Dec 2026: called from the main thread only; SIGINT is allowed on Windows). When not `enabled`, does nothing. The commands use it only around `run_steps` and `run_sent_review`.
  - **Files:** `src/clause_tracer/cli/env.py` (new), `src/clause_tracer/cli/engine.py` (new), `src/clause_tracer/cli/tests/test_engine.py` (new).
  - **Tests first:** with `make_env` of S6-M5-T12 (written first, in this task's commit, in `env_for_tests.py`): `test_start_makes_the_folder_store_and_starter` (the data folder exists; `load_playbook(STARTER_ID)` is the starter); `test_second_engine_is_refused` (a second `open_engine` while the first is open raises `EngineBusyError`); `test_settings_error_comes_first` (a broken `settings.json`: `ConfigError`, and no data folder is made); `test_start_sweeps_before_it_deletes` (a review left Running with `last_change` 40 days before the clock: after a start it is gone, because the sweep made it Interrupted first); `test_auto_delete_at_start` (**promise test**, O-15, O-49: a Draft with `last_change` 31 days old is deleted at start, and one 29 days old stays); `test_laptop_off_for_months` (O-59: a review last changed 200 days before is deleted at the next start; the log line says `count=1`); `test_lowered_setting_waits_three_days` (O-59: a store started with `auto_delete_days=90`, a review 40 days old; a start with `7`: it stays; a start 3 days later: it is gone); `test_delete_all_reviews` (O-20: two reviews and a log file; afterwards `list_reviews() == ()`, the logs folder is empty, and the starter, the policy and `engine.lock` stay); `test_ctrl_c_handler_is_restored` (inside `ctrl_c_cancels(flag, enabled=True)`, `signal.getsignal(signal.SIGINT)` is not the old handler, and calling it sets the flag; after, the old handler is back); `test_failed_open_releases_the_lock` (a monkeypatched `open_or_create_store` that raises: a second `open_engine` then works up to the same error, not `EngineBusyError`); `test_data_dir_that_is_a_file` (`data_dir` names a file that exists: `ConfigError` with `context == {"setting": "data_dir"}`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I13, T2, T13; [Spec 8.3, 9](../spec.md#83-stored-data); Q-A1, Q-B1, N6, N7, O-15, O-16, O-20, O-49, O-59.
  - **Depends on:** S6-M5-T2, S6-M5-T5, S6-M5-T6.

- [x] **S6-M5-T15: A data folder the app cannot use (build this before S6-M5-T8)**
  - **Build:** In `src/clause_tracer/cli/engine.py`:
    - Add this function above `_say_to`:

      ```python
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
      ```

    - In `open_engine`, replace the two lines `with EngineLock(data_dir) as lock:` and `logger = open_log(data_dir, settings.log_level)` with:

      ```python
          with _locked(data_dir) as lock:
              try:
                  logger = open_log(data_dir, settings.log_level)
              except OSError:
                  raise ConfigError({"setting": "data_dir"}) from None
      ```

    - Nothing else changes. `EngineBusyError` is not an `OSError`, so it passes up as before.
  - **Files:** `src/clause_tracer/cli/engine.py`, `src/clause_tracer/cli/tests/test_engine.py`.
  - **Tests first:** add `test_data_dir_that_cannot_be_used`, with `@pytest.mark.parametrize("name", ["engine.lock", "logs"])`. It makes `tmp_path / "data"`, then puts a blocker at `tmp_path / "data" / name`: for `logs` a file, for `engine.lock` a folder. `open_engine(make_env(tmp_path))` raises `ConfigError` with `context == {"setting": "data_dir"}`. Then it removes the blocker, and a second `open_engine` of the same env works.
  - **Done when:** both cases fail before the change and pass after it, the other tests of `test_engine.py` pass, and `scripts/check.sh` exits 0.
  - **Rules:** I12, T13; extends the `data_dir` rule of S6-M5-T7 (planner, 5 Dec 2026); the owner approved this task (5 Dec 2026).
  - **Depends on:** S6-M5-T7.

- [x] **S6-M5-T8: The `review` command**
  - **Build:** Create `src/clause_tracer/cli/commands.py` with `def review(env: CliEnv, *, input_path: Path, playbook_path: Path | None) -> ExitCode`:
    1. Before the engine opens (open question 12): `data = input_path.read_bytes()` (an `OSError` raises `UnreadableFileError({"reason": "cannot_open"}) from None`); `name = input_path.name.encode("utf-8", "replace").decode("utf-8")`, so a file name that is not valid text can still be saved (planner, 5 Dec 2026); `name` is used below for the reader, the row and the steps; `document = env.reader(data, name=name)`. When `playbook_path` is given: its bytes (an `OSError` raises `PlaybookFormatError({"reason": "unreadable"}) from None`), then `imported = read_playbook_file(..., playbook_id=PlaybookId(uuid.uuid4().hex))`, then print `plain_words("playbook_imported", None, {"name": screen_text(imported.name), "side": screen_text(imported.side), "positions": len(imported.positions)})` to `env.stdout`.
    - Also in `commands.py`: `def screen_text(text: str) -> str` returns `text` with every character whose `unicodedata.category` is `Cc`, `Cf`, `Zl`, `Zp` or `Cs` replaced by one space (planner, 5 Dec 2026). It changes only what is printed, never what is stored.
    2. `with open_engine(env) as engine:`. The playbook id is `STARTER_ID` when no file was given. Otherwise, when a stored playbook `p` has `starter` false and `dataclasses.replace(p, id=imported.id) == imported`, its id is used; else `save_playbook(imported)` and its id is used (open question 11).
    3. `review_id = ReviewId(uuid.uuid4().hex)`; `now = env.clock.now()`; `create_review(ReviewRow(review_id=review_id, schema_version=1, name=name, status=ReviewStatus.DRAFT, playbook_id=<above>, privacy_mode=PrivacyMode.ON if engine.settings.private_mode_default else PrivacyMode.OFF, created_at=now, last_change=now))`; `save_raw(RawRecord(record_id=new_record_id(), schema_version=1, review_id=review_id, kind=RawKind.SOURCE_FILE, payload=data, saved_at=now))`.
    4. Print each warning of the document to `env.stderr` with `message_line(warning.code, None, values)`, where `values` is `{"n": warning.page}` when `warning.page` is not `None`, else `{}`. The warnings come before the steps, so a stopped Draft has shown them (planner, 5 Dec 2026).
    5. `flag = env.new_cancel_flag()`; `with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):` `outputs = run_steps(review_id, draft_steps(source_name=name, reader=env.reader, detector=env.detector, already_read=document), engine.deps, flag)`. A `ReviewCancelled` passes up to `main`, which reports it as a cancelled Draft (S6-M5-T13).
    6. Print to `env.stdout` `plain_words("draft_saved", None, {"id": review_id, "clauses": len(outputs["split"]), "items": len(outputs["group"]), "warnings": len(document.warnings)})` and `plain_words("next_privacy", None, {"id": review_id})`, each on its own line. No contract text and no name is printed (Q-D1). Return `ExitCode.OK` (N9).
  - **Files:** `src/clause_tracer/cli/commands.py` (new), `src/clause_tracer/cli/tests/test_command_review.py` (new).
  - **Tests first:** with `make_env` (an in-process reader that wraps `read_file`): `test_review_saves_a_draft` (exit 0; one review in the store, a Draft named `developer-agreement.txt` with the starter's id and `PrivacyMode.ON`; its `SOURCE_FILE` payload equals the file's bytes; stdout holds the `draft_saved` line with `Clauses: ` and the `next_privacy` line; stdout holds no `Karim Benali`); `test_unreadable_file_leaves_no_review` (a reader that raises `ScannedPdfError()`: the error passes up, and the engine was never opened, so no data folder exists); `test_missing_file` (`UnreadableFileError`, `context == {"reason": "cannot_open"}`); `test_imported_playbook_is_used` (the sample `.ctplaybook`: the row's playbook id is not `STARTER_ID`, stdout holds `Playbook “Sample”`); `test_same_import_twice_is_saved_once` (two reviews with the same file: one non-starter playbook in the store); `test_bad_playbook_stops_before_the_store` (`PlaybookFormatError`; no data folder); `test_private_mode_follows_the_setting` (`private_mode_default: false` in the settings file gives `PrivacyMode.OFF`); `test_warnings_are_printed` (a reader that returns the sample document with `warnings=(InputWarning(code="not_english", page=None),)`: stderr holds the `not_english` line ending `Code: not_english`); `test_warnings_survive_a_stop` (the same warning, and a reader that also sets the shared cancel flag: `review` raises `ReviewCancelled`, and stderr holds the `not_english` line); `test_screen_text` (`screen_text("a\x1b\n\u202e\u200bb\udcff") == "a    b "`, and `screen_text("Zoë Ltd") == "Zoë Ltd"`); `test_odd_file_name_is_saved` (skipped on Windows: a copy of the sample made with the name `os.fsdecode(b"a\xff.txt")`; exit 0, and the row's name is `a?.txt`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I12, I13, T2; [system design 6.2](../system-design.md#62-the-command-line); Q-A3, Q-D1, N9, O-35, O-38; open questions 11 and 12.
  - **Depends on:** S6-M5-T7, S6-M5-T15.

- [x] **S6-M5-T9: The `privacy` command (N11, Q-B9)**
  - **Build:** In `commands.py`:
    - `@dataclass(frozen=True, slots=True, kw_only=True) class PrivacyItem` with `row: int`, `placeholder: str`, `variants: tuple[str, ...]`, `places: int` and `doubt: Doubt | None`. `doubt` is always `None` in stage 6: it is the slot that the first milestone of stage 9 fills (Q-B9, N20).
    - `def privacy_items(document: Document, entities: Sequence[PlaceholderEntity]) -> tuple[PrivacyItem, ...]`: one per entity in order, `row` from 1; `placeholder = plain_words("placeholder_label", entity.kind.value, {"number": entity.number})`; `variants` the distinct texts `document.text[span.start:span.end]` of its spans in order of `span.start`, first one kept; `places = len(entity.spans)`.
    - `def privacy(env: CliEnv, *, review_id: ReviewId, confirm: bool) -> ExitCode`. Inside `open_engine`: the row, or `ReviewNotFoundError({"review_id": review_id})`; a status other than `DRAFT` raises `CommandRefused("not_a_draft", {"id": review_id, "status": plain_words("status", row.status.value, {})})`. Then `run_steps` with `draft_steps(source_name=row.name, ...)` inside `ctrl_c_cancels` (this finishes a stopped Draft). Then:
      - With `confirm`: `payload = encode(outputs["group"])`; save a `CONFIRMED_PLACEHOLDERS` raw record with it unless one with an equal payload exists (I8); `mark_changed(review_id, now)`; print `privacy_confirmed`.
      - Without: print `privacy_heading` (`count` = number of items). No items: print `privacy_empty`. Otherwise one line per item: when `env.stdout_is_terminal`, `privacy_row` (variant `one` when `places == 1`) with `variants` the `screen_text` of each, joined by `" / "`; otherwise `privacy_row` variant `hidden` (or `hidden_one`), and after the rows `privacy_hidden_note` (N11: no flag changes this). Then `privacy_caution` and `next_confirm`.
    - Return `ExitCode.OK`.
  - **Files:** `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/tests/test_command_privacy.py` (new).
  - **Tests first:** each test first runs `review` on the sample: `test_list_on_a_terminal_shows_names` (7 item lines; `Item 4: Person 1, shown as Karim Benali, in 2 places` is one of them); `test_list_off_a_terminal_hides_names` (**promise test**, N11: with `stdout_is_terminal=False`, stdout holds none of the 10 span texts of the sample entities, holds `Item 4: Person 1, in 2 places` and the `privacy_hidden_note` line); `test_names_never_reach_stderr_or_the_log` (stderr and every log file hold no `Karim Benali`); `test_confirm_saves_the_list_once` (two `--confirm` runs: one `CONFIRMED_PLACEHOLDERS` record whose payload decodes to the `group` output; `last_change` is the clock's time); `test_privacy_finishes_a_stopped_draft` (a reader that sets the shared cancel flag when it returns: `review` raises `ReviewCancelled` before its first step, so the row is a Draft with no derived record; then `privacy` with a new `make_env` on the same `tmp_path` and the same `backend` runs every Draft step, calls the reader once more with `name="developer-agreement.txt"`, and shows the 7 items); `test_privacy_of_a_sent_review_is_refused` (`CommandRefused`, key `not_a_draft`, `values["status"] == "Ready to check"`); `test_unknown_review` (`ReviewNotFoundError`); `test_doubt_slot_is_empty` (every `PrivacyItem.doubt` is `None`); `test_control_characters_never_reach_the_screen` (this test makes its own input: a `.txt` file in `tmp_path` holding `This agreement is for 14 Harbour\x1bStreet, Leeds LS1 4AB.` and a new line; after `review` and `privacy`, stdout holds no `\x1b` and holds `14 Harbour Street, Leeds LS1 4AB`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I7, T13; [Spec 4.2](../spec.md#42-privacy-check); Q-A3, Q-B9, N10, N11, N20, O-74, O-78, O-92.
  - **Depends on:** S6-M5-T8.

- [x] **S6-M5-T10: The `send` and `resume` commands (Q-G1, Q-B2, Q-B5)**
  - **Build:** In `commands.py`:
    - `commands.py` imports `run_auto_delete` by name with `from clause_tracer.cli.engine import ...`, so a test can replace it there.
    - `def _run_sent(env: CliEnv, engine: Engine, row: ReviewRow) -> ExitCode`: `set_status(row.review_id, ReviewStatus.RUNNING, env.clock.now())`; with a new flag and `ctrl_c_cancels`, `result = run_sent_review(row.review_id, sent_steps(source_name=row.name, reader=env.reader, detector=env.detector, extra=env.extra_steps), engine.deps, flag)`; then the result is reported first. When `result.status is READY_TO_CHECK`, print `review_ready` and set `code = ExitCode.OK`. Otherwise set `error = result.error`; when `error is None`, raise `ValueError("a run that is not ready has an error")` (this narrows the type for mypy; checked 5 Dec 2026 with `mypy --strict` on a scratch file); `code = report_error(error, stream=env.stderr, logger=engine.logger, version=__version__, values={"id": row.review_id, "n": result.index or 0}, review_id=row.review_id, step=result.step)`. Then `run_auto_delete(...)` (O-16), and return `code`. A fault in auto-delete passes up after the result is shown (planner, 5 Dec 2026).
    - `def send(env: CliEnv, *, review_id: ReviewId) -> ExitCode`. Inside `open_engine`, in this order: the row, or `ReviewNotFoundError`; not `DRAFT` gives `CommandRefused("not_a_draft", ...)`; no `CONFIRMED_PLACEHOLDERS` record gives `CommandRefused("not_confirmed", {"id": review_id})`; `load_playbook(row.playbook_id) is None` gives `CommandRefused("pick_playbook", {"id": review_id})` (Q-B5, O-110); when the review has no `PLAYBOOK_SNAPSHOT` record, save one with `encode(playbook)`; then `_run_sent`.
    - `def resume(env: CliEnv, *, review_id: ReviewId) -> ExitCode`. Inside `open_engine`: the row, or `ReviewNotFoundError`; a status other than `INTERRUPTED` or `FAILED` gives `CommandRefused("not_interrupted", {"id": review_id, "status": <status words>})`; then `_run_sent` (Retry is Resume on a Failed review, Q-B2).
  - **Files:** `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/tests/test_command_send.py` (new).
  - **Tests first:** each test runs `review` and `privacy --confirm` first: `test_send_runs_to_ready_to_check` (exit 0; status `READY_TO_CHECK`; one `PLAYBOOK_SNAPSHOT` record that decodes to the starter; an `anonymise` derived record exists; stdout holds `review_ready`); `test_send_before_confirm_is_refused` (`not_confirmed`; still a Draft); `test_send_with_a_deleted_playbook_is_refused` (import a playbook, confirm, `delete_playbook` it through the store: `pick_playbook`); `test_send_twice_is_refused` (`not_a_draft`); `test_cancel_interrupts` (`extra_steps=(echo_step(),)`, a `CountingClient` whose `on_call` sets the shared cancel flag after call 1: exit 6, status `INTERRUPTED`, stderr holds `stopped at step 7`); `test_resume_finishes_without_repeating` (**promise test**, O-48: after that cancel, `resume` with a new `make_env` on the same `tmp_path` and `backend` (so a new cancel flag) and a new `CountingClient`: exit 0, `READY_TO_CHECK`, the new client got 2 requests, for parts 2 and 3, and the reader was called once in the whole test: both `make_env` calls get the same counting reader); `test_retry_a_failed_review` (a stand-in step that raises `EmptyInputError()` once: exit 3, `FAILED`; `resume`: `READY_TO_CHECK`); `test_resume_a_draft_is_refused` (`not_interrupted`, `values["status"] == "Draft"`); `test_send_restarts_the_clock` (N6: the clock moved 10 days between `review` and `send`; `last_change` follows); `test_auto_delete_fault_does_not_hide_the_result` (after `review` and `privacy --confirm`, monkeypatch `clause_tracer.cli.commands.run_auto_delete` to raise `StorageCorruptError({"part": "database"})`: `send` raises it, stdout holds the `review_ready` line, and the status is `READY_TO_CHECK`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I12, T13; [Spec 6.3](../spec.md#63-review-statuses); Q-B2, Q-B5, Q-G1, N6, O-36, O-48, O-110.
  - **Depends on:** S6-M5-T9.

- [x] **S6-M5-T11: The `list` command (N21)**
  - **Build:** In `commands.py`, `def list_reviews(env: CliEnv) -> ExitCode`. Inside `open_engine`: no review prints `list_empty`. Otherwise, for each id of `store.list_reviews()`, the row, and one line. When `load_review` raises `StorageCorruptError`: if `error.context.get("part") == "database"`, raise it again; otherwise print `plain_words("list_row", "damaged", {"id": review_id})` and go on to the next id (owner, 5 Dec 2026). For a row that loads: with `env.stdout_is_terminal`, `list_row` with `{"id", "name", "status", "date"}`, the name as `screen_text(row.name)`; otherwise `list_row` variant `hidden` without the name. `date` is `row.last_change.astimezone(UTC).date().isoformat()`. `status` is the `status` words. Listing changes nothing (opening is not a change, Spec 9). Return `OK`.
  - **Files:** `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/tests/test_command_list.py` (new).
  - **Tests first:** `test_empty_store`; `test_one_line_per_review_sorted_by_id` (two reviews; the lines `Review <id>: developer-agreement.txt, Draft, last changed 2026-11-16`); `test_name_only_on_a_terminal` (with `stdout_is_terminal=False`, no `developer-agreement.txt`); `test_listing_changes_nothing` (`last_change` is the same before and after); `test_damaged_review_does_not_stop_the_list` (two reviews; monkeypatch `SqlCipherReviewStore.load_review` to raise `StorageCorruptError({"part": "blob"})` for the first id in sorted order and to call the real method for the other: exit 0, the damaged line for the first and the normal line for the second); `test_damaged_database_stops_the_list` (the same patch with `{"part": "database"}`: `StorageCorruptError`); `test_name_has_no_control_characters` (patch `load_review` to return the row with the name `"a\x1bb.txt"`: stdout holds `a b.txt` and no `\x1b`).
  - **Done when:** the tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** I8, T2; [Spec 9](../spec.md#9-running-the-app); N21.
  - **Depends on:** S6-M5-T8.

- [x] **S6-M5-T12: `main`, the composition root and the test environment**
  - **Build:**
    - In `src/clause_tracer/cli/__main__.py`, `def main(argv: Sequence[str] | None = None, *, env: CliEnv | None = None) -> int`. `argparse` with `--version` as now and subcommands (`add_subparsers(dest="command")`, not required): `review` (`--input`, required, a `Path`; `--playbook`, a `Path`), `privacy` (`--review`, required; `--confirm`, `store_true`), `send` (`--review`, required), `resume` (`--review`, required) and `list`. When `args.command` is `None`, call `parser.print_help()` and return 0, before any env is built, so `cli/tests/test_smoke.py` stays unchanged (planner, 5 Dec 2026). `env = env or build_cli_env()`. Then call the command of S6-M5-T8 to T11 and return `int` of its exit code. Around the call:
      - `CommandRefused`: write `message_line(refusal.key, None, refusal.values)` to `env.stderr`; return `int(refusal.exit_code)`.
      - `KeyboardInterrupt` (Ctrl+C outside a run): write `message_line("stopped_by_user", None, {})`; return 6.
      - `ReviewCancelled` from `review` or `privacy` (a Draft): `report_error(error, ..., draft=True, values={"id": <review id from the context>})`.
      - Any other `Exception`: `report_error(error, stream=env.stderr, logger=None, version=__version__, values=error_values(error, env=env, review_id=getattr(args, "review", None) or ""))`. `review` and `list` have no `--review`, and a fault inside this handler would print a traceback, so `args.review` is never read directly here (planner, 5 Dec 2026). `def error_values(error: Exception, *, env: CliEnv, review_id: str) -> dict[str, str | int]` reads no file and raises nothing. It gives `id`, `file=str(env.settings_path)`, `status=""`, `code=""`, and from the context of a `ClauseTracerError` (an empty context for any other error): `n=context.get("page", 0)`, `setting=context.get("setting", "")` and `folder=context.get("folder", "")`. The log of these errors is written by the command while its engine is open: each command catches `Exception` inside `open_engine`, calls `log_error(engine.logger, error=error, exit_code=exit_code_for(error), review_id=<its review id or None>, step=None)`, and raises it again. `CommandRefused` is not logged.
      - `SystemExit` from argparse (exit 2 and its own text) is not caught: it is not an `Exception`. Python's default hook never prints a traceback, because every `Exception` is caught (S6-M4-T14).
    - In `src/clause_tracer/cli/_wiring.py`, `def build_cli_env() -> CliEnv`: `settings_path=settings_path()`, `clock=SystemClock()`, `password_backend=None`, `ask_passphrase=terminal_passphrase`, `stdout=sys.stdout`, `stderr=sys.stderr`, `stdout_is_terminal=sys.stdout.isatty()`, `reader=read_file_in_child`, `detector=NoDetector()`, `extra_steps=()`, `ai_client=None`, `input_classes={}` (stage 6 has no AI step), `new_cancel_flag=CancelFlag`, `catch_ctrl_c=True`. Before it builds the env, `build_cli_env` calls `stream.reconfigure(errors="replace")` on each of `sys.stdout` and `sys.stderr` that is an `io.TextIOWrapper`, so a letter the output's encoding does not have is printed as `?` and never stops the command (local run, 5 Dec 2026: a `cp1252` stream raises `UnicodeEncodeError` for `ż` without this) (planner, 5 Dec 2026).
    - In `src/clause_tracer/cli/tests/env_for_tests.py`, `def make_env(tmp_path: Path, *, settings: Mapping[str, object] | None = None, stdout_is_terminal: bool = True, reader: Reader | None = None, extra_steps: tuple[StepSpec, ...] = (), ai_client: AiClient | None = None, cancel_flag: CancelFlag | None = None, clock: FixedClock | None = None, backend: PasswordBackend | None = None) -> CliEnv`: writes `settings.json` under `tmp_path / "config"` with `data_dir` `tmp_path / "data"` and `default_model` `"m1"` (as `make_deps` of S6-M4-T11), plus `settings`; `clock` or `FixedClock(NOW)`; `backend` or a new `InMemoryPasswordBackend()` (a test that calls `make_env` twice for one store passes the same `backend`, or the second call cannot find the master key); `ask_passphrase` that fails the test if called; `io.StringIO` streams; `reader` or `read_file` from `clause_tracer.ingest`; `NoDetector()`; `input_classes={"echo": EchoInputs}`; `new_cancel_flag` that returns `cancel_flag` when given, else a new `CancelFlag`; `catch_ctrl_c=False`.
  - **Files:** `src/clause_tracer/cli/__main__.py`, `src/clause_tracer/cli/_wiring.py`, `src/clause_tracer/cli/tests/env_for_tests.py` (new; its `make_env` is written first, in S6-M5-T7), `src/clause_tracer/cli/tests/test_main.py` (new), `tests/test_cli_end_to_end.py` (unchanged: `--version` still works).
  - **Tests first:** `test_refusal_prints_its_words_and_code` (`send` before confirm: return 2, stderr ends `Code: not_confirmed`); `test_unknown_review_exits_2` (stderr holds `No review has the id nope`); `test_ctrl_c_outside_a_run` (a reader that raises `KeyboardInterrupt`: return 6, `Code: stopped_by_user`); `test_cancelled_draft_words` (a `review` whose reader sets the cancel flag: return 6, stderr holds `stopped before its privacy check` and `clause-tracer privacy --review`); `test_internal_error_prints_no_traceback` (a reader that raises `RuntimeError("Heron9Canary")`: return 1, stderr holds `Code: internal` and the details block, and no `Traceback` and no `Heron9Canary`); `test_config_error_names_the_setting` (`{"auto_delete_days": 14}`: return 5, stderr holds `auto_delete_days`); `test_real_env_is_built` (`build_cli_env()` has `reader is read_file_in_child` and `catch_ctrl_c` true); `test_error_in_a_command_with_no_review_option` (`list` with a settings file that is not JSON: return 5, stderr ends with the details block and holds no `Traceback`); `test_slow_page_names_the_page` (a reader that raises `UnreadableFileError({"reason": "page_too_slow", "page": 5})`: return 3, stderr holds `Reading page 5`); `test_unfinished_store_names_the_folder` (monkeypatch `clause_tracer.cli.engine.open_or_create_store` to raise `StorageCorruptError({"part": "database", "reason": "unfinished", "folder": "X"})`: `list` returns 5 and stderr holds `key-source.json in X`); `test_odd_letters_never_crash_the_output` (monkeypatch `sys.stdout` with `io.TextIOWrapper(io.BytesIO(), encoding="cp1252")`; `build_cli_env().stdout.write("ż")` and a flush raise nothing).
  - **Done when:** the tests pass, `.venv/bin/uv run clause-tracer --version` still prints the version, and `scripts/check.sh` exits 0.
  - **Rules:** B3, I7, I12, I13; ADR 0005; [system design 6.2](../system-design.md#62-the-command-line); Q-B3, O-105.
  - **Depends on:** S6-M5-T8 to S6-M5-T11.

- [x] **S6-M5-T13: The end-to-end test of the stage (O-46 to O-49)**
  - **Build:** Create `tests/test_stage6_end_to_end.py`. It calls `main` with `make_env` and the real child reader (`read_file_in_child`), so the contract is read in a child process as in use.
  - **Tests first:** `test_sample_review_from_draft_to_ready_to_check` (**promise test**, the stage's Done-when, O-46, O-47, O-48): `review --input SAMPLE_CONTRACT` (exit 0); `privacy --review <id>` (exit 0, 7 items); `privacy --review <id> --confirm`; `send --review <id>` with `extra_steps=(echo_step(),)` and a `CountingClient` whose `on_call` sets the shared cancel flag after call 1 (exit 6, status Interrupted in `list`); `resume --review <id>` with a new `make_env` on the same `tmp_path` and `backend` and a new `CountingClient` (exit 0; it got 2 requests; `list` shows `Ready to check`). Then no file under the data folder holds `Karim Benali` in UTF-8 (**encrypted at rest**, O-47; positive control: the sample's bytes hold it). `test_review_is_deleted_on_schedule` (**promise test**, O-49: after the review above, first move the clock to 30 days minus 1 second after the resume and run `list`: the review is still listed; then move it to 30 days plus 1 second and run `list`: it prints `No reviews yet.`. The order matters, because a deleted review cannot come back).
  - **Files:** `tests/test_stage6_end_to_end.py` (new).
  - **Done when:** the tests pass on Linux and Windows CI, and `scripts/check.sh` exits 0.
  - **Rules:** T3, T4, T13; [system design 15.6](../system-design.md#156-stage-6-the-encrypted-store-secrets-the-runner-and-the-first-commands) (Done when); O-46 to O-49.
  - **Depends on:** S6-M5-T12.

- [x] **S6-M5-T14: The `cli` README and the docs**
  - **Build:** Docs only.
    - `src/clause_tracer/cli/README.md`: new sections "Commands" (the five commands, their flags, their output and exit codes, and the refusals with their exit codes), "The playbook file" (the format of S6-M5-T1, its limits, its reasons, export), "The starter", "Keys and the passphrase" (S6-M5-T5; the passphrase is typed for each command where there is no password store, N12; one saved key serves every data folder and is never written over), "The steps" (S6-M5-T6, and `NoDetector` until stage 7), "Start-up" (the order of S6-M5-T7; a data folder the app cannot use gives the `data_dir` settings error, S6-M5-T15), "Auto-delete" and "Real names on the screen" (N11 and the review name). Every new public name in backticks.
    - `src/clause_tracer/cli/samples/README.md`: as in S6-M5-T1.
    - `docs/system-design.md`: section 6.2, replace the code block with the five commands, `clause-tracer serve --stdio` (stage 12) and the module line, and after the exit-code sentence add "`review` stops at the privacy check with exit 0 (owner, 3 Dec 2026, N9). The refusals \"not a draft\", \"not confirmed\", \"pick a playbook\" and \"not interrupted\" give 2, the passphrase refusals 5, and Ctrl+C outside a run 6 (owner, 4 Dec 2026, open question 10). `--output` comes with the report in stage 11 (Q-D1)."; section 15.6, under "Builds", the **Commands** bullet becomes "settings loaded once, exit codes, logs that carry no contract text, and the commands `review`, `privacy`, `send`, `resume` and `list` (section 6.2)"; under "Not yet decided", delete the items "The playbook file format" and "How the command-line tool does the privacy check", and add under "Builds" "**Playbook file** (owner, 3 Dec 2026): strict JSON, `.ctplaybook`, read and written in `cli` (Q-A2, N14)." and "**Privacy check on the command line** (owner, 3 Dec 2026): `review` stops at a Draft; `privacy` shows the list and confirms it; `send` runs the review (Q-A3, Q-G1)."; section 15.11, under "Builds", add "`review --output` writes the report (Q-D1)."; section 15.7, under "Builds", add "The `find` step stores the detector's findings as a raw record and raises its version (stage 6 passes `NoDetector`)."
    - `docs/spec.md` section 13: mark the playbook-file line "Decided 3 Dec 2026: strict JSON, `.ctplaybook` (system design 15.6)."
    - `docs/system-design.md` section 5.2: add "A new store uses a master key that the password store already holds, and never writes over it (owner, 5 Dec 2026)."
    - `docs/adr/0006-encrypted-storage-and-secrets.md`: add to the stage 6 amendment "A new store uses a master key that the password store already holds, and never writes over it (owner, 5 Dec 2026)."; also (owner, 4 Dec 2026, open question 3) change "It stores only a random 32-byte master key" to "It stores only the random 32-byte master key and the API key; never contract data", and add to the stage 6 amendment "With no password store, the API key is saved inside the encrypted file (N13 b)."
    - `docs/plans/README.md`: the one-list rows of the playbook format (O-72), the command-line privacy check (O-74), the privacy chain (O-77) and doubt marks (O-78): mark each "Closed by stage 6, milestone 5"; in "Work moved from stage 6 to a later stage", add "Typed party details on the command line: the first milestone of stage 9 (owner, 4 Dec 2026, open question 9)", and "The detector's findings as a raw record: stage 7".
  - **Files:** the six files above.
  - **Done when:** every link added resolves; `scripts/copy_lint.py` shows 0 FAIL; `scripts/check.sh` exits 0.
  - **Rules:** S3; [WRITING_DOCS.md](../../WRITING_DOCS.md) section 9; O-35 to O-40, O-72, O-74, O-77, O-78.
  - **Depends on:** S6-M5-T1 to S6-M5-T13, and S6-M5-T15.

**Fixes from the milestone 5 code review (5 Dec 2026).** Build S6-M5-T16 to T23 in order, before milestone 6. Each task is one commit with its `Task:` footer, and ticks its own box. Each is written against the code as the task before it leaves it. "Quick checks" means ruff, the format check, mypy, the import rules, the copy lint and the touched tests; the full check runs on GitHub. Do not change an existing test or its expected values; if one fails, stop and report. Do not edit an owner table.

- [x] **S6-M5-T16: The playbook line comes before the contract is read (open question 11)**
  - **Build:** In `review` in `src/clause_tracer/cli/commands.py`, move the whole playbook block to the top of the function: the line `imported: Playbook | None = None` and the `if playbook_path is not None:` block with everything inside it. After the move the order is: playbook block, then the `try` that reads `input_path`, then `name = ...`, then `document = env.reader(data, name=name)`, then `with open_engine(env) ...`. No other line changes. This replaces the order in step 1 of S6-M5-T8.
  - **Files:** `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/tests/test_command_review.py`.
  - **Tests first:**
    - `test_playbook_line_comes_before_the_contract_is_read`: a list `seen`; a reader that appends `_stdout(env)` to `seen` and returns `read_file(data, name=name)`; `env = make_env(tmp_path, reader=reader)`; `review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)`; assert `"Playbook “Sample”" in seen[0]`.
    - `test_bad_playbook_stops_before_the_contract_is_read`: the bad file of `test_bad_playbook_stops_before_the_store`; a reader that appends `name` to a list and returns `read_file(data, name=name)`; `review` raises `PlaybookFormatError`; the list is empty.
  - **Done when:** the new tests fail before the change and pass after it; quick checks pass.
  - **Rules:** open question 11 (owner, 4 Dec 2026).
  - **Depends on:** S6-M5-T14.

- [x] **S6-M5-T17: Read a file only up to its limit**
  - **Build:** In `commands.py`:
    - Import `from clause_tracer.ingest.limits import MAX_FILE_BYTES`; add `MAX_PLAYBOOK_BYTES` to the import from `clause_tracer.cli.playbook_file`; add `InputTooLargeError` to the import from `clause_tracer.core`.
    - Replace `playbook_data = playbook_path.read_bytes()` with these two lines inside the same `try`:
      ```python
      with playbook_path.open("rb") as handle:
          playbook_data = handle.read(MAX_PLAYBOOK_BYTES + 1)
      ```
      `read_playbook_file` already refuses the longer data with `too_large`.
    - Replace `data = input_path.read_bytes()` with these two lines inside the same `try`:
      ```python
      with input_path.open("rb") as handle:
          data = handle.read(MAX_FILE_BYTES + 1)
      ```
    - Directly after that `try` block, before `name = ...`, add:
      ```python
      if len(data) > MAX_FILE_BYTES:
          raise InputTooLargeError({"size_bytes": len(data), "limit_bytes": MAX_FILE_BYTES})
      ```
  - **Files:** `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/tests/test_command_review.py`.
  - **Tests first:**
    - `test_large_contract_is_read_only_to_the_limit`: `big = tmp_path / "big.txt"`; `with big.open("wb") as handle: handle.truncate(MAX_FILE_BYTES + 10)`; a reader that appends `name` to a list and returns `read_file(data, name=name)`; `review` raises `InputTooLargeError`; `context["size_bytes"] == MAX_FILE_BYTES + 1`; the list is empty; `tmp_path / "data"` does not exist.
    - `test_large_playbook_is_read_only_to_the_limit`: a file of `MAX_PLAYBOOK_BYTES + 10` bytes made the same way; `monkeypatch.setattr("clause_tracer.cli.commands.read_playbook_file", recording)`, where `recording(data: bytes, *, playbook_id: PlaybookId) -> Playbook` appends `len(data)` to a list and returns `read_playbook_file(data, playbook_id=playbook_id)` (the real function, imported in the test from `clause_tracer.cli.playbook_file`); `review` raises `PlaybookFormatError` with `context["reason"] == "too_large"`; the list is `[MAX_PLAYBOOK_BYTES + 1]`.
  - **Done when:** the new tests fail before the change and pass after it; quick checks pass.
  - **Rules:** I11, T2; [AGENTS.md](../../AGENTS.md) "Treat contracts as untrusted".
  - **Depends on:** S6-M5-T16.

- [x] **S6-M5-T18: A stopped start leaves no Draft, and Ctrl+C is not logged as a fault**
  - **Build:** In `commands.py`:
    - Add `import contextlib`.
    - In `review`, put the two calls `engine.store.create_review(...)` and `engine.store.save_raw(...)`, with their arguments unchanged, inside one `try`, and add after it:
      ```python
      except BaseException:
          with contextlib.suppress(Exception):
              engine.store.delete_review(review_id)
          raise
      ```
      `delete_review` does nothing for a review that was never made. A failed delete never hides the first error.
    - In `_LogFaults.__exit__`, replace the condition `error is not None and not isinstance(error, CommandRefused)` with `isinstance(error, Exception) and not isinstance(error, CommandRefused)`.
  - **Files:** `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/tests/test_command_review.py`.
  - **Tests first:** import `SqlCipherReviewStore` from `clause_tracer.adapters.storage` and `main` from `clause_tracer.cli.__main__`.
    - `test_ctrl_c_while_saving_leaves_nothing`: `monkeypatch.setattr(SqlCipherReviewStore, "save_raw", stop)`, where `stop(self: object, record: object) -> None` raises `KeyboardInterrupt`; `main(["review", "--input", str(SAMPLE_CONTRACT)], env=env) == 6`; then `monkeypatch.undo()`; inside `open_engine(env)`, `not engine.store.list_reviews()`; no file in `tmp_path / "data" / "logs"` holds `error code=`.
    - `test_failed_save_leaves_nothing`: the same patch with a function that raises `OSError`; `review(...)` raises `OSError`; after `monkeypatch.undo()`, no review is stored.
  - **Done when:** the new tests fail before the change and pass after it; quick checks pass.
  - **Rules:** I8, T2; S6-M5-T12 (the log holds faults only).
  - **Depends on:** S6-M5-T17.

- [x] **S6-M5-T19: An empty privacy list still shows the caution and the next step**
  - **Build:** In `privacy` in `commands.py`, move these two lines out of the `else:` block, to run after the whole `if not items:` / `else:` for both cases, at the same indent as `if not items:`:
    ```python
    _line(env.stdout, plain_words("privacy_caution", None, {}))
    _line(env.stdout, plain_words("next_confirm", None, {"id": review_id}))
    ```
    The hidden note stays in the `else:` block. This replaces the sentence of S6-M5-T9 that starts "No items".
  - **Files:** `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/tests/test_command_privacy.py`.
  - **Tests first:** `test_empty_list_shows_the_caution_and_the_next_step`: write `Payment is due in 30 days.` and a new line to `tmp_path / "plain.txt"`; `review` it; take the review id from the store; `privacy(env, review_id=review_id, confirm=False)`; stdout holds `Items: 0`, `No personal details were found`, `The check can miss things.` and `--confirm.`, and does not hold `Real names are shown only on the screen`. Run it with `stdout_is_terminal=False`.
  - **Done when:** the new test fails before the change and passes after it; quick checks pass.
  - **Rules:** [Spec 4.2](../spec.md#42-privacy-check); I7.
  - **Depends on:** S6-M5-T18.

- [x] **S6-M5-T20: A slow page in a sent run names the page**
  - **Build:** In `_run_sent` in `commands.py`, in the `else:` block, directly before `code = report_error(`, add:
    ```python
    index = result.index or 0
    context = error.context if isinstance(error, ClauseTracerError) else {}
    ```
    and change the `values` argument to `values={"id": row.review_id, "n": context.get("page", index)},`. Add `ClauseTracerError` to the import from `clause_tracer.core`.
  - **Files:** `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/tests/test_command_send.py`.
  - **Tests first:** `test_slow_page_in_a_sent_run_names_the_page`: a helper `_slow_page_step()` with the same `StepSpec` fields as `_failing_once`, name `slow`, whose `run` raises `UnreadableFileError({"reason": "page_too_slow", "page": 5})`; `_prepared(tmp_path, extra_steps=(_slow_page_step(),))`; `send` returns `ExitCode.INPUT_FILE`; stderr holds `Reading page 5`; the status is `FAILED`.
  - **Done when:** the new test fails before the change and passes after it; quick checks pass.
  - **Rules:** I12.
  - **Depends on:** S6-M5-T19.

- [x] **S6-M5-T21: A closed output stops the command quietly with exit 5 (open question 17)**
  - **Build:**
    - In `src/clause_tracer/cli/logs.py`, add `import errno` and `import sys`, and:
      ```python
      def is_closed_output(error: BaseException) -> bool:
          """True when a write failed because the reader of the output has gone."""

          if isinstance(error, BrokenPipeError):
              return True
          is_windows = sys.platform == "win32"
          return is_windows and isinstance(error, OSError) and error.errno == errno.EINVAL
      ```
    - In `commands.py`, import `is_closed_output` with the other names from `cli.logs`, and make the body of `_LogFaults.__exit__`:
      ```python
      if not isinstance(error, Exception) or isinstance(error, CommandRefused):
          return
      if is_closed_output(error):
          return
      log_error(...)
      ```
      with the arguments of `log_error` unchanged.
    - In `src/clause_tracer/cli/__main__.py`, add `import contextlib`, `import os`, `from typing import TextIO`, and `is_closed_output` to the import from `cli.logs`. As the first lines inside `except Exception as error:`, add:
      ```python
      if is_closed_output(error):
          _silence(chosen.stdout)
          _silence(chosen.stderr)
          return int(ExitCode.LOCAL)
      ```
      and add, after `_line`:
      ```python
      def _silence(stream: TextIO) -> None:
          """Send what is left for a closed output to nowhere, so the exit stays quiet."""

          with contextlib.suppress(OSError, ValueError):
              number = stream.fileno()
              devnull = os.open(os.devnull, os.O_WRONLY)
              os.dup2(devnull, number)
      ```
      This follows the Python documentation, "Note on SIGPIPE" in the `signal` module. A local run on Linux (5 Dec 2026): with this pattern and exit 5, a closed pipe leaves stderr empty; without it, Python prints "Exception ignored" and exits 120.
  - **Files:** `src/clause_tracer/cli/logs.py`, `src/clause_tracer/cli/commands.py`, `src/clause_tracer/cli/__main__.py`, `src/clause_tracer/cli/tests/test_main.py`, `src/clause_tracer/cli/tests/test_logs.py`.
  - **Tests first:**
    - In `test_logs.py`, `test_is_closed_output`: `is_closed_output(BrokenPipeError())` is true; `is_closed_output(OSError(errno.EINVAL, "x")) is (sys.platform == "win32")`; `OSError(errno.ENOSPC, "x")` and `RuntimeError()` give false.
    - In `test_main.py`, `test_closed_output_is_quiet`: a class `_ClosedOutput(io.StringIO)` whose `write(self, text: str) -> int` raises `BrokenPipeError`; `env = dataclasses.replace(make_env(tmp_path), stdout=_ClosedOutput())`; `main(["list"], env=env) == 5`; `_stderr(env) == ""`; no file in `tmp_path / "data" / "logs"` holds `error code=`.
    - In `test_main.py`, `test_closed_pipe_is_quiet_for_real`, with this module constant:
      ```python
      _CLOSED_PIPE_SCRIPT = """
      import dataclasses, sys
      from pathlib import Path

      from clause_tracer.cli.__main__ import main
      from clause_tracer.cli.tests.env_for_tests import make_env

      sys.stdin.readline()
      env = make_env(Path(sys.argv[1]))
      env = dataclasses.replace(env, stdout=sys.stdout, stderr=sys.stderr)
      raise SystemExit(main(["list"], env=env))
      """
      ```
      Start `[sys.executable, "-c", _CLOSED_PIPE_SCRIPT, str(tmp_path)]` with `subprocess.Popen` and `PIPE` for stdin, stdout and stderr; close `process.stdout`; write `b"go\n"` to stdin and close it; read stderr to its end; `process.wait(timeout=60) == 5`; the stderr bytes are `b""`.
  - **Done when:** the tests pass on Linux, and quick checks pass. Windows is checked by CI only: if the real-pipe test fails there, stop and report the output. Do not change its expected values.
  - **Rules:** I12; open question 17 (owner, 5 Dec 2026).
  - **Depends on:** S6-M5-T20.

- [x] **S6-M5-T22: A playbook file with a blank text is refused (open question 16)**
  - **Build:** In `src/clause_tracer/cli/playbook_file.py`:
    - Replace `_has_hidden_characters` with two functions. `_texts(file: _PlaybookFile) -> list[str]` holds the lines of `_has_hidden_characters` that build the list `texts`, unchanged, and returns `texts`. `_has_hidden_characters(file)` returns `any(_holds_hidden_character(text) for text in _texts(file))`.
    - Add:
      ```python
      def _has_blank_text(file: _PlaybookFile) -> bool:
          return any(text.strip() == "" for text in _texts(file))
      ```
    - In `read_playbook_file`, directly after the two lines that raise `hidden_characters`, add:
      ```python
      if _has_blank_text(file):
          raise _refusal("bad_content")
      ```
  - **Files:** `src/clause_tracer/cli/playbook_file.py`, `src/clause_tracer/cli/tests/test_playbook_file.py`.
  - **Tests first:** `test_blank_text_is_refused`, parametrized; each case raises `PlaybookFormatError` with `context["reason"] == "bad_content"`, read with `allow_why_notes=True`:
    - `_file(name="   ")`; `_file(side=" ")`; `_position(topic=" ")`; `_position(why_note=" ")`;
    - `_file(positions=[p])` where `p` is `{"type": "yes_no", "id": "1", "topic": "Late fee", "question": " ", "yes_level": "preferred", "no_level": "acceptable", "missing_level": "unsure"}`;
    - `_file(positions=[p])` where `p` is `{"type": "words", "id": "1", "topic": "Cap", "preferred": "a", "acceptable": "b", "walk_away": "c", "missing_level": "unsure"}` with, in turn, `preferred`, `acceptable` and `walk_away` set to `" "`.
  - **Done when:** the new cases fail before the change and pass after it; quick checks pass.
  - **Rules:** open question 16 (owner, 5 Dec 2026); I9.
  - **Depends on:** S6-M5-T21.

- [x] **S6-M5-T23: The `cli` README and the docs after the fixes**
  - **Build:** Docs only.
    - `src/clause_tracer/cli/README.md`:
      - "Commands": after the sentence "Ctrl+C outside a run gives exit 6 with `stopped_by_user`.", add: "A closed output, such as a pipe whose reader has gone, stops the command with exit 5 and no words (`is_closed_output`). `review` reads at most one byte over each size limit, prints the playbook line before it reads the contract, and deletes the new review if its source file is not saved. An empty privacy list still shows the caution and the confirm command. The words of a refusal and its exit code are in `REFUSAL_EXIT`; `error_values` fills the words of a fault; `plain_words` gives a row with no code; `privacy_items` builds one `PrivacyItem` per placeholder; `ctrl_c_cancels` turns Ctrl+C into a cancel during a run."
      - "The playbook file": after the sentence that ends "`why_notes` or `playbook_problem`.", add: "A text that holds only spaces gives `bad_content`."
    - `docs/system-design.md`, section 6.2: after the sentence that ends "and Ctrl+C outside a run 6 (owner, 4 Dec 2026, open question 10).", add: "A closed output gives 5 with no words (owner, 5 Dec 2026)."
  - **Files:** `src/clause_tracer/cli/README.md`, `docs/system-design.md`.
  - **Done when:** `scripts/copy_lint.py` shows 0 FAIL; quick checks pass.
  - **Rules:** S3.
  - **Depends on:** S6-M5-T22.

### M6: Close the stage

When this milestone is done, the coverage floors and the architecture tests are on, the docs match the code, and the notes for the next stage are written.

**Build order.** T1 to T4, then T6, then T5, on the branch `feat/cli-m6-checks-and-close`. T1 to T3 and T6 add checks. If one of them fails on the code of milestones 1 to 5, stop and bring the failure to the lead: do not change app code to make it pass, do not lower a floor, and do not add a test that only raises a number (T6). The two `__main__.py` files of T1 are the only app files T1 to T3 add.

**Checks on the owner's computer** (owner, 5 Dec 2026). Do not run `scripts/check.sh` there. Where a task of this milestone says that `scripts/check.sh` exits 0, or that a CI job passes, run only the quick checks (`ruff check`, `ruff format --check`, `mypy src scripts`, `lint-imports`, `scripts/copy_lint.py`, `scripts/check_owner_tables.py --commits main` and the tests of the folders the task touches), then tick the task. The full check runs on GitHub for the pull request, and the lead reads it there.

**Facts checked for M6** (4 Dec 2026):

- Local run, `coverage` 7.18.0 (the locked version), the `cli` and `adapters` tests and the three child-process tests of `tests/`: `coverage report --include='src/clause_tracer/cli/*'` lists the files in `cli/tests/` too, so a floor counts the module's own test files, as the floors of stages 1 to 5 already do. `cli` was at 92% on that run. The code of `_child.py` is measured (94%), because its tests call it in the same process. `_limits_windows.py` was at 32% on Linux, and `_limits.py` is not run on Windows.
- Local run on the code of 4 Dec 2026: the string literals of the package outside `tests/` folders name one host, `schemas.openxmlformats.org`, in four Word XML namespace names (`ingest/_xml.py`, `ingest/_word_body.py` twice, `ingest/_word_side.py`). No file names `openrouter.ai` or `github.com` yet. A probe over the text of milestones 1 to 5 of this plan found that the endings `sh`, `info` and any ending matched in capitals hit Python and file names (`check.sh`, `logger.info`, `WrittenBy.AI`), so the host pattern reads lower case only and leaves those endings out; `call.ai` (an attribute in S6-M4 test code, not in a string) is the one name that remains.
- Local run: the drafts of `tests/test_architecture.py` and `tests/test_host_strings.py` below pass `ruff check`, `ruff format --check` and `mypy --strict`. On the code of 4 Dec 2026, every test in them passes except the three that need the files of milestones 2, 3 and 5 (`cli/_wiring.py`, `cli/samples/`, the adapters' `__main__.py` files) and of S6-M6-T1.

- [x] **S6-M6-T1: The tests across modules (O-65, O-66)**
  - **Build:**
    - Create `tests/test_architecture.py` exactly as below. It checks three rules of testing strategy 12: importing `cli` loads no Presidio and no spaCy; each of the nine modules of ADR 0004 has a `README.md`, a `__main__.py`, a `tests/` folder and a `samples/` folder; and each adapter folder has its own `README.md` and `__main__.py` (Q-D5).
    - Create `src/clause_tracer/adapters/presidio/__main__.py` and `src/clause_tracer/adapters/openrouter/__main__.py`, each as `src/clause_tracer/checking/__main__.py` is, with its own name: the docstring `"""Run the presidio adapter alone: python -m clause_tracer.adapters.presidio."""` and the line `print("clause_tracer.adapters.presidio: not built yet (see README.md)")`; for the other, `openrouter` in both places.
    - In `src/clause_tracer/adapters/presidio/README.md` and `src/clause_tracer/adapters/openrouter/README.md`, replace the text of "Run alone" with: "`.venv/bin/uv run python -m clause_tracer.adapters.<name>` prints that it is not built yet. When it is built, it runs alone against a sample, with no real key and no real contract (Constitution S1)." with `<name>` as `presidio` or `openrouter`.
    - In `src/clause_tracer/adapters/__main__.py`, replace the printed line with `print("clause_tracer.adapters: run each adapter alone, for example python -m clause_tracer.adapters.storage")`. Change nothing else in the file.
    - In `tests/README.md`, add this row after the row of `test_cli_end_to_end.py`:
      ```markdown
      | `test_architecture.py` | Importing `cli` loads no Presidio or spaCy; every module and adapter folder has its files (testing strategy 12) |
      ```
    ```python
    """Architecture tests across the modules (testing strategy 12, T9, S6-M6-T1)."""

    import os
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    PACKAGE = Path(__file__).resolve().parents[1] / "src" / "clause_tracer"
    MODULES = (
        "core",
        "ingest",
        "links",
        "privacy",
        "checking",
        "writing",
        "outputs",
        "adapters",
        "cli",
    )
    SHARED_ADAPTER_FOLDERS = frozenset({"tests", "samples", "__pycache__"})
    FORBIDDEN_PREFIXES = ("presidio", "spacy")
    CLI_MODULES = ("clause_tracer.cli.__main__", "clause_tracer.cli._wiring")


    def forbidden_loaded(names: set[str]) -> list[str]:
        """Return the names that belong to Presidio or spaCy, sorted."""
        return sorted(name for name in names if name.startswith(FORBIDDEN_PREFIXES))


    def _top_names_after_import(modules: tuple[str, ...], extra_path: Path | None = None) -> set[str]:
        """Import `modules` in a new Python and return the top-level names it loaded."""
        env = dict(os.environ)
        if extra_path is not None:
            env["PYTHONPATH"] = os.pathsep.join(
                part for part in (str(extra_path), env.get("PYTHONPATH", "")) if part
            )
        code = f"import sys, {', '.join(modules)}; print('\\n'.join(sorted(sys.modules)))"
        result = subprocess.run(
            (sys.executable, "-c", code), check=True, capture_output=True, text=True, env=env
        )
        return {name.split(".", 1)[0] for name in result.stdout.split()}


    def missing_module_files(package: Path) -> list[str]:
        """Return each file or folder that a module or an adapter folder lacks (S1, Q-D5)."""
        missing: list[str] = []
        for module in MODULES:
            folder = package / module
            missing.extend(
                f"{module}/{name}"
                for name in ("README.md", "__main__.py")
                if not (folder / name).is_file()
            )
            missing.extend(
                f"{module}/{name}/" for name in ("tests", "samples") if not (folder / name).is_dir()
            )
        for folder in sorted((package / "adapters").iterdir()):
            if not folder.is_dir() or folder.name in SHARED_ADAPTER_FOLDERS:
                continue
            missing.extend(
                f"adapters/{folder.name}/{name}"
                for name in ("README.md", "__main__.py")
                if not (folder / name).is_file()
            )
        return missing


    def test_importing_cli_loads_no_presidio_or_spacy() -> None:
        loaded = _top_names_after_import(CLI_MODULES)

        assert "clause_tracer" in loaded
        assert forbidden_loaded(loaded) == []


    def test_a_loaded_spacy_is_found(tmp_path: Path) -> None:
        (tmp_path / "spacy").mkdir()
        (tmp_path / "spacy" / "__init__.py").write_text("", encoding="utf-8")
        (tmp_path / "uses_spacy.py").write_text("import spacy\n", encoding="utf-8")

        loaded = _top_names_after_import(("uses_spacy",), extra_path=tmp_path)

        assert forbidden_loaded(loaded) == ["spacy"]


    def test_presidio_names_are_found() -> None:
        names = {"json", "clause_tracer", "presidio_analyzer", "presidio_anonymizer"}

        assert forbidden_loaded(names) == ["presidio_analyzer", "presidio_anonymizer"]


    def test_the_module_list_is_complete() -> None:
        packages = sorted(path.name for path in PACKAGE.iterdir() if (path / "__init__.py").is_file())

        assert packages == sorted(MODULES)


    def test_every_module_has_its_files() -> None:
        assert missing_module_files(PACKAGE) == []


    def test_a_missing_file_is_found(tmp_path: Path) -> None:
        package = tmp_path / "clause_tracer"
        shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.rmtree(package / "links" / "samples")
        (package / "adapters" / "presidio" / "__main__.py").unlink()
        (package / "adapters" / "openrouter" / "README.md").unlink()

        assert missing_module_files(package) == [
            "links/samples/",
            "adapters/openrouter/README.md",
            "adapters/presidio/__main__.py",
        ]
    ```
  - **Files:** `tests/test_architecture.py` (new), `src/clause_tracer/adapters/presidio/__main__.py` (new), `src/clause_tracer/adapters/openrouter/__main__.py` (new), `src/clause_tracer/adapters/presidio/README.md`, `src/clause_tracer/adapters/openrouter/README.md`, `src/clause_tracer/adapters/__main__.py`, `src/clause_tracer/adapters/tests/test_smoke.py`, `tests/README.md`.
  - **Tests first:** create `tests/test_architecture.py` and run it: `test_every_module_has_its_files` fails with `adapters/openrouter/__main__.py` and `adapters/presidio/__main__.py`, and `test_a_missing_file_is_found` fails because `adapters/presidio/__main__.py` does not exist yet. In `src/clause_tracer/adapters/tests/test_smoke.py`, add `test_presidio_main_returns_zero` and `test_openrouter_main_returns_zero` (each imports `main` from its folder's `__main__` and asserts `main() == 0`), and see them fail. Then add the files.
  - **Done when:** every test in `tests/test_architecture.py` and `test_smoke.py` passes on Linux and Windows CI, and `scripts/check.sh` exits 0.
  - **Rules:** T9, S1; testing strategy 12 ("Architecture tests"); Q-D5; O-65, O-66.
  - **Depends on:** S6-M5-T14.

- [x] **S6-M6-T2: The static test of the two hosts (O-56, open question 14)**
  - **Build:** Create `tests/test_host_strings.py` exactly as below. It reads every string literal of every `.py` file in `src/clause_tracer` outside a `tests` folder, and fails on a web address or a host name whose host is not `openrouter.ai` or `github.com`. The four Word XML namespace names are allowed by their exact text: they are names in the file format, never addresses the app opens (owner, 4 Dec 2026, open question 14). If the test flags a module name inside a docstring or a message, such as `core.ai`, write it as its full dotted path (`clause_tracer.core.ai`); this is the only app change T2 allows. If it flags anything else, stop and ask the owner. In `tests/README.md`, add this row after the row of `test_architecture.py`:
    ```markdown
    | `test_host_strings.py` | The package's code names only the two allowed hosts (testing strategy 8) |
    ```
    In `docs/testing-strategy.md` section 8, in the "No telemetry" row, after "OpenRouter and the GitHub release page." add: "The test is `tests/test_host_strings.py`. It reads the strings of the package's Python code outside `tests/` folders; the four Word XML namespace names are allowed by their exact text, because they are names in the file format, never addresses the app opens (stage 6, open question 14). It does not read comments or data files, and a host written without `https://` is caught only in lower case and with a common ending; the network check at release covers the rest."
    ```python
    """Only two hosts may be named in the package (testing strategy 8, S6-M6-T2).

    The test reads the strings of every `.py` file outside a `tests` folder. It does not read
    comments or data files. Known limit: a host written without `https://` is caught only in
    lower case and with an ending listed in `HOST`; the network check at release covers the rest.
    """

    import io
    import re
    import shutil
    import tokenize
    from pathlib import Path
    from urllib.parse import urlsplit

    PACKAGE = Path(__file__).resolve().parents[1] / "src" / "clause_tracer"
    ALLOWED_HOSTS = frozenset({"openrouter.ai", "github.com"})
    XML_NAMESPACES = frozenset(
        {
            "http://schemas.openxmlformats.org/markup-compatibility/2006",
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
            "http://schemas.openxmlformats.org/package/2006/relationships",
            "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        }
    )
    URL = re.compile(r"[a-z][a-z0-9+.-]*://[^\s\"'<>`()]+", re.IGNORECASE)
    HOST = re.compile(
        r"(?<![\w.-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+"
        r"(?:ai|app|cloud|co|com|dev|io|net|org|uk)(?![\w-])"
    )
    STRING_TOKENS = frozenset({tokenize.STRING, tokenize.FSTRING_MIDDLE})


    def _hosts_in(text: str) -> list[str]:
        """Return the hosts that `text` names, other than the allowed namespace names."""
        hosts: list[str] = []
        for url in URL.findall(text):
            if url not in XML_NAMESPACES:
                hosts.append((urlsplit(url).hostname or url).lower())
        rest = URL.sub(" ", text)
        hosts.extend(host.lower() for host in HOST.findall(rest))
        return hosts


    def host_problems(package: Path) -> list[str]:
        """Return `path:line: host` for each host outside ALLOWED_HOSTS in the package's code."""
        problems: list[str] = []
        for path in sorted(package.rglob("*.py")):
            relative = path.relative_to(package)
            if "tests" in relative.parts:
                continue
            source = io.StringIO(path.read_text(encoding="utf-8"))
            for token in tokenize.generate_tokens(source.readline):
                if token.type not in STRING_TOKENS:
                    continue
                for host in _hosts_in(token.string):
                    if host not in ALLOWED_HOSTS:
                        problems.append(f"{relative.as_posix()}:{token.start[0]}: {host}")
        return problems


    def test_the_package_names_only_the_allowed_hosts() -> None:
        assert host_problems(PACKAGE) == []


    def test_planted_hosts_are_found(tmp_path: Path) -> None:
        package = tmp_path / "clause_tracer"
        shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
        planted = "\n".join(
            (
                'A = "https://telemetry.example.com/v1"',
                'B = f"api.example.io/{A}"',
                'C = "https://openrouter.ai/api/v1"',
                'D = "https://github.com/owner/clause-tracer/releases"',
                'E = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"',
                'F = "http://schemas.openxmlformats.org/drawingml/2006/main"',
                "# https://comment.example.com is not a string",
                "",
            )
        )
        (package / "cli" / "_planted.py").write_text(planted, encoding="utf-8")
        (package / "cli" / "tests" / "planted.py").write_text(
            'A = "https://telemetry.example.com"\n', encoding="utf-8"
        )

        assert host_problems(package) == [
            "cli/_planted.py:1: telemetry.example.com",
            "cli/_planted.py:2: api.example.io",
            "cli/_planted.py:6: schemas.openxmlformats.org",
        ]
    ```
  - **Files:** `tests/test_host_strings.py` (new), `tests/README.md`, `docs/testing-strategy.md`, and any app file whose docstring T2 rewords.
  - **Tests first:** the file is the test, with its own positive control: `test_planted_hosts_are_found` plants three hosts in a copy of the package and expects each one to be found, and a host in a `tests` folder and in a comment to be skipped.
  - **Done when:** both tests pass on Linux and Windows CI, and `scripts/check.sh` exits 0.
  - **Rules:** testing strategy 8 ("No telemetry"); Spec 8.1; ADR 0015 (point 8); O-56; open question 14.
  - **Depends on:** S6-M6-T1.

- [x] **S6-M6-T3: The coverage floors of `adapters` and `cli` (O-63)**
  - **Build:** In `scripts/check.sh`, after the line of `privacy`, add these two lines:
    ```bash
    run coverage report --include='src/clause_tracer/adapters/*' --fail-under=70
    run coverage report --include='src/clause_tracer/cli/*' --fail-under=60
    ```
    In `docs/testing-strategy.md` section 11, after the sentence "Each later package gets its floor in the stage that builds it.", add: "Stage 6 set `adapters` at 70% and `cli` at 60%. Each floor counts the package's own test files too, as every floor has since stage 1, and it is checked on both CI runners, so a file that runs on one system only counts as missed on the other." In `scripts/README.md`, in the row of `check.sh`, replace "and an 85% floor for `ingest`, `links` and `privacy`." with "an 85% floor for `ingest`, `links` and `privacy`, 70% for `adapters` and 60% for `cli`."
  - **Files:** `scripts/check.sh`, `docs/testing-strategy.md`, `scripts/README.md`.
  - **Tests first:** None. Run `.venv/bin/uv run coverage run -m pytest -q src/clause_tracer/adapters src/clause_tracer/cli tests`. Then run `.venv/bin/uv run coverage report --include='src/clause_tracer/adapters/*' --fail-under=100` and see it fail. Then run `.venv/bin/uv run coverage report --include='src/clause_tracer/adapters/*' --fail-under=70` and `.venv/bin/uv run coverage report --include='src/clause_tracer/cli/*' --fail-under=60` and see both pass.
  - **Done when:** the two passing report commands of **Tests first** pass on the owner's computer. When the pull request is open, the lead reads both CI jobs and records the two numbers of the Linux run and of the Windows run in section 8 of this plan. If a floor fails, stop and bring the report to the lead (see "Build order").
  - **Rules:** testing strategy 11; T6; O-63.
  - **Depends on:** S6-M6-T2.

- [x] **S6-M6-T4: The docs and the notes for the next stage (O-84, O-114)**
  - **Build:** Docs only. Use the date of this task where `[date]` is written.
    1. **Section 9 of this plan, "Notes for the next stage".** Replace the line "Filled in when the stage is done." with the text below. Keep every bullet that section 9 already holds: put them after this text, under a line that holds only `**Found while building.**`.
       ```markdown
       Stage 6 built the encrypted store (`sqlcipher3`, with a key for each review), the system password store with a passphrase where there is none, the runner, the `.ctplaybook` reader and export, auto-delete, and the commands `review`, `privacy`, `send`, `resume` and `list`. A review runs the code steps only (read, split, links, personal data). No AI call and no label is built.

       - **Stage 7 (Presidio).** `cli/_wiring.build_cli_env` passes `NoDetector()`; stage 7 passes the Presidio detector and imports it inside `build_cli_env` only, never at the top of a module, so `test_importing_cli_loads_no_presidio_or_spacy` stays green. The `find` step stores the detector's findings as a `DETECTOR_FINDINGS` raw record and raises its version. The runner maps a detector error to its exit code (O-94).
       - **Stage 8.** Re-run (Spec 6.3, Q-B2). The replay fake runs end to end on the sample through the runner. A finished step is found by its name (N5).
       - **Stage 9, first milestone, before anything is sent.** The four privacy fixes and the doubt marks (N10, N20; the `PrivacyItem.doubt` slot is empty until then); typed party details on the command line (open question 9; `PARTY_DETAILS` is unused until then). Also stage 9: the cost estimate before sending, the spend ledger and the cap; `default_model` is empty until stage 9 picks the recommended model (open question 8); the API key's home is the store that `secret_store_for` returns (open question 3), and no stage 6 code reads an API key.
       - **Stage 11.** The message's ticks and tone and the message itself as user state; `review --output` (Q-D1).
       - **Stage 12.** `serve --stdio` over the same runner and events; the frozen app answers `--read-child` and uses `keyring` (Q-B7); the "Copy error details" button, the auto-delete warning, its confirm window and the count of affected reviews (Q-B1, Q-B3); Done and Undo (Q-B2); fixing a clause split by hand (Q-B4); customers; how many reviews run at once and what a closed tab does (Q-A1); a rename must keep the source file name apart, because the `read` step reads `ReviewRow.name`; whether old starter versions are shown; the " (imported)" naming rule (open question 11); the screens for playbook export and "Delete all reviews", which have no command in stage 6; the SQLCipher credit on the About screen (O-103).
       - **Known limits.** See "Known limits" in the READMEs of [`adapters/storage`](../../src/clause_tracer/adapters/storage/README.md#known-limits), [`adapters/keyring`](../../src/clause_tracer/adapters/keyring/README.md#known-limits) and [`cli`](../../src/clause_tracer/cli/README.md#known-limits). The coverage floors count each package's own test files.
       - **Deviations.** No row of section 10 changes behaviour. For a later stage: `cli/env.py` takes a `CancelSwitch` protocol, which `CancelFlag` satisfies; and on the owner's computer only the quick checks ran, with the full check on GitHub.
       ```
    2. **Section 10.** Keep its rows. Add only the rows that your own tasks need.
    3. **Status lines.**
       - `AGENTS.md`, "Where the project stands": after the sentence that ends "with a time and a memory limit.", add "Build stage 6 is done: `adapters` holds the encrypted store (`sqlcipher3`, with a key for each review) and the system password store (`keyring`, with a passphrase where there is none), and `cli` holds the runner and the commands `review`, `privacy`, `send`, `resume` and `list`, which read a contract, show and confirm the privacy list, save each step encrypted, and resume after an interruption." Replace "`checking`, `writing`, `outputs` and `adapters` are still empty skeletons: each exists, runs alone and passes its smoke test. `cli` has only `--version` and the child process. No app feature is built yet. Stage 6, the encrypted store, secrets, the runner and the first commands, is next." with "`checking`, `writing` and `outputs` are still empty skeletons: each exists, runs alone and passes its smoke test. The `presidio` and `openrouter` adapters are not built yet. No AI call and no label is built yet. Stage 7, the Presidio adapter, is next."
       - `README.md`, the status line: replace "Build stages 1 to 5 of 12 are done:" with "Build stages 1 to 6 of 12 are done:", and replace ", and the privacy check that swaps names, addresses and numbers for placeholders and puts them back." with ", the privacy check that swaps names, addresses and numbers for placeholders and puts them back, and the first commands, which save each review encrypted on the user's computer." Keep "No app feature is usable yet."
       - `src/clause_tracer/README.md`: the `adapters` row becomes "The edge: `storage` (the encrypted store) and `keyring` (the system password store) are built; `presidio` and `openrouter` come in stages 7 and 9."; the `cli` row becomes "Command-line entry point: the commands, the runner, settings, words and exit codes, and the `.ctplaybook` reader. Wires everything together. Also reads a file in a child process with limits."
       - `src/clause_tracer/adapters/README.md`: replace the two sections "Input shape (planned)" and "Output shape (planned)" with one section "## Shapes" holding: "Each adapter folder's README gives its shapes: storage, keyring. `presidio` and `openrouter` are not built yet.", with "storage" written as `[storage](storage/README.md)` and "keyring" as `[keyring](keyring/README.md)`
       - `docs/system-design.md` section 15.6: after the "Builds" bullet list, add the bullet below.
         ```markdown
         - **Built ([date]).** The lines above, with two limits: auto-delete runs at the start of each command and after each sent run (a timer comes in stage 12), and "Delete all reviews" is a function with no command yet; it deletes the reviews and the log files, and the app writes no temporary files. The commands are `review`, `privacy`, `send`, `resume` and `list`. A review runs the code steps only (read, split, links, personal data); no AI step and no label exist yet. The passphrase is asked only where there is no system password store; its key wrapping is tested on Linux and Windows, and the real password stores are tested in their own CI step ([the stage 6 plan](plans/stage-06-store-secrets-runner.md), section 9).
         ```
         In section 15.6, under "Not yet decided", delete the bullet that starts "**Argon2id or scrypt**" (stage 6 uses Argon2id, Q-A5). In section 15.9, under "Builds", add the bullet "- **First milestone, before anything is sent** (owner, 3 Dec 2026, N10 and N20; 4 Dec 2026, open question 9): the four privacy fixes (untick, merge, split, replace text), computing the doubt marks, and typed party details on the command line."
       - `docs/testing-strategy.md` section 13: no row names stage 6 any more (S6-M1-T1 and S6-M3-T9 deleted them). Check this, and change nothing else there.
    4. **The one list** in `docs/plans/README.md`. Under "Decide or do before stage 12", add the row "| How many reviews run at once, and what closing a tab does (the engine part was decided in stage 6) | [system design 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging), [Spec 13](../spec.md#13-open-decisions-before-coding) |". Under "Work moved from stage 6 to a later stage", add the rows "| Typed party details on the command line | Stage 9, first milestone | [stage 6, section 9](stage-06-store-secrets-runner.md#9-notes-for-the-next-stage) |" (if S6-M5-T14 already added it, leave it) and "| The screens for playbook export and \"Delete all reviews\" (the functions exist; no command calls them) | Stage 12 | [stage 6, section 9](stage-06-store-secrets-runner.md#9-notes-for-the-next-stage) |". Then replace the whole table under "Decide before stage 6" with the one line "Every point was closed or moved when stage 6 closed ([date]). The heading stays, because the stage 6 plan links to it." Every row of that table was closed by a stage 6 task or moved by this step. Change "Last sweep: 1 Dec 2026, when stage 5 closed." to "Last sweep: [date], when stage 6 closed." Under "Known limits by module", add the three blocks of step 5 (b), after the block of `ingest`, all kinds.
    5. **Exact additions.**
       (a) At the end of `src/clause_tracer/cli/README.md`, add (words accepted by the owner, 5 Dec 2026):
       ```markdown
       ## Known limits

       - A process that is killed, or a delete that fails, between the two saves of `review` can leave a Draft with no source file. `privacy` then shows the fault words until auto-delete removes it.
       - If standard error is closed during `send` or `resume`, the run ends as Failed. `resume` retries it.
       - On Windows, an `OSError` with `EINVAL` that reaches `main` is treated as a closed output: exit 5, with no words and no log line.
       - A `logs` folder that exists but is read-only does not stop a command. Python prints "--- Logging error ---" and a traceback.
       - On Windows, a command started just after an engine crashed can get `engine_busy` for a short time.
       - The process that reads a file has a time limit and a memory limit, but it is not a security sandbox ([Not a sandbox](#not-a-sandbox)).
       ```
       (b) The three blocks for "Known limits by module" in `docs/plans/README.md`:
       ```markdown
       **`adapters/storage`** ([full list](../../src/clause_tracer/adapters/storage/README.md#known-limits))

       - A backup made before a migration keeps the old keys.
       - On a disk that keeps old blocks, such as an SSD, deleted data can stay; only the destroyed review key protects it.

       **`adapters/keyring`** ([full list](../../src/clause_tracer/adapters/keyring/README.md#known-limits))

       - The frozen app is not checked yet; the real Secret Service is tested with gnome-keyring only.
       - The passphrase path is used only where Linux has no password store.
       - A stop between delete and set in `put_secret` loses that secret.
       - Without a password store window, making a store may stop with `locked` every time (not tested).

       **`cli`** ([full list](../../src/clause_tracer/cli/README.md#known-limits))

       - A stop during `review` can leave a Draft with no source file.
       - Closed standard error during a run ends it as Failed.
       - On Windows, a stray `EINVAL` ends a command with no words.
       - A read-only `logs` folder prints a Python logging error.
       - On Windows, `engine_busy` can show for a short time after a crash.
       - The reading process is not a security sandbox (also under "Not proven yet").
       ```
       (c) In `src/clause_tracer/adapters/keyring/README.md`, at the end of the list under "Input shape", add:
       ```markdown
       - Further constants: `MASTER_KEY_BYTES` (32), `SALT_BYTES` (16), `WINDOWS_CREDENTIAL_LIMIT_BYTES` (2,560), `DEFAULT_SERVICE_PREFIX` (`"clause-tracer"`) and `STATE_PROBE_ID` (`"state-probe"`, the id that `state()` reads to ask whether the store answers).
       ```
       (d) In `tests/README.md`, before the row of `fixtures/`, add:
       ```markdown
       | `test_leaks.py` | No contract text reaches the logs or the error details (testing strategy 8) |
       | `test_stage6_end_to_end.py` | The stage 6 commands on the sample, from Draft to Ready to check, and auto-delete on schedule |
       | `test_real_keyring.py` | This computer's real password store; marked `real_keyring` and run in its own CI step |
       | `test_socket_block.py` | The default suite blocks every socket, Unix sockets too |
       ```
       The lead compared the public names of `core`, `adapters/storage` and `adapters/keyring` with their READMEs (5 Dec 2026): only the five constants of (c) were missing.
    6. **ADRs.** Nothing to do. The lead compared the stage 6 amendments of ADR 0005 and ADR 0006 with the code (5 Dec 2026) and found no disagreement.
    7. **Section 7 of this plan.** Tick these boxes and no others: "Each touched module's README records its shapes", "The lines that state the project's status are updated", "Every deviation is recorded in section 10", and the four boxes about the sample review (it runs, it is saved encrypted, it can be interrupted and resumed, it is deleted on schedule), which `tests/test_stage6_end_to_end.py` shows. The lead ticks the others in T5.
    8. Run the quick checks (see "Build order") and `scripts/copy_lint.py`.
  - **Files:** `docs/plans/stage-06-store-secrets-runner.md`, `AGENTS.md`, `README.md`, `src/clause_tracer/README.md`, `src/clause_tracer/adapters/README.md`, `docs/system-design.md`, `docs/plans/README.md`, `src/clause_tracer/cli/README.md`, `src/clause_tracer/adapters/keyring/README.md`, `tests/README.md`.
  - **Tests first:** None. The checks are the quick checks, `scripts/copy_lint.py` (0 FAIL) and a read of the docs against WRITING_DOCS.md section 9.
  - **Done when:** every link added resolves; the quick checks pass; the boxes of step 7 are ticked. The lead reads both CI jobs and the real-password-store step on the pull request.
  - **Rules:** S3; WRITING_DOCS.md 2 and 9; plans README "When the stage is done"; O-84, O-114; recorded as out of scope: O-86, O-97 to O-101, O-103, O-104, O-111.
  - **Depends on:** S6-M6-T3.

- [x] **S6-M6-T6: Two tests that the T5 promise check found missing (testing strategy 8)**
  - **Facts** (5 Dec 2026, the lead's runs in a scratch copy of the code of `808f7ff`):
    - Testing strategy 8 promises that the log (the `-wal` file) is truncated after a delete and on close. Only the close had a test. `delete_review` already truncates it, and auto-delete deletes through `delete_review`.
    - No test put marker words in a playbook's texts and then read the app's logs ("every private field").
    - Both new tests pass on the code as it is. Both were seen to fail: without the `checkpoint()` call in `delete_review`, the first fails with a log of 32,992 bytes; with each playbook name written to the log in `run_auto_delete`, the second fails on `plover1canary`.
    - `mypy` on `tests/test_leaks.py` reports two `arg-type` errors in `report_error` calls that are already there (S6-M4-T14). Do not run `mypy` on that file, and do not change those lines.
  - **Build:** Tests and one README row only. Change no app code.
    - In `src/clause_tracer/adapters/tests/test_storage_database.py`, add `ReviewId,` to the import from `clause_tracer.core`, between `KeySourceRecord,` and `SchemaTooNewError,`. Then add this function after `test_close_truncates_the_log`, with two empty lines before and after it:
    ```python
    def test_delete_truncates_the_log(tmp_path: Path) -> None:
        with create_database(tmp_path, SAMPLE_KEY, KEY_SOURCE) as database:
            store = SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})
            store.create_review(make_review_row("review-1", NOW))
            log = tmp_path / f"{DATABASE_FILE}-wal"
            assert log.stat().st_size > 0
            store.delete_review(ReviewId("review-1"))
            assert not log.exists() or log.stat().st_size == 0
    ```
    - Replace the whole of `tests/test_leaks.py` with the text below, exactly:
    ```python
    """Leaks in the logs and the error details (S6-M4-T14, testing strategy 8)."""

    import dataclasses
    import io
    import json
    from pathlib import Path
    from typing import cast

    import clause_tracer.ingest
    from clause_tracer.cli.__main__ import main
    from clause_tracer.cli.engine import open_engine
    from clause_tracer.cli.events import Event, stream_sink
    from clause_tracer.cli.exit_codes import ExitCode
    from clause_tracer.cli.logs import close_log, log_event, open_log, report_error
    from clause_tracer.cli.runner import run_sent_review
    from clause_tracer.cli.steps import StepCall, StepSpec
    from clause_tracer.cli.tests.env_for_tests import make_env
    from clause_tracer.cli.tests.steps_for_tests import (
        NOW,
        CountingClient,
        echo_step,
        make_deps,
        make_row,
    )
    from clause_tracer.core import (
        InMemoryReviewStore,
        NoCreditError,
        RawKind,
        RawRecord,
        RecordId,
        ReviewCancelled,
        ReviewId,
        ReviewStatus,
        Wording,
    )

    REVIEW_NAME_CANARY = "Osprey4Canary"
    CONTRACT_CANARY = "Kestrel7Canary"
    ERROR_CANARY = "Heron9Canary"
    CANCELLED_REVIEW = ReviewId("review-1")
    SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
    PLAYBOOK_CANARIES = (
        "Plover1Canary",
        "Plover2Canary",
        "Plover3Canary",
        "Plover4Canary",
        "Plover5Canary",
        "Plover6Canary",
        "Plover7Canary",
        "Plover8Canary",
    )


    def _sent_review(store: InMemoryReviewStore, review_id: ReviewId) -> None:
        store.create_review(make_row(str(review_id), name=REVIEW_NAME_CANARY))
        store.save_raw(
            RawRecord(
                record_id=RecordId(f"raw-{review_id}"),
                schema_version=1,
                review_id=review_id,
                kind=RawKind.PASTED_TEXT,
                payload=CONTRACT_CANARY.encode(),
                saved_at=NOW,
            )
        )
        store.set_status(review_id, ReviewStatus.RUNNING, NOW)


    def _failing_step() -> StepSpec:
        def run(call: StepCall) -> object:
            raise RuntimeError(f"{ERROR_CANARY} {CONTRACT_CANARY}")

        return StepSpec(
            name="fail",
            version=1,
            output_shape=Wording,
            output_many=False,
            prompt_hash=None,
            raw_inputs=(),
            step_inputs=(),
            run=run,
        )


    def _joined_log(tmp_path: Path, events: io.StringIO, errors: io.StringIO) -> str:
        log_text = "\n".join(
            path.read_text(encoding="utf-8") for path in sorted((tmp_path / "logs").iterdir())
        )
        return log_text + events.getvalue() + errors.getvalue()


    def _squeezed(text: str) -> str:
        return "".join(text.split())


    def test_no_contract_or_error_text_reaches_the_logs(tmp_path: Path) -> None:
        store = InMemoryReviewStore()
        counter = iter(range(1, 1_000_000))

        def next_record_id() -> RecordId:
            return RecordId(f"rec-{next(counter)}")

        event_stream = io.StringIO()
        to_stream = stream_sink(event_stream)
        logger = open_log(tmp_path, "info")

        def sink(event: Event) -> None:
            to_stream(event)
            log_event(logger, event)

        try:
            _sent_review(store, ReviewId("review-2"))
            deps = dataclasses.replace(make_deps(store, events=sink), new_record_id=next_record_id)
            failed = run_sent_review(ReviewId("review-2"), [_failing_step()], deps, lambda: False)

            _sent_review(store, ReviewId("review-3"))
            client = CountingClient()
            client.fail_at = {1: NoCreditError({"step": "echo"})}
            interrupted = run_sent_review(
                ReviewId("review-3"),
                [echo_step(parts=1)],
                dataclasses.replace(deps, ai_client=client),
                lambda: False,
            )

            _sent_review(store, CANCELLED_REVIEW)
            cancelled = {"value": False}
            cancelling_client = CountingClient()
            cancelling_client.on_call = lambda number: cancelled.__setitem__("value", number == 1)
            stopped = run_sent_review(
                CANCELLED_REVIEW,
                [echo_step(parts=2)],
                dataclasses.replace(deps, ai_client=cancelling_client),
                lambda: cancelled["value"],
            )

            errors = io.StringIO()
            report_error(failed.error, stream=errors, logger=logger, version="0.0.0", values={})
            report_error(
                stopped.error,
                stream=errors,
                logger=logger,
                version="0.0.0",
                values={"id": str(CANCELLED_REVIEW), "n": 2},
            )
        finally:
            close_log(logger)

        assert isinstance(failed.error, RuntimeError)
        assert isinstance(interrupted.error, NoCreditError)
        assert isinstance(stopped.error, ReviewCancelled)

        joined = _joined_log(tmp_path, event_stream, errors)
        for canary in (REVIEW_NAME_CANARY, CONTRACT_CANARY, ERROR_CANARY):
            assert canary.casefold() not in joined.casefold()
            assert canary.casefold() not in _squeezed(joined).casefold()

        raw = store.load_raw(CANCELLED_REVIEW, RawKind.PASTED_TEXT)
        assert raw[0].payload == CONTRACT_CANARY.encode()
        assert "review-1" in joined
        assert "code=internal" in joined


    def _canary_playbook(*, why_note: str | None) -> dict[str, object]:
        name, side, topic, question, preferred, acceptable, walk_away, _ = PLAYBOOK_CANARIES
        words: dict[str, object] = {
            "type": "words",
            "id": "2",
            "topic": topic,
            "preferred": preferred,
            "acceptable": acceptable,
            "walk_away": walk_away,
            "missing_level": "unsure",
        }
        if why_note is not None:
            words["why_note"] = why_note
        yes_no: dict[str, object] = {
            "type": "yes_no",
            "id": "1",
            "topic": topic,
            "question": question,
            "yes_level": "preferred",
            "no_level": "walk_away",
            "missing_level": "walk_away",
        }
        return {
            "format": "clause-tracer-playbook",
            "version": 1,
            "name": name,
            "side": side,
            "positions": [yes_no, words],
        }


    def test_no_playbook_text_reaches_the_logs(tmp_path: Path) -> None:
        good = tmp_path / "good.ctplaybook"
        good.write_text(json.dumps(_canary_playbook(why_note=None)), encoding="utf-8")
        refused = tmp_path / "refused.ctplaybook"
        refused.write_text(
            json.dumps(_canary_playbook(why_note=PLAYBOOK_CANARIES[-1])), encoding="utf-8"
        )
        env = make_env(tmp_path)

        review_args = ["review", "--input", str(SAMPLE_CONTRACT), "--playbook"]
        assert main([*review_args, str(refused)], env=env) == ExitCode.INPUT_FILE
        assert main([*review_args, str(good)], env=env) == 0
        with open_engine(env) as engine:
            review_id = str(engine.store.list_reviews()[0])
            stored = [playbook.name for playbook in engine.store.list_playbooks()]
        assert main(["privacy", "--review", review_id, "--confirm"], env=env) == 0
        assert main(["send", "--review", review_id], env=env) == 0

        assert "playbook_format:why_notes" in cast(io.StringIO, env.stderr).getvalue()
        assert PLAYBOOK_CANARIES[0] in stored
        assert PLAYBOOK_CANARIES[0] in cast(io.StringIO, env.stdout).getvalue()
        errors = cast(io.StringIO, env.stderr).getvalue()
        log_text = "\n".join(
            path.read_text(encoding="utf-8") for path in sorted((tmp_path / "data" / "logs").iterdir())
        )
        assert review_id in log_text
        joined = log_text + errors
        for canary in PLAYBOOK_CANARIES:
            assert canary.casefold() not in joined.casefold()
            assert canary.casefold() not in _squeezed(joined).casefold()
    ```
    - In `tests/README.md`, change the row of `test_leaks.py` to:
      ```markdown
      | `test_leaks.py` | No contract or playbook text reaches the logs or the error details (testing strategy 8) |
      ```
  - **Files:** `src/clause_tracer/adapters/tests/test_storage_database.py`, `tests/test_leaks.py`, `tests/README.md`.
  - **Tests first:** None. The task is two tests of code that exists, and the lead saw each of them fail (see **Facts**). Do not break app code to see it again.
  - **Done when:** both files pass on the owner's computer and the quick checks pass (see "Build order"); the lead reads both CI jobs on the pull request. If a new test fails, stop and bring the failure to the lead.
  - **Rules:** Constitution T13; testing strategy 8 ("Storage settings", "Leaks in requests and logs").
  - **Depends on:** S6-M6-T4.

- [x] **S6-M6-T5: The owner accepts the stage (Owner)**
  - **Build:** First the lead reads the full check on GitHub, checks that every promise stage 6 touches has its test (Constitution T13), and ticks those boxes of section 7. Then the lead tells the owner in plain words what stage 6 built, what differs from the plan (section 10) and what stage 7 should know (section 9), and asks the owner to accept the stage. When the owner says yes, the lead records the answer and the date in section 8 and sets this plan's status to Done (the plans README table holds no status). The agent never ticks this task before the owner says so.
  - **Files:** `docs/plans/stage-06-store-secrets-runner.md`.
  - **Tests first:** None.
  - **Done when:** the owner has accepted the stage in chat, or has named what must change.
  - **Rules:** plans README "What the owner does" and "When the stage is done".
  - **Depends on:** S6-M6-T6.

## 6. Open questions

The five "Not yet decided" points of system design 15.6 were asked and answered before this plan, in [the owner's answers for stage 6](../../reports/Stage%206%20owner%20question%20answers.md) (Q-A1, Q-A2, Q-A3, Q-A5 and Q-A6). Section 3 lists each answer and where it is recorded. The table below holds the questions that came up while the tasks were written.

| # | Question | Needed by task | Recommendation (if any) | Owner's answer |
| --- | --- | --- | --- | --- |
| 1 | Which exit code does the command line give for `ReviewNotFoundError` (an id that is not in the store), for `StarterPlaybookError` (a change to a starter) and for `WrongPassphraseError` (S6-M2-T2)? All three stay under `LocalError` (S6-M1-T5), as `DuplicateRecordError` does (N22); only the exit code is asked. System design 6.2 maps `LocalError` to exit 5 ("local storage or secrets"). | Milestone 4, the exit-code table (S6-M4-T3, T6) | Exit 2 for an unknown id, a usage mistake, with the Q-C6 words "No review has the id [id]…". Exit 1 for a starter change, a fault in the app, because no stage 6 command changes a starter. Exit 5 for a wrong passphrase, with the other secrets errors. | Accepted, 3 Dec 2026: exit 2 for an unknown id, exit 1 for a starter change, exit 5 for a wrong passphrase. |
| 2 | Where is the key-source record (`KeySourceRecord`, S6-M2-T2) saved? It cannot be inside the encrypted file: in passphrase mode its salt and wrapped key are needed to open that file, and in key-store mode the app must know the source before it opens the file, or "the password store is down" looks like "this store uses a passphrase" (Q-A4 (4)). | Milestone 3, before its first task | A small file beside the encrypted file, holding only the bytes of `key_source_to_bytes`, written once when the store is made. It holds no secret in plain form: a salt, the Argon2id settings and a wrapped key. N13 (b) ("never a second file") was about the API key, which stays inside the encrypted file. | Accepted, 3 Dec 2026: a small file beside the encrypted file, written once when the store is made, holding only the bytes of `key_source_to_bytes`. |
| 3 | When the system password store works, where does the API key live? Spec 8.3 and system design 5.3 say the password store holds "the encryption key and the API key". ADR 0006 says the store "stores only a random 32-byte master key". Milestone 2's adapter takes any provider id, so it works either way. | Milestone 5, S6-M5-T5 (`secret_store_for`) and S6-M5-T14 (ADR 0006) | Follow Spec 8.3, the source of truth: the password store holds the master key and the API key, each under its own id. Change the ADR 0006 sentence to "It stores only the random 32-byte master key and the API key; never contract data". The other choice, the API key always inside the encrypted file, gives one path for both cases but ends the Spec 8.3 promise. |  Accepted, 4 Dec 2026: follow Spec 8.3; the password store holds the master key and the API key, each under its own id; with a passphrase, the API key is inside the encrypted file; the ADR 0006 sentence changes in S6-M5-T14. |
| 4 | What does the review key seal? System design 5.2 names contract bytes, the placeholder map and AI replies. But derived records hold contract text too (clauses, values), a position note is the user's words about the contract, and a review's name may be a file name with a party's name. If these stay as plain columns inside the encrypted file, destroying the review key does not make them unreadable, and the "honest claim" of system design 5.2 is weaker. Spec 8.3 says "Deleting a review destroys its encryption key, so the review can't be read again". | Milestone 3, S6-M3-T4 and T6 | Seal everything of one review with its key: its row, its AI, raw and derived records and its position checks. Only ids, kinds, step names, cache keys, request hashes and schema versions stay as plain columns. Playbooks, the auto-delete policy and the store-backed API key are not per review; the SQLCipher key protects them. System design 5.2 then says "everything of one review". The tasks are written this way. | Accepted, 3 Dec 2026: the review key seals everything of one review. |
| 5 | Is the master key used as it is for two jobs (to open the SQLCipher file and to wrap the review keys), or are two keys made from it? | Milestone 3, S6-M3-T4 and T5 | Make two keys with HKDF-SHA256, one for each job, so neither job can weaken the other. It costs one function and changes the diagram in system design 5.2. The tasks are written this way. | Accepted, 3 Dec 2026: two keys from the master key with HKDF-SHA256. |
| 6 | Two rules of the cache key. (a) A code-only step (read, split, links, personal data) does not use the privacy mode. Is its key's `privacy_mode` `null`, as its `prompt_hash` and `model` are? (b) After a model change, an AI step that stopped half-way sends its earlier calls again, because a call is found by the hash of its exact request and the model is part of the request. System design 7 says "an interrupted step continues at the next unsent call", which then holds only when the model did not change. | Milestone 4, S6-M4-T10 to T12 | (a) Yes: `null`. The output of the code steps does not depend on the mode, and keeping it would run them again and store a second copy after a mode change. (b) Accept it and write it down: those calls are sent again with the new model, which Spec 6.2 asks for ("a changed model applies from the next AI call"); finished steps are still never paid again (N5). The other choice, reusing the old calls inside an unfinished step, mixes two models in one step. A test pins the behaviour. The tasks are written this way. | Accepted, 3 Dec 2026: (a) a code-only step's key has `privacy_mode` `null`; (b) after a model change, a half-finished AI step sends its earlier calls again with the new model, and this is written down and tested. |
| 7 | Words for the command-line codes that have no owner words yet. The drafts are in the ux-copy 4.19 box of S6-M4-T7: `config` (unreadable file), `wrong_passphrase`, `review_cancelled` for a Draft, the general `unreadable_file` line, `scanned_pdf`, `old_word_file`, `encrypted_pdf`, `empty_input`, `not_text`, `not_utf8`, the four size limits `size`, `words`, `pages` and `part` (`chars` and `hidden_items` are Q-C5's), `scanned_page`, `undecodable_page`, `pdf_copy_off` and `not_english`. Most take the ux-copy 4.3 sentence and swap "paste the text" for "save the text as a .txt file and load that", because the command line has no paste box. Also: the copy lint refuses "unlock" as a filler word, and two accepted Q-C6 sentences use it for the password store, so one allow-list line is added. | Milestone 4, S6-M4-T7 | Accept the drafts as written in the box, and the allow-list line. They pass the copy lint (0 FAIL, no new WARN, 3 Dec 2026). The tasks are written this way. | Accepted, 3 Dec 2026: the drafts in the ux-copy 4.19 box, and the allow-list line for "unlock". |
| 8 | Where the settings file and the data folder live, and the file's format. No doc says. | Milestone 4, S6-M4-T5 | A JSON file, `settings.json`, read with the strict JSON gate. Folder: on Linux `$XDG_CONFIG_HOME/clause-tracer`, else `~/.config/clause-tracer`; on Windows `%APPDATA%\Clause Tracer`. Data folder by default: on Linux `$XDG_DATA_HOME/clause-tracer`, else `~/.local/share/clause-tracer`; on Windows `%LOCALAPPDATA%\Clause Tracer` (not roaming, as N3 keeps the key on this computer). A missing file gives the Spec 14.3 defaults (private mode on, notes off, auto-delete 30 days); `default_model` is empty until stage 9 picks the recommended model. JSON, not TOML, because the stage 12 Settings screen must write the file, and the standard library writes JSON only. No new package. | Accepted, 3 Dec 2026: `settings.json` in the config folder of each system, the data folder as recommended, Spec 14.3 defaults when the file is missing. |
| 9 | Party details on the command line. Spec 6.1 step 3 uses "typed party details" to find names, and `find_personal_data` takes them. No stage 6 command takes them, so the `find` step gets none, and the raw kind `PARTY_DETAILS` stays unused. | Milestone 5, S6-M5-T6 | Leave them out of stage 6, and add them in the first milestone of stage 9, with the four privacy fixes (N10), before anything is sent. In stage 6 nothing leaves the computer, and the code finders still find names, companies, addresses, emails and ids. The other choice, `--party-name` and `--party-address` flags now, adds a flag design with no screen to check it against. |  Accepted, 4 Dec 2026: no party details in stage 6; they come in the first milestone of stage 9, with the privacy fixes. |
| 10 | Exit codes for the refusals that are not `core` errors: `not_a_draft`, `not_confirmed`, `pick_playbook` and `not_interrupted` (the review is not in the right state); `passphrase_mismatch`, `passphrase_empty` and `no_terminal`; and Ctrl+C outside a run (`stopped_by_user`). The fixed codes are in system design 6.2. | Milestone 5, S6-M5-T4 | Exit 2 (usage) for the four state refusals, as for an unknown id (open question 1). Exit 5 for the three passphrase refusals, with the other secrets errors. Exit 6 for Ctrl+C outside a run, though nothing is left to resume: nothing was saved, or the store keeps what was saved. They stay in `cli`, not in `core`, so the exit-code table of S6-M4-T3 does not change. |  Accepted, 4 Dec 2026: exit 2 for the four state refusals, exit 5 for the three passphrase refusals, exit 6 for Ctrl+C outside a run. |
| 11 | Importing a playbook on the command line. Spec 8.4 asks for "a preview of every import"; ux-copy 4.11 adds " (imported)" to a name only for a duplicate, while the Spec state list always adds it (the research report lists this as an owner pick). `review --playbook <file>` would also save a new copy each time. | Milestone 5, S6-M5-T8 | (a) The preview is one line printed before the contract is read: "Playbook “[name]” · Side: [side] · Positions: [n]". The user named the file on the command line, so there is no confirm step. (b) The name is kept as in the file; the " (imported)" rule is settled with the import screen in stage 12. (c) A saved playbook that is not a starter and equals the file apart from its id is used again, so the same file never makes two copies. |  Accepted, 4 Dec 2026: a one-line preview; the name kept as in the file; an equal saved playbook is used again. |
| 12 | What happens when the contract file cannot be read. | Milestone 5, S6-M5-T8 | `review` reads the file in the child process, and the playbook file, before it opens the store or makes a review. A file that cannot be read leaves nothing behind, and no passphrase is asked first. The other choice, make the Draft and delete it after a failed read, can leave a Draft behind if the app stops in between. |  Accepted, 4 Dec 2026: read the contract and the playbook file before the store opens or a review is made. |
| 13 | The new command-line words: the playbook-file reasons, `cannot_open`, the refusals, Ctrl+C outside a run, the output lines of the five commands, the status words, the placeholder labels, the passphrase prompts, and one more sentence for a stopped draft ("Run `clause-tracer privacy --review [id]` to carry on."). The drafts are in the box of S6-M5-T4. Output lines and prompts carry no code. | Milestone 5, S6-M5-T4 | Accept the drafts as written. They pass the copy lint (0 FAIL, no new WARN, 3 Dec 2026). Four old warnings go quiet because the placeholder labels ("Address [number]" and others) match the prototype's privacy rows as wildcards; a label cannot hold more fixed words, so this is accepted knowingly. The two list rows are written as sentences ("Review [id]: [name], [status], last changed [date]"), because a row made only of slots matched any prototype text and hid 45 real lint warnings. |  Accepted, 4 Dec 2026: the drafts in the box of S6-M5-T4, and the four quieted lint warnings. |
| 14 | The static host test. Testing strategy 8 allows "only two host strings in the package: OpenRouter and the GitHub release page". The Word reader holds four XML namespace names that start `http://schemas.openxmlformats.org/`. They are names in the Word file format; the app never opens them. The test also needs a scope: which files and which text it reads. | Milestone 6, S6-M6-T2 | (a) Allow the four namespace names by their exact text, so a fifth one, or any other address on that host, fails the test. (b) Read only the strings of the package's `.py` files outside `tests/` folders. Comments and data files (the starter playbook, the samples) are not read; a scan of `samples/` would fail on the email address in the sample contract. (c) Write the known limit in testing strategy 8: a host written without `https://` is caught only in lower case and with a common ending (so that `check.sh` and `logger.info` are not taken for hosts); the network check at release covers the rest. The other choice, no exception, makes the test fail on the Word reader as it is today. The tasks are written this way. | Accepted, 4 Dec 2026: the four Word namespace names allowed by their exact text; only the strings of the package's `.py` files outside `tests/`; the known limit written in testing strategy 8. |
| 15 | The auto-delete setting is lowered a second time while the computer clock is behind. S6-M1-T8 step 4 writes `lowered_at=now`, so `lowered_at` moves back, and the 3-day wait that already runs can end early when the clock is right again. The `clock_behind` row of the owner table covers only an unchanged setting. Found by the M1 code review (4 Dec 2026). | S6-M1-T19 and T20 | While the clock is behind the last lowering, do not apply a lower value. A later start with a right clock applies it, and the 3 days count from then | Accepted, 4 Dec 2026: as recommended. Recorded in [Spec 9](../spec.md#9-running-the-app) |
| 16 | A playbook file whose name, side or another text is only spaces is accepted (milestone 5 code review). What must the reader do? | Milestone 5, S6-M5-T22 | Refuse every blank text with the `bad_content` words. | Accepted, 5 Dec 2026: refuse every blank text. |
| 17 | A command whose output is closed early, such as `list` piped into `head`, reports a fault in the app. It will stop with no words; with which exit code? | Milestone 5, S6-M5-T21 | 5: a problem on this computer. | Accepted, 5 Dec 2026: 5. |

## 7. Done when

- [x] Every task above is ticked.
- [x] `scripts/check.sh` passes with no errors.
- [x] Each touched module's README records its shapes (Constitution S3).
- [x] Every promise the stage touches has its test (Constitution T13).
- [x] The lines that state the project's status are updated (see the README, "When the stage is done").
- [x] The owner has been told what was built, and what the next stage should know.
- [x] Every deviation is recorded in section 10, and "Notes for the next stage" sums them up.
- [x] A review of the Spec 14.5 sample runs through the steps built so far (read, split, links, personal data).
- [x] It is saved encrypted.
- [x] It can be interrupted and resumed with no step run twice.
- [x] It is deleted on schedule by a fixed clock.

## 8. Change log

| Date | Change | Why |
| --- | --- | --- |
| 4 Dec 2026 | S6-M1-T7: the lead agent typed the 11 rows of `auto_delete_policy.toml`. The owner approved each case in chat (1 to 5 from drawings, 6 to 10 mostly one at a time in words) and gave leave to type them, for this table only. Case 6 has two rows, one per later moment | The owner cannot edit the table by hand. The expected answers come from the owner's approval and not from running the code (T11) |
| 4 Dec 2026 | Added tasks S6-M1-T17 (five contract tests: what a purge and a delete remove, what a load returns, an older position check) and S6-M1-T18 (`create_review` and `save_position_check` refuse a time with no time zone). Added open question 15 | The M1 code review found six faults; the owner asked in chat for these six fixes. The clock point waits for the owner's rule (question 15). Three small points of the review are not in these tasks |
| 4 Dec 2026 | The owner answered open question 15. Added tasks S6-M1-T19 (two owner table rows) and S6-M1-T20 (the code). S6-M1-T8 stays as written | A second lowering with the clock behind could end the 3-day wait early |
| 4 Dec 2026 | S6-M1-T19: the lead agent typed the two rows into `auto_delete_policy.toml`. The owner approved both cases in chat and gave leave to type them, for these rows only | The owner cannot edit the table by hand. The expected answers come from the owner's approval and not from running the code (T11) |
| 4 Dec 2026 | Added tasks S6-M2-T7 to T9 after a high-effort review of M2. The owner decided: a closed window that creates a first password store is `locked`; new words for the `locked` message (S6-M4-T7 box); Argon2id limits of 65,536 to 1,048,576 KiB, 3 to 10 passes, 4 lanes; a key-source format above 1 gives `SchemaTooNewError`, below 1 is damaged. S6-M3 and S6-M5 text names the new error. The code of T7 to T9 was run in a copy of the repo: ruff, format, mypy (Linux, and `--platform win32` with `secretstorage` imports set to be refused where a Windows run would reach them), import rules, the `core`, `adapters` and secret-store tests; not the full check and not on a Windows computer | The review found faults that tests did not cover; the most serious one stopped the passphrase path on Linux |
| 4 Dec 2026 | Added task S6-M2-T10: a passphrase that holds a lone surrogate gives a `ValueError` that does not carry it | Seen in the M2 review run; the owner asked for the fix. Milestone 5 must turn this error into words for the user |
| 4 Dec 2026 | Added tasks S6-M3-T10 to T14 after a high-effort review of M3. The owner approved: each review's status and date of last change as plain columns inside the encrypted file (this changes the 3 Dec answer to open question 4), and a refusal at save time for a record that cannot be read back. Version 1 of the migrations is changed in place, because nothing is released or merged. The tasks quote no code, so no scratch run was made; Haiku builds them in a worktree | The review found 10 faults, and a later local run found that disk damage gave a raw database error |
| 5 Dec 2026 | Added task S6-M4-T17 (`interrupt_running` on the store) and changed S6-M4-T13 and the start-up call of milestone 5: `sweep_running` takes no clock and opens no review. The owner approved. The task quotes no code, so no scratch run was made | As written, the sweep opened every review, so one damaged review would stop every start |
| 5 Dec 2026 | S6-M4-T3: the lead agent typed the 27 rows of `exit_codes.toml`. The owner approved each case in chat, in groups, and gave leave to type them, for this table only | The owner cannot edit the table by hand. The expected answers come from the owner's approval and not from running the code |
| 5 Dec 2026 | Added task S6-M4-T18: the killed-holder test of the engine lock retries for up to 10 seconds. The task quotes no code, so no scratch run was made | The test failed once on Windows, which frees the lock of a killed process after a short, unfixed time |
| 5 Dec 2026 | Added tasks S6-M4-T19 to T25 after a high-effort review of M4, and changed the M4 rule for a finished AI step: it is kept while its inputs are unchanged, not "while nothing before it ran again" (it is saved a second time under a key with no model and no privacy mode; a changed prompt hash now runs the step again). Planner rules in T22: a failed status write replaces the run's error and leaves the status Running; an unreadable cost is null, never zero. Removed the section 9 note on an AI step that reads raw input, which T19 closes. The tasks quote no code, so no scratch run was made | The review found faults that tests did not cover; the most serious one kept an AI output made from older inputs. The owner asked for all of them to be fixed |
| 5 Dec 2026 | S6-M4-T25 text fixed: two simple guards in place of one named condition, plus two wording fixes in the text of T22 (a broken README sentence, and a line that named the owner for a planner rule). The two guards passed `mypy src` in a scratch copy | mypy does not narrow a type through a named condition, so the first text could not pass |
| 5 Dec 2026 | S6-M4-T19 to T25 | Ran only the quick checks locally (ruff, format, mypy, import rules, copy lint and the touched tests, plus the cli, core and leak tests once at the end). The full check runs on GitHub | Owner: this computer is weak (owner, 5 Dec 2026) | No |
| 5 Dec 2026 | Milestone 5 changed before it is built, after a check against the merged milestone 4 code: S6-M5-T4, T5, T7 to T12 and T14. The owner approved the one-saved-key rule and the three messages. The planner rules are marked in the tasks. The section 4 engine-lock box is ticked. Run in scratch: the new words passed the copy lint; the type guard of T10 and the `reconfigure` call of T12 passed `mypy --strict`; the two `screen_text` cases of T8 and its file-name line gave the stated values on Linux. The new tasks and tests are not built or run | As written, a second data folder would write over the saved key, an error in a command with no `--review` would print a traceback, and control characters from a contract would reach the terminal |
| 5 Dec 2026 | Added task S6-M5-T15, built before T8, after the check of T1 to T7: an `OSError` from the engine lock or the log gives the `data_dir` settings error. The owner approved. The quoted code and the test were run in a copy of `src` on Linux: both cases failed before and passed after, `test_engine.py` passed, ruff, format and `mypy --strict` of `engine.py` passed. Not run on Windows | A data folder the app cannot use still gave the general fault words |
| 5 Dec 2026 | Added tasks S6-M5-T16 to T23 after a high-effort review of M5, and open questions 16 and 17 with the owner's answers. T16 replaces the order of step 1 of S6-M5-T8 (open question 11 was right); T19 replaces the "No items" sentence of S6-M5-T9. The quoted code was not built in a scratch copy; the closed-pipe pattern of T21 was run alone on Linux | The review found eight faults; the owner asked for fix tasks for all of them |
| 5 Dec 2026 | Milestone 6 changed before it is built, after a check against the merged milestone 5 code; the owner approved. Build order: quick checks on the owner's computer, full check on GitHub. T3: a smaller red-first step. T4: exact text for section 9, the known limits (a new section in the `cli` README), five keyring constants, four test rows and the system design 15.6 correction; the CI runs added to section 4 here; the README and ADR reading steps done by the lead. T5: the lead ticks the last boxes of section 7. Run in a scratch copy on Linux: the two test files of T1 and T2 (8 passed with the two new `__main__.py` files; the expected 2 failed without them), ruff, format and mypy on them; coverage of `adapters` 96% and of `cli` 97% from the `adapters`, `cli` and `tests` folders. Not run on Windows | As written, T4 asked the implementer to copy a list that does not exist and to write summaries |
| 5 Dec 2026 | S6-M6-T3 coverage, read by the lead on GitHub for pull request 270 at `808f7ff`: `adapters` 97% on Linux and 94% on Windows (floor 70%); `cli` 97% on Linux and 96% on Windows (floor 60%). | T3 asks the lead to record the numbers of both runs |
| 5 Dec 2026 | Added task S6-M6-T6 (two tests: the log is truncated after a delete; no playbook text reaches the app's logs); the owner approved. T5 now depends on it. | The promise check of T5 (Constitution T13) found no test for these two parts of testing strategy 8 |
| 5 Dec 2026 | The owner accepted stage 6 ("I accept it."), after being told what was built, how the build differs from the plan, and what stage 7 should know. All checks passed on pull request 270 at `ddcc807`. The plan is Done. | S6-M6-T5 |

## 9. Notes for the next stage

Stage 6 built the encrypted store (`sqlcipher3`, with a key for each review), the system password store with a passphrase where there is none, the runner, the `.ctplaybook` reader and export, auto-delete, and the commands `review`, `privacy`, `send`, `resume` and `list`. A review runs the code steps only (read, split, links, personal data). No AI call and no label is built.

- **Stage 7 (Presidio).** `cli/_wiring.build_cli_env` passes `NoDetector()`; stage 7 passes the Presidio detector and imports it inside `build_cli_env` only, never at the top of a module, so `test_importing_cli_loads_no_presidio_or_spacy` stays green. The `find` step stores the detector's findings as a `DETECTOR_FINDINGS` raw record and raises its version. The runner maps a detector error to its exit code (O-94).
- **Stage 8.** Re-run (Spec 6.3, Q-B2). The replay fake runs end to end on the sample through the runner. A finished step is found by its name (N5).
- **Stage 9, first milestone, before anything is sent.** The four privacy fixes and the doubt marks (N10, N20; the `PrivacyItem.doubt` slot is empty until then); typed party details on the command line (open question 9; `PARTY_DETAILS` is unused until then). Also stage 9: the cost estimate before sending, the spend ledger and the cap; `default_model` is empty until stage 9 picks the recommended model (open question 8); the API key's home is the store that `secret_store_for` returns (open question 3), and no stage 6 code reads an API key.
- **Stage 11.** The message's ticks and tone and the message itself as user state; `review --output` (Q-D1).
- **Stage 12.** `serve --stdio` over the same runner and events; the frozen app answers `--read-child` and uses `keyring` (Q-B7); the "Copy error details" button, the auto-delete warning, its confirm window and the count of affected reviews (Q-B1, Q-B3); Done and Undo (Q-B2); fixing a clause split by hand (Q-B4); customers; how many reviews run at once and what a closed tab does (Q-A1); a rename must keep the source file name apart, because the `read` step reads `ReviewRow.name`; whether old starter versions are shown; the " (imported)" naming rule (open question 11); the screens for playbook export and "Delete all reviews", which have no command in stage 6; the SQLCipher credit on the About screen (O-103).
- **Known limits.** See "Known limits" in the READMEs of [`adapters/storage`](../../src/clause_tracer/adapters/storage/README.md#known-limits), [`adapters/keyring`](../../src/clause_tracer/adapters/keyring/README.md#known-limits) and [`cli`](../../src/clause_tracer/cli/README.md#known-limits). The coverage floors count each package's own test files.
- **Deviations.** No row of section 10 changes behaviour. For a later stage: `cli/env.py` takes a `CancelSwitch` protocol, which `CancelFlag` satisfies; and on the owner's computer only the quick checks ran, with the full check on GitHub.

**Found while building.**

- A release that raises Argon2id above 1,048,576 KiB or 10 passes, or changes the lanes, must also raise the `schema_version` of `PassphraseWrap`. Otherwise an older app reports a damaged file instead of a newer version.
- The first command that saves an API key must refuse a key longer than 2,560 bytes as UTF-16 with words for the user, before it calls `put_secret`.
- Only a `reviews.db` at version 0 gets the words that say how to start again (S6-M5-T5). A crash before that file holds anything leaves a missing or empty file, which cannot be told from a lost store, so it keeps the general damaged-store words.
- A damaged playbook still makes `list_playbooks` fail as a whole, so `review --playbook` stops with the damaged-store words. Stage 12, which adds the Playbooks screen, should skip the damaged one.
- Milestone 4: the saves can raise `ValueError`; every step name a run saves must be in `input_classes`.
- Stage 8: a call is found by the hash of its request, whatever its attempt. A reask with the same request, or a resume after a reply that does not parse, gets the stored bad reply again and sends nothing. The first step that reads a reply must settle this.
- Stage 9: add the words of the model-service codes before an AI client is connected. Until then the command line shows the general fault words with the code (S6-M4-T23).
- On Windows, a command started just after an engine crashed can get `engine_busy` for a short time. The words for `engine_busy` already say to wait and run the command again.
- A store that already exists in a read-only folder shows the damaged-store words (`part` `database`, with no `reason`, so no advice to delete): `_connect` in `adapters/storage/database.py` treats any database error of its first read as damage. Stage 12 should tell the two apart.
- A `logs` folder that exists but is read-only does not stop a command: the log opens late, so Python prints "--- Logging error ---" and a traceback at the first log line (a local run, 5 Dec 2026). S6-M5-T15 does not cover it. Stage 12 should give it words.
- A review whose process is killed, or whose delete also fails, between the two saves of `review` still leaves a Draft with no source file; `privacy` then shows the fault words until auto-delete removes it. One store call that saves both would close this.
- `send` or `resume` whose standard error is closed during a run cannot write its progress events, so the run ends as Failed; `resume` retries it.
- On Windows, an `OSError` with `EINVAL` that reaches `main` is treated as a closed output (S6-M5-T21), so a stray one would end with exit 5 and no words or log line.

## 10. Deviations from the plan

| Date | Task | What the build does differently | Why | Behaviour changed |
| --- | --- | --- | --- | --- |
| 4 Dec 2026 | S6-M1-T8 | Built before the owner table existed | The T8 code and tests were committed before the owner wrote the T7 rows, although the plan lists T7 as a dependency of T8 | No |
| 4 Dec 2026 | S6-M1-T20 | `scripts/check.sh` ran after the code commit, with the table rows still uncommitted, not before it | The owner-table guard refuses a full check while code and an owner table are both uncommitted, which the task text did not allow for | No |
| 4 Dec 2026 | S6-M3-T2 | The test writes `'...'.encode()` instead of the plan's `'...'.encode("utf-8")` | Ruff rule UP012 refuses the explicit UTF-8 argument; the bytes are the same | No |
| 4 Dec 2026 | S6-M3-T10 | Lint fixes in the new test code: one long line wrapped, and two nested `with` blocks combined | Ruff rules E501 and SIM117; no expected value changed | No |
| 4 Dec 2026 | S6-M3-T11 | The bit-flip test reads with `SELECT * FROM reviews` in place of a count of the table | `count(*)` reads only the page header, so the damaged cell was never read and no error came | No |
| 4 Dec 2026 | S6-M3-T12 | The system design bullet "Blobs are bound to their place." now reads the plan's wording, `[table, review_id, item_id, schema_version]` | The doc still named `review_id \| record_id \| schema_version`, which the code no longer uses | No |
| 4 Dec 2026 | S6-M3-T10 to S6-M3-T14 | Ran only the quick checks locally (ruff, format, mypy, import rules, copy lint and the touched tests). The full check ran on GitHub | Owner: this computer is weak (owner, 4 Dec 2026) | No |
| 4 Dec 2026 | S6-M3-T3 | `decode_ai_record` holds the inputs box in a local `box` variable, and drops a `cast` that mypy calls redundant; ruff format also split two lines | The inline `_Box[input_classes[step]]` line got the `type: ignore` moved by the formatter, and mypy strict reports the cast as redundant; the same objects are built | No |
| 4 Dec 2026 | S6-M3-T4 | Ruff sorted the imports and rewrapped the two `HKDF(...)` lines | Ruff's import rule and formatter; the keys are the same | No |
| 4 Dec 2026 | S6-M3-T5 | The migration is written as concatenated string literals with `# noqa: E501` on the long schema lines; two tests join their nested `with` statements | Ruff's line-length and `SIM117` rules; the SQL text and the test steps are the same | No |
| 4 Dec 2026 | S6-M3-T6 | Ruff rewrapped several expressions in `review_store.py` and its test file | The formatter changed only line breaks; the methods, the SQL and the tests are the same | No |
| 4 Dec 2026 | S6-M3-T7 | `Database` keeps its connection after `close()` and guards a second close with an `_open` flag; ruff also rewrapped one line in `secret_store.py` | A use after close must raise `sqlcipher3.ProgrammingError`, which `SqlCipherSecretStore` turns into `SecretStoreUnavailableError`; before this, the closed `Database` had no connection object. The port's behaviour is the same | No |
| 4 Dec 2026 | S6-M3-T8 | Ruff removed one unused import and rewrapped several lines in the two test files | Ruff's unused-import and formatter rules; the scan, the child and the assertions are the same | No |
| 5 Dec 2026 | S6-M4-T1, T2 and T4 to T18, except T3 | Ran only the quick checks locally (ruff, format, mypy, import rules, copy lint and the touched tests). The full check runs on GitHub | Owner: this computer is weak (owner, 5 Dec 2026) | No |
| 5 Dec 2026 | S6-M4-T11 | `run_steps` gives every step `ai=None`; S6-M4-T12 adds `_StepAiCaller` and passes it for an AI step | The plan puts the caller in T12, so T11 has nothing to build it with. No T11 test runs an AI step; T12 covers every AI-step test | No |
| 5 Dec 2026 | S6-M4-T12 | `_StepAiCaller.call` raises `ReviewNotFoundError` when the review row is missing and `ValueError` when the AI client is missing; the echo test step raises `TypeError` when it has no caller | The first two narrow `ReviewRow \| None` and `AiClient \| None` for mypy strict; the last is test-only. `run_steps` already checks the client before any step runs | No |
| 5 Dec 2026 | S6-M4-T12 | `test_a_new_version_runs_the_ai_step_again` asserts that the step runs again, stores a second output and sends 0 calls. The plan gave the test name only | A call is found by the hash of its exact request (ADR 0005), and the echo step builds the same requests in both versions | No |
| 5 Dec 2026 | S6-M4-T20 | Ruff sorted the import block of `strict_json.py` and rewrapped one new test's `def` line in `test_settings_file.py` | Ruff's import rule and formatter; the code, the tests and the expected values are the same | No |
| 5 Dec 2026 | S6-M4-T22 | Ruff rewrapped one new call in `test_review_run.py` (`run_sent_review` in `test_failed_status_write_after_a_good_run`) | Ruff's line-length rule E501 and the formatter; the test and its expected values are the same | No |
| 5 Dec 2026 | S6-M5-T1 | In `test_limit_pattern_accepts` the positive cases also set `acceptable_limit` to `"999999.99"` | `check_playbook` refuses a preferred limit that is not stricter than the acceptable one, so `"123456.78"` alone would give `playbook_problem` instead of reading | No |
| 5 Dec 2026 | S6-M5-T6 | `test_draft_steps_run_once` clears the recorded events between the two runs, so it checks only the second run's `StepFinished` events | The first run's events are in the same list, and the plan asks for every event of the second run to be `from_store=True` | No |
| 5 Dec 2026 | S6-M5-T7 | `env.py` defines a small `CancelSwitch` protocol in place of `CancelFlag` | `env.py` must not import `_wiring`, and `CancelFlag` lives there; `CancelFlag` satisfies the protocol | No |
| 5 Dec 2026 | S6-M5-T1 to S6-M5-T7 | Ran only the quick checks locally (ruff, format, mypy, import rules, copy lint and the touched tests). The full check runs on GitHub | Owner: this computer is weak (owner, 5 Dec 2026) | No |
| 5 Dec 2026 | S6-M5-T4 | The leaf loop of `test_every_stage_6_code_has_words` still leaves out `PlaybookFormatError`. The test checks that each reason's row and the `cannot_open` row exist as keys; only the `unfinished` error is turned into words | Found in the lead's check; a run showed that `words_key` picks the right row for the `unfinished`, `why_notes` and `cannot_open` errors | No |
| 5 Dec 2026 | S6-M5-T5 | `_open_existing` raises `StorageCorruptError({"part": "key_source"})` for a passphrase record with no wrap | Found in the lead's check; the plan does not name this guard, which narrows the type | No |
| 5 Dec 2026 | S6-M5-T15, then S6-M5-T8 to S6-M5-T14 | Ran only the quick checks locally (ruff, format, mypy, import rules, copy lint and the touched tests). The full check runs on GitHub | Owner: this computer is weak (owner, 5 Dec 2026) | No |
| 5 Dec 2026 | S6-M5-T12 | The fault log is one small `_LogFaults` context manager around a command's body, not an inline `try` in each command | Same order and the same `log_error` call. It reads the review id when the fault happens, which `review` needs because it makes the id inside the engine | No |
| 5 Dec 2026 | S6-M5-T13 | `test_review_is_deleted_on_schedule` makes its own Draft, confirm and send instead of reusing the review of the first test | Pytest runs each test on its own folder; the checks and the two clock positions are the same | No |
| 5 Dec 2026 | S6-M5-T18 | `ruff format` put the `privacy_mode` value of the `create_review` call on one line again | The manual reflow from the move in T16 was not the formatter's chosen form; the arguments and their meaning are unchanged | No |
| 5 Dec 2026 | S6-M6-T1 | The printed line in `adapters/__main__.py` is two joined string literals, not the plan's single line | Ruff rule E501 (line length 100); the text that is printed is the same | No |
