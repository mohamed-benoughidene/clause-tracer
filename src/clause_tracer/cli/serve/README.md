# `cli/serve`

The engine of the desktop app: `clause-tracer serve --stdio` runs it as a child process. A window, or a test, sends one JSON object per line and gets replies and events back.

## The wire format

The format, the requests, the events and the asks are in [system design 6.1](../../../../docs/system-design.md#61-the-engine-protocol).

## Modules

| File | Input | Output |
| --- | --- | --- |
| `command.py` | The command environment, or none. | `serve(env)` takes over the streams, runs one `Session` and returns its exit code. |
| `session.py` | The binary reader, a `Channel` and the method table. | `Session.run(reader)` returns an exit code. It starts the reader thread, opens the engine after `hello`, and answers one request at a time. `Context` holds the engine, the env, the channel and the session. |
| `methods.py` | A method name and a `Context`. | `METHODS` maps a method name to its handler. |
| `params.py` | The params of one request. | `need_str`, `need_review_id`, `optional_str` and `optional_int` give one value, or raise `Fault` with `-32602` and the field. |
| `handlers_read.py` | A `Context` and its params. | `list_reviews`, `get_review` and `restore_text`. In `get_review`, `derived` has one key for each finished step. `read` comes without `glyphs` and `char_map`, `split` without `sentences`, and `group` whole, because the pages read them. Every other step is `{}`: a page only asks if it is finished. So the answer does not grow while a review runs, and a long contract fits in one message. For a Draft, `draft.parties` is the party card: `source` is `saved` when the user saved parties, with the saved pick, and `contract` when they are those that the opening lines name. Each one has `name`, `address`, `yours`, `role` (as the contract names it, or `null`), `name_found` and `address_found`, true for a value that the opening lines give; the list is empty when the finder is not sure. For a Draft, `get_review` first runs the Draft steps when a saved change is newer than the privacy list, which is so after a crash. |
| `handlers_view.py` | A `Context` and its params. | `get_review_view`: the labels, panel texts, law line, groups and counts that the review screen shows. |
| `handlers_draft.py` | A `Context` and its params. | `create_draft` and `update_draft`: the row, the raw records and the Draft steps. `create_draft` reads one file path or one pasted text. `start_over` makes a new Draft from the stored file of a review, which does not change. A `confirm` is refused with `confirm_stale` when the list that the steps make now is not the list that was shown. |
| `handlers_run.py` | A `Context` and its params. | `start_review`, `resume_review` and `rerun_review`: one run on the run thread. `set_private_mode`: the mode of a Draft or an interrupted review, with no run and no question. |
| `handlers_user.py` | A `Context` and its params. | `set_label`, `undo_label`, `set_note`, `mark_read`, `rename_review`, `keep_review`, `mark_warning_read` and `open_practice_review`; `settle_status(engine, env, review_id)` moves a review between Ready to check and Done by the Done rule. |
| `handlers_data.py` | A `Context` and its params. | `delete_review`, `delete_all`, `delete_everything` (after it the session ends), `remove_key`, the playbook, customer, settings and key requests, `auto_delete_preview`, and `get_auto_deleted` with `dismiss_auto_deleted` for the notice of Home. `save_playbook` keeps the customer link of a stored playbook, because a playbook file holds no customer. |
| `handlers_write.py` | A `Context` and its params. | `rewrite_clause`, `edit_suggestion`, `use_suggestion`, `discard_suggestion`, `write_new_clause`, `edit_new_clause`, `use_new_clause`, `discard_new_clause`, `get_message`, `edit_message`, `build_message`, `rewrite_message` and `build_report`; the three message results also carry `rebuilt` and the `items` that can be ticked. A saved message whose labels changed is returned as it was, with `rebuilt` true and nothing saved, until a call gives a choice (a tone, ticks or names) or the user regenerates it; `edit_message` keeps that text and its `rebuilt` is true. `rewrite_message` saves nothing: the rewritten message is kept in the session until `edit_message` sends that same text, which then saves it as the AI's wording. `rewrite_clause` and `edit_suggestion` save nothing either: the checked suggestion is kept in the session until `use_suggestion`. |
| `runs.py` | A review id and the error that ended a run. | `RUN_JOIN_SECONDS` and `failed_event(review_id, error)`, with no step and no money. |
| `wire.py` | One line of bytes, or one message. | `parse_line(line)` gives a `Request` or an `Answer`, or raises `Fault` with a framing code and a short context. `encode_line(message)` gives one sorted-key ASCII JSON line and a newline. |
| `errors.py` | An exception. | `error_body(error)` gives `{"code", "context"}` for the window. `ServeRefusal` is a refusal only the window can meet, and `ReviewRunning` is the second run of a review. |
| `events_out.py` | One engine `Event`. | `serve_event(event)` gives its protocol message, with no `cost_usd`, `known_usd` or `unpriced_calls`. `has_money_key(value)` is true when a dict or list, at any depth, holds one of `MONEY_FIELDS` (defined once, in `events.py`). |
| `streams.py` | The process streams. | `take_over_streams()` saves the real reader and writer in a `Protocol` and sends every other output to the null device. `read_line(reader)` reads one line, or `None` at the end, and drops the rest of a line over the limit. |
| `channel.py` | The binary writer. | `Channel` writes whole lines under one lock, sends responses, errors and events, and asks the window one question with `ask`. `deliver(answer)` gives the one answer, or returns false for an unknown id. `close()` wakes every waiting ask. It never logs an ask's result. |
| `threads.py` | A base `Engine` and a `CliEnv`. | `thread_engine(base, env)` is a context manager that opens one database connection for this thread, builds its store, secrets and run deps, and closes it at the end. |

The tests in `tests/` are the unit tests of these modules. The contract suite for the fake and the real engine is in `tests/protocol/` at the repo root.
