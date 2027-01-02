# outputs

## Purpose
Write the message to the other side and build the PDF report. The message
(`message.py`) is built by code from the owner's templates, with no AI text
(ADR 0011, Spec 4.7). `message_rewrite.py` holds the "Rewrite with AI" step of
the message: the prompt file `prompt_files/message_rewrite_v3.txt` (version 3 adds the rules
that the checks enforce; v1 and v2 stay in place; each is locked by SHA-256 in the manifest), the slots, the reply model and the checks. It is pure;
`cli` makes the call.

## Spec
`docs/spec.md` section 4.7 and section 6.1, steps 13–14.

## Input shape
- `AskItem`: `position_id`, `topic`, `clause_number` (None when the clause has
  no printed number), `level`, `position_type`, `preferred_text` (None when there
  is no preferred answer), `document` (set only for an unloaded document),
  `suggestion` (the new wording as one line, for a suggestion) and `clause_id`
  (the clause a suggestion is for), `kind` (`label`, `missing`,
  `unloaded_document`, `suggestion` or `new_clause` (a checked new clause for a
  missing position, which takes the place of that position's missing line; its
  item key is `<position id>::new_clause`, its wording is in `suggestion`).
- `MessageInput`: `items`, `ticked` (item keys: a position id,
  `<position id>::<document>` for an unloaded document, or
  `<clause id>::suggestion` for a suggestion, `<position id>::new_clause` for a
  new clause), `tone` (`friendly` or
  `formal`), and optional `to_name`, `from_name` and `contract_name`.
- Templates: `templates/message.toml`, read by `load_message_templates`. The
  slots are `topic`, `clause`, `preferred`, `document`, `contract` and
  `suggestion`.
- `listed_items` gives the items that become a line: ticked, and listed. A
  preferred label is not listed; a suggestion is listed at any level.

## Output shape
- `Message`: `text` (with the `[TO]` and `[FROM]` markers), `lines` (the listed
  items only, in item order) and `written_by` (always `code`).
- `fill_names` replaces the markers: a friendly message gets the first word of
  each name, a formal one the full name. The greeting uses only the part before
  a comma: "Sarah Jones, Brightline Studio Ltd" gives "Dear Sarah Jones,". Only the greeting and the sign-off are
  filled; a marker inside a topic or a line stays as it is (S9-M3-T10).
- Layout: greeting, intro (with `intro.points` when a line is listed), the lines
  one under another, then the sign-off. Blank lines separate the blocks.

## The message rewrite
- `message_rewrite_slots` gives the prompt slots `placeholder_rule`, `tone` and
  `message`; `retry_note` is added by the request builder. An empty message
  raises `ValueError("the message is empty")`.
- `message_scan_context` builds the scan context from the template text: its
  numbers are allowed, it holds no acceptable limit, and its placeholders are
  known.
- `check_message_rewrite` returns `MessageRewriteChecked` or
  `MessageRewriteRefused` (the problems in `MessageProblem` member order, the
  scan findings, and the lost numbers and quotes). It checks that every marker
  stays in its block, every number and marked wording of the template is kept,
  and it runs the added-only scans with the `MESSAGE` slot.
- `MessageRewriteReply` is the reply model: one key, `message`.
- `message_note` writes the retry note: one plain sentence for each problem and
  finding (no internal name, no text of the reply), then the lost pieces.

`AskItem` is built by `cli.ask_items` from the labels of a review.
`tests/tables/message_cases.toml` is the owner's table of expected messages.
Stage 8 builds the message; no screen shows it yet.

## The report
- `ReportInput` (from `core`) holds everything one report needs: the review and
  playbook names, the snapshot time, the mode, whether notes are printed, the
  items, the Missing positions, the not-covered counts and the suggestions.
- `load_report_templates(path)` reads `templates/report.toml`: one
  `[entry."<key>"]` table with a `text`. It raises `ValueError` for an entry
  with no text, a slot outside the closed list, or a missing required entry.
  The slots are `review`, `playbook`, `when`, `mode`, `count`, `label`,
  `topic`, `clause`, `text` and `type`.
- `build_report(report, templates)` returns a `ReportDocument`: the title, the
  blocks (each a `Block` with a `BlockKind` and plain text), the footer and
  `has_ai_text`.
- `report_text(document)` joins the blocks with one blank line and ends with
  the footer and one newline.
- An item with a `condition` draws it as a second quote block right after the quote, in the same quote style, with no words added (S10B-M1-T5 item A).
- `cut_quote` puts a quote on one line and cuts it at 160 characters at a
  space. `shown_level` returns the label the user sees. `contains_ai_text` is
  true for a pencilled label, an AI-written reason or an AI-written suggestion.
- `REPORT_TEMPLATES_PATH` points at `templates/report.toml`.
- The full report (Spec 4.7, Full contract): `build_full_report(full, templates)`
  takes a `FullReportInput` (the summary, the contract text and its
  `ReportMark`s) and returns a `ReportDocument`: the head of the summary, the
  contract line by line, a key, then Missing, Not covered and Suggestions. A
  `Run` is a piece of a contract line: its `text`, the `level` to highlight it
  with (None for none) and `is_marker`. A `Block` of kind `CONTRACT` holds its
  runs in `runs`; every other block has none. Where marks overlap, the worst
  level wins, and every mark that ends there gets its marker.
- `FULL_REQUIRED_ENTRIES` lists the five entries that only the full report
  needs: `heading.contract`, `heading.key`, `mark`, `key_line` and
  `key_line.not_marked`. `load_report_templates` does not require them;
  `build_full_report` does.

## Fonts
`fonts/` holds `DejaVuSans.ttf` and `DejaVuSans-Bold.ttf` (DejaVu 2.37, from
Debian `fonts-dejavu-core` 2.37-8), with `LICENSE.txt` (the Bitstream Vera
licence; the DejaVu changes are in the public domain) and `manifest.toml`
(the SHA-256 of each file). The report draws with them: they cover most
European letters and the signs `✓` and `✕`, which the Vera font that ships
with ReportLab lacks. Stage 12 packaging must include the folder.

## Depends on
core only.

## Run alone
`.venv/bin/uv run python -m clause_tracer.outputs`
