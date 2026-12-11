# outputs

## Purpose
Write the message to the other side and build the PDF report. The message
(`message.py`) is built by code from the owner's templates, with no AI text
(ADR 0011, Spec 4.7).

## Spec
`docs/spec.md` section 4.7 and section 6.1, steps 13–14.

## Input shape
- `AskItem`: `position_id`, `topic`, `clause_number` (None when the clause has
  no printed number), `level`, `position_type`, `preferred_text` (None when there
  is no preferred answer), `document` (set only for an unloaded document), `kind`
  (`label`, `missing` or `unloaded_document`).
- `MessageInput`: `items`, `ticked` (item keys: a position id, or
  `<position id>::<document>` for an unloaded document), `tone` (`friendly` or
  `formal`), and optional `to_name`, `from_name` and `contract_name`.
- Templates: `templates/message.toml`, read by `load_message_templates`.

## Output shape
- `Message`: `text` (with the `[TO]` and `[FROM]` markers), `lines` (the listed
  items only, in item order) and `written_by` (always `code`).
- `fill_names` replaces the markers: a friendly message gets the first word of
  each name, a formal one the full name. Only the greeting and the sign-off are
  filled; a marker inside a topic or a line stays as it is (S9-M3-T10).
- Layout: greeting, intro (with `intro.points` when a line is listed), the lines
  one under another, then the sign-off. Blank lines separate the blocks.
- The PDF report is not built yet.

`AskItem` is built by `cli.ask_items` from the labels of a review.
`tests/tables/message_cases.toml` is the owner's table of expected messages.
Stage 8 builds the message; no screen shows it yet.

## Depends on
core only.

## Run alone
`.venv/bin/uv run python -m clause_tracer.outputs`
