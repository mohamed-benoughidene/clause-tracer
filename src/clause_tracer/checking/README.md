# checking

## Purpose
Match, extract, quote-check, label, judge, explain and summarise clauses against a playbook.

## Spec
`docs/spec.md` section 6.1 (steps 6a–7 and 9–11) and section 6.2. Labels are picked by `core` (step 8, section 5).

## Public calls

### `check_quote`

`check_quote(text: str, region: Span, quote: str) -> QuoteFound | QuoteRefused`

Input: the text that was sent, the region of the cited sentences, and the quote
the AI returned. Output: `QuoteFound(span=...)`, the span of the one place of
`quote` inside the region, or `QuoteRefused(failure=...)` with `QuoteFailure`
`EMPTY_QUOTE`, `NOT_FOUND` or `NOT_UNIQUE` (it counts overlapping places).
Raises `ValueError("region outside text")` when the region starts below 0, starts
after it ends, or ends past the text. The fold is `core.fold_for_quote_check`,
shared with the last check before drawing, which keeps its own search. The caller retries a refused quote
once (Spec 6.2, rule 3). No side effects.

### `sent_text`

`build_sent_text(placeholder: PlaceholderText, hidden: Sequence[HiddenText], furniture: Sequence[Span]) -> SentText`

Input: the placeholder text, the document's hidden findings and the page
furniture spans. Output: `SentText(text, to_placeholder, to_placeholder_end)`.
`text` is what leaves the computer. `MARKER_REASONS` (`TINY_FONT`,
`OFF_PAGE`, `WORD_HIDDEN_RUN`, `COMMENT`) become the one marker
`HIDDEN_MARKER = "[hidden text removed]"`; `DELETE_REASONS` (`ZERO_WIDTH`,
`BIDI_CONTROL`, `TAG_CHARACTER`) are deleted; furniture is left out; every
other reason is sent as it is. Overlapping spans merge. Each entry of
`to_placeholder` and `to_placeholder_end` gives the first index and the end
of the placeholder span that one code point of `text` stands for.

`map_sent_span(sent, span) -> Span` maps a non-empty span of the sent text
back to the placeholder text; a span inside a marker maps to the whole
replaced span, and an empty or out-of-range span raises `ValueError`.
`sent_span_of(sent, span) -> Span | None` is the inverse: the smallest sent
span whose characters all map into `span`, or `None` when the whole span was
removed. The forward map, from the contract text to the placeholder text,
is `core.original_to_sent_span`.

When spans overlap, furniture wins over a marker and a marker wins over a delete; spans that only touch stay separate, so two touching hidden runs give two markers.

### `find_numbers`

`find_numbers(text: str) -> tuple[NumberToken, ...]`

Every number in the text, in order: `NumberToken(start, end, readings, is_word)`.
`readings` holds two values only for an ambiguous notation (`1.500` is 1.5 or
1500); `is_ambiguous` says so. A number that a large word follows (`one
hundred`, `1 million`) is left out.

### `number_is_in_quote`

`number_is_in_quote(number: Decimal, quote: str) -> bool`

True when the quote holds this number exactly. A decimal and the same value with
more zeros are equal; nothing else is. A quote with a digit that is not 0 to 9
(Arabic-Indic, full-width) holds no number.

### `parse_value_text`

`parse_value_text(raw: str) -> ParsedValue`

Reads the value of a number position from the reply's text:
`number`, `range_high`, `unit_as_written`, `unlimited` and `reasons`. "none" is
0 and "unlimited" sets the flag. In `check_value`, a confirmed quote that holds the whole word "unlimited", and no number, sets the flag too, except after "not" (S10B-M1-T3). A range needs `to` or one dash between its ends,
and it must not run backwards. `reasons` is empty when the value is readable; a
text with more than one reading gives `VAGUE_WORDING`, and a text with no
number gives `NO_VALUE`. It uses closed lists only and runs no timer.

### `parse_amount_text`

`parse_amount_text(raw: str) -> Decimal | None`

Reads a money amount such as `£1,500`, `$500` or `500 GBP`. Returns `None` for
anything else, including an ambiguous `£1.500` and a number word.

### `classify_start_point`, `start_point_reasons`

`classify_start_point(text: str | None) -> StartPoint` is `NOT_GIVEN`,
`INVOICE_DATE`, `RECEIPT_OF_INVOICE` or `OTHER`. The invoice date counts only
when the whole text, after leading filler words (`from`, `the`), is one of the
listed wordings; any other event word wins first, and the blocked words include
`deliverable`, `work`, `services` and `funds`. A receipt, emailing (`emailed`,
`emailing`, also with a hyphen: `e-mailed`, `e-mailing`), sending (`sent`,
`sending`) or issue (`issue`, `issued`, `issuing`) word gives
`RECEIPT_OF_INVOICE`.
`start_point_reasons(text, *, cited_text: str) -> tuple[ReasonCode, ...]`
gives `OTHER_START_POINT` for `OTHER`. It also gives it for
`RECEIPT_OF_INVOICE`, unless the start point holds the word "invoice" (singular
or plural), or `cited_text` (the sent text of the cited sentences) holds it and
the start point holds only words of one closed list: the receipt and issue
words, and filler words such as `date`, `day`, `after`, `from`, `its` and
`when`. A trailing `by ...` part is not counted. It gives nothing for the
invoice date, for a receipt beside the word "invoice" in the start point, or for
no start point.

### `parse_reply`

`parse_reply[M: BaseModel](model: type[M], text: str) -> ReplyParsed[M] | ReplyRefused`

Input: a reply model and the exact reply text. Output: `ReplyParsed(value=...)`,
the model's own value, or `ReplyRefused(problem=...)` with `ReplyProblem`
`EMPTY`, `NOT_JSON`, `DUPLICATE_KEY`, `NOT_A_NUMBER` or `WRONG_SHAPE`. Empty or
blank text is `EMPTY`; a repeated JSON key and a value the model refuses under
strict validation each get their own reason. `NaN`, `Infinity`, a huge integer
(more than 100 digits), an infinity written as `1e999` and a lone surrogate each
give `NOT_A_NUMBER`, like `NaN`. It never raises for a bad reply. No side effects.

### `build_schema`, `check_schema_keywords`, `schema_id`

`build_schema(model: type[BaseModel]) -> dict[str, object]` turns a reply
model's JSON schema into the provider-neutral form: every `$ref` is inlined,
`title` and `default` are dropped from schema nodes, not from field names, so a
field named `title` or `default` is kept; every property is required, every
object is closed (`additionalProperties` false) and `oneOf` becomes `anyOf`. It
then checks the keywords and returns the schema.

`check_schema_keywords(schema: Mapping[str, object]) -> None` raises
`SchemaKeywordError(path=..., keyword=...)` for the first keyword outside
`ALLOWED_KEYWORDS`. A key named `properties` holds field names, so only the
values below it are checked.

`schema_id(model: type[BaseModel]) -> str` is the model's class name in snake
case, then `_v` and its `SCHEMA_VERSION`, such as `extract_reply_v1`.

### `load_prompt`, `render_messages`

`load_prompt(step: str, version: int, *, folder: Path | None = None) -> Prompt`
reads `<step>_v<version>.txt` from `folder` (or `prompt_files/`). The file holds
the system text, a line that is exactly `=== user ===`, then the user template.
A file may add a line that is exactly `=== task ===` and a second template after it.
`Prompt` holds `step`, `version`, `system`, `user_template`, `sha256` (the
hash of the file's bytes) and `task_template` (`None` when there is no task part). A missing file or a missing separator line raises
`ValueError`.

`render_messages(prompt: Prompt, slots: Mapping[str, str]) -> tuple[PromptMessage, ...]`
fills the `{name}` slots of the user template (and of the task template, if there is one) and returns one `system` and one `user` message, plus a second `user` message for the task part. The OpenRouter adapter joins the two `user` messages and marks the first for caching, so the part that repeats across calls goes first (`match_position_v3`: clauses first, position last). A missing slot raises `KeyError`; a slot the template does not
use raises `ValueError`.

`prompt_rules.py` holds the fixed rules: `PLACEHOLDER_RULE` (the exact sentence
about placeholders) and `SIX_SIGNS_RULES` (six lines, one per sign of ux-copy
1.1). `prompt_files/manifest.toml` locks every released prompt file by SHA-256.
`prompt_files/sample_lines.toml` holds the owner's four approved sample lines,
each with its text and the `TextSlot` it stands for.

### `build_request`

`build_request(*, prompt, slots, inputs, model, settings, max_tokens, retry_note=None) -> AiRequest`

Joins the rendered prompt, the step's own `StepInputs`, the reply schema and the
model settings into one `AiRequest`. `CallSettings` holds `model` and
`privacy_mode`; `cli` converts its own shape to it. The slot `retry_note` is
always filled (empty text when `None`), so a retry changes the request hash on
purpose and does not hit the saved record of the first ask.

### `match_positions`

`match_positions(*, positions: Sequence[Position], clauses: Sequence[ClauseText], word_lists: Mapping[PositionId, WordList], hide_names: Callable[[str], str], ai: AiClient, settings: CallSettings, cancel: CancelCheck, batch_size: int = CLAUSE_BATCH_SIZE) -> MatchOutcome`

Input: the playbook positions; the clauses of the sent text as
`ClauseText(clause_id, number, heading, text)`, where `text` is the clause's
slice of the sent text; the `WordList(words, weak_words)` of each position that
has one; the callable that replaces known names; the AI client; the call
settings; the cancel check; and the number of clauses that one clause-pass
call holds (`batch_size`, 15 by default). A `batch_size` below 1 raises
`ValueError("batch_size must be 1 or more")`.

Output: `MatchOutcome(matches, governing_law, dropped_ids)`.

- `matches`: one `PositionMatch(position_id, result)` for each position, in
  playbook order.
- `governing_law`: the clause ids that name the governing law, in document
  order.
- `dropped_ids`: the count of unknown ids dropped from the replies.
- A clause id that comes back inside the square brackets of the prompt, such
  as `[7.1]`, is read as `7.1` when `7.1` is a clause (`bare_id`). The
  match, extract, judge, clause-type and governing-law steps all do this. The
  match step does the same for a position id. A sentence id in brackets is
  still unknown; the prompts write sentence ids with no brackets.
- A clause id in brackets with the same id or its last part after it, as in
  `[2] 2` or `[6.2(a)] (a)`, is read as the id in the brackets when that is a
  clause (`bare_id`). A clause id with lettered parts after
  it, as in `9a`, `10a iii`, `10a.iii` or `9(a)(iii)`, is read as the longest
  known clause at its start (`clause_id_with_part`). The match step and
  `cli/set_score.py` use this for clause ids only. The extract and judge steps
  do not: two parts of one clause would become one id there. A part is never a
  digit, so `9.1` stays unknown.

`result` is one of these cases:

- `MatchFound(position_id, clause_ids)`: the clauses that concern the position,
  in document order.
- `NothingFound(position_id, searches)`: no search named a clause. `searches`
  holds `position_pass` and `clause_pass`, and `word_list` only when the
  position has a word list.
- `MatchUnconfirmed(position_id, clauses_to_read)`: no clause was confirmed,
  but at least one disputed clause was named, and its pair check answered no
  twice. It counts as Missing only when `core.counts_as_missing` says so (its
  missing level is the worst the position can have, S10B-M1-T6); the stored
  match does not change, so the panel still names the clause to read.
- `CallFailed(code)`: a call failed twice, with a broken reply or a model
  error. It holds no position id; the `PositionMatch` around it says which
  position it belongs to.

Raises `ReviewCancelled` when `cancel()` is true before a call. It makes AI
calls through `ai`.

### `check_value`

`check_value(*, position_id, item, clause, sent, sentence_spans, map_to_original, document, condition_terms: tuple[str, ...]) -> tuple[CheckedValue, bool]`

Input: the position id; one `ExtractedValue` of an extraction reply; its
`Clause`; the sent text; the span of every sentence in the sent text's
coordinates; the callable that maps a placeholder span to the original file
(`None` when it has no place); the original `Document`. Output: the
`CheckedValue`, and `True` when the quote check failed, so the caller may ask
once more. The quote must stand once inside the cited sentences; its span is
mapped to the original and `core.check_before_drawing` runs there. A refusal of
the text half drops the evidence; a refusal of the page-box half keeps it with
`placed=False`. Number, unit, range, amount, total and start point are read by
code. The start-point rule applies to a value whose unit as written names days.
An `answer` text that is not an `Answer` member reads as no answer. An
unknown or empty sentence list counts as a failed quote check.
A confirmed conditional yes gets `CONDITION_CLEAR` when its quoted condition
holds no permission word of `templates/condition_words.toml` (whole words, `*`
for any ending) and holds a word of the position: one of `condition_terms`, or
a close form from the same file when a term belongs to its group (S10B-M1-T5,
C4). `position_terms(topic, word_list)` gives the topic words of four letters
or more, without the `common` function words of the same file (for
example "only" and "other"), and the `words` of the position's list (`weak_words` do not
count, and `common` never drops a search word); a
position of the user's own has only its topic words. `extract_values` builds
these terms from `word_lists`, and `cli/pipeline.py` passes
`starter_word_lists(playbook)`.

`holds_exception_word(text)` (S10B-M2-T3) is true when the text holds one of the
`exception` words of `templates/condition_words.toml`: whole words, case ignored,
spaces match any run of white space, and a word that ends in `*` matches any
ending. It reads the text it is given, so a caller passes the clause text of the
original document.

### `place_evidence`, `build_evidence`, `PAGE_BOX_FAILURES`

These live in `evidence.py`, shared by extraction and judging (S8-M6-T4).

`build_evidence(*, clause: Clause, sentence_ids, quote: str, sent: SentText, sentence_spans, map_to_original, document: Document) -> tuple[Evidence | None, bool]`
checks one quoted value: the cited sentences give the region, the quote must
stand once inside it, its span is mapped to the original file, and
`place_evidence` runs there. It returns the evidence, and `True` when the
quote check failed, so the caller may ask once more.

`place_evidence(*, document: Document, clause: Clause, candidate: Evidence, quote_text: str) -> Evidence | None`

Input: the original document; its clause; the candidate evidence, whose quote is
a span of the original file; the quote as the AI wrote it (the sent text).
Output: the candidate when `core.check_before_drawing` allows it; an unplaced
copy (`placed=False`) when the refusal is in `PAGE_BOX_FAILURES`; `None` for any
other refusal. When the first check refuses a quote that holds
`PLACEHOLDER_OPEN` or `PLACEHOLDER_CLOSE`, the check runs once more with the
original wording of the candidate span, and that result counts. A quote with no
marker is checked once only. Both `check_value` and the governing-law step use
it. Effects: none.

`PAGE_BOX_FAILURES` is the public set of the five refusals of the page-box half
(`CHAR_MAP_LENGTH`, `GLYPH_MISSING`, `PAGE_MISMATCH`, `PAGE_UNKNOWN`,
`BOX_OUTSIDE_PAGE`).

### `extract_values`

`extract_values(*, positions, matches, clause_texts, clause_records, sent, sentence_spans, map_to_original, document, find_places, hide_names, word_lists: Mapping[PositionId, WordList], side: str, help_texts: Mapping[PositionId, str], ai, settings, cancel) -> ExtractionOutcome`

Input: the playbook positions; the `MatchOutcome` of matching; the clauses of
the sent text; the clause records; the sent text; the sentence spans; the span
map to the original; the original document; the place finder; the known-name
callable; the word list of each position; the side word of the playbook; the
help text of each starter position (S10B-M2-T1); the AI client; the call
settings; the cancel check.

Output: `ExtractionOutcome(values, failed_positions, dropped_ids, governing_laws, unconfirmed_law_clauses)`.

- One extraction call runs for each `MatchFound` number or yes/no position,
  over its matched clauses, each clause shown with its sentences as
  `c3.s2: text`. A words position is not extracted.
- The prompt is `extract_v2`. Its user part holds the role line (`user_line`:
  the role text for the side "service provider", else the neutral sentence,
  and "one party of this contract" for an empty side) and the help line
  ("About this position: " and the text, or empty). Both go through
  `hide_names`. The role text never goes in the system part (S10B-M2-T2).
- A broken reply or a failed quote check is asked once more with a
  `retry_note`; the retry replaces only the failed values. A call that fails
  twice puts its position in `failed_positions`, never an empty value list that
  reads as missing (ADR 0012).
- When the retry is itself broken or a model error, the first reply's values
  are kept: values whose quote still fails keep `evidence=None`, and the
  position is not in `failed_positions`. Only a first call that fails twice
  fails the position.
- An unknown clause id, or an empty sentence list, is dropped from the reply
  and counted in `dropped_ids`. A sentence id outside the clause is a failed
  quote check (S10B-M1-T2): the value keeps no evidence, the one retry asks
  again, and a second failure leaves the value with `quote_not_confirmed`. In
  one reply, a wrong sentence id never replaces a value of the same clause: the
  item is dropped and counted in `dropped_ids`. A good value of
  the reply that comes after a wrong one wins, and the clause leaves the retry.
- One governing-law call runs for each clause of `matches.governing_law`
  (call keys `law`, `law2`, `law3` and so on). A law
  `GoverningLaw(clause_id, place, evidence)` is kept only when the place
  stands in the confirmed quote, the reply names the same clause, and the place
  is the text of one span that `find_places` returns for it. Any other clause
  goes to `unconfirmed_law_clauses`, in clause order (S9-M3-T8).
- A number that the reply gives for a yes/no position is not kept: the raw
  value, unit, start point, amount and total of that item are cleared, so a
  yes/no value has no reasons (S9-M3-T7).

Raises `ReviewCancelled` when `cancel()` is true before a call. It makes AI
calls through `ai`.

### `judge_positions`

`judge_positions(*, positions, matches, clause_texts, clause_records, sent, sentence_spans, map_to_original, document, hide_names, side, help_texts: Mapping[PositionId, str], ai, settings, cancel) -> JudgeOutcome`

Input: the playbook positions; the `MatchOutcome` of matching; the clauses of
the sent text; the clause records; the sent text; the sentence spans; the span
map to the original; the original document; the known-name callable; the side
word of the playbook; the help text of each starter position (S10B-M2-T1);
the AI client; the call settings; the cancel check.

Output: `JudgeOutcome(judged, failed_positions, dropped_ids)`.

- One judge call runs for each `MatchFound` words position, over its matched
  clauses, with the three level sentences through `hide_names`. The side word
  of the playbook goes through `hide_names` too.
- The prompt is `judge_v3`: the user part holds the role line after
  `{placeholder_rule}`, then the judge sentence "The user is the {side}" and
  the help line under the position (S10B-M2-T2). When the side is empty after
  strip, the judge sentence says "party that checks this contract", so the
  slot is never empty.
- Each item gives a clause id, sentence ids, a quote and a level word. The
  quote goes through `build_evidence`, like an extracted value. A level word
  that is not one of the four `Level` members is dropped and counted. A
  clause id in brackets that is written twice is read by `bare_id`, as in the
  other steps.
- When the quote is not confirmed in the clause the item names, code looks once
  more. The level counts, with no retry, only when the item cites a sentence of
  the named clause and sentences of exactly one other clause of the request,
  and the quote is confirmed in those sentences (`_quote_in_another_clause`).
  Then `JudgedLevel.clause_id` stays the named clause, and `evidence` names the
  other clause, so the app shows the real place. The extract step has no such
  rule.
- A broken reply or a failed quote check is asked once more with a
  `retry_note`; the retry replaces only the failed items. A first call that
  fails twice puts its position in `failed_positions`.

Raises `ReviewCancelled` when `cancel()` is true before a call. It makes AI
calls through `ai`.

### `write_ai_text`

`write_ai_text(*, kind: Literal["words", "vague"], position, label_level,
evidence_quote, clause_number, context: ScanContext, detector, ai, settings,
hide_names) -> Mapping[PanelPart, str] | None`

Writes the AI parts of one panel: the reason, the two readings and the
question of a judged words label (`kind="words"`), or the readings and
question of a vague value (`kind="vague"`). The prompt holds the position
topic through `hide_names`, the clause number, the quote between
`<<<QUOTE` and `QUOTE>>>`, and, for a words label, the code's level. It
holds no acceptable limit and no level sentence of the playbook.
Each piece goes through `core.scan_ai_text` with its `TextSlot`
(`REASON`, `READING`, `READING` and `QUESTION`). A failing reply is asked
once more with a note that names the finding codes only. The result is
`None` when the second reply fails a scan or the call fails twice; the
caller then uses the code template.

### `sort_not_covered`

`sort_not_covered(*, clauses, matched, governing_law, types, ai, settings, hide_names, cancel) -> ClauseTypes`

Input: the clauses of the sent text; the clause ids a position matched
(confirmed or to read); the governing-law clause ids; the closed list as
`(name, hint)`; the AI client; the call settings; the known-name callable;
the cancel check.

Output: `ClauseTypes(items, dropped_ids)`. The candidates are the clauses that
no position matched, that are not the governing-law clause and that hold text.
They are sent in batches of 25, one call for each batch with the closed list.
A clause id outside the batch, or a type outside the list, is dropped and
counted. A batch that fails twice gives `"Something else"` for each of its
clauses.

Raises `ReviewCancelled` when `cancel()` is true before a call. It makes AI
calls through `ai`.

### `build_trail`

`build_trail(*, evidence, link_map, clauses, subject_of, position_id) -> EvidenceTrail`

Input: the confirmed evidence; the document's `LinkMap`; its clauses; the
positions of each clause that a match named; the position id. Output:
`EvidenceTrail(clause_ids, definitions, overrides, outside_documents)`. It
holds the quoted clause and every clause its cross-references reach to depth
3, the definitions of the terms used inside the quoted clause, every override
whose target is in the trail or has no target and that overrides its target or
is subject to this position, and every outside document whose evidence lies in
a trail clause. An unknown clause or target is dropped.

### `panel`

`load_templates(path: Path) -> Templates` reads `templates/panel.toml` into a
frozen mapping from key to text. A key is
`<part>.<level or reason>.<position type or any>`. It raises `ValueError` for a
key outside that grammar, a slot outside the closed list, or the slot
`heading`, which has no source in stage 8.

`build_panel(*, position, label, values, match, templates, snapshot_is_starter,
clause_numbers, clause_headings, ai_parts=None, first_clause=None, clause_texts={}, judged_clauses=()) -> PositionPanel` picks the
code-written sentences of one position's panel and fills their slots from
checked values only: the number and unit as written, the limit of the
snapshot's rule, the clause phrase, and the playbook name. `clause_numbers`
holds the bare printed number, or None; `clause_headings` holds the heading, or
None. A clause slot writes the phrase of the first of these that applies: `clause 5.4`
when the clause has a number; else `the clause headed ‘Payment’` when the
heading has 1 to 60 characters after trimming; else `this clause`. The phrase
starts with a capital when it begins a sentence: at the start of the text, or
directly after ". ". Only its first letter changes. AI text never goes into a
template slot. The template also writes the reason and question of a words label that
the AI did not write, and the question of a vague value or a conditional yes.
The lead of a firm conditional yes (level acceptable or preferred, and the
deciding value's answer is a conditional yes) is `lead.conditional_yes_acceptable.any`
or `lead.conditional_yes_preferred.any` (S10B-M1-T5, sheet B). The acceptable
lead is used only when the label is acceptable and the rule's no level is
acceptable; any other firm conditional yes gets the preferred lead (owner
item 3). For an unsure label, the lead, the source line, the other level and
what to check use `explaining_reason` (core): a conditional yes is skipped when
another unsure reason is present, unless a conditional yes is unsure because of
its condition (`unsure_by_condition`), so the panel names the reason that made the
label unsure (S10B-M1-T5, item C of the review). A `{playbook}`
slot starts with a capital at the start of a sentence, as `{clauses}` does. A
counted unconfirmed match (S10B-M1-T6), and a yes/no answer of "missing" on a
found clause with a label that is not unsure, take `lead.missing_near.any`, which
names the clause to read with `{clause}`. A counted unconfirmed match takes
`what_to_check.match_unconfirmed.any` and no missing-text part, because it has no
search list. A firm number label that holds `unloaded_document` (a clear number
kept by S10B-M1-T7) takes the note `note.number_unloaded.number`. A missing template key
raises `KeyError`.

A found words position gets code notes from `clause_texts` (the words of each
clause of the original document) and `judged_clauses` (the clauses that set a
level; the pipeline passes every judged clause of the position) (S10B-M2-T3, sheet B):
- `note.clauses_not_judged.words` (two or more clauses) or
  `note.clause_not_judged.words` (one clause): the clauses of the match that set
  no level, when at least one clause set a level. Two or more numbered clauses
  read "Clauses 9.3 and 12.3", and three read "Clauses 9.3, 10.1, and 12.3". When
  a clause has no number, every clause uses the law line's phrase.
- `note.clause_has_exception.words`: once for each judged clause whose text holds
  an exception word (`holds_exception_word`, from `condition_words.toml`), with
  `{clause}`.
Notes are `PanelPart.NOTE` with `WrittenBy.CODE`. They change no label. The
one-clause note key is not in the owner's table yet (S10B-M2-T3), so
`test_every_entry_has_a_row` fails until its row is approved.

## Test helpers

- `tests/scripted_ai.py`: `ScriptedAi(replies)`, an `AiClient` fake. It returns
  the scripted reply of each step in order, raises a scripted
  `ModelServiceError` class once, records every request and counts the replies
  that were never asked for. The app never imports it.
- `tests/prompts_for_test/demo_v1.txt`: a small prompt file for the loader tests.

## Input shape
Placeholder text, positions and a playbook snapshot. The search words of the
starter positions live in `cli/starters/starter_keywords.toml`, which `cli`
loads and passes in. `checking` reads only its own prompt files, in
`checking/prompt_files/`, through `load_prompt`.

## Output shape
Matched clauses, checked quotes and values, evidence trails, labels, levels, panels of code and AI words, and not-covered clauses with their types.

## Known limits

**The labels are not good enough for the public release yet.** The measured problems and the choices that wait are in [the open problems of stage 10](../../../docs/stage-10-open-problems.md).

- A position of the user's own has no help text, so the AI judges it with the position's topic alone, and it can be less accurate than a starter position. The same is true of a starter position after the user changes its topic or a limit: the help text belongs to the original, so the app stops sending it.
- Position 7b can read a clear "no" as missing, and then gives it the same level as a missing answer.
- When the quote of a words label stands in another clause than the one that sets the level, "What to check" still says "the quote in clause 9.1", although the quote is in the other clause. The evidence list shows the clause with the quote only. The lead names the clause that sets the level.
- A part of a clause is named by its own number, such as "(c)", and not as "12.2(c)". A note that names several parts can read "Clauses (c), (c), (b)", so the user can't tell which ones it means.
- An exception in a clause that the matching did not find can't be named, because the app names exceptions only in the clauses it has matched.
- A condition is called clear by its words alone. A condition that needs somebody to agree, in words that the permission list does not hold, can count as clear when it also holds a word of the position. The condition is always shown, so the user can read it.
- Two spellings of one governing-law place ("England & Wales" and "England and Wales") count as two places in the law line, which then says that the contract names two places' law. The places are compared without case only.
- The quote fold is narrow: a soft hyphen, a ligature, a zero-width character,
  a bidi mark, an en dash or a minus sign is not folded. A quote with one of
  them can be refused. The caller asks again once.
- A figure with a look-alike letter (`3O`, `l5`) gives no number, and the number-in-quote check does not count it.
- A number before `hundred`, `thousand`, `million` or `billion` is not read.
- A date such as `30 June` holds the number 30, so it passes the number-in-quote
  check.
- An ambiguous notation (`1.500`) or a bound word (`up to 30`) is unsure, never
  read.
- A zero-width or bidi character inside a quoted word of the original is
  removed from the sent text. The quote can be confirmed there, but
  `check_before_drawing` searches the original, which still holds the
  character, and does not find the quote. The value is then unsure with
  `quote_not_confirmed`, never a wrong quote.
- A quote that holds a placeholder marker is checked a second time against the
  original wording. For such a quote the last check before drawing is weaker
  than for a quote without a marker: it confirms the original words of the
  span, not the words the AI wrote.
- A zero-width or bidi character removed from a quote that holds no marker
  still gives an unsure label (`quote_not_confirmed`), because that quote is
  checked once, against the original, and the check refuses it.
- The panel has no sentence for `lookalike_text` unless it is the first reason of an unsure label. Behind another reason, or on a walk-away from a clean quote, only the warning for the whole contract tells the user. `hidden_text` and `undecodable_text` behave the same way.

## Depends on
core only. The AI client is passed in by cli.

## Run alone
`.venv/bin/uv run python -m clause_tracer.checking`
