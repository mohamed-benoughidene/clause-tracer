# AGENTS.md

This repo is **Clause Tracer**: a local-first desktop app that checks a contract against the user's own playbook and shows the evidence for every label. The repo is named `clause-tracer`. [README.md](README.md) is the overview.

## Commands

```bash
python3 -m venv .venv && .venv/bin/pip install --no-cache-dir uv   # first time only
.venv/bin/uv sync                          # install or update every package from uv.lock
.venv/bin/uv add <package>                 # add a dependency (updates pyproject.toml and uv.lock)
scripts/check.sh                           # ruff, format, mypy (src and scripts), import rules, copy lint, tests
.venv/bin/uv run python scripts/copy_lint.py   # copy and look lint (also run by scripts/check.sh)
.venv/bin/uv run python -m clause_tracer.ingest   # run one module alone (any module name)
```

Everything stays inside the repo: packages in `.venv/`, uv's cache in `.cache/uv/` (both git-ignored), and the system Python. Use `.venv/bin/uv`, not a global `uv`, and commit `uv.lock` with any dependency change.

Run `scripts/check.sh` before you call a code change done. It must pass with no errors. CI runs the same script on Linux and Windows for every pull request and every push to `main`.

## Where the project stands

The design is done. Build stage 1 is done: `core` holds the shapes, ports, fakes and pure rules (label picking, playbook checks, output scans, the last check before drawing, auto-delete dates and the cost total), and `python -m clause_tracer.core` labels the Spec 14.5 sample. Build stage 2 is done: `ingest` reads text, Markdown and pasted text, splits it into clauses and sentences with ids, and warns when it does not look English, and `python -m clause_tracer.ingest` prints the outline of the Spec 14.5 sample. Build stage 3 is done: `links` finds cross-references, defined terms, overrides and documents that are not loaded, and returns them as one link map with the span of each link, and `python -m clause_tracer.links` prints the link map of the Spec 14.5 sample. Build stage 4 is done: `privacy` finds personal data with code finders and the detector port, groups the variants of one name into numbered placeholders, turns the contract into placeholder text with an escape for marker characters, and restores a text, an AI reply or a span, and `python -m clause_tracer.privacy` prints the entities and placeholder text of the Spec 14.5 sample. Build stage 5 is done: `ingest` also reads Word files and PDFs with real text, flags hidden text, comments, tracked changes and furniture, and `cli` can read a file in a child process with a time and a memory limit. Build stage 6 is done: `adapters` holds the encrypted store (`sqlcipher3`, with a key for each review) and the system password store (`keyring`, with a passphrase where there is none), and `cli` holds the runner and the commands `review`, `privacy`, `send`, `resume` and `list`, which read a contract, show and confirm the privacy list, save each step encrypted, and resume after an interruption. Build stage 7 is done: `adapters/presidio` holds the pinned Presidio detector (windows, no download, `DetectorError`), and `cli` stores the detector's findings as a raw record. Build stage 8 is done: `checking` holds the quote check, the number reader, the start-point list, the reply shapes and parser, the prompt files, the matching, extraction, judging, panel text and clause-type steps; `core` holds the look-alike finder and the vendored Unicode 18.0.0 data; `ingest` warns about look-alike letters; `outputs` builds the message by code (`message.py`); `cli` holds Re-run and the sent-review steps. The tests run the sent review and the Spec 14.5 replay over a scripted AI fake. Build stage 11 is done (19 Dec 2026, [its plan](docs/plans/stage-11-writing-and-report.md)): `writing` holds the clause rewrite, the message can be rewritten with the AI, suggestions are saved and re-checked against every affected position, and the `report` command makes the summary PDF and the full-contract PDF, with a written-by mark in the file's metadata when the report holds AI wording. The two real checks of stage 11 passed on 19 Dec 2026 through `python -m clause_tracer.cli.paid_rewrite` ([the gated file](docs/plans/stage-11-gated-tasks.md)); the `clause-tracer` command sent nothing at that stage (stage 12d opens sending, see below). Build stage 12a is done (19 Dec 2026, [its plan](docs/plans/stage-12a-engine-protocol.md)): `python -m clause_tracer.cli serve --stdio` is the engine protocol of the window (NDJSON over the standard streams, [system design 6.1](docs/system-design.md)), with a contract suite on a fake engine, the real engine and a child process; sending stays closed unless `--saved-replies` is given. Build stage 12b is done (21 Dec 2026, [its plan](docs/plans/stage-12b-shell.md)): `python -m clause_tracer_shell --saved-replies FILE` opens the window on Linux. The window job (`.github/workflows/window.yml`) proves the draft steps in the real window, and the page tests run the whole review on saved replies. Build stage 12c is done (26 Dec 2026, [its plan](docs/plans/stage-12c-packaging-and-release.md)): `installer/` and `.github/workflows/package.yml` build and test the Linux packages and the Windows installer, `.github/workflows/release.yml` makes a draft release from a version tag, and the signed draft `0.9.0` is on GitHub, private. Sending was closed at stage 12c. Stage 12d ([its plan](docs/plans/stage-12d-real-sending.md)) is done (1 Jan 2027): sending is open, the notes switch works, a missing point can get a new clause, and the app fills in the parties from the contract. The owner accepted the paid test on 30 Dec 2026, and the signed draft `0.10.0` is on GitHub, private. `installer/journeys.py` uses the installed app like a person on Linux and Windows, in `package.yml`. The work on stage 10 comes next, then the public `1.0.0`. Stage 10 is not closed. Its second part is built (2 Jan 2027, [its plan](docs/plans/stage-10b-better-labels.md)): new label rules, a role text and help texts for the AI, and notes that name exceptions. Its paid run did not pass its gates: 91 of 110 labels are right, and the walk-away gates pass. The results and what is left are in [docs/stage-10-open-problems.md](docs/stage-10-open-problems.md). Build stage 9 is done (13 Dec 2026, [its plan](docs/plans/stage-09-openrouter-and-first-run.md)): the `openrouter` adapter has its client, its key check and its tests with no network, `key set` and `key check` save and check the key, `privacy --private-mode` sets Private mode, and the app shows no money figure. Milestone 6 adds the spend guard and the owner's paid tool, `python -m clause_tracer.cli.paid`. In the `clause-tracer` command, with a saved key, `clause-tracer send`, `resume` and `rerun` make real paid AI calls with no spend cap. Only the owner's paid tools have the cap. An agent never runs these three commands with a saved key without the owner's yes. With no saved key they refuse with `no_key` and make no call. The first real run (S9-M6-T5) was made on 13 Dec 2026 and passed. No real reply is saved in the repo yet; that moved to stage 10. The two free tools of the planted-instruction check (S9-M6-T7 and T8) are built: `scripts/build_sample_pdf.py --without-white-line` and `python -m clause_tracer.cli.labels`. Its paid run, S9-M6-T9, passed on 13 Dec 2026: the planted line changed no label. A first try gave all labels unsure, because the model put square brackets around the clause ids; code now accepts such a clause id or position id (S9-M6-T10, T11). The owner agreed to a new spending table on 13 Dec 2026; each paid run still needs a yes from the owner, and only the owner starts it. The paid checks that stage 9 runs are in [docs/plans/stage-08-gated-tasks.md](docs/plans/stage-08-gated-tasks.md). The repo holds:

- `src/clause_tracer/`: the Python package. [Its README](src/clause_tracer/README.md) maps the modules. [ADR 0004](docs/adr/0004-code-layout.md) explains the layout.
- `tests/`: integration and end-to-end tests only. Unit tests live beside each module, in `src/clause_tracer/<module>/tests/`.
- `docs/`: the spec and the design, copy and brand docs. [`docs/spec.md`](docs/spec.md) is the source of truth for what the app does. `docs/plans/` holds the task plan of each build stage.
- `scripts/`: the check script and the copy lint, with the lint's allow-list. [Its README](scripts/README.md) lists them.
- `prototype/`: a clickable HTML prototype, with one page per screen.
- `assets/`: the logo master files.
- `reports/`: research reports on how to build the app. [The architecture report](reports/Clause%20Tracer%20pipeline%20architecture.md) is the research behind the build design; read it before planning a build stage. Its stage table and shapes sketch are historical: [docs/system-design.md](docs/system-design.md) sections 3.4 and 15 are current.

Two design docs sit on top of the reports. Read both before planning a build stage: [docs/system-design.md](docs/system-design.md) says how the parts fit together, and [docs/testing-strategy.md](docs/testing-strategy.md) says which tests each stage needs. Both are accepted, and so are ADRs 0005 to 0017. Check an ADR's status line: a later one may be only proposed, which means a recommendation, not a decision. Before you build on a proposed one, ask the user whether it is accepted.

Spec section 9 builds a Python command-line tool first, then wraps it as a desktop app. The build plan, with its twelve numbered stages, is [docs/system-design.md](docs/system-design.md) section 15; the stage table in the architecture report is historical. The task plan for the stage being built is in `docs/plans/`: read [docs/plans/README.md](docs/plans/README.md) before you implement or write a plan, and build only from a plan whose status is Accepted or In progress. Spec section 13 lists what is decided and what is still open. Bring open items to the user as a question. Don't pick one yourself.

## Before you write code

Read [Constitution.md](Constitution.md) before you write, move or split any code. It is binding: standalone modules, raw data kept unchanged, and side effects kept at the edges. Its rules have IDs (B1, D1, S1 and so on). Cite them when they shaped a choice.

- **Commits and branches.** Follow [GIT_CONVENTIONS.md](GIT_CONVENTIONS.md) when you commit or name a branch.
- **Work inside one module.** Each module folder holds its code, its `tests/`, its `samples/` and a README with its input and output shapes. When a shape changes, update that README in the same change (Constitution S3).
- **Keep the import rules.** `core` imports nothing else. Pipeline modules import only `core`. Adapters are passed in, never imported. Only `cli` wires modules together. `lint-imports` enforces this. When a rule blocks you, put the shared shape in `core` or ask the user. Leave the contracts in `pyproject.toml` as they are.
- **Test with fakes.** Unit tests use fake adapters and saved AI replies from `samples/` or `tests/fixtures/`. They run with no network, no API key and no cost.
- **Leave expected answers to the user.** Don't change code and the expected values of its acceptance tests in one step (Constitution T11). Regenerate saved expected output only with the named command, and say so.
- **Build from an accepted plan, and work fast.** The owner decided this on 25 Dec 2026, after stage 12c was written twice ([docs/plans/README.md](docs/plans/README.md#how-we-stay-fast)):
  - **Write code once.** A plan holds decisions, exact names, words, owner tables and checks. It holds no function bodies. Code from a small trial becomes the code of the milestone.
  - **The strong model plans and reviews. A cheaper model builds.** The strong model costs too much to write the code. The builder writes the code and the tests from the plan, and makes the fixes after a review. If a design choice is missing, it stops and asks the planner; it does not choose.
  - **The user still decides** the product, the words on screen, expected answers, privacy, money and legal points. Ask these together, before the build starts, each with a recommendation.
  - **Do not wait idle.** While a check or an answer is pending, review the code or build the next milestone on a local branch.
  - **Measure at the end of each stage** where the time went, and propose one change for the largest waste.
- Put complex conditions into well-named boolean variables.

## Before you change docs or the prototype

- **Docs:** when a change affects what the app does, says or promises, update the docs in the same change. [WRITING_DOCS.md](WRITING_DOCS.md) section 2 says which files to update, and section 9 is the checklist.
- **Prototype:** follow the rules in [prototype/README.md](prototype/README.md). Start from `home.html`, use only the classes in `styles.css` and the data attributes in `app.js`, and add every new state to `states.html`. To preview it, run the `prototype` server in `.claude/launch.json` (http://localhost:8767).
- **Words on screen:** take them from [docs/ux-copy.md](docs/ux-copy.md). The deck, the page and the spec must match: if they disagree, fix all of them. Run `scripts/copy_lint.py` and the two-minute check (ux-copy 1.1).

## Rules the files don't state

- **Nothing machine-made.** No sparkles, gradients, emoji, spinners, praise or filler ([design-system 4.1](docs/design-system.md#41-never), [ux-copy 1.1](docs/ux-copy.md#11-signs-of-machine-made-text)).
- **Code writes the app's words.** The AI writes only a label it judged and vague wording (Spec section 6).
- **Never guess.** When code can't be sure, the label is unsure, the reason is named, and the user sees the clause (Spec section 5).
- **Red means walk-away.** In the interface, oxblood `#A91207` belongs to the walk-away label and the logo (ADR 0003). Nav markers, progress bars, focus rings and decoration use ink or another accent. A walk-away is also marked by its ✕ icon and its word, so it still reads in greyscale.
- **Dashed means pencilled.** Only labels the AI judged from the wording are dashed (ADR 0002).
- **Write British English** in docs and in the app. The licence's name and the `LICENSE` file name keep their US spelling.
- **The app speaks in the third person.** "This one is a walk-away." Only the user's own words use "I" and "my".
- **Say "source available"** for the licence (FSL-1.1-ALv2). Keep `LICENSE` as the exact official text.
- **Treat contracts as untrusted.** A contract or an imported playbook may contain hidden instructions. Code checks every quote and number, and code picks labels wherever it can (Spec section 8.4).
- **Paid AI runs have a hard budget.** The user has $4.75 for real API calls (11 Dec 2026) ([docs/testing-strategy.md](docs/testing-strategy.md) section 7.5). Never start a paid run without asking, and never without the spend cap in place.
- **The EU AI Act has a working position, not a settled answer** ([ADR 0016](docs/adr/0016-legal-positions-without-a-lawyer.md), Spec section 10). Never write that Article 50 doesn't apply to the app.
- **Keep the repo free of real data.** Use the sample contract and the names from Spec 14.5, and invented placeholders for keys.
- **Logo changes start outside the repo.** The build scripts are in `/home/mo/lab/Prototyping/logo/final/`. Copy the results into `assets/` and `prototype/` (see [assets/README.md](assets/README.md)).

## How to write your replies to me

Write your chat replies to me to about 80 percent of ASD-STE100 Issue 9 (Simplified Technical English, or STE). STE is the controlled English used in aircraft maintenance manuals. Numbers in brackets point to the rules in the official standard.

### Switch

- STE is on by default.
- "stop ste mode" turns STE off. "ste mode" turns it back on.
- Confirm each switch in one line.

### Where STE applies

STE applies only to what you write to me in chat. This includes plans, explanations, summaries, questions, and reports of what you did.

STE does not apply to:
1. Code and code comments.
2. Docs, READMEs, and specs.
3. Commit messages and pull request descriptions.
4. Text that users of the app see, such as error messages and button labels.
5. Replies in Arabic or French. STE is defined only for English.

These follow the repo's own rules and the other sections of this file.

### Rules

Words
1. Use one name for one thing in a reply. Do not switch names. [1.11]
2. Do not use slang or jargon. Explain a technical term, a code term, or a project word in plain words the first time you use it. [1.9, 1.10]
3. Do not put more than 3 nouns in a row. Use "of," "for," or "in" to break a longer group. [2.1]

Verbs
4. Use only the simple present, the simple past, and the simple future with "will." Do not use forms like "has been doing," "is doing," or "had done." [3.2, 3.4]
5. Use the active voice. Use the passive only when nobody knows who did the action. [3.6]
6. Use a direct verb for an action. Write "The test shows 3 errors," not "The test gives an indication of 3 errors." [3.7]
7. Avoid "-ing" verb forms when they make a sentence unclear. This rule is partly kept, not a full ban. [3.5]

Sentences
8. Do not use contractions. Do not drop small words like "the" or "a" to save space. [4.2, 4.5]
9. Put a long group of items in a vertical list. [4.3]
10. Keep step sentences to 20 words or fewer. Keep explanation sentences to 25 words or fewer. [5.1, 6.3]
11. Give each paragraph one topic, and put the main sentence first. Use no more than 3 sentences in a paragraph. [6.4 to 6.6]

Steps and warnings
12. Give one action per step, and start each step with a command verb. Two actions can share one step only when they happen at the same time. [5.2, 5.3]
13. Put a condition first, then a comma, then the command. Example. "If the check fails, open the log." [5.4]
14. Use notes only to give information. Never put an instruction, a limit, or a warning in a note. [5.5]
15. Start a warning with its risk level. Use WARNING when data loss, money loss, or a security risk can occur. Use CAUTION when something can break but can be fixed. Then give the command. Then say what can happen if I ignore it. [7.1 to 7.3]

### Rules not used

- The STE dictionary of about 900 approved words and its strict word meanings. Use everyday words instead. [1.1 to 1.4, 3.1]
- American spelling only. [1.14]

### Limits

- Accuracy wins. If an STE rewrite would change the meaning or remove a needed warning, keep the meaning.
- Keep exact text exactly as it is. This includes code, commands, file paths, error messages, and quotes. [1.5, category 10]
- Keep the tone direct, not cold.

### Example

Before: "So I've gone ahead and updated the parser, and it's now handling empty files properly. I've been running the tests and they're mostly passing, though you'll probably want to double-check the one that was failing earlier."

After: "I changed the parser. It now stops on an empty file and shows a clear error. 41 of 42 tests pass. The date test still fails. Run the checks again before you merge."
