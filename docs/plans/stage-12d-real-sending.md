# Stage 12d plan: real sending

| | |
| --- | --- |
| Stage | 12d, real sending in the installed app |
| Status | Done (1 Jan 2027) |
| Branch | `feat/sending-mN-short-name`, one for each milestone |
| Accepted on | 26 Dec 2026 |
| Stage outline | [System design section 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging) |

## 1. Goal

A person installs Clause Tracer, enters an OpenRouter key and gets a real review. The version is a signed private draft, `0.10.0`. It is not public yet.

## 2. Scope

### Builds

- **M1.** A free check that the packaged app reaches OpenRouter on both systems; the "Turn private mode off…" button of a stopped review, and the "Mixed" banner, on the review page and in the report.
- **M2.** Real sending in the window and in the command line, with a guard on what may send; slow answers and failed calls in the rewrite dialogs; a default model; no cost on the screen of the command line; the script error in the log.
- **M3.** The switch for the "why this matters" notes gets its effect, and "Add this clause" for a point in the Missing list (owner, 26 Dec 2026).
- **M4.** One paid test by the owner in the installed app; the draft `0.10.0`.

### Leaves to later stages

These come later, in this order (owner, 26 Dec 2026):

- **Stage 10, reopened with a plan of its own:** the [open label problems](../stage-10-open-problems.md).
- **The public release, a short plan after that:** the legal checks of Spec 10, the blind self-test, the click-through by a person on Windows, a real desktop session on Linux, and `1.0.0`.

Not in this stage, and not promised: the model list of Spec 14.3 (a list of models, a mark on the tested one, a warning on the others). The page keeps its text box.

## 3. Read first

- Spec [4.6, 6.2, 8.1, 8.2, 11 and 14.3](../spec.md)
- [System design 6.1, 6.4, 15.12](../system-design.md)
- [Testing strategy 7.5, 8 and 12](../testing-strategy.md)
- [ADR 0010](../adr/0010-starting-models.md), [ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md)
- [The 12c plan, part 9](stage-12c-packaging-and-release.md#9-notes-for-the-next-stage)
- [Stage 10: open problems](../stage-10-open-problems.md) and [baseline](../stage-10-baseline.md)

There is no separate research report. The stage needed one outside fact, and it is in part 4.

## 4. Checks before starting

Read in the code and the docs on 26 Dec 2026:

- [x] **A finished step is not sent again when private mode changes.** `run_steps` also looks a step up by `input_key`, which leaves out the model and the mode.
- [x] **A half-finished step does send its finished calls again.** The record of a call is found by the hash of the request, and the request holds the mode. S12D-M1-T3 closes this.
- [x] **The mode of each call is stored already,** in `AiRecord.request.privacy_mode`. No new stored shape is needed.
- [x] **A saved review can send without a click.** `_gather` in `handlers_write.py` runs the saved steps with the real client. After an app update that changes a step, opening a rewrite would send the steps again. S12D-M2-T1 closes this.
- [x] **The window gives up too early.** It waits 120 seconds for an answer (`client.py`), and one call to OpenRouter may read for 120 seconds, with new tries after that. S12D-M2-T6 closes this.
- [x] **A rejected key answers `key_rejected`,** and is not saved (`set_key` in `handlers_data.py`).
- [x] **A new installation has no model.** `default_model` is empty, and nothing refuses it.
- [x] **OpenRouter can limit one key.** A key with a credit limit answers 403 "Key limit exceeded" when it is used up ([OpenRouter, capping shared keys](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys), read through Context7). `failures.py` already turns that into `no_credit`.

## 5. Milestones and tasks

### M1: private mode can be turned off in a stopped review

*A review that stops because no private-mode model is free can go on without private mode, and the app says which steps ran how.*

- [x] **S12D-M1-T1: the packaged app reaches OpenRouter (free)**
  - **Build:** `installer/check_service.py`, which starts the installed engine with `--data-dir` in a new folder and sends `set_key` with an invented key. The answer must be the error `key_rejected`, which means that OpenRouter was reached and refused the key. Every other answer is a failure; `network_unavailable` means that the packaged app cannot make a safe connection. It runs in `package.yml` on Ubuntu and on Windows, not in the jobs with no network. No contract and no real key is used.
  - **Files:** `installer/check_service.py`, `installer/tests/`, `installer/README.md`, `.github/workflows/package.yml`.
  - **Tests first:** the script passes on `key_rejected` and fails on every other answer, on a fake engine.
  - **Done when:** the `package` workflow passes on both systems.
  - **Rules:** testing strategy 8.
  - **Depends on:** None. It comes first: it is free, and it tests the largest unknown of the stage
- [x] **S12D-M1-T2: change the mode of a stopped review**
  - **Build:** `ReviewStore.set_privacy_mode` accepts a review that is `DRAFT` or `INTERRUPTED`; any other status raises `ValueError`, as today. New request `set_private_mode {"review_id", "private_mode": "on" | "off"}` → `{"private_mode"}`. It refuses with `review_running` while that review runs, `practice_no_ai` for the practice review, and `not_a_draft` for any other status that is not allowed. It sends nothing and starts nothing. The window asks before "off"; the engine does not ask again. `privacy --review ID --private-mode on|off` works on a stopped review too, with its question.
  - **Files:** `core/ports.py`, `core/fakes.py`, `adapters/storage/review_store.py`, `cli/commands.py`, `cli/serve/handlers_run.py`, `cli/serve/methods.py`, `shell/clause_tracer_shell/allowed.py`, `tests/protocol/`, the READMEs, system design 6.1.
  - **Tests first:** both stores (the fake and the real one) allow Draft and Interrupted, and refuse Running, Ready, Done and Failed; the contract suite covers the answer and each refusal; no AI call is made.
  - **Done when:** the store contract tests and `tests/protocol` pass.
  - **Rules:** Constitution S3, T1; Spec 8.2.
  - **Depends on:** None
- [x] **S12D-M1-T3: a finished call is not sent again**
  - **Build:** when the runner looks for the saved reply of a request, it also accepts a saved reply whose request differs only in `privacy_mode`. The saved record keeps its own mode.
  - **Files:** `cli/runner.py`, `cli/tests/test_runner_ai.py`, `cli/README.md`.
  - **Tests first:** a step of three calls stops at the third with `NoPrivateModelError`; the mode goes to off; after resume the client gets one call, with the mode off. A request with another text is still sent.
  - **Done when:** the `cli` tests pass.
  - **Rules:** Constitution D1; Spec 8.2.
  - **Depends on:** None
- [x] **S12D-M1-T4: which steps ran in private mode**
  - **Build:** in `core`, `step_modes(records: Iterable[AiRecord], *, steps: Collection[str]) -> Mapping[str, PrivacyMode]`, where `steps` holds the names of the run's own steps (the sent steps that have an AI call, `prompt_hash` not none, taken from the sent steps of `cli/pipeline.py`). A step is `OFF` when one of its records has the mode off, whether or not that call got a reply, else `ON`. A step with no call is left out. `get_review_view` gets `private_modes: {step: "on" | "off"}` for the steps of the sent review only, not for rewrites. A re-check of a wording saves its calls today under `extract` and `judge`, the names of the run's own steps. From now on it saves them as `recheck_extract` and `recheck_judge`: `step_ai_caller` gets `saved_as: str | None = None`, and the model setting stays the one of the real step. `step_modes` leaves out every name that is not a step of the run. `ReportInput.private_mode` changes from `bool` to a new `ReportPrivateMode` with `ON`, `OFF` and `MIXED`; the report entry `mode.mixed` holds the words of question 7.
  - **Files:** `core/`, `cli/runner.py`, `cli/rewrite.py`, `cli/serve/handlers_view.py`, `cli/report_input.py`, `outputs/report_layout.py`, `outputs/templates/report.toml`, the READMEs, system design 3.4 and 6.1.
  - **Tests first:** all on, all off, mixed, one step with both, no records; a rewrite with private mode off leaves `private_modes` as it was; the report shows each of the three words. The golden reports of today do not change.
  - **Done when:** the `core`, `outputs` and `cli` tests pass with no golden file changed.
  - **Rules:** Constitution S3, T11.
  - **Depends on:** None
- [x] **S12D-M1-T5: the button, the dialog and the banner**
  - **Build:** on `running.html`, the state `no-private-model` gets the button "Turn private mode off…" and the dialog `private-off`, with the words of [ux-copy 4.6](../ux-copy.md). "Turn off" calls `set_private_mode`, shows the toast and changes the footer line. The user then presses Resume: turning the mode off sends nothing by itself. On `review.html`, the banner shows when `private_modes` holds both values. A stage counts as "didn't" when one of its steps is off. Only stages with an AI call are named, with the stage numbers of the running screen.
  - **Files:** `shell/pages/running.html`, `review.html`, `js/running.js`, `js/review.js`, `js/words.js`, `shell/page_tests/`.
  - **Tests first:** the button shows only in that state; Cancel changes nothing; "Turn off" makes exactly one request and does not resume; the banner for one step and for several on each side; no banner when all are equal.
  - **Done when:** the page tests pass, and `scripts/copy_lint.py` shows 0 FAIL.
  - **Rules:** Spec 8.2; ux-copy 1.1.
  - **Depends on:** S12D-M1-T2, S12D-M1-T4

### M2: sending opens

*With a saved key, the app and the command send a confirmed review. Nothing else sends.*

- [x] **S12D-M2-T1: only a user's action may send**
  - **Build:** these requests may reach the AI service, and no other: `start_review`, `resume_review`, `rerun_review`, `rewrite_clause`, `edit_suggestion` and `rewrite_message`; M3 adds `write_new_clause` and `edit_new_clause`. In the command line: `send`, `resume` and `rerun`. When a request reads the saved steps of a finished review, it does so with a client that refuses. A step that is not saved any more gives the new refusal `review_outdated` (exit code USAGE), with the words of question 7. The three rewrite requests check this before their own call.
  - **Files:** `cli/serve/handlers_write.py`, `cli/refusals.py`, `cli/words.py`, `cli/paid_rewrite.py`, the pages that show a refusal, `docs/ux-copy.md`.
  - **Tests first:** one test calls every method of `methods.py` on a ready review with a client that counts, and fails when a method outside the list sends; a method that is added later and not listed fails too. A changed step version gives `review_outdated` and 0 calls for all three rewrite requests.
  - **Done when:** both tests pass, and each was seen to fail first.
  - **Rules:** Constitution T13; Spec 8.1.
  - **Depends on:** None
- [x] **S12D-M2-T2: a new installation has a model**
  - **Build:** `DEFAULT_MODEL` in `cli/settings_file.py`, with the value of question 2. It is the default of the field, and an empty text in an existing file or in `set_settings` is read as it. `set_run.py` uses the same name.
  - **Files:** `cli/settings_file.py`, `cli/set_run.py`, `cli/README.md`, Spec 13 and 14.3, ADR 0010 (a dated amendment).
  - **Tests first:** no file, an empty value and a set value.
  - **Done when:** the `cli` tests pass.
  - **Rules:** ADR 0010.
  - **Depends on:** the owner's answer to question 2
- [x] **S12D-M2-T3: the live client**
  - **Build:** `build_cli_env` sets `make_ai_client` to the `OpenRouterClient`, with `cancellable_sleep` and the key read at each call. `--saved-replies` still wins and never builds the live client. With no key, `start_review`, `resume_review`, `rerun_review`, `rewrite_clause` and `rewrite_message` refuse with `no_key` and make no call. `edit_suggestion` keeps the save of the user's own words: it sends nothing, and the code checks still run (decided 26 Dec 2026, planner). The code `sending_closed` is removed from the code, the pages, the words and the tests. The paid tools keep their spend guard.
  - **Files:** `cli/_wiring.py`, `cli/commands.py`, `cli/refusals.py`, `cli/words.py`, `cli/paid.py`, `cli/paid_rewrite.py`, `cli/serve/`, `shell/pages/js/`, `tests/protocol/`, `shell/README.md`, the READMEs, `docs/ux-copy.md`, system design 6.4.
  - **Tests first:** the wired env sends through a fake transport; no key gives `no_key` and 0 calls; with saved replies the live client is never made; `git grep sending_closed` finds only old plans. The socket block of the test suite stays on, and no job of CI holds a key.
  - **Done when:** all checks pass on both systems.
  - **Rules:** Constitution S1, T13; ADR 0005.
  - **Depends on:** M1, S12D-M2-T1, S12D-M2-T2
- [x] **S12D-M2-T4: no cost on the screen of the command line**
  - **Build:** the events that the command line writes to standard error carry none of the `MONEY_KEYS`. The log file keeps them ([stage 9, question 40](stage-09-openrouter-and-first-run.md#6-open-questions)).
  - **Files:** `cli/events.py`, `cli/engine.py`, their tests.
  - **Tests first:** a call with a cost: standard error holds no money key, the log holds it.
  - **Done when:** the `cli` tests pass, and the line is gone from the [one list](README.md#open-questions-gaps-and-known-limits).
  - **Rules:** Constitution T13.
  - **Depends on:** None
- [x] **S12D-M2-T5: the script error about `next_events`**
  - **Build:** first a test that changes the page while an answer of `next_events` is on its way, and shows the `JavascriptException`. Then the fix: a late answer for a page that is gone is dropped, with no line in the log. If the test cannot show the error in half a day, stop and tell the planner.
  - **Files:** `shell/clause_tracer_shell/api.py`, `shell/pages/js/bridge.js`, the window tests.
  - **Tests first:** as above; no event is lost for the page that comes after.
  - **Done when:** the `window` job passes and its log holds no `JavascriptException`.
  - **Rules:** Constitution T6.
  - **Depends on:** None
- [x] **S12D-M2-T6: a real answer is slow, and a real call can fail**
  - **Build:** the window waits up to 600 seconds for `rewrite_clause`, `edit_suggestion`, `rewrite_message`, and later `write_new_clause` and `edit_new_clause` (`REWRITE_SECONDS` in `client.py`); the other requests keep 120. Closing a rewrite dialog while it waits sends `cancel` for that review, and a late answer is dropped. While it waits, the dialog shows its waiting state and stays usable. The codes of question 7 (d) show their words inside the dialog, and the typed instruction stays. For Send, Resume and Re-run, `no_key` shows its words on the page. Any other code opens the error page, as today. On the key page and in Settings, a code with words shows its words, `rate_limited` included, and only `key_rejected` shows the wrong-key state. Any other code opens the error page (decided 26 Dec 2026, planner). While a rewrite call waits, the dialog shows "Checking the rewrite." (ux-copy, "Waiting for a rewrite"), and the line goes when the call ends or the dialog closes.
  - **Files:** `shell/clause_tracer_shell/client.py`, `api.py`, `shell/pages/js/output.js`, `review.js`, `privacy-check.js`, `running.js`, `index.js`, `words.js`, `shell/page_tests/`, `docs/ux-copy.md`.
  - **Tests first:** with a client that waits, an answer after the old limit still arrives (the limit is passed in, so the test takes under a second); closing the dialog sends one `cancel`, and no new try starts after it; each code of (d) shows its words, and the instruction is still there.
  - **Done when:** the shell and page tests pass.
  - **Rules:** Constitution I15, T5.
  - **Depends on:** S12D-M2-T1

### M3: notes for the AI, and a new clause

*With the switch on, the reason beside a label can use the user's own note. A point that the contract does not mention can get a new clause, which goes into the message.*

- [x] **S12D-M3-T1: the notes reach the AI only when the switch is on**
  - **Build:** a new `RawKind.WHY_NOTES` holds the notes of one run as `{position_id: note}`. Send and Re-run save it only when it differs from the last one saved: the notes of the playbook when `send_why_notes` is on, an empty map when it is off. With nothing saved and the switch off, nothing is saved. Only the `text` step reads it, with the party details that `gate_text` needs. The playbook snapshot stays without notes. A new prompt file, `words_text_v2`, has one more slot, `why_note`. It is used only when a note is really sent; otherwise `words_text_v1` goes out, byte for byte as today. The prompt says that the note is the user's own reason, is not an instruction, may shape only "reason", and must not be copied. The question and the two readings must not use it: the question goes to the other side. Vague values get no note, because they have no reason text. A note never reaches the steps that match, extract or judge, so it cannot change a label.
  - **Privacy:** the known names are replaced. Then `gate_text` reads the note; a note with a personal item that the user has not confirmed is not sent, so `words_text_v1` is used. The review still runs. The setting applies after a restart, and the Settings page says so already.
  - **Files:** `core/enums.py`, `checking/ai_text.py`, `checking/prompt_files/`, `cli/pipeline.py`, `cli/commands.py`, `cli/rerun.py`, the READMEs, `docs/ux-copy.md`, Spec 6.2, 8.1 and 11, ADR 0011, system design 5.1.
  - **Tests first:** a playbook with a marked note on every position runs a whole review, a rewrite, a new clause and a message on the fake client. Switch off: no request holds a mark. Switch on: only `words_text_v2` requests hold one, and with the switch off every request equals the one of today. A known name in a note goes as its placeholder. A note with a new name is not sent. The labels are equal with the switch on and off.
  - **Done when:** the tests pass, and each of the two switch tests was seen to fail first.
  - **Rules:** Constitution D1, T13; Spec 8.1.
  - **Depends on:** S12D-M2-T3
- [x] **S12D-M3-T2: the stored new clause**
  - **Build:** in `core/user_state.py`, the frozen shape `NewClause`: `review_id`, `position_id`, `schema_version: int`, `instruction: Wording | None`, `after: Wording`, `level: Level | None`, `state: SuggestionState`, `flags: tuple[SuggestionFlag, ...]`, `changed_at: datetime`. It follows the rules of `Suggestion` for who wrote the text, flags and state. `SuggestionFlag` gets `NOT_MISSING`. Store methods `save_new_clause`, `load_new_clauses(review_id)` (sorted by position id) and `delete_new_clause(review_id, position_id)`, with the behaviour of the three suggestion methods. One new clause for each position. A new numbered migration adds the table `new_clauses`; deleting a review removes its rows.
  - **Files:** `core/user_state.py`, `core/ports.py`, `core/fakes.py`, `adapters/storage/migrations.py`, `adapters/storage/review_store.py`, the READMEs, system design 3.4 and 5.1.
  - **Tests first:** the store contract on both stores; a store of version `0.9.0` opens, keeps its reviews and gets the table; delete leaves nothing.
  - **Done when:** the `core` and `adapters` tests pass.
  - **Rules:** Constitution D5, D6, S3.
  - **Depends on:** None
- [x] **S12D-M3-T3: the AI writes a new clause**
  - **Build:** in `writing`, the prompt `new_clause_v1` and the reply shape `NewClauseReply` with one key, `text`. The prompt gets the topic, the wording of the preferred level, the defined terms of the contract and the user's instruction. All four pass `hide_names` first: a defined term can be the name of a party. `points_for` gives the preferred wording. The prompt asks for one paragraph, with no heading, no clause number and no reference to another clause. The AI step is `new_clause` and the call key `new_clause__{position_id}`; its model is the one set for `rewrite`. The scans of a rewrite run on the text; the only numbers allowed are those of the preferred level and of the instruction. In `cli/new_clause.py`, `write_new_clause(...)` returns `NewClauseSaved`, `NotAllowed` or `GateNeedsConfirmation`, as `rewrite_with_ai` does. The instruction and the new wording pass `gate_text`. A clause number at the start, or any reference to a clause, gives `REFERENCE_UNKNOWN`; `reference_flags` is not used, because there is no old clause to compare. The clause is then re-checked with `recheck_wording` against its one position, and `level` holds the result. `NotRewritable` gets `NOT_MISSING_NOW` for a position that is not in the Missing list; `NOTHING_TO_AIM_AT` stays for a position with no preferred wording and no instruction.
  - **Files:** `writing/`, `cli/new_clause.py`, `cli/names.py`, the READMEs.
  - **Tests first:** on saved replies: a number, a yes/no and a words position; a number that nobody gave is refused, tried once more, then unsure with `SCAN_FAILED`; a clause number or a reference to another clause makes it unsure; a text that reads as two clauses is unsure with `CLAUSES_CHANGED`; an unconfirmed name in the instruction stops before any call; a defined term that is a confirmed name goes out as its placeholder; a position that was found is refused with 0 calls.
  - **Done when:** the `writing` and `cli` tests pass.
  - **Rules:** Constitution D8, I16, T7; Spec 4.6 and 6.2.
  - **Depends on:** S12D-M3-T2, S12D-M2-T1
- [x] **S12D-M3-T4: requests, message, report and Re-run**
  - **Build:** requests that mirror the suggestion ones: `write_new_clause {"review_id", "position_id", "instruction"?, "confirmed"?}`, `edit_new_clause {"review_id", "position_id", "text", "confirmed"?}`, `use_new_clause` and `discard_new_clause {"review_id", "position_id"}`. The answers have the same `result` values, with `new_clause` in place of `suggestion`. `get_review_view` gets `new_clauses`. In the message, a checked new clause replaces the "the contract doesn't say" line of its position (`line.new_clause`, words in question 7) and is ticked by default; an unsure one is not put in the message. The new kind is `AskKind.NEW_CLAUSE`, and its tick is stored as `{position_id}::new_clause`. `rewrite_message` must keep its wording, as it keeps a suggestion's. In the report it stands under Suggestions with its topic. The AI line and the metadata mark count it when the AI wrote it. Re-run checks it again; when the position is not missing any more, it becomes unsure with `NOT_MISSING`.
  - **Files:** `cli/serve/handlers_write.py`, `handlers_view.py`, `methods.py`, `cli/message_items.py`, `cli/report_input.py`, `cli/rewrite.py`, `core/report.py`, `outputs/`, `shell/clause_tracer_shell/allowed.py`, `tests/protocol/`, system design 6.1, Spec 4.6 and 4.7, ADR 0011, and the "Add a clause" row of the [one list](README.md#open-questions-gaps-and-known-limits).
  - **Tests first:** the contract suite for the four requests; the guard test of S12D-M2-T1 knows both sending ones; one line per position in the message, never two; a report whose only AI text is a new clause carries the mark; the Re-run cases. The golden files of today do not change.
  - **Done when:** the tests pass with no golden file changed.
  - **Rules:** ADR 0011, ADR 0016; Constitution T11.
  - **Depends on:** S12D-M3-T3
- [x] **S12D-M3-T5: the screens**
  - **Build:** "Add this clause" on each point of the Missing list whose missing level is not preferred. It opens the rewrite dialog with "Write it yourself" and "Ask AI", without a "before" side. The words are in question 7 (e). The Settings switch keeps its words, with the changed line of (f).
  - **Files:** `shell/pages/review.html`, `settings.html`, `js/review.js`, `js/words.js`, `shell/page_tests/`, the prototype, `docs/ux-copy.md`.
  - **Tests first:** the button shows only for those points; writing by hand with no AI key saves a clause that is not re-checked; a saved clause shows after a reload and can be removed; a failed call shows the words of (d).
  - **Done when:** the page tests pass, and `scripts/copy_lint.py` shows 0 FAIL.
  - **Rules:** Spec 4.6, 14.1 row 10.
  - **Depends on:** S12D-M3-T4, S12D-M2-T6

### M4: a real review in the installed app

*The owner sees a real review in the installed app, and a signed private draft is built from the same commit.*

- [x] **S12D-M4-T1: version `0.10.0`**
  - **Build:** the version in its three places, and the docs that S12D changes.
  - **Files:** `pyproject.toml`, `src/clause_tracer/__init__.py`, `shell/clause_tracer_shell/lifecycle.py`.
  - **Tests first:** the test that compares the three places passes.
  - **Done when:** `check`, `package` and `window` pass on the pull request.
  - **Rules:** ADR 0014.
  - **Depends on:** M1, M2, M3
- [x] **S12D-M4-T2: the paid test (Owner)**
  - **Build:** the owner makes a new OpenRouter key with the credit limit of question 5 and no reset, installs the package of T1, starts it with `--data-dir` on a new folder (so the key that is already saved is not touched), types the key into the app, turns on the switch for the notes, starts the app again, and does five things with the sample contract: one full review, one Resume after Cancel, one clause rewrite, one new clause and one message rewrite. The planner writes the exact steps on one page first, and checks for free that the sample has a words label with a note, so that a note is really sent. Then the owner deletes the key at OpenRouter, and the amount that OpenRouter shows is added to the running total of the paid runs, so that the stop at $4.75 stays right. The page gives the command for that.
  - **Files:** the result in this plan and in testing strategy 7.5, with the amount that OpenRouter shows.
  - **Tests first:** passes when the review reaches ready to check, the resumed review does not send a finished step again (the log shows it), both rewrites and the new clause give a wording or a named reason, a saved request shows that a note was sent (it uses `words_text_v2` and holds the note), and no page shows a cost.
  - **Done when:** the owner says that it passed.
  - **Rules:** testing strategy 7.5. **It never starts without the owner's yes for this run.**
  - **First run (27 Dec 2026): not passed.** Two reviews on the installed package, 94 calls, $0.0284 in the saved replies; OpenRouter showed about $0.028. Good: a whole review, Cancel and Resume with no finished call sent twice, both rewrites and the new clause, Private mode on in every call. Not good: no note was sent, because the model was unsure about position 10 in both reviews, and the owner found the faults of T5 and T6.
  - **Second run:** on a package with T5 to T8, with the same key, one command that the owner starts, and a contract whose clause 11.1 is a clear walk-away, so that a note can be sent.
  - **The command:** `python -m clause_tracer.cli.paid_trial --data-dir DIR --run-limit 0.15`. It runs from source, with the engine of the installed package, because the installed engine has no spend guard. Before it, the owner opens the installed app once with `--data-dir DIR` on a new folder, adds the key in Settings and closes the app. The command then does every step by the requests of the window and prints ten lines, YES or NO, which it also saves in `DIR/result.txt`. The owner can open DIR in the installed app afterwards.
  - **It refuses before any call** when the folder has no key, already holds a review or is open in the app, when the run limit is above 0.15, and when the file with the total of the paid runs is missing or below the total of the first run. The guard counts each call in that file, so nothing is added by hand after this run. The amount that OpenRouter shows is compared with it.
  - **Second run (29 Dec 2026): 9 of the 10 lines were YES.** The owner started the command on `05d0119`, whose engine is the one of the installed package. The review reached ready to check, no finished call was sent again after the Cancel, position 10 was a walk-away, its note was sent in `words_text_v2` and in no other request, Private mode was on in every call, no hidden name was in a request, and the clause rewrite and the new clause gave a wording. The run added $0.0171 to the total, which is now $1.9410. The one NO was the message rewrite: the checks refused both replies, the second one only for an exclamation mark, a rule that the prompt and the retry note never told the AI. The app kept the first message, as it must.
  - **Corrected after it:** `message_rewrite_v3` tells the AI the rules, and the retry note says in plain words what to change. The checks did not change.
  - **The message, once more (30 Dec 2026): YES.** One message rewrite with the real service on the review of the second run, from source on `392c92a`, behind the spend guard. The first reply passed every check. It added $0.0006, so the total is $1.9416.
  - **Passed:** the owner accepted the paid test on 30 Dec 2026. The quality of the AI's words stays with stage 10.
  - **Depends on:** S12D-M4-T1; the second run also on S12D-M4-T7
- [x] **S12D-M4-T3: the draft release (Owner)**
  - **Build:** the tag `v0.10.0`, after the owner's yes; the checks of the files; the owner's signature, as in [S12C-M8](stage-12c-packaging-and-release.md). The draft stays private.
  - **Files:** None in the repo.
  - **Tests first:** the jobs of `release` are the final test.
  - **Done when:** all jobs passed and the signature is checked.
  - **Result (1 Jan 2027):** the tag `v0.10.0` is on `6de4d7a`. All jobs of `release` passed (run 53162485859), with the journeys of a person on Linux and Windows on exactly these files. The checksums of `SHA256SUMS` are the ones that GitHub gives for the files of the draft, and the attestation of each of the three downloads names the tag and the commit. The files were not downloaded for this check. The owner signed `SHA256SUMS`, and the signature is valid with the public key of the owner's GitHub page. The draft is private.
  - **Rules:** ADR 0014.
  - **Depends on:** S12D-M4-T2, S12D-M4-T11
- [x] **S12D-M4-T5: the faults that the paid test found, in the engine**
  - **Build:** the first run of T2 (27 Dec 2026) sent, stopped, resumed and wrote well, but it did not pass: no note was sent, and these faults showed. They are corrected before the second run.
    1. **One rule for words that the contract already sends.** A company name or a company finding is left as typed when the same words, in the same case and as whole words, still stand in the placeholder text of the contract: the AI has them already. It holds in `hide_names` (the short form "Agreement" of a title that was found as a company turned "this Agreement" into "this Development Services Agreement") and in `gate_text` (the role "Agency" was asked about as a new personal detail). People, addresses, ids and e-mails keep today's rule. The contract's own `find` step does not change.
    2. **A new clause is stored in the words that the user reads.** A confirmed item is put back before the save, as for a suggestion. Only the request holds the placeholder. The same in a Re-run.
    3. **Who wrote it.** `edit_new_clause` with the text of the pending AI clause keeps `WrittenBy.AI`, as `edit_suggestion` does.
    4. **Regenerate asks again.** The writing call of `rewrite`, `new_clause` and `message_rewrite` does not reuse a finished call when the user asks. The calls of a re-check, a Resume and a Re-run still reuse them. Confirm on a wording that is already there asks for no new wording.
    5. **The message rewrite knows the new clauses.** Today it drops the line of a new clause without a word, and "Use it" then loses it.
    6. **The rewritten message keeps its lines.** A new prompt version asks for it. A reply with fewer than half of the lines gets the one retry, and is accepted on the last try.
  - **Files:** `cli/names.py`, `cli/rewrite_gate.py`, `cli/new_clause.py`, `cli/runner.py`, `cli/rewrite.py`, `cli/message_rewrite.py`, `cli/serve/handlers_write.py`, `writing/`, `privacy/known_names.py`, their READMEs.
  - **Tests first:** one for each point. The journey through the real engine and the real pages is part of T7, because it needs answers that are scripted by step and a contract with a missing point.
  - **Rules:** ADR 0011, ADR 0016; Constitution D8, T11.
  - **Depends on:** S12D-M4-T2 (first run)
- [x] **S12D-M4-T6: the faults that the paid test found, in the window**
  - **Build:** text can be selected in the real window (`text_select`), so dragging across words works on the privacy page. "Output" shows for every review that is ready to check or done, because its page has the warning for unchecked labels. The dialog of a new clause shows its level. "Next unchecked" goes to the next label also when the answers are slow. Home shows Interrupted after a cancel. The line "Contains your wording only, no placeholders." shows only when code finds none in the text. Look: "Before" starts at the top of its card and keeps its lines, "After" takes the full width when there is no "Before", and the title of a point stays above its saved clause.
  - **Files:** `shell/clause_tracer_shell/window.py`, `shell/pages/`, `shell/page_tests/`, `shell/window_tests/`, the prototype, `docs/ux-copy.md`.
  - **Tests first:** one for each point; "Next unchecked" with held answers, seen red before the fix; the selection in the real window on GitHub.
  - **Rules:** Constitution T5, T6.
  - **Depends on:** S12D-M4-T2 (first run)
- [ ] **S12D-M4-T7: automatic tests of the whole app, on Linux**
  - **Build:** the owner asked for it on 27 Dec 2026, because the page tests with a fake engine did not find the faults of T5 and T6.
    1. **Inventory.** Every control and every status of every page, with the test that uses it: real engine, fake only, or none. Each control that changes or shows the user's data gets a test with the real engine.
       The first gap is known: Help and `ux-copy.md` 4.15 promise the keys `]`, `[`, `1`, `2`, `3` and Ctrl+F in the review, and the window has no code for them. They are built here.
    2. **Answers scripted by step.** A test engine that takes a list of answers for each step and gives the saved replies for the rest. The real replies of the first paid run are used where they fit. This brings the first saved real replies into the repo, which stage 10 held; they hold sample data only, and a check looks for keys and account ids.
    3. **Journeys**, each at normal speed and with every answer held for a moment: from a file to the report; an AI clause for a missing point whose wording has a finding, through Confirm, Use, reload, Output, Rewrite with AI and the report; cancel and resume; Re-run; the faults of point 6; a Word file, a PDF, a long contract, and names with accents.
    4. **After each step of a journey:** no `⟦` outside the views that show placeholders on purpose, no console error, no money amount, the expected buttons in view, nothing cut off or squeezed in a normal and in a small window. In every request: no name that the user confirmed as hidden. In the log: no contract text and no key.
    5. **The screen tells the truth.** Each switch: shown, saved, and followed by the engine, also after a reload and a restart; a failed save shows the old value. Each action: the status on its page, on Home, in the tab and in the store agree, during the action and after it. Progress follows the events of the engine: never backwards, never done too early, correct after a resume. Buttons work again after a failure or a cancel. A double click acts once.
    6. **Faults on the real pages:** no internet, refused key, no credit, provider error, the app killed in a review and in a save. The work is still there, the message is true, and no finished call is sent twice.
    7. **The installed app** on a hidden screen, on GitHub: real mouse and keyboard, a picture of each step, and a review made in 0.9.0 that opens after the new package is installed over it.
       **How (trial of 28 Dec 2026, passed):** the accessibility tree of the desktop (AT-SPI) gives each control of the installed window with its name and its place, and `xdotool` clicks there. The app gets no test hook, no debugging port and no `CT_SHELL_SELFTEST`. The screen is Xvfb with a small window manager (`openbox`), one D-Bus session and one unlocked keyring. A control is found by its role and its words, never by a fixed place. A wait is for a control or a text, never only for a time. A picture is saved after each step, also when a step fails.
       **Journey A, a new installation:** first start; "Check your own contract"; the sample contract through the file window of the desktop; the party "Karim Benali" is picked; the contract check; on the privacy page a drag across words selects them; the review runs to its end with the labels of Spec 14.5 (4 acceptable, 1 preferred, 3 unsure, 3 walk-away); the keys `]`, `[` and `1` work; a note is typed; To and From are filled in from the contract; "Copy message" puts the message on the real clipboard, with the real names and no `⟦`; "Save PDF" shows its warning first, then writes a PDF through the save window, and its text holds the names and the labels; the app is closed and started again; Home opens at once and shows the review, and the label that was confirmed and the note are still there.
       **Journey B, the update:** 0.9.0 is built from its tag in the job, and its `.deb` had the SHA-256 of the signed draft on 28 Dec 2026: `6c94009274a03cd1a0832b636fd2a23ce10f32e77b9cecb284e4fc9774132034`. The job prints a warning when it differs later, and goes on: a new patch version of Python on the build computer changes the package. Each version gets the saved replies made from its own files. 0.9.0 is installed, a review is made in it, one label is confirmed and one note is typed. The new `.deb` is installed over it (`dpkg-query` shows 0.9.0, then 0.10.0), with the same data folder and the same keyring. The review opens from Home with the same labels, the same confirmed label and the same note; one more label is confirmed, and it is still there after a restart.
       **Where:** `installer/drive_app.py` (the driver and the two journeys) and one more job in `package.yml` after `linux-build`. It never runs on a computer that a person uses.
  - **Rules:** Constitution T5, T6, T11. An expected result comes from the spec, `ux-copy.md` or the prototype, never from the code. The planner checks the expected results before the builder writes the tests.
  - **Done when:** all of it passes, and the same tests on commit `5c4e8e5` fail for each fault of T5 and T6 that they can reach. No known fault loses work, shows private data, shows a false status or blocks a step. Smaller faults are listed here.
  - **Results (28 Dec 2026):** the last explorer round used 4,234 controls from 12 start pages and found nothing; most walks stop at a depth of 6 screens. The new page tests ran on the pages and the engine of `5c4e8e5`: 165 of 436 failed there, and each fault of T6 has one that fails. The long journeys stop there at the first old fault, so the six faults of T5 are proven by the engine tests of #370: with their calls adapted to the old parameters, 21 of 105 failed, and each of the six faults has at least one that fails for the fault itself.
  - **The notes journey (29 Dec 2026, done):** `shell/page_tests/test_journey_notes.py`, on the real pages and the real engine, with a marked note on each position and position 10 judged a walk-away. With the switch off, as a new user finds it, no request holds a note. The switch is turned on in Settings by a click, the app is opened again, and a new review sends one note only: the one of position 10, in the note part of `words_text_v2`. Every label stays the same. It found no fault.
  - **Still open in this task, smaller points:** no journey on the real engine presses Re-run (the page tests of Re-run use the fake engine); no real reply of the first paid run is in the repo, the journeys use the hand-written ones (point 2); the inventory of point 1 is not a file in the repo; and the journeys through the pretend provider run at normal speed only.
  - **Met in part (1 Jan 2027), so the box stays open:** one known fault loses typed work. On New review, a pasted contract, and party names that the user typed, are saved only by Continue. "Copy a starter" opens another page before that, and they are gone on the way back. A chosen file is kept. It must be corrected before `1.0.0`. **Corrected after the draft (1 Jan 2027):** the window keeps the typed text in its memory while the starter is open. The draft `0.10.0` still has the fault.
  - **Smaller faults that stay:** "Open" on an interrupted review returns to Home, where Resume works; a party block that was added can't be removed; Contract check shows "Pages 0" for Word and text files; a search on Home with no match shows an empty list and no words; the name of a copied playbook is not decided.
  - **Not in it:** clicks on Windows (their own step, before the tag), and the quality of the AI's words (stage 10).
  - **Depends on:** S12D-M4-T5, S12D-M4-T6, S12D-M4-T8
- [x] **S12D-M4-T8: private data that continues on the next line**
  - **Build:** a name, a company, an address or an e-mail that a line break cuts is found as one item, as S9-M6-T6 did for numbers. A blank line, a heading and the start of a clause still end an item. The names that the user types as parties are found across a break too. Nothing that is found today is lost.
  - **How:** the code finders run a second time on a copy of the text of the same length, in which each soft line break is a space, and both results are joined before the overlaps are resolved. A break is soft when both lines hold words, the next line does not start a clause, the first line does not end in `.`, `:` or `;`, and the first line has at least 60 percent of the length of a full line (the 90th percentile of the lines that are not blank). An e-mail that is cut beside its `@` or before a dot of its domain is read across the break.
  - **Trial (27 Dec 2026):** 12 contracts of the CUAD set, first 25,000 characters each, wrapped at 80 characters, code finders only. Of 5,144 characters that are hidden without the wrapping, 168 were missed before the rule and none after it, and the rule hid no extra text.
  - **Known limit:** a name that is cut in a narrow column or in a short line is not joined.
  - **Tests first:** each kind cut at each of its spaces, in text and in the sample PDF; two different names on two lines stay two; a heading above a name is not joined to it; the golden files of the sample contracts do not change.
  - **Rules:** Spec 4.2; Constitution D1, T11.
  - **Depends on:** none

- [x] **S12D-M4-T9: the party fields are filled in from the contract**
  - **Build:** Spec 3 step 5 and `ux-copy.md` 4.3 say that the name and address of each party come from the contract's opening lines. The fields are empty today. The owner asked for it on 27 Dec 2026: fill in a field when the app is sure, and leave it empty when it is not.
    1. **The finder.** A pure function in `privacy` takes the text, the hidden and deleted places and the defined terms. It returns the parties in the order of the contract, each with a name, an address or none, and the role the contract gives it ("the Developer"). No AI, no network, no new pipeline step, nothing stored.
    2. **Sure** means one of two forms in the opening lines, before the first numbered clause: a "Parties" block with one numbered entry for each party, or "between X … and Y …". Each party must have a quoted role. When one party of the opening can't be read, no party is filled in. A blank such as `[Name]` or `____` is not a name. Hidden and deleted text is never read.
    3. **An address** is filled in only after clear words such as "of", "whose registered office is at" or "with its address at", and only when it holds a digit. It is the whole address as the contract writes it, with the country. Otherwise the name is filled in and the address stays empty.
    4. **The answer.** For a draft, `get_review` gives `review.draft.parties`: the saved parties when the user saved them, otherwise the found ones, with a mark that says which. Today a user who goes back from Contract check sees empty fields, although the names are saved.
    5. **The page.** What the user typed always stays, also when the answer comes later. Another file removes the values that the app filled in from the first one. Each block shows the party as the contract names it, as in the prototype. The words "Filled in from the contract's opening lines." show only when the app filled in every name on the page; the second sentence always shows.
    6. **Your party.** The contract doesn't say which party is the user, so the app doesn't guess. No party is picked at the start, and Continue stays off until the user picks one (question 11). A draft whose parties are saved shows the saved pick.
  - **Not in it:** "Picked last time" (Spec 3 step 5). It is not built, and it stays open.
  - **Tests first:** the Spec 14.5 sample; the "between" form; three parties; a template with blanks; a contract with no party opening; a party planted in hidden text; back from Contract check; typing before the answer comes; another file. The expected failure `test_the_parties_are_filled_in_from_the_contract` passes.
  - **Trial:** the finder runs once over the opening lines of the CUAD contracts on the planner's computer, code only, and each filled name is compared with the "Parties" answers of that set. A wrong name matters more than an empty field, because an item from the party details can't be unticked. Result (27 Dec 2026, first 6,000 characters of 510 contracts): 106 contracts were filled in, with 213 names. All 213 are the names of the answers. The other 404 stay empty.
  - **Rules:** Spec 3, 4.2 and 5 (never guess); Constitution B1, D1, T1, T11.
  - **Files:** `privacy`, `cli/serve`, the New review page, their READMEs, system design 6.1, the recorded page data.
  - **Depends on:** the correction of the privacy list after a change back (found on 27 Dec 2026, S12D-M4-T7)

- [x] **S12D-M4-T10: the promises on the screen**
  - **Build:** the planner compared the pages with the spec and `ux-copy.md` on 28 Dec 2026. The spec and the deck win at each point.
    1. **Start over** (Spec 4.2) makes a new draft from the same file and keeps the first review. It deleted the review before. One request, `start_over`. The practice review stays too.
    2. **Keep it** on Home restarts the clock, in every group of the list. It was a link to Settings, so the review was still deleted. One request, `keep_review`.
    3. **Read first** rows open: hidden text and the unedited starter in the column, a document that is not loaded in its dialog. A row counts as read after "Show me" or "Got it". The separate "Read" button goes away.
    4. **After an auto-delete** Home says what was deleted, also when it was deleted while the app was closed.
    5. **Dates on Home** have the forms of `ux-copy.md` 4.2, in the time of the computer.
    6. **Contract check** names the clauses of hidden text and the pages of unreadable text.
    7. **The re-run dialog** has the words of `ux-copy.md` 4.7 that are true today.
    8. **Found on the way:** a Private mode default or an auto-delete time that was changed in Settings reached the engine only after a restart, although Settings says that it applies now. The end of a run also wrote the old number of days back.
    9. **Hidden text with no mark on the page**, such as a Word comment, has its own sentence and “Got it”: nothing is outlined, and “Show me” had nothing to show.
  - **No change needed:** "Quote not marked on the page" (Spec 14.2, Detail). The window draws the contract from its text and marks each confirmed quote by its place in the text, so the mark is always there. Only the page boxes of the PDF can fail, and the full-contract PDF says so in its key.
  - **Not in it:** the party question of Re-run, "About 4 min left" on the running page, the summary "929 words go to [service]", and the question about variants of a name on the privacy page.
  - **Open, a small point:** a screen reader does not hear that a Read first row is read. It needs a word in `ux-copy.md`.
  - **Tests first:** one for each point, seen red before the correction.
  - **Rules:** Constitution T5, T6, T11.
  - **Depends on:** S12D-M4-T7

- [x] **S12D-M4-T11: automatic tests of the installed app, on Windows**
  - **Build:** the two journeys of S12D-M4-T7, point 7, on the app that the real installer put there: a new installation, and an update from 0.9.0. The owner decided on 30 Dec 2026 that GitHub's Windows computers do it.
  - **How:** the accessibility tree of Windows (UI Automation, through `pythonnet`, which pywebview already brings) gives each control, and a real mouse and real keys use it. No test hook, no debugging port, no new dependency. The journeys and their expected results are shared with the Linux driver, not copied. One more job in `package.yml`, after `windows`.
  - **Also:** a contract with Windows line ends, in a folder with a space and an accent in its name.
  - **Found by the trial (30 Dec 2026):** on Windows, "Continue" went back to Home, and so did every page of a review. pywebview gives the address of a page through .NET, which writes the `?` of a file address as `%3F`, so the guard did not know its own page. The earlier checks on Windows did not see it: they run a review through the bridge, on the first page. Corrected in `guard.py`.
  - **Built (1 Jan 2027):** `installer/journeys.py` (shared), `installer/drive_windows.py` and the job `windows-journeys` in `package.yml`. Passed on GitHub's Windows 2025 computers: the three journeys twice in a row on the same code (run 53139937547, re-run), and the Linux journeys through the `package` workflow (run 53139182227, `linux-journeys` passed).
  - **Not covered:** GitHub's computers run Windows Server 2025, not Windows 11 at home, with one screen and no display scaling. SmartScreen is not tested. The click-through by a person before `1.0.0` covers these.
  - **Rules:** Constitution T5, T6, T11.
  - **Depends on:** S12D-M4-T7

- [x] **S12D-M4-T4: close the stage**
  - **Build:** the status lines, the one list, part 9 with the measured times.
  - **Files:** the docs that the README names under "When the stage is done".
  - **Tests first:** `scripts/copy_lint.py` shows 0 FAIL, and every link resolves.
  - **Done when:** the pull request is merged.
  - **Rules:** WRITING_DOCS section 9.
  - **Depends on:** S12D-M4-T3

## 6. Open questions

| # | Question | Needed by task | Recommendation | Answer | Decided by |
| --- | --- | --- | --- | --- | --- |
| 1 | Do the label problems of stage 10 come before the public release? In the last full test (`base-3`), 60 of 110 labels matched the answer key, 44 were unsure (a few of them rightly) and 8 were wrong with confidence ([baseline](../stage-10-baseline.md)). The gate for planted walk-aways failed too. Spec 11 says that version 1 is done only when its gates pass | All | Yes. 12d ends with a private draft that sends. Then the label work, then the public `1.0.0`. The alternative is to publish sooner and print the measured accuracy; Spec 11 must then change | Yes: private sending, then the labels, then the public release ([system design 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging)) (26 Dec 2026) | Owner |
| 2 | Which model is the default? Spec 13 and ADR 0010 name Claude Sonnet 5.5; the ADR's note of 17 Dec 2026 names Claude Haiku 5.5 | S12D-M2-T2 | `anthropic/claude-haiku-5.5`. It is the only one tested on the ten contracts in private mode. One test pass of Sonnet costs more than the whole budget | `anthropic/claude-haiku-5.5` ([ADR 0010](../adr/0010-starting-models.md)) (26 Dec 2026) | Owner |
| 3 | The "why this matters" switch has no effect today. Build the sending, or take the switch away? Spec 11 says that no note is ever sent; Spec 6.2 allows these notes when the switch is on | S12D-M3-T1 | First recommendation: take it away. Now: build it, for the reason texts only, and send no note that holds an unconfirmed personal item. Spec 11 then says "no note on a label, and no "why this matters" note while the switch is off" | Build it in 12d, with that change to Spec 11 (26 Dec 2026) | Owner; the limits are the planner's, from Spec 8.1 |
| 4 | "Add a clause from a Missing list item": in this stage? | S12D-M3-T2 to T5 | First recommendation: later. Now: build it as its own kind of AI writing, with the checks of a rewrite | Build it in 12d (26 Dec 2026) | Owner |
| 5 | What is the spend cap of the paid test? The installed app has no spend guard of its own | S12D-M4-T2 | A new key with a credit limit of $0.25 at OpenRouter. The sample review cost about $0.02 before, and $1.90 of the $4.75 is spent | $0.25, on a new key with that credit limit (this plan, S12D-M4-T2). Each paid run still needs its own yes (26 Dec 2026) | Owner |
| 6 | What does the reply of the AI Act Service Desk change? It says that the maker of such an app is likely the provider, also when it is free. It does not say whether a rewrite that is copied as plain text needs a mark | None | Nothing now. The app already acts as if the project is the provider ([ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md)). Read the guidelines again before the public release. This is not legal advice | Nothing now ([ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md)) (26 Dec 2026) | Owner |
| 7 | The new texts: (a) the refusal `review_outdated`; (b) the report's private mode line when it is mixed; (c) the banner for one step; (d) the words for a failed call in the window; (e) the new clause; (f) the line under the notes switch | S12D-M1-T4, S12D-M1-T5, S12D-M2-T1, S12D-M2-T6, S12D-M3-T4, S12D-M3-T5 | (a) "The saved results of this review can't be used for a rewrite any more. Run the review again first. Nothing was sent." (b) "On for some steps, off for others" (c) "Mixed: step 2 ran in private mode, steps 3 and 4 didn't." (d), (e) and (f) the tables below | Yes, all of them. They go into the UX copy with the task that builds each one (26 Dec 2026) | Owner |
| 8 | The rule proposed at the end of 12c: look at the last run on `main` before the next merge. Is it in force? | All merges | Yes. It costs one look, and it would have shown a failure of 26 Dec 2026 before the next merge | No. When the checks of the pull request pass, that is enough (26 Dec 2026) | Owner |
| 9 | Does turning private mode off also resume the review? | S12D-M1-T5 | No. Two clicks: the user sees the change before anything is sent | No | Planner: Spec 8.2, privacy |
| 10 | Is a call that finished in private mode sent again after the change? | S12D-M1-T3 | No. Its reply is saved, and sending it again would show the text to a model that may keep it | No | Planner: Spec 8.2, privacy |
| 11 | When the app fills in the parties, must the user pick which one is theirs before Continue works? The first party of the contract is often the other side | S12D-M4-T9 | Yes. No party is picked at the start, and Continue stays off until one is. The question on the card already asks for it, so no new words are needed | Yes (27 Dec 2026) | Owner |

The words of question 7 (d):

| Code | Words |
| --- | --- |
| `no_key` | No OpenRouter key is saved yet. Add one in Settings, then try again. Nothing was sent. |
| `invalid_api_key` | OpenRouter didn't accept the key. Check it in Settings, then try again. |
| `no_credit` | Your OpenRouter credit ran out, or your key's limit is reached. Add credit or raise the limit, then try again. |
| `network_unavailable` | The AI service can't be reached. Check your internet connection, then try again. |
| `model_timeout` | The AI service took too long to answer. Try again. |
| `rate_limited` | The AI service is busy. Try again in a minute. |
| `no_private_model` | No private-mode model is available right now. Try again later. |

The words of question 7 (e) and (f):

| Where | Words |
| --- | --- |
| Button in the Missing list | Add this clause |
| Dialog title | Add a clause: [topic] |
| Under the title | The contract doesn't mention this. The AI aims for the preferred level of your playbook. |
| Line in the message | {topic}: the contract doesn't say. Could we add this clause? ‘{new clause}’ |
| Unsure, `NOT_MISSING` | The contract mentions this now, so the clause may not be needed. |
| Refusal, `not_missing_now` | The contract mentions this, so there is nothing to add. Rewrite the clause instead. |
| (f) Under the notes switch | Gives better explanations. Known names are replaced. A note with another name or address in it isn't sent, but the check can miss things. |

## 7. Done when

- [ ] Every task above is ticked. **Met in part:** T7 has one fault left, which moves to the work before `1.0.0`.
- [x] `scripts/check.sh` passes with no errors in CI.
- [x] Each touched module's README records its shapes (Constitution S3).
- [x] Every promise the stage touches has its test (Constitution T13).
- [x] The lines that state the project's status are updated.
- [x] The owner has been told what was built, and what the next stage should know.
- [x] Every deviation is recorded in section 10, and "Notes for the next stage" sums them up.
- [ ] A real review ran in the installed app, and the signed private draft `0.10.0` is built from the same commit. **Met in part:** the real review ran on an earlier commit. Section 10 says what changed after it.

## 8. Change log

| Date | Change | Why |
| --- | --- | --- |
| 26 Dec 2026 | S12D-M1-T2 refuses with `not_a_draft`, not `not_interrupted`, for a status that is not allowed. S12D-M1-T4: `step_modes` takes the names of the run's steps as `steps`. | The words of `not_interrupted` speak of resuming, and `not_a_draft` says the review was already sent, as the command line does. The rule of T4 that leaves out the other names needs the list of the run's steps, which the signature did not have. |
| 26 Dec 2026 | S12D-M1-T4 and T5: a stage with steps in both modes gives the banner “Private mode: On for some steps, off for others”, and a stage that is all on or all off gives the “Mixed” words. The Mixed banner can stand beside the playbook-changed banner. | The rule of the banner must show a split inside one stage, which the first build did not show. The owner's report words are the one wording for that case. The two banners are shown together, as the plan says. |
| 26 Dec 2026 | Extra task R (S12D-M2-T6): the Resume button of `running.html` sends `resume_review` in all five stopped states, as the Resume of Home does; the note of part 9 is removed. | Part 9 asked for this before sending opens. A Resume that only opened Home did not resume the review. |
| 26 Dec 2026 | S12D-M2-T3: `build_cli_env` sets the live client (`live_ai_client` in `_wiring.py`). The refusal `sending_closed` is removed from the code, the words, the exit codes, the ux-copy table and the pages. `require_ai` refuses with `no_key` when there is no client or no saved key. Expected values changed, each named: `test_start_with_no_client_is_sending_closed`, `test_refused_rerun_does_not_reset_the_checks`, `test_rewrite_without_a_client_is_sending_closed` and `test_rewrite_message_without_a_client_is_sending_closed` (now `..._is_no_key`, expect `no_key`); `test_send_with_a_stored_key_but_no_client_is_no_key`, `test_resume_without_a_client_is_no_key`, `test_send_without_an_ai_client_is_no_key_and_keeps_the_status`; `test_refusal_exit_codes` loses the `sending_closed` row; protocol contract tests now expect `no_key` (names changed); `test_rerun_without_a_key_shows_the_words` expects the `no_key` words; `test_rerun_other_error_goes_to_the_error_page` uses `not_ready_to_rerun` as its input, since `no_key` has words now; `test_the_plain_env_has_no_live_client` (renamed). | Plan S12D-M2-T3 ("Build"): the window and the command send with the saved key. A missing client and a missing key give one word, `no_key`. |
| 26 Dec 2026 | S12D-M2-T3 (test): `--saved-replies` never builds the live client, tested with a factory that raises; the live client sends through a fake transport; no key means no request. | Plan T3 tests. |

## 9. Notes for the next stage

**What was built.** The installed app sends a real review with the user's own OpenRouter key, on Linux and Windows. Private mode can change in a stopped review, the notes switch works, and a missing point can get a new clause. The app fills in the parties from the contract's opening lines. The owner accepted the paid test on 30 Dec 2026, and the signed private draft `0.10.0` is on GitHub. A program now uses the installed app like a person, on both systems, in the `package` workflow.

**What differs from the outline.** Milestone 4 was planned as one paid test and one draft. The first paid test found faults that the page tests with a fake engine could not see. So the milestone also got tests of the whole app (T7 and T11) and the corrections that they led to (T5, T6, T8, T9 and T10).

**Measured times** (from the history of `main`, in the owner's local time)

| Part | When | Time by the clock |
| --- | --- | --- |
| Milestone 1 merged | 26 Dec, 18:15 | Not measured from its start |
| Milestone 2 | to 26 Dec, 21:04 | About 3 hours |
| Milestone 3 | to 27 Dec, 05:55 | About 9 hours |
| The first paid test and its first corrections | 27 Dec, 06:12 to 09:11 | About 3 hours |
| Tests of the whole app, and the faults that they found | 27 Dec, 09:11 to 29 Dec, 12:44 | About 2 days |
| The second paid test, its corrections, and the message once more | 29 Dec, 12:44 to 30 Dec, 15:06 | About 1 day |
| Tests on Windows | 30 Dec, 15:06 to 1 Jan, 15:58 | About 2 days, with a stop at the weekly limit of the builder |
| The tag, the draft and the signature | 1 Jan, 16:40 to 17:55 | About 1 hour |

These times hold nights and waiting. The tokens of each model were not measured.

**The largest waste, and one proposed rule.** Milestone 4 took about 5 of the 6 days. Most of it went into faults that were older than this stage and showed only when a person, or a program that acts like one, used the whole app. **Proposed, for the owner:** a milestone that changes what a person can do in the window also adds that step to a journey through the installed app or the real engine, in the same pull request.

**What the next stage should know**

- `v0.10.0` is used. The next build needs a new version number.
- The installed app has no spend limit of its own. The running total of the paid runs is $1.94 of $4.75.
- The quality of the AI's words and the labels stay with [the open problems of stage 10](../stage-10-open-problems.md).
- The types of the code are checked by `check` only. A builder that skips `mypy` loses a whole run of the checks: this cost about 40 minutes on 1 Jan 2027.
- 0.9.0 cannot go past the first page of a review on Windows, because of the fault that T11 found. It was never public.
- **Correct before `1.0.0`:** a pasted contract and typed party names were lost when the user opened "Copy a starter" before Continue (S12D-M4-T7). Corrected on `main` on 1 Jan 2027, but not in the draft `0.10.0`.
- `package.yml` does not start for a pull request that changes only `src/`. So the journeys in the installed app do not run there. Start the workflow by hand before such a change is merged, when it can change what a person sees.
- Each known fault is in the README of its module, under "Known limits": [`shell`](../../shell/README.md#known-limits), [`installer`](../../installer/README.md#known-limits), [`cli`](../../src/clause_tracer/cli/README.md#known-limits) and [`checking`](../../src/clause_tracer/checking/README.md#known-limits). [The list of the README](README.md#open-questions-gaps-and-known-limits) points to them.

## 10. Deviations from the plan

| Date | Task | What the build does differently | Why | Behaviour changed |
| --- | --- | --- | --- | --- |
| 1 Jan 2027 | S12D-M4-T3 | The draft is built from `6de4d7a`. The last whole review with the real service ran on `05d0119`, from source with the engine of the installed package, and one message rewrite ran on `392c92a`. After the review, the app changed in three places: names in files with Windows line ends (#384), the prompt of the message rewrite (#385), and the page guard on Windows (#387). | Each was found at the end, and another paid review would test the same calls again. The release jobs ran a whole review on saved replies on both systems, on the files of the draft. | None after the draft. |
| 1 Jan 2027 | S12D-M4-T7 | The list of every control is not a file in the repo, no real reply of the first paid run is in the repo, no journey on the real engine presses Re-run, and the journeys through the pretend provider run at normal speed only. | The owner wanted a working app first. The tests that exist cover the faults of T5 and T6. | None. |
| 30 Dec 2026 | S12D-M4-T2 | The accepted run was made by `paid_trial` from source, with the spend guard, and not by hand in the installed app. The first run, on 27 Dec 2026, was made in the installed app. The key of the test was kept. | The installed app has no spend guard. The owner decided to keep the key. | None. |
| 1 Jan 2027 | S12D-M4-T11 | The update on Windows starts from a draft made in 0.9.0, not from a finished review as on Linux. | 0.9.0 sends a review page back to Home on Windows, so no review can be finished in it. | None. |
| 26 Dec 2026 | S12D-M2-T5 | The fix is a wrapper of the window's `evaluate_js` (`shell/clause_tracer_shell/late_answers.py`), not a change of `api.py` or `bridge.js`. It drops only the `JavascriptException` of an answer whose page has gone; every other error still raises. A window test shows the error without the wrapper and none with it. | pywebview gives the answer back after `next_events` has returned, so its return value cannot stop the error. | None. |
| 26 Dec 2026 | S12D-M3-T4 | Planner fixes: a Re-run gates a new clause's text before any call (unconfirmed name: not re-checked, no call); an unsure clause keeps its flags with no call; a position whose match failed is not missing (only `NothingFound` is missing) and its clause is not re-checked; a clause whose position left the playbook is not re-checked; a typed new clause is not scanned for numbers (the check for references and two clauses stays); a write whose reply is unusable twice is refused as `nothing_usable` and saves nothing (a new clause has no earlier text to keep). Test changed by name: `test_an_unreadable_reply_twice` (T3) now expects `nothing_usable`; `test_a_typed_number_nobody_gave` (T3) now expects a typed number to be kept, not scanned. The whole-run test is still not written. | Planner answers, 26 Dec 2026. | None to existing output. |
| 26 Dec 2026 | S12D-M3-T4 | Added to pinned lists, by name only: `test_handlers_view` key list (`new_clauses`), `test_written_by` (`ReportSuggestion.topic`), `test_report_layout` (`suggestion_line.new_clause` in its template), `test_only_a_user_sends` (four new methods, one refusal). `test_message` coverage (`line.new_clause` has no row in the golden case table, so the coverage test adds it by name; the golden table is unchanged). Report line for a new clause is `{topic}: {text}`, with no words of its own (planner, 26 Dec 2026). Typed clauses run the name gate before the scans. The whole-run test gives scripted replies to one words position, the rewrite, the new clause and the message, the same in every run. | The plan does not name these. | None to the existing output. |
| 26 Dec 2026 | S12D-M3-T3 | `step_ai_caller` gets `prompt_steps` as well as `saved_as`: the request is `new_clause` while the model is the rewrite step's, which the runner's check needs. The new-clause scan context sets `instruction_given`, which only switches off the rewrite's added-sentence rule, because a new clause has no old text. An unreadable reply twice gives `edit_not_applied` with empty text (a choice of the builder, to confirm). The test for a defined term that is a confirmed name is not written yet. `NotRewritable` gets `not_missing_now`. | The plan does not name the prompt-step argument, the scan flag or the unreadable-reply flag. | None for existing rewrites. |
| 26 Dec 2026 | S12D-M3-T2 | Migration 4 adds `new_clauses`. The planner's answer changed the two `PRAGMA user_version` assertions from 3 to 4 and added the test for a version 3 store. Four more number-only assertions moved with the migration count, and nothing else in them changed: `test_migration_makes_a_numbered_backup_first` (version 4 in the backup, 5 at the end), `test_existing_backup_is_kept` and `test_failed_backup_leaves_no_backup` (the backup file of the extra migration is `backup-v4`), `test_newer_schema_is_refused` (`known` is 4) and `test_failed_migration_changes_nothing` (version 4). The pinned lists gained the names of the plan only: `RawKind` (done in T1), and the `ReviewStore` port names in `core/tests/test_ports.py`, with its stub. | The planner's answer of 26 Dec 2026 covers the schema version. | Store schema version 4. No existing row moves. |
| 26 Dec 2026 | S12D-M3-T1 | `StepSpec` gets three fields that the plan did not name: `optional_raw_inputs` (hashed only when a record exists), `context_raw_inputs` (the party details), and `optional_prompt_hash` (the hash of `words_text_v2`). The party details and the prompt hash join the key only when a `WHY_NOTES` record exists. The enum list and the RawKind row of system design 3.4 get `WHY_NOTES` (and the two missing names `CLAUSE_FIX` and `WARNING_READ`). | The planner's answer of 26 Dec 2026: a change of the parties or of the prompt must not leave an old text, and today's keys must not move. | Code and docs. No behaviour change for a review without notes. |
| 26 Dec 2026 | S12D-M2-T1 | The stale-step tests make a step stale by changing its prompt version and the model. A model change alone reuses the finished outputs, by design (section 4). | The test needs a step that is really stale. | None. |
| 26 Dec 2026 | S12D-M2-T6 | `edit_suggestion` saves the typed wording when there is no key or the call fails. The code checks still run, but the AI check is skipped. | Decided by the planner: the user's own words must not be lost, and nothing is sent. | Decided: keeps the save, sends nothing. |
| 26 Dec 2026 | S12D-M2-T6 | The key page and Settings showed the wrong-key state for any code without words, such as `rate_limited`. | Decided by the planner: only `key_rejected` is a wrong key. | Decided and built: a code with words shows its words, any other code opens the error page. |
| 26 Dec 2026 | S12D-M2-T3 | `require_ai` gives `no_key` also when a key is saved but the engine has no client. The words then say "No OpenRouter key is saved yet", which is wrong. | Only a test env with no client can reach this case: `build_cli_env` always sets the factory. | None in the product. The tests with a plain env accept `no_key`. |
| 26 Dec 2026 | S12D-M2-T6 | The waiting state of a rewrite dialog had no words in the plan or in `docs/ux-copy.md`. | Decided by the planner: "Checking the rewrite." on both dialogs, only while the call waits. | Decided and built; in ux-copy. |
| 26 Dec 2026 | S12D-M2-T3 | `check_key` and `set_key` (OpenRouter key check, not an AI step) are not in the stale-step guard. | They are not AI steps. | None. |
