# writing

## Purpose
Rewrite a clause on request, then hand it back for re-checking.

## Spec
`docs/spec.md` section 6.1, step 12.

## Input shape
`rewrite_clause` takes:

- `clause_text`: the clause with placeholders, as the AI sees it;
- `reply`: a `RewriteReply`, the edits the AI proposes;
- `context`: a `ScanContext` from `rewrite_scan_context`;
- `detector`: a `PiiDetector`.

## Output shape
`RewriteDone` with the new text and the scan findings, or `EditsRefused` with a problem and an edit number.

## The new clause
`new_clause.py` holds the reply `NewClauseReply` (one key, `text`), `new_clause_slots` (the topic, the points, the defined terms and the instruction, through `new_clause_v1`), `reference_problem` (a clause number at the start, or a word that points at another clause or section) and `new_clause_scan_context`. The scan context allows only the preferred numbers and the instruction's numbers, and it sets `instruction_given`, because a new clause has no old text to add sentences to. `cli/new_clause.py` makes the call and the checks.

## The prompt
`prompt_files/rewrite_v1.txt` and `prompt_files/new_clause_v1.txt` hold the prompts, and `prompt_files/manifest.toml` locks them by SHA-256. Its slots are `placeholder_rule`, `points`, `instruction`, `clause_number`, `clause` and `retry_note`; `rewrite_slots` fills all but `retry_note`, which the request builder adds.

`writing` makes no AI call; `cli` runs the call with `checking`'s request builder and parser and the retry of Spec 6.2 (S11-M3).

## Depends on
core only. The AI client is passed in by cli. To re-check a rewrite, cli passes the new wording to `checking` (ADR 0004).

## Run alone
`.venv/bin/uv run python -m clause_tracer.writing`
