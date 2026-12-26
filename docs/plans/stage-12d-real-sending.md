# Stage 12d plan: real sending

| | |
| --- | --- |
| Stage | 12d, real sending in the installed app |
| Status | Draft |
| Branch | `feat/sending-mN-short-name`, one for each milestone |
| Accepted on | Not yet |
| Stage outline | [System design section 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging) |

This plan is written for the split that question 1 recommends. If the owner answers it another way, milestones 1 to 3 stay as they are, and the public release becomes milestone 4.

## 1. Goal

A person installs Clause Tracer, enters an OpenRouter key and gets a real review. The version is a signed private draft, `0.10.0`. It is not public yet.

## 2. Scope

### Builds

- **M1.** A free check that the packaged app reaches OpenRouter on both systems; the "Turn private mode off…" button of a stopped review, and the "Mixed" banner, on the review page and in the report.
- **M2.** Real sending in the window and in the command line, with a guard on what may send; slow answers and failed calls in the rewrite dialogs; a default model; no cost on the screen of the command line; the "why this matters" switch; the script error in the log.
- **M3.** One paid test by the owner in the installed app; the draft `0.10.0`.

### Leaves to later stages

If the owner accepts question 1, these move, in this order:

- **Stage 10, reopened with a plan of its own:** the [open label problems](../stage-10-open-problems.md).
- **The public release, a short plan after that:** the legal checks of Spec 10, the blind self-test, the click-through by a person on Windows, a real desktop session on Linux, "Add a clause from a Missing list item" (question 4), and `1.0.0`.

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
- [x] **The window gives up too early.** It waits 120 seconds for an answer (`client.py`), and one call to OpenRouter may read for 120 seconds, with new tries after that. S12D-M2-T7 closes this.
- [x] **A rejected key answers `key_rejected`,** and is not saved (`set_key` in `handlers_data.py`).
- [x] **A new installation has no model.** `default_model` is empty, and nothing refuses it.
- [x] **OpenRouter can limit one key.** A key with a credit limit answers 403 "Key limit exceeded" when it is used up ([OpenRouter, capping shared keys](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys), read through Context7). `failures.py` already turns that into `no_credit`.
- [ ] The last run of `check` on `main` is green before the first branch is cut.

## 5. Milestones and tasks

### M1: private mode can be turned off in a stopped review

*A review that stops because no private-mode model is free can go on without private mode, and the app says which steps ran how.*

- [ ] **S12D-M1-T1: the packaged app reaches OpenRouter (free)**
  - **Build:** `installer/check_service.py`, which starts the installed engine with `--data-dir` in a new folder and sends `set_key` with an invented key. The answer must be the error `key_rejected`, which means that OpenRouter was reached and refused the key. Every other answer is a failure; `network_unavailable` means that the packaged app cannot make a safe connection. It runs in `package.yml` on Ubuntu and on Windows, not in the jobs with no network. No contract and no real key is used.
  - **Files:** `installer/check_service.py`, `installer/tests/`, `installer/README.md`, `.github/workflows/package.yml`.
  - **Tests first:** the script passes on `key_rejected` and fails on every other answer, on a fake engine.
  - **Done when:** the `package` workflow passes on both systems.
  - **Rules:** testing strategy 8.
  - **Depends on:** None. It comes first: it is free, and it tests the largest unknown of the stage
- [ ] **S12D-M1-T2: change the mode of a stopped review**
  - **Build:** `ReviewStore.set_privacy_mode` accepts a review that is `DRAFT` or `INTERRUPTED`; any other status raises `ValueError`, as today. New request `set_private_mode {"review_id", "private_mode": "on" | "off"}` → `{"private_mode"}`. It refuses with `review_running` while that review runs, `practice_no_ai` for the practice review, and `not_interrupted` for any other status that is not allowed. It sends nothing and starts nothing. The window asks before "off"; the engine does not ask again. `privacy --review ID --private-mode on|off` works on a stopped review too, with its question.
  - **Files:** `core/ports.py`, `core/fakes.py`, `adapters/storage/review_store.py`, `cli/commands.py`, `cli/serve/handlers_run.py`, `cli/serve/methods.py`, `shell/clause_tracer_shell/allowed.py`, `tests/protocol/`, the READMEs, system design 6.1.
  - **Tests first:** both stores (the fake and the real one) allow Draft and Interrupted, and refuse Running, Ready, Done and Failed; the contract suite covers the answer and each refusal; no AI call is made.
  - **Done when:** the store contract tests and `tests/protocol` pass.
  - **Rules:** Constitution S3, T1; Spec 8.2.
  - **Depends on:** None
- [ ] **S12D-M1-T3: a finished call is not sent again**
  - **Build:** when the runner looks for the saved reply of a request, it also accepts a saved reply whose request differs only in `privacy_mode`. The saved record keeps its own mode.
  - **Files:** `cli/runner.py`, `cli/tests/test_runner_ai.py`, `cli/README.md`.
  - **Tests first:** a step of three calls stops at the third with `NoPrivateModelError`; the mode goes to off; after resume the client gets one call, with the mode off. A request with another text is still sent.
  - **Done when:** the `cli` tests pass.
  - **Rules:** Constitution D1; Spec 8.2.
  - **Depends on:** None
- [ ] **S12D-M1-T4: which steps ran in private mode**
  - **Build:** in `core`, `step_modes(records: Iterable[AiRecord]) -> Mapping[str, PrivacyMode]`. A step is `OFF` when one of its calls was sent with the mode off, else `ON`. A step with no call is left out. `get_review_view` gets `private_modes: {step: "on" | "off"}` for the steps of the sent review only, not for rewrites. `ReportInput.private_mode` changes from `bool` to a new `ReportPrivateMode` with `ON`, `OFF` and `MIXED`; the report entry `mode.mixed` holds the words of question 7.
  - **Files:** `core/`, `cli/serve/handlers_view.py`, `cli/report_input.py`, `outputs/report_layout.py`, `outputs/templates/report.toml`, the READMEs, system design 3.4 and 6.1.
  - **Tests first:** all on, all off, mixed, one step with both, no records; the report shows each of the three words. The golden reports of today do not change.
  - **Done when:** the `core`, `outputs` and `cli` tests pass with no golden file changed.
  - **Rules:** Constitution S3, T11.
  - **Depends on:** None
- [ ] **S12D-M1-T5: the button, the dialog and the banner**
  - **Build:** on `running.html`, the state `no-private-model` gets the button "Turn private mode off…" and the dialog `private-off`, with the words of [ux-copy 4.6](../ux-copy.md). "Turn off" calls `set_private_mode`, shows the toast and changes the footer line. The user then presses Resume: turning the mode off sends nothing by itself. On `review.html`, the banner shows when `private_modes` holds both values. A stage counts as "didn't" when one of its steps is off. Only stages with an AI call are named, with the stage numbers of the running screen.
  - **Files:** `shell/pages/running.html`, `review.html`, `js/running.js`, `js/review.js`, `js/words.js`, `shell/page_tests/`.
  - **Tests first:** the button shows only in that state; Cancel changes nothing; "Turn off" makes exactly one request and does not resume; the banner for one step and for several on each side; no banner when all are equal.
  - **Done when:** the page tests pass, and `scripts/copy_lint.py` shows 0 FAIL.
  - **Rules:** Spec 8.2; ux-copy 1.1.
  - **Depends on:** S12D-M1-T2, S12D-M1-T4

### M2: sending opens

*With a saved key, the app and the command send a confirmed review. Nothing else sends.*

- [ ] **S12D-M2-T1: only a user's action may send**
  - **Build:** these requests may reach the AI service, and no other: `start_review`, `resume_review`, `rerun_review`, `rewrite_clause`, `edit_suggestion` and `rewrite_message`. In the command line: `send`, `resume` and `rerun`. When a request reads the saved steps of a finished review, it does so with a client that refuses. A step that is not saved any more gives the new refusal `review_outdated` (exit code USAGE), with the words of question 7. The three rewrite requests check this before their own call.
  - **Files:** `cli/serve/handlers_write.py`, `cli/refusals.py`, `cli/words.py`, `cli/paid_rewrite.py`, the pages that show a refusal, `docs/ux-copy.md`.
  - **Tests first:** one test calls every method of `methods.py` on a ready review with a client that counts, and fails when a method outside the list sends; a method that is added later and not listed fails too. A changed step version gives `review_outdated` and 0 calls for all three rewrite requests.
  - **Done when:** both tests pass, and each was seen to fail first.
  - **Rules:** Constitution T13; Spec 8.1.
  - **Depends on:** None
- [ ] **S12D-M2-T2: a new installation has a model**
  - **Build:** `DEFAULT_MODEL` in `cli/settings_file.py`, with the value of question 2. It is the default of the field, and an empty text in an existing file or in `set_settings` is read as it. `set_run.py` uses the same name.
  - **Files:** `cli/settings_file.py`, `cli/set_run.py`, `cli/README.md`, Spec 13 and 14.3, ADR 0010 (a dated amendment).
  - **Tests first:** no file, an empty value and a set value.
  - **Done when:** the `cli` tests pass.
  - **Rules:** ADR 0010.
  - **Depends on:** the owner's answer to question 2
- [ ] **S12D-M2-T3: the live client**
  - **Build:** `build_cli_env` sets `make_ai_client` to the `OpenRouterClient`, with `cancellable_sleep` and the key read at each call. `--saved-replies` still wins and never builds the live client. With no key, every sending request refuses with `no_key`. The code `sending_closed` is removed from the code, the pages, the words and the tests. The paid tools keep their spend guard.
  - **Files:** `cli/_wiring.py`, `cli/commands.py`, `cli/refusals.py`, `cli/words.py`, `cli/paid.py`, `cli/paid_rewrite.py`, `cli/serve/`, `shell/pages/js/`, `tests/protocol/`, `shell/README.md`, the READMEs, `docs/ux-copy.md`, system design 6.4.
  - **Tests first:** the wired env sends through a fake transport; no key gives `no_key` and 0 calls; with saved replies the live client is never made; `git grep sending_closed` finds only old plans. The socket block of the test suite stays on, and no job of CI holds a key.
  - **Done when:** all checks pass on both systems.
  - **Rules:** Constitution S1, T13; ADR 0005.
  - **Depends on:** M1, S12D-M2-T1, S12D-M2-T2
- [ ] **S12D-M2-T4: no cost on the screen of the command line**
  - **Build:** the events that the command line writes to standard error carry none of the `MONEY_KEYS`. The log file keeps them ([stage 9, question 40](stage-09-openrouter-and-first-run.md#6-open-questions)).
  - **Files:** `cli/events.py`, `cli/engine.py`, their tests.
  - **Tests first:** a call with a cost: standard error holds no money key, the log holds it.
  - **Done when:** the `cli` tests pass, and the line is gone from the [one list](README.md#open-questions-gaps-and-known-limits).
  - **Rules:** Constitution T13.
  - **Depends on:** None
- [ ] **S12D-M2-T5: the "why this matters" switch**
  - **Build:** as question 3 recommends: the switch is taken off the Settings page, `set_settings` refuses `send_why_notes: true` with the `config` error, and a `true` in an old file is read as `false`. The note field of the playbook editor says only "Never exported."
  - **Files:** `shell/pages/settings.html`, `shell/pages/playbook-editor.html`, `shell/pages/js/settings.js`, `cli/settings_file.py`, `cli/serve/handlers_data.py`, `docs/ux-copy.md`, Spec 6.2, 8.1 and 14.3, the prototype.
  - **Tests first:** a playbook with a marked note runs a whole review, a rewrite and a message on the fake client, and no request holds the mark.
  - **Done when:** the tests pass.
  - **Rules:** Constitution T13; Spec 8.1.
  - **Depends on:** the owner's answer to question 3
- [ ] **S12D-M2-T6: the script error about `next_events`**
  - **Build:** first a test that changes the page while an answer of `next_events` is on its way, and shows the `JavascriptException`. Then the fix: a late answer for a page that is gone is dropped, with no line in the log. If the test cannot show the error in half a day, stop and tell the planner.
  - **Files:** `shell/clause_tracer_shell/api.py`, `shell/pages/js/bridge.js`, the window tests.
  - **Tests first:** as above; no event is lost for the page that comes after.
  - **Done when:** the `window` job passes and its log holds no `JavascriptException`.
  - **Rules:** Constitution T6.
  - **Depends on:** None
- [ ] **S12D-M2-T7: a real answer is slow, and a real call can fail**
  - **Build:** the window waits up to 600 seconds for `rewrite_clause`, `edit_suggestion` and `rewrite_message` (`REWRITE_SECONDS` in `client.py`); the other requests keep 120. Closing a rewrite dialog while it waits sends `cancel` for that review, and a late answer is dropped. While it waits, the dialog shows its waiting state and stays usable. The codes of question 7 (d) show their words inside the dialog, and the typed instruction stays. For Send, Resume and Re-run, `no_key` shows its words on the page. Any other code opens the error page, as today. On the key page, `network_unavailable` and `model_timeout` show the words of (d), not "wrong key".
  - **Files:** `shell/clause_tracer_shell/client.py`, `api.py`, `shell/pages/js/output.js`, `review.js`, `privacy-check.js`, `running.js`, `index.js`, `words.js`, `shell/page_tests/`, `docs/ux-copy.md`.
  - **Tests first:** with a client that waits, an answer after the old limit still arrives (the limit is passed in, so the test takes under a second); closing the dialog sends one `cancel`, and no new try starts after it; each code of (d) shows its words, and the instruction is still there.
  - **Done when:** the shell and page tests pass.
  - **Rules:** Constitution I15, T5.
  - **Depends on:** S12D-M2-T1

### M3: a real review in the installed app

*The owner sees a real review in the installed app, and a signed private draft is built from the same commit.*

- [ ] **S12D-M3-T1: version `0.10.0`**
  - **Build:** the version in its three places, and the docs that S12D changes. Read the last run on `main` before the merge.
  - **Files:** `pyproject.toml`, `src/clause_tracer/__init__.py`, `shell/clause_tracer_shell/lifecycle.py`.
  - **Tests first:** the test that compares the three places passes.
  - **Done when:** `check`, `package` and `window` pass, and `main` is green after the merge.
  - **Rules:** ADR 0014.
  - **Depends on:** M1, M2
- [ ] **S12D-M3-T2: the paid test (Owner)**
  - **Build:** the owner makes a new OpenRouter key with the credit limit of question 5 and no reset, installs the package of T1, starts it with `--data-dir` on a new folder (so the key that is already saved is not touched), types the key into the app, and does four things with the sample contract: one full review, one Resume after Cancel, one clause rewrite and one message rewrite. The planner writes the exact steps on one page first. Then the owner deletes the key at OpenRouter, and the amount that OpenRouter shows is added to the running total of the paid runs, so that the stop at $4.75 stays right. The page gives the command for that.
  - **Files:** the result in this plan and in testing strategy 7.5, with the amount that OpenRouter shows.
  - **Tests first:** passes when the review reaches ready to check, the resumed review does not send a finished step again (the log shows it), both rewrites give a wording or a named reason, and no page shows a cost.
  - **Done when:** the owner says that it passed.
  - **Rules:** testing strategy 7.5. **It never starts without the owner's yes for this run.**
  - **Depends on:** S12D-M3-T1
- [ ] **S12D-M3-T3: the draft release (Owner)**
  - **Build:** the tag `v0.10.0`, after the owner's yes; the checks of the files; the owner's signature, as in [S12C-M8](stage-12c-packaging-and-release.md). The draft stays private.
  - **Files:** None in the repo.
  - **Tests first:** the jobs of `release` are the final test.
  - **Done when:** all jobs passed and the signature is checked.
  - **Rules:** ADR 0014.
  - **Depends on:** S12D-M3-T2
- [ ] **S12D-M3-T4: close the stage**
  - **Build:** the status lines, the one list, part 9 with the measured times.
  - **Files:** the docs that the README names under "When the stage is done".
  - **Tests first:** `scripts/copy_lint.py` shows 0 FAIL, and every link resolves.
  - **Done when:** the pull request is merged and `main` is green.
  - **Rules:** WRITING_DOCS section 9.
  - **Depends on:** S12D-M3-T3

## 6. Open questions

| # | Question | Needed by task | Recommendation | Answer | Decided by |
| --- | --- | --- | --- | --- | --- |
| 1 | Do the label problems of stage 10 come before the public release? In the last full test (`base-3`), 60 of 110 labels matched the answer key, 44 were unsure (a few of them rightly) and 8 were wrong with confidence ([baseline](../stage-10-baseline.md)). The gate for planted walk-aways failed too. Spec 11 says that version 1 is done only when its gates pass | All | Yes. 12d ends with a private draft that sends. Then the label work, then the public `1.0.0`. The alternative is to publish sooner and print the measured accuracy; Spec 11 must then change | | Owner |
| 2 | Which model is the default? Spec 13 and ADR 0010 name Claude Sonnet 5.5; the ADR's note of 17 Dec 2026 names Claude Haiku 5.5 | S12D-M2-T2 | `anthropic/claude-haiku-5.5`. It is the only one tested on the ten contracts in private mode. One test pass of Sonnet costs more than the whole budget | | Owner |
| 3 | The "why this matters" switch has no effect today. Build the sending, or take the switch away? Spec 11 says that no note is ever sent; Spec 6.2 allows these notes when the switch is on | S12D-M2-T5 | Take it away for version 1. Notes are not checked for personal data, and no test shows that they help | | Owner |
| 4 | "Add a clause from a Missing list item": in this stage? It needs a new kind of AI writing with its own checks and a paid test. The message already asks for a missing point | None | Not in 12d. Decide it again in the plan of the public release | | Owner |
| 5 | What is the spend cap of the paid test? The installed app has no spend guard of its own | S12D-M3-T2 | A new key with a credit limit of $0.25 at OpenRouter. The sample review cost about $0.02 before, and $1.90 of the $4.75 is spent | | Owner |
| 6 | What does the reply of the AI Act Service Desk change? It says that the maker of such an app is likely the provider, also when it is free. It does not say whether a rewrite that is copied as plain text needs a mark | None | Nothing now. The app already acts as if the project is the provider ([ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md)). Read the guidelines again before the public release. This is not legal advice | | Owner |
| 7 | The new texts: (a) the refusal `review_outdated`; (b) the report's private mode line when it is mixed; (c) the banner for one step; (d) the words for a failed call in the window | S12D-M1-T4, S12D-M1-T5, S12D-M2-T1, S12D-M2-T7 | (a) "The saved results of this review can't be used for a rewrite any more. Run the review again first. Nothing was sent." (b) "On for some steps, off for others" (c) "Mixed: step 2 ran in private mode, steps 3 and 4 didn't." (d) the table below | | Owner |
| 8 | The rule proposed at the end of 12c: look at the last run on `main` before the next merge. Is it in force? | All merges | Yes. It costs one look, and it would have shown a failure of 26 Dec 2026 before the next merge | | Owner |
| 9 | Does turning private mode off also resume the review? | S12D-M1-T5 | No. Two clicks: the user sees the change before anything is sent | No | Planner: Spec 8.2, privacy |
| 10 | Is a call that finished in private mode sent again after the change? | S12D-M1-T3 | No. Its reply is saved, and sending it again would show the text to a model that may keep it | No | Planner: Spec 8.2, privacy |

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

## 7. Done when

- [ ] Every task above is ticked.
- [ ] `scripts/check.sh` passes with no errors in CI, and `main` is green.
- [ ] Each touched module's README records its shapes (Constitution S3).
- [ ] Every promise the stage touches has its test (Constitution T13).
- [ ] The lines that state the project's status are updated.
- [ ] The owner has been told what was built, and what the next stage should know.
- [ ] Every deviation is recorded in section 10, and "Notes for the next stage" sums them up.
- [ ] A real review ran in the installed app, and the signed private draft `0.10.0` is built from the same commit.

## 8. Change log

| Date | Change | Why |
| --- | --- | --- |
| None | | |

## 9. Notes for the next stage

None yet.

## 10. Deviations from the plan

| Date | Task | What the build does differently | Why | Behaviour changed |
| --- | --- | --- | --- | --- |
| None | | | | |
