# scripts

Scripts that check or run the repo itself. They are not part of the app.

Run `scripts/check.sh` before you finish a change: it runs every check below, in order, and stops at the first failure.

From stage 5, GitHub Actions runs this script on `ubuntu-latest` and on `windows-2025`, the Windows job in `bash` with `CLAUSE_TRACER_SKIP_PICTURES=1`. The Windows job has no owner-table step of its own; the working-tree check inside this script still runs.

A nightly job, `.github/workflows/nightly.yml`, runs `uv run pytest -q` on `ubuntu-latest` with `HYPOTHESIS_PROFILE=nightly`, so the property tests run 2,000 examples. It starts at 00:00 UTC (01:00 in Algeria), its limit is 90 minutes, and `workflow_dispatch` starts it by hand.

| File | What it is |
| --- | --- |
| `check.sh` | The one command for agents and CI: the owner-table guard, the licence check, ruff, format, mypy, import rules, the copy lint, then the tests under `coverage`, with a 95% branch-coverage floor for `core`, an 85% floor for `ingest`, `links` and `privacy`, 70% for `adapters` and 60% for `cli`. |
| `build_sample_pdf.py` | Writes `src/clause_tracer/ingest/samples/developer-agreement.pdf` from the text sample: A4, 10-point Vera, the text 72 points from every edge, a footer `Page n of N`, and the white hidden line of clause 2.2. `--without-white-line PATH` writes PATH without that line, for the planted-instruction check. Run it with `.venv/bin/uv run python scripts/build_sample_pdf.py`. Its tests are `src/clause_tracer/ingest/tests/test_sample_pdf.py` and `tests/test_sample_formats.py`. |
| `build_sample_docx.py` | Writes `src/clause_tracer/ingest/samples/developer-agreement.docx` from the text sample with the Word builder of the tests: one paragraph for each line, a table row for each line that holds a tab, and in clause 2.2 a tracked change from 60 to 30, a comment, and the hidden line. Run it with `.venv/bin/uv run python scripts/build_sample_docx.py`. Its tests are `src/clause_tracer/ingest/tests/test_goldens.py` and `test_smoke.py`. |
| `vendor_unicode.py` | Writes `src/clause_tracer/core/_lookalike_data.py` from the vendored Unicode 18.0.0 files `src/clause_tracer/core/data/Scripts.txt` and `confusables.txt`: the Latin, Cyrillic and Greek script ranges and the mapping of each confusable character to its prototype. It formats the output with ruff and writes `\n` line endings. Run it with `.venv/bin/uv run python scripts/vendor_unicode.py`. Its tests are `tests/test_vendor_unicode.py`. |
| `check_owner_tables.py` | The owner-table guard (Constitution T11): fails a change that edits code and an owner table together, so expected answers are never written in the same step as the code that must match them. With no argument it checks the working tree as one change; with `--commits BASE` it checks each commit since `BASE` on its own and skips one whose message carries the line `Owner-Approved-Tables: yes`. Exit code 1 means a change failed. Standard library only; its tests are `tests/test_check_owner_tables.py`. |
| `record_stage8_fixtures.py` | Writes the stage 8 replay file. It runs the sample contract through `review`, `privacy --confirm` and `send`, answering every AI request from the hand-written bodies in `tests/fixtures/stage8/bodies/`, then writes `tests/fixtures/stage8/replay.json` (request hash to reply text, sorted keys, two-space indent). Run it with `.venv/bin/uv run python scripts/record_stage8_fixtures.py`. No AI call is made and nothing costs money. Its tests are `tests/test_record_stage8_fixtures.py`. |
| `make_saved_replies.py` | Writes the saved replies of the Spec 14.5 sample review to the path given on the command line, in the format that `serve --saved-replies` reads. Run it with `.venv/bin/uv run python scripts/make_saved_replies.py PATH`. No AI call is made. Its test is `src/clause_tracer/cli/serve/tests/test_saved_replies.py`. |
| `check_licences.py` | The licence check of the runtime group (ADR 0007 action item 2): MIT, MIT-0, BSD or Apache, with a named exception for `pikepdf` (MPL-2.0), `pillow` (MIT-CMU), `typing-extensions` (PSF-2.0) and `pypdfium2` (`BSD-3-Clause, Apache-2.0, dependency licenses`), or names a package by the SHA-256 of its licence file. For `OR` one choice is enough; for `AND`, commas and semicolons every piece must be allowed. It walks the installed runtime packages and their dependencies, with the extras they ask for, prints each offender as `<name> <licence text>` and prints `licences: ok (<n> packages)` when there is none. Exit code 1 means a licence is not allowed. Standard library only, apart from `packaging`; its tests are `tests/test_check_licences.py`. |
| `copy_lint.py` | Lints the fixed copy and the look of the prototype: the on-screen strings of `docs/ux-copy.md`, the text of `prototype/*.html`, and the CSS. Run it with `python scripts/copy_lint.py` (`--quiet` prints failures only, `--warnings-as-errors` fails on a warning too). Exit code 1 means a FAIL. The checks are listed in `docs/ux-copy.md` section 1.1. Standard library only; its tests are `tests/test_copy_lint.py`. |
| `copy_lint_allow.txt` | The allow-list of `copy_lint.py`: `code \| file or * \| exact text or re:regex \| reason`. A line with no reason fails; a line that matches nothing warns. |

Rules for adding to it:

- A script is pure functions plus a thin `main()` that reads files and prints (Constitution T1, T2), with a test in `tests/`.
- No new dependency: use the standard library. mypy checks `scripts/` in strict mode, like `src/`.
- Wire a new check into `check.sh` as its own line.
