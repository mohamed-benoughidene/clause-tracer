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

## The prompt
`prompt_files/rewrite_v1.txt` holds the prompt, and `prompt_files/manifest.toml` locks it by SHA-256. Its slots are `placeholder_rule`, `points`, `instruction`, `clause_number`, `clause` and `retry_note`; `rewrite_slots` fills all but `retry_note`, which the request builder adds.

`writing` makes no AI call; `cli` runs the call with `checking`'s request builder and parser and the retry of Spec 6.2 (S11-M3).

## Depends on
core only. The AI client is passed in by cli. To re-check a rewrite, cli passes the new wording to `checking` (ADR 0004).

## Run alone
`.venv/bin/uv run python -m clause_tracer.writing`
