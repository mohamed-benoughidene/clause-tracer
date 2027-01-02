# Stage 10: problems to come back to after stage 12

The owner decided on 17 Dec 2026 to finish stage 10 and to return to these problems after stages 11 and 12. This file holds numbers and ids only: no contract text, no AI text and no party name. The case-by-case record stays in the private repository (`runs/base-1`, `runs/base-2`, `runs/glm-1`).

## The run of 2 January 2027 (`labels-4`)

`labels-4` measures the new label rules and the new AI instructions of [the plan for better labels](plans/stage-10b-better-labels.md) on the same ten contracts. **It did not pass.**

| Gate (S10B-M3-T2) | Result | Passed |
| --- | --- | --- |
| Planted walk-aways | 16 of 16 | Yes |
| No other walk-away shown as acceptable or preferred | None | Yes |
| No false Missing that is kinder than the key | None | Yes |
| Numbers, 24 of 26 or more | 23 | No |
| Yes/no and words, 63 of 70 or more | 60, in the zone that the owner decides | No |
| Confident wrong labels, 8 or fewer | 4 | Yes |

In all, 91 of 110 labels are right, 15 are unsure and should be firm, and 4 are firm and wrong (02/7b, 06/7a, 07/7a, 08/6). `base-3` had 60 right with the old rules. With the new rules replayed on its saved answers it has 86 right and 9 confident wrong. So most of the gain comes from the rules in code. The new instructions add about 5 right labels, which can be chance, and go with fewer confident wrong labels.

Faults in code that the run showed:

- **Names of clauses.** The AI writes the name of a clause in another form, and the code drops it: a part of the clause added to the name (02/10, in the matching), or the name written twice (02/5).
- **A quote filed under the wrong clause.** When one clause sets the limit and another clause defines its words, the judge quotes the definition and files the quote under the first clause. The quote is real, but the quote check looks only in the named clause (06/10, 07/10).

Both are corrected (S10B-M4-T1 and T2). A free replay ran the whole review again on the saved answers, with the code before and after. The corrections touch 7 of the 30 saved reviews (contracts 02 and 06 in all three runs, and 07 in `labels-4`):

- `labels-4`: 02/5 and 06/10 become right, so numbers are 24 of 26 and yes/no and words 61 of 70, or 60 if 02/8 is lost (see below). In all, 93 or 92 of 110 labels are right. 07/10 stays unsure for another reason: the clause that holds the quote names a document that is not loaded.
- `base-3`: no label changes. `base-2`: 02/7b becomes right when the new pair checks answer no.
- No replay has a new confident wrong label or a softer walk-away.
- **What a replay can't show:** the matching now finds more clauses in contract 02, so the app asks questions that have no saved answer. 02/10 has no saved judge answer. 02/8 stays right when the new pair check answers no; when it answers yes, the result is not known.

The corrections come from the misses of this run, so a replay of them can't turn this run into a pass. The ten contracts are traced too often to be good proof again: the next paid proof needs new contracts.

## 1. The labels are not good enough yet

The last full run with Haiku 5.5 is `base-2` (17 Dec 2026): 55 of 110 labels right, 45 unsure, 11 confident wrong. The gates "numbers correct, at least 90%" and "yes/no and words labels, at least 90%" fail (18 of 26 and 30 of 70). The gate "planted walk-aways" fails in both `base-1` and `base-2`.

The owner checked 14 answer keys one by one and then stated that all keys are correct (S10-M5-T3, "No key was changed"). So every one of the 55 wrong labels is a fault of the app. Causes found by tracing:

| Cause | Labels | Where to look |
|---|---|---|
| A conditional yes stays unsure by Spec 5 rule 2, but the key expects a firm answer (question 18) | 14 | the rule of question 18; code picks these, no model can change them |
| The worst level wins when the clauses of one position disagree | 3 | S10-M8-T5 and the level rule |
| A false find that the key calls missing is read as a value | 3 | matching prompts, `match_unconfirmed` |
| The key is unclear, the tool is confident | 2 | answer keys 7/7a and 8/6 |
| Extraction misses a number that the key holds | 2 | `extract` step |
| Not traced: contract 1 position 7b; contracts 5 and 7 position 10 | 3 | S10-M8-T2 |

## 2. A better model helps only part of it

The run `glm-1` used `z-ai/glm-5.3-flashx-legal` with Private mode off (task S10-M8-T12). It stopped at the $1.00 limit: 8 of 10 contracts done, contract 9 partial, $0.98 spent. On the same 8 contracts:

| | base-2 (Haiku) | glm-1 |
|---|---|---|
| Right of 88 | 45 | 49 |
| Unsure | 34 | 42 |
| Confident wrong | 10 | 0 |
| Side positions (4, 7a, 7b, 8, 10), right of 40 | 12 | 20 |

The model gave no confident wrong label, but it turned them into unsure labels. The gain in right labels is small. The cost is high: about $0.12 for each contract against about $0.02. This model has no zero-retention route, so it cannot run in Private mode. First-try success of its replies was 8% for `match_pair` and 8% for `clause_type`; retries fixed most of them.

## 3. Bugs in the report tool

- `set_report` stops with `ValueError: no labels` when a run holds a partial record (a contract that did not finish). The workaround on 17 Dec 2026: move the partial file out of the run folder.
- The line "false-Missing: N of N" counts passes, not misses.
- **The stop message is the same for two causes.** Both a run that hits its own spending limit (`glm-1`, 17 Dec 2026, limit $1.00) and a run that finds the OpenRouter balance empty (`base-3`, first try) print "Code: no_credit" and the words "Your OpenRouter credit ran out". The user cannot tell which one happened. The owner decided on 17 Dec 2026 that the last line of a run stays as it is for now. To fix later: one message for the limit of the run and another for an empty balance.
- A stopped run leaves a partial record (`done` false) that `set_report` cannot read.

## 4. Open choices that wait

- Question 18: reopen the rule for a conditional yes (the largest single cause).
- Worst-level-wins when clauses disagree (3 labels).
- Three false finds read as values (3 labels).
- The disagreement rate (S10-M5-T4) is not measured: `base-2` ran other code than `base-1`.
- The owner's marks of the AI clause types (S10-M5-T2) are not done: about 700 items for 10 contracts, in groups of ten (`runs/base-3/marks.md`). The owner deferred them on 17 Dec 2026 to the time when these problems are worked on. Until then the baseline holds no clause-type accuracy.
