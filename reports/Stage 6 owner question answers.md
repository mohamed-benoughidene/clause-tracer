# Stage 6 answers: one engine, a stored privacy check

3 Dec 2026. **Everything in this report is a recommendation for the owner to accept or reject. None of it is a decision.** Every word draft for text the user sees is a draft only, for the owner to accept or rewrite. The report answers the 28 owner questions of build stage 6 (groups A to D of the open-question list in the stage 6 planning checkpoints), plus the facts (group E) and the planner details (group F).

**The short answer.** Stage 6 can be planned with no new package beyond `sqlcipher3`, `keyring` and `pytest-socket`, and with no new module. Three of the recommendations shape the plan:

- **One engine per data folder.** One engine process owns the data folder, and an operating-system lock enforces this. The runner works one review at a time per call and keeps no global state. Every event carries the review id.
- **A stored privacy check.** On the command line, the privacy check happens in steps. `review` stops at a Draft, a `privacy` command shows, edits and confirms the list, and the AI steps refuse to start until the confirmation is stored.
- **JSON playbook files.** Playbook files are strict JSON with the `.ctplaybook` extension. `cli` reads them, and the reader adds its own guards, because neither Python's `json` nor Pydantic is strict enough on its own.

The research also found nine problems that the plan must handle and that no checkpoint row names yet. Examples: the licence check will fail on `cffi` the day `keyring` is added; the blocked-socket test suite quietly turns `keyring` into its "no key store" backend; and a model change before Resume would pay again for finished steps. Nothing was run on Windows or on CI. Every fact marked **[local test]** comes from the owner's Linux PC, Python 3.13, on 3 Dec 2026. The plan must check those facts again on both CI runners before it relies on them.

Sources: the four research notes in [`research_notes/Stage 6 owner question answers/`](../research_notes/Stage%206%20owner%20question%20answers/) and the question list in [the stage 6 planning checkpoints](../research_notes/Stage%206%20planning/checkpoints.md) (both folders are git-ignored). Repo links are relative to this file.

## Summary table

Confidence: **High** means the project docs and a local test or primary source agree. **Medium** means the answer rests on reasoning from the docs, or on a fact that is not yet checked on both systems. **Low** means it rests on something untested that could change the answer.

| ID | Recommendation in one line | Confidence | Stage |
| --- | --- | --- | --- |
| Q-A1 | One engine process per data folder (OS lock, refused with exit 5); runner per review; `review_id` on every event; cancel per review; start-up sweep of orphan Running reviews. How many reviews run at once and the tab rules wait for stage 12 | Medium (lock method untested with `sqlcipher3`) | 6 (engine rules), 12 (interface) |
| Q-A2 | Strict JSON, extension `.ctplaybook`, `format` and `version` fields first; `cli` reads it with a duplicate-key, NaN and depth gate, then a strict `TypeAdapter`, then `core.check_playbook` | High | 6 |
| Q-A3 | Stop and continue: `review` stops at a Draft; `privacy --review <id>` shows, edits and confirms the list in the encrypted store; AI steps refuse an unconfirmed review | Medium | 6 (show, confirm, gate); editing in 6 or before 9 |
| Q-A4 | Terminal prompt only (`getpass`), refused when there is no terminal; the passphrase only wraps the random master key; the store records its key source once and never switches silently | Medium | 6 |
| Q-A5 | Argon2id from the already-locked `cryptography`, RFC 9106 second option (64 MiB, 3 passes, 4 lanes); store the settings beside the wrapped key | High | 6 |
| Q-A6 | Store the request as the exact JSON bytes that `request_sha256` hashes; rebuild the inputs through a "step name to input class" map that `cli` passes to the store | Medium-high | 6 |
| Q-B1 | Engine rules in stage 6 ("Keep it", a "due within 3 days" query, the 3-day floor, the last applied setting stored, Running reviews skipped); warning, dialog and affected count in stage 12 | Medium | 6 and 12 |
| Q-B2 | Build Draft, Running, Ready to check, Interrupted, Failed, Resume and Retry, plus one pure transition table in `core`; Re-run in stage 8; Done and Undo in stage 12 | High | 6, 8, 12 |
| Q-B3 | Build the "Copy error details" formatter and its leak test now; print it on errors; the button waits for stage 12 | High | 6 and 12 |
| Q-B4 | Fixing a wrong split by hand waits for stage 12 | High | 12 |
| Q-B5 | Starters read-only: a store guard in stage 6. "Pick a playbook": an engine rule in stage 6 if Q-A3 is accepted, words in stage 12 | Medium | 6 and 12 |
| Q-B6 | A review's cost is the sum of its stored AI records, never a separate counter; a missing cost marks the total incomplete; ledger and cap stay in stage 9 | High | 6 and 9 |
| Q-B7 | Pin the backend per system by direct import; test the stored sizes; set Windows persistence; the "works inside PyInstaller" check moves to the packaging stage | Medium | 6 and 12 |
| Q-B8 | No all-in-one privacy helper. `cli` calls find and group, stores the result, waits for the confirmed map, then calls `anonymise` | High | 6 |
| Q-B9 | Show doubts as marked rows in the `privacy` list; stage 6 builds the slot only, and computing doubts is a task before stage 9 | Medium | 6, then before 9 |
| Q-B10 | Allow `sqlcipher3` by name, tied to a hash of its LICENSE file, not to "unknown"; allow `MIT-0` (for `cffi`); ship the SQLCipher and OpenSSL notices | High on facts; owner choice | 6 (notices on screen: 12) |
| Q-B11 | The default suite blocks all sockets; real-keyring tests are marked and run in their own CI step with D-Bus, an unlocked `gnome-keyring` and Unix sockets allowed; that step fails, never skips | Low (CI step never run) | 6 |
| Q-C0 | Print words plus the code, from one table in `cli`, with a new command-line section in ux-copy; fill it only for codes stage 6 can raise | Medium | 6 |
| Q-C1 | Draft refusal for `word_alt_chunk` (fix line depends on an unchecked Word behaviour) | Medium | 6 |
| Q-C2 | Draft warning for `word_symbol_unread`, saying "main text" | Medium | 6 |
| Q-C3 | Drafts for four warnings; `word_notes` must say the notes are not checked | Medium | 6 |
| Q-C4 | One message for every "reading stopped" reason, with a page variant | Medium | 6 |
| Q-C5 | Drafts for form fields, additions, over 400,000 characters, over 50,000 hidden items; say "more than", not an exact count | Medium | 6 |
| Q-C6 | Words for exits 1, 3, 5 and 6 and the `resume` cases now; exit 2 keeps argparse's text; exit 4 waits for stage 9 | Medium | 6 and 9 |
| Q-D1 | No `--output` flag in stage 6; `review` prints a short status to stdout; the flag arrives with the report in stage 11 | High | 6 and 11 |
| Q-D3 | Not a real conflict: settings are a snapshot read through a getter at each AI call. Owner question: Resume after a model change | Medium | 6 (seam), 8, 12 |
| Q-D4 | Fix the doc word (`InMemoryReviewStore`); do not rename the code | High | 6 |
| Q-D5 | `adapters` stays one module; each adapter folder gets its own README and `__main__`; `tests/` and `samples/` stay shared | High | 6 |
| Q-E1 | Yes: `cryptography` 50.0.2 has Argon2id and AES key wrap; checked on Linux only | High (Linux) | Fact |
| Q-E2 | A subclass of `StepInputs` comes back as the base class from a plain `TypeAdapter`; this drives Q-A6 | High | Fact |
| Q-E3 | Wheels exist for both systems and both Python versions; `sqlcipher3` reads as "unknown" licence and has no type hints; `cffi` is `MIT-0` | High | Fact |
| Q-E4 | `cli` has no `samples/`; `ReviewStore` stores only `AiRecord`; the contract suites take one new fixture param each | High | Fact |
| Q-F1 | Cache key = SHA-256 of one canonical JSON object; fields a step does not use are `null` | Medium | 6 |
| Q-F2 | One new frozen shape, `ReviewRow`; the playbook snapshot stays a separate raw record | Medium | 6 |
| Q-F3 | Owner tables: auto-delete boundaries, error code to exit code, code to words. Not researched | Low | 6 |
| Q-F4 | Make the real secret store "unavailable" in tests with a backend that raises, not with D-Bus tricks | Medium | 6 |

Q-D2 does not exist as its own row: it is folded into Q-A1 (the docs disagree on when to settle "several reviews open at once").

## Findings that change the plan

The nine findings below are new facts. Each one either breaks a check or forces a choice that no checkpoint row covers yet. They come first because the plan's task list changes with each.

1. **`cffi` fails the licence check.** `keyring` on Linux pulls in `SecretStorage`, which needs `cryptography`, which needs `cffi`. `cffi` 2.1.1 declares `MIT-0`, which is not in the allowed set of [`scripts/check_licences.py`](../scripts/check_licences.py) **[local test: package metadata, and the repo's own venv]**. MIT-0 is MIT without the attribution clause, so it is more permissive than MIT. So `scripts/check.sh` will fail on the first commit that adds `keyring`. The owner picks between adding `MIT-0` to the allowed set or naming `cffi` as an exception. Testing strategy section 8 owns that list.

2. **`sqlcipher3` reads as licence "unknown", and its wheels bundle SQLCipher and OpenSSL with no notices.** The 0.6.5 wheels have no licence field and no licence classifier. They have only a LICENSE file, which is the zlib licence of pysqlite. The Linux and Windows copies differ only in line endings. The Linux `.so` links no system OpenSSL (`ldd`), contains the string `OpenSSL 3.6.0 1 Oct 2025`, and reports `cipher_version` `4.20.0 community` at run time **[local test]**. The build recipe pins `openssl/3.6.0` ([conanfile.py](https://raw.githubusercontent.com/coleifer/sqlcipher3/master/conanfile.py)). SQLCipher's licence is BSD-3-Clause and asks that binary redistributions reproduce the notice ([SQLCipher LICENSE.md](https://raw.githubusercontent.com/sqlcipher/sqlcipher/master/LICENSE.md); [Zetetic licence page](https://www.zetetic.net/sqlcipher/license/)). The wheel carries neither the SQLCipher text nor the OpenSSL (Apache-2.0) text. So the app must ship both itself. ADR 0006 already asks for the SQLCipher credit. The OpenSSL notice is new, and `cryptography` brings a second OpenSSL copy (4.0.3).

3. **The blocked-socket suite turns `keyring` into its "no key store" backend without saying so.** On the owner's PC, where the real Secret Service works, a set, get and delete round trip under `pytest --disable-socket` fails with `NoKeyringError` from keyring's `fail` backend. With `--allow-unix-socket` added, the same test passes **[local test]**. A test that does not check which backend it got would read the block as "this machine has no key store", and might test the passphrase path by accident. Real-keyring tests must assert their backend class.

4. **`cipher_log_level` must be set before `PRAGMA key`.** With a wrong key, SQLCipher raises `file is not a database` and also prints three lines to standard error, such as `hmac check failed for pgno=1`. Setting `PRAGMA cipher_log_level = NONE` before the key gives the same error and prints nothing **[local test]**. ADR 0006 already says that stderr text must not reach the log ([ADR 0006](../docs/adr/0006-encrypted-storage-and-secrets.md)); this is how to meet that rule. Two smaller facts come from the same test. `PRAGMA temp_store` reads back `0` ("use the build default", which is memory on this wheel) until the code sets it, so the store must set `temp_store=2` itself and the test must read back `2`. Also, `cipher_memory_security` is off by default; it is not in ADR 0006, and the owner may want to decide on it.

5. **`keyring` on Windows saves with enterprise persistence by default.** keyring 25.7.0's Windows backend uses `CRED_PERSIST_ENTERPRISE` unless told otherwise **[local test: read from the installed package]**. Microsoft documents that such a credential roams "to logon sessions for this user on other computers" with a roaming profile ([Microsoft Learn, CREDENTIALW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw)). For a local-first app, `CRED_PERSIST_LOCAL_MACHINE` fits the promise better. It is a one-line setting, but it is a design choice for the owner.

6. **Resume after a model change would pay again for finished steps.** The cache key holds the model id ([ADR 0005](../docs/adr/0005-engine-runner-shapes-and-ports.md)). Spec 6.2 lets the user change the model mid-run. Spec 6.3 promises "Finished steps aren't paid for again". If the user changes the model and then resumes, every key made with the old model misses, so finished steps run again and are paid again. The recommendation: Resume treats a step that the review's run log marks finished as finished, whatever the current model, and new settings apply only to calls not yet sent. This narrows the wording of ADR 0005, so it is an owner question (see Q-D3).

7. **Auto-delete can reach a review while it runs.** Spec 9's list of changes (edit, check, suggestion, output, rename) does not name sending or resuming ([Spec 9](../docs/spec.md)). A user can resume an old review, and its date can pass during the run. Spec 6.3 then says delete "cancels it first", which destroys a run the user just started. The recommendation has two parts: count Send for review, Resume and Retry as changes (a Spec 9 change), and have auto-delete skip any review whose status is Running as a safety net. A related case arises because stage 6 reads the auto-delete setting from a file at start-up: if the user lowers it between launches, the next start-up could delete at once and break "nothing sooner than 3 days" (see Q-B1).

8. **Pydantic's `validate_json` keeps the last duplicate key and accepts NaN.** With Pydantic 2.14.4, a strict `TypeAdapter` with `extra="forbid"` turns `{"a":1,"a":2}` into `a=2` without an error, and `TypeAdapter(float).validate_json('NaN')` returns `nan`. Python's `json` does the same by default ([Python docs, json](https://docs.python.org/3/library/json.html#repeated-names-within-an-object)) **[local test]**. A hostile playbook could hold two `acceptable_limit` keys: a person reading it in a text editor sees one value, and the app keeps the other. Also, a JSON number meant for a `Decimal` passes through a binary float and loses digits, while a JSON string keeps them exactly **[local test]**. So "use a `TypeAdapter`" is not, by itself, the strict format that Spec 8.4 asks for.

9. **The sample's decimal reader lets dangerous values through.** In the existing `core/sample_input.py`, a limit of `"NaN"` passes `parse_position`. Then `check_playbook` raises `decimal.InvalidOperation`, which is a crash path, not a reported problem. `"Infinity"` and `"1E+999999"` are reported as no problem at all. `" 30 "`, `"30_0"` (read as 300) and `"1e2"` (read as 100) are all accepted **[local test]**. Also, 100,000 nested brackets raise `RecursionError` in both `json` and `tomllib`. That error is not a `ValueError`, so the `except ValueError` in `core/__main__.py` would not catch it **[local test]**. A playbook file reader must use a closed number pattern and catch nesting errors. Whether `check_playbook` itself should report a non-finite limit instead of raising is a `core` change that needs the owner's agreement.

Smaller findings, which also change tasks:

- The events of system design 6.1 carry no review id. With two running reviews on one channel, nobody can tell them apart (see Q-A1).
- None of the fixed exit codes means "stopped and waiting for the user" (see Q-A3).
- The PDF word and character limits are checked page by page, so the count in the error is only "the count so far". A message must say "more than" (see Q-C5).
- `cli` has no `samples/` folder, so the planned architecture test will fail until stage 6 adds one (F-10).

## Group A: questions that change the shape of the plan

### Q-A1: several reviews open at once (also Q-D2)

**Recommendation.** Split the question in two. Stage 6 settles the **engine rules**, and stage 12 settles the **interface rules**.

The engine rules for stage 6:

1. **One engine process per data folder.** The engine locks the data folder when it opens the store, and keeps the lock until it closes. A second engine (for example a second terminal running `clause-tracer review`) stops at start-up with exit code 5 and its own error code. The lock must be one that the operating system releases when the process dies. A "file exists" marker would stay after a crash and block every later start. Two ways to lock are open to the planner: SQLite's `PRAGMA locking_mode=EXCLUSIVE` plus one write at open, or a lock file held with a real OS lock.
2. **The runner works per review.** Each run is a call with the review id, its own cancel check, the store, the clock, an event sink and a settings getter. The runner keeps no module-level state. The stage 6 command line runs one review per process, but the runner does not assume it.
3. **Every event carries `review_id`** (and the step name).
4. **Cancel is per review.** ADR 0009's "terminate after a timeout" applies only when the whole app closes.
5. **At start-up, every review still marked Running becomes Interrupted.** System design 8.1 needs this rule after a crash. The rule is safe only because of item 1.
6. **One thread makes all store calls in stage 6.** A stage 12 leftover: if reviews run on threads, store calls go through one connection.

For stage 12, the owner still decides: how many reviews run at the same time (a cap of one with waiting reviews needs a new Queued status in Spec 6.3); the recommendation that **closing a tab closes only the view and the run goes on**, which follows Spec 3 step 8, the Spec 14.3 notification and ux-copy 6.15 row 12; and that open tabs, if kept between launches, are a list of review ids in the encrypted store, not in browser storage (Spec 8.3, system design 3.2).

**Evidence.** SQLite in WAL mode allows "only one writer at a time", and a checkpoint cannot reset the WAL file "if another connection has a read transaction open" ([SQLite WAL](https://www.sqlite.org/wal.html)). ADR 0006 needs `wal_checkpoint(TRUNCATE)` after every delete and on close, so with two engine processes, wiping the side file would depend on timing. `locking_mode=EXCLUSIVE` exists so that an app can "prevent other processes from accessing the database file", and it takes the lock only at the first write ([SQLite PRAGMA locking_mode](https://www.sqlite.org/pragma.html#pragma_locking_mode)). A one-engine, many-request design is the pattern of the Language Server Protocol, where cancel names a request id ([LSP 3.17](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/)). DBOS, the runner option that ADR 0005 turned down, also allows one active run per key and caps work per process ([DBOS queues](https://docs.dbos.dev/python/reference/queues)).

**Main alternative and why it loses.** One engine process per review (the shell starts a child per tab). This gives two writers on one encrypted WAL file, checkpoints that cannot truncate, auto-delete in one process racing a run in another, no safe start-up sweep, and a stage 9 spend cap split across processes. It also loads the stage 7 Presidio model once per tab.

**Depends on.** Nothing. Q-C6 depends on this answer, because the "second engine refused" error needs words.

**Docs to change.** System design 15.6 ("Not yet decided": replace it with the engine rules and point the interface part to Spec 13); system design 6.1 (events gain `review_id`, cancel names a review); an amendment line in ADR 0009 (terminate after a timeout is for app close only); Spec 13 keeps its line, narrowed to the interface part.

### Q-A2: the playbook file format, and which module reads it

**Recommendation.** UTF-8 JSON with the extension `.ctplaybook`, read and written by `cli`. No new module.

- The file starts with `"format": "clause-tracer-playbook"` and `"version": 1`. The reader checks both first. A wrong format gives the "isn't a Clause Tracer playbook" message. A version newer than the reader knows gives `PlaybookFormatError` with a reason code.
- Limits are **strings** with a closed pattern (for example up to 6 digits and up to 2 decimal places). No exponent, spaces, underscores, NaN or Infinity.
- **The reader runs in this order, all in `cli`:**
  1. Check the byte count against a cap before decoding.
  2. Decode as strict UTF-8.
  3. Run `json.loads` as a gate, with a hook that rejects duplicate keys and a hook that rejects NaN and Infinity. Catch `RecursionError` as well as `ValueError`.
  4. Run a strict `TypeAdapter.validate_json` (`extra="forbid"`) on the same text, over file-only dataclasses that set string lengths, the number pattern and the hidden-character rule. (Strict `validate_python` rejects a plain dict for a dataclass **[local test]**, so the text is parsed twice. The byte cap keeps that cheap.)
  5. Map the result into the `core` `Playbook` with a new id, `starter=False` and no customer.
  6. Run `core.check_playbook`. Any problem gives `PlaybookFormatError` (exit 3).
- **Export** is the reverse, with `json.dumps(..., allow_nan=False)`. It never writes the customer link or "why" notes.
- The starter playbook ships as a `.ctplaybook` file read by the same reader. Because the starter has "why" notes and user imports should not, the reader takes `allow_why_notes: bool`, and only the bundled starter passes `True`. A test checks that the shipped starter, compared without its "why" notes, equals the playbook in `core/samples/spec-14-5.toml`, so the two copies cannot drift.

**Evidence.** Spec 8.4 asks for "a strict format with size limits" and a preview of every import ([Spec 8.4](../docs/spec.md)). `tomllib` "does not support writing TOML", and it reads TOML 1.1 from Python 3.15 onwards ([Python docs, tomllib](https://docs.python.org/3/library/tomllib.html)). Export (Spec 4.1) therefore needs a new package under TOML, and none under JSON. ux-copy 4.9 and the prototype already fix the `.ctplaybook` extension ([ux-copy](../docs/ux-copy.md)). The repo already has a strict JSON reader with a format name and version checked first, in `privacy/sample_input.py`. System design 3.3 puts Pydantic validation at the edge and keeps it out of `core` ([system design](../docs/system-design.md)). Findings 8 and 9 above show why the gate is needed.

**Main alternative and why it loses.** TOML, reusing the sample format. TOML rejects duplicate keys and lone surrogates by itself, and people can hand-edit it more easily. But export would need `tomli-w` or `tomlkit`, the grammar changes in Python 3.15, TOML still accepts `nan`, and the sample format carries keys that a shared file must not have (`id`, `starter`). Its two safety gains cost one small hook each in a JSON reader. Hand-editing matters little, because users make playbooks in the editor (stage 12) and share the files. YAML loses at once: it is a new dependency, and nothing in the docs points to it.

**Owner choices inside this answer.**
- Size figures. No doc gives any. A starting set: file at most 256 KiB; at most 200 positions; name and side at most 200 characters; topic at most 300; each level sentence at most 1,000. The starter has 11 positions.
- Hidden characters (control, bidi, zero-width, tag characters) in text fields: reject or flag them in the preview. Rejecting is simpler.
- "Why" notes in an imported file: reject them. A stranger's note is untrusted text that can reach the AI when "send why notes" is on.
- Position ids: read them from the file, and let `check_playbook` catch duplicates.
- Whether `check_playbook` should report, not raise, on a non-finite limit (a `core` change).

**Depends on.** Nothing.

**Docs to change.** System design 6.2 (`--playbook freelancer.json` becomes `freelancer.ctplaybook`, or the docs say `cli` accepts both); system design 13 and 15.6 and Spec 13 (mark the item decided); `cli/README.md` (the file shape, Constitution S3).

### Q-A3: how the command line does the privacy check

**Recommendation.** Stop and continue, over the encrypted store. The steps:

1. `clause-tracer review --input contract.pdf --playbook <file>` reads, splits, maps links, finds and groups personal data, and saves the review as a **Draft**. It prints the review id and the next command, then stops.
2. `clause-tracer privacy --review <id>` prints the list: one numbered row per entity, with its placeholder, its real variants, the number of places each one occurs, and whether it is ticked.
3. Small editing flags act on the stored list, by row number or by text, never by character offset: `--untick` and `--tick` (a false alarm), `--merge` and `--split` (name variants), and `--replace "<text>"` (every place the text occurs, like "Type words to find and replace").
4. `clause-tracer privacy --review <id> --confirm` stores the confirmation. The AI steps of stage 9 refuse any review that has no stored confirmation.

Real names go to stdout only, and only from the `privacy` command. Events and errors on stderr carry ids, codes and counts only. One owner choice remains: when stdout is not a terminal (a redirect to a file), print placeholders and counts only, or refuse unless a clearly named flag is given. Otherwise a redirect writes real names to disk in plain text.

**Evidence.** Spec 4.2 makes the privacy check "Required before anything is sent to the AI" ([Spec 4.2](../docs/spec.md)). Spec 8.3 says "Everything saved is encrypted", and Spec 9 says the command-line tool follows the same rules. The engine protocol already has `update_draft` to "confirm the privacy check" ([system design 6.1](../docs/system-design.md)), so stage 12 reuses the same engine calls. CLI guidance says "Never *require* a prompt" and to prompt only when stdin is a terminal ([clig.dev](https://clig.dev/#interactivity)). Terraform's saved-plan flow treats passing the saved plan as the approval, and it warns that plan files hold secrets in clear text ([terraform plan](https://developer.hashicorp.com/terraform/cli/commands/plan)). Presidio has no review step of its own ([Presidio anonymizer](https://presidio.dataprivacystack.org/anonymizer/)).

**Main alternatives and why they lose.**
- *A y/n prompt for each name, like `git add -p`.* It cannot run in CI or tests without a fake terminal, it does not fit Resume or the stage 12 shell, and splitting and merging are awkward in a y/n loop.
- *A map file that the user edits.* It writes real names to disk in plain text, against Spec 8.3. Terraform names this exact risk.
- *An `--accept-privacy` flag for tests.* From stage 9 on, it would skip a required step in a tool that spends money. Tests can confirm through the engine directly.

**Owner choices inside this answer.**
- The exit code after `review` stops at the privacy check: (a) exit 0, with the Draft status and the printed next command, or (b) a new exit code, which changes the fixed table in system design 6.2. Terraform's `-detailed-exitcode` is a precedent for (b). The plan must not invent a code.
- Scope: build the editing flags in stage 6, or build only show, confirm and the gate in stage 6 and add editing before stage 9.

**Friction to note.** On Linux with no key store (Q-A4), each of these 3 or 4 commands asks for the passphrase again. For a non-technical freelancer that is tiring. The desktop app removes the problem, because the engine stays open there, but the command line has it.

**Depends on.** Nothing. Q-B5, Q-B8, Q-B9, Q-D1 and the Q-C6 exit code depend on this answer.

**Docs to change.** System design 15.6 ("Builds, Commands": `review` stops at the privacy check; new `privacy` command); system design 6.2 (the command list, and the exit code if (b)); `cli/README.md`.

### Q-A4: how the command line gets the passphrase when Linux has no key store

**Recommendation.** A terminal prompt only, in stage 6.

- Ask with `getpass` when the key is needed, and ask twice when the store is first made.
- If stdin is not a terminal, stop with a clear error and an exit code. Never let `getpass` fall back to echoed input.
- Use the passphrase only to wrap the random 32-byte master key (Argon2id, then AES key wrap). The database and the per-review keys do not depend on where the master key came from, and a new passphrase rewraps 40 bytes, not the database.
- Take the passphrase through an injected source, so the stage 12 shell can pass it over its stdio pipe and tests can use a fake.
- **The store records its key source once, at creation, and never switches silently.** If the key store is only out for a while (D-Bus not up yet, the unlock prompt dismissed, the test socket block), a naive "no key store, so ask for a passphrase" path would make a second, new master key and an empty-looking store. A store made with the key store must fail with `SecretStoreUnavailableError` instead.

**Evidence.** Spec 8.3 asks for a passphrase when Linux has no password store and forbids plain text ([Spec 8.3](../docs/spec.md)). ADR 0006 bans `keyrings.alt`. `getpass` falls back to "reading from `sys.stdin`" with only a warning when echo-free input is unavailable ([Python docs, getpass](https://docs.python.org/3/library/getpass.html)). borg's docs say an environment-variable passphrase is weaker, because on Linux "environment can be examined by other processes", and borg offers a file-descriptor option for programs that pass the passphrase down a pipe ([Borg general usage](https://borgbackup.readthedocs.io/en/stable/usage/general.html)). age prompts only at the terminal in its core tool ([age(1)](https://manpages.debian.org/trixie/age/age.1.en.html)).

**Main alternatives and why they lose.**
- *An environment variable.* Every child process inherits it, including the stage 5 file-reading child, and it can reach shell history.
- *A passphrase file.* Plain text on disk beside the encrypted file.
- *A file-descriptor flag.* The right shape for later, but the stdio protocol already is that pipe, so stage 6 needs no user-facing flag.

**Owner questions inside this answer.**
- Does `KeyringLocked` (the user dismissed the unlock prompt) count as "no key store"? Recommendation: no.
- With no key store, where does the API key live? It must not be plain text. The natural home is inside the encrypted store, but no doc says so.

**Depends on.** Q-A5 (the KDF).

**Docs to change.** System design 5.2 (the key-source record); ADR 0006 (the "never switch silently" rule); Spec 8.3, if the API key's home is decided.

### Q-A5: Argon2id or scrypt

**Recommendation.** Argon2id, from the `cryptography` 50.0.2 already in `uv.lock` (it becomes a runtime dependency). Use RFC 9106's second recommended option: 64 MiB of memory, 3 passes, 4 lanes, a 16-byte random salt and a 32-byte key. Store the algorithm, the settings, the salt and a version beside the wrapped key (the PHC string from `derive_phc_encoded` is one ready-made form), so a later release can raise the cost at the next unlock.

**Evidence.** OWASP: "Argon2id should be the best choice for password hashing, scrypt should be used when the former is not available" ([OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)). RFC 9106 names the 64 MiB, t=3, p=4 setting for "much less memory" ([RFC 9106](https://www.rfc-editor.org/rfc/rfc9106.html)). `cryptography` has had `Argon2id` since 44.0.0 ([cryptography KDF docs](https://cryptography.io/en/latest/hazmat/primitives/key-derivation-functions/)). On the owner's PC this setting takes **0.104 s**; 256 MiB, t=1 takes 0.29 s; the RFC's 2 GiB first option takes 2.5 s, which is too much for a modest laptop **[local test]**. The Windows wheel contains the same OpenSSL 4.0.3 and Argon2 code **[local test: unpacked, not run]**.

**Main alternative and why it loses.** scrypt. Both OWASP and the RFC rank it second, and ADR 0006's one argument for it ("avoids a dependency") no longer holds, because `cryptography` provides both.

**Docs disagree.** ADR 0006's Decision says Argon2id, but its Options text calls the two "near-equal". System design 5.2 says the choice is "still open", while its drawing says Argon2id. System design 15.6 asks the question only "if the pinned `cryptography` lacks Argon2id", and it does not lack it. Confirm, then update all three together.

**Depends on.** Q-E1.

**Docs to change.** ADR 0006 (action item 2 closed; Options text); system design 5.2 and 15.6.

### Q-A6: reading a stored `AiRecord` back with its step's input shape

**Recommendation.** Two parts.

1. **Stored form.** Store the request as the exact UTF-8 JSON bytes that `request_sha256` hashes, beside the stored hash. Then the hash of the stored bytes equals the stored hash, which is a free self-check, and the raw request is kept byte for byte (D1). Store the reply's body as its exact bytes (D8).
2. **Read-back.** The store adapter takes a map of "step name to `StepInputs` subclass" in its constructor. `cli/_wiring.py` builds the map, because it is the only place that may import every module.
   - `to_plain` puts a `__type__` key on every dataclass in the request: the request itself, each message, the inputs and anything nested. So the reader must check and remove `__type__` at every level before a strict validation with `extra="forbid"`.
   - An unknown step or a failed validation raises a named error. The reader never returns the base class and never guesses a shape.
   - The main round-trip test: the hash of the rebuilt request equals the stored hash.
   - The registry is keyed by step name. Shape changes follow D5 and D7: optional fields, a schema version bump and a migration.

**Evidence.** The stage 1 check found that a field typed as the base dataclass "comes back as the base class" and the subclass identity is lost ([stage 1 plan, change log 16 Nov 2026](../docs/plans/stage-01-core.md)). Pydantic documents that a subclass is serialised "as though it was an instance of the class used as the annotation" ([Pydantic serialization](https://pydantic.dev/docs/validation/latest/concepts/serialization/)). The existing contract test saves a record with the test-only `EchoInputs` and asserts that it loads back equal, so a real store that returns the base class fails it.

**Main alternative and why it loses.** A discriminated union with a `kind` tag on every input class ([Pydantic unions](https://pydantic.dev/docs/validation/latest/concepts/unions/)). The union must list classes from `checking` and `writing`, so `cli` must build it and pass it in anyway. That is the same map, plus an extra field on every input class that also enters the request hash. "Store only the hash" breaks D1. "Keep inputs as raw JSON" breaks the ADR 0005 amendment of 13 Nov ("never a free-form dictionary").

**Depends on.** Q-E2.

**Docs to change.** System design 15.6 (close the open point); the `adapters` README (the constructor parameter); `cli/README.md` (ADR 0005 action item 3).

## Group B: what stage 6 builds and what waits

### Q-B1: auto-delete, engine part and screen part

**Recommendation.** Stage 6 builds the engine rules:
- "Keep it" as an engine call that sets the last change to now. Calling it twice does the same as calling it once (I8).
- Last-change updates for the changes that exist in stage 6.
- A pure "due within 3 days" query (stage 12 uses it for the warning).
- The 3-day floor.
- A stored "last applied" auto-delete value.
- A rule that auto-delete skips Running reviews.

The warning on screen, the confirm dialog and the count of affected reviews wait for stage 12, where system design 15.12 already puts the open point "which reviews count as affected".

**The owner needs to answer two points now, because the stage 6 command line already deletes on schedule.**
- *Setting lowered between launches.* Rule (i): each review that the new value makes due sooner gets protected-until = now + 3 days. That defines "affected", which system design 15.12 leaves open. Rule (ii): after a lowering, nothing is deleted under the new value until 3 days later, and reviews already due under the old value still go. Rule (ii) commits less and leaves the stage 12 definition free. The research leans to (ii); the choice is the owner's.
- *A running review reaching its date.* See finding 7: count Send for review, Resume and Retry as changes, and skip Running reviews.

Also confirm: does "Keep it" reset the last change (Spec 9 says it "restarts the clock") or set protected-until? The research reads it as a reset of the last change.

**Evidence.** Spec 9's rules ([Spec 9](../docs/spec.md)); system design 15.6, "runs at start-up and while the engine runs"; testing strategy 8's fixed-clock test of "nothing sooner than 3 days" ([testing strategy](../docs/testing-strategy.md)).

**Main alternative and why it loses.** All of it in stage 12. But stage 6 already deletes on schedule (its Done-when), so the floor and the running-review rule must hold now.

**Depends on.** Q-F2 (where protected-until lives).

**Docs to change.** Spec 9 (what counts as a change); system design 15.6 (the stored value and the Running skip); system design 15.12 (if rule (i) is picked, the open point closes).

### Q-B2: which status moves stage 6 builds

**Recommendation.** Build:
- Draft (made by `review`);
- Running (snapshot taken);
- Ready to check (every built step finished);
- Interrupted (cancel, Ctrl+C, a crash found at start-up);
- Failed (a project error with a code);
- Resume;
- Retry, which per Spec 6.3 is the same path as Resume, so `resume` on a Failed review is enough.

Also build **one pure function in `core` that holds the whole Spec 6.3 table** (from, to, reason: allowed or not), tested now, so no later stage re-reads the table by hand. That is a `core` addition for the owner to approve. Re-run waits for stage 8 (it needs steps 6a to 11, and O-111 needs stage 8 shapes). Done and Undo wait for stage 12 (position checks on screen). A user delete with "cancel first" also waits for stage 12, unless the owner wants a `delete` command now.

**Evidence.** Spec 6.3 ([Spec 6.3](../docs/spec.md)); system design 15.6 Done-when, "interrupted and resumed with no step run twice".

**Main alternative and why it loses.** Building Re-run and Done now. They would be tested only against stand-ins.

**Depends on.** Q-A3. See new question N8 below: under Q-A3, it is not settled which status the code-only steps run under.

**Docs to change.** None, if accepted: the plan states the moves.

### Q-B3: "Copy error details"

**Recommendation.** Stage 6 builds the pure formatter in `cli` (app version, step and error code only) and the testing strategy 8 canary test that no contract text reaches it. The command line prints the formatted block to stderr after a failure. The button and the clipboard wait for stage 12.

**Evidence.** Spec 8.3 ([Spec 8.3](../docs/spec.md)); system design 6.1, "a code plus ids, never contract text".

**Main alternative and why it loses.** All in stage 12. The leak test that names this text could then not be written in stage 6.

**Docs to change.** None.

### Q-B4: fixing a wrong clause split by hand

**Recommendation.** Stage 12, with its design in the stage 12 plan: is a split fix raw user input or user state, how does it feed `ingest`, and which cache keys change. Clause ids come from numbers and order, so a fix changes the inputs of steps 2 to 5 ([system design 5.1](../docs/system-design.md)). Stage 6 only keeps the three record kinds of system design 5.1.

**Main alternative and why it loses.** A command-line flag now. It designs a feature with no screen to check it against, and the questions above are open.

**Docs to change.** Record the leftover in system design 15.12.

### Q-B5: starters read-only, and "Pick a playbook"

**Recommendation.** The store refuses to change or delete a playbook marked `starter` (a named error), with a test, in stage 6. Stage 6 stores and imports playbooks, so without the guard an import could overwrite a starter. "Pick a playbook": **if Q-A3 is accepted, a Draft lives between commands**, so stage 6 adds the engine rule "a Draft whose playbook id no longer resolves cannot move to Running", with an error code. The words wait for stage 12.

**Evidence.** Spec 4.1 and 6.3 ([Spec](../docs/spec.md)); `Playbook.starter` already exists in `core/playbook.py`.

**Depends on.** Q-A3.

**Docs to change.** None.

### Q-B6: cost per review and `CallFinished(cost, tokens)`

**Recommendation.** Record nothing new. A review's cost is derived data: the sum of `usage.cost_usd` over its stored AI records, failed attempts included, since they were paid. "Cost so far" on cancel is the same query. If any record has no cost, the total is marked incomplete, never shown as a smaller number ("never guess"). The exact shape goes to the owner with the `core` shapes. Stage 6 defines `CallFinished` with `review_id` and the step, and sends it from the call half of the runner, tested with a test-only AI step over the fake client. The ledger and the cap stay in stage 9.

**Evidence.** Spec 9, "recorded per review"; system design 5.1 (every AI request and reply is raw); Constitution D2 (derived data can be rebuilt from raw data); system design 15.9 (ledger "built and tested with the replay client").

**Main alternative and why it loses.** A running cost counter on the review row. It is a second copy of the truth, and a crash between saving a record and updating the counter makes the two disagree.

**Docs to change.** System design 6.1: `CallFinished(review_id, step, cost, tokens)`.

### Q-B7: `keyring` under PyInstaller, and Windows size limits

**Recommendation.** Stage 6 builds the backend **by direct import** (`WinVaultKeyring` on Windows, the Secret Service backend on Linux) instead of asking `keyring` to find one. That avoids the entry-point lookup that a frozen app can break, and a stray `keyrings.alt` can never be picked. Stage 6 also adds a test that every stored secret is under 2,560 bytes once encoded, and the persistence setting (finding 5). The check "keyring works inside the PyInstaller build" moves to the packaging stage (stage 12), as one more line in the packaged-app smoke test.

**Evidence.** Windows limits a credential blob to 5 × 512 = 2,560 bytes ([Microsoft Learn, CREDENTIALW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw)). keyring writes UTF-16, so a 64-hex-character master key is 128 bytes. An OpenRouter key is about 160 bytes; that is an estimate (about 70 to 80 characters), not a sourced figure. PyInstaller 6.22.3 ships a `hook-keyring.py` that collects the backends and copies keyring's metadata **[local test: read from the installed package]**. ADR 0006 records a Windows round trip on GitHub's runners.

**Main alternative and why it loses.** A PyInstaller build in stage 6. Packaging is not built until stage 12, and the hook already exists.

**Docs to change.** ADR 0006 action item 3 (the size half closed; the frozen-app half moved to stage 12).

### Q-B8: where the chain of three privacy calls lives

**Recommendation.** Do not add a public `privacy` call that runs find, group and anonymise together. In the real flow the user's check sits between grouping and `anonymise`. `cli` calls `find_personal_data` and `group_entities` as one step, stores the result, waits for the confirmed map (a raw record), then calls `anonymise` as a second step. Each step has its own cache key. The three-call chain stays in `privacy/__main__.py` and the tests, where no user check exists. `privacy` needs no change in stage 6.

**Evidence.** Spec 4.2 (the check is required); system design 5.1 (the confirmed map is raw); the stage 4 notes, which left this to stage 6 ([stage 4 plan, section 9](../docs/plans/stage-04-privacy.md)).

**Main alternative and why it loses.** A helper that runs all three calls. It would serve only tests, and it invites a caller to send text the user never confirmed.

**Docs to change.** None beyond closing the one-list row.

### Q-B9: how the tool marks places where a finder was not sure (`Doubt`)

**Recommendation.** Settle how doubts are shown together with Q-A3: a doubt is a row in the `privacy` list, marked "check this", with a reason. Stage 6 builds the slot only. Computing doubts (a pure `find_doubts` in `privacy` for the five `DoubtCode` values) is a task before stage 9, where the first real send happens. Today no code fills `Doubt` ([stage 4 plan](../docs/plans/stage-04-privacy.md)).

Word drafts for the five reasons (DRAFT, owner to accept or rewrite; they hold real text, so they are screen-only and never go to a log):
- `SHORT_NAME`: “[text]” is very short for a name, so it may be a name or an ordinary word. Check it.
- `NEAR_DUPLICATE`: “[text A]” and “[text B]” differ by one letter. They may be one name with a typo, or two names.
- `TWO_KINDS`: “[text]” is replaced as a person in one place and as a company in another. Check which it is.
- `SKIPPED_COMMON`: “[text]” is also an everyday word, so it was left readable at [clause]. Replace it if it is a name here.
- `NO_CUE_RUN`: “[text]” at [clause] looks like a name, but nothing around it shows that it is. Check it.

**Main alternative and why it loses.** Computing doubts in stage 6. It adds module scope and owner tables to a stage that is already large, and the stage 7 Presidio spans are the ones that most need it.

**Depends on.** Q-A3.

**Docs to change.** One-list row 7 closed in [the plans README](../docs/plans/README.md); the "For stage 6" note in the stage 4 plan marked done.

### Q-B10: the licence check, and the bundled licences

**Recommendation.**
- Allow `sqlcipher3` by name, but tie the exception to the SHA-256 of its LICENSE file after normalising line endings, not to the text "unknown". "Unknown" would still match if the package later changed its licence, which is the very case the named-exception rule exists to catch. This needs a small change to `check_licences.py` (a plan task the owner approves).
- Allow `MIT-0`, or name `cffi` (finding 1).
- Ship the SQLCipher (BSD-3-Clause) and OpenSSL (Apache-2.0) licence texts with the app (finding 2).
- Give `sqlcipher3` a mypy override, because it has no type hints. `keyring` ships `py.typed` **[local test]**.

zlib, BSD-3-Clause and Apache-2.0 are all permissive and do not conflict with releasing the project's own code as source available under FSL-1.1-ALv2. Their duty is attribution. This is a reading of the licence texts, not legal advice, and ADR 0016 governs how the project treats legal positions without a lawyer.

**Evidence.** Finding 2; [`scripts/check_licences.py`](../scripts/check_licences.py) (`NAMED_EXCEPTIONS` compares the exact stated text).

**Main alternative and why it loses.** `"sqlcipher3": "unknown"`. It passes today, but it would also pass a future licence change.

**Docs to change.** Testing strategy 8 (the allowed set, if `MIT-0` is added); ADR 0006 (the OpenSSL notice beside the SQLCipher credit).

### Q-B11: testing the real `keyring` adapter on Linux CI

**Recommendation.**
1. The default suite blocks every socket, Unix sockets included (testing strategy 8 and 12 as written).
2. Mark the real-keyring tests, for example `@pytest.mark.real_keyring`. The default run skips them.
3. Add one CI step on `ubuntu-latest`: install `gnome-keyring`, then run only the marked tests inside `dbus-run-session`, with the daemon unlocked by an invented test password, and with `--disable-socket --allow-unix-socket`. Unix sockets cannot reach the network, so the no-telemetry promise holds.
4. On `windows-2025`, run the same marked tests with no setup.
5. In those steps, set a variable (for example `CT_REQUIRE_REAL_KEYRING=1`) that turns "no key store found" into a failure, and have each test assert its backend class.

**If the Linux step proves fragile**, a stated gap is acceptable: "The real Secret Service adapter is not tested on Linux CI; it is tested on Windows CI and by hand on Debian 13 before each release." The passphrase path needs no real key store, so it runs in the default suite.

**Evidence.** Finding 3. pytest-socket documents `--allow-unix-socket` ([pytest-socket README](https://github.com/miketheman/pytest-socket/blob/main/README.md)). keyring's own README gives the `dbus-run-session` and `gnome-keyring-daemon --unlock` recipe for headless Linux ([keyring README](https://raw.githubusercontent.com/jaraco/keyring/main/README.rst)). A GitHub Actions example of the same pattern exists on `ubuntu-20.04`, seen in a search snippet only, page not opened ([earthpy workflow run](https://www.github.com/earthlab/earthpy/actions/runs/8377774790/workflow)).

**Main alternative and why it loses.** Allowing Unix sockets for the whole suite reopens them for every test for the sake of a few. Using `keyrings.alt` in tests proves only that `keyrings.alt` works.

**Docs to change.** Testing strategy 12 (the marked step); ADR 0006 (the Linux CI line, or the stated gap).

## Group C: words the user sees

All drafts here are **DRAFT, owner to accept or rewrite**. They aim to follow ux-copy: third person, British spelling, digits, one fix, no softeners. ux-copy's own wording rules govern them, so contractions stay where ux-copy uses them. Apostrophes are typed straight here; the ux-copy rows would use curly ones.

**Docs to change for the whole group, if accepted:** a new command-line section in [ux-copy](../docs/ux-copy.md); the Spec 13 word lines marked decided (or moved to stage 12 leftovers); one-list rows 8 to 11 closed in [the plans README](../docs/plans/README.md); a copy-lint allow-list entry in `scripts/`.

### Q-C0: words or codes on the command line

**Recommendation.** Print words plus the code, from one table in `cli` keyed by code and reason. The table reuses the ux-copy sentence where it fits, swaps a button for a command, and otherwise uses the drafts below. The code stays on the line so the user can report it. The table becomes an owner table, and its home in the docs is a new command-line section of ux-copy. That section needs an allow-list line, or a lint change, because the copy lint warns when a deck string has no matching prototype string ([ux-copy 1.1](../docs/ux-copy.md)). The planner adds a test that every code `cli` can raise has a row, and a test that no row holds contract text. Under this answer, Q-C1 to Q-C5 are stage 6 work for the codes stage 6 can raise. All the reading codes can arise; the model-service codes cannot arise before stage 9.

**Evidence.** System design 6.4, "Only the edge turns a code into words" ([system design](../docs/system-design.md)); Constitution I7; Spec 13 says the words are chosen "before the screen that shows it is built (build stage 6 for the command line, stage 12 for the app)" ([Spec 13](../docs/spec.md)). ux-copy has no command-line strings today, and many of its strings name screen controls ("Click Replace"). CLI guidance: "Catch errors and rewrite them for humans" ([clig.dev](https://clig.dev/#errors)).

**Main alternative and why it loses.** Codes only, with all words in stage 12. It costs less now, but Spec 13 already names stage 6 for the command-line words, and the first real user of `review` would read raw codes. If the owner picks it, record each word item as a stage 12 leftover.

**Owner choice.** Whether argparse's own usage messages count as app words. The recommendation leaves them unchanged and notes that in the new ux-copy section.

### Q-C1: `word_alt_chunk` (refusal, exit 3)

> This Word file holds content pulled in from another file, which Word shows but Clause Tracer can't read. Open it in Word, save a copy as .docx or PDF, then load that copy.

Check before accepting: that Word turns the pulled-in content into ordinary text when it saves a copy. If it does not, the fix becomes "save it as a PDF, then load that".

### Q-C2: `word_symbol_unread` (warning)

> This Word file uses symbols that may be missing or read as the wrong character, such as ticks or boxes from a symbol font. Check any tick box or symbol in the main text yourself.

It says "main text" because only the body is checked ([ingest README](../src/clause_tracer/ingest/README.md)).

### Q-C3: four warnings

- `word_numbering_unknown`: “Some list numbers in this Word file use a style Clause Tracer can't rebuild, so those items have no number. Clauses near them may be split wrongly.”
- `word_notes`: “This Word file has footnotes or endnotes. Their words aren't checked against your playbook, so read them yourself.” (True per the ingest README: notes are kept out of `Document.text`.)
- `contrast_not_checked`: “Page [n] is too large to check for text the same colour as the page, so hidden text on it may be missed. Read page [n] yourself.”
- `layers_not_checked`: “The layers of this PDF couldn't be read, so text in a hidden layer may be missed.”

### Q-C4: one message or several when reading stops

**Recommendation.** One message for `too_slow`, `child_crashed`, `memory` and the other child failures, because the user's next step is the same for each. The reason and the exit code stay in the error details. The message must not call the file harmful, because a slow but honest file gives the same result.

> Reading this file stopped before it finished, so it can't be checked. Save a fresh copy from the program that made it and load that, or save the text as a .txt file and load that.

Page variant (`page_too_slow`): “Reading page [n] of this file took too long, so the file can't be checked.” followed by the same fix.

**Main alternative and why it loses.** One message for each reason. It gives near-identical messages with no different action, which ux-copy 1.1 counts as saying "the same fact more than once".

### Q-C5: four PDF items

- Filled form fields (warning, one line per page): “Page [n] has filled form fields. Text typed into them isn't read, so check those fields yourself.”
- Comments and other additions (warning, one line per page): “Page [n] has comments or other additions, such as text boxes or stamps. Their words aren't read, so check them yourself.”
- Over 400,000 characters (refusal, exit 3): “This PDF has more than 400,000 characters of text. The limit is 400,000. Load a copy with only the pages you want reviewed.”
- Over 50,000 hidden items (refusal, exit 3): “This file has more than 50,000 pieces of hidden text, such as invisible characters or text that can't be seen. The limit is 50,000. Load a clean copy, such as a PDF saved again from the program that made it, or a .txt file of the text.”

The PDF limit is checked inside the page loop, so the count in the error is only the count up to that page (`ingest/pdf.py`). That is why the drafts say "more than". The paste-over-limit words are not drafted: Spec 13 gives them to the owner for stage 12.

### Q-C6: words for the errors of `review` and `resume`

**Recommendation.** Write words now for exits 1, 3, 5 and 6 and the `resume` cases. Exit 2 keeps argparse's text. Exit 4 (model service) cannot happen before stage 9, so stage 9 adapts the ux-copy 4.6 strings, dropping the buttons, adding the `resume` command and keeping the wait time.

| Exit | Case | DRAFT, owner to accept or rewrite |
| --- | --- | --- |
| 1 | Internal fault | Clause Tracer stopped because of a fault in the app. Your saved reviews are safe. Report the code below on GitHub. · Code: [code] |
| 3 | `PlaybookFormatError` | That file isn't a Clause Tracer playbook, so it can't be used. [reason, from the code] |
| 3 | Other input file errors | The ux-copy 4.3 sentence without its buttons, plus the Q-C1 to Q-C5 drafts |
| 5 | `SecretStoreUnavailableError` | The system's password store didn't answer, so the key that unlocks your reviews can't be read. Nothing is lost. Unlock your password store, then run the command again. |
| 5 | `StorageCorruptError` | The review store on this computer can't be read. Clause Tracer made a backup before its last change. Report the code below on GitHub. · Code: [code] |
| 5 | `SchemaTooNewError` | These reviews were saved by a newer version of Clause Tracer. Install that version to open them. Nothing was changed. |
| 5 | `ConfigError` | A setting in [file] isn't usable: [setting]. Fix it, then run the command again. |
| 5 | Second engine refused (Q-A1) | Not drafted: depends on Q-A1 |
| 6 | Interrupted (stage 6: cancel only) | Review [id] stopped at step [n]. Finished steps are kept. Run `clause-tracer resume --review [id]` to carry on. |
| — | `resume`, unknown id | No review has the id [id]. (A second sentence pointing to a list command only if one exists.) |
| — | `resume`, not interrupted | Review [id] isn't interrupted, so there's nothing to resume. Its status is [status]. |

Check before accepting: the `StorageCorruptError` row claims a backup exists. That is true only if every change backs up first; system design 15.6 says so for migrations only. The passphrase case (Q-A4) needs its own words. `DuplicateRecordError` is a bug path; whether it maps to exit 1 or exit 5 is not in the docs.

## Group D: docs that disagree

### Q-D1: what `review --output` writes in stage 6

**Recommendation.** No `--output` flag in stage 6. `review` prints a short status to stdout: the review id, the status, clause, entity and warning counts, and the next command, with no contract text and no names. The flag arrives in stage 11 with the report PDF, together with a command-line form of the "This PDF isn't encrypted" notice. In stage 6 there is nothing for a report to hold: no labels exist until stage 8. A Markdown file would be a second, unspecified report format, and it would put contract text outside the store with no notice, against Spec 8.3.

**Evidence.** System design 6.2 shows `--output report.pdf`, and the report PDF is stage 11 ([system design 15.11](../docs/system-design.md)). The architecture report's `report.md` is historical. Constitution I12 uses `--output report.md` only as an example of flag naming. CLI guidance says actions that cross the program's boundary "should usually be explicit" ([clig.dev](https://clig.dev/#output)).

**Docs to change.** System design 6.2 (remove the flag from the `review` line, or mark it "from stage 11"); system design 15.6 (`review` stops at the privacy check and writes no file); system design 15.11 (add `--output`).

### Q-D3: settings during a run (Spec 6.2 against Constitution I13)

**Recommendation.** This is not a real conflict. I13 asks that settings are loaded and checked at start-up and passed in. It does not forbid a later, checked change.
- The runner never holds one `Settings` object for a whole run. It gets `get_settings: Callable[[], Settings]` and reads it once per AI call, and it writes the model and privacy mode it used into the request (`AiRequest` already holds both).
- **Privacy mode is not a `Settings` field.** `Settings` has only `private_mode_default`. A review's own privacy mode sits on the review row (Q-F2) and is read fresh at Resume.
- In the stage 6 command line, the getter always returns the same snapshot. Stage 6 builds only the seam. Stage 12 adds the settings request that swaps the snapshot.

**The real tension, for the owner.** This is finding 6, Resume after a model change. The recommendation: a step that the run log marks finished stays finished whatever the current model, and new settings apply only to calls not yet sent. That narrows ADR 0005's cache wording, so it needs an amendment line.

**Main alternatives and why they lose.** Reloading settings from disk on every call puts side effects in the middle of the pipeline, and a broken file would fail half-way, which I13 forbids. Freezing settings for the whole run contradicts Spec 6.2.

**Docs to change.** An ADR 0005 amendment, or a line in system design 7: "settings are an immutable snapshot read at each AI call; Resume keeps finished steps whatever the current model". The Constitution does not change.

### Q-D4: `FakeReviewStore` against `InMemoryReviewStore`

**Recommendation.** Change the one word in testing strategy 4 to `InMemoryReviewStore`. Do not rename the code. The accepted system design, the code, the exports, the contract tests, the `core` README and the stage 1 plan all use `InMemoryReviewStore`, and it pairs with `InMemorySecretStore` ([system design](../docs/system-design.md); [testing strategy](../docs/testing-strategy.md)). A rename touches at least six files for no gain in behaviour.

### Q-D5: one kit per adapter folder, or shared?

**Recommendation.** `adapters` stays one module, as ADR 0004 and the import contracts define it. `tests/` and `samples/` stay at `adapters/` level, with one test file per adapter. Each adapter folder keeps its README and gains its own `__main__.py` when it is built, as each folder's README already promises ("add a `__main__.py` so it runs alone"). Real-store integration tests go in the root `tests/`.

**Main alternative and why it loses.** A full kit in each folder. It reads Constitution S1 at the finest grain, but it creates four empty `samples/` folders, and the architecture test would need to know about subfolders.

**Docs to change.** One line in testing strategy 12: "A module is one of the nine packages of ADR 0004; inside `adapters`, each adapter folder also has its own README and `__main__`, and shares `tests/` and `samples/`." Correct obligation row O-66 to match. `cli` still needs a `samples/` folder.

## Group E: facts

- **Q-E1.** `cryptography` 50.0.2 (in `uv.lock` today only as a dev package) has `Argon2id`, `Scrypt`, `aes_key_wrap` and `AESGCM`. On Linux and Python 3.13 it derived keys (timings in Q-A5), and a 32-byte key wrapped to 40 bytes **[local test]**. The Windows abi3 wheel contains the same OpenSSL 4.0.3 and the Argon2 code **[local test: unpacked, not run]**. Not checked on Python 3.12 or Windows.
- **Q-E2.** Pydantic 2.14.3 on Python 3.12 returns a subclass of `StepInputs` as the base class (F-30, [stage 1 plan](../docs/plans/stage-01-core.md)). This is why Q-A6 needs the map from step name to input class.
- **Q-E3.** `sqlcipher3` 0.6.5 has cp312 and cp313 wheels for `manylinux_2_28_x86_64` and `win_amd64`. Its licence reads as "unknown", and it ships no type hints. `keyring` 25.7.0 is MIT and pure Python, ships `py.typed`, and pulls in `SecretStorage`, `jeepney`, `cryptography` and `cffi` on Linux, and `pywin32-ctypes` on Windows. `pytest-socket` 0.8.1 is MIT, dev only. `cffi` 2.1.1 is `MIT-0`. `jeepney` has no `py.typed`, which matters only if the adapter imports it directly.
- **Q-E4.** `cli` has no `samples/` folder. `ReviewStore` has five methods and stores only `AiRecord`. The contract suites live in `tests/contracts/` (10 and 6 tests) with `params=["in_memory"]` only, so stage 6 adds one real param to each. `Settings` has 7 fields and no loader. There is no logging code and no socket block yet (F-01 to F-16 in the checkpoints).

## Group F: planner details (shown with the plan)

- **Q-F1, the cache key of a code-only step.** The key is the SHA-256 of one JSON object with named fields (`step`, `version`, `prompt_hash`, `model`, `privacy_mode`, `inputs`), written in the same canonical form as `request_sha256` (sorted keys, no spaces, `allow_nan=False`). Never join fields as plain strings with no separator. A code-only step sets `prompt_hash` and `model` to `null`. **Sub-choice for the owner:** whether a code-only step also sets `privacy_mode` to `null`. The research recommends yes: the output of read, split, links and privacy does not depend on the mode, and keeping it would store duplicate records after a mode change. Add the ADR 0005 amendment line "fields a step does not use are null". Add a test that a `null` field and an empty string give different keys. This ties to Q-D3: the key must not be the only way Resume finds a finished step.
- **Q-F2, the review's own row.** One new frozen dataclass in `core`, for example `ReviewRow`, with `review_id`, `schema_version`, `name`, `status`, `created_at`, `last_change`, `protected_until` (optional), `privacy_mode` and `playbook_id` (optional, so a deleted playbook leaves `None`). The field names follow the pure auto-delete rules that already exist. The playbook snapshot is not a field: it is a raw, append-only record with its own store method, because the row changes and the snapshot must not. **Owner agreement needed:** replacing the `purge_expired` stand-in, and making `list_reviews` count reviews that have a row, changes what an accepted port does and touches existing contract tests. Under T11 the contract tests change first, in their own task. A stored "privacy confirmed" fact (Q-A3) and a key-source record (Q-A4) also need homes; neither is placed yet. **The run log also needs a home.** Finding 6 relies on Resume finding a finished step by review and step, not by cache key: after a model change the key changes, so a lookup by key alone (O-41) misses. The store therefore needs a way to load the latest finished output of a step for a review. Without it, an implementer will build only the key lookup, and the finding 6 promise breaks with no error. Update the `core` README and the system design 3.4 shape table in the same change (Constitution S3).
- **Q-F3, owner tables.** No research note covered this; the answer comes from the docs only, so confidence is low. Candidates: the auto-delete boundaries (testing strategy 8), the map from error code to exit code (system design 6.2), and, if Q-C0 is accepted, the map from code to words.
- **Q-F4, an unavailable real secret store in the contract test.** Build the adapter with a backend that raises, or on Linux with a D-Bus address that does not exist, and assert `SecretStoreUnavailableError`. No socket tricks are needed.

## New questions not yet in the checkpoint list

Each of these needs an owner answer or an explicit "planner decides". They are numbered N1 to N22 so they can be ticked.

| ID | Question | From |
| --- | --- | --- |
| N1 | Allow `MIT-0`, or name `cffi` as an exception? | Finding 1, Q-B10 |
| N2 | Ship the SQLCipher and OpenSSL licence texts: where (About screen, a notices file) and from which stage? Does OpenSSL 3.6.0 have a NOTICE file to pass on? | Finding 2 |
| N3 | Windows credential persistence: `CRED_PERSIST_LOCAL_MACHINE` instead of keyring's enterprise default? | Finding 5 |
| N4 | Turn on `cipher_memory_security` (wipes freed memory; costs speed)? | Finding 4 |
| N5 | Resume after a model change keeps finished steps (an ADR 0005 amendment)? If yes, the store needs a lookup of a finished step by review and step, not only by cache key (Q-F2) | Finding 6, Q-D3 |
| N6 | Do Send for review, Resume and Retry count as changes (Spec 9), and does auto-delete skip Running reviews? | Finding 7, Q-B1 |
| N7 | Auto-delete setting lowered between launches: rule (i) per review or rule (ii) for the whole store? | Q-B1 |
| N8 | Under Q-A3, which status do the code-only steps run under? `review` runs read, split, links and find personal data, then stops at Draft. Spec 6.3 allows Interrupted only from Running, and stage 6's Done-when asks for "interrupted and resumed". So: do the code steps run while the status is Draft or Running, and what does the stage 6 interrupt-and-resume test actually exercise? | Q-A3 against Q-B2 |
| N9 | Exit code after `review` stops at the privacy check: 0, or a new code? | Q-A3 |
| N10 | Build the privacy editing flags in stage 6, or only show, confirm and the gate? | Q-A3 |
| N11 | `privacy` with stdout redirected: placeholders only, or refuse without a named flag? | Q-A3 |
| N12 | The passphrase is asked for on every command on Linux with no key store. Is that acceptable for version 1 of the command line? | Q-A3 with Q-A4 |
| N13 | Does `KeyringLocked` count as "no key store"? Where does the API key live when there is no key store? | Q-A4 |
| N14 | Playbook files: the size figures, reject or flag hidden characters, "why" notes on import, position ids, a BOM | Q-A2 |
| N15 | Should `check_playbook` report a non-finite limit instead of raising (a `core` change)? | Finding 9 |
| N16 | Events gain `review_id`, and cancel names a review (a system design 6.1 change) | Q-A1 |
| N17 | One pure Spec 6.3 transition table in `core` | Q-B2 |
| N18 | Shape of an incomplete cost total | Q-B6 |
| N19 | Does "Keep it" reset the last change or set protected-until? | Q-B1, Q-F2 |
| N20 | Compute doubts (`find_doubts`) in stage 6, or before stage 9? | Q-B9 |
| N21 | Is a `list` command in stage 6 scope? (The unknown-id message depends on it.) | Q-C6 |
| N22 | Does `DuplicateRecordError` map to exit 1 or exit 5? | Q-C6 |

## Places where project docs disagree

| Topic | One doc says | Another doc says | Recommended fix |
| --- | --- | --- | --- |
| When to settle "several reviews open at once" | System design 15.6: before stage 6 | Spec 13: before the shell stage | Split as in Q-A1 |
| Playbook file name | System design 6.2: `freelancer.json` | ux-copy 4.9 and the prototype: `.ctplaybook` | Use `.ctplaybook` (Q-A2) |
| `review --output` | System design 6.2: `report.pdf` | Architecture report: `report.md` (historical); report PDF is stage 11 | No flag in stage 6 (Q-D1) |
| Passphrase KDF | ADR 0006 Decision and the system design 5.2 drawing: Argon2id | ADR 0006 Options: "near-equal"; system design 5.2 text: "still open"; 15.6: only "if `cryptography` lacks Argon2id" | Argon2id; update all three (Q-A5) |
| Settings mid-run | Spec 6.2: changes apply from the next AI call | Constitution I13: load once at start-up | Snapshot read through a getter (Q-D3) |
| Fake store name | Testing strategy 4: `FakeReviewStore` | Code and system design: `InMemoryReviewStore` | Fix the doc (Q-D4) |
| What a "module" is | Testing strategy 12: every module has README, `tests/`, `samples/`, `__main__` | ADR 0004: `adapters` is one module; folder READMEs promise their own `__main__` | One clarifying line (Q-D5) |
| Imported playbook name | ux-copy 4.11: "(imported)" only for a duplicate name | Spec state list: "[name] (imported)" with no condition | Owner to pick one |
| Word count in errors | ux-copy 4.3: an exact count ("63,200 words") | The PDF reader counts page by page and stops at the limit | Say "more than" for PDFs (Q-C5) |
| Events | System design 6.1 events carry no review id | Spec 3 and 14.3: reviews run in the background, with tabs | Add `review_id` (Q-A1) |
| Cancel and terminate | ADR 0009: cancel, then terminate after a timeout | Several reviews in one engine: terminating stops all of them | Terminate on app close only (Q-A1) |

## Checks before starting

For the implementer. Each item is a check, not a design choice. Pushing a branch to run CI needs the owner's OK first. No paid AI run is needed or allowed in stage 6.

1. On both CI runners (Linux and Windows, Python 3.12): derive one key with `Argon2id(memory_cost=65536, iterations=3, lanes=4)` and time it; wrap and unwrap one 32-byte key with `aes_key_wrap`.
2. On both runners: open a `sqlcipher3` store with a raw 32-byte key; set and read back `temp_store=2`, `secure_delete`, `journal_size_limit=0`, WAL and `wal_checkpoint(TRUNCATE)`; confirm that `cipher_log_level = NONE` set before the key silences a wrong-key error on Windows too.
3. On both runners: test `locking_mode=EXCLUSIVE` with `sqlcipher3` in WAL mode. Check that a second open is refused, which error type it raises, and that the lock goes when the process is killed. If it fails, use a lock file held with an OS lock.
4. On the pinned Pydantic and Python 3.12: round-trip a request through `to_plain`, the stored JSON bytes and a strict `TypeAdapter` with the step map, covering `Decimal` as string, bytes as base64, `MappingProxyType` fields and `__type__` at every level. Assert that the hash matches.
5. Re-run on Python 3.12: `json` and Pydantic duplicate-key and NaN behaviour; `RecursionError` on deep nesting.
6. Add `sqlcipher3`, `keyring` and `pytest-socket` with `.venv/bin/uv add`, run `scripts/check_licences.py`, and confirm that it fails on `sqlcipher3` ("unknown") and `cffi` (`MIT-0`) until the owner-approved change lands. Read the LICENSE inside the wheel again and record its normalised hash.
7. Add the mypy override for `sqlcipher3`; confirm `keyring` needs none.
8. Under the default socket block, confirm that a real-keyring call gets the `fail` backend, and that the marked tests assert their backend class.
9. Trial the Linux CI keyring step (`gnome-keyring` under `dbus-run-session`) on a branch, after the owner's OK. Note whether the current `ubuntu-latest` image already has `gnome-keyring` or a session bus.
10. Check the Windows credential persistence setting and the 2,560-byte size test on `windows-2025`.
11. Before accepting the Q-C1 fix line: check on a test file that Word's "save a copy" turns pulled-in content into ordinary text.
12. Before accepting the page drafts: check that every `contrast_not_checked`, `pdf_form_fields` and `pdf_annotations` warning carries its page number.
13. Before accepting the `StorageCorruptError` words: check when a backup is made.
14. Add the copy-lint allow-list entry (or lint change) for a new command-line section in ux-copy, if Q-C0 is accepted.
15. Add `cli/samples/` so the planned architecture test can pass.

## Gaps

- **Nothing ran on Windows or on CI.** Every local test ran on the owner's Debian 13 PC with Python 3.13. CI runs Python 3.12 on Linux and Windows. Windows wheels were unpacked and read, not run.
- `locking_mode=EXCLUSIVE` was not tested with `sqlcipher3` at all. Q-A1's lock method rests on SQLite's documentation only.
- The Linux CI keyring step was never run. Its command comes from a 20.04 example seen only in a search snippet. One reported pitfall (a daemon blocking pytest) is a single user's guess, also seen only in a snippet ([Launchpad bug 2045997](https://bugs.launchpad.net/ubuntu/+source/vorta/+bug/2045997/comments/2)).
- No PyInstaller build was made. The keyring hook was read, not exercised. keyring issue #591 ("NoKeyringError on pyinstaller onefile") and the Debian hook files were seen only in search snippets.
- Whether `secure_delete` acts on WAL frames is still untested (carried over from ADR 0006).
- The Windows `sqlcipher3` `.pyd` was not checked for DLL imports. Static OpenSSL there is inferred from the version string.
- Whether OpenSSL 3.6.0 has a NOTICE file that Apache-2.0 would require passing on was not checked, nor the licence of other code in SQLCipher's amalgamation (SQLite itself is public domain).
- Argon2id timing on a modest Windows laptop was not measured. The "five times slower" margin is an assumption.
- The OpenRouter key length (about 70 to 80 characters) is an estimate. The size conclusion holds even at ten times that.
- RFC 8259, RFC 7493 (I-JSON), the TOML 1.0 spec, the PyYAML loader CVEs and OWASP's deserialisation sheet were not fetched, so this report does not cite them. The case against YAML does not need them.
- No peer command-line tool with a human confirmation step for personal data was found. The Q-A3 design draws on Terraform, git and clig.dev.
- How row numbers in the `privacy` list stay stable after a merge or a split is not worked out.
- Real desktop behaviour (GNOME, KDE, a window manager with no keyring daemon) was not tested. ADR 0006 already lists this.
- Q-F3 (owner tables) was not researched.
- The notes do not say which personal-data detector the stage 6 `review` wires for a real contract. Presidio arrives in stage 7, so stage 6 has only the code finders and a fake or empty detector. That limits what the stage 6 privacy list can show.
- Cost from OpenRouter for a failed or cut-off call is a stage 9 fact, not checked.

## Conclusion

The question list looked like 28 separate choices, but most of them follow from two decisions. The first: one engine owns the data folder. The second: the privacy check is a stored fact, not a prompt. Once those hold, the cost becomes a sum over stored records, Retry becomes Resume, "Pick a playbook" becomes an engine rule, and the privacy helper splits at the user's check. The rest is either a word draft or a doc correction. The owner's real work is the short set of choices where the docs give no answer: the exit code for "waiting for the user", the auto-delete lowering rule, Resume after a model change, and the licence exceptions.

The research also shifts where the risk sits. The cryptography is the safe part: every needed piece is already in the lock file and behaves as documented on Linux. The risk is in the edges around it: a test harness that quietly swaps the key store, a database library that prints to stderr, a credential that roams, and a JSON parser that keeps the second of two keys. Each is cheap to close once named, and each would be expensive to find after the first real contract went through the tool. That is why the "Checks before starting" list matters more than any single recommendation above.
