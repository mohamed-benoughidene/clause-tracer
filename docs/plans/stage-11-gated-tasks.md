# Stage 11 gated tasks: checks that need a real AI call

| | |
| --- | --- |
| Stage | 11, `writing` and the rest of `outputs` |
| Status | Accepted on 19 Dec 2026 (section 5, with the limits $0.07 and $0.03). Nothing here runs without the owner's yes for that run |
| Source | [Stage 11 plan](stage-11-writing-and-report.md), part 6 (open questions 2 and 12) |
| Rules | [AGENTS.md](../../AGENTS.md), "Paid AI runs have a hard budget"; [testing strategy](../testing-strategy.md) section 7.5 |

## 1. What this file is for

Stage 11 builds two functions that call the AI: `rewrite_with_ai` (milestone 3) and `rewrite_message_with_ai` (milestone 4). Their tests use a scripted fake. Two questions need a real reply, so they wait here. The `report` command makes no AI call and has no gated task.

## 2. Common precondition

Every check below waits for all of these:

1. The owner has written the planned spend of each run below (open question 2 of the plan). The owner lifted the wait for stage 10 on 18 Dec 2026: "I'm okay with it running right now, even if stage 10 did not finish yet." The risk that stage 10 still changes the shape of `run_steps` is accepted.
2. The spend guard is in place: the run goes through `python -m clause_tracer.cli.paid` with a run limit that the owner types.
3. The owner says yes in chat for that run. A yes for one run does not cover the next run.
4. An entry point exists that reaches the function. Stage 11 adds no `rewrite` or `message` command (open question 6), so the owner and the planner write this entry point with the planned spend, as a task in this file, before the first run. The entry point calls the function with the stored outputs of a finished review, prints no contract text and no money figure, and is not part of the `clause-tracer` command (open question 12).

## 3. The two checks

### 3.1 The rewrite set

- **Precondition:** the common precondition. The review is the Spec 14.5 sample, sent once with the real model of stage 10.
- **What it settles:** whether the real model returns edits that apply, and a rewrite that passes the checks of the new wording, for the clauses where a rewrite is allowed. The scripted fake cannot show this.
- **Run:** one rewrite for each clause that holds a walk-away or unsure position, with no instruction, then one with the instruction `Shorten it.` for one clause.
- **Pass condition:** for each rewrite, the saved state is `CHECKED` or `UNSURE` with a named flag, no edit text is outside the clause, and no placeholder is cut. The count of `EDIT_NOT_APPLIED` and `SCAN_FAILED` flags is written down.
- **Result:** Run on 19 Dec 2026 with the limit $0.07, by the planner, on the owner's word ("just run them yourself"). Review `efeef165` (contract-03 of the stage 10 set), not the sample: the sample reviews of 13 and 16 Dec had stale steps, and the tool refused them with `sending_closed` and spent nothing. Three rewrites were saved (two clauses, and one `Shorten it.` call): all three `CHECKED`. `EDIT_NOT_APPLIED`: 0. `SCAN_FAILED`: 0. Some calls needed a second or third try. Pass.

### 3.2 The message rewrite

- **Precondition:** the common precondition, and 3.1 has a result.
- **What it settles:** whether a real reply for the message rewrite passes the scan for new facts, names, numbers and clause references (the ADR 0016 scan), for each of the two tones, friendly and formal.
- **Run:** one message rewrite for each tone, on the sample with every label ticked.
- **Pass condition:** each rewrite is saved, or refused by the scan with a named reason. A saved message holds no new number, name or clause reference. The count of refused rewrites is written down.
- **Result:** Run on 19 Dec 2026 with the limit $0.03, on the same review. The formal tone was saved. The friendly tone was refused with the named reasons `filler_phrase` and `added_sentence`, after its retry. No saved message holds a new number, name or clause reference. Pass (a refusal with a named reason is a pass).

## 4. Spend

| Run | Planned spend | Decided by |
| --- | --- | --- |
| 3.1 The rewrite set | Run limit $0.07 (accepted by the owner, 19 Dec 2026; run, passed) | Owner |
| 3.2 The message rewrite | Run limit $0.03 (accepted by the owner, 19 Dec 2026; run, passed) | Owner |

The two limits add up to $0.10, the owner's cap for the whole stage 11 test (18 Dec 2026). A run that reaches its limit stops, and its result is partial.

## 5. The entry point (task S11-G-T1)

The owner and the advisor decided the shape on 18 Dec 2026. The owner accepts this task before it is built.

- **Build:** the module `src/clause_tracer/cli/paid_rewrite.py`, started with `python -m clause_tracer.cli.paid_rewrite --run-limit <usd> --review <id> rewrite` or `... message`. It is not part of the `clause-tracer` command: no parser of `__main__.py` changes. It has `main(argv: Sequence[str] | None = None, *, env: CliEnv | None = None, client_factory: ClientFactory | None = None, ledger_file: Path | None = None) -> int`. It reuses `with_guard`, `ledger_path` and `SpendLedger` of `paid.py`, and the same `--run-limit` rule (required, more than zero).
- **Load the outputs with no AI client.** Open the engine with the plain env (as `rerun` does) and load the outputs with `run_steps(review_id, sent_steps_for(env, engine, row), engine.deps, flag)`. A stale stored step then refuses with `sending_closed` and spends nothing. Only the calls to `rewrite_with_ai` and `rewrite_message_with_ai` use a second engine opened on the guarded env (`with_guard`).
- **`rewrite` (check 3.1):** take the clauses of the stored labels that hold a walk-away or unsure position, once each, in the order of the split (the order of `parts.clauses`, not of the clause id as text). Call `rewrite_with_ai` with `instruction=None` for each. Then call it once more for the first clause with the instruction `Shorten it.`. Never confirm a `GateNeedsConfirmation`: print it as an outcome and go on. Print one line for each call: the clause id, the outcome (`saved`, `not_allowed` or `needs_confirmation`), the state, and the names of the flags. At the end print the counts: saved, `CHECKED`, `UNSURE`, `EDIT_NOT_APPLIED` and `SCAN_FAILED`.
- **`message` (check 3.2):** build the items with `ask_items` and `message_items`, tick every label position, and call `rewrite_message_with_ai` once for `Tone.FRIENDLY` and once for `Tone.FORMAL`, with `to_name`, `from_name` and `contract_name` set to `None`. Print one line for each tone: the outcome kind, and the refusal reason when there is one.
- **Output:** ids, kinds, states and flag names only. No contract text, no AI text, no name and no money figure (Spec 6.2). The lines are plain `print` text and need no row of `words.py`, as `python -m clause_tracer.cli.labels` does.
- **Files:** `src/clause_tracer/cli/paid_rewrite.py`, `src/clause_tracer/cli/tests/test_paid_rewrite.py`, and a line in `src/clause_tracer/cli/README.md`.
- **Tests first:** with `ScriptedAi` through `client_factory`, a temporary ledger and the helpers of `tests/test_stage11_rewrite.py`: `test_rewrite_calls_each_flagged_clause_once_and_shorten_once`, `test_a_stale_review_makes_no_paid_call` (the ledger stays empty and the exit code is the refusal), `test_the_output_has_no_contract_text_and_no_planted_name`, `test_message_runs_both_tones`, `test_a_run_that_reaches_its_limit_stops`.
- **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli/tests/test_paid_rewrite.py` passes, `lint-imports` passes, and `scripts/check.sh` exits 0. No real call is made.
- **Who runs it:** only the owner starts a paid run, with a limit that the owner types. The planner gives the exact commands after the build. Before the first run, check that the store holds a sent sample review whose steps are current. A fresh send of the sample is a third paid run with its own yes (about $0.02). The runs save suggestions and the message state into that review.
- **Depends on:** None
