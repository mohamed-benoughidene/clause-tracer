# Stage 12c plan: packaging, release and the last window items

| | |
| --- | --- |
| Stage | 12c, packaging and release, with 14 window items that 12b left out |
| Status | Draft (see [the README](README.md)). Only the owner accepts a plan. The tasks are being written, one milestone at a time |
| Branch | One branch for each milestone: `feat/package-mN-short-name` |
| Accepted on | Not yet. The owner accepted the eight milestones and their order on 25 Dec 2026 |
| Stage outline | [System design section 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging) |

## 1. Goal

Clause Tracer installs on Linux and Windows 11, and a full review runs in the installed app. A signed draft release, `0.9.0`, is on GitHub, with sending still closed.

## 2. Scope

### Builds

- **M1.** One entry point for the file reader, the engine and the window; the build recipe for both systems; PyGObject in `uv.lock`; `pikepdf`, PyGObject and the report fonts shipped whole, with a test that fails on an absent file; missing standard streams on Windows; the GTK environment reset; the `WEBVIEW2_` variables removed; the first page says why a start fails or waits; one source for the version number; Pillow updated; saved replies made with the real detector, kept apart from the stage 8 ones; the self test runs a whole review.
- **M2.** The `.deb` and the `tar.gz`; the `Depends:` line, menu entry and icon; Python's `readline` module left out and `libbz2` shipped; two equal builds of the files that get signed; checks on Ubuntu 24.04, the newest Ubuntu and Fedora, under Wayland and X11, with and without a session bus; the network check.
- **M3.** The Inno Setup installer, with no admin rights; the Windows 11 check and the WebView2 check; the mutex; the job object that ends the engine; tests that no debugging port opens; the slow close; shortcut and icon; the network check.
- **M4.** The hidden-text count; split, merge, the keys, dragging, Undo and the "One box looks cut" card, after the owner's table of cut boxes; adding or replacing a private text; ticking a kept row again after a reload; the Schedules row.
- **M5.** Rename a review; keep the Read marks; keep the earlier suggestion; confirm a new personal item; edit a suggestion; "Why this matters" notes in the user's own playbooks; a blank playbook.
- **M6.** The ready-made results of the sample contract; the one label wrong on purpose; the banner and the answer card; the first-launch and Help buttons; the key guide; proof that a real review never gets the wrong label.
- **M7.** The two buttons in Settings; one engine action that deletes the reviews before the key; the question of the Windows uninstaller; the Help text for Linux. No test may touch the real password store or data folder of a developer's computer.
- **M8.** The licences page and its test; the SBOM; the `pikepdf` source archive; the release workflow with attestations; the owner's signing key; the weekly vulnerability check; the secret scan; the mutation report; text at 200% in a 1366 px window; the words of the download page; the docs.

### Leaves to later stages

- **To 12d:** "Add a clause from a Missing list item"; the "Turn private mode off…" button of a stopped review and the "Mixed" banner; `cost_usd` on standard error; real sending; the paid test; the blind self-test; the legal checks and the AI Act Service Desk reply; the click-through by a person; the public release `1.0.0`.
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

Written with the tasks of each milestone.

## 5. Milestones and tasks

Eight milestones, not the two to six that the README asks for: the window items need the room (owner, 25 Dec 2026).

### M1: One program that starts itself

**Result:** The packaged folder opens its window and runs a full review on saved replies, on Linux and Windows, in CI. **Depends on:** None.

Tasks not written yet.

### M2: The Linux package

**Result:** A full review runs in the installed app on Linux. **Depends on:** M1.

Tasks not written yet.

### M3: The Windows installer

**Result:** A full review runs in the installed app on Windows. **Depends on:** M1.

Tasks not written yet.

### M4: Contract check and privacy check

**Result:** Page tests of both screens pass on the real engine. **Depends on:** None.

Tasks not written yet.

### M5: Review, playbooks and suggestions

**Result:** Page tests of each control pass on the real engine. **Depends on:** None.

Tasks not written yet.

### M6: The practice review and the key guide

**Result:** The practice review opens with no key and no network. **Depends on:** M1.

Tasks not written yet.

### M7: Remove key, delete everything, uninstall

**Result:** The uninstall tests pass on both systems. **Depends on:** M3.

Tasks not written yet.

### M8: Licences and the draft release

**Result:** The draft release `0.9.0` is on GitHub, signed by the owner, and the final test passed on that exact build. **Depends on:** M1 to M7.

Tasks not written yet.

## 6. Open questions

| # | Question | Needed by task | Recommendation (if any) | Answer | Decided by |
| --- | --- | --- | --- | --- | --- |
| 1 | The words of a start that fails or waits | M1 | Drafted with M1 | | Owner |
| 2 | The words of the installer's two refusals | M3 | Drafted with M3 | | Owner |
| 3 | The expected answers for a box that looks cut | M4 | Drafted with M4 | | Owner (Constitution T11) |
| 4 | Are the results of the practice review stored or replayed, and does it show in Home, auto-delete and Output? | M6 | Settled with M6 | | Planner, then owner |
| 5 | The words of the uninstaller's question | M7 | Drafted with M7 | | Owner |
| 6 | The words of the licences page and the download page | M8 | Drafted with M8 | | Owner |

## 7. Done when

- [ ] Every task above is ticked.
- [ ] `scripts/check.sh` passes with no errors.
- [ ] Each touched module's README records its shapes (Constitution S3).
- [ ] Every promise the stage touches has its test (Constitution T13).
- [ ] The lines that state the project's status are updated (see the README, "When the stage is done").
- [ ] The owner has been told what was built, and what the next stage should know.
- [ ] Every deviation is recorded in section 10, and "Notes for the next stage" sums them up.
- [ ] An automatic test runs a whole review on saved replies in the installed app's real window, on both systems.
- [ ] The release checks of the system design, section 15.12, pass on the exact build of the draft release.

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
