# clause_tracer: module map

Each module has one purpose, a README with its input and output shapes, its own tests in `<module>/tests/`, and a way to run it alone (`.venv/bin/uv run python -m clause_tracer.<module>`).

| Module | Purpose |
| --- | --- |
| `core` | Pure rules and shapes: every shape, port, error and fake; label picking, playbook checks, output scans, the last check before drawing, auto-delete dates and the cost total (Spec 4.1, 5, 6.1 step 8, 6.2, 9). |
| `ingest` | Read text, Markdown, pasted text, Word files and PDFs; flag hidden text; split into clauses and sentences (6.1 steps 1-2). |
| `privacy` | Find personal data, make placeholders (steps 3-4). |
| `links` | Cross-references, defined terms, override clauses and documents that are not loaded, as one link map (step 5). |
| `checking` | Match, extract, quote check, judge, explain, sort not-covered parts (steps 6a–7 and 9–11). Calls `core` to pick labels (step 8). |
| `writing` | Rewrite a clause (step 12). |
| `outputs` | The message and the report (steps 13-14). |
| `adapters` | The edge: `storage` (the encrypted store) and `keyring` (the system password store) are built; `presidio` is built; `openrouter` has its client and its tests with no network (stage 9, milestones 4 to 6); a first real run was made on 13 Dec 2026 with the owner's paid tool, `cli/paid.py`. |
| `cli` | Command-line entry point: the commands, the runner, settings, words and exit codes, and the `.ctplaybook` reader. Wires everything together. Also reads a file in a child process with limits. `cli/serve` is the engine protocol (`serve --stdio`, stage 12a): see its README. |

## Allowed dependency direction

- `core` <- pipeline modules (`ingest`, `privacy`, `links`, `checking`, `writing`, `outputs`) <- `cli`
- `adapters` -> `core`
- `cli` -> everything.
- Pipeline modules never import `adapters`, `cli` or each other. Adapters are passed in by `cli` (dependency injection).

These rules are enforced by `[tool.importlinter]` in `pyproject.toml` (run `lint-imports`).

## How modules pass data (Constitution S4)

Plain function calls through each module's public API in its `__init__.py` (`__all__`), using typed, frozen dataclasses defined in `core`. No files, network or shared state between modules.

Recorded in `docs/adr/0004-code-layout.md`.
