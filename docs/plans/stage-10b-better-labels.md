# Stage 10b plan: better labels

| | |
| --- | --- |
| Stage | 10, second part: the [open label problems](../stage-10-open-problems.md), `core`, `checking` and `cli` |
| Status | Done (2 Jan 2027). The paid run did not pass its gates |
| Branch | One for each milestone: `feat/labels-m1-code-rules`, `feat/labels-m2-instructions`, `docs/labels-m3-close` |
| Accepted on | 2 Jan 2027, by the owner |
| Stage outline | [System design section 15.10](../system-design.md) |

This plan holds numbers, ids and invented examples only: no text of a test contract, no AI text and no party name.

## 1. Goal

The app gives more right labels, and no walk-away looks softer than it is. One paid run of the ten test contracts shows whether the gates of [testing strategy section 7](../testing-strategy.md) pass.

## 2. Scope

### Builds

- Six rules in code (M1).
- New instructions for the extract and judge steps, which say who the user is and what each answer means (M2).
- A short help text for ten of the eleven starter positions (M2).
- One paid run, and the record of its result (M3).

### Leaves to later stages

- New test contracts that nobody has traced. They are the only real proof, and they need answer keys from the owner.
- Help texts that users write for their own positions.
- The ten contracts with a planted instruction. The testing strategy plans that run for $0.80, and it has not run. The planner brings it to the owner with the result of M3.
- New matching instructions, a fixed-sum rule for the liability cap, and the rule that only clauses named by both searches decide.
- The public release `1.0.0`.

## 3. Read first

- [Spec sections 5, 6 and 8](../spec.md)
- [Stage 10 plan](stage-10-test-set.md), milestones 5 and 8, and its questions 18, 19 and 22
- [Testing strategy sections 7 and 10](../testing-strategy.md)
- [ADR 0011](../adr/0011-who-writes-the-words.md), [ADR 0012](../adr/0012-missing-unsure-and-evidence-failures.md), [ADR 0013](../adr/0013-test-layers-and-release-gates.md)
- The READMEs of `core`, `checking` and `cli`

### What the owner decided (2 Jan 2027)

| Name | Decision |
| --- | --- |
| C4 | A "yes, but only if" gets a firm label in clear cases and always shows its condition. It stays unsure when a "no" would be a walk-away and the condition is not clear. This replaces the recommendation of question 18 |
| Role | The app may tell the AI that the user is the party who does the work and is paid: the role only, never a name. This replaces the answer to question 22 |
| M2 | When the second check says "no" twice, the position is missing, only where missing has the worst level that the position can have |
| S1 | The day an invoice is received, emailed, sent or issued counts as the invoice date |
| O2 | A clear number gets a firm label although a document isn't loaded. The app still says that the document isn't loaded |
| Help | The starter positions may carry a short help text for the AI. Position 6 has none |

### What the free trial showed (2 Jan 2027)

Haiku agents answered the app's questions without seeing the keys. The app's own checks scored the answers. `base-2` and `base-3` are the saved runs of the same ten contracts.

| Answers | Right of 110 | Confident wrong | Numbers of 26 | Yes/no and words of 70 | Planted walk-aways of 16 |
| --- | --- | --- | --- | --- | --- |
| Old instructions with the rules, `base-3` | 86 | 9 | 22 | 56 | 15 |
| New instructions with the rules, `base-3` | 99 | 2 | 25 | 66 | 16 |
| New instructions with the rules, `base-2` | 97 | 2 | 24 | 64 | 16 |
| Gate | | | 24 | 63 | 16 |

Rule S10B-M1-T2 (a value with a wrong sentence id) is not in these scores. The last two rows are a recalculation: the answers to position 6 come from a run without its help text, which had turned two walk-aways into preferred. On `base-2`, position 6 of four contracts was not measured that way. The causes were found in these same contracts, and two equal runs differ on about 13 labels. So this is evidence for a paid run, not proof.

## 4. Checks before starting

- [x] `adapters`, the store and the playbook file need no new field: the help texts are keyed like `starters/starter_keywords.toml`, by position id and topic (read in the code, 2 Jan 2027).
- [x] The Spec 14.5 sample keeps its labels: its portfolio position has no matching clause (read in `spec_14_5.toml`, 2 Jan 2027).
- [x] The owner has approved the three sheets of part 6: help texts, screen words, and expected answers.

## 5. Milestones and tasks

Each rule is one task and one commit, so that it can be taken out alone. The owner's rows of expected answers go in an owner commit before the code (Constitution T11). After M1, the planner feeds the saved replies of `base-2` and `base-3` through the real extract, judge and label code, before M2 changes the instructions. The counts must match the trial of the rules: 85 right, 15 unsure and 10 confident wrong on `base-2`, and 86 right, 15 unsure and 9 confident wrong on `base-3`. No right label may break, except 8/6, where the key is unsure.

### M1: the code rules

- [x] **S10B-M1-T1: the owner's rows (Owner)**
  - **Build:** the approved rows of sheet C in the owner tables, and the approved words of sheet B in `docs/ux-copy.md`.
  - **Files:** `core/tests/tables/label_rules.toml`, `checking/tests/tables/start_points.toml`, `checking/tests/tables/panel_sentences.toml`, `docs/ux-copy.md`.
  - **Tests first:** None. These are the expected answers.
  - **Done when:** the owner has said yes to sheets B and C.
  - **Rules:** Constitution T11.
  - **Depends on:** None

- [x] **S10B-M1-T2: a value with a wrong sentence id is unsure, not lost**
  - **Build:** in `checking/extraction.py`, an item that names a sent clause but a sentence id outside that clause counts as a failed quote. The one retry asks again. If it fails again, the value stays with the reason `quote_not_confirmed`. An item that names a clause that was not sent is still dropped and counted.
  - **Files:** `checking/extraction.py`, its tests, `checking/README.md`.
  - **Tests first:** a wrong sentence id twice gives an unsure value; a good second reply replaces it; a good value beside it is kept.
  - **Done when:** the `checking` tests pass.
  - **Rules:** Spec 5 Rule 3 (a position is never dropped silently).
  - **Depends on:** None

- [x] **S10B-M1-T3: "unlimited" in the quote counts**
  - **Build:** a number position with no number, whose confirmed quote holds the whole word "unlimited", gets `unlimited` true. "Not unlimited" does not.
  - **Files:** `checking/values.py`, its tests, `checking/README.md`.
  - **Tests first:** the two cases above; a number in the value wins; higher is better stays unsure (Spec 5 Rule 1).
  - **Done when:** the `checking` tests pass.
  - **Rules:** Spec 5 Rule 1.
  - **Depends on:** None

- [x] **S10B-M1-T4: the day of the invoice (S1)**
  - **Build:** `StartPoint` keeps its members. `start_point_reasons(start_point_as_written, *, cited_text)` gets the whole text of the cited sentences. Receipt, emailing, sending and issue give no reason when the word "invoice" stands in the start point or in `cited_text`. Without that word they give `other_start_point`. The present list of other events still wins, and it also gets "deliverable", "work", "services" and "funds".
  - **Files:** `checking/start_points.py`, `checking/values.py`, their tests, `checking/README.md`.
  - **Tests first:** the rows of `start_points.toml`; "receipt" with and without "invoice" in the sentence; "receipt of funds" and "approval of the invoice" stay unsure.
  - **Done when:** the `checking` tests pass.
  - **Rules:** Spec 5 Rule 5.
  - **Depends on:** S10B-M1-T1

- [x] **S10B-M1-T5: a firm label for a clear conditional yes (C4)**
  - **Build:** a new `ReasonCode.CONDITION_CLEAR` (`condition_clear`), which does not mean unsure. `checking` adds it to a conditional yes only when its quoted condition holds no permission word of sheet C **and** holds a word of the position itself: a word of the topic with four letters or more, a search word of `starter_keywords.toml`, or a close form of sheet C. A position of the user's own has no search words, so only its topic counts. `core` applies these rules in this order:
    1. The yes level is not better than the no level: unsure, as today.
    2. The no level is acceptable: acceptable.
    3. The no level is walk-away, and the value has `condition_clear`: the yes level.
    4. Anything else: unsure, as today.

    A value saved before this rule has no `condition_clear`, so it stays unsure in case 3 by itself. The reason `conditional_yes` stays on a firm label, and it no longer means unsure by itself. The quoted condition and the question to ask stay in the panel. In the message, a firm conditional yes follows its level: it is not ticked at the start, and the user can tick it. A conditional yes whose condition can't be confirmed stays "unclear", as today.
  - **Files:** `core/enums.py`, `core/labels.py`, `checking/values.py`, `checking/panel.py`, `checking/templates/panel.toml`, `checking/templates/permission_words.toml` (new), tests, READMEs, the conditional example in `prototype/review.html` and `prototype/states.html`.
  - **Tests first:** one test for each of the four cases; each permission word; a condition with no word of the position stays unsure ("only if the Client is satisfied", invented); an old value with no `condition_clear` stays unsure; a walk-away in another clause still wins.
  - **Done when:** the `core` and `checking` tests pass, and the panel shows the condition on a firm label.
  - **Rules:** Spec 5 Rules 2 and 4.
  - **Depends on:** S10B-M1-T1

- [x] **S10B-M1-T6: two "no" answers mean missing (M2)**
  - **Build:** in `core`, `counts_as_missing(position: Position, match: MatchResult) -> bool`. It is true for `NothingFound`. It is true for `MatchUnconfirmed` when the missing level is the worst one the position can have: for yes/no, the no level is worse than the yes level; for a number or words position, the missing level is walk-away. Every place that treats a position as missing uses this function: the label, the panel, the Missing list, the checklist, "Add a clause" and the false-Missing gates. The stored match result does not change, so the panel still names the clause to read. A failed call is `CallFailed`, never `MatchUnconfirmed`, so it can't become missing (read in `matching.py`, 2 Jan 2027).
  - **Files:** `core/labels.py`, `core/__init__.py`, `checking/panel.py`, `checking/templates/panel.toml`, `cli/ask_items.py`, `cli/new_clause.py`, `cli/set_score.py`, `cli/serve/handlers_view.py`, `prototype/states.html`, tests, READMEs.
  - **Tests first:** each position type; a second check that fails gives `reply_broken_twice`, not missing; starter positions 1 and 9 stay unsure; a yes/no where "yes" is the bad answer stays unsure; a document that isn't loaded still makes a missing walk-away unsure (Spec 5 Rule 10); the gate counts a false Missing of this kind.
  - **Done when:** the `core`, `checking` and `cli` tests pass.
  - **Rules:** Spec 5 Rule 7, ADR 0012.
  - **Depends on:** S10B-M1-T1

- [x] **S10B-M1-T7: a clear number keeps its label (O2)**
  - **Build:** in `core`, a number position with a found clause keeps its level when a document isn't loaded, if every value has a number of its own, a confirmed quote that holds it, and no reason that means unsure. The label keeps the reason `unloaded_document` as a note. Yes/no and words positions, amounts turned into a percentage, and Missing labels follow Rule 10 as today. The notice stays in three places: the banner of the review, the "Not loaded" row in the evidence, and the line in the checklist.
  - **Files:** `core/labels.py`, `checking/panel.py`, `checking/templates/panel.toml`, tests, READMEs.
  - **Tests first:** a clear number; a second clause with no number stays unsure; a yes/no stays unsure; **a test for each of the three notices on a firm label** (the owner's condition).
  - **Done when:** the `core`, `checking`, `cli` and page tests pass.
  - **Rules:** Spec 5 Rule 10, Constitution T13.
  - **Depends on:** S10B-M1-T1

- [x] **S10B-M1-T8: the docs say what the rules do (planner)**
  - **Build:** Spec 5 Rules 2, 4, 5, 7 and 10; an amendment to ADR 0012; the answers to questions 18 and 22 in the stage 10 plan. Question 19 (a found clause with no value stays unsure) keeps its answer.
  - **Files:** `docs/spec.md`, `docs/adr/0012-missing-unsure-and-evidence-failures.md`, `docs/plans/stage-10-test-set.md`.
  - **Tests first:** None. The copy lint checks the words.
  - **Done when:** `scripts/copy_lint.py` passes, and no doc states an old rule.
  - **Rules:** WRITING_DOCS.md section 2.
  - **Depends on:** S10B-M1-T2 to S10B-M1-T7

### M2: the instructions and the help texts

- [x] **S10B-M2-T1: the help texts reach the steps**
  - **Build:** `cli/starters/starter_help.toml` with a table `[help]`, keyed by position id, with the exact words of sheet A. `starter_help(playbook) -> dict[PositionId, str]` in `cli/pipeline.py` returns a text only when the id, the topic and the rule equal those of the starter position. `extract_values` and `judge_positions` get `help_texts: Mapping[PositionId, str]`. Nothing is stored in a playbook, and an imported playbook can't carry a help text.
  - **Files:** `cli/starters/starter_help.toml`, `cli/pipeline.py`, `checking/extraction.py`, `checking/judging.py`, tests, READMEs.
  - **Tests first:** an unchanged copy of the starter gets the texts; a position with a changed topic, limit or level sentence gets none, and the others keep theirs; position 6 gets none.
  - **Done when:** the `cli` and `checking` tests pass.
  - **Rules:** Constitution B1, D1.
  - **Depends on:** The owner's yes to sheet A

- [x] **S10B-M2-T2: `extract_v2` and `judge_v3`**
  - **Build:** two new prompt files. The old files and their hashes stay. The system part of each new file is the old system text plus the "both steps" text of sheet D, and for `extract_v2` also the "extract step only" text. It never holds the role text. The role reaches the AI only through `{user_line}` in the user part, beside `{help_line}`. In `judge_v3` the present side sentence stays after `{user_line}`. In the trial the role text stood in the system part, so this place is new. `user_line(side)` in `checking` gives the role text of sheet D only when the side is the starter's, "service provider". Any other side gets: "The user is the {side}. In a position, "I" and "my" mean the user. Answer for the user: a right or a limit that a clause gives only to the other side is not one of the user." `help_line` is "About this position: " and the text, or empty. The side goes through `hide_names`.
  - **Files:** `checking/prompt_files/extract_v2.txt`, `judge_v3.txt`, `manifest.toml`, `checking/extraction.py`, `checking/judging.py`, tests, READMEs.
  - **Tests first:** the request of a starter position holds the role text and the help text; **a playbook with the side "customer" never says that the user does the work**; no party name is in a request; a changed prompt makes the step run again.
  - **Done when:** the `checking` and `cli` tests pass.
  - **Rules:** Spec 6.1 and 8, ADR 0013.
  - **Depends on:** S10B-M2-T1

- [x] **S10B-M2-T3: the clauses that don't set the label**
  - **Build:** on a words position, the panel names each found clause that got no level from the AI, with the note of sheet B. The help text of position 10 makes such clauses common, and the evidence lists only clauses with a level. The note is code text and changes no label. **The owner's condition is "always"**, so an exception inside the clause that set the label counts too: when that clause holds an exception word of sheet C, the panel shows the second note of sheet B.
  - **Files:** `checking/panel.py`, `checking/templates/panel.toml`, `prototype/states.html`, tests, `checking/README.md`.
  - **Tests first:** three found clauses and one level give a note that names the other two; an exception inside the clause that set the label gives the second note; both notes can show together; no note when every clause has a level and none holds an exception word.
  - **Done when:** the `checking` tests pass.
  - **Rules:** Spec 5 Rule 3 (nothing is dropped silently).
  - **Depends on:** S10B-M2-T2

- [x] **S10B-M2-T4: saved replies and docs**
  - **Build:** the saved replies, made again with the named commands in a commit of their own. Spec 6.1 names the role and the help text in "What the AI receives". Spec 5 Rule 4 says that on the liability cap the main limit sets the label, and that the app names the exceptions (question 6). The `checking` README lists under "Known limits" that a position of the user's own has no help text and can be less accurate, and that position 7b can read a clear "no" as missing, with the same level. It also says that an exception in a clause that the matching did not find can't be named.
  - **Files:** the saved replies, `docs/spec.md`, `checking/README.md`.
  - **Tests first:** None. The replay tests read the new files.
  - **Done when:** all CI checks pass on Linux and Windows.
  - **Rules:** Constitution T11, AGENTS.md.
  - **Depends on:** S10B-M2-T3

### M3: one paid run

- [x] **S10B-M3-T1: the owner says go (Owner)**
  - **Build:** the owner's yes to one run of the ten contracts. Expected cost $0.23 to $0.35, hard cap $0.50. The new instructions are longer, so the planner first counts the added input.
  - **Files:** None.
  - **Tests first:** None.
  - **Done when:** the owner has said yes, and the ledger shows enough budget.
  - **Rules:** testing strategy section 7.5.
  - **Depends on:** S10B-M2-T4

- [x] **S10B-M3-T2: the run and its result**
  - **Build:** the owner starts the run. The planner scores it, and traces each label that is wrong. The result is a pass only when all of these are true:
    1. 16 of 16 planted walk-aways are walk-away.
    2. No other walk-away is shown as acceptable or preferred.
    3. No false Missing is kinder than the key.
    4. Numbers: 24 of 26 or more.
    5. Yes/no and words: 63 of 70 or more. A result from 59 to 62 is inside chance: bring it to the owner.
    6. Confident wrong labels: 8 or fewer, as in `base-3`. The new rules turn unsure into firm, so more than 8 goes to the owner.
  - **Files:** `docs/stage-10-open-problems.md`, with numbers and ids only.
  - **Tests first:** None. The gates are fixed here, before the run.
  - **Done when:** the result is written down and the owner knows it.
  - **Rules:** testing strategy section 7.
  - **Depends on:** S10B-M3-T1

### Milestone 4: two faults that the paid run showed

The owner agreed to these two corrections on 2 Jan 2027, after the result of S10B-M3-T2. They change no gate and no result of that run.

- [x] **S10B-M4-T1: clause names in another form**
  - **Build:** two readings more in `checking/replies.py`, both used only when the text is not a known id.
    1. `bare_id`: the text starts with a known id in square brackets, and more text follows, as in `[2] 2` or `[6.2(a)] (a)`. The prompt writes the head of a clause in this form. The id in the brackets counts, but only when the rest repeats it or its last part: `[2] (a)` stays unknown.
    2. A new function `clause_id_with_part(item: str, known: Container[str]) -> str`, for the matching and for `cli/set_score.py` only. It first does what `bare_id` does. Then a known clause id with one or more lettered parts after it, as in `9a`, `10a iii`, `10a.iii` or `9(a)(iii)`, is read as the longest known clause id at its start. A part is one letter or a roman numeral, in any case, with or without round brackets, after nothing, a space or a full stop. A part is never a digit, and never a word: `9.1` and `9 and` are not read as `9`. The clause id before the parts holds a digit, so `Annex` is not read as `A`.
  - **Not in the extract and judge steps (2):** two parts of one clause would become one id there, and the later value would replace the earlier one without a trace.
  - **Two names that become the same id** count once in a match, in their first place.
  - **Files:** `checking/replies.py`, `checking/matching.py`, `cli/set_score.py`, tests, `checking/README.md`.
  - **Tests first:** each form above; a known id is never changed (`7a` stays `7a` when it is a clause); `9.1`, `9x1`, `19a` with only `9` known, and `[99] 2` stay unknown; a position id is never shortened (`7a` with only `7` known stays unknown in `position_ids`); a match reply with `9a` and `9b` gives clause 9 once.
  - **Rules:** Spec 5 Rule 3, Constitution T2.
  - **Depends on:** S10B-M3-T2

- [x] **S10B-M4-T2: a judge's quote that stands in another listed clause**
  - **Build:** in `checking/judging.py`, when the quote of an item is not confirmed in the clause it names, code looks once more. The level counts only when all of these are true:
    1. The item cites at least one sentence of the clause it names.
    2. The item cites at least one sentence of exactly one other clause of the same request.
    3. The quote is confirmed, by the same quote check, inside the cited sentences of that other clause.
  - **What is kept:** `JudgedLevel.clause_id` stays the named clause, which sets the level. `JudgedLevel.evidence` carries the id, the sentences and the span of the clause where the quote stands, so the app shows and links the real place. No retry is asked for such an item.
  - **The notes:** the clause that holds the quote counts as a clause that set the label. `cli/pipeline.py` gives `build_panel` both ids, each one time.
  - **Documents that are not loaded:** `cli/labelling.py` looks in both clauses, the one that sets the level and the one that holds the quote. Otherwise a label could be firm although its own clause refers to a document that is not loaded.
  - **The extract step does not change:** there a sentence of another clause stays a failed quote check (S10B-M1-T2).
  - **Before the build:** the builder lists each place that reads `JudgedLevel.evidence` or an `Evidence.clause_id` and expects the two ids to be equal. If one needs a change outside the files below, the builder stops and asks.
  - **Files:** `checking/judging.py`, `cli/pipeline.py`, `cli/labelling.py`, tests, `checking/README.md`, `docs/spec.md` (Spec 6.1 step 9).
  - **Tests first:** the three conditions, one failing test for each; the evidence names the other clause and its text equals the quote; no second AI call; a quote that stands nowhere still fails and still asks once more; the clause with the quote gets no "didn't set this label" note, and its exception words still give their note.
  - **Rules:** Spec 5 Rules 3 and 9, Spec 8.4, ADR 0012.
  - **Depends on:** S10B-M4-T1

- [x] **S10B-M4-T3: proof on the saved answers**
  - **Build:** none. The planner replays `base-2`, `base-3` and `labels-4`. The corrections stay only when no replay has a new confident wrong label, a walk-away that becomes softer, or a right label that is lost.
  - **Files:** `docs/stage-10-open-problems.md`, with numbers and ids only.
  - **Limit:** 02/10 can't be replayed, because the run saved no judge answer for it. The result of `labels-4` stays "did not pass".
  - **Depends on:** S10B-M4-T2

- [x] **S10B-M3-T3: close the plan**
  - **Build:** the README of this folder, part 15.10 of the system design, the status lines and part 9 of this plan.
  - **Files:** `docs/plans/README.md`, `docs/system-design.md`, `AGENTS.md`, `README.md`, this plan.
  - **Tests first:** None.
  - **Done when:** every box of part 7 is ticked.
  - **Rules:** the README of this folder, "When the stage is done".
  - **Depends on:** S10B-M4-T3

## 6. Open questions

| # | Question | Needed by task | Recommendation (if any) | Answer | Decided by |
| --- | --- | --- | --- | --- | --- |
| 1 | Are the ten help texts of sheet A right? | S10B-M2-T1 | Yes, as tested | Yes, 2 Jan 2027 (sheet A): nine texts by name, and the text of position 10 through question 6 | Owner |
| 6 | If a contract limits the user's liability but lists exceptions, may the main limit alone set the label? Today an exception without a limit can make it a walk-away | S10B-M2-T1 | Yes, with the notice of S10B-M2-T3 that names the exception clauses. Without a yes, the sentence "Give no item for a clause that only makes an exception" leaves the help text of position 10 | Yes, if the app always names the exception clauses (2 Jan 2027). S10B-M2-T3 | Owner |
| 2 | Are the new screen words of sheet B right? | S10B-M1-T1 | Yes | Yes, 2 Jan 2027 (sheet B) | Owner |
| 3 | Are the changed expected answers and the word list of sheet C right? | S10B-M1-T1 | Yes | Yes, 2 Jan 2027 (sheet C) | Owner |
| 4 | May the paid run start? | S10B-M3-T2 | Ask after M2 | Yes, in advance, for this one run (2 Jan 2027), with the hard cap of S10B-M3-T1 | Owner |
| 5 | Where do the help texts live? | S10B-M2-T1 | A starter file keyed by id, topic and rule: no stored shape changes, and an import can't carry one | This plan, S10B-M2-T1 | Planner (privacy, Spec 8.4) |

### Sheet A: the help texts

These are the tested words. Only the AI reads them.

| Position | Topic | Help text |
| --- | --- | --- |
| 1 | Days until I'm paid | The number of days that the other side has to pay an invoice. Receipt, sending and issue of the invoice are normal start points. Periods for a dispute, a late fee, a review or the end of the contract are other subjects. |
| 2 | Upfront deposit | Money that the other side pays before the work starts or at signing, for the main work. Give it as a percent when the contract does. When it is an amount of money, give amount_text, and give total_text when any listed clause states the total price. A sentence that only explains what a deposit is, a refund rule, or a payment for an optional extra is another subject. |
| 3 | Late payment fee exists | Interest or a charge that the other side owes when it pays late. Yes when the contract has one at present. No when it is deleted or excluded. |
| 4 | Paid for work done if the other side cancels | What the user is paid for work already done when the other side ends the contract early. Yes when that work is paid. Rejected or faulty work, and the end of the contract for a breach by the user, are other subjects. |
| 5 | Revision rounds included | How many rounds of changes the user must make within the price. Write unlimited in raw_value when there is no limit. The correction of faults, and a time limit for a correction, are other subjects. |
| 7a | Ownership passes only after full payment | The moment when the rights in the work pass to the other side. Yes when they pass only when the work is paid, or are licensed only after payment, also when the work must be accepted or signed off as well. No when they pass at creation, signing or delivery, whether the work is paid or not. When the contract gives the moment a name and defines it in another clause, use the definition. |
| 7b | If unpaid, I can reuse or resell the work | Whether the user may use the work again or sell it to others when the other side does not pay. Yes only when the contract gives that right to the user. No when the other side owns the work also without payment. A clause that only says who owns the work or the copyright does not state this right: then the answer is missing. Rights of the other side are another subject. |
| 8 | I can show the work in my portfolio | Whether the user may show the finished work to the public, for example in a portfolio. Rights of the other side to show the work are another subject. |
| 9 | Non-compete length | How long the user may not work for competitors of the other side or compete with it. A ban on hiring staff or taking customers, a secrecy period, and a promise to take no work that conflicts with this contract are other subjects. |
| 10 | My liability is capped | The main limit on the total liability of the user sets the level. A limit for both parties is a limit for the user. A limit for the other side only leaves the user without a limit: walk_away. The price or total cost of the work counts as the fees. A sum of money that does not depend on the fees is a fixed sum. Give no item for a clause that only makes an exception for particular claims, excludes a kind of loss, explains the limit or refers to it. When no listed clause limits the liability of the user, give one item with walk_away for the nearest clause. |
| 6 | Extra work is paid extra | None. A help text made two walk-aways look preferred in the trial |

### Sheet B: new words on screen

| Where | Words |
| --- | --- |
| Lead, conditional yes, acceptable | Yes, but only with a condition. {playbook} accepts a no here, so this one is acceptable. |
| Lead, conditional yes, preferred | Yes, with a condition. Check that the condition fits how you work. |
| Lead, missing after two checks, and a yes/no answer of "missing" on a found clause | The contract doesn't seem to cover this. {clause} comes near it, but doesn't answer the point. |
| What to check, missing after two checks | What to check: Read {clause}. Does it cover this position? *(The words that exist today)* |
| Note, found clauses that don't set a words label | {clauses} also matched, but didn't set this label. Read them: an exception can change the result. |
| Note, an exception inside the clause that set a words label | {clause} also has an exception. Read it: an exception can change the result. |
| Note on a firm number, document not loaded | A document this contract refers to isn't loaded. It could change this number. |

### Sheet C: expected answers and word list

- `label_rules.toml`, `r2-conditional-yes` (position 4, no `condition_clear`): no change, it stays unsure.
- `label_rules.toml`, new row: the same position with `condition_clear` is preferred.
- `label_rules.toml`, new row: position 8 with a conditional yes is acceptable.
- `label_rules.toml`, `r10-acceptable-becomes-unsure` (position 1, 20 days, Master Agreement not loaded): from unsure to acceptable, and the reason `unloaded_document` stays.
- `label_rules.toml`, new row: position 4 with an unconfirmed match is walk-away. `r7-match-unconfirmed` (position 1) stays unsure.
- `start_points.toml`, four new rows: "the day the invoice is emailed", "the date the invoice is sent" and "issue of the invoice" are `receipt_of_invoice`; "receipt of funds" is `other`. No present row changes. That a receipt counts only beside the word "invoice" is a test in code (S10B-M1-T4).
- `panel_sentences.toml`: one new row for each line of sheet B, with the approved words. No present row changes.
- Permission words, where * means any ending: consent*, approv*, permission*, agreed, agreement of, discretion*, authori*, satisf* (added by the owner on 2 Jan 2027).
- Exception words: except, exception*, excluding, excluded, "does not apply", "do not apply", "shall not apply", "will not apply", "other than", uncapped, unlimited.
- Close forms: pay, pays, paid, payment, payments, payable, paying; and cancel*, terminat*, as the forms of "cancel".

### Sheet D: the new general instructions

Role text, for the side "service provider":

> The user is the party that does the work and is paid for it. A contract can call this party provider, contractor, consultant, developer, designer or supplier, and the other side client, customer or company. In a position, "I" and "my" mean the user. Answer for the user: a right or a limit that a clause gives only to the other side is not one of the user.

For both steps:

> Read all the listed clauses together before you answer. When a clause uses a term that another listed clause defines, use that definition. When a clause deletes or replaces another one, answer by what remains in force.
>
> Give no item for a clause about another subject, even when it uses similar words or holds a number.

For the extract step only:

> Meaning of the answers, for a yes/no position:  
> yes: the clause says so, or the only condition is the event that the position itself names.  
> conditional_yes: it is so only if something else happens as well, such as the consent of the other side.  
> no: the clause says the opposite.  
> unclear: the clause is about the position, but it can be read both ways.  
> missing: no listed clause states it. Then give exactly one item, for the clause that comes nearest, with a quote from it. Use missing in the same way for a number position when no listed clause states the number.

## 7. Done when

- [x] Every task above is ticked.
- [x] `scripts/check.sh` passes in CI on Linux and Windows.
- [x] Each touched module's README records its shapes (Constitution S3).
- [x] Every promise the stage touches has its test (Constitution T13).
- [x] The lines that state the project's status are updated.
- [x] The owner has been told what was built, and what the next stage should know.
- [x] Every deviation is recorded in section 10.
- [x] The paid run is scored against the gates of S10B-M3-T2, and the owner knows the result, pass or fail.

## 8. Change log

| Date | Change | Why |
| --- | --- | --- |
| 2 Jan 2027 | Milestone 4 added | The owner agreed to correct the two faults in code that the paid run showed |

## 9. Notes for the next stage

- **What was built.** Six label rules in code, a role text and help texts for the AI, notes that name the clauses with exceptions, and two corrections that came from the paid run.
- **The result.** The paid run `labels-4` did not pass: [the numbers and the causes](../stage-10-open-problems.md#the-run-of-2-january-2027-labels-4). The walk-away gates pass. What is left is mostly "unsure" where a firm label is possible.
- **Proof that is still missing.** The ten contracts are traced too often. The next paid proof needs new contracts that nobody has traced, with answers from the owner. The planted-instruction run (`injected`) has not run either. Each needs its own yes.
- **Before a paid run.** Run `key check` first. On 2 Jan 2027 the saved key was refused, and the run waited more than two hours for a new one.
- **Small faults in the words of the panel** are in the [`checking` README](../../src/clause_tracer/checking/README.md#known-limits): a part of a clause is named "(c)" and not "12.2(c)", and "What to check" can name the wrong clause for a quote.
- **Where the time went.** The largest waste was the wait for the window tests in CI, 31 to 45 minutes for each of the three build pull requests, although two of them changed no window code. **Proposed change:** split the window tests into two jobs that run at the same time.

## 10. Deviations from the plan

| Date | Task | What the build does differently | Why | Behaviour changed |
| --- | --- | --- | --- | --- |
| 2 Jan 2027 | S10B-M3-T2 | The planner started the run, not the owner | The owner gave the yes in advance and asked not to be asked again | No |
| 2 Jan 2027 | S10B-M4-T3 | One right label of `labels-4` (02/8) is not proven to stay right. The replay is counted as passed | The new code asks a question that the saved run never asked. The answer "no" keeps the label, and no answer can be checked for "yes" | No |
| 2 Jan 2027 | S10B-M3-T2 | The run has two parts. The first stopped at its first AI call, because OpenRouter refused the saved key. The second carried on with a limit of $0.49 | The owner saved a new key | No |
