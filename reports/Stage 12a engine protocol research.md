# Stage 12a engine protocol research

19 Dec 2026. How proven programs run a child process that talks to a window over standard input and output, and what that means for the open questions of stage 12a. This is evidence, not a decision: the owner and the plan decide. Three researchers searched in general terms only, with no detail of this project. Their sources were fetched on 19 Dec 2026 unless a line says "snippet only". Two pywebview pages gave 404, so its facts come from the Debian copy of its docs (version 6.0) and must be checked again in Context7 before a task relies on them.

## What the sources show

### Framing, ids and the version check

- **JSON-RPC 2.0** ([spec](https://www.jsonrpc.org/specification)): a request has an `id`, a notification has none and gets no reply. Error codes are fixed: parse error -32700, invalid request -32600, method not found -32601.
- **LSP** ([spec 3.17](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/)) frames with a `Content-Length` header. It has no version field; it compares capabilities. A request before `initialize` gets error -32002.
- **MCP** ([lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)) sends `protocolVersion` in `initialize`. A server that does not know it answers with a version it knows, and the client should then disconnect. The word is "should", so some clients go on: test both sides.
- **Jupyter** ([messaging](https://jupyter-client.readthedocs.io/en/stable/messaging.html)): `protocol_version` is the string "X.Y.Z". A change of the first number breaks compatibility. Older versions sent a list, so a parser had to accept both.
- **Debug Adapter Protocol** ([spec](https://microsoft.github.io/debug-adapter-protocol/specification)): each message has `seq`, and a response has `request_seq`. No version handshake found beyond capabilities.

### Clean standard output

- MCP over stdio ([transports](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)): one message for each line, no newline inside it. The server must write nothing else to standard output. Logs go to standard error.
- Real fault: one logging library or one stray print gave parse errors and "Connection closed" ([Postman community thread](https://community.postman.com/t/mcp-server-stdout-pollution-causing-invalid-json-rpc-messages-in-claude-desktop/89753)). A blog ([eseospace](https://eseospace.com/blog/fix-mcp-stdout-logging-breaks-server/), not authoritative) says to start the server with no request and check that standard output is empty.
- No official project has a test for this. A third-party tool ([mcp-stdio-guard](https://github.com/1Utkarsh1/mcp-stdio-guard)) claims to find it; not checked.

### Cancel, end of input, one job at a time

- LSP ([cancel](https://microsoft.github.io/language-server-protocol/specifications/lsp/3.17/specification/)) and DAP ([cancel](https://microsoft.github.io/debug-adapter-protocol/specification)): a cancelled request still gets a response, with a cancel code (-32800 in LSP). The client does not show that error to the user.
- MCP: the client closes standard input, waits, then sends SIGTERM, then SIGKILL. The spec does not make the child exit on end of input, so the child must do it itself ([lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)).
- Jupyter runs control messages (shutdown, interrupt) on a separate thread, so a long job does not block them.
- No source states "one job at a time" as a protocol rule.

### Asking the user from the child

- The child does not read an answer from standard input. It sends a request with an id, and the window replies ([MCP elicitation](https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation); [Jupyter input_request](https://jupyter-client.readthedocs.io/en/stable/messaging.html), with `password: true` so the window hides the text). MCP forbids a password in its form mode; its secret path is a URL outside the client.
- Git helpers ([gitcredentials](https://git-scm.com/docs/gitcredentials)) pass `key=value` lines on standard input and answer on standard output. GnuPG's pinentry uses a protocol on standard input and output (snippet only, not checked).
- Secret handling in command-line tools: restic ([scripting](https://restic.readthedocs.io/en/latest/075_scripting.html)) and gocryptfs ([man page](https://dyn.manpages.debian.org/bullseye/gocryptfs/gocryptfs.1.en.html)) read the first line a program prints. The age batchpass plugin ([man page](https://man.archlinux.org/man/age-plugin-batchpass.1.en)) reads a file descriptor and warns about shell history. The shared rule: the secret goes by a pipe or descriptor, never by a command-line argument or an environment variable, and an empty value fails.

### The child and its window

- pywebview ([api docs, 6.0 copy](https://sources.debian.org/src/python-pywebview/6.0%2Bdfsg-1/docs/guide/api.md)): public methods of the `js_api` object become `window.pywebview.api.X`; names that start with `_` stay hidden. Wait for the `pywebviewready` event. Python pushes to the page with `window.evaluate_js`. No dedicated push API was found.
- Orphan protection: a Windows Job Object with kill-on-close ([Microsoft](https://devblogs.microsoft.com/oldnewthing/?p=2433)); on Linux `PR_SET_PDEATHSIG`, which fires when the parent thread, not the process, exits ([man7](https://man7.org/linux/man-pages/man2/pr_set_pdeathsig.2const.html)); and the end-of-input watchdog, which a grandchild holding the pipe can block ([CPython issue 26731](https://bugs.python.org/issue26731)). No source covers all three in one pywebview app.
- Closing: well-known apps separate "close the window" from "quit", and ask only when quitting would stop running work ([Mozilla bug 242850](https://bugzilla.mozilla.org/show_bug.cgi?id=242850)). The `beforeunload` text cannot be set by the page ([MDN](https://developer.mozilla.org/en-US/docs/Web/API/Window/beforeunload_event)). pywebview's close handler is reported not to work on some backends ([issue 1103](https://github.com/r0x0r/pywebview/issues/1103)). A scripted quit needs a way to skip the question.
- A lock left by a crash blocks the next start, so a lock must check a process id and not only that the file exists ([example](https://claudeissues.com/issue/94606-desktop-app-shows-process-already-open-elsewhere-and-quits-single-instance-lock)). The app's engine lock already works this way for the data folder; a second review is a different case.
- Settings, theme and text size: one JSON file in the user's data folder, read at start and written on change ([electron-store](https://github.com/sindresorhus/electron-store), Tauri's store). It is not a security boundary.

### Data kept on the computer

- **Retention.** No source shows a count of the items that a shorter period will delete, shown before the user confirms. Signal applies a changed timer to new messages only ([help](https://support.signal.org/hc/en-us/articles/360007320771-Set-and-manage-disappearing-messages)). Gmail keeps deleted mail 30 days in Trash ([help](https://support.google.com/mail/answer/7401)). One Bitwarden thread reports a purge that did not run ([thread](https://community.bitwarden.com/t/trash-ttl-not-working/14868)).
- **Customers.** Only vendor pages answered ([Clio](https://www.clio.com/features/contact-management/), [Firm Central](https://store.legal.thomsonreuters.com/law-products/solutions/firm-central/support/export-client-and-matter-information-from-firm-central)). Usual fields: name, role, contact, matter number, a free note. Caution from the same pages: a list of people spreads personal data, and an export carries every custom field.
- **Hand-fixed splits.** No product source. Design writing says to record each merge and split as an explicit operation, keep a map from old ids to new ones, and flag a weak re-match instead of guessing ([UpDoc](https://deanleigh.github.io/UpDoc/backend/stable-section-identity), [Sanity](https://www.sanity.io/docs/collaboration/sdk-anchor-inline-comments.md)).
- **Update check.** Obsidian has a manual "Check for updates" button and an option to turn the automatic check off ([help](https://obsidian.md/help/updates)). Users report that it still contacts other hosts ([forum](https://forum.obsidian.md/t/network-connections-network-traffic/12294), a user report). So test the network, not the setting.

## Where no source helps

- Wording for "another review is running", and for closing a window over a running job.
- A confirm screen with a count of items a shorter auto-delete period will remove.
- A test of clean standard output in any official project.
- One contract test suite run against a fake and a real engine over stdio. The shape that follows is the planner's own: one set of tests that takes an engine launcher; the fake launcher runs a scripted child; the real launcher runs the real engine.
- A passphrase for a vault when no password store exists, in a window-plus-child app. gpg-agent and 1Password CLI were not checked.

## Recommendations for the open questions of 12a

Each line gives the recommendation, the main alternative and the goal it serves. "Owner" means the question needs the owner (plans README, "Who answers a question").

| # | Question | Recommendation | Main alternative | Goal | Who |
| --- | --- | --- | --- | --- | --- |
| 1 | How serve mode gets the passphrase where there is no password store | The engine sends a request with an id; the window shows a dialog and replies once. The value is held in memory only and is never logged | The window writes the passphrase as the first line of standard input before the protocol starts | Spec 8, privacy | Owner |
| 2 | Party details, the private-mode "yes" and `key set` over the pipe | Party details are fields of `update_draft`. The private-mode off request carries `confirmed: true` after the window's own question. `set_key` carries the key and is never logged | A server request for each question, as for the passphrase | Spec 6.1 steps, ux-copy | Owner (words) |
| 3 | Does the protocol carry cost? | Drop `cost_usd` from the events in serve mode and keep tokens. The cap stays inside the engine | Keep `cost_usd` as in system design 6.1 and never show it | Owner's rule: no money figure in the app | Owner |
| 4 | A "Done when" for each of 12a, 12b and 12c | 12a: the contract suite passes against the fake and the real engine over stdio, with sending closed. 12b: the real window runs a review on the replay fake. 12c: the existing line, from the installer | One "Done when" for all of stage 12 | Plans README | Owner |
| 5 | Fixing a clause split by hand | Explicit operations on `update_draft`: join two clauses, split one at an offset. The first split stays unchanged (D1). Each operation is saved as a new raw record and replayed in order, as the privacy corrections are (`_save_correction`), and the records join the cache key of the split step. New ids follow the `ingest` rule; the privacy confirm becomes stale (`confirm_stale`). The owner chooses which operations the user gets and their words | A free edit of the clause text | Spec 4.3 | Owner (operations and words) |
| 6 | Which reviews count as affected when auto-delete is lowered | The count comes from the same function that deletes: `core.auto_delete.is_due` with the new number of days and no grace, over every review that is not Running (Spec 9: a running review waits). The number shown then equals the number deleted. The words exist already ([ux-copy 4.14](../docs/ux-copy.md), "Lower auto-delete", and `settings.html`). The three-day grace of `apply_auto_delete_setting` is the "in 3 days" of that text | Count Running reviews too | Spec 9 | Owner (brief) |
| 7 | Fields of a customer | Settled by the prototype: a name, and the count of linked playbooks. Deleting a customer unlinks its playbooks and keeps them (`customers.html`, [ux-copy](../docs/ux-copy.md)). The vendor pages are not used. Encrypted, never exported (Spec 4.1) | Add a note, contact or matter number | Spec 4.1, privacy | Settled |
| 8 | The refusal for a second start while one review runs | A new code `review_running` with the id of the running review; exit 2 in the command line | Queue the second review | Owner, 19 Dec 2026: one at a time | Owner (words) |
| 9 | Framing and version | One JSON object for each line, with `id` on requests, `request_id` on replies, and `protocol_version` as the string "1.0.0" on every message. A different first number fails at start. Every domain error keeps its string code of system design 6.4 (`engine_busy`, `review_not_found`). The JSON-RPC numbers are used only for framing faults: a parse error and an unknown request | `Content-Length` framing as in LSP | I13, simplicity | Planner |
| 10 | Clean standard output | At start, the engine keeps a copy of the real standard output for the protocol and points the usual standard output and standard error to the log. A test starts the engine with no request and fails on any byte on standard output | A convention only | Testing strategy 9 | Planner |
| 11 | Threads while a review runs | One review runs at a time, but the engine still answers other requests meanwhile: `list_reviews`, `get_review`, `set_label`, `set_note`, settings, `delete_review` of the running review (cancel first, Spec 6.3) and the auto-delete timer. Model: one worker thread for the run and one request thread for the rest. A local run on 19 Dec 2026 showed that a `sqlcipher3` connection refuses use from another thread (`ProgrammingError`) unless it is opened with `check_same_thread=False`. So the plan must pick: one connection for each thread (WAL is already on), or all store calls through one thread. A cancel names a review and still gets a reply. The engine exits at end of input | One thread and no control channel | ADR 0009, ADR 0006 | Planner, after a check in Context7 |
| 12 | The contract suite | One suite takes an engine launcher. The fake and the real engine run the same frames, ids, handshake, error, cancel and clean-output cases | Two separate suites | Testing strategy 9 | Planner |
| 13 | Real AI client in tests while sending is closed | `serve --stdio` accepts a switch that chooses the saved-replies or scripted client from a fixtures path. The switch can never choose a client that sends, and `sending_closed` stays in force. The same switch serves the packaged build in 12c, so the guard is on the switch and not on the build | A separate test-only command | Testing strategy 9 | Planner (privacy check by owner) |
| 14 | `--read-child` | The dispatch is built and tested unfrozen in 12a. The proof in the frozen build is in 12c | All in 12c | Plans README list | Planner |

## What to read next

The plan of 12a links this report under "Read first". The sources marked "snippet only" or "user report" must not carry a task without a check.
