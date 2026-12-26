# Stage 12c plan: packaging, release and the last window items

| | |
| --- | --- |
| Stage | 12c, packaging and release, with 14 window items that 12b left out |
| Status | Done (26 Dec 2026) |
| Branch | One branch for each milestone: `feat/package-mN-short-name` |
| Accepted on | 25 Dec 2026, by the owner, with the answers in part 6. The owner gave one yes for the eight merges of the milestones; the tag, the draft release and the signature need their own yes |
| Stage outline | [System design section 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging) |

## 1. Goal

Clause Tracer installs on Linux and Windows 11, and a full review runs in the installed app. A signed draft release, `0.9.0`, is on GitHub, with sending still closed.

## 2. Scope

### Builds

- **M1.** One entry point for the file reader, the engine and the window; the build recipe for both systems; PyGObject in `uv.lock`; `pikepdf`, PyGObject and the report fonts shipped whole, with a test that fails on an absent file; missing standard streams on Windows; the GTK environment reset; the `WEBVIEW2_` variables removed; the first page says why a start fails or waits; one source for the version number; saved replies made with the real detector, kept apart from the stage 8 ones; the self test runs a whole review.
- **M2.** The `.deb` and the `tar.gz`; the `Depends:` line, menu entry and icon; Python's `readline` module left out and `libbz2` shipped; two equal builds of the files that get signed; checks on Ubuntu 24.04, the newest Ubuntu and Fedora, under Wayland and X11, with and without a session bus; the network check.
- **M3.** The Inno Setup installer, with no admin rights; the Windows 11 check and the WebView2 check; the mutex; the job object that ends the engine; tests that no debugging port opens; shortcut and icon; the network check.
- **M4.** The hidden-text count; split, merge, the keys, dragging, Undo and the "One box looks cut" card, after the owner's table of cut boxes; adding or replacing a private text; ticking a kept row again after a reload; the Schedules row.
- **M5.** Rename a review; keep the Read marks; keep the earlier suggestion; confirm a new personal item; edit a suggestion; "Why this matters" notes in the user's own playbooks; a blank playbook.
- **M6.** The ready-made results of the sample contract; the one label wrong on purpose; the banner and the answer card; the first-launch and Help buttons; the key guide; proof that a real review never gets the wrong label.
- **M7.** The two buttons in Settings; one engine action that deletes the reviews before the key; the question of the Windows uninstaller; the Help text for Linux. No test may touch the real password store or data folder of a developer's computer.
- **M8.** The licences page and its test; the SBOM; the `pikepdf` source archive; the release workflow with attestations; the owner's signing key; the weekly vulnerability check; the secret scan; the mutation report; text at 200% in a 1366 px window; the words of the download page; the docs.

### Leaves to later stages

- **To 12d:** "Add a clause from a Missing list item"; the "Turn private mode off…" button of a stopped review and the "Mixed" banner; `cost_usd` on standard error; real sending; sending the why notes to the AI; the paid test; the blind self-test; the legal checks and the AI Act Service Desk reply; the click-through by a person; the public release `1.0.0`.
- **Not planned:** Windows 10, macOS, an update that installs itself.

## 3. Read first

- [Spec sections 4.1, 8, 9, 10, 11 and 14.1](../spec.md)
- [System design sections 6.1, 13 and 15.12](../system-design.md)
- [Testing strategy sections 1, 9 and 12](../testing-strategy.md)
- [ADR 0009](../adr/0009-desktop-shell-protocol-and-packaging.md) and [ADR 0014](../adr/0014-protection-and-release-integrity.md), with their amendments of 25 Dec 2026
- [The research report of stage 12c](../../reports/Stage%2012c%20packaging%20and%20release%20research.md), with the results of the trial build
- [The 12b plan, part 9](stage-12b-shell.md#9-notes-for-the-next-stage)
- [UX copy](../ux-copy.md) and the pages of [the prototype](../../prototype/README.md)

## 4. Checks before starting

- [x] The branch `spike/milestones` has 38 task commits on top of this plan.
- [x] Part 6 has the owner's answer to each question (25 Dec 2026).
- [x] The build, the installer and the checks of M1 to M3 ran on GitHub before the plan was written (branch `spike/packaging-real-app`, never merged).

## 5. Milestones and tasks

Eight milestones, not the two to six that the README asks for: the window items need the room (owner, 25 Dec 2026).

**The code exists already (owner, 25 Dec 2026).** The planner wrote and tested the code of 38 of the 40 tasks while it wrote this plan. No second model writes it again. The branch `spike/milestones` holds one commit for each task, and GitHub ran all checks on the end of each milestone. For each milestone:

1. Take its task commits onto a real branch `feat/package-mN-short-name`. Each commit gets a proper message, the footer `Task: S12C-Mn-Tn` and the tick in this plan.
2. The strong model runs a high-effort code review of the milestone. The cheaper model makes the fixes on that branch.
3. Push, open the pull request, and merge it when the checks are green and no important finding is open. The owner gave one yes for these merges. Stop and tell the owner when a check stays red.

The text of each task below says what its commit holds and how to check it. S12C-M8-T7 and T8 have no commit yet.

### M1: One program that starts itself

**Result:** The packaged folder opens its window and runs a full review on saved replies, on Linux and Windows, in CI. **Depends on:** None.

#### Decisions used by milestone 1

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| One frozen program: `--read-child` and `serve` run the engine, anything else opens the window | Planner, 25 Dec 2026 | [ADR 0009](../adr/0009-desktop-shell-protocol-and-packaging.md) |
| The window stays open when a start fails, and the first page gives the reason and the code | Planner, 25 Dec 2026; the words need the owner (question 1) | [UX copy 4.20](../ux-copy.md) |
| The version number stands in three files, and a test keeps them equal, because the shell may not import the engine | Planner, 25 Dec 2026 | S12C-M1-T1 |
| The browser part of Windows gets no network: the app's own pages need none, and the trial saw it contact Microsoft by itself | Planner, 25 Dec 2026 | S12C-M1-T6 |
| Pillow stays at 13.0.0: every version up to 13.0.0 has the open alert and no fixed version exists (checked 25 Dec 2026). The app never calls `ImageMath`, the part with the fault. M8 checks again | Planner, 25 Dec 2026 | This table |

- [x] **S12C-M1-T1: one test for the three version numbers**
  - **Build:** No code of the app. Two tests of `test_main.py` had the number `0.0.0` in them; they now take it from the package. `tests/test_version.py` reads `[project] version` from `pyproject.toml` with `tomllib`, and compares it with `clause_tracer.__version__` and `clause_tracer_shell.lifecycle.APP_VERSION`.
  - **Files:** `tests/test_version.py`, `src/clause_tracer/cli/tests/test_main.py`.
  - **Tests first:** `test_the_three_version_numbers_are_equal`. It passes at once, because all three are `0.0.0`. To see it fail, change `APP_VERSION` to `"0.0.1"`, run it, and change it back.
  - **Done when:** `.venv/bin/uv run pytest tests/test_version.py -q` shows 1 passed.
  - **Rules:** ADR 0009 (the shell and the engine share only the protocol).
  - **Depends on:** None

- [x] **S12C-M1-T2: saved replies that fit the real detector**
  - **Build:** The real detector hides "this Agreement" in 7.1 and 9.1 as `⟦Company 1⟧`, so two of the stage 8 replies quote words the app never sent. `scripts/record_packaged_replies.py` has `packaged_bodies() -> dict[str, str]` and `record_packaged(output_path: Path = PACKAGED_REPLAY_PATH) -> frozenset[str]`; it runs the sample with `PresidioDetector` and writes `tests/fixtures/packaged/replay.json`. `record_stage8_fixtures.py` gets `write_replay(replay, output_path)`, used by both. `sample_recordings(path: Path = REPLAY)` and the new `PACKAGED_REPLAY` are in `sample_replies.py`. `make_saved_replies.py` takes `--packaged`.
  - **Files:** the commit shows them. The two bodies in `tests/fixtures/packaged/bodies/` are part of the commit.
  - **Tests first:** in `tests/test_record_packaged_replies.py`: `test_only_two_replies_differ_and_only_in_the_placeholder` and `test_the_committed_file_is_what_the_recorder_writes` (marked `real_model`).
  - **Done when:** `.venv/bin/uv run pytest tests/test_record_packaged_replies.py -m "real_model or not real_model" -q` shows 2 passed, and `git status` shows no change after `.venv/bin/uv run python scripts/record_packaged_replies.py`.
  - **Rules:** Constitution T11 (the labels are those of Spec 14.5; if a label differs, stop and ask the owner), D1.
  - **Depends on:** None

- [x] **S12C-M1-T3: the self test runs a whole review**
  - **Build:** `selftest._journey(api) -> dict[str, object]` now also starts the review, waits for `review_ready` with `_wait_for_the_end(api, after)` (limit `REVIEW_WAIT_SECONDS = 60.0`), reads the label counts, and makes the `summary` and `full` PDF reports beside the result file. The result file holds `{"ok": true, "counts": {...}}`.
  - **Files:** `shell/clause_tracer_shell/selftest.py`, its test, `shell/window_tests/test_real_window.py`, `shell/README.md`.
  - **Tests first:** `test_selftest_runs_a_whole_review_on_the_fake_engine`, `test_selftest_fails_when_the_review_fails`; the window test expects the counts 4 acceptable, 1 preferred, 3 unsure, 3 walk-away.
  - **Done when:** `.venv/bin/uv run pytest shell/clause_tracer_shell/tests/test_selftest.py -q` passes, and the `window` job passes on the pull request.
  - **Rules:** Constitution T13; Spec 14.5.
  - **Depends on:** S12C-M1-T2

- [x] **S12C-M1-T4: the bridge says how the start went**
  - **Build:** `Api.start_state() -> dict[str, object]` gives `{"state": "starting" | "ready" | "failed", "code": str, "reason": str}`. `Api._start_ready()` and `Api._start_failed(error: EngineError)` set it. `Shell.run` no longer closes the window when the engine does not start: it waits until the user closes it, and the exit code is then 1. `engine_command` gives `[sys.executable, "serve", "--stdio"]` when `sys.frozen` is set.
  - **Files:** `api.py`, `lifecycle.py`, their tests, `tests/fake_stdio.py` (new variable `FAKE_HELLO_FAILS`), the module README.
  - **Tests first:** `test_a_refused_start_keeps_the_window_and_gives_the_reason`, `test_an_engine_that_is_not_there_keeps_the_window`, `test_a_good_start_is_ready`, `test_the_packaged_app_starts_itself`.
  - **Done when:** `.venv/bin/uv run pytest shell/clause_tracer_shell -q` passes.
  - **Rules:** Constitution D4; system design 6.1.
  - **Depends on:** None

- [x] **S12C-M1-T5: the first page shows why a start waits or fails**
  - **Build:** `boot.html` gets the card `#start-card`. `boot.js` reads `start_state` every 250 ms, shows the waiting words after 10 seconds, and shows the words of the code when the start failed. The words are `CT_TEXT.start` in `words.js`, equal to UX copy 4.20. **A fault fixed here:** `boot.html`, `settings.html` and `privacy-check.html` never listened to the engine's events, so the passphrase question never reached the user. Each now calls `CT_BRIDGE.startEvents`.
  - **Files:** the commit shows them.
  - **Tests first:** in `shell/page_tests/test_start_state.py`: `test_a_failed_start_says_why`, `test_a_long_wait_says_so`, `test_the_passphrase_dialog_opens_from_the_event_stream`, `test_a_page_with_an_ask_listens_for_it`. `test_boot_does_not_use_window_name` in `test_first_launch.py` now holds the page while it reads it, because it failed once in WebKit.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_start_state.py -q` passes in Chromium and WebKit, and `.venv/bin/uv run python scripts/copy_lint.py` shows 0 FAIL.
  - **Rules:** AGENTS.md ("Words on screen"). The words must have the owner's yes first (question 1).
  - **Depends on:** S12C-M1-T4

- [x] **S12C-M1-T6: on Windows, the engine ends with the window, and the browser part has no network**
  - **Build:** `job.py`: `end_with_this_program(process: subprocess.Popen[bytes]) -> int | None` puts the child in a job object with the limit "kill on close" and gives its handle. It gives `None` on another system, and when Windows refuses. `EngineClient` keeps the handle in `self._job`. The engine already ends when its input closes; this is a second safety for a stuck engine. In `window.py`, `close_browser_network(control)` adds `NO_NETWORK` to the WebView2 control of pywebview before it starts. It relies on the order of the steps in pywebview 6.2.1: when that pin changes, the `windows` job must pass again before the merge.
  - **Files:** `job.py`, `client.py`, `window.py`, `tests/test_job.py`, `tests/test_window.py`, the module README.
  - **Tests first:** `test_other_systems_get_no_job`; `test_the_child_ends_when_the_parent_is_killed` (runs on Windows only); `test_the_browser_part_gets_no_network`.
  - **Done when:** `.venv/bin/uv run pytest shell/clause_tracer_shell/tests/test_job.py shell/clause_tracer_shell/tests/test_window.py -q` passes with 1 skipped on Linux, and the `windows` job passes.
  - **Rules:** ADR 0009 ("a job object ends the engine").
  - **Depends on:** None

- [x] **S12C-M1-T7: the one program, and the packages that build it**
  - **Build:** `installer/entry.py` with `main(argv) -> int`, `prepare()`, `drop_webview2_settings(env)`, `use_system_gtk(env, bundle)`, `fill_missing_streams()` and `hold_mutex()`. In `pyproject.toml`: `psutil==7.2.2` in the group `dev`; the new groups `shell-linux` (`pygobject==3.50.0` on Linux) and `package` (`pyinstaller==6.22.3`); `installer` in the ruff, mypy and pytest paths. `uv.lock` is part of the commit.
  - **Files:** `pyproject.toml`, `uv.lock`, `installer/entry.py`, `installer/README.md`, `installer/tests/test_entry.py`.
  - **Tests first:** `test_the_first_word_picks_the_part` (5 cases), `test_every_webview2_setting_goes`, `test_gtk_comes_from_the_system`, `test_an_empty_environment_gets_the_system_folders`, `test_missing_streams_are_filled`.
  - **Done when:** `.venv/bin/uv run pytest installer -q` passes, and `git diff uv.lock` adds exactly eight packages (`altgraph`, `macholib`, `pefile`, `psutil`, `pycairo`, `pygobject`, `pyinstaller`, `pyinstaller-hooks-contrib`) and changes the version of none.
  - **Rules:** Constitution S1 (this is the only file that knows both packages), ADR 0009 (no debugging port).
  - **Depends on:** S12C-M1-T4

- [x] **S12C-M1-T8: the build recipe and the check of the program**
  - **Build:** `installer/clause-tracer.spec` makes `dist/clause-tracer/`. `pikepdf`, `gi` and `pygtkcompat` lie on disk whole, so a user can replace them (MPL-2.0, LGPL-2.1). `readline` stays out (GPL-3.0). `installer/check_app.py EXE REPLIES [--window-only]` checks the program from outside: whole packages, no `readline`, the reader for text, Word and PDF, a whole review in the window with the labels of Spec 14.5, no listening port, no address outside this computer, and nothing left after a kill. `app.py` now names the reason when the window library does not load.
  - **Files:** the commit shows them.
  - **Tests first:** in `installer/tests/test_check_app.py`: `test_a_whole_package_has_no_problem`, `test_an_absent_and_a_changed_file_are_named`, `test_readline_is_named`; the changed `test_main_without_pywebview_prints_how_to_install`.
  - **Done when:** `.venv/bin/uv run pytest installer shell/clause_tracer_shell -q` passes. The build itself is proved by the next task.
  - **Rules:** ADR 0014 (licences), ADR 0009.
  - **Depends on:** S12C-M1-T2, S12C-M1-T3, S12C-M1-T7

- [x] **S12C-M1-T9: the job that builds and checks both systems**
  - **Build:** `.github/workflows/package.yml` with the jobs `linux` and `windows`. No key, no AI call, no upload.
  - **Files:** `.github/workflows/package.yml`.
  - **Tests first:** None. The job is the check.
  - **Done when:** both jobs pass on the pull request, and each log shows `PASS a full review in the window` and no line that starts with `FAIL`.
  - **Rules:** AGENTS.md (no paid run); every action is pinned by commit.
  - **Depends on:** S12C-M1-T8

### M2: The Linux package

**Result:** A full review runs in the installed app on Linux. **Depends on:** M1.

#### Decisions used by milestone 2

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| A `.deb` built on Ubuntu 24.04, and a `tar.gz` for other systems | Owner | [ADR 0009](../adr/0009-desktop-shell-protocol-and-packaging.md) |
| The `Depends:` list is written in the code, and each build works it out again and stops when it differs | Planner, 25 Dec 2026 | S12C-M2-T1 |
| The app installs to `/opt/clause-tracer`, with a menu entry and icons. It adds no command to the path | Planner, 25 Dec 2026 | S12C-M2-T1 |
| On Fedora the user installs `openssl3-libs`: the newest Fedora has OpenSSL 4, and the app needs OpenSSL 3. The app ships no OpenSSL of its own, so the system keeps it safe | Planner, 25 Dec 2026 | S12C-M2-T2; the download page of M8 names it |
| Two builds of one commit give equal files, so a user can check a download | Owner | [ADR 0014](../adr/0014-protection-and-release-integrity.md) |

- [x] **S12C-M2-T1: the two Linux downloads**
  - **Build:** `installer/build_linux.py VERSION` makes `dist/clause-tracer_VERSION_amd64.deb` and `dist/clause-tracer-VERSION-linux-x86_64.tar.gz` from the packaged folder. Every time stamp is `SOURCE_DATE_EPOCH`, every owner is root and every list is sorted. It stops with a reason when the libraries of the app no longer match `DEPENDS`. When it stops, do not edit the list: tell the planner which package is new or gone.
  - **Files:** `installer/build_linux.py`, `installer/clause-tracer.desktop`, `installer/tests/test_build_linux.py`, `installer/README.md`.
  - **Tests first:** `test_package_of` (4 cases), `test_newest_glibc_compares_numbers`, `test_the_depends_line_is_sorted_and_has_no_gpl_readline`.
  - **Done when:** `.venv/bin/uv run pytest installer/tests/test_build_linux.py -q` passes. The build itself is proved by the next task.
  - **Rules:** ADR 0009, ADR 0014; Constitution D1.
  - **Depends on:** S12C-M1-T9

- [x] **S12C-M2-T2: the checks on three Linux systems**
  - **Build:** The job `linux` of `package.yml` gets four parts that run at the same time: `installed` (install the `.deb` on Ubuntu 24.04, run every check, remove it, and see that `/opt/clause-tracer` is gone), `ubuntu-rolling` and `fedora-latest` (`installer/check_in_container.sh`), and `equal-builds` (build twice, compare the SHA-256 of both downloads). `check_in_container.sh IMAGE DOWNLOAD REPLIES` runs a whole review three times in a container that has no network at all: on X11 with a session bus, on X11 without one, and on Wayland.
  - **Files:** `.github/workflows/package.yml`, `installer/check_in_container.sh`, `installer/README.md`.
  - **Tests first:** None. The job is the check.
  - **Done when:** the four parts pass on the pull request. The logs of `ubuntu-rolling` and `fedora-latest` each show `PASS a full review in the window` three times.
  - **Rules:** Constitution T13; testing strategy section 9.
  - **Depends on:** S12C-M2-T1

### M3: The Windows installer

**Result:** A full review runs in the installed app on Windows. **Depends on:** M1.

#### Decisions used by milestone 3

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| Windows 11 only; the installer refuses an older Windows | Owner, 25 Dec 2026 | [ADR 0009](../adr/0009-desktop-shell-protocol-and-packaging.md) |
| The installer only checks for WebView2. When it is absent, it says so and offers Microsoft's page | Owner, 25 Dec 2026 | ADR 0009 |
| The Windows 11 check is code in the script, not `MinVersion`, because `MinVersion` shows Inno Setup's own words | Planner, 25 Dec 2026 | S12C-M3-T1 |
| "Slow close" needs no task: the window hides at once, and the last browser files go within a few seconds | Planner, 25 Dec 2026 | This table |

- [x] **S12C-M3-T1: the installer script**
  - **Build:** `installer/clause-tracer.iss`: per user, with no admin rights, in `{autopf}\Clause Tracer`, with the licence page and a Start menu entry. `AppMutex` makes the installer and the uninstaller wait for an open app. An update removes the old `_internal` folder first. `InitializeSetup` refuses a Windows build below 22000, then a computer with no WebView2.
  - **Files:** `installer/clause-tracer.iss`, `installer/tests/test_setup_script.py`, `installer/README.md`, `docs/ux-copy.md` (section 4.21).
  - **Tests first:** `test_the_installer_looks_for_the_mutex_of_the_app`, `test_the_installer_asks_for_no_admin_rights`, `test_the_words_are_those_of_the_deck`.
  - **Done when:** `.venv/bin/uv run pytest installer/tests/test_setup_script.py -q` shows 3 passed.
  - **Rules:** AGENTS.md ("Words on screen"). The words must have the owner's yes first (question 2).
  - **Depends on:** S12C-M1-T9

- [x] **S12C-M3-T2: the checks of the installer**
  - **Build:** `installer/check_setup.py SETUP REPLIES` takes the WebView2 values out of the registry and expects a refusal, puts them back, installs, runs `check_app.py` on the installed app, asks for a debugging port through the registry and expects none, starts the uninstaller while the app is open and expects it to stop, then uninstalls and expects no folder. With `--refused-by-old-windows` it only expects the refusal. In `package.yml`, the job `windows` builds and checks the installer, and the job `old-windows` runs the refusal on `windows-2022` (build 20348).
  - **Files:** `installer/check_setup.py`, `installer/README.md`, `.github/workflows/package.yml`.
  - **Tests first:** None. The job is the check. Never run `check_setup.py` on a computer that a person uses.
  - **Done when:** the jobs `windows` and `old-windows` pass, and no line of either log starts with `FAIL`.
  - **Rules:** Constitution T13; ADR 0009 (no debugging port).
  - **Depends on:** S12C-M3-T1

### M4: Contract check and privacy check

**Result:** Page tests of both screens pass on the real engine. **Depends on:** None.

#### Decisions used by milestone 4

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| Build the whole Contract check screen | Owner, 25 Dec 2026 | Part 2 of this plan |
| "Fix it" is one saved fix, `MOVE`, and not a join and a split. A join and a split lose the printed number 12.2, which the links need | Planner, 25 Dec 2026 | S12C-M4-T2 |
| `UNDO` is a saved fix too, and carries the offset of the fix it takes back. Raw records are never deleted (Constitution D1) | Planner, 25 Dec 2026 | S12C-M4-T2 |
| The card "One box looks cut" shows only when the cut is certain. On 180 public contracts it never showed, so it gave no false hint. It will be rare | Planner, 25 Dec 2026 | S12C-M4-T1 |
| A contract split by paragraph, and a review that is no draft, offer no fix: the engine refuses each one | Planner, 25 Dec 2026 | S12C-M4-T4 |
| Before "Replace this", the user says what the words are. The placeholder tells the AI what the words are, so the page never guesses it (AGENTS.md, "Never guess") | Planner, 25 Dec 2026; the words wait for the owner (question 7) | S12C-M4-T5 |
| Thumbnails, zoom, "Find in document" and the card for name variants are not in 12c | Planner, 25 Dec 2026 | This table |

- [x] **S12C-M4-T1: the owner's table of cut boxes**
  - **Build:** the expected answers of the cut-box finder: 12 pairs of clauses, each with the words that belong to the first clause, or none.
  - **Files:** `src/clause_tracer/ingest/tests/tables/cut_boxes.toml`.
  - **Tests first:** None. The table is the test of S12C-M4-T2.
  - **Done when:** the owner has said yes to the table (question 3), and the commit holds only this file.
  - **Rules:** Constitution T11: the table and the code are two commits. Both can be in one pull request: `check_owner_tables.py` looks at each commit.
  - **Depends on:** None

- [x] **S12C-M4-T2: move, undo and the finder**
  - **Build:** `core` gets the fixes `MOVE` and `UNDO`, and `fixes_in_force`. `ingest` applies them, and gets `find_cut_boxes` and `CutBox`. A clause that a split cuts inside its heading has no heading, so the old heading does not go to the AI as its name.
  - **Files:** `core/clause_fix.py`, `core/__init__.py`, `core/README.md`, `ingest/clauses.py`, `ingest/cut_boxes.py`, `ingest/__init__.py`, `ingest/README.md`, and their tests.
  - **Tests first:** `core/tests/test_clause_fix.py`, `ingest/tests/test_cut_boxes.py`, the new tests of `ingest/tests/test_clause_fixes.py`, `ingest/tests/test_architecture.py`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/core src/clause_tracer/ingest/tests/test_cut_boxes.py src/clause_tracer/ingest/tests/test_clause_fixes.py src/clause_tracer/ingest/tests/test_architecture.py -q` shows no failure.
  - **Rules:** Constitution D1, S3, T11.
  - **Depends on:** S12C-M4-T1

- [x] **S12C-M4-T3: what the engine tells the two screens**
  - **Build:** in a draft, `get_review` gives `review.draft` with `cut_boxes`, `last_fix` and `kept_rows`; code works them out from the saved records, and nothing new is stored. `update_draft` takes `move` and `undo`, and an `add` with its `text` (300 characters at most) asks no question. With no `text`, `add` asks as before. `get_review_view` gives `read_first.hidden_count`, and the review shows that count.
  - **Files:** `cli/commands.py`, `cli/serve/handlers_draft.py`, `handlers_read.py`, `handlers_view.py` and their tests; `tests/protocol/fake_engine.py`, `tests/protocol/test_contract_drafts.py`; `shell/pages/js/review.js`; seven files of `shell/page_tests/` that get the new count; `docs/system-design.md`, `docs/ux-copy.md`.
  - **Tests first:** `test_a_cut_box_is_named_fixed_and_taken_back`, `test_a_typed_text_is_added_with_no_question`, `test_a_text_that_does_not_fit_is_32602`, `test_a_kept_row_stays_listed_until_it_is_ticked_again`, `test_a_checked_review_has_no_draft_part`, `test_a_draft_carries_what_the_check_screens_need`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli/serve tests/protocol -q` shows no failure.
  - **Rules:** Constitution S1, D2. A personal text is never in a refusal or the log.
  - **Depends on:** S12C-M4-T2

- [x] **S12C-M4-T4: the Contract check screen**
  - **Build:** split at a word (a click, or the arrow keys, then S), merge (the button, M, or a drag onto the next box), Undo for each change, the card "One box looks cut", "Show me" for hidden text, and the Schedules row. A heading shows once. `CT_LIVE.indexes` turns the engine's offsets into positions in a JavaScript string, because an emoji counts as one in the engine and as two on the page.
  - **Files:** `shell/pages/contract-check.html`, `shell/pages/js/contract-check.js`, `shell/pages/js/live.js`, `shell/page_tests/test_contract_check.py`, `shell/page_tests/test_check_fixes.py`, `docs/ux-copy.md`.
  - **Tests first:** `test_check_fixes.py` (the real engine) and the three new tests of `test_contract_check.py`.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_contract_check.py shell/page_tests/test_check_fixes.py -q` shows no failure, on Chromium and WebKit.
  - **Rules:** AGENTS.md ("Never guess"); Constitution B7. Contract text goes in with `textContent` only.
  - **Depends on:** S12C-M4-T3

- [x] **S12C-M4-T5: the Privacy check screen**
  - **Build:** the texts that will be replaced are marked on the page, in both views. The user types words or drags across them, says what they are, and replaces them. An unticked row stays in the list, also after a reload. After a refusal the list is drawn again, so a tick never lies.
  - **Files:** `shell/pages/privacy-check.html`, `shell/pages/js/privacy-check.js`, `shell/pages/js/words.js`, `shell/page_tests/test_privacy_check.py`, `shell/page_tests/test_check_fixes.py`, `prototype/privacy-check.html`, `docs/ux-copy.md`.
  - **Tests first:** the five privacy tests of `test_check_fixes.py`. In `test_privacy_check.py` two old tests are replaced: `test_tick_again_sends_restore_with_its_place` held the old, wrong model (a list in the page's memory), and `test_add_and_replace_controls_are_hidden` said the controls are hidden.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_privacy_check.py shell/page_tests/test_check_fixes.py -q` shows no failure, on Chromium and WebKit.
  - **Rules:** AGENTS.md ("Never guess", "Words on screen"). The words must have the owner's yes first (question 7).
  - **Depends on:** S12C-M4-T4

### M5: Review, playbooks and suggestions

**Result:** Page tests of each control pass on the real engine. **Depends on:** None.

#### Decisions used by milestone 5

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| Every way to delete a review asks first, also "Delete now". Until now Home deleted a review at one click, against the deck | Planner, from the deck (4.2, "Delete dialog"), 25 Dec 2026 | S12C-M5-T1 |
| A "Read" mark is a raw record, with the kind of the warning and, for a document that is not loaded, its name. It does not move a review to Done | Planner, 25 Dec 2026 | S12C-M5-T2 |
| A rewrite saves nothing until "Use as suggestion". The checked suggestion waits in the session, as the rewritten message does. Before this, Cancel deleted the older suggestion too | Planner, 25 Dec 2026 | S12C-M5-T3 |
| A rewrite no longer re-checks the other suggestions of the review. Nothing about them changed, and each re-check is a paid call. Re-run still re-checks them all (stage 11) | Planner, 25 Dec 2026 | S12C-M5-T3 |
| A confirmed new personal detail goes to the AI as a new placeholder, never as typed. The saved suggestion holds the detail itself, on this computer | Planner, from Spec 4.2 and 4.6, 25 Dec 2026 | S12C-M5-T3; `docs/spec.md` 4.6 |
| "Write it yourself" is built, although the list of 12b did not name it. Edit needs the same field, the deck and Spec 4.6 have it, and it is the only rewrite that works while sending is closed | Planner, 25 Dec 2026 | S12C-M5-T4 |
| When the AI can't be used, or its call fails, a typed wording is kept as "Not re-checked" | Planner, 25 Dec 2026 | S12C-M5-T3 |
| A why note is never in an exported file, and an import that holds one is still refused. A changed note gives no "playbook changed" banner | Planner, from the deck (4.12), 25 Dec 2026 | S12C-M5-T5 |
| The Settings switch "Send why notes to the AI" is saved, but no AI request holds a note. Sending the notes is stage 12d | Planner, 25 Dec 2026; for the owner (question 8) | Part 2 |
| A limit starts empty, not at 0. A 0 that nobody typed would be a real limit | Planner, 25 Dec 2026 | S12C-M5-T6 |
| Drag to reorder positions is not in 12c | Planner, 25 Dec 2026 | This table |

- [x] **S12C-M5-T1: rename and delete on Home**
  - **Build:** `ReviewStore.set_name` (port, fake, encrypted store), which works in any status. The request `rename_review` joins white space, and refuses a blank name and one of more than 200 characters. On Home, each row has the menu Open, Rename and Delete…, and both dialogs of the deck. An open tab of a renamed review gets the new title; a closed one is not opened.
  - **Files:** `core/ports.py`, `core/fakes.py`, `core/README.md`, `adapters/storage/review_store.py`, `cli/serve/handlers_user.py`, `cli/serve/methods.py`, `shell/clause_tracer_shell/allowed.py`, `shell/pages/home.html`, `shell/pages/js/home.js`, `docs/system-design.md`, and their tests.
  - **Tests first:** three `test_set_name_*` tests in `tests/contracts/test_review_store_contract.py`; `test_a_rename_trims_the_name_and_refuses_a_blank_or_long_one`; `test_a_review_gets_a_new_name` (contract); five tests in `shell/page_tests/test_home.py`. Two old tests are replaced: `test_delete_calls_the_engine` held a delete with no question, and `test_delete_running_asks_first` the old dialog. `test_delete_review_drops_the_tab` in `test_tabs.py` now goes through the menu and the question.
  - **Done when:** `.venv/bin/uv run pytest tests/contracts/test_review_store_contract.py src/clause_tracer/core src/clause_tracer/cli/serve/tests/test_handlers_user.py tests/protocol/test_contract_user.py shell/page_tests/test_home.py shell/page_tests/test_tabs.py -q` shows no failure.
  - **Rules:** Constitution S3; AGENTS.md ("Words on screen").
  - **Depends on:** S12C-M4-T5

- [x] **S12C-M5-T2: the Read marks**
  - **Build:** `core/warning_read.py` with `WarningKind` and `WarningRead`, and the raw kind `WARNING_READ`. The request `mark_warning_read` saves a mark once. `get_review_view` lists the marks in `read_first.read`, and the review shows them after a reload.
  - **Files:** `core/warning_read.py`, `core/enums.py`, `core/__init__.py`, `core/README.md`, `cli/serve/handlers_user.py`, `handlers_view.py`, `methods.py`, `shell/clause_tracer_shell/allowed.py`, `shell/pages/js/review.js`, `docs/system-design.md`, and their tests.
  - **Tests first:** `core/tests/test_warning_read.py`; `test_a_read_mark_is_kept_once_and_changes_no_status`; `test_a_warning_that_does_not_fit_is_32602`; `test_a_warning_is_marked_as_read` (contract); `test_a_read_mark_comes_from_the_engine_and_goes_to_it`. The lists in `test_enums.py` and `test_written_by.py` get the new names.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/core src/clause_tracer/cli/serve/tests/test_handlers_user.py tests/protocol/test_contract_user.py shell/page_tests/test_review_column.py -q` shows no failure.
  - **Rules:** Constitution D1, S1.
  - **Depends on:** S12C-M5-T1

- [x] **S12C-M5-T3: suggestions in the engine**
  - **Build:** `check_wording` gates and re-checks one wording, and is the one place that does so, for a rewrite, a typed wording and Re-run. `gate_text` takes the confirmed items and gives each a new placeholder. `rewrite_clause` and the new `edit_suggestion` save nothing; the new `use_suggestion` saves. `new_items` in an answer names each new personal detail. `rewrite_message` takes `confirmed` too. A typed wording gets the number and the ending of its clause back, because the window shows neither, and the contract would split into other clauses without them. The engine of `--saved-replies` fails a request with no saved reply as "no network", so it takes the same path as the real app.
  - **Files:** `cli/rewrite.py`, `cli/rewrite_gate.py`, `cli/message_rewrite.py`, `cli/commands.py`, `cli/serve/handlers_write.py`, `methods.py`, `session.py`, `saved_replies.py`, `cli/serve/README.md`, `privacy/__init__.py`, `privacy/README.md`, `shell/clause_tracer_shell/allowed.py`, `docs/spec.md`, `docs/system-design.md`, and their tests.
  - **Tests first:** the new tests of `cli/serve/tests/test_handlers_write.py`, among them `test_a_rewrite_is_saved_only_once_it_is_used`, `test_a_second_rewrite_leaves_the_saved_suggestion_as_it_was`, `test_a_confirmed_item_goes_out_as_a_placeholder_and_comes_back`, `test_a_failed_call_keeps_the_typed_wording` and `test_a_typed_wording_without_the_ai_is_not_rechecked`; `test_a_request_with_no_saved_reply_fails_as_with_no_network`; `test_a_typed_wording_is_saved_only_once_it_is_used` (contract).
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli tests/protocol -q` shows no failure.
  - **Rules:** Spec 4.2, 4.6, 8.4. No request may hold a name as typed. A log line never holds an item of `new_items`.
  - **Depends on:** S12C-M5-T2

- [x] **S12C-M5-T4: suggestions in the window**
  - **Build:** the Rewrite dialog has "Write it yourself" and "Ask AI", Edit, Copy, Regenerate, and Confirm for new personal details. Cancel changes nothing. The list of suggestions has a working Edit, and says "Unsure" or "Not re-checked". The Output screen has the same Confirm for its message.
  - **Files:** `shell/pages/review.html`, `shell/pages/output.html`, `shell/pages/js/review.js`, `output.js`, `words.js`, `shell/page_tests/test_review_suggestions.py`, `test_output_rewrite.py`, `test_review_real_engine.py`, `prototype/review.html`, `prototype/states.html`, `docs/ux-copy.md`.
  - **Tests first:** `test_review_real_engine.py` (the real engine: a name, a Read mark and a typed suggestion stay after a reload), and the new tests of the two other files. Three old tests are replaced: they held that Cancel deletes the suggestion. `test_journey_output.py` gets the new result word of the engine, `rewritten`.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_review_suggestions.py shell/page_tests/test_output_rewrite.py shell/page_tests/test_review_real_engine.py shell/page_tests/test_journey_output.py -q` shows no failure, on Chromium and WebKit.
  - **Rules:** AGENTS.md ("Words on screen"). The new words must have the owner's yes first (question 8).
  - **Depends on:** S12C-M5-T3

- [x] **S12C-M5-T5: why notes in the engine**
  - **Build:** `save_playbook`, `check_playbook` and `get_playbook` carry the note of a position. `export_playbook` never writes one. An import is compared with the stored playbooks without their notes, so an exported playbook that comes back is found again. `without_why_notes` in `core` is the one rule for that, and for the banner.
  - **Files:** `core/playbook_checks.py`, `core/__init__.py`, `core/README.md`, `cli/playbook_file.py`, `cli/commands.py`, `cli/rerun.py`, `cli/README.md`, `cli/words.py`, `cli/serve/handlers_data.py`, `handlers_view.py`, `shell/pages/js/words.js`, `docs/ux-copy.md`, and their tests.
  - **Tests first:** `test_a_why_note_is_saved_and_never_exported`, `test_an_import_with_a_why_note_is_refused`, `test_a_changed_why_note_gives_no_banner`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/core src/clause_tracer/cli/serve/tests/test_handlers_data.py src/clause_tracer/cli/serve/tests/test_handlers_view.py src/clause_tracer/cli/tests/test_playbook_file.py -q` shows no failure.
  - **Rules:** Constitution T1; Spec 4.1.
  - **Depends on:** S12C-M5-T4

- [x] **S12C-M5-T6: the playbook editor**
  - **Build:** the field "Why this matters to me", the Type of a position, a list for the unit, and "Create blank" on the Playbooks page. Another type keeps the id, the topic and the note, and starts the levels again. The page says in words what is missing, and asks the engine only when every field holds something. The first save makes the playbook, links the customer and puts its id in the address.
  - **Files:** `shell/pages/playbook-editor.html`, `playbooks.html`, `shell/pages/js/playbook-editor.js`, `starter-preview.js`, `live.js`, `words.js`, `shell/page_tests/test_playbook_editor.py`, `test_playbook_real_engine.py`, `docs/ux-copy.md`.
  - **Tests first:** `test_playbook_real_engine.py`, and the new tests of `test_playbook_editor.py`. `test_why_note_field_is_hidden` and `test_create_blank_is_not_offered` are replaced: they said that these parts are not built.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_playbook_editor.py shell/page_tests/test_playbook_real_engine.py shell/page_tests/test_playbooks.py shell/page_tests/test_playbook_import.py -q` shows no failure, on Chromium and WebKit.
  - **Rules:** AGENTS.md ("Never guess", "Words on screen"). The new words must have the owner's yes first (question 8).
  - **Depends on:** S12C-M5-T5

### M6: The practice review and the key guide

**Result:** The practice review opens with no key and no network. **Depends on:** M1.

#### Decisions used by milestone 6

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| The practice review is in 12c: position 10, § 11.1, shown Preferred, must be Walk-away | Owner, 25 Dec 2026 | Part 1; `docs/ux-copy.md` |
| Its results are stored in the package, not replayed. Opening it needs no AI service, no key and no wait | Planner, 25 Dec 2026; for the owner (question 4) | S12C-M6-T1 |
| It is a normal review with a fixed id. Home shows it as "Practice review", auto-delete removes it, and it can be opened again | Planner, 25 Dec 2026; for the owner (question 4) | S12C-M6-T1 |
| The wrong label comes from one wrong AI reply in the data file. No code sets a wrong label, and `scripts/record_practice_review.py` says so | Planner, 25 Dec 2026 | S12C-M6-T1 |
| No AI call is ever made for it, also when sending is open and a key is saved. Output works, without "Rewrite with AI" | Planner, 25 Dec 2026 | S12C-M6-T2 |
| The answer card takes the place of the panel of position 10, also after the fix | Planner, from the deck, 25 Dec 2026 | S12C-M6-T3 |
| A stored practice review from an older version may refuse a typed wording after an update. "Start over" makes a new one | Planner, 25 Dec 2026 | This table |

- [x] **S12C-M6-T1: the practice review and its data**
  - **Build:** `cli/practice.py`: `open_practice` stores the review once, and `refuse_practice` gives `practice_no_ai`. `practice_review/results.json` holds the ready-made records, and `scripts/record_practice_review.py` makes that file again with the real detector and written replies. It costs nothing.
  - **Files:** `cli/practice.py`, `cli/practice_review/contract.txt`, `cli/practice_review/results.json`, `cli/refusals.py`, `cli/words.py`, `cli/README.md`, `scripts/record_practice_review.py`, `scripts/README.md`, `tests/fixtures/practice/bodies/`, `tests/fixtures/README.md`, `docs/ux-copy.md`, and their tests.
  - **Tests first:** `tests/test_practice_review.py`. Two of its tests need the real model: a new run gives the same file, and an honest reply for position 10 gives Walk-away and changes no other label.
  - **Done when:** `.venv/bin/uv run pytest tests/test_practice_review.py src/clause_tracer/cli/tests/test_refusals.py -q` shows no failure.
  - **Rules:** Constitution D1, T1; Spec 6 (code writes no judged label). The contract text is adapted from Dominic Fallows, CC BY-SA 4.0.
  - **Depends on:** S12C-M5-T6

- [x] **S12C-M6-T2: the practice review in the engine**
  - **Build:** the request `open_practice_review` gives its `review_id`. `get_review_view` has the field `practice` (`position_id`, `should_be`, or null) and the banner `practice`. Every path to the AI asks `refuse_practice` first: the step caller, Re-run, both rewrites and the gate of a wording. A typed wording is kept as "Not re-checked". The self-test of the installed app opens the practice review, so the check proves that the data file is in the package.
  - **Files:** `cli/runner.py`, `cli/rerun.py`, `cli/serve/handlers_user.py`, `handlers_view.py`, `handlers_run.py`, `handlers_write.py`, `handlers_draft.py`, `methods.py`, `cli/serve/README.md`, `shell/clause_tracer_shell/allowed.py`, `selftest.py`, `tests/protocol/fake_engine.py`, `docs/system-design.md`, and their tests.
  - **Tests first:** `cli/serve/tests/test_practice_review.py`, whose AI client fails the test when it is called; the contract test in `tests/protocol/test_contract_user.py`; the new test of `test_selftest.py`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli tests/protocol shell/clause_tracer_shell -q` shows no failure.
  - **Rules:** Constitution S3, S8; Spec 8.4.
  - **Depends on:** S12C-M6-T1

- [x] **S12C-M6-T3: the practice review in the window**
  - **Build:** `review.html?sample` opens it and puts its id in the address. The banner of the deck, the answer card of position 10, and its button "Change it to Walk-away". There is no Re-run and no "Ask AI".
  - **Files:** `shell/pages/review.html`, `shell/pages/js/review.js`, `output.js`, `words.js`, `shell/page_tests/test_practice_review.py`.
  - **Tests first:** `shell/page_tests/test_practice_review.py`, on the real engine.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_practice_review.py shell/page_tests/test_review_panel.py shell/page_tests/test_output_rewrite.py -q` shows no failure, on Chromium and WebKit.
  - **Rules:** AGENTS.md ("Words on screen", "Red means walk-away").
  - **Depends on:** S12C-M6-T2

- [x] **S12C-M6-T4: the key guide and the sample from Help and Settings**
  - **Build:** "Try a sample contract" and "Open the key guide" in Help, "Open the key guide" in Settings. `index.html?state=key#guide` opens the guide.
  - **Files:** `shell/pages/help.html`, `settings.html`, `shell/pages/js/index.js`, `shell/page_tests/test_help.py`.
  - **Tests first:** the tests of `test_help.py`. The old test that said the buttons are not offered is replaced.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_help.py shell/page_tests/test_first_launch.py -q` shows no failure, on Chromium and WebKit.
  - **Rules:** AGENTS.md ("Words on screen").
  - **Depends on:** S12C-M6-T3

### M7: Remove key, delete everything, uninstall

**Result:** The uninstall tests pass on both systems. **Depends on:** M3.

#### Decisions used by milestone 7

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| "Delete everything" is in Settings on both systems. The Windows uninstaller asks, "keep" is the default, and a silent uninstall keeps the data. The Linux packages keep the data. The reviews go before their key | Owner, 25 Dec 2026 | Part 1; `docs/spec.md` 8.3 |
| No test may change the real password store. The adapter refuses it while pytest runs, and a window with `--data-dir` has keys of its own (`serve --separate-keys`) | Planner, 25 Dec 2026 | S12C-M7-T1 |
| A folder that was made with `--data-dir` before this change does not open again: its key had the shared name. Only test folders are of that kind | Planner, 25 Dec 2026 | This table |
| "Remove key" does not stop a review that runs. Its next call fails as "no key", and it can be resumed | Planner, 25 Dec 2026 | S12C-M7-T2 |
| The foot of the sidebar shows the real state of the key and of private mode. Until now it always said "OpenRouter key saved" and "Private mode: On" | Planner, 25 Dec 2026 | S12C-M7-T2 |
| Deleting needs no passphrase and opens no review, so it also works on a damaged store. Only files with the app's own names go, never a whole folder, because the user can pick the folder | Planner, 25 Dec 2026 | S12C-M7-T3 |
| The default folder is cleaned too, when the settings name another one. An older folder that nothing names can't be found. Its reviews can't be read any more, because the key is gone | Planner, 25 Dec 2026 | S12C-M7-T3 |
| After "Delete everything" the engine ends and the page asks the user to close the window. A new engine would at once make a new store and a new key. The deck had a toast there | Planner, 25 Dec 2026; the words are for the owner (question 5) | S12C-M7-T3; `docs/ux-copy.md` 4.14 |
| The uninstaller starts the app with `delete-everything --yes`, because only the app knows every place of its data. The word works only in the installed app. When it fails, the uninstall stops, so the user keeps the tool that can delete | Planner, 25 Dec 2026 | S12C-M7-T4 |

> **WARNING.** "Delete everything" and "Remove key" delete real data. Run the tests of this milestone only with pytest. Never start the installed app, `erase_command.py` or `installer/check_setup.py` on a computer that holds real reviews: those reviews can't be read again without their key.

- [x] **S12C-M7-T1: keep tests and separate folders away from the real keys**
  - **Build:** `KeyringSecretStore` refuses `put_secret` and `delete_secret` on the real entries while `PYTEST_CURRENT_TEST` is set; a child process inherits it. `SEPARATE_SERVICE_PREFIX` names the entries of a separate folder. `serve --separate-keys` uses it, and the window passes it with `--data-dir`. `CliEnv` gets `password_prefix` and `default_data_dir`; only the real start of the program fills the second one.
  - **Files:** `adapters/keyring/store.py`, `adapters/keyring/__init__.py`, `cli/env.py`, `cli/engine.py`, `cli/_wiring.py`, `cli/__main__.py`, `cli/serve/command.py`, `cli/serve/threads.py`, `shell/clause_tracer_shell/lifecycle.py`, and their tests.
  - **Tests first:** `test_a_test_can_never_change_the_real_entries` and `test_a_separate_store_has_its_own_entries`, both on a stand-in store.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/adapters/tests/test_keyring_store.py shell/clause_tracer_shell/tests/test_lifecycle.py tests/protocol/test_stdout_clean.py -q` shows no failure. Do not start T2 before this.
  - **Rules:** Constitution S8; ADR 0006.
  - **Depends on:** S12C-M6-T4

- [x] **S12C-M7-T2: remove the key**
  - **Build:** the request `remove_key`. `get_settings` also gives `has_key`. Settings shows Remove only when a key is saved, and asks first. `bridge.js` writes the two lines at the foot of the sidebar on every page.
  - **Files:** `cli/serve/handlers_data.py`, `methods.py`, `shell/clause_tracer_shell/allowed.py`, `shell/pages/settings.html`, `shell/pages/js/bridge.js`, `settings.js`, `words.js`, `tests/protocol/fake_engine.py`, `docs/system-design.md`, `docs/ux-copy.md`, and their tests.
  - **Tests first:** `test_a_removed_key_is_gone_and_a_second_remove_does_nothing`; `test_a_key_is_saved_then_removed` (contract); two tests in `shell/page_tests/test_settings.py`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli/serve/tests/test_handlers_data.py tests/protocol/test_contract_data.py shell/page_tests/test_settings.py shell/page_tests/test_bridge.py -q` shows no failure, on Chromium and WebKit.
  - **Rules:** AGENTS.md ("Words on screen").
  - **Depends on:** S12C-M7-T1

- [x] **S12C-M7-T3: delete everything**
  - **Build:** `cli/erase.py`: `erase_everything` takes every engine lock and asks the password store for its state, and only then deletes: the reviews, the logs, both keys, the settings. It reads each key back. `EraseFailed` names what is left. The request `delete_everything` answers, then the engine ends. Settings asks first, and its last words stay on the page.
  - **Files:** `cli/erase.py`, `cli/erase_command.py`, `cli/engine_lock.py`, `cli/serve/handlers_data.py`, `methods.py`, `session.py`, `shell/clause_tracer_shell/allowed.py`, `shell/pages/settings.html`, `shell/pages/js/settings.js`, `words.js`, `prototype/settings.html`, `prototype/states.html`, `tests/protocol/fake_engine.py`, `docs/system-design.md`, `docs/ux-copy.md`, and their tests.
  - **Tests first:** `cli/tests/test_erase.py`, in temporary folders and with a password store in memory; two tests in `test_handlers_data.py`; `test_delete_everything_answers_then_the_engine_ends` (contract); three tests in `shell/page_tests/test_settings.py`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli/tests/test_erase.py src/clause_tracer/cli/serve/tests tests/protocol/test_contract_data.py shell/clause_tracer_shell shell/page_tests/test_settings.py -q` shows no failure, on Chromium and WebKit.
  - **Rules:** Spec 8.3; the warning above.
  - **Depends on:** S12C-M7-T2

- [x] **S12C-M7-T4: the uninstaller's question**
  - **Build:** `entry.py` runs `delete-everything --yes`. `CurUninstallStepChanged` in `clause-tracer.iss` asks after the check for an open app and before the first file goes. `check_setup.py` uses the app, uninstalls it silently and expects the data to stay; then it installs again, answers the question with "Delete everything" and expects no folder, no data and no key. `check_in_container.sh` runs the deletion on Linux. Help says what an uninstall keeps.
  - **Files:** `installer/entry.py`, `clause-tracer.iss`, `check_setup.py`, `check_in_container.sh`, `README.md`, `installer/tests/`, `shell/pages/help.html`, `prototype/help.html`, `docs/spec.md`, `docs/ux-copy.md`.
  - **Tests first:** the new row of `test_the_first_word_picks_the_part`; `test_a_silent_uninstall_asks_nothing_and_keeping_is_the_default`; `test_the_words_are_those_of_the_deck` counts nine texts.
  - **Done when:** `.venv/bin/uv run pytest installer -q` shows no failure, and the workflow `package` passes on the pull request: "a silent uninstall keeps the data" and "the uninstaller deletes when asked" say PASS.
  - **Rules:** ADR 0009. The words must have the owner's yes first (question 5).
  - **Depends on:** S12C-M7-T3

### M8: Licences and the draft release

**Result:** The draft release `0.9.0` is on GitHub, signed by the owner, and the final test passed on that exact build. **Depends on:** M1 to M7.

#### Decisions used by milestone 8

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| The build makes the licences page from the files that are really in the app. A file that belongs to nobody, a package with no licence text, or a licence that isn't allowed stops the build | Planner, 25 Dec 2026 | S12C-M8-T1; `docs/spec.md` 14.1 row 21 |
| The parts list (SBOM) comes from the same source, one for each system, because the two apps hold different parts | Planner, 25 Dec 2026 | S12C-M8-T1; [ADR 0014](../adr/0014-protection-and-release-integrity.md) |
| On Windows, PyInstaller may take Microsoft's files only from Windows itself. In the trial it took 45 of them from the Java folder of GitHub's computer. The files that Windows 11 has itself stay out | Planner, 25 Dec 2026 | S12C-M8-T1 |
| The list of domain endings inside `tldextract` is under the MPL-2.0, so it has its own entry with its text and its source | Planner, 25 Dec 2026 | S12C-M8-T1 |
| ReportLab's own fonts stay out of the app. One of them is under the GPL, and the reports use the fonts of `outputs` | Planner, 25 Dec 2026 | S12C-M8-T1 |
| `pycairo` (LGPL-2.1 or MPL-1.1) comes with PyGObject, and PyInstaller's start program is under the GPL with an exception for built apps. Both are allowed by name | Planner, 25 Dec 2026; the rule is the owner's, and the owner confirmed it (question 9, 25 Dec 2026) | `docs/testing-strategy.md` section 8 |
| No extra tool looks for secrets. GitHub's own scan knows OpenRouter keys, covers the history and stops a push that holds one | Planner, 25 Dec 2026 | `docs/testing-strategy.md` section 8 |
| `GHSA-rr9w-vmjp-9cg9` (Pillow) is left out of the vulnerability check until Pillow has a fix. It is a crash in `ImageMath`, which the app never calls | Planner, 25 Dec 2026 | S12C-M8-T2 |
| Each download is built once. The checks and the draft release use those same files, kept on GitHub for one day | Planner, 25 Dec 2026 | S12C-M8-T4; [ADR 0014](../adr/0014-protection-and-release-integrity.md) |
| The workflow makes only a draft. The owner signs `SHA256SUMS` on their own computer, so no signing key is on GitHub | Planner, 25 Dec 2026 | S12C-M8-T4, T7 |
| The compact navigation for big text stays open. This stage only proves that no page is too wide | Owner, 14 Nov 2026 (the rule); planner (the limit of the task) | `docs/spec.md` 13 |

- [x] **S12C-M8-T1: the licences**
  - **Build:** `installer/licences.py` finds the package of every file in the app, checks its licence, and writes the list into `licences.html` and each text into the folder `licences/` of the app. The page is reached from Help; a link to a source opens after the usual warning. It also writes the SBOM of the system into `dist/`. `clause-tracer.spec` calls it, drops ReportLab's fonts, and looks for Microsoft's files only in Windows. `check_app.py` checks the result in the built app.
  - **Files:** `installer/licences.py`, `installer/licences/`, `clause-tracer.spec`, `check_app.py`, `scripts/check_licences.py`, `scripts/copy_lint_allow.txt`, `shell/pages/licences.html`, `shell/pages/js/licences.js`, `help.html`, the same two pages and `states.html` of `prototype/`, `docs/spec.md`, `docs/ux-copy.md` 4.18, and their tests.
  - **Tests first:** `installer/tests/test_licences.py`; `shell/page_tests/test_licences_page.py`; two rows in `tests/test_check_licences.py`; `licences.html` in `test_inert.py`.
  - **Done when:** `.venv/bin/uv run pytest installer tests/test_check_licences.py tests/test_shell_pages.py shell/page_tests/test_licences_page.py shell/page_tests/test_help.py -q` shows no failure, and in the workflow `package` the line "every licence is on the page" says PASS on both systems.
  - **Rules:** [ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md); [ADR 0007](../adr/0007-document-reading-stack.md). The owner must have said yes to the words (question 6) and to the two licences (question 9).
  - **Depends on:** S12C-M7-T4

- [x] **S12C-M8-T2: the vulnerability check**
  - **Build:** `.github/workflows/vulnerabilities.yml` runs `pip-audit` on the exported lock file, on Linux and Windows, on every change and each Monday.
  - **Files:** `.github/workflows/vulnerabilities.yml`.
  - **Tests first:** none. The workflow is the check, and `tests/test_workflow_pins.py` covers its pins.
  - **Done when:** both jobs pass on the pull request. If a job names another vulnerability than the one above, stop and tell the owner. Do not add it to the command.
  - **Rules:** `docs/testing-strategy.md` sections 8 and 12.
  - **Depends on:** S12C-M8-T1

- [x] **S12C-M8-T3: text at 200%**
  - **Build:** a test that opens every page on the real engine at 200% in a window of 1366 px. The two check pages and the running page get a draft, the others the practice review. The test fails when a page moves to another one, so it always measures the page that it names.
  - **Files:** `shell/page_tests/test_big_text.py`.
  - **Tests first:** this task is the test. It passes at once, because the pages already fit.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_big_text.py -q` shows 1 passed and 1 skipped. WebKit is skipped because it can't change the size of its window.
  - **Rules:** Spec 14.4.
  - **Depends on:** S12C-M8-T2

- [x] **S12C-M8-T4: the draft release**
  - **Build:** `package.yml` builds each download once and hands it to the jobs that check it. `release.yml` starts on a version tag: it compares the tag with the version of the app, runs `package.yml`, and `release_files.py` gathers the three downloads, the two SBOMs, the source archive of `pikepdf` and `SHA256SUMS`. The last job alone may write: it attests the files and makes the draft.
  - **Files:** `.github/workflows/package.yml`, `.github/workflows/release.yml`, `installer/release_files.py`, `installer/release-notes.md`, `tests/test_workflow_pins.py`, `installer/tests/test_release_files.py`.
  - **Tests first:** `installer/tests/test_release_files.py`.
  - **Done when:** `.venv/bin/uv run pytest installer tests/test_workflow_pins.py -q` shows no failure, and every job of `package` passes on the pull request. Do not push a tag.
  - **Rules:** ADR 0014; ADR 0016. The words of `release-notes.md` must have the owner's yes first (question 6).
  - **Depends on:** S12C-M8-T3

- [x] **S12C-M8-T5: the mutation report**
  - **Build:** the settings of `mutmut` in `pyproject.toml`, and `.github/workflows/mutation.yml`, which somebody starts by hand. It changes `core` and the pure rules of `checking`, and keeps the list of the changes that no test noticed. In the trial it took 7 minutes and listed 264. The job fails when it tested nothing.
  - **Files:** `pyproject.toml`, `.gitignore`, `.github/workflows/mutation.yml`.
  - **Tests first:** none. It is a report, not a gate.
  - **Done when:** `.venv/bin/uv run pytest tests/test_workflow_pins.py -q` shows no failure. The report itself runs in S12C-M8-T7, because GitHub starts a workflow by hand only when it is on `main`.
  - **Rules:** `docs/testing-strategy.md` section 8. Do not install `mutmut` in the project.
  - **Depends on:** S12C-M8-T4

- [x] **S12C-M8-T6: the documents of the release**
  - **Build:** ADR 0009 and ADR 0014 say what is built; the Spec, the system design and the testing strategy close their open points; `installer/README.md` says how to make a release.
  - **Files:** `docs/`, `installer/README.md`, `scripts/README.md`.
  - **Tests first:** none.
  - **Done when:** `.venv/bin/uv run python scripts/copy_lint.py` shows `0 FAIL`.
  - **Rules:** `WRITING_DOCS.md` section 9.
  - **Depends on:** S12C-M8-T5

- [x] **S12C-M8-T7: version 0.9.0, the draft and the final test** (gated: the owner takes part)

  > **WARNING.** A tag, a draft release and an attestation leave the computer, and an attestation can't be taken back. Do each numbered step only after the owner said yes to that step.

  1. Set `0.9.0` in `pyproject.toml`, `src/clause_tracer/__init__.py` and `shell/clause_tracer_shell/lifecycle.py`, and run `.venv/bin/uv lock`. Merge it as its own pull request.
  2. Start the workflow `mutation` on `main`. Write the number of survivors in part 10, and list each survivor in `labels.py` and `quote_check.py`. Do not change code for them. Give the list to the planner, who tells the owner in plain words what it means.
  3. The owner makes a GPG key with a passphrase on their own computer, and keeps an offline copy. Its address must be the noreply address of GitHub, never a private one. The owner adds the public key to their GitHub account.
  4. Put the tag `v0.9.0` on the merge commit and push it. Wait until every job of `release` passed. If one job fails, stop and tell the planner. Do not move the tag, delete it or use it again: the next try gets a new version number.
  5. Download the draft into an empty folder. Run `sha256sum --check SHA256SUMS`, and `gh attestation verify FILE --repo mohamed-benoughidene/clause-tracer` on each of the three downloads. Stop when one of them reports a problem.
  6. The owner signs that `SHA256SUMS` (`gpg --armor --detach-sign SHA256SUMS`) and adds `SHA256SUMS.asc` to the draft. Then run `gpg --verify SHA256SUMS.asc SHA256SUMS`.

  - **Done when:** all jobs of `release` passed on the tag, which is the final test on that exact build, and the three commands of steps 5 and 6 report no problem. The draft stays a draft: the public release is stage 12d.
  - **Rules:** ADR 0014. Leave the old drafts `v0.1.1`, `v0.1.2` and `v0.2.0` alone.
  - **Depends on:** S12C-M8-T6

- [x] **S12C-M8-T8: close the stage**
  - **Build:** follow "When the stage is done" in [the README](README.md). Write the measured size, start time and memory into the action items that ask for them ([ADR 0008](../adr/0008-personal-data-detection-bundle.md) item 4, [ADR 0009](../adr/0009-desktop-shell-protocol-and-packaging.md) item 4, [ADR 0017](../adr/0017-language-detection-with-lingua.md)); the numbers are in [the research report](../../reports/Stage%2012c%20packaging%20and%20release%20research.md). Leave these points on the README's list, because this stage does not close them: a real Ubuntu or Mint desktop session, list levels and tables of Word files, the compact navigation for big text, and the reply of the AI Act Service Desk.
  - **Files:** this plan, `AGENTS.md`, `README.md`, `docs/plans/README.md`, `docs/testing-strategy.md` section 13.
  - **Tests first:** none.
  - **Done when:** every box of part 7 is ticked, and the owner was told.
  - **Rules:** `WRITING_DOCS.md`.
  - **Depends on:** S12C-M8-T7

## 6. Open questions

| # | Question | Needed by task | Recommendation (if any) | Answer | Decided by |
| --- | --- | --- | --- | --- | --- |
| 1 | The words of a start that fails or waits | M1 | Yes: [UX copy 4.20](../ux-copy.md), written in S12C-M1-T5 | Yes: the words as drafted (25 Dec 2026) | Owner |
| 2 | The words of the installer's two refusals | M3 | Yes: UX copy 4.21, written in S12C-M3-T1 | Yes: the words as drafted (25 Dec 2026) | Owner |
| 3 | The expected answers for a box that looks cut | M4 | Yes: the table of S12C-M4-T1, 12 pairs. On 180 public contracts the finder gave no false hint | Yes: the table as drafted (25 Dec 2026) | Owner (Constitution T11) |
| 4 | Are the results of the practice review stored or replayed, and does it show in Home, auto-delete and Output? | M6 | Stored in the package. It shows on Home as "Practice review", auto-delete removes it like any review, and Output works without the AI. | Yes, as recommended | Planner and advisor, 25 Dec 2026 |
| 5 | The words of the uninstaller's question | M7 | Yes: UX copy 4.21, written in S12C-M7-T4 | Yes: the words as drafted (25 Dec 2026) | Owner |
| 6 | The words of the licences page and the download page | M8 | Yes: UX copy 4.18 (S12C-M8-T1) and `installer/release-notes.md` (S12C-M8-T4) | Yes: the words as drafted (25 Dec 2026) | Owner |
| 7 | The new words of the Contract check and Privacy check screens | M4 | Yes: UX copy 4.4 and 4.5, written in S12C-M4-T4 and T5 | Yes: the words as drafted (25 Dec 2026) | Owner |
| 8 | The new words of the Rewrite dialog and the playbook editor; and is it right that the switch "Send why notes to the AI" stays without effect until 12d? | M5 | Yes to both: UX copy, written in S12C-M5-T3 to T6. No real request leaves the app before 12d | Yes to both (25 Dec 2026) | Owner |
| 9 | May the Linux app carry `pycairo` (LGPL-2.1 or MPL-1.1), and both apps the start program of PyInstaller (GPL with an exception for built apps)? The licence rule names only `pikepdf` and PyGObject | M8 | Yes. PyGObject does not work without `pycairo`, and the exception of PyInstaller allows an app under any licence | Yes to both licences (25 Dec 2026) | Owner |

## 7. Done when

- [x] Every task above is ticked.
- [x] `scripts/check.sh` passes with no errors.
- [x] Each touched module's README records its shapes (Constitution S3).
- [x] Every promise the stage touches has its test (Constitution T13).
- [x] The lines that state the project's status are updated (see the README, "When the stage is done").
- [x] The owner has been told what was built, and what the next stage should know.
- [x] Every deviation is recorded in section 10, and "Notes for the next stage" sums them up.
- [x] An automatic test runs a whole review on saved replies in the installed app's real window, on both systems.
- [x] The release checks of the system design, section 15.12, pass on the exact build of the draft release.

## 8. Change log

| Date | Change | Why |
| --- | --- | --- |
| 25 Dec 2026 | The code of this plan is not written a second time: the tested code of the planner becomes the build | Owner: no double work ([README](README.md#how-we-stay-fast)) |

## 9. Notes for the next stage

**What was built.** Clause Tracer installs on Windows 11, on Ubuntu and on Fedora, and a full review on saved replies runs in the installed app. The private draft release `0.9.0` is on GitHub, built from the tag `v0.9.0` (`27caccb`), attested by GitHub and signed by the owner on 26 Dec 2026. The 14 window items are in the app. Sending is still closed. The public key is the one on the owner's GitHub page, with the fingerprint `87B48D59205AFD40A1E26570A99E33FE541D19E0`; it is valid until 25 Dec 2029.

**The final test, on the exact files of the draft** (run 51954556366): a full review in the window on Ubuntu 24.04 and on Windows Server 2025; on the newest Ubuntu and on Fedora three times each, under X11 with and without a session bus and under Wayland, with no network. The installer, the uninstaller and the refusals passed on Windows, and two Linux builds were equal. It did not run on a home computer with Windows 11.

**Measured**

| Measure | Linux | Windows |
| --- | --- | --- |
| Download of `0.9.0` | 278 MB (`.deb`), 354 MB (`tar.gz`) | 235 MB |
| Installed (trial build) | 796 MB | 669 MB |
| Of that, the language detector | 306 MB | 305 MB |
| First page visible (trial build) | 0.7 to 1.2 s | 1.5 to 1.6 s |
| Engine ready (trial build) | 1.3 to 1.8 s | 2.2 to 2.3 s |
| Highest memory, window and engine (trial build) | about 1,050 MB | about 830 MB |

The trial numbers are from GitHub's machines, after a first start ([the research](../../reports/Stage%2012c%20packaging%20and%20release%20research.md)). They were not measured again on `0.9.0`.

**Deviations, in short.** Part 10 lists eight. Seven came from code reviews, before the merge: five of these changed what the user sees. The eighth is the job of the mutation report, which lost its list.

**Where the time went** (Algeria time; one night is left out)

| Part | When | Time |
| --- | --- | --- |
| Planning, with trial builds and the first writing of the code | 25 Dec, 16:36 to 22:33 | About 6 hours |
| Eight milestones: review, fixes, checks and merge | 25 Dec, 22:33 to 23:53; 26 Dec, 10:31 to 11:33 | About 2 hours 20 minutes |
| Version, two failures on `main`, mutation report, new tests, key, tag, checks and signature | 26 Dec, 11:33 to 15:40 | About 4 hours |

Up to the signature, the strong model wrote about 940,000 tokens and the cheaper model about 200,000. No real AI call of the app was made, so nothing was spent from the budget for paid runs.

**The largest waste, and one proposed rule.** Most of the planning time went into code that was written during planning. [How we stay fast](README.md#how-we-stay-fast) already forbids that since 25 Dec 2026. The next waste was on `main`: `windows-tests (cli)` failed after milestone 8, and the version change was merged before anybody looked. A pull request runs the Windows tests without coverage, so it can pass where `main` fails. **Proposed, for the owner:** before the next merge, look at the result of the last run on `main`.

**What the next stage should know**

- Both failures on `main` were time limits of 5 seconds on a slow Windows computer. Two are now 30 seconds (pull requests 361 and 362). Other tests in `cli/serve/tests/` still wait 2 or 5 seconds for a thread. They start no program, so the risk is lower.
- A step that runs only on a tag, or only by hand, is not tested by a pull request. Two such steps held an error in this stage: the parts list with no serial number, and the mutation report. Run such a workflow by hand once before you need it.
- On Linux the log of the packaged app can show a `JavascriptException` about `next_events`. It came up in two of the seven Linux runs of the release build, and each review still passed. The likely cause is an answer that arrives after the window changed to another page. Nobody has proved this. Look at it before the public release.
- 199 unnoticed changes of the mutation report, outside the label picker and the quote check, were not read one by one.
- The words of the first page after the user cancels the passphrase wait for the owner.
- `v0.9.0` is used. The next build needs a new version number.
- These points stay open on [the list of the README](README.md#open-questions-gaps-and-known-limits): a real Ubuntu or Mint desktop session, list levels and tables of Word files, the compact navigation for big text, and the reply of the AI Act Service Desk.
- `test_late_response_is_dropped` waits with `timeout=0`, which is a race. It failed once on a computer under load. If it fails in CI, run it again before you look for a fault in the task.

## 10. Deviations from the plan

| Date | Task | What the build does differently | Why | Behaviour changed |
| --- | --- | --- | --- | --- |
| 25 Dec 2026 | S12C-M1-T5 | The passphrase dialog also warns about a forgotten passphrase, says why Continue can't go on, and takes Enter as Continue. The first page shows a failure after the start. `check_key` gives `accepted` null when OpenRouter can't be reached | The code review of the milestone found that the app could not start offline with a saved key, and that Enter cancelled the passphrase. The words are those of the command line | Yes |
| 25 Dec 2026 | S12C-M2-T1 | The builder also sets the permissions of the top folder of the package | The code review found that the SHA-256 of the `.deb` followed the umask of the computer, so a user could not check a download | No |
| 25 Dec 2026 | S12C-M4-T2 | Merge and Split also work on the text before clause 1 | The code review found that the page shows that text as a box, but the fixes refused it and the error page came | Yes |
| 25 Dec 2026 | S12C-M4-T5 | The Privacy check saves one change at a time and ignores a click while it saves | The code review found that two quick clicks could show the wrong personal text to the AI, because the rows moved between them | Yes |
| 25 Dec 2026 | S12C-M5-T3, T4 | A cancelled rewrite never saves and never opens the error page. Confirm after Regenerate asks the AI again. The message rewrite remembers every confirmed detail. A typed text that starts with other digits, such as "14 days", keeps the number of its clause | The code review found that Cancel during the check still saved, that Confirm dropped the new instruction, that the app asked for the same details without end, and that clause 1 lost its number | Yes |
| 26 Dec 2026 | S12C-M7-T3 | The question of "Delete everything" stays open, with Cancel off, until the deletion ends or is refused | The code review found that Cancel closed the question while the engine still deleted everything | Yes |
| 26 Dec 2026 | S12C-M8-T1 | The parts list has a serial number, made from its content | The code review found that GitHub's attestation refuses a list without one, so the release would have stopped after the first attestation | No |
| 26 Dec 2026 | S12C-M8-T5 | The job checks that every change was tested by comparing the total, prints the unnoticed changes of the label picker and the quote check, and keeps the list also when it fails | The step read a number that `mutmut` does not write, so the first run on `main` lost its list | No |

### The mutation report of 0.9.0 (S12C-M8-T7, step 2)

Run on 26 Dec 2026, on the app code of `317d148`: 2,558 changes. The tests noticed 2,294, no test noticed 237, no test runs the code of 11, and 16 ran out of time. In `labels.py` 32 were unnoticed and in `quote_check.py` 6. The numbers below are the ones `mutmut` gives to the changes of a function.

| Group | Changes | What it means |
| --- | --- | --- |
| Same result | `_half_up_to_whole` 2; `words_verdict` 10; `combine_rule_4` 14; `_deciding_first` 22, 25, 26, 30, 33, 34; `_percent_amount_numbers` 37; `check_quote` 12, 24, 25 | The changed code gives the same labels and quotes, so no test can notice it (13) |
| Text of an internal error | `combine_rule_4` 3; `_check_references` 7, 9, 12, 15; `label_position` 6, 9, 12; `label_all` 6; `check_quote` 9 | Only the words of a programming error change. The user never sees them (10) |
| Noticed by another test | `words_verdict` 20 (tried together with 11); `label_position` 43 | `mutmut` did not count the test that fails: `test_stage8_end_to_end.py` for the first, `test_contract_view.py` for the second (3) |
| Missing test: a range in another unit | `_plain_numbers` 15 | The last number of "1 to 6 months" against a limit in days. With the change, 6 months counts as 6 days, and a walk-away is lost. Tried by hand: no label, quote, output or end-to-end test failed (1) |
| Missing test: an amount with a percentage | `_percent_amount_numbers` 4, 16, 19, 24, 25, 26 | A total of 1, a range with no first number, and a percentage whose unit can't be converted (6) |
| Missing test: small cases | `label_position` 10, 18; `judged_deciding_first` 1; `check_quote` 6, 14 | A yes/no position whose missing level differs from its no level, which the playbook check reports; the order of judged clauses with no confirmed match; an empty region; a quote with an X at its edge (5) |

The code was correct in all of these places. The owner agreed on 26 Dec 2026 to add the missing tests before the tag. Nine new tests in `test_labels.py` and `test_quote_check.py` notice the 12 changes; each test was seen to fail on the changed code. The other 199 changes, in the other files, were not read one by one.
