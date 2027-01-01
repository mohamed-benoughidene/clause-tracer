# `shell`

The desktop shell of Clause Tracer: the Python package `clause_tracer_shell`, the live pages in `pages/`, and the page tests.

| Folder | What it holds |
| --- | --- |
| `clause_tracer_shell/` | The engine client, the bridge facade, the navigation guard, the window and the life cycle. [Its README](clause_tracer_shell/README.md) lists the shapes. |
| `pages/` | The live pages of the prototype that a review needs. `js/tabs.js` builds the window tab strip (Home, one tab for each open review, and "+") on every shell page except `boot.html` and `index.html`; the open reviews are kept in memory by the shell, so a restart clears them. `js/palette.js` fills the command list (Ctrl+K) with the commands of the app, in place of the list of the prototype. |
| `page_tests/` | The page tests (Playwright for Python), marked `pages`. |
| `window_tests/` | The real-window test, marked `window`. It opens the real window under a virtual display and runs a whole review on the real engine and the real detector, with the replies of `tests/fixtures/packaged/`. It runs only when asked with `-m window`. |

The shell speaks to the engine only through the protocol of [system design 6.1](../docs/system-design.md#61-the-engine-protocol).

## Commands

```bash
.venv/bin/uv sync --group shell
.venv/bin/uv run pytest shell -q
```

To open the window on saved replies (Linux; pywebview's GTK window needs the system packages listed in `.github/workflows/window.yml`):

```bash
.venv/bin/uv run --group shell python -m clause_tracer_shell --saved-replies FILE --data-dir DIR
```

`--saved-replies FILE` runs the engine on saved replies only, and that engine never sends. `--data-dir DIR` keeps the app's data in that folder, with keys of its own in the password store (`clause-tracer-separate`), so it never touches your real reviews or keys. Without `--saved-replies` the window sends with the key saved in the password store.

The window job (`.github/workflows/window.yml`) runs on each pull request that changes the shell, the `serve` command or `pyproject.toml`, and on `main` after a merge.

## Known limits

**Correct before `1.0.0`**

- **New review loses typed text.** A pasted contract, and party names that the user typed, are saved only by Continue. "Copy a starter" opens another page before that, so they are gone on the way back. A chosen file is kept, because its draft is made when it is chosen. The place: `starterLink` and `makeDraft` in `pages/js/new-review.js`. No test shows the loss yet.

**Small faults**

- **Home:** "Open" on an interrupted review goes to `running.html`, which goes back to Home at once. Resume on Home works. A search with no match shows an empty list and no words.
- **New review:** a party that was added with "Add a missing party" can't be removed.
- **Contract check:** "Pages" shows 0 for a Word file and for text, which have no pages.
- **Playbooks:** the name of a copy made with Duplicate is not decided.
- **Review:** a screen reader does not hear that a Read first row was read. It needs a word in [`ux-copy.md`](../docs/ux-copy.md).

**In the spec or the UX copy, but not built**

- The time left on the running page ("About 4 min left").
- The summary of the privacy page ("929 words go to [service]") and its question about variants of a name.
- The party question of a Re-run, and "Picked last time" on New review.

**Not tested**

- No journey on the real engine presses Re-run. The page tests of Re-run use the fake engine.
- The journeys through the pretend provider run at normal speed only, not with slow answers.
- The pages and the actions of each control are explored by a program, but no list of every control is kept in the repo.

Correct a fault with a test that fails first, and remove its line here in the same change.
