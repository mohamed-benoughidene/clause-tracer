# Stage 11 gated tasks: checks that need a real AI call

| | |
| --- | --- |
| Stage | 11, `writing` and the rest of `outputs` |
| Status | Draft. Written on 18 Dec 2026; the plan was accepted the same day. Nothing here runs until stage 10 closes and the owner says yes |
| Source | [Stage 11 plan](stage-11-writing-and-report.md), part 6 (open questions 2 and 12) |
| Rules | [AGENTS.md](../../AGENTS.md), "Paid AI runs have a hard budget"; [testing strategy](../testing-strategy.md) section 7.5 |

## 1. What this file is for

Stage 11 builds two functions that call the AI: `rewrite_with_ai` (milestone 3) and `rewrite_message_with_ai` (milestone 4). Their tests use a scripted fake. Two questions need a real reply, so they wait here. The `report` command makes no AI call and has no gated task.

## 2. Common precondition

Every check below waits for all of these:

1. Stage 10 is closed, and the owner has written the planned spend of each run below (open question 2 of the plan).
2. The spend guard is in place: the run goes through `python -m clause_tracer.cli.paid` with a run limit that the owner types.
3. The owner says yes in chat for that run. A yes for one run does not cover the next run.
4. An entry point exists that reaches the function. Stage 11 adds no `rewrite` or `message` command (open question 6), so the owner and the planner write this entry point with the planned spend, as a task in this file, before the first run. The entry point calls the function with the stored outputs of a finished review, prints no contract text and no money figure, and is not part of the `clause-tracer` command (open question 12).

## 3. The two checks

### 3.1 The rewrite set

- **Precondition:** the common precondition. The review is the Spec 14.5 sample, sent once with the real model of stage 10.
- **What it settles:** whether the real model returns edits that apply, and a rewrite that passes the checks of the new wording, for the clauses where a rewrite is allowed. The scripted fake cannot show this.
- **Run:** one rewrite for each clause that holds a walk-away or unsure position, with no instruction, then one with the instruction `Shorten it.` for one clause.
- **Pass condition:** for each rewrite, the saved state is `CHECKED` or `UNSURE` with a named flag, no edit text is outside the clause, and no placeholder is cut. The count of `EDIT_NOT_APPLIED` and `SCAN_FAILED` flags is written down.
- **Result:** Not run.

### 3.2 The message rewrite

- **Precondition:** the common precondition, and 3.1 has a result.
- **What it settles:** whether a real reply for the message rewrite passes the scan for new facts, names, numbers and clause references (the ADR 0016 scan), for each of the two tones, friendly and formal.
- **Run:** one message rewrite for each tone, on the sample with every label ticked.
- **Pass condition:** each rewrite is saved, or refused by the scan with a named reason. A saved message holds no new number, name or clause reference. The count of refused rewrites is written down.
- **Result:** Not run.

## 4. Spend

| Run | Planned spend | Decided by |
| --- | --- | --- |
| 3.1 The rewrite set | Left empty until stage 10 closes | Owner |
| 3.2 The message rewrite | Left empty until stage 10 closes | Owner |
