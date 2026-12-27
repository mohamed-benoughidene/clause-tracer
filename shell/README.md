# `shell`

The desktop shell of Clause Tracer: the Python package `clause_tracer_shell`, the live pages in `pages/`, and the page tests.

| Folder | What it holds |
| --- | --- |
| `clause_tracer_shell/` | The engine client, the bridge facade, the navigation guard, the window and the life cycle. [Its README](clause_tracer_shell/README.md) lists the shapes. |
| `pages/` | The live pages of the prototype that a review needs. `js/tabs.js` builds the window tab strip (Home, one tab for each open review, and "+") on every shell page except `boot.html` and `index.html`; the open reviews are kept in memory by the shell, so a restart clears them. `js/palette.js` fills the command list (Ctrl+K) with the commands of the app, in place of the list of the prototype. |
| `page_tests/` | The page tests (Playwright for Python), marked `pages`. |
| `window_tests/` | The real-window test, marked `window`. It opens the real window under a virtual display and runs a whole review on the real engine and the real detector, with the replies of `tests/fixtures/packaged/`. It runs only when asked with `-m window`. |

The shell speaks to the engine only through the protocol of [system design 6.1](../../docs/system-design.md#61-the-engine-protocol).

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

- **Hidden text count.** The "Read first" row on the review screen always says "1 piece of hidden text", also when the contract has more. `get_review_view` gives only true or false, so the page has no count. The fix is listed for stage 12c ([12b plan, part 9](../docs/plans/stage-12b-shell.md#9-notes-for-the-next-stage)).
