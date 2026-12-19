# `cli/serve`

The engine of the desktop app: `clause-tracer serve --stdio` runs it as a child process. A window, or a test, sends one JSON object per line and gets replies and events back.

## The wire format

Every message is one UTF-8 JSON object on one line, written with `ensure_ascii=True`, `allow_nan=False` and no spaces after `,` and `:`. A line is at most `MAX_LINE_BYTES = 1_048_576` bytes. Every message holds `protocol_version` (a string, `"1.0.0"`) and `type`. The six types are:

| `type` | Sent by | Other keys | Meaning |
| --- | --- | --- | --- |
| `request` | window | `id` (string), `method` (string), `params` (object) | Ask the engine to do one thing |
| `response` | engine | `id`, `result` (object) | The one answer to a request |
| `error` | engine | `id` (the request id, or `null` when the line had none), `error` (object with `code` and `context`) | The one failure of a request, or a fault of the framing |
| `event` | engine | `event` (string), then the fields of the event | Progress of a run. Never answers a request |
| `ask` | engine | `id` (string), `ask` (string), `params` (object) | The engine needs one answer from the window |
| `answer` | window | `id` (the ask id), `result` (object) | The one answer to an ask |

Rules of the format:

- A request gets exactly one `response` or exactly one `error`, with its own `id`. Ids are strings the window chooses. An ask id starts with `a`, and the engine counts them from `a1`.
- `error.code` is a string for a failure of the work (the codes of system design 6.4, the refusal keys of `cli/refusals.py`, `review_running`, and `response_too_large` for a result over the line limit) and a negative number only for a fault of the framing: `-32700` the line is not JSON, `-32600` the line is not a message of this format (including a line longer than the limit and a wrong or missing `protocol_version`), `-32601` the method is unknown, `-32602` the params are wrong, `-32001` the first number of `protocol_version` differs from the engine's. `error.context` holds ids, counts and short codes only, never contract text, a name, a path or a passphrase (Spec 8.3).
- The first number of `protocol_version` is the compatibility number. The engine refuses any message whose first number differs, with `-32001` and `context` `{"engine": "1.0.0", "window": <their value>}`, and then the session ends with `ExitCode.USAGE`. The version is only in the envelope of each message; `hello` has no second copy of it in its params. The second and third numbers may differ.
- The first message the window sends is `hello`. Any other first message gets `-32600` with `context` `{"reason": "hello_first"}`.
- A request that changes data is safe to repeat (system design 6.1). Where a repeat could make a second item, the request carries the id of the item (`create_draft` carries `review_id`).
- A line the engine cannot read does not stop the engine. It sends one `error`, skips to the next line and goes on.
- The engine writes protocol lines only on standard output. Everything else goes to the log.

The requests:

| Method | Params | Result |
| --- | --- | --- |
| `hello` | `{"app_version"}` | `{"protocol_version", "app_version", "store"}` where `store` is `"ready"` or `"created"` |
| `list_reviews` | `{}` | `{"reviews": [one entry for each review]}` |
| `get_review` | `{"review_id"}` | `{"review": {...}}`, the stored data of one review |
| `restore_text` | `{"review_id", "texts": [string]}` | `{"texts": [string]}` with the real names back |
| `create_draft` | `{"review_id", "path", "playbook_id"?, "parties"?}` | `{"review_id", "status", "clauses", "items", "warnings"}` |
| `update_draft` | `{"review_id", ...}` | the same result as `create_draft` |
| `start_review`, `resume_review`, `rerun_review` | `{"review_id", ...}` | `{"started": true}` |
| `cancel` | `{"review_id"}` | `{"cancelling": true}` or `{"cancelling": false}` |
| `set_label`, `undo_label`, `set_note`, `mark_read` | `{"review_id", "position_id", ...}` | `{"status", "checked", "total"}` |
| `rewrite_clause` | `{"review_id", "clause_id", "instruction"?}` | `{"result": "saved", "suggestion"}`, `{"result": "not_allowed", "reason"}`, `{"result": "needs_confirmation", "count"}` |
| `discard_suggestion` | `{"review_id", "clause_id"}` | `{}` |
| `get_message` | `{"review_id", "tone"?}` | `{"message": {"text", "tone", "ticks", ...}}` |
| `edit_message` | `{"review_id", "text"}` | `{"message": {...}}` |
| `build_message` | `{"review_id", "to_name", "from_name", "tone", "ticks"}` | `{"message": {...}}` |
| `rewrite_message` | `{"review_id"}` | `{"result": "rewritten", "before", "after"}`, `{"result": "not_allowed", "reason"}`, `{"result": "failed"}`, `{"result": "needs_confirmation", "count"}` |
| `build_report` | `{"review_id", "output", "force", "include_notes", "format"}` | `{"path", "notices"}` |
| `delete_review` | `{"review_id"}` | `{"deleted": 0 or 1}`; a run of that review is cancelled first |
| `delete_all` | `{}` | `{"deleted": count}`; a run is cancelled first, and the log is opened again |
| `list_playbooks` | `{}` | `{"playbooks": [{"id", "name", "side", "starter", "customer_id", "positions"}]}` |
| `get_playbook` | `{"playbook_id"}` | `{"file": text}`, the text of a playbook file |
| `save_playbook` | `{"playbook_id", "file"}` | the summary entry; the starter is refused |
| `delete_playbook` | `{"playbook_id"}` | `{}`; the starter is refused, a missing one is not an error |
| `import_playbook` | `{"path"}` | the summary entry of the playbook read and saved |
| `export_playbook` | `{"playbook_id", "path"}` | `{"path"}`; an existing file is `report_exists` |
| `check_playbook` | `{"file"}` | `{"problems": [{"position_id", "code"}]}`, with nothing saved |
| `list_customers` | `{}` | `{"customers": [{"id", "name", "playbooks"}]}` |
| `save_customer` | `{"name", "customer_id"?}` | the customer entry; no id makes one |
| `delete_customer` | `{"customer_id"}` | `{"unlinked": count}` |
| `link_playbook` | `{"playbook_id", "customer_id"}` | the playbook entry; `customer_id` may be null |
| `get_settings` | `{}` | `{"settings": {...}}`, every field of `Settings` |
| `set_settings` | any of the settings | `{"settings", "applies_now", "applies_at_restart"}`, and `deleted` when `auto_delete_days` is set |
| `auto_delete_preview` | `{"days"}` | `{"days", "would_delete"}`, counted with the grace |
| `set_key` | `{"key"}` | `{"saved": true}`; a rejected or empty key is refused and not saved |
| `check_key` | `{}` | `{"has_key", "accepted"}`; `accepted` is null with no key or no check |

`needs_confirmation` means that a new personal item is in the instruction or the new wording. The engine saves nothing and cannot confirm the item yet: no item text is returned, because it may be a real name.

The events carry no money field of any kind:

| `event` | Fields |
| --- | --- |
| `step_started` | `review_id`, `step`, `index`, `total` |
| `call_finished` | `review_id`, `step`, `attempt`, `input_tokens`, `cached_input_tokens`, `output_tokens` |
| `step_finished` | `review_id`, `step`, `index`, `total`, `from_store` |
| `review_ready` | `review_id` |
| `review_interrupted` | `review_id`, `code`, `step`, `index` |
| `review_failed` | `review_id`, `code`, `step`, `index` |
| `auto_deleted` | `count`; sent when the hourly timer deleted something |

The asks: `passphrase` (params `{}`, answer `{"passphrase": string}`), `new_passphrase` (params `{}`, answer `{"first": string, "second": string}`), `yes_no` (params `{"text": string}`, answer `{"yes": boolean}`).

The plan stays the source of the format until stage 12a closes: [the stage 12a plan](../../../../docs/plans/stage-12a-engine-protocol.md), part 3.

## Modules

| File | Input | Output |
| --- | --- | --- |
| `command.py` | The command environment, or none. | `serve(env)` takes over the streams, runs one `Session` and returns its exit code. |
| `session.py` | The binary reader, a `Channel` and the method table. | `Session.run(reader)` returns an exit code. It starts the reader thread, opens the engine after `hello`, and answers one request at a time. `Context` holds the engine, the env, the channel and the session. |
| `methods.py` | A method name and a `Context`. | `METHODS` maps a method name to its handler. |
| `params.py` | The params of one request. | `need_str`, `need_review_id`, `optional_str` and `optional_int` give one value, or raise `Fault` with `-32602` and the field. |
| `handlers_read.py` | A `Context` and its params. | `list_reviews`, `get_review` and `restore_text`. |
| `handlers_draft.py` | A `Context` and its params. | `create_draft` and `update_draft`: the row, the raw records and the Draft steps. |
| `handlers_run.py` | A `Context` and its params. | `start_review`, `resume_review` and `rerun_review`: one run on the run thread. |
| `handlers_user.py` | A `Context` and its params. | `set_label`, `undo_label`, `set_note` and `mark_read`; `settle_status(engine, env, review_id)` moves a review between Ready to check and Done by the Done rule. |
| `handlers_data.py` | A `Context` and its params. | `delete_review`, `delete_all`, the playbook, customer, settings and key requests, and `auto_delete_preview`. |
| `handlers_write.py` | A `Context` and its params. | `rewrite_clause`, `discard_suggestion`, `get_message`, `edit_message`, `build_message`, `rewrite_message` and `build_report`. |
| `runs.py` | A review id and the error that ended a run. | `RUN_JOIN_SECONDS` and `failed_event(review_id, error)`, with no step and no money. |
| `wire.py` | One line of bytes, or one message. | `parse_line(line)` gives a `Request` or an `Answer`, or raises `Fault` with a framing code and a short context. `encode_line(message)` gives one sorted-key ASCII JSON line and a newline. |
| `errors.py` | An exception. | `error_body(error)` gives `{"code", "context"}` for the window. `ServeRefusal` is a refusal only the window can meet, and `ReviewRunning` is the second run of a review. |
| `events_out.py` | One engine `Event`. | `serve_event(event)` gives its protocol message, with no `cost_usd`, `known_usd` or `unpriced_calls`. `has_money_key(value)` is true when a dict or list, at any depth, holds one of `MONEY_KEYS`. |
| `streams.py` | The process streams. | `take_over_streams()` saves the real reader and writer in a `Protocol` and sends every other output to the null device. `read_line(reader)` reads one line, or `None` at the end, and drops the rest of a line over the limit. |
| `channel.py` | The binary writer. | `Channel` writes whole lines under one lock, sends responses, errors and events, and asks the window one question with `ask`. `deliver(answer)` gives the one answer, or returns false for an unknown id. `close()` wakes every waiting ask. It never logs an ask's result. |
| `threads.py` | A base `Engine` and a `CliEnv`. | `thread_engine(base, env)` is a context manager that opens one database connection for this thread, builds its store, secrets and run deps, and closes it at the end. |

The tests in `tests/` are the unit tests of these modules. The contract suite for the fake and the real engine is in `tests/protocol/` at the repo root.
