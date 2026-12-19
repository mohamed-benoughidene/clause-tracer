# `shell`

The desktop shell of Clause Tracer: the Python package `clause_tracer_shell`, the live pages in `pages/`, and the page tests.

| Folder | What it holds |
| --- | --- |
| `clause_tracer_shell/` | The engine client, the bridge facade, the navigation guard, the window and the life cycle. [Its README](clause_tracer_shell/README.md) lists the shapes. |
| `pages/` | The live pages of the prototype that a review needs. |
| `page_tests/` | The page tests (Playwright for Python), marked `pages`. |

The shell speaks to the engine only through the protocol of [system design 6.1](../../docs/system-design.md#61-the-engine-protocol).

## Commands

```bash
.venv/bin/uv sync --group shell
.venv/bin/uv run pytest shell -q
```
