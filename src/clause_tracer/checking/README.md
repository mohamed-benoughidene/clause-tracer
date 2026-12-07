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
Raises `ValueError("region outside text")` when the region does not lie inside
the text. The fold is `core.fold_for_quote_check`, shared with the last check
before drawing, which keeps its own search. The caller retries a refused quote
once (Spec 6.2, rule 3). No side effects.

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
0 and "unlimited" sets the flag. A range needs `to` or one dash between its ends,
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
listed wordings; any other event word wins first. `start_point_reasons(text)
-> tuple[ReasonCode, ...]` gives `OTHER_START_POINT` for `OTHER` and
`RECEIPT_OF_INVOICE`, and nothing for the invoice date or no start point.

## Input shape
Placeholder text, positions and a playbook snapshot. The search words of the
starter positions live in `cli/starters/starter_keywords.toml`, which `cli`
loads and passes in; `checking` reads no file.

## Output shape
Matched clauses, checked quotes and values, labels, levels, explanations and not-covered summaries.

## Known limits
- The quote fold is narrow: a soft hyphen, a ligature, a zero-width character,
  a bidi mark, an en dash or a minus sign is not folded. A quote with one of
  them can be refused. The caller asks again once.
- A figure with a look-alike letter (`3O`, `l5`) gives no number.
- A number before `hundred`, `thousand`, `million` or `billion` is not read.
- A date such as `30 June` holds the number 30, so it passes the number-in-quote
  check.
- An ambiguous notation (`1.500`) or a bound word (`up to 30`) is unsure, never
  read.

## Depends on
core only. The AI client is passed in by cli.

## Run alone
`.venv/bin/uv run python -m clause_tracer.checking`
