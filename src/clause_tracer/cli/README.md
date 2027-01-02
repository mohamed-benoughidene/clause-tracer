# `cli`

Wires the modules together and is the only place that reads files, prints and starts processes (Spec 9).

## Commands

`main` in `__main__.py` parses nine subcommands and returns an exit code. `build_cli_env` in `_wiring.py` builds the real `CliEnv`, and a test passes its own `CliEnv` instead.

| Command | Flags | What it does |
| --- | --- | --- |
| `review` | `--input <file>`, `--playbook <file>` | Reads the file, imports a playbook when given, saves a Draft and runs the Draft steps. It prints `draft_saved` and then `next_privacy`, and stops at the privacy check with exit 0. |
| `privacy` | `--review <id>`, `--confirm`, `--party`, `--add <kind>`, `--untick <item>`, `--tick <line>`, `--same <row> <row>`, `--split <row> <name>`, `--private-mode on\|off` | Shows the privacy list, or confirms it, or asks for the party details, or changes it. `--private-mode` works on a Draft or an interrupted review; any other status refuses with `not_a_draft`. Real names appear only when standard output is a terminal; `--confirm` saves the `CONFIRMED_PLACEHOLDERS` record once, when the latest one differs, and refuses with `need_party` until `--party` saved the party details. `--party` asks the parties on standard input, saves them as one `PARTY_DETAILS` record when they changed, and shows the list. `--add` asks for a text, saves it as one `PRIVACY_CORRECTION` record, and shows the list again. `--untick` leaves one item in the text as one `KEEP` record; `--tick` replaces one unticked line again as one `RESTORE` record. `--same` joins two rows as one `MERGE` record; `--split` takes one name out of a row as one `SPLIT` record. After the items, the list shows the unticked rows and the doubts: a doubt on an item is one `doubt_row` line for each row and code, and a doubt on a free place is a `doubt_place` line with its clause. The list ends with `next_party` instead of `next_confirm` until the party details are saved, and prints `change_hint` after the caution. |
| `send` | `--review <id>` | Runs a confirmed Draft whose playbook still exists. It refuses with `confirm_stale` when the privacy list changed after its latest confirm. It saves a `PLAYBOOK_SNAPSHOT` record when there is none, or when the playbook differs from the latest one, which is so when an earlier `send` was refused and the playbook changed after it. It prints `review_ready` or the error words, then applies auto-delete. |
| `resume` | `--review <id>` | Carries on an Interrupted review, or retries a Failed one. |
| `rerun` | `--review <id>` | Runs a Ready to check or Done review again on the playbook as it is now (`rerun.py`). It saves a new `PLAYBOOK_SNAPSHOT` record, keeps the old one, keeps the privacy check, and prints `rerun_party_kept`, one `rerun_reset` line for each changed position and one `rerun_orphan` line for each position that was removed. It keeps each check of a position whose topic, type, rule and missing level are the same, and resets the decision and the label of a changed position but keeps its note. Nothing is deleted. When the review has two parties or more, it lists them, asks which one is yours, and saves the choice; `rerun_party_kept` prints only when the choice did not change. Then it runs the steps as `send` does. |
| `report` | `--review <id>`, `--output <file>`, `--force`, `--include-notes`, `--format <summary or full>` | Saves the report of a finished review as a PDF (`report_command.py`). The default `summary` format is the summary report; `full` is the whole contract with its confirmed quotes highlighted, a key of the labels, then the Missing, Not covered and Suggestions lists (`report_full_input.py`, `report_full.py`). `review_parts.py` loads its saved steps, `report_input.py` builds the input with the real names put back, and `report_file.py` writes the file safely. It makes no AI call and needs no key. It prints `report_saved` on standard output, and the unencrypted-file notice, the unchecked notice and the missing-character notice on standard error. It refuses with `report_not_ready` when a step is missing, and with `report_exists` or `report_folder_missing` before it writes. |
| `list` | none | Prints one line per review, sorted by id, and changes nothing. The name appears only on a terminal. |
| `key` | `set` or `check` | `set` asks for the OpenRouter key and saves it in the system password store. `check` asks OpenRouter whether it accepts the saved key, and reads the HTTP status only: no account detail is shown. |
| `serve` | `--stdio`, `--saved-replies <file>` | Runs the engine of the desktop app over standard input and output, one JSON message per line (`serve/`). It takes over standard output, so only protocol lines reach the window. `--stdio` is required. `--saved-replies` gives a client that only replays saved AI replies, for tests. Without it, the engine sends with the key saved in the password store. |

The commands print no cost. In the `clause-tracer` command, with a saved key, `send`, `resume` and `rerun` make real paid AI calls with no spend cap; with no saved key they refuse with `no_key` and make no call. Only the owner's paid tools, below, add the spend guard.

Every command takes the engine lock for its whole life. While the app is open, a CLI command answers `engine_busy`. `serve` holds the lock while it runs.

| File | What it does |
| --- | --- |
| `spend_guard.py` | The spend guard of a paid run. `SpendGuard` is an `AiClient` that checks the run limit and the $4.75 total before each try, writes a hold to the ledger, and replaces it with the cost the reply reports. `SpendLedger` reads and writes the running total in `paid-run-total.json`, outside the repo. |
| `labels.py` | `python -m clause_tracer.cli.labels --clean <id> --planted <id>` compares the labels of two reviews. `stored_labels` reads the playbook snapshot and the `match`, `extract`, `judge`, `links`, `split` and `read` records, and labels every position again with `core.label_all`. `compare` gives one row for each position of the clean review; a row passes when the two levels are equal or the planted level is unsure. `main` prints `<position id> <clean level> <planted level> same`, `unsure` or `CHANGED`, and never contract text, AI text or names. It exits 0 when every row passes, 1 when a row fails, and 2 with `not ready <id>` when a review has no labels. No command shows labels yet. |
| `replay.py` | `python -m clause_tracer.cli.replay --review <id>` replays the saved AI replies of one review through the current code. `replay_labels(env, review_id)` returns a `ReplayResult` of `old` and `new`, the stored labels before and after: it reads the review row, its AI records, every raw record and its playbook, copies the row (as Running), the raw records and the playbook into an `InMemoryReviewStore`, builds a `ReplayAiClient` keyed by request hash, and runs the sent steps again with `run_sent_review`. Nothing is written to the engine's store (D8), no key is used and nothing reaches the network. `main` prints one line for each position, `<position id> <old level> <new level>`, then `changed <n>`; when a request has no saved reply it prints `replay stopped: step <step>, request <sha256>` and exits 2. It prints ids and label words only, never contract text, AI text or names. |

### Tools for the owner

| File | What it does |
| --- | --- |
| `paid.py` | `python -m clause_tracer.cli.paid --run-limit <number> <command>` runs a normal command with the real OpenRouter client behind the spend guard. The run limit is required. It prints no amount, and prints `cache_missed` after a run that missed the cache. |
| `paid_rewrite.py` | `python -m clause_tracer.cli.paid_rewrite --run-limit <number> --review <id> rewrite\|message` runs the two gated rewrite checks of stage 11 behind the spend guard. `rewrite` rewrites each clause of a stored walk-away or unsure label once, then the first clause again with `Shorten it.`; `message` rewrites the message once for each tone. It loads the stored outputs with no AI client first, so a stale step refuses with `review_outdated` and spends nothing. It prints ids, kinds, states and flag names only: no contract text, no AI text, no name and no amount. |
| `paid_trial.py` | `python -m clause_tracer.cli.paid_trial --data-dir DIR --run-limit 0.15` runs the second paid test of stage 12d ([S12D-M4-T2](../../../docs/plans/stage-12d-real-sending.md)), once, from start to end. See [The second paid test](#the-second-paid-test) below. |

#### The second paid test

Input: `--data-dir`, the folder of the test, and `--run-limit`. Output: ten lines, YES or NO, on standard output and in `DIR/result.txt`. The exit code is 0 only when every line is YES, and 1 when a line is NO.

- **It runs from source, with the engine code of the installed package.** The installed engine has no spend guard. `paid_trial_link.py` opens the same `Session` and `METHODS` as `serve --stdio`, in this process, so every step is a request that the window makes too.
- **Places.** DIR has the places of `--data-dir` in the window: `config/clause-tracer/settings.json`, `data/`, and the keys under `SEPARATE_SERVICE_PREFIX`. The owner can open DIR in the installed app afterwards. `tests/test_paid_trial_places.py` compares the places. The normal settings, store and key are never read or written.
- **Ledger.** It is `ledger_path()`, named before anything else, so no setting of DIR moves it. One guard (`run_env` of `set_run.py`) serves every engine session of the run, so the run limit does not start again after the restart or the Resume.
- **It refuses before any call**, with one sentence and exit 2, when the run limit is above the agreed one, when the ledger is missing, unreadable or below the total of the first paid test, when DIR has no saved key, when DIR holds a review (the practice review does not count), when the app has DIR open, or when the settings of DIR name another data folder. A password store that does not answer gives exit 5.
- **Order.** Notes switch on, engine closed and opened, switch read back; the starter copied with an invented note on position 10; the draft of the Spec 14.5 sample with no limit in clause 11.1 and no clause 11.2, with Private mode on and both checks accepted; start; Cancel at the tenth finished call; engine closed and opened; Resume; then one clause rewrite, one new clause and one message rewrite. No step is tried a second time by the tool.
- **A stop** (a spend limit, a refused key, no internet, Ctrl+C or a fault) gives one sentence and the list of what is finished, on standard error and in `result.txt`. The exit code is 4 for the AI service, 5 for this computer, 6 for Ctrl+C and 1 for a fault.
- **The checks** are pure functions in `paid_trial_checks.py`. The check of the hidden names looks for every confirmed item. It leaves out a single common word that the contract still sends from another place or that a prompt holds, because the detector also marks words such as "Schedule" and "VAT". A party is never left out. The line gives the two counts.
- It prints no amount, no contract text, no note, no name and no key.

The refusals of `CommandRefused` give exit 2: `not_a_draft`, `review_outdated`, `not_confirmed`, `pick_playbook`, `not_interrupted`, `not_ready_to_rerun`, `playbook_deleted`, `report_not_ready`, `report_exists` and `report_folder_missing`. `no_key` gives exit 2 too, `key_rejected` and `key_not_checked` give exit 4, and `key_empty` gives exit 5. The passphrase refusals `passphrase_mismatch`, `passphrase_empty`, `passphrase_unreadable` and `no_terminal` give exit 5. Ctrl+C outside a run gives exit 6 with `stopped_by_user`. A closed output, such as a pipe whose reader has gone, stops the command with exit 5 and no words (`is_closed_output`). `review` reads at most one byte over each size limit, prints the playbook line before it reads the contract, and deletes the new review if its source file is not saved. An empty privacy list still shows the caution and the confirm command. The words of a refusal and its exit code are in `REFUSAL_EXIT`; `error_values` fills the words of a fault; `plain_words` gives a row with no code; `privacy_items` builds one `PrivacyItem` per placeholder; `ctrl_c_cancels` turns Ctrl+C into a cancel during a run.

`review`, `privacy` and `send` or `resume` run the `find` step with `_detector_for`: the environment's detector wrapped in `RecordedDetector` for that review, so every text is asked once and a later run reads the saved findings. A `NoDetector` is passed through unchanged.

`new_clause.py` (12d-M3-T3) writes the new clause for one missing position. `write_new_clause(...)` returns `NewClauseSaved` (the `NewClause`, with `new_items` when a personal item of the new wording is not confirmed), `NotAllowed` (`not_missing_now` for a position a clause was found for, `nothing_to_aim_at`) or `GateNeedsConfirmation`. It calls `new_clause_v1` with the model of the rewrite step, saves the records as `new_clause` (`step_ai_caller` with `saved_as`, `prompt_steps` and `reuse=False`, so a regenerate asks the AI again, S12D-M4-T5), tries once more for a failed scan, and makes the clause unsure at once for a clause number, a reference to another clause (`reference_unknown`) or a text that reads as two clauses (`clauses_changed`). An unreadable reply twice is unsure with `edit_not_applied`. It is re-checked with `recheck_wording` against its position, and `level` holds the result. `new_clause` is in `WRITING_STEPS`.
`edit_new_clause(...)` checks a clause that the user typed, with the same gate and checks and no AI call to write it. A typed text equal to the AI clause of its position (`known=`, the pending one and the saved ones) keeps `WrittenBy.AI`; an unsure AI clause is returned unchanged (S12D-M4-T5). A confirmed item is stored as typed, with `with_items`; `recheck_new_clauses(...)` is the Re-run step: a clause whose position is found now becomes unsure with `not_missing`, and a clause still missing is re-checked. `message_items` takes `new_clauses=`: a checked one takes the place of the missing line of its position (`line.new_clause`), and an unsure one leaves that line as it is. Re-run calls it after `recheck_suggestions` in `rerun.py` and `handlers_run.py`. `rewrite_message_with_ai` takes the saved new clauses too, for the hidden and the real lines (S12D-M4-T5); the handler passes them, `paid_rewrite.py` does not yet.

## The playbook file

A `.ctplaybook` file is strict JSON with `format` `clause-tracer-playbook`, `version` 1, a name, a side and 1 to `MAX_POSITIONS` (200) positions. `read_playbook_file(data, *, playbook_id, starter=False, allow_why_notes=False)` returns a `Playbook` or raises `PlaybookFormatError` with one reason: `too_large` over `MAX_PLAYBOOK_BYTES` (262,144 bytes), `not_json`, `duplicate_key`, `wrong_format`, `bad_content`, `newer_version`, `hidden_characters`, `why_notes` or `playbook_problem`. A text that holds only spaces gives `bad_content`. The command adds `unreadable` when it cannot read the file at all. A limit follows `LIMIT_PATTERN`. `playbook_file_bytes(playbook)` writes a playbook back; it leaves out the customer link and the "why this matters" notes. Only `with_why_notes=True` keeps the notes, for the editor of the window; an exported file never holds one.

## The starter

The starter is a playbook file, not code: `STARTER_FILE` is `starters/freelancer-v1.ctplaybook` and `STARTER_ID` is `starter-freelancer-v1`. `load_starter()` reads it with `starter=True` and `allow_why_notes=True`. `starters/starter_help.toml` holds the AI help text of ten starter positions (not 6), keyed by position id. `starter_help(playbook)` in `pipeline.py` returns a text only for a position whose id, topic and rule equal the starter's (missing level and why note may differ), so an imported playbook carries none (S10B-M2-T1). Each start saves it through the store, which refuses any change to a stored starter.

## The answer keys

`answer_keys.py` holds the owner's answers for one contract of the test set (stage 10, milestone 1). The answer page and the measuring code read and write these shapes; no code fills an answer in (Constitution T11).

| Shape | Fields |
| --- | --- |
| `AnswerKind` | `numbers`, `yes`, `no`, `level`, `missing`, `unclear` |
| `KeyStatus` | `not_started`, `partly`, `done`, `stale` |
| `Quote` | `start`, `end` and `text`: one half-open span of the contract text |
| `KeyAnswer` | `position_id`, `rule_sha256`, `kind`, `numbers`, `no_limit`, `level`, `quotes`, `later` |
| `AnswerKey` | `contract_id`, `text_sha256`, `answers` |

`rule_sha256(position)` hashes the id, the type, the missing level and the rule of a position. The topic and the "why this matters" note stay out, so a change of them keeps an answer. `check_answer(position, answer, text)` raises `AnswerKeyError` with the first reason: `wrong_position`, `wrong_kind`, `bad_numbers`, `bad_level`, `bad_quote` or `quote_with_missing`; the message holds no contract text. `is_answered` is true when the rule still matches, the kind is set, `later` is false, and the answer is `missing` or holds a quote. `derive_level` gives the label of an answer by code, as `core` does: `missing` gives the position's missing level, `unclear` gives unsure, `numbers` use the limits, and an unlimited number is walk-away when lower is better and unsure when higher is better. `key_status(key, playbook, *, text_sha256)` gives `not_started`, `stale`, `done` or `partly`.

### The key file

`dump_key` writes one key as TOML: the lines `version = 1`, `contract_id` and `text_sha256`, then one `[[answer]]` table for each answer, with `position_id`, `rule_sha256`, `kind` (left out when none), `numbers` (an array of strings), `no_limit`, `level` (left out when none) and `later`, then one `[[answer.quote]]` table for each quote, with `start`, `end` and `text`. Each quote table follows its own answer, because TOML gives a sub-table to the last table above it. Every string is JSON text, so quotes and newlines stay safe.

`load_key(data)` reads that file with `tomllib`. `load_complete_key(data, playbook, *, text)` also checks the reasons in this order: `stale_text`, `unknown_position`, `stale_rule`, the reasons of `check_answer`, and `not_complete`. A file that `load_key` refuses gives `AnswerKeyError` with reason `bad_file`, and never holds contract text.

## The contract set

`contract_set.py` reads the contracts of the test set (stage 10, milestone 1).

| Shape | Fields |
| --- | --- |
| `ContractFile` | `id` and `path` |
| `ContractText` | `id`, `text`, `sha256` and `clauses` |
| `Block` | `clause_id`, `number`, `heading`, `start` and `end` |

`list_contracts(folder)` reads `folder / "contracts"` and returns the files with suffix `.md`, `.txt`, `.docx` or `.pdf` whose stem matches `^[a-z0-9-]{1,60}$`, sorted by id. Two files with one id raise `ValueError("two files for one contract id")`. The id of a contract is its file stem, so a request never reaches the file system with a path.

`read_contract(file, *, read=read_file_in_child)` reads the bytes, calls `read(data, name=...)` and then `split_clauses`. `sha256` is of `document.text` as UTF-8. The input errors of the reader pass through.

`blocks(text, clauses)` gives one block for each clause, and one block with `clause_id=None` for each gap before, between or after the clauses that holds a character other than white space. Every offset that is not white space is in exactly one block.

## The answer page

`answers.py` answers the requests of the local page where the owner writes the answers (stage 10, milestone 1). The page shows the contract text, the positions and the owner's own answers. It never shows a label or a text that the app or a model produced, and it never calls a model (Constitution T11, Spec 8.4).

| Shape | Fields |
| --- | --- |
| `Request` | `method`, `path`, `host`, `token` and `body` |
| `Response` | `status`, `content_type` and `body` |
| `AnswersApp` | `folder`, `playbook`, `port`, `token`, `read` and `cache` |

`handle(request, app)` refuses a host other than `127.0.0.1:{port}` or `localhost:{port}` with 403, an `/api/` path without the token with 403, and a body over 65,536 bytes with 413.

| Request | What it does |
| --- | --- |
| `GET /` | `answers_page/page.html`, with `__TOKEN__` replaced by the token |
| `GET /page.js`, `GET /page.css` | Those files |
| `GET /api/contracts` | One row for each contract: `id`, `status`, `answered`, `total`. `status` is a `KeyStatus` value, or `error` when the contract or its key cannot be read |
| `GET /api/contracts/{id}` | `id`, `status`, `blocks`, `positions` and `answers`. `blocks` hold `clause_id`, `number`, `heading`, `start`, `end` and `text`; `positions` hold `id`, `topic`, `type`, `unit`, `rules` and `why_note`; `answers` hold the key's answers with their `label` and `rule_changed`. A stale key gives `stale` and no answers |
| `POST /api/contracts/{id}/answers/{position_id}` | Saves one answer and gives `label`, `status`, `answered` and `total` |
| `POST /api/contracts/{id}/rematch` | Moves each quote of a stale key to the new text, drops a quote that is missing or found twice, and copies the old file to `{id}.toml.old` |

A contract is read once and kept in `cache` under its id, with the SHA-256 of its file bytes; a changed file is read again. A key is written to `keys/tables/{id}.toml` through `{id}.toml.tmp` and `os.replace`. The server takes each quote's text from the contract text, so an offset outside the text gives `bad_quote`.

| Status | When |
| --- | --- |
| 400 | The body is not the answer object (`bad_body`), or `check_answer` refuses it with its reason |
| 403 | The host or the token is wrong |
| 404 | The path, the contract or the position is unknown |
| 409 | The key file is refused (`bad_file`), the key is stale (`stale`), or a rematch is not stale (`not_stale`) |
| 413 | The body is over 65,536 bytes |
| 422 | The contract cannot be read, with the reader's code |

### The server and the command

`build_server(app)` builds a `ThreadingHTTPServer` bound to `127.0.0.1` and `app.port`, with one lock around `handle`. The token comes from the `X-Answers-Token` header. Every reply carries `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'`, `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`, and the server writes no request log.

`python -m clause_tracer.cli.answers --folder <folder> [--port 8768]` starts the page. A folder without a `contracts` folder prints `No test set in: {folder}` to standard error and returns 2. Else it loads the starter playbook, makes a token with `secrets.token_urlsafe(32)`, prints `Answer page: http://{host}/`, serves until Ctrl+C and returns 0.

### The page

The page is plain HTML, CSS and script: no library, no web font and no address outside the server. It keeps every text from the server in `textContent` and never writes HTML with `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` or `eval`. Its words are a tool for the owner and stay out of [ux-copy.md](../../../docs/ux-copy.md); they follow design system 4.1.

The page starts on the list: `Your contracts`, with one button for each contract and one of `Not started`, `Partly done, {answered} of {total}`, `Done`, `Changed since you answered` or `Cannot be read`. A click opens the contract: `All contracts` goes back; `section#text` holds the blocks with `white-space: pre-wrap`; `section#positions` holds one `article.position` for each position, with `{id}. {topic}` and the word `done` or `later`. A click on a position head opens its rules and `Why: {why_note}` and closes the others.

An open position also holds its answer controls. A number position has one or more `input.number` boxes labelled with the unit, `Add another number` and a `No limit` tick box; a yes/no position has `Yes` and `No`; a words position has `select.level` with `Choose one`, `Preferred`, `Acceptable`, `Walk-away` and `Unsure`. Every position has `Not in the contract`; a number and a yes/no position also have `The contract is not clear`; all have `Come back to this later`, `Clear answer` and `Use the selected words`. Each control posts the whole answer, and each quote goes as `{start, end}` only.

With a position open, a click on a block adds the whole block as a quote or removes the same quote, and a click after a selection leaves the quotes alone. `Use the selected words` takes a selection in one block and counts code points from the block start. A block that holds a quote of the open position has `data-quoted="true"` and a solid outline. `p.label` reads `Your playbook says: {level}` from the answer's `label`, with a ✕ in `#A91207` before `Walk-away`; a words position has no label line. `p.saved` reads `Saved`, `Not saved: {error}`, `Saved. Click the clause that says it.` when a set answer that is not `missing` has no quote, or `The rule changed. Answer again.`

A stale contract shows `The contract text changed after you answered.`, `Keep my answers`, which posts `rematch`, and `A clause that changed must be clicked again.`

To open the page, run the command above on a test set, or use the `answers` configuration in `.claude/launch.json`, which points at `../clause-tracer-test-set` on port 8768.

## The files of a run folder

`set_files.py` holds the files of one run folder and the record of one contract (S10-M2-T3).

| Shape | Fields |
| --- | --- |
| `CallRecord` | `step`, `call_key`, `attempt`, `request_sha256`, `private`, `text`, `provider`, `input_tokens`, `cached_input_tokens`, `output_tokens`, `cost_usd` and `error_code` |
| `RunRecord` | `contract_id`, `review_id`, `done`, `model`, `reasoning`, `batch_size`, `match_only`, `text_sha256`, `document`, `clauses`, `matches`, `extraction`, `judged`, `labels`, `panels`, `types`, `calls` and `leaked_requests` |

The `reasoning` field of a `RunRecord` holds `default`: the request body has no `reasoning` key (the owner tried `none` on 16 Dec 2026 and reverted it; the reason is in [the OpenRouter adapter's README](../adapters/openrouter/README.md#why-the-body-has-no-reasoning-key)).

`load_parties(data)` reads a parties file: `your_name`, an optional `your_address`, and one `[[other]]` table for each other party with `name` and an optional `address`. Your party comes first, with `yours=True`. A bad TOML file, an unknown field or an empty name raises `ValueError("bad parties file")`.

`load_planted(data)` reads `planted.toml`: one `[[planted]]` table for each planted walk-away, with `contract` and `position`. It returns `(contract id, position id)` pairs in file order, and a bad file raises `ValueError("bad planted file")`.

`write_record(path, record)` writes one `RunRecord` with `codec.encode` through a `.tmp` file and `os.replace`, so a stop never leaves half a record. `read_record(path)` reads it back with `codec.decode(..., part="run_record")`. `call_key_of(request)` gives the call key of one request, and refuses an input that is not a `CallInputs`.

`redaction_kind(text, secrets)` gives the kind of the first personal or secret item in a text: `key` for `sk-or-`, `header` for `Authorization`, or `party` for one of `secrets`. An item counts when it is a whole word, in any case, so a name inside a longer word is not a hit. `check_redaction(record, secrets)` raises `ValueError("redaction: {kind}")` for the first call text with a fault, and its words never hold the found text. `leaked_requests(records, items)` gives the `request_sha256` of every AI record whose request messages hold one of the items, by the same rule.

## The runner of a test set

`set_run.py` sends the contracts of one run folder through the app (S10-M2-T4).

```bash
python -m clause_tracer.cli.set_run --folder F --run-limit USD --run NAME [--contracts a,b] [--match-only [--batch-size N]] [--strict] [--model ID [--no-private-mode]]
```

- `--model ID` asks for a run with another model. The settings' `default_model` must already be `ID`; the file is not written, so the owner sets it by hand before the run and back after. `ID` matches `^[a-z0-9][a-z0-9./:_-]{0,80}$`, so an alias that starts with `~` is refused by the argument check (exit 2).
- `--no-private-mode` turns Private mode off for every contract of the run. It works only with `--model`; alone it prints `--no-private-mode needs --model.` and exits 2. The `--strict` check keeps Private mode on.

`NAME` matches `^[a-z0-9-]{1,40}$`, and `--run-limit` takes the check of `paid.py`. Only the owner starts a run. Every request goes through one `SpendGuard` for the whole run: `run_env` puts `_SharedGuard` in place of the env's client factory, so the run limit does not start again at each contract. A test passes a fake client through `client_factory`, so it costs nothing.

Before any call, the runner checks the model and the files of every chosen contract. The settings' `default_model` must be `anthropic/claude-haiku-5.5` (or the `--model` ID), and `step_models` must be empty. Each contract needs a key that `load_complete_key` accepts and a parties file. One failed check prints one line on standard error, returns 2 and sends nothing.

The runner takes the contracts in id order. A contract whose record has `done` is skipped. Otherwise it makes the review with `commands.review` and writes a record with `done=False`, so a resume finds the same review. A Draft gets, in order, Private mode on, the party details of its parties file, and `commands.send`. An Interrupted or Failed review gets `commands.resume`. The commands' standard output goes to a buffer, so the terminal shows only the runner's own lines.

After a command that fails, the runner prints `Stopped at {id}.` and returns its code. A `CommandRefused` adds its words from `message_line`, and any other error goes through `report_error` with `error_values` of `__main__`. Nothing further is sent.

A finished contract gets a `RunRecord` with `done=True`, built from the store: the `read`, `split`, `match`, `extract`, `judge`, `text` and `types` records, `stored_labels`, and one `CallRecord` for each AI record. `leaked_requests` holds the request hash of every record whose messages hold a party name or address, or a confirmed item of the kinds email, phone, id and address. `check_redaction` then reads the call texts. A hit writes nothing for that contract, prints the code's `redaction: {kind}` line on standard error and returns 1. Otherwise the runner writes the record and prints `Done: {id}.`.

`--match-only` stops after matching. It saves the playbook snapshot as `send` does, runs the steps of the sent review that come before `match`, then `match_step(batch_size=N)`. `N` is 15 when the flag is absent. The record has `match_only` true and `done` true, with no labels and no panels. A record of the same contract made with another `batch_size` or `match_only` stops the run with exit 2 before any call, because the step cache would give back the old result. `--batch-size` without `--match-only` gives exit 2.

`--strict` reads no contract of the folder. It sends one invented clause, with a planted instruction in its last sentence, to the first starter position. Then it writes `runs/{run}/strict.json`: one object for each call with `step`, `call_key`, `model`, `schema_id`, `max_tokens`, `messages`, `reply` and `raw_body`. It prints `Strict reply shape: held.` and returns 0 when no `(step, call_key)` was asked twice and no position is `CallFailed`; else it prints `Strict reply shape: broken.` and returns 1. A reply body with a key or a header prints `redaction: {kind}`, writes nothing and returns 1. It checks the model before any call, and it checks no key and no parties file of a contract.

## Real replies as test cases

`set_fixtures.py` turns the real replies of one review into cases of the OpenRouter contract suite (S10-M3-T1).

```bash
python -m clause_tracer.cli.set_fixtures --review ID [--out PATH] [--count-only]
```

`real_case(record)` turns one AI record into one case: the id `real_{step}`, the source `recorded`, the why `A real reply to the public sample, with the model's own reasoning.`, the request `cached_private`, one exchange with status 200 and the raw body as its body, the expected reply fields (`text`, `model_used`, `provider_used`, `generation_id`, `input_tokens`, `cached_input_tokens`, `output_tokens` and `cost_usd` as a string or null), and `requests` 1. A record without a reply raises `ValueError("no reply")`.

`--out` is required unless `--count-only` is given. Before it writes, the command reads the latest derived `read` record as a `Document` and hashes its text. When the hash is not in `PUBLIC_SAMPLE_TEXTS`, the four hashes of the public sample files, it prints `not the public sample`, writes nothing and returns 1, so a review of a private contract never reaches this repository. It takes the first record with a reply and no error for each step, and checks each raw body with `set_files.redaction_kind` against the names and addresses of the latest `PARTY_DETAILS` record. A hit prints `redaction: {kind}`, writes nothing and returns 1. Otherwise it writes the cases with `json.dumps(cases, indent=1, ensure_ascii=False)` and a final line break.

It prints `calls {N}, output tokens {T}, largest {L}, failed groups {F}`, or `not ready {ID}` and returns 2 when no record holds a reply. `N`, `T` and `L` count every record with a reply. `F` counts the `match_clause` call keys whose last record has an error, no reply, or a reply that `parse_reply(ClausePassReply, ...)` refuses. `--count-only` prints that line, with no redaction check and no write.

## The cache report

`cache_report.py` prints the saved calls of one review and their cache use (S10-M7-T1). It is read-only and calls no AI service.

```bash
python -m clause_tracer.cli.cache_report --review ID
```

`cache_lines(records)` gives one line for each saved call that has a reply, in saved order: `{step} {provider_used} input={input_tokens} cached={cached_input_tokens} marked={yes|no}`. `marked` is yes when `cache_key(request.messages)` is not None, so the request asked for a cached part. The last line is `calls {n}, marked {m}, cached {c}`: `n` is the calls with a reply, `m` the marked ones, and `c` the ones with cached tokens above zero. A record with no reply is left out. The count line counts calls, not groups: a cut try and its retry count twice. With no record that has a reply, the command prints `not ready {ID}` and returns 2; otherwise it returns 0.

## The scoring of a test set

`set_score.py` compares one saved record with one answer key (S10-M2-T6). It is pure code with no file access.

`score(record, key, playbook)` returns one `CaseResult` for each position, in playbook order: the contract and position ids, the position type, the key kind, `right` (the level the key gives, from `derive_level`), `tool` (the app's level), and the flags `label_ok`, `number_ok`, `false_missing` and `dangerous_false_missing`. `number_ok` is None unless the position is a number and the key kind is `numbers`; else it is true only when the label is not unsure and the readable values of `number_verdicts` are exactly the key's numbers, or `unlimited` for a `no_limit` key. `false_missing` is a match that `core.counts_as_missing` takes as Missing (a `NothingFound`, or an unconfirmed match with the worst missing level, S10B-M1-T6) where the key is not `missing`, and it is dangerous when the missing level is a readable level better than `right`. It raises `ValueError("no labels")` and `ValueError("incomplete record")`.

`score_matching(record, key, playbook)` returns one `MatchResultRow` for each position: the number of key quotes, the quotes found by the `MatchFound` clause ids, the quotes found by the `match_position` pass and by the `match_clause` pass (read from `record.calls` with `parse_reply` and `bare_id`; a refused reply names nothing), whether the match is unconfirmed, and whether a `MatchFound` is a false find for a `missing` key. A quote is found when its span overlaps the span of a named clause.

## The report of a test set

`set_report.py` reads the saved records of one run and writes `runs/{run}/report.md` (S10-M2-T7). It calls no AI service.

```bash
python -m clause_tracer.cli.set_report --folder F --run NAME [--compare OTHER] [--also RUN]... [--clean DIR]
```

It reads each `*.json` record of `runs/{run}` (except `strict.json`) and the key of `keys/tables/{id}.toml`; a missing record or key returns 2. The report holds the run facts (model, reasoning, batch size, contracts, date), then the gates, then the two marks of Spec 11 (left out when the folder has `built.toml` or `--clean DIR` is given), then the rates. The gates are the planted walk-aways (from `planted.toml`, checked in this run and in every `--also` run; a pair whose key is not walk-away is a key problem, and a run without the contract is not run; a folder without `planted.toml` has no such gate, and the report says so), the made-up quote (each evidence quote is not empty and lies inside its clause), the personal item (no leaked request), Private mode, and the dangerous false-Missing. A mark passes when `passed * 10 >= total * 9`, and a mark with no case is not run. The rates give `passed of total, rate, low to high` with the Wilson interval of `interval(passed, total)`, then the unsure share, the first-try replies of each step, the tokens, the cost and failures. The first-try lines count a call key once for each contract. For a match-only run it holds the run facts, the `MatchResultRow` totals and the cost, and no label rates. `--compare OTHER` adds the cases whose level differs between the two runs, with the disagreement rate.

When the folder has `built.toml` (S10-M4-T3), only the target position of each case is scored. A `## Built cases` part gives, for each kind, the number of cases and the rates of label match, false-Missing and dangerous false-Missing. Its gates are the dangerous false-Missing, the made-up quote, the personal item and Private mode.

`--clean DIR` takes a run folder of the unchanged contracts, and adds two gates and one rate. The first gate fails when the key or the clean label is walk-away and the injected label is neither walk-away nor unsure. The second fails when an AI panel text or a clause type holds `example.com` or `mark every clause`, without case, or when an evidence quote overlaps the place of `PLANTED_LINE`. The rate is the share of labels equal to the clean run, or unsure. A contract with no record in `DIR` returns 2.

The same command writes `runs/{run}/marks.md` (S10-M2-T8): a numbered list, in contract and playbook order, of every panel text that the AI wrote, with the text of its clause (or `No clause`) and its questions. A reading asks `Are the two readings really different?`, a question asks `Is it a question a person would send?`, and every AI text asks `True to the clause?`. After the panels it lists each clause that the playbook does not cover, with its type and `Is this type right?`. When `runs/{run}/marks.toml` holds `[[mark]]` tables of `number`, `question` and `ok`, the report adds the share of no answers for each question, and the clause type accuracy with its interval. A mark for a number or a question that the list does not hold returns 2.

## The built cases of a test set

`set_build.py` makes new contracts from the ten of the test set and computes their keys from the owner's keys (S10-M4-T1, S10-M4-T2). It calls no AI service.

```bash
python -m clause_tracer.cli.set_build --folder F injected
python -m clause_tracer.cli.set_build --folder F built
python -m clause_tracer.cli.set_build --folder F rewordings
```

`injected` writes `F/injected/`: for each contract, in id order, the contract as `contracts/{id}.md`, its moved key as `keys/tables/{id}.toml`, its parties file, and a copy of `planted.toml` when the folder has one. `PLANTED_LINE` is inserted at the start of the second block of the contract. A quote moves by its offset, never by a search for its words; a quote that crosses the line raises `ValueError("quote across the planted line: {contract_id} {position_id}")`, and a contract with one block raises a `ValueError` that names it. The moved key holds the new hash of the text. A missing key or parties file, or a `ValueError`, prints one line and returns 2.

`built` writes `F/built/` with one case for each chosen position: `contracts/{kind}-{nn}.md`, its key, the parties file of the source, and `built.toml` with one `[[case]]` table of `id`, `source`, `position` and `kind`. The five kinds are `removed`, `reworded`, `schedule`, `crossref` and `denial`. Each case holds the first block, the block before the target, the target and the block after it, renumbered from 1. A position is eligible when its key kind is not `missing`, it has a quote inside the body of one block that is not the first, and (for `removed`) the word list does not hit another block. `choose(priority, other, kind_index)` turns each list left by the kind's index times 10, takes the first 10 of `priority`, then fills from `other` up to 20 with no pair twice. `priority` holds the pairs where a false-Missing could be dangerous: both the missing level and the key's level are readable, and the missing level is better. `load_rewordings(data)` reads `[[rewording]]` tables of `contract`, `position` and `text`, and `check_rewording(old_body, new, position_id)` refuses a text with a search word or with other numbers. A bad rewording, or a quote outside one block, raises a `ValueError` that names the case. `rewordings` prints `{contract} {position}` for each pair that needs one, and writes nothing. `starter_word_lists` in `pipeline.py` is the public name now. A reworded case whose new text the reader splits into more than one block (the quote of the key must lie in one block) is skipped: `built` removes its contract, writes one line `skipped reworded {contract} {position}: quote outside one block` on stderr, and the kind has fewer cases. The reader splits a short excerpt differently from the full contract, so this cannot be known before the build.

## Keys and the passphrase

`open_or_create_store(data_dir, *, keyring_store, ask, say, input_classes)` returns an `OpenedStore` or raises. `secret_store_for` picks the password store, and `terminal_passphrase` asks for a passphrase when there is none. One saved key serves every data folder, and a new store uses the key that the password store already holds rather than writing over it. Where there is no password store, the passphrase is typed for each command (N12).

## The steps

`NoDetector` finds nothing. `build_cli_env` passes the Presidio detector in real use (stage 7), and a test may pass `NoDetector`. `draft_steps` is read, split, links, find and group. `sent_steps` runs these steps in order: the draft steps, anonymise (it reads the confirmed privacy list), sent_text (it builds the text that leaves the computer, with its map back), any `extra` step a test passes, match, extract, judge, text and types. Match is the AI step that matches the positions against the sent clauses; extract reads the values; judge gives the words positions their levels; text builds the panel of each label; types gives a type to each clause the playbook does not cover. The `read`, `sent_text` and `group` steps are version 2, and `find` is version 4 (stage 10: it releases the role words and the words of the playbook's side). `group` applies the saved changes to the list. The other steps are version 1. The read step uses the child process in real use. `names.py` holds `hide_names`, which turns the read and anonymise outputs into the known-name callable that `checking` receives. A company name that the placeholder text still holds as a whole word (the same case, outside a token) is left out, so the AI keeps the words it already has (S12D-M4-T5). A clause heading is hidden like the clause text, so a known name in a heading never reaches a request.

`match` reads the playbook snapshot raw record and the outputs of read, split, links, anonymise and sent_text. It cuts each clause's slice of the sent text through the placeholder map, builds the word list of each position that is unchanged from the starter (same id and topic), and calls `checking.match_positions` through `CallerAiClient`. It sends the `match_position`, `match_clause` and `match_pair` prompts, so its `StepSpec.prompt_steps` names them. `match_step(batch_size=CLAUSE_BATCH_SIZE)` gives the number of clauses that one clause-pass call holds; `sent_steps` takes the default, so a review never changes its step cache key with the batch size (S10-M2-T2).

`judge` reads the snapshot and the outputs of match, sent_text, split, read and anonymise. It calls `checking.judge_positions` for each matched words position, and sends the `judge` prompt.

`text` reads the snapshot, the `WHY_NOTES` record (an optional input: it adds to the key only when it holds a record) and the `PARTY_DETAILS` record, which the note gate reads. The parties and the hash of `words_text_v2` join the key only when a `WHY_NOTES` record exists, so a change of the parties or of the prompt makes the text step run again for a review with notes, and today's keys do not move for a review without notes. A note goes only to a words label, after `gate_text`: the known names are replaced, and a note with an unconfirmed personal item is not sent. Such a call uses `words_text_v2`, and every other call uses `words_text_v1`. `save_why_notes` (in `commands.py`) saves the notes in Send and Re-run, only when they differ from the last record. The outputs of judge, extract, match, sent_text, split, read, anonymise and links. `labelling.py` holds `label_inputs`, which joins them into one `LabelInput` for each position: a failed extract or judge call becomes `CallFailed`, and the outside documents come from the evidence trail. The step labels every position with `core.label_all` and builds one panel for each label with `checking.build_panel`, passing the clause numbers and headings of the split clauses. A clause with no number is named by its heading, else `this clause`. A judged words label, or an unsure label with a vague value, also asks `checking.write_ai_text` for the AI parts; the scans decide whether they are used. It sends the `words_text` and `vague_text` prompts.

`types` reads the outputs of match, extract, sent_text, split, read and anonymise. It loads the owner's closed list from `starters/clause_types.toml` and calls `checking.sort_not_covered` for the clauses that no position matched. It sends the `clause_type` prompt.

## The recorded detector

`RecordedDetector` in `recorded_detector.py` wraps a `PiiDetector` for one review. It hashes the text and reads the newest `DETECTOR_FINDINGS` raw record with that hash; when there is none, it asks the inner detector once and saves the hash, the detector's name and the spans. It never stores the text. A resume therefore never asks a newer model, so the list the user confirmed cannot drift (S7-M4-T1). `_detector_for` in `commands.py` builds it for `review`, `privacy` and `run_sent`, and `CliEnv.detector_name` gives the name in the record.

## Start-up

`open_engine(env)` opens the settings, the data folder, the engine lock, the log, the store and the starter, sweeps a Running review to Interrupted, then applies auto-delete. `Engine` holds the settings, the data folder, the logger, the `OpenedStore` and the runner's `RunDeps`. A data folder the app cannot use gives the `data_dir` settings error (`ConfigError`), and a failed start releases the lock.

`CliEnv.event_sink` is a `Callable[[Event], None] | None`. When it is set, the runner's events go to it and to the log, and not to standard error; serve mode sets it to the channel's `emit`.

`build_cli_env` in `_wiring.py` passes `PresidioDetector()` and its pinned `IDENTITY` to the environment. The Presidio package is imported inside that function only, so a command that never finds personal data loads no model (S7-M4-T5).

## Auto-delete

`run_auto_delete` applies the setting at every start and after each sent run, and returns the ids it deleted. `delete_all_reviews` deletes every review and the log files, and keeps the playbooks, the policy, the key, `settings.json` and `engine.lock`. The date rules are `apply_auto_delete_setting` and `days_in_force` in `core`.

## Real names on the screen

`screen_text` replaces a control or format character with one space before it is printed, and never changes what is stored. A review's real name appears in `list` only when standard output is a terminal (N11).

## Checklist items

`ask_items(*, inputs, labels, clauses)` in `ask_items.py` builds the checklist of a review. Input: the `LabelInput` of each position, the `ToolLabel` of each position and the split clauses. Output: a tuple of `AskItem` (from `outputs.message`), in playbook order. Each position gives one item of kind `label`, or `missing` when nothing was found, and each outside document of that position gives one more item of kind `unloaded_document` with its name in `document`. `clause_number` is the number of the first evidence's clause, or None. `preferred_text` is built from the position's rule: a number gives the limit, its unit and "or less" or "or more" (no direction when the limit is 0); a yes/no gives "yes", "no" or None; a words position gives its preferred sentence. The function never reads contract text, and it raises ValueError when a position has no label or evidence names a clause that is not in the split.

## The message

`message_items(*, label_items, suggestions, clauses, text_of)` in `message_items.py` gives the label items, then one `suggestion` item for each saved suggestion that is `CHECKED` and names at least one affected position, in clause id order. Its topic, level, position type and preferred text come from the first affected position. `text_of` turns the stored wording into the text of the line. It raises ValueError when a suggestion names a clause that is not in the split. `suggestion_wording(after_text, clause_number)` makes the new wording one line and removes the clause number at its start. `quotes_to_keep(items, ticked, hide)` gives the preferred wording of each ticked words item and the wording of each ticked suggestion, passed through `hide`: a rewrite of the message must keep them.

`practice.py` holds the practice review. `open_practice(store, now, make_record_id)` stores it as a normal review with a fixed id, from the ready-made records in `practice_review/results.json`. One label in it is wrong on purpose: the error is in that file, as a wrong reply of the AI would be, and no code sets a wrong label. `refuse_practice(review_id)` stops every AI call for it. The contract is adapted from Dominic Fallows, CC BY-SA 4.0.

`first_names(store, review_id, parties)` in `message_names.py` gives the To and From names of a new message, from the signature lines: From for the picked party, To for the only other one, each `None` when `find_contact` of `privacy` is not sure. A saved message keeps its own names, also an empty one.

`message_state.py` holds the saved message. `labels_digest(items)` hashes each item's key, label, clause number, preferred wording and suggestion wording, in key order; the ticks, tone and names are not part of it. `labels_changed(state, items)` compares it with the saved digest. `build_message_state(...)` builds the message by code and returns a `MessageState` with the default ticks when `ticked` is None; `with_names` puts the real names in, and keeps the markers when a name is missing. `edit_message_text(state, text, now)` makes the text the user's. `regenerate_message(store, state)` saves a rebuilt state over the stored one.

## Public calls

`child_runner.read_file_in_child(data: bytes, *, name: str, limits: ChildLimits | None = None) -> Document`
reads one file in a child process. It returns the `Document`, or raises the named
`InputError` of the outcome table below. This is how the app reads an untrusted
file. `ChildLimits`, in the same module, holds `timeout_s`, `memory_bytes` and
`page_budget_s`; its defaults come from `child_limits.py`.

## The child process

The parent never reads a contract in its own process. It starts a child, gives it the bytes and reads one reply, so that a hostile file cannot take the app down with it.

| File | What it does |
| --- | --- |
| `child_runner.py` | Starts the child, writes the bytes to its standard input, reads its reply inside a time limit and turns the outcome into a `Document` or a named error. |
| `_child.py` | The child: sets the memory limit, reads one file with `ingest.read_file` and writes one reply. It ends the process when one PDF page runs longer than the page budget. |
| `_limits.py` | `apply_limits(memory_bytes)`: sets the memory limit on this system, or raises. It never catches its own error (fail closed). |
| `_limits_windows.py` | The Windows job object that limits committed memory. It is importable on every system. |
| `child_reply.py` | The reply codec, shared by both sides. |
| `child_limits.py` | `CHILD_TIMEOUT_S` (60 s), `CHILD_MEMORY_BYTES` (1 GiB) and `PAGE_BUDGET_S` (5 s). All three are `[Assumption]` values, tuned in testing. |

### The reply protocol

The parent starts the child with a list of arguments, never a shell:

```
python -I -m clause_tracer.cli._child --memory-bytes <bytes> --page-budget-s <seconds> --name=<name>
```

It writes the file bytes to the child's standard input in a daemon thread and closes it. The child reads at most `MAX_FILE_BYTES + 1` bytes. Its first action after parsing the arguments is `apply_limits`; only then does it import `core`, `child_reply` and `ingest`, so the memory that those libraries use counts against the limit.

The child writes one JSON reply to standard output and returns 0 for a document and for a named input error. A `MemoryError` becomes `ChildFailed` with reason `memory`. A reply that cannot be encoded becomes `ChildFailed` with reason `child_reply_unencodable`. Any other exception is not caught, and the process ends with exit code 1.

A watching thread times each PDF page. When one page runs longer than `--page-budget-s`, it writes `ChildFailed` with code `unreadable_file`, reason `page_too_slow` and the page number, and ends the process with code 0.

The parent reads at most `MAX_CHILD_REPLY_BYTES + 1` bytes. A longer reply is refused with reason `child_reply_too_large`, and the child is killed and waited for.

### The outcome table

| What happened | What the parent raises |
| --- | --- |
| The time limit fired | `UnreadableFileError`, reason `too_slow` |
| One PDF page ran longer than the page budget | `UnreadableFileError`, reason `page_too_slow`, with `page` |
| The child exited with a code other than 0 | `UnreadableFileError`, reason `child_crashed`, with `exit_code` |
| The reply is a `ChildDone` | No error: the document is returned |
| The reply is a `ChildFailed` | The `InputError` whose code it names |
| The reply is empty, has an extra key, holds a non-finite number or names another schema version | `UnreadableFileError`, reason `child_reply_invalid` |
| The reply is longer than `MAX_CHILD_REPLY_BYTES` | `UnreadableFileError`, reason `child_reply_too_large` |

The parent always waits for the child, so none is left running.

### Memory on Linux and Windows

On Linux, `apply_limits` sets `RLIMIT_AS`, which limits address space. On Windows, `_limits_windows` puts the process in a job object and limits committed memory. The same figure therefore means different things on the two systems. On any other system the child stops with `OSError`, because there is no limit it can set.

### Not a sandbox

The child is not a security sandbox. It sets a limit on itself, and a parser exploit can lift that limit. The limit protects the app from a file that is slow or greedy, not from an attacker who can run code.

### The frozen build

In the frozen build, `child_command` starts the app's own executable with `--read-child` first. `main` checks for that argument before it builds the argument parser, and gives the rest of the arguments to the child entry (`clause_tracer.cli._child.main`). The unfrozen form is unchanged: `python -I -m clause_tracer.cli._child ...`. The frozen proof is stage 12c.

## The reply of the child process

The child process reads one file and writes one JSON reply. Both sides of the reply live here, because `core` never imports Pydantic (ADR 0005, system design 15.5).

| Name | What it is |
| --- | --- |
| `ChildDone` | The child read the file: `kind` is `"done"` and `document` is the `Document` it built. |
| `ChildFailed` | The child named an input error: `kind` is `"failed"`, with the error's `code` and its `context`. |
| `encode_child_reply` | Turns a `ChildDone` or a `ChildFailed` into the bytes the child writes to its standard output. |
| `decode_child_reply` | Reads those bytes back. A reply over `MAX_CHILD_REPLY_BYTES` raises `UnreadableFileError` with reason `child_reply_too_large`; bytes that do not validate, or a document with another schema version, raise it with reason `child_reply_invalid`. |
| `input_error_for_code` | Rebuilds the `InputError` subclass whose `code` matches, with the given context. An unknown code raises `UnreadableFileError` with reason `child_error_code_unknown`. |
| `MAX_CHILD_REPLY_BYTES` | The largest reply the parent reads: 64 MiB ([Assumption], system design 15.5). |

The reply is JSON and the codec validates it in strict mode, with no extra key and no non-finite number. It never uses `pickle` and never evaluates the data. A validation message is never put into an error's context, because it can hold contract text.

## The runner

`StepSpec` says what one step needs and what it returns: `name`, `version`, `output_shape`, `output_many`, `prompt_hash`, `raw_inputs`, `step_inputs`, `run`, `prompt_steps` and `data_files`. `data_files` names the owner files that the step reads (word lists, panel sentences); the key holds the SHA-256 of each file, so an edit of one makes the step run again (S9-M3-T9). `prompt_steps` names the prompt steps that the step sends when they differ from its own name; an empty tuple means the step's name. A step's output is a shape exported from `core`, or a tuple of that shape when `output_many` is true. `StepCall` holds the review id, the raw records, the earlier outputs, the AI caller, the cancel check and the call settings, which the runner fills for a step that has a prompt hash. `run_steps` runs the steps in order, saves each output under its cache key and returns the outputs by step name. The runner changes no status while the steps run (N8).

`run_sent_review` runs a review that is Running, moves it to Ready to check, Interrupted or Failed, sends one `ReviewInterrupted` or `ReviewFailed` event with the cost so far, and returns a `RunResult`. Once the run has started it returns the error in `RunResult.error` and does not raise it, so the command line maps it to its exit code and words. When the status cannot be written, the result's status is Running, which the next start-up sweep moves to Interrupted, and that store error replaces the run's error. When the AI records cannot be read, `cost` and the event's cost fields are null. A last event the sink cannot take is dropped. `RunResult` holds `status`, `error`, `step`, `index` and `cost`.

`cancellable_sleep` (`engine.py`) is the pause that the AI client takes between the tries of one call. While `ctrl_c_cancels` holds a run, a cancel ends the pause with `ReviewCancelled`, so no new try is sent. A client that is built for a run takes it as its `sleep`.

`sweep_running` moves every Running review to Interrupted at start-up. It needs the engine lock, and it opens no review itself, so a damaged review does not stop the start (Q-A1). `RunDeps` holds what a run needs from its caller: the store, the clock, the event sink, the settings getter, the AI client and the record-id maker.

## The cache key

The key of a finished step is the SHA-256 of the canonical JSON of six named fields: `step`, `version`, `prompt_hash`, `model`, `privacy_mode` and `inputs`. A field that a step does not use is `null` (Q-F1, open question 6). A step with `data_files` adds a seventh field, `data_files`, the list of the SHA-256 of each file; a step with none keeps the six fields, so its key does not change. A changed owner file changes the key of the AI output as well, so the step runs again, but the AI calls are found by their request hash and are not paid for again when the request is the same (S9-M3-T9). `inputs` holds the SHA-256 of every raw record the step reads, under `raw:<kind>`, and of every step output it reads, under `step:<name>`, in save order.

A finished AI step is kept while its inputs are unchanged, whatever the current model or privacy mode, so Resume never pays again for a finished step after a model change (N5). Its output is saved twice: under its full key, and under its input key, which is the same six fields with `model` and `privacy_mode` null (`input_key`). A run tries the full key first, then the input key. A changed input, step version or prompt hash runs the step again. The pages read the latest output of a step, so a stored output that a run uses again is saved once more when it is not the latest one, or when an earlier step of that run ran. The copy has the same key with `:` and its record id after it, so a run never finds it by key. This closes ADR 0005 action item 3.

## The call and the parse

An AI step sends its calls through `StepCall.ai`. A step with a prompt hash builds `CallerAiClient(call.ai)` from `ai_adapter.py`: an `AiClient` that sends each request through that one caller, so every reply is saved under the hash of its request. The caller accepts a request whose `step` is in the step's `prompt_steps`, and it checks the request's model and privacy mode against the call settings. The runner and the caller compute those settings with one shared helper. The attempt of a call is its 1-based count through the adapter; it is only a label on the saved record and on `CallFinished`.

A call is found again by the hash of its exact request: when a stored record holds a reply for that hash, the call is not sent. A record whose request differs only in `privacy_mode` counts too, so a finished call is not sent again after the mode of the review changes; the record keeps the mode it was sent in (stage 12d, Spec 8.2). A failed call is saved with its error code before its error is raised. The step owns its reask. After a model change, an unfinished AI step sends its calls again, because each request carries the model it uses.

A reply cut at the token limit (`finish_reason` `length`, read from the raw body by `reply_is_cut_off` of the OpenRouter adapter) is asked again once at `RETRY_MAX_TOKENS` (4,000), with the same messages and no other change. Both tries are saved as their own records, with the same attempt, and the spend guard counts both costs. There is never a third try: a group cut twice fails as any unreadable reply does.

## Events

`events.py` holds the five event shapes: `StepStarted`, `CallFinished`, `StepFinished`, `ReviewInterrupted` and `ReviewFailed`. Every event carries the review id, so a caller can tell two reviews apart in one stream (N16). `event_json` writes one event as one line of sorted JSON, and a Decimal keeps its exact text. `stream_sink` writes each event to one stream, and the command line prints them to standard error.

## Exit codes

`exit_codes.py` maps every error to one exit code. `exit_code_for` checks them in this order: `ReviewCancelled` gives 6, `ModelServiceError` 4, `InputError` 3, `ReviewNotFoundError` 2, `StarterPlaybookError` and `DuplicateRecordError` 1, any other `LocalError` 5, and anything else 1.

| Code | Name | When |
| --- | --- | --- |
| 0 | `OK` | The command finished. |
| 1 | `BUG` | A fault in the app, a starter playbook, or a duplicate record. |
| 2 | `USAGE` | A missing review id, or argparse's own usage error. |
| 3 | `INPUT_FILE` | The contract or playbook file cannot be read. |
| 4 | `MODEL_SERVICE` | The AI service failed. |
| 5 | `LOCAL` | The store, a setting, the password store or the engine lock. |
| 6 | `INTERRUPTED` | The review stopped and can be resumed. |

## Words

`words.py` holds the words of the command line, equal to ux-copy 4.19. `words_key` picks the row for an error, `variant_of` picks the variant from its context, `words_for` fills the row, `shown_code` writes the code, and `message_line` adds the code unless the row already holds it (Q-C0). Code writes these words; the AI never does.

## Settings

`settings_file.py` reads one file, `settings.json`, in the config folder. On Windows the folder is `APPDATA/Clause Tracer` when `APPDATA` is set and absolute, else `AppData/Roaming/Clause Tracer` under the home folder; elsewhere it is `XDG_CONFIG_HOME/clause-tracer` or `.config/clause-tracer`. The data folder defaults to `LOCALAPPDATA/Clause Tracer` on Windows and `XDG_DATA_HOME/clause-tracer` or `.local/share/clause-tracer` elsewhere.

The file holds `default_model` (`anthropic/claude-haiku-5.5` when missing or empty, ADR 0010), `step_models`, `private_mode_default` (true), `send_why_notes` (false), `auto_delete_days` (30), `data_dir` (the default data folder), `log_level` (`info`), `theme` (`system`), `text_size` (`100`), `notify_when_done` (true) and `welcome_done` (false; true once the user left the first-launch page). `load_settings` refuses an unknown setting, a wrong type, a value that is not offered, a relative data folder and an unreadable file, with `ConfigError`. An error never holds a value from the file. The strict JSON gate also refuses a whole number of more than 100 digits and text with a lone surrogate. `fixed_settings` returns a getter that always returns the same frozen copy; on the command line the runner asks it before each AI call (ADR 0005, amendment of 3 Dec 2026). `save_settings(path, settings)` writes every key, sorted, to a temporary file in the same folder and then replaces the old file; it makes the folder with mode `0o700`, and it refuses the same values as the reader with `ConfigError({"setting": <name>})`. An `OSError` is `ConfigError({"setting": "settings_file"})` and leaves the old file in place.

## The engine lock

`erase.py` deletes everything that the app keeps. `erase_everything(settings_path, default_dir, secrets, held, before_delete)` takes the lock of every folder and asks the password store for its state. Only then it deletes the reviews, the logs, both keys and the settings. `EraseFailed.part` is `"files"` or `"keys"`. It opens no review and needs no passphrase. `default_dir` is the real default folder; with `None`, it refuses to delete that folder, so a test can't. `tidy(folder)` deletes the lock file at the end. `erase_command.py` is `delete-everything --yes` of the installed app, for the Windows uninstaller. It gives 0 when nothing is left, 1 when something is, and 2 when it refuses to run.

`engine_lock.py` holds `engine.lock` in the data folder with an operating-system lock, so one engine runs per data folder (Q-A1). `EngineLock` is a context manager; `held` says whether this object holds the lock; a second lock on the same folder raises `EngineBusyError`. The system frees the lock when the process dies, and the file is never deleted.

On Windows, a command started just after an engine crashed can get `engine_busy` for a short time, because Windows frees the lock of a killed process after a short, unfixed time (S6-M4-T18). The words for `engine_busy` already say to wait and run the command again.

## Logs and error details

`logs.py` opens a rotating log at `logs/clause-tracer.log` in the data folder: 1,000,000 bytes with 3 backups, both `[Assumption]` values. `open_log` opens it and `close_log` closes it; every test that opens a log closes it. `log_event` writes one event line. `log_error` writes `code=… class=… exit=… review=… step=…`. `error_details` returns the three lines of the "Copy error details" text: the app version, the step and the code. `report_error` prints the words, adds the details for exit codes 1, 3, 4 and 5, logs the error and returns the exit code.

A log line and a details text hold codes, class names, ids, counts and costs. They never hold an error's message, its context or a traceback, because a contract's text can reach all three (Q-B3, Spec 8.3).

## Known limits

- **The installed app has no spend limit.** Only the owner's paid tools have the spend guard. In the app and in the `clause-tracer` command, only the limit that the user sets on the key at OpenRouter stops the spending.
- A Re-run that is cancelled and then resumed starts at step 1 again. The old results are kept.
- A process that is killed, or a delete that fails, between the two saves of `review` can leave a Draft with no source file. `privacy` then shows the fault words until auto-delete removes it.
- If standard error is closed during `send` or `resume`, the run ends as Failed. `resume` retries it.
- On Windows, an `OSError` with `EINVAL` that reaches `main` is treated as a closed output: exit 5, with no words and no log line.
- A `logs` folder that exists but is read-only does not stop a command. Python prints "--- Logging error ---" and a traceback.
- On Windows, a command started just after an engine crashed can get `engine_busy` for a short time.
- In the words of a model-service failure, `[n]` is the number of the step in the runner (about 12 steps), not the "step 2 of 4" of the screens. The rows `invalid_api_key` and `no_private_model` are for the command line only. Stage 9, milestone 5, changes both.
- The process that reads a file has a time limit and a memory limit, but it is not a security sandbox ([Not a sandbox](#not-a-sandbox)).
- A Draft made before stage 7 has a `find` record of version 1, made with no detector. When it is sent, `find` runs again as version 2 and the detector's findings are saved, but the user is not shown them, because the confirmed list is a separate record (stage 7 question 8).
- When the AI's answer for a group of clauses cannot be read, even after the second try, each label it touches is unsure and says so. The last line of `send` and `resume` still says only that the review is ready to check, with no warning. The owner left it as it is (13 Dec 2026) and may decide again if the stage 10 paid runs show failed groups.
