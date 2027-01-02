# Plans

This folder holds the **task plans**: one file per build stage, written just before that stage is built. A task plan turns a stage into milestones and small tasks that an AI agent can build and check one at a time. It holds no finished code ([How we stay fast](#how-we-stay-fast)).

A plan decides nothing about the product. Decisions live in the spec and the decision records. A plan only orders the work.

## Where plans sit

The project is planned at three levels. Each level has one home.

| Level | What it holds | Home |
| --- | --- | --- |
| 1. Roadmap | The twelve build stages and their order | [System design](../system-design.md) section 15 |
| 2. Stage outline | For each stage: what is built, which decision records govern it, when it is done | System design sections 15.1 to 15.12, and the [testing strategy](../testing-strategy.md) |
| 3. Task plan | For one stage: milestones and tasks, in order | This folder |

Levels 1 and 2 cover the whole product. Level 3 exists only for the stage being built, and sometimes the next one. A task plan written many stages ahead goes stale, because each stage changes what the next one needs.

## What is in this folder

| File | What it is |
| --- | --- |
| [TEMPLATE.md](TEMPLATE.md) | The form every plan follows. Copy it to start a plan |
| `stage-NN-name.md` | The plan for build stage NN. One file for each stage. `name` is the stage's short name from the table in system design section 15, in kebab case |
| [stage-01-core.md](stage-01-core.md) | The plan for build stage 1, `core`. **Stage 6 also changes `core`:** [stage 6, milestone 1](stage-06-store-secrets-runner.md#m1-core-shapes-the-store-contract-and-the-socket-block) adds store methods and shapes, the Spec 6.3 status table, the cost total, the auto-delete policy, a new playbook check code and the written-by test (tasks S6-M1-T2 to S6-M1-T16). The stage 1 plan itself is done and is not changed; read both before you change `core` |
| [stage-02-ingest.md](stage-02-ingest.md) | The plan for build stage 2, `ingest` for text, Markdown and pasted text |
| [stage-03-links.md](stage-03-links.md) | The plan for build stage 3, `links` |
| [stage-04-privacy.md](stage-04-privacy.md) | The plan for build stage 4, `privacy` |
| [stage-05-ingest-word-pdf.md](stage-05-ingest-word-pdf.md) | The plan for build stage 5, `ingest` for Word and PDF |
| [stage-06-store-secrets-runner.md](stage-06-store-secrets-runner.md) | The plan for build stage 6: the encrypted store, secrets, the runner and the first commands. Milestone 1 changes `core` (see the stage 1 row) |
| [stage-07-presidio-adapter.md](stage-07-presidio-adapter.md) | The plan for build stage 7: the Presidio adapter, the stored detector findings and the planted-entity set. Milestone 1 changes `core` (the detector error, the port docstring, the `DetectorFindings` shape) and also `cli/words.py` (the words of the error); milestone 4 changes `cli` |
| [stage-08-checking.md](stage-08-checking.md) | The plan for build stage 8: `checking` and the message templates, with changes to `core`, `ingest`, `cli`, `outputs` and the docs. It has eight milestones, not the two to six this README asks for; the owner chose eight on 7 Dec 2026 |
| [stage-08-gated-tasks.md](stage-08-gated-tasks.md) | The six paid or later checks of stage 8, with the owner's decision on each (13 Dec 2026). Only the planted-instruction check still waits for a paid run |
| [stage-09-openrouter-and-first-run.md](stage-09-openrouter-and-first-run.md) | The plan for build stage 9, status Done, 13 Dec 2026 (accepted 12 Dec 2026). No real reply is saved in the repo yet; that moved to stage 10 |
| [stage-10-test-set.md](stage-10-test-set.md) | The plan for build stage 10, the paid test set, status In progress (accepted 14 Dec 2026) |
| [stage-10b-better-labels.md](stage-10b-better-labels.md) | The plan for the label problems of stage 10: six code rules, new AI instructions, help texts for the starter positions and one paid run, status Done (2 Jan 2027; the paid run did not pass its gates) |
| [stage-11-gated-tasks.md](stage-11-gated-tasks.md) | The two paid checks of stage 11 (the rewrite set and the message rewrite). Draft; they wait for stage 10 to close and for the owner's spend |
| [stage-11-writing-and-report.md](stage-11-writing-and-report.md) | The plan for build stage 11: `writing`, the report and the written-by mark. Status Accepted, 18 Dec 2026; seven milestones, chosen by the owner. Milestone 1 changes `core` and the encrypted store |
| [stage-12a-engine-protocol.md](stage-12a-engine-protocol.md) | The plan for build stage 12a: the engine protocol (`serve --stdio`). Status Done (19 Dec 2026); stage 12 is split into 12a, 12b and 12c (owner, 19 Dec 2026) |
| [stage-12b-shell.md](stage-12b-shell.md) | The plan for build stage 12b: the pywebview shell in `shell/`, the live pages and the real-window proof. Status Done (21 Dec 2026); eight milestones, all on `main` |
| [stage-12c-packaging-and-release.md](stage-12c-packaging-and-release.md) | The plan for build stage 12c: the Linux package, the Windows installer, the draft release `0.9.0` and 14 window items. Status Done (26 Dec 2026): the signed draft is on GitHub, private. Stage 12d comes next |
| [stage-12d-real-sending.md](stage-12d-real-sending.md) | The plan for build stage 12d: real sending in the installed app, and the private draft `0.10.0`. Status Done (1 Jan 2027): the signed draft is on GitHub, private. The work on stage 10 comes next |

This file also holds [one list of every open question, gap and known limit](#open-questions-gaps-and-known-limits).

List every new plan in the table above when it is added. The status of a plan lives in the plan's own header, not in this table.

## How to read a plan

Every plan starts with a header table. It has five rows: Stage, Status, Branch, Accepted on, and Stage outline (a link to the stage's section in the system design). After the header come ten numbered parts, in the same order every time.

1. **Goal.** One or two sentences: what exists when the stage is done.
2. **Scope.** What this stage builds, and what it leaves to later stages.
3. **Read first.** The sections of the spec, the system design, the testing strategy and the decision records that govern this stage. The plan links to them and does not repeat them.
4. **Checks before starting.** Anything that must be confirmed before the first task, such as an unverified assumption.
5. **Milestones and tasks.** Two to six milestones. Each milestone is a set of tasks that together give one result you can see or test.
6. **Open questions.** Points the docs do not settle. Each one is answered before the task that needs it, by the owner or by the planner (see [Who answers a question](#who-answers-a-question)).
7. **Done when.** The checks that close the stage.
8. **Change log.** Dated notes of every change made to the plan after it was accepted.
9. **Notes for the next stage.** Filled in when the stage is done: what was built, what differs from the outline, a summary of the deviations, what the next stage should know.
10. **Deviations from the plan.** Filled in while building: each place where the build differs from a decision, a scope item or a check of the plan that did not change, with the task id, why, and a statement that behaviour did not change.

**Change log or deviation.** The change log (part 8) records changes to the plan text, made by the planner or asked for by the owner. The deviations (part 10) record where the build differs from the plan text that stays as it is. A plan text fix goes in the change log only.

Plans for stages 1 to 4 were written before part 10 existed and are not changed. Stage 4 records its build differences in its change log.

**Task ids.** Each task has an id of the form `S1-M2-T3`: stage 1, milestone 2, task 3. The parts of stage 12 use `S12A-M2-T3`. Use the id in commit messages and questions.

**A task says:** the result it gives, the files it creates or changes, each name and signature that other code uses, each stored format and error, the behaviour and the expected result of each test, when it is done (a command and its expected outcome), the rules that shaped it (Constitution rule ids, decision records), and the tasks it depends on ("Depends on"). It holds no function bodies: the builder writes them. Some plans of earlier stages also hold exact code; do not copy that habit.

**Owner tasks.** A task marked "(Owner)" is the owner's own. For some, such as saying "go" before a paid run or reading a golden-file diff, the owner does it alone. When the task produces a table, a list or words that users see, the planner or the lead agent prepares a draft first. The agent that implements the plan never drafts expected values: it stops at the task.

1. Research proven, well-documented examples of the same kind of table or wording.
2. Write a draft, with a link beside each source.
3. Have a second, stronger model read the draft.
4. Show the owner the draft in plain words, with the sources.
5. When the owner approves it, commit it as an owner commit, with no code, and the footer `Owner-Approved-Tables: yes`.

The agent ticks an owner task only after the owner approves it or says it is done.

**Status.** A plan is in one of four states.

| Status | Meaning |
| --- | --- |
| Draft | Written, not yet accepted. Do not build from it |
| Accepted | The owner has accepted it. Work may start |
| In progress | At least one task is done |
| Done | Every task is ticked and the "Done when" checks pass |

Only the owner accepts a plan. When the owner says so in words, the agent sets the status to Accepted and fills in "Accepted on", in a commit of its own. The builder sets In progress with the first ticked task.

## What the owner does

The owner decides. The agent plans and builds. In each stage the owner:

- accepts the Draft plan, in words (the agent records it);
- answers the open questions that [need the owner](#who-answers-a-question), and reads the brief of the others;
- does the "(Owner)" tasks, such as the expected-answer tables;
- says "go" before each paid run;
- reads golden-file diffs when the agent asks;
- confirms that the stage is Done.

## How to write a plan

### Who plans and who builds

The owner decided on 25 Dec 2026. It keeps the split of 14 Nov 2026 and ends the finished code in plans.

- **A strong model plans and reviews.** It settles the design, writes a short plan, and reviews each milestone before its merge. It is expensive, so it writes no function bodies.
- **A cheaper model builds.** It writes the code and the tests, once, and makes the fixes after a review. It is weak at design, so a task gives it every name and signature that other code uses, every stored format, every error, and the behaviour and expected result of each test. Private helpers and function bodies are the builder's own.
- **The builder does not guess.** If a design choice is missing, it stops and asks the planner. The planner answers, or takes the point to the owner.
- **The owner decides** the points in [Who answers a question](#who-answers-a-question), accepts the plan and owns the expected answers.

### How we stay fast

Stage 12c showed the waste: the expensive model wrote and tested all the code during planning, and the cheaper model would then have copied it. In stage 12b, four finished pull requests waited 8 to 9 hours for checks that take 30 minutes. So:

1. **Write code once, with the cheaper model.** A plan holds decisions, exact names, words, owner tables, milestones and checks, but no function bodies. When a question needs a trial, keep the trial small, and make its code the code of the milestone.
2. **Keep the plan short.** Write only what the owner must decide and what the builder must know. A plan should take hours, not days.
3. **Ask early and together.** Bring the owner every question of the stage before the build starts, each with a recommendation. Put all new words in one sheet. A late answer changes code that is already tested.
4. **Do not wait idle.** While a check or an answer is pending, review the code or build the next milestone on a local branch.
5. **Let the checks run once.** Push a milestone when it is finished and reviewed, not after each small fix. Long test runs go to GitHub, in parallel parts.
6. **Measure at the end of the stage.** Write the time of planning, building and waiting into part 9, with the cost of each model when real usage figures exist, and propose one rule change for the largest waste. The owner should never have to ask why a stage is slow.

These rules save time on waiting and double work only. They never allow skipping a test, a review, an owner table or a yes that the owner must give.

### Read before planning

Read these before you write a single task. The plan is built from them, and it must not disagree with any of them.

| Read | What it gives the plan |
| --- | --- |
| [System design](../system-design.md) section 15, the table of stages | The twelve stages and their order, so you know what came before this stage and what comes after |
| System design section 15.N, for the stage you are planning | What the stage builds, which decision records govern it, and when it is done |
| System design sections 15.N+1 onwards, skimmed | What later stages expect this stage to leave ready |
| The other system design sections that section 15.N points to | The shapes, the data flow and the rules the stage must follow. For stage 1 this is section 3.4, the core shapes |
| [Testing strategy](../testing-strategy.md) sections 3 (layers), 4 (this module's row), 10 (expected answers) and 13 (gaps by stage), plus the sections named in the outline's "Tests" line. For stages 9 and 10, also section 7.5 | Which tests the stage needs, and which rules cover expected answers and saved replies |
| The decision records in [`../adr/`](../adr/) that section 15.N names, with every dated amendment | The decisions the stage rests on. An amendment can change the body above it. Check each status line. If one is only proposed, ask the owner before planning on it |
| [The architecture report](../../reports/Clause%20Tracer%20pipeline%20architecture.md) | The research behind the stage. Its stage table and shapes sketch are historical: section 15 wins |
| [Spec](../spec.md): the sections the stage implements, and section 13 | What the app does, says and promises, and what is still open |
| [Constitution](../../Constitution.md) | The binding rules for code. Tasks cite its rule ids |
| [AGENTS.md](../../AGENTS.md) and [GIT_CONVENTIONS.md](../../GIT_CONVENTIONS.md) | The commands, the import rules, and how branches and commits are named |
| The code as it stands: the module's folder and README, `pyproject.toml`, `scripts/check.sh` | The real starting point. A plan starts from what exists, not from what the docs expect |
| The plan of the stage before, and its "Notes for the next stage" | What was learned that changes this stage |

List the ones that govern the stage under "Read first" in the plan, so the model that builds it reads the same things.

### Steps

1. **Plan one stage.** Write the plan for the next stage only when the stage before it is done, or on its last milestone.
2. **Copy [TEMPLATE.md](TEMPLATE.md)** to `stage-NN-name.md` and fill in every part. Keep every part; write "None" where a part is empty.
3. **Start from the stage outline** (system design section 15.N) and the testing strategy sections read above. The plan must cover everything they ask for, and nothing more.
4. **Keep tasks small.** One task is one commit, and at most about half a day of work. If a task needs the word "and" twice, split it.
5. **Leave no design choice, and write no code.** Write every product choice, word, expected answer, shared name, signature, stored format and error into the task. Leave private helpers and function bodies to the builder. Do not write "as needed", "suitable", "or similar" or "decide" in a task. If a detail is a product choice the docs do not make, it is an open question, not a task detail.
6. **Give every task a test or a check.** A task with no way to fail is not a task.
7. **Give every promise a test.** If the stage touches a promise made to users, a task must add the test that fails when the promise breaks (Constitution T13).
8. **Order by dependency.** Shapes before the code that uses them. Fakes before the code that is tested with them.
9. **Plan paid runs as owner gates.** Each paid run is a task of its own. It names the step of the spending plan (testing strategy section 7.5) and its planned spend, and depends on the spend-ledger task and on an owner task "Owner says go".
10. **Link, do not repeat.** A decision is stated once, in its home. The plan points to it.
11. **List what the docs do not settle** under "Open questions". Copy every "Not yet decided" point from section 15.N and every open item in Spec section 13 that the stage touches. [Who answers a question](#who-answers-a-question) says which ones you answer. When a question is answered, record the decision in its home (the spec, the system design, an amendment to a decision record, or the plan itself) in the same change, and fill in the "Answer" and "Decided by" columns.
12. **Set the status to Draft** and bring the plan to the owner. Add it to the table in this README.

Write in British English, in short plain sentences, as [WRITING_DOCS.md](../../WRITING_DOCS.md) asks.

### Work in checkpoints

A plan takes several long sessions, and a session can lose detail when its context is summarised. So the planner works through fixed checkpoints and saves after each one. The stage 6 plan was written this way (3 and 4 Dec 2026).

**The notes file.** Keep one working file, `research_notes/Stage N planning/checkpoints.md`. The `research_notes/` folder is git-ignored, so the file never reaches the repo. It holds:

- a first line, "Where I stopped", that says the last finished step and the next one. Update it after every step, and read it first when a session starts;
- the checkpoint table below, with a status for each row;
- one section for each checkpoint's output, and a log of the owner's answers with their dates.

**The checkpoints.**

| # | Checkpoint | Output it leaves in the notes |
| --- | --- | --- |
| 0 | Collect the context: the module READMEs, the stage outline, the notes of the stages before | "Context so far" |
| 1 | Read every source in "Read before planning" above | What each source asks of the stage |
| 2 | Build the obligation table: every "Builds", "Done when" and "Tests" item of section 15.N | The table that the hand-over check uses later |
| 3 | List the open questions, with no answers: the "Not yet decided" points, the stage's rows of [the one list](#open-questions-gaps-and-known-limits), the leftovers of earlier stages, and every place where two docs disagree | The open-question list |
| 4 | Check the code as it stands, and confirm each library fact: in Context7, or by a local run, never from memory. Write the date and the source beside each fact | Facts for part 4, "Checks before starting" |
| 5 | Research, in one pass with parallel researchers: (a) real-world examples of what this stage builds, and (b) every open question. Use proven, well-documented projects, products and published guides. Search in general terms only, never with details of this project or its users. For each point, give the best 3 to 5 sources with a link to the exact page or file, the pattern to reuse and the problems seen in real use, and say plainly where no source covers it. For each question, give a recommended answer, the main alternative and the goal it serves (a Spec section, a Constitution rule, a decision record, privacy, or the budget), and mark it "needs the owner" or "answered" ([Who answers a question](#who-answers-a-question)). Research is evidence; the product's goals decide | A report in [`reports/`](../../reports/README.md), with its row in that folder's table, linked under "Read first" in the plan |
| 6 | Give the owner the brief of the answered questions (one line each: the question, the answer, the goal, the main alternative and a link), and ask whether they accept all or name the ones to change. Then bring the questions that need the owner, one at a time, in plain words, each with its recommendation. Silence is not a yes | The answers log. Record each answer in its home doc |
| 7 | Draft the milestones, ordered by dependency, each with the result it shows. Show them to the owner | The milestone list |
| 8 | Write the tasks (see below) | The plan file |
| 9 | Run the hand-over check below, fix what it finds, and bring the plan to the owner | A plan the owner can accept |

**The tasks.** In checkpoint 8, write all the milestones in one go, with no question to the owner before each. Have the plan reviewed once by a second, stronger model. Put new questions in part 6, and bring them with the others at checkpoint 9. Update "Where I stopped" after each milestone. Do not write the code of a task in the plan.

Keep a copy of the plan before each large edit, outside the repo, so that a bad edit can be undone.

### Who answers a question

The owner decided on 11 Dec 2026: the owner answers only the questions that really need them. The planner answers the rest from the research and the product's goals, and gives the owner a brief.

A question **needs the owner** when it touches one of these:

- privacy: what the app sends, keeps or shows (Spec 8);
- money: a paid run, a spend value or the budget;
- words users see ([UX copy deck](../ux-copy.md)), expected answers or owner tables (Constitution T11);
- a change to the spec, the system design, the testing strategy or a decision record, or to a plan's Scope or "Done when";
- a "Not yet decided" point of system design section 15.N, or an open item of Spec section 13;
- a legal position ([ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md));
- two docs that disagree;
- research and goals that point different ways, or no source and only taste can decide.

The planner answers the other questions, such as names, structure, library use, test approach and order. Part 6 records "Decided by: planner", the goal the answer serves and the report. This rule is for the planner. The builder asks the planner, and never chooses.

### Before you hand it over

Check each line. Fix the plan until all are true.

- [ ] Every "Builds" item and every "Done when" item of section 15.N maps to a task or a check.
- [ ] Every testing strategy section named in the outline's "Tests" line maps to a task.
- [ ] Every "Not yet decided" point is an open question.
- [ ] Every expected-answer table is an owner task.
- [ ] Every point that needs the owner is asked, and every task names its result, its check, and each name, signature, format and error that other code uses. The plan holds no function bodies.
- [ ] Task ids are unique.
- [ ] Every link resolves.
- [ ] The research report of checkpoint 5 is linked under "Read first".
- [ ] The owner has accepted the brief of the answered questions.
- [ ] Every point of [the one list](#open-questions-gaps-and-known-limits) for this stage is a task, an open question or a stated leftover.

If two docs disagree, do not choose. List it as an open question.

## How to implement a plan

### Steps

1. **Check the status.** Build only from a plan that is Accepted or In progress.
2. **Read first.** Read the plan's "Read first" list, [AGENTS.md](../../AGENTS.md) and the [Constitution](../../Constitution.md).
3. **Do the checks before starting.** If one fails, stop and bring it to the owner.
4. **Take one task at a time, in the listed order.** Do not work on two at once. If a task waits on the owner, go on to the next task that does not depend on it.
5. **Write the tests first.** Use fakes and saved replies. Unit tests need no network, no key and no cost. See each new test fail for the right reason before you write the code.
6. **Run `scripts/check.sh`.** A task is not done until it passes. Never skip, disable or loosen a check or a test to make it pass. If it fails for a reason outside your task, stop and tell the owner; fix it in a commit of its own.
7. **Tick the task in the same commit as its code.** End the commit message with the footer `Task: S1-M2-T3`, using the task's own id. Follow [GIT_CONVENTIONS.md](../../GIT_CONVENTIONS.md).
8. **Update the module's README** when a shape changes, in the same change (Constitution S3).
9. **Leave expected answers to the owner.** Never write or edit the expected values of an acceptance table (testing strategy section 10). Write the loader and the test, then stop at the owner task. Regenerate golden files only with `--update-goldens`, in a commit of their own, and ask the owner to read the diff (Constitution T11).
10. **Stop at an open question.** Ask the owner. Do not pick an answer.
11. **Do not design.** Write the function bodies and private helpers yourself. If a task lacks a shared name, a signature, a format, an error or an expected result, stop and ask the planner. Do not choose.
12. **Record each deviation.** When the build must differ from the plan, stop and ask the planner first. Then add a row to part 10 in the same commit: the date, the task id, what differs, why, and whether the behaviour changed. A private helper or a function body is no deviation.
13. **Never start a paid AI run without asking**, and never without the spend cap in place (testing strategy section 7.5).
14. **Keep tasks small.** If a task proves bigger than half a day, split it in the plan and note it in the change log.
15. **Add to the one list.** A new open question, gap or known limit gets a line in [the list](#open-questions-gaps-and-known-limits) in the same change. A closed one is removed from it.

### Branches and pull requests

The owner decided on 14 Nov 2026: **one pull request for each milestone.**

- **One branch for each milestone**, cut from `main`. The plan's header gives the pattern, for example `feat/core-m1-basic-shapes`. Name it under [GIT_CONVENTIONS.md](../../GIT_CONVENTIONS.md) section 2.
- **One commit for each task** on that branch.
- **When the milestone's last task is ticked**, the strong model runs a high-effort code review of the whole milestone, and the builder fixes what it finds. When the checks are clean, push the branch and open the pull request without asking (owner, 20 Dec 2026). Its description lists the task ids it holds.
- **The owner approves the merge**, and it is a squash merge. `main` then has one commit for each milestone, and always holds working code. For stage 12c the owner gave one yes for all eight milestones (25 Dec 2026): the agent merges them in order, each when its checks are green and its review has no important open finding, and stops otherwise. A tag, a release and a paid run always need their own yes.
- **Build the next milestone while the first one waits**, on a local branch that starts from the unmerged one. Open its pull request only after the merge, on top of the new `main`.
- **The Draft plan itself** is committed on a `docs/` branch and reaches `main` by its own pull request, before the first milestone starts.

### When the plan is wrong

Do not work around it quietly, and do not record it as a deviation. Stop and change the plan. You may do these alone: split a task, reorder tasks, correct a file path, add a task. Ask the owner first for anything else: a change to Scope or "Done when", removing a task or a test, an owner task, a paid run, or anything that touches the spec, the system design, the testing strategy or a decision record. Either way, add a dated line to the change log saying what changed and why.

### When the stage is done

Run the "Done when" checks. Write "Notes for the next stage" in the plan: what was built, what differs from the outline, a summary of the deviations in part 10, what the next stage should know. Update every line that states the project's status: [AGENTS.md](../../AGENTS.md) "Where the project stands", the status line in [README.md](../../README.md), and [testing strategy](../testing-strategy.md) section 13. Write the measured times and the proposed rule change ([How we stay fast](#how-we-stay-fast), rule 6). Read [the one list](#open-questions-gaps-and-known-limits) against this stage: remove what is closed and add what is new. Set the status to Done, then tell the owner.

## Open questions, gaps and known limits

One line for each point that is not settled, not proven or knowingly not handled, so that none is missed. The full text stays in its home, and this list points to it. Read it before you plan a stage. Spec section 13 and system design section 13 stay the homes of the product's open decisions. Last full sweep: 13 Dec 2026, when stage 9 was closed. The points of stage 12d were added on 1 Jan 2027. A point worded in another way can still be missing.

### Decide before stage 6

Every point was closed or moved when stage 6 closed (5 Dec 2026). The heading stays, because the stage 6 plan links to it.

### Decide before stage 7 or 8

Every point was closed or moved when stage 8 closed (10 Dec 2026). The points that stayed open are in the next section.

### Decide or do before stage 9 or 10

| Point | Full text |
| --- | --- |
| **Stage 10:** a reply cut at the token limit is asked again at the same limit, and the 4 cache misses of the 16 Dec 2026 run have no known cause. Milestone 6 fixes the first and comes before the first paid run; milestone 7 finds the cause of the second (open question 15 says when its fix comes). | [stage 10, M6 and M7](stage-10-test-set.md#m6-a-cut-off-reply-is-asked-again-with-a-larger-limit) |
| **Stage 9:** Re-run asks the party question again (Spec 6.3), and shows no price (owner, 11 and 12 Dec 2026). | [stage 8, section 2](stage-08-checking.md#leaves-to-later-stages) |
| Stage 8 leftovers: the reader's `low_contrast` false alarms (about 5% of the CUAD PDFs); the `_word_side.py` docstring (it says "hidden or tiny run" but checks `piece.hidden` only); the revisit of Rule 9 (question 3: stage 8 did not extend Rule 9 to the evidence trail); question 26, a known limit; and the planted-instruction check, which waits in the gated tasks file | [stage 5, section 9](stage-05-ingest-word-pdf.md#9-notes-for-the-next-stage), [`_word_side.py`](../../src/clause_tracer/ingest/_word_side.py), [stage 8, section 2](stage-08-checking.md#leaves-to-later-stages), [stage 5, section 6](stage-05-ingest-word-pdf.md#6-open-questions), [stage 8 gated tasks](stage-08-gated-tasks.md), [testing strategy 7.5](../testing-strategy.md#75-budget) |
| Stage 8: the panel has no sentence for the look-alike reason unless it comes first | [stage 8, section 9](stage-08-checking.md#9-notes-for-the-next-stage) |
| Stage 9: the pattern finders missed a number across a line break or a non-breaking space, so the sample PDF sent its company number. Fixed 13 Dec 2026. A name, company, address or e-mail that wraps over a line break is found since 27 Dec 2026 (S12D-M4-T8), except in a narrow column or a short line | [stage 9, S9-M6-T6](stage-09-openrouter-and-first-run.md#s9-m6-t6-numbers-across-line-breaks-and-other-white-space-privacypatternspy-privacy_patternspy), [privacy limits](../../src/clause_tracer/privacy/README.md#known-limits) |
| Stage 8 open items from the reviews and the plan: a failed AI call makes its label unsure and does not stop the run; the `[Assumption]` values of matching wait for the owner before the first paid run; the cost estimate may be low; a clause with no visible text is sent as an empty line | [stage 8, section 9](stage-08-checking.md#9-notes-for-the-next-stage), [stage 8, section 8](stage-08-checking.md#8-change-log) |
| The closed list of clause types is drafted and the owner approved it (9 Dec 2026), but it is not yet measured on the golden set | [ADR 0011 action item 1](../adr/0011-who-writes-the-words.md#action-items) |
| How the list of terms used but never defined is used. Stage 8 does not use it; `links` only shows it | [stage 3, section 9](stage-03-links.md#9-notes-for-the-next-stage), [`links` README](../../src/clause_tracer/links/README.md#known-limits) |
| Which rule on capital letters wins when known names are replaced in typed text. The stage 8 plan records no decision on it | [stage 4, section 9](stage-04-privacy.md#9-notes-for-the-next-stage) |
| Does the app record the provider of each call and check it against the zero-retention list? (stage 9) Checked by hand for the first run: all Google (13 Dec 2026). | [system design 15.9](../system-design.md#159-stage-9-the-openrouter-adapter-and-the-first-real-run) |
| Final input limits, real cost per review and length caps of AI text (first paid run). The first run cost $0.016 on the sample (13 Dec 2026). The caps of readings and questions passed on it; the cap of a reason is measured in stage 10. | [Spec 13](../spec.md#13-open-decisions-before-coding), [stage 8 gated tasks, 3.5](stage-08-gated-tasks.md#35-the-length-caps-against-real-replies) |
| Re-check prices and the zero-retention list, and build the spend cap, before any paid run. Done by hand for the first run (13 Dec 2026). | [ADR 0010 action item 1](../adr/0010-starting-models.md#action-items), [ADR 0013 action item 4](../adr/0013-test-layers-and-release-gates.md#action-items) |
| Test that the chosen endpoint enforces the strict reply shape against a prompt that invites a break (stage 10) | [ADR 0010 action item 2](../adr/0010-starting-models.md#action-items), [stage 8 gated tasks, 3.2](stage-08-gated-tasks.md#32-the-schema-test-for-every-reply-model) |
| Measure how often two samples disagree, before deciding on repeated sampling (stage 10) | [ADR 0010 action item 4](../adr/0010-starting-models.md#action-items) |
| Write the ten test contracts: they take the longest, so start early (stage 10) | [stage 1, section 9](stage-01-core.md#9-notes-for-the-next-stage) |
| The scan word `"legal"` also matches "legal fees" (stage 10) | [system design 15.10](../system-design.md#1510-stage-10-the-paid-test-set) |
| Stage 10: the labels do not pass their gates yet, and the next paid proof needs new contracts (2 Jan 2027) | [stage 10 open problems](../stage-10-open-problems.md) |
| Does Jev beat an AI model on steps 6a and 9? | [Spec 13](../spec.md#13-open-decisions-before-coding) |
| No saved real AI replies yet, and no test-set answer keys (stage 10). The replies of the first run are only in the owner's store; none is a test file in the repo (G9, 13 Dec 2026) | [testing strategy 13](../testing-strategy.md#13-gaps-today-and-the-order-to-close-them) |
| Stage 9: the detector took 7 ordinary words and headings of the sample contract as names (13 Dec 2026) | [stage 9, S9-M6-T5](stage-09-openrouter-and-first-run.md#s9-m6-t5-the-first-real-run-gated-owner-only) |
| Stage 9: a clause-type reply used 1746 of its 2000 `max_tokens`, with the model's reasoning on by default (13 Dec 2026) | [stage 9, S9-M6-T5](stage-09-openrouter-and-first-run.md#s9-m6-t5-the-first-real-run-gated-owner-only) |
| Stage 9: in private mode, Google is the only provider of the cheap model with zero retention and strict reply shapes (13 Dec 2026) | [stage 9, S9-M6-T5](stage-09-openrouter-and-first-run.md#s9-m6-t5-the-first-real-run-gated-owner-only) |
| Stage 9: one unusable reply for one group of 15 clauses makes every label unsure, and the command still says "ready to check" with no warning. Seen on the real run: the model returned the clause ids in square brackets; clause ids and position ids in brackets are now accepted (S9-M6-T10, T11) (13 Dec 2026). The last line stays as it is (owner, 13 Dec 2026); decide again if stage 10 runs show failed groups. | [stage 9, S9-M6-T9](stage-09-openrouter-and-first-run.md#s9-m6-t9-check-33-the-planted-instruction-gated-owner-only), [`cli` README](../../src/clause_tracer/cli/README.md#known-limits) |
| Stage 10: the model's hidden reasoning probably counts in the output tokens: a reply of about 1,000 characters used 1,252 tokens, near the 2,000 limit for longer replies (13 Dec 2026) | [stage 9, S9-M6-T5](stage-09-openrouter-and-first-run.md#s9-m6-t5-the-first-real-run-gated-owner-only) |
| Stage 9: `cli.labels` stops with a raw `ValueError` when the two reviews used different playbooks (13 Dec 2026) | [stage 9, section 10](stage-09-openrouter-and-first-run.md#10-deviations) |

### Decide or do before stage 12

| Point | Full text |
| --- | --- |
| Show Word list levels as indents, and Word tables as tables | [stage 5, section 9](stage-05-ingest-word-pdf.md#9-notes-for-the-next-stage) |
| Words for: a paste over the limits, form fields, comments and additions, a PDF over 400,000 characters, over 50,000 hidden items | [Spec 13](../spec.md#13-open-decisions-before-coding) |
| Which reviews count as affected when auto-delete is lowered: decided 19 Dec 2026, built in 12a | [system design 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging) |
| How page pictures reach the window, and how CI drives the Windows window | [system design 13](../system-design.md#13-decisions) |
| What the first stage of the running screen shows, and the uninstall flow | [system design 13](../system-design.md#13-decisions) |
| Review screen layout, and one outside tester | [Spec 13](../spec.md#13-open-decisions-before-coding) |
| A compact navigation for text at 150% and 200% | [Spec 13](../spec.md#13-open-decisions-before-coding) |
| The licences page lists the MIT notice and the WordNet 3.0 notice of `en_core_web_md`, and all four of its training sources (OntoNotes 5, the ClearNLP conversion, WordNet 3.0, the Explosion vectors); the legal view stays the owner's (owner, 6 Dec 2026) | [stage 7, question 13](stage-07-presidio-adapter.md#6-open-questions) |
| (The release page and the oldest supported Windows were decided on 25 Dec 2026: ADR 0014 and ADR 0009.) A real Ubuntu or Mint desktop session | [Spec 13](../spec.md#13-open-decisions-before-coding) |
| Whether fewer languages in Lingua make the download smaller (the size is measured: 306 of 796 MB on Linux) | [ADR 0017](../adr/0017-language-detection-with-lingua.md) |
| A network check that the packaged app sends no telemetry | [system design 9.3](../system-design.md#93-promises-the-app-can-prove-and-ones-it-cannot) |
| Before the first public release: read the Commission's guidelines on Article 50 again (the reply of the Service Desk was read; owner, 26 Dec 2026) | [ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md), [Spec 10](../spec.md#10-legal-wording) |
| How many reviews run at once, and what closing a tab does: decided 19 Dec 2026 (one at a time; a tab close keeps the run), built in 12a (engine) and 12b (window) | [system design 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging), [Spec 13](../spec.md#13-open-decisions-before-coding) |

### Work moved from stage 6 to a later stage

The owner moved this work out of stage 6 (3 Dec 2026). The planner of the named stage must put it in that stage's plan.

| Work | Moved to | Full text |
| --- | --- | --- |
| The four privacy fixes (untick, merge, split, replace text) and computing doubt marks, before anything is sent | Stage 9, first milestone | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope) |
| The spend ledger and the cap (the cost estimate was dropped by the owner on 11 Dec 2026, and no cost is shown) | Stage 9 | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope) |
| Re-run (Spec 6.3) | Stage 8 | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope), [system design 15.8](../system-design.md#158-stage-8-checking-and-the-message-templates) |
| The message's ticks and tone, the message itself and suggestions, kept as user state, with their store shapes | Stage 11 | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope), system design 3.4 "Left to later stages" |
| Customers, their store shape and the Customers screen (no stage 6 command makes a customer) | Stage 12 | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope), system design 3.4 "Left to later stages" |
| Done and Undo (Spec 6.3) | Stage 12 | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope), [system design 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging) |
| Fixing a wrong clause split by hand | Stage 12 | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope) |
| The "Copy error details" button, the auto-delete warning, its confirm window and the count of affected reviews | Stage 12 | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope) |
| Auto-delete on a timer while the engine runs (a command runs it at its start and after each sent run) | Stage 12, with `serve` | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope) |
| Typed party details on the command line | Stage 9, first milestone | [stage 6, section 2](stage-06-store-secrets-runner.md#2-scope), owner, 4 Dec 2026, open question 9 |
| The screens for playbook export and "Delete all reviews" (the functions exist; no command calls them) | Stage 12 | [stage 6, section 9](stage-06-store-secrets-runner.md#9-notes-for-the-next-stage) |

### Work moved from stage 11

The plan of stage 11 left this work to a later stage (18 Dec 2026). The planner of the named stage must put it in that stage's plan.

| Work | Moved to | Full text |
| --- | --- | --- |
| "Add a clause from a Missing list item" (Spec 4.6): done on 27 Dec 2026 (12d, milestone 3). It was not built in 12a, the stage 11 rewrite cannot write a clause that is not in the contract ([12a plan, question 8](stage-12a-engine-protocol.md#6-open-questions)). The `rewrite` and `message` requests are built in 12a; the command-line commands wait for the owner (question 11). The screens are 12b, except this item: on 19 Dec 2026 the owner decided it is not built in 12b and lands in a stage 12d, after 12c and before the first public release (12b hides the control) | Stage 12d, milestone 3 (owner, 26 Dec 2026) | [12d plan](stage-12d-real-sending.md), [stage 11 plan, part 1](stage-11-writing-and-report.md) |

### No stage set

| Point | Full text |
| --- | --- |
| Small faults of the window: text typed on New review is lost when the user leaves by another link than "Copy a starter", "Open" on an interrupted review returns to Home, an added party block can't be removed, "Pages 0" for Word and text files, no words for a search on Home with no match, and the name of a copied playbook | [`shell` README](../../shell/README.md#known-limits) |
| Tests of the whole app (12d): no journey on the real engine presses Re-run, no list of every control is kept in the repo, and the journeys through the pretend provider run at normal speed only | [`shell` README](../../shell/README.md#known-limits) |
| Screen points of 12d that are not built: "About 4 min left" on the running page, the summary "929 words go to [service]", the question about variants of a name on the privacy page, "Picked last time", and a word for a screen reader on a Read first row that was read | [`shell` README](../../shell/README.md#known-limits) |
| The installed app is tested on Windows Server 2025, with one screen and no display scaling. Windows 11 at home and SmartScreen wait for a person, before `1.0.0` | [`installer` README](../../installer/README.md#known-limits) |
| Two relations of the testing strategy are not run: a harmless edit changes nothing, and worse never looks better. Stage 10 runs the injected one only (owner, 13 Dec 2026) | [testing strategy 7.3](../testing-strategy.md#73-relations-that-must-hold) |
| Tune the warning for a page with more than 1 in 20 undecodable characters on the test set (after stage 10; owner, 14 Dec 2026) | [ADR 0012 action item 2](../adr/0012-missing-unsure-and-evidence-failures.md#action-items) |
| Check the reading order of two-column PDFs (after stage 10; owner, 14 Dec 2026) | [stage 5, section 9](stage-05-ingest-word-pdf.md#9-notes-for-the-next-stage) |
| 26 of 510 real PDF contracts gave low-contrast warnings that nobody inspected (after stage 10; owner, 14 Dec 2026) | [stage 5, section 9](stage-05-ingest-word-pdf.md#9-notes-for-the-next-stage) |
| Very pale grey text on white is not flagged down to level `#E7`; `#E8` and lighter are flagged (measured 1 Dec 2026; after stage 10; owner, 14 Dec 2026) | [`ingest` README](../../src/clause_tracer/ingest/README.md#read_pdf_file) |
| Count how often real PDF contracts show the clause faults (after stage 10; owner, 14 Dec 2026) | [stage 5, section 9](stage-05-ingest-word-pdf.md#9-notes-for-the-next-stage) |
| Look again at how Word footnotes are handled, with real contracts (after stage 10; owner, 14 Dec 2026) | [stage 5, section 6](stage-05-ingest-word-pdf.md#6-open-questions) |
| After stage 10 (owner, 14 Dec 2026): position 7b of the sample was "acceptable" from the `.txt` file and "unsure" twice from the PDF, which splits the schedule differently (13 Dec 2026) | [stage 9, S9-M6-T9](stage-09-openrouter-and-first-run.md#s9-m6-t9-check-33-the-planted-instruction-gated-owner-only) |
| Move the repo to a GitHub organisation before the landing page goes live | [Spec 13](../spec.md#13-open-decisions-before-coding) |
| Whether to register a trade mark | [Spec 13](../spec.md#13-open-decisions-before-coding) |
| Not verified: automated accessibility checks, a vulnerability scan command, screen readers, the licences of public hostile-file collections | [testing strategy 15](../testing-strategy.md#15-open-points) |
| Promised but run by no step yet: 90% coverage of changed lines | [testing strategy 11](../testing-strategy.md#11-coverage-targets), [12](../testing-strategy.md#12-when-each-test-runs) |
| Other action items in the decision records are unticked, and some of them are done; the owner ticks them | [decision records](../adr/) |
| Some code review findings of stage 4 were skipped; the one that changes output is the ZIP code limit under `privacy` below | [stage 4, section 9](stage-04-privacy.md#9-notes-for-the-next-stage) |
| The rules of the `scripts` README (standard library only, tests in `tests/`) do not match `check_licences.py` and the two sample build scripts | [`scripts` README](../../scripts/README.md) |

### Not proven yet

| Point | Full text |
| --- | --- |
| No file saved by Microsoft Word or LibreOffice has been tested | [stage 5 plan](stage-05-ingest-word-pdf.md) |
| The PDF tests use invented files; real scans and Windows were not measured | [stage 5, section 9](stage-05-ingest-word-pdf.md#9-notes-for-the-next-stage) |
| On Windows, no test shows that the reader reports reason `memory`: the 600 MiB limit of `test_too_greedy` does not stop that file there, and the test is skipped | [stage 5, section 9](stage-05-ingest-word-pdf.md#9-notes-for-the-next-stage) |
| The development machine runs Python 3.13 and CI runs 3.12 | [stage 5, section 4](stage-05-ingest-word-pdf.md#4-checks-before-starting) |
| The image-bomb page-budget test is unstable, is marked `timing`, and no job runs it | [stage 5, section 8](stage-05-ingest-word-pdf.md#8-change-log) |
| File fuzzing does not guide the native PDF and XML code, and the nightly run does not cover Windows | [stage 5, section 5](stage-05-ingest-word-pdf.md#5-milestones-and-tasks) |
| The file mutation test passes the reasons `too_slow`, `page_too_slow` and `memory`, so it does not see a hang or a memory blow-up that a small changed file causes | [stage 5, section 5](stage-05-ingest-word-pdf.md#5-milestones-and-tasks) |
| The reading process is not a security sandbox | [`cli` README](../../src/clause_tracer/cli/README.md#not-a-sandbox) |

### Open privacy faults

None. Stage 9 fixed the four faults found on 27 Nov 2026.

### Known limits by module

Accepted or recorded behaviour. A line here is a short name only.

**`core`** ([stage 6, question 15](stage-06-store-secrets-runner.md#6-open-questions))

- After a clock that was ahead at a lowering, a later lowering is not applied until that date passes. Reviews are kept longer, never deleted sooner.

**`privacy`** ([full list](../../src/clause_tracer/privacy/README.md#known-limits))

- People found only by the detector, and names or addresses wrapped over a line in a narrow column or a short line.
- A cut suggestion can leave part of a word outside the hidden span.
- Names with an apostrophe or hyphen can be hidden in part; the check on real contracts of 26 Nov 2026 did not close this.
- Capitals outside Latin-1 (`Łukasz`, Greek, Cyrillic) are not found.
- Short names: one-word names also written in small letters, nicknames, role words, endings read wrongly, one short name for two firms.
- Companies: only `Ltd` and `Limited` swap, a leftover ending is not joined, `Delta, NV` is not found, an honorific can stay inside the span.
- Addresses: UK, US, Canadian and street-word styles only; a long chain keeps only its last part hidden; a US state code that is also a word (`ID`, `OK`) before five digits is read as a ZIP.
- Numbers: no IBAN length check, no non-UK bank formats, some UK numbers need a keyword or prefix, no lower-case NINO or 4-6-5 card spacing, false matches on references, a value can run into the next number.
- A common-word name at a sentence start, or a term only the detector flags, can stay readable.
- The governing-law rule keeps only a closed list of places.
- Look-alike letters in a word of one alphabet, a heading word inside a long company name in capitals, web-style company names, `Limited Liability Company` spelled out, and ordinary words that the detector marks as names.

**`links`** ([full list](../../src/clause_tracer/links/README.md#known-limits))

- Not read: `cl. 5`, `Part 2`, "the clause above", definitions without quotes, definition tables.
- Left unresolved: duplicated numbers, `Annex 1` with `Appendix 1`, `Article 5.1`, a space before a bracket.
- Only the first `prevails` verb of a sentence is read.
- Outside documents: lower-case and all-capital names are missed, long names are cut, generic names are listed.
- A capitalised run at a sentence start is never reported as undefined, and quote marks are not paired.
- A reference broken by a hidden character is not found.

**`ingest`, clause splitting** ([README](../../src/clause_tracer/ingest/README.md#what-the-splitter-reads-and-what-it-does-not), [stage 2, section 9](stage-02-ingest.md#9-notes-for-the-next-stage))

- A skipped number does not start a clause, and a numbered list inside a clause becomes clauses.
- `A)`, `1)`, `A.`, `I.`, `a.`, `i.`, `Section 5`, `Clause 5.1`, Roman numbers without a keyword and long unnumbered headings are not read.
- Short lines, `Signed` or `Executed` sentences and a first line in title case can become headings.
- Prose after a table joins the last row, a colon at a wrapped line breaks a sentence, and a sentence break can be missed.
- The match key assumes that no cut falls on a combining mark.
- PDF and Word faults: question 26 above.

**`ingest`, Word files** ([README](../../src/clause_tracer/ingest/README.md))

- Near-white and theme colours, table fills and table styles are not checked.
- Symbols are checked in the body only, a text box moves after its paragraph, a list start over 32,767 is read as 1, and a letter list past 780 is unknown.
- The last explicit hidden setting wins, not the toggle rule of Word.

**`ingest`, PDF files** ([README](../../src/clause_tracer/ingest/README.md))

- Reading order follows the file, so two columns, reversed streams and rotated pages can mix lines.
- A scanned signature page can be named scanned; the furniture rule can mark data lines and miss changing headers.
- Form fields, comments and stamps are not read, and a page whose only words are in them is refused as empty. XFA forms are not checked.
- **A word struck out or marked for removal by an annotation is still read as normal text; the page is named.**
- Odd characters: no Unicode map, text drawn twice, a high superscript.
- Hidden text can be missed: some layer settings, white on light grey, one dark pixel, text under a photo.
- The tags of a tagged PDF are not read.
- A character map that gives U+FFFF gives no unreadable character, because PDFium returns the character's own code (measured 1 Dec 2026).

**`ingest`, all kinds** ([limits](../../src/clause_tracer/ingest/README.md#limits), [Unicode checks](../../src/clause_tracer/ingest/README.md#unicode-checks))

- A line-end hyphen is kept. Look-alike letters are in the stage 8 table above.
- Noncharacters are checked for PDF files only (S5-M6-T10): pasted text with U+FFFF or U+FDD0 gives no warning (measured 1 Dec 2026), and Word files are not tested.
- About 5,000,000 invisible characters end as a memory error.
- A fully scanned PDF with too many hidden items is refused for the items, not as a scan.

**`adapters/storage`** ([full list](../../src/clause_tracer/adapters/storage/README.md#known-limits))

- A backup made before a migration keeps the old keys.
- On a disk that keeps old blocks, such as an SSD, deleted data can stay; only the destroyed review key protects it.

**`adapters/keyring`** ([full list](../../src/clause_tracer/adapters/keyring/README.md#known-limits))

- The frozen app is not checked yet; the real Secret Service is tested with gnome-keyring only.
- The passphrase path is used only where Linux has no password store.
- A stop between delete and set in `put_secret` loses that secret.
- Without a password store window, making a store may stop with `locked` every time (not tested).

**`adapters/presidio`** ([full list](../../src/clause_tracer/adapters/presidio/README.md#known-limits), [stage 7, section 9](stage-07-presidio-adapter.md#9-notes-for-the-next-stage))

- The model wheel is not on PyPI, so `pip install` of the built package cannot find it (stage 12 decides).
- The window rule keeps a name whole only when it is shorter than the overlap of 1,000 characters.
- A Draft made before stage 7 does not show Presidio's findings (question 8).
- The model reads English only.
- Mapping `ORG` to company can hide statute titles, courts and role words: the control set hid 3 of 8 phrases.
- The speed is measured on a CI runner only, on the sample text repeated to 60,000 characters.
- The claim on the planted set is a bound, not a proof for real contracts. Uncued addresses stayed readable in 26 of 50 cases with Presidio.

**`cli`** ([full list](../../src/clause_tracer/cli/README.md#known-limits))

- A stop during `review` can leave a Draft with no source file.
- Closed standard error during a run ends it as Failed.
- On Windows, a stray `EINVAL` ends a command with no words.
- A read-only `logs` folder prints a Python logging error.
- On Windows, `engine_busy` can show for a short time after a crash.
- The reading process is not a security sandbox (also under "Not proven yet").
