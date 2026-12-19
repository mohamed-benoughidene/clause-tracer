# Stage 12b: draft words for S12B-M3-T2 (owner task)

Status: **Draft, not approved.** Nothing here is in `docs/ux-copy.md`, `words.py` or `shell/pages/js/words.js` yet. The owner approves each table; then an owner commit with the footer `Owner-Approved-Tables: yes` adds the words (Constitution T11).

Voice rules used (ux-copy 1): the app never says "I"; an error is calm, says nothing is lost, then gives the fix; plain words; no "client"; "click", not "tap". British English.

## A. Decisions the owner makes with the words

| # | Decision | Recommendation | Why |
| --- | --- | --- | --- |
| A1 | Rate limit with a wait time or without (deck 4.6 has both). The events `review_interrupted` and `review_failed` carry `code`, `step` and `index` only; the wait in seconds is not sent. | The code `rate_limited` always shows the "no wait time" words. The words with a wait time wait for 12c, when the event can carry `retry_after_seconds`. | The page may not show a wait that it does not know. |
| A2 | What the first stage shows (question 5). The engine runs 12 steps with the names `read`, `split`, `links`, `find`, `group`, `anonymise`, `sent_text`, `match`, `extract`, `judge`, `text`, `types`. | The page shows the four stages of the deck (4.6) and maps each step to one stage, table B. The first stage always reads "Reading the pages". The "(step 5)" of Spec 14.1 is not shown. | The deck's sub-lines already match these steps. |
| A3 | Which failure codes pick which running state. | Table C. Any other code opens the error page with that code. | Only these codes have words in the deck. |

## B. Steps to the four stages (running screen)

| Engine step | Stage shown | Small line under the title (from deck 4.6) |
| --- | --- | --- |
| `read`, `split` | Reading the pages | Reading the pages |
| `links` | Reading the pages | Linking references and defined terms |
| `find`, `group`, `anonymise`, `sent_text` | Reading the pages | Reading the pages |
| `match` | Matching clauses | Matching clauses to positions |
| `extract` | Matching clauses | Pulling out the quotes and values |
| `judge` | Judging the labels | Judging the wording |
| `text`, `types` | Writing the notes | Writing the notes |

Source: `src/clause_tracer/cli/pipeline.py` (the `StepSpec` names) and ux-copy 4.6 (Stages). The deck's lines "Checking each quote against the contract" and "Picking labels from the numbers" belong to steps that the engine does not report on their own, so the page does not show them.

## C. Failure codes to running states

| `code` of the event | State | Words (already in ux-copy 4.6) |
| --- | --- | --- |
| `invalid_api_key` | `wrong-key` | "[service] turned down your key. Check it in Settings, then resume." |
| `no_credit` | `no-credit` | "Your [service] credit ran out at step [n]. Add credit, then resume. Nothing done so far is lost." |
| `network_unavailable` | `no-internet` | "The internet dropped at step [n]. Resume picks up from the first unfinished step." |
| `no_private_model` | `no-private-model` | "No private-mode model is available for step [n] right now. Wait and resume, or turn private mode off for this review." |
| `rate_limited` | `rate-limit-no-wait` (decision A1) | "The AI service is busy, or your key's limit is reached. It gave no wait time, so try again in a minute. Resume picks up from the first unfinished step, and finished steps aren't paid for again." |
| `review_cancelled` | none: the page goes to Home | The review is in the paused group there. |
| any other code | none: `error.html?code=CODE` | Table D |

"[n]" is the `index` of the event. "[service]" is OpenRouter. No money is shown.

## D. Error page: one line for each code

The heading, "Your files are safe" line, details block and way out stay as ux-copy 4.16. Each code adds one line under the heading ("What happened"). The details block shows the code, so every line can be short.

| Code | What happened |
| --- | --- |
| `engine_gone` | The part of Clause Tracer that reads contracts stopped. Close the app and open it again. Your reviews are saved. |
| `timeout` | This took longer than expected. Nothing was lost. Click Try again. |
| `bad_url` | This link can't be opened from here. Only links that start with https or http open. |
| `unknown_method` | The window asked for something the app doesn't do. This is a fault in the app, not in your contract. |
| `bad_params` | The window sent a request in the wrong shape. This is a fault in the app, not in your contract. |
| `request_too_large` | That request was too large to send. Nothing was lost. |
| `paste_too_large` | This text is too long to paste in one go. Paste only the pages you want reviewed. |
| `review_running` | This review is running now. Wait for it to finish, or cancel it first. |
| `bad_fix` | That change doesn't fit this contract's text. Open the contract check again. |
| `not_ready_to_check` | This review isn't ready for that yet. Open it from Reviews. |
| `response_too_large` | The answer was too large to show. Nothing was lost. Click Try again. |
| any code not in this table | Something went wrong. Nothing was lost. |

Sources: the codes of `src/clause_tracer/cli/serve/errors.py`, `session.py` (`response_too_large`), `handlers_draft.py` (`bad_fix`), `handlers_user.py` and `handlers_write.py` (`not_ready_to_check`), and the shell's own refusals (`bad_url`, `unknown_method`, `bad_params`, `request_too_large`, `paste_too_large`, `timeout`, `engine_gone`; plan S12B-M1-T4 to T6, S12B-M3-T0).

## E. New review: files and pastes

These go with the "blocks" and "warns" rows of ux-copy 4.3.

| Case | Kind | Words |
| --- | --- | --- |
| Word file with imported content (`word_alt_chunk`) | blocks | This Word file pulls in content from another file, so it can't be read safely. Open it in Word, copy all the text into a new document, save it as .docx, then load that. Or paste the text. · [Paste text] [Choose another file] |
| Pasted text over the word limit | blocks | This text has 63,200 words. The limit is 50,000 words. Paste only the pages you want reviewed. |
| Pasted text too long to send (`paste_too_large`) | blocks | This text is too long to paste in one go. Paste only the pages you want reviewed. |
| PDF over 400,000 characters of text | blocks | This PDF has 520,000 characters of text. The limit is 400,000. Paste only the pages you want reviewed. |
| Over 50,000 hidden items | blocks | This file has 62,000 hidden items, such as hidden words and the places they are shown. The limit is 50,000. Choose another file, or paste the text. |
| PDF with form fields | warns (small line) | Page 3 has form fields with text in them. Clause Tracer reads that text as part of the contract. |
| PDF with comments or additions | warns (small line) | Page 3 has a comment, a text box, a stamp or a drawing. Clause Tracer reads their text as part of the contract. Check that page yourself. |

The numbers in the rows are examples; the page fills in the real ones from the error's context (`words`, `chars`, `hidden_items`, and the page from the warning).

Sources: `src/clause_tracer/ingest/limits.py` (50,000 words, 400,000 PDF characters, 50,000 hidden items), `_hidden_items.py` (what an item is), `ingest/README.md` (warnings `pdf_form_fields`, `pdf_annotations`), `_word_body.py` (`word_alt_chunk`), ux-copy 4.3 (the wording pattern "The limit is ...", "Paste only the pages you want reviewed").

## F. Privacy list refusals (privacy-check page)

| Code | Words |
| --- | --- |
| `keep_party` | Your party and the other party's name are replaced in every review, so they can't be left as they are. |
| `bad_row` | That row isn't in the list any more. The list is shown again. |
| `same_kind` | Two rows can only be joined when both are the same kind, for example two people. |
| `same_row` | Pick two different rows to join. |
| `split_one` | This row has one name only, so there is nothing to split. |
| `bad_variant` | That spelling isn't in this row any more. The list is shown again. |
| `confirm_stale` | The list changed while you were looking at it. Check it again, then start the review. |
| `party_needs_name` | Each party needs a name. Add the name the contract uses. |

Sources: the refusal codes of `update_draft` in `src/clause_tracer/cli/serve/handlers_draft.py` and the plan S12B-M4-T2. Check each against the code before approval: the strings above describe the behaviour the plan names, not a message the engine sends (the engine sends codes only).

## G. What the owner can say

- Approve all, or name a row to change.
- Decide A1 and A2 (yes or no each).
- After approval: the lead agent moves the rows into `docs/ux-copy.md` and `shell/pages/js/words.js` in one owner-approved commit, runs `scripts/copy_lint.py`, and ticks S12B-M3-T2.
