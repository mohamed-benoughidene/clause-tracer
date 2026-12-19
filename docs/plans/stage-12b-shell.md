# Stage 12b plan: the shell (`shell/`)

| | |
| --- | --- |
| Stage | 12b, the shell: the pywebview window, the live pages and the real-window proof |
| Status | Accepted |
| Branch | `feat/shell-mN-short-name`, one branch for each milestone (see [the README](README.md), "Branches and pull requests") |
| Accepted on | 19 Dec 2026 (owner, in words: "Yes, accept plan"; the review fixes of that day follow in part 8) |
| Stage outline | [System design section 15.12](../system-design.md#1512-stage-12-the-engine-protocol-the-shell-and-packaging) |

## 1. Goal

A real window opens, starts `serve --stdio` as its engine, and runs a whole review on saved replies: key, draft, privacy check, run, labels, output. Every screen of the prototype that the review needs is live: its words and its data come from the engine, and a test shows each state. Real sending stays closed.

## 2. Scope

### Builds

- **A new top-level folder `shell/`** (ADR 0004). It holds the Python package `clause_tracer_shell` (the engine client, the bridge facade, the navigation guard, the window and the life cycle), the live pages in `shell/pages/`, and the page tests.
- **The engine client:** starts `serve --stdio`, speaks the wire format of [system design 6.1](../system-design.md#61-the-engine-protocol), sends `hello`, answers the passphrase asks, and queues events.
- **The bridge:** one small `js_api` facade with an allow-list of the engine requests, and the shell-only calls (`pick_file`, `save_file`, `open_link`, `next_events`, `event_position`, `app_info`, and `answer_ask` from M8). Pages get all data through it.
- **The live pages:** the pages of the prototype that a review needs, copied into `shell/pages/`, bound to engine data with a small binding layer (`live.js`) that sets text with `textContent` only.
- **The window:** pywebview with a `file://` address, the built-in server off, the page policy of system design 3.2, a navigation guard, start-up waits for `shown` and `loaded`, the close rules of the owner's 19 Dec 2026 decision, and an engine that dies with the window.
- **Tests:** a page suite (Playwright for Python, with a fake `window.pywebview.api`), an inert-text test, a navigation-guard test, a no-port test, a process life-cycle test, and one real-window smoke test that runs a review on saved replies under a virtual display.
- **The words:** the owner's table for the four protocol-only codes and the other open words (owner tasks).

### Leaves to later stages

- **12c:** PyInstaller, the installers, the `.deb`, the licences page, the uninstall flow, how CI drives the Windows window, the release chain (owner, 19 Dec 2026; Windows driving, uninstall and licences moved to 12c on 19 Dec 2026).
- **Page pictures:** 12b shows the contract as text sheets, as the prototype does. Pictures of the original PDF pages are a later change (owner, 19 Dec 2026).
- **Sending:** stays closed. The window runs only on saved replies (`--saved-replies`), and no option gives a client that sends.
- **The compact menu for text at 150% and 200%, and a new review layout:** the prototype is built as it is (owner, 19 Dec 2026).

## 3. Read first

- [Spec section 14](../spec.md) (the screens and states), 4.3 (links), 6.3 (statuses), 8.4 (untrusted content)
- [System design 3.2 (the shell), 6.1 (the engine protocol), 6.4, 9.3, 15.12](../system-design.md)
- [Testing strategy section 9](../testing-strategy.md#9-the-shell-the-pages-and-the-installers), sections 8 and 12
- [ADR 0009 and its amendments](../adr/0009-desktop-shell-protocol-and-packaging.md), [ADR 0004](../adr/0004-code-layout.md), [ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md)
- [The 12a plan, parts 9 and 10](stage-12a-engine-protocol.md#9-notes-for-the-next-stage), and the [`cli/serve` README](../../src/clause_tracer/cli/serve/README.md)
- [The prototype README](../../prototype/README.md), [design system](../design-system.md), [UX copy](../ux-copy.md)
- [Constitution](../../Constitution.md): S1, S3, D4, T11, T13, I13 and the side-effect rules

### Decisions used by milestone 1

| Decision | Who decided | Where it is recorded |
| --- | --- | --- |
| pywebview, `file://` pages, no local server, `ALLOW_FILE_URLS` off, wait for `shown` and `loaded` | Owner, 12 and 13 Nov 2026 | ADR 0009 amendments |
| One review runs at a time; a tab close keeps the run; only Cancel or closing the app stops it | Owner, 19 Dec 2026 | System design 15.12 |
| 12b shows text sheets, not page pictures; Windows driving, uninstall and licences go to 12c; the prototype is built as it is | Owner, 19 Dec 2026 | This plan, part 2 |
| Pages get events by polling: the page calls `next_events(after)`, which waits up to 25 seconds, over numbered events kept in a buffer of 2,000, so a page change loses none. No `evaluate_js` | Planner | Question 3 |
| Theme and text size are the engine's settings (`get_settings`, `set_settings`); `window.name` carries them from page to page, as `app.js` already does | Planner | Question 4 |

## 4. Checks before starting

- [ ] The 12a plan status is Done and `tests/protocol` passes: `.venv/bin/uv run pytest tests/protocol -q`.
- [ ] The facts of pywebview 6.2.1 were read in Context7 on 19 Dec 2026 and hold: `webview.create_window(title, url, js_api=...)` exposes the public methods of the `js_api` object as `window.pywebview.api.NAME`, and names that start with `_` are hidden; `window.events.shown`, `loaded`, `before_load` and `closing` exist, and `closing` and `before_load` are blocking; `webview.start(http_server=False, private_mode=True, debug=False)`; `webview.settings` holds `ALLOW_DOWNLOADS`, `ALLOW_FILE_URLS` and `OPEN_EXTERNAL_LINKS_IN_BROWSER`; `evaluate_js` uses `eval`. If the pinned version differs, stop.
- [ ] `uv pip install --dry-run pywebview playwright` on 19 Dec 2026 resolved `pywebview==6.2.1` and `playwright==1.66.1`. Both are used with these pins.
- [ ] The pytest option `--disable-socket` (in `pyproject.toml`) does not stop Playwright, which talks to its browser over pipes. Run the first page test (S12B-M2-T4). If it fails with a socket error, stop and ask (question 8).
- [ ] pywebview loads the start page from a `file://` address while `ALLOW_FILE_URLS` is false (ADR 0009 keeps the setting off). This is checked the first time the window opens (S12B-M8-T4). If the page does not load, stop and ask the owner.
- [ ] `pywebview` is BSD-3-Clause (ADR 0009, 12 Nov 2026). `scripts/check_licences.py` is told about the new group in S12B-M1-T1.

## 5. Milestones and tasks

Eight milestones, not the two to six that [the README](README.md) asks for. The shell has many screens, and one milestone for each group of screens keeps each pull request reviewable (question 1). All eight milestones are written in full (owner, 19 Dec 2026). The tasks of M5 to M8 were written from the real shapes of the engine's answers (read on 19 Dec 2026); the implementer re-checks any shape that a recorded fixture (S12B-M3-T1) shows differently and stops to ask if one differs.

### M1: the engine client and the bridge, with no window

You can see it work in tests: a Python object starts the fake engine and the real engine over pipes, says `hello`, runs a request, receives events and answers the passphrase ask. The bridge refuses a method that is not on its list.

- [ ] **S12B-M1-T1: the `shell/` folder, the tooling and the new dependencies**
  - **Build:** Create `shell/clause_tracer_shell/__init__.py` (one line, `__all__: list[str] = []`), `shell/clause_tracer_shell/py.typed`, `shell/README.md` and `shell/clause_tracer_shell/README.md` (shapes, one table row for each file as tasks add them). In `pyproject.toml`: add `shell` to `[tool.ruff] src`; add `"shell"` to `[tool.mypy] files`; add `"shell"` to `testpaths`; add `"shell/clause_tracer_shell"` to `[tool.hatch.build.targets.wheel] packages`; add `"shell"` to `[tool.coverage.run] source` as `"clause_tracer_shell"`; add the dependency group `shell = ["pywebview==6.2.1"]`; add `"playwright==1.66.1"` to the `dev` group; add the markers `pages: runs a page in a browser (S12B-M2)` and `window: opens the real window; run only with -m window (S12B-M8)`; extend `addopts` `-m` to `"not timing and not real_keyring and not real_model and not window"`. In `scripts/check_licences.py`, add `pywebview` to the checked groups the way the other runtime groups are listed, and in `scripts/check.sh` add `run coverage report --include='shell/clause_tracer_shell/*' --fail-under=70` after the `cli` line. In `.github/workflows/check.yml`, after the Linux install step, add the step `run: .venv/bin/uv run playwright install --with-deps chromium webkit` (Linux only).
  - **Files:** as above, and `tests/test_architecture.py` is not changed.
  - **Tests first:** `shell/clause_tracer_shell/tests/test_package.py`: `test_package_imports` (`import clause_tracer_shell` works); `test_package_is_typed` (`py.typed` exists).
  - **Done when:** `.venv/bin/uv sync --group shell` succeeds; `.venv/bin/uv run pytest shell -q` shows 2 passed; `.venv/bin/uv run mypy` and `ruff check` are clean; `uv.lock` is committed.
  - **Rules:** Constitution S1, S3; ADR 0004; AGENTS.md ("commit `uv.lock` with any dependency change").
  - **Depends on:** None

- [ ] **S12B-M1-T2: the import test for the shell**
  - **Build:** No change to `[tool.importlinter]` (owner, 19 Dec 2026: the contracts stay as they are). The separation is kept by one test. `shell/clause_tracer_shell/tests/test_imports.py` has `ALLOWED_TEST_FILES: Final = frozenset({"test_wire.py", "test_allowed.py", "real_engine.py", "test_real_engine.py"})`, the only files that may import `clause_tracer`.
  - **Files:** `shell/clause_tracer_shell/tests/test_imports.py`.
  - **Tests first:** `test_shell_code_does_not_import_the_engine` (parse every `.py` file under `shell/clause_tracer_shell` with `ast`; for a file not under `tests/`, assert that no `import` or `from` names `clause_tracer` or starts with `clause_tracer.`); `test_only_listed_test_files_import_the_engine` (for a file under `tests/`, the same check, except for the names in `ALLOWED_TEST_FILES`); `test_the_allow_list_has_no_stale_name` (every name in `ALLOWED_TEST_FILES` is a file that exists and imports the engine).
  - **Done when:** `.venv/bin/uv run pytest shell/clause_tracer_shell/tests/test_imports.py -q` shows 3 passed.
  - **Rules:** ADR 0009 ("the shell and the engine share only the protocol"), Constitution S1.
  - **Depends on:** S12B-M1-T1

- [ ] **S12B-M1-T3: the wire constants and `encode`/`parse`**
  - **Build:** `shell/clause_tracer_shell/wire.py`. Constants: `PROTOCOL_VERSION: Final = "1.0.0"`, `MAX_LINE_BYTES: Final = 1_048_576`. `def encode_request(request_id: str, method: str, params: Mapping[str, object]) -> bytes`: one UTF-8 line of `json.dumps` with `sort_keys=True`, `ensure_ascii=True`, `allow_nan=False`, `separators=(",", ":")` and a final `\n`, holding `protocol_version`, `type` `"request"`, `id`, `method`, `params`; raises `ValueError("line too long")` over the limit. `def encode_answer(ask_id: str, result: Mapping[str, object]) -> bytes` the same for `type` `"answer"` with `id` and `result`. `@dataclass(frozen=True, slots=True) class Incoming` with `kind: Literal["response","error","event","ask"]` and `body: Mapping[str, object]`. `def parse_incoming(line: bytes) -> Incoming`: `json.loads`; raises `ProtocolFault("not_json")` when it is not a JSON object, `ProtocolFault("bad_type")` when `type` is not one of the four, and `ProtocolFault("bad_version")` when the first number of `protocol_version` is not `1`. `class ProtocolFault(Exception)` holds `reason: str`.
  - **Files:** `shell/clause_tracer_shell/wire.py`, `shell/clause_tracer_shell/tests/test_wire.py`.
  - **Tests first:** `test_request_line_is_sorted_ascii` (a request with `"é"` has `é` in the line); `test_request_ends_with_newline`; `test_long_request_raises` (a param of 1,100,000 characters raises `ValueError`); `test_parse_response` (a response line gives kind `response`); `test_parse_each_kind` (error, event, ask); `test_not_json_is_a_fault`; `test_unknown_type_is_a_fault`; `test_version_two_is_a_fault`; `test_version_one_point_nine_is_accepted`; and **the contract test** `test_constants_equal_the_engine` (imports `clause_tracer.cli.serve.wire` and checks `PROTOCOL_VERSION` and `MAX_LINE_BYTES` are equal; `test_wire.py` is in `ALLOWED_TEST_FILES`).
  - **Done when:** `.venv/bin/uv run pytest shell/clause_tracer_shell/tests/test_wire.py -q` passes.
  - **Rules:** System design 6.1, I13, D4.
  - **Depends on:** S12B-M1-T2

- [ ] **S12B-M1-T4: `EngineClient`**
  - **Build:** `shell/clause_tracer_shell/client.py`. `class EngineError(Exception)` with `code: str | int` and `context: Mapping[str, object]`. `class EngineClient` with `__init__(self, command: Sequence[str], env: Mapping[str, str] | None = None, on_ask: Callable[[str, Mapping[str, object]], Mapping[str, object]] | None = None) -> None`; `start(self, app_version: str) -> Mapping[str, object]` (runs `subprocess.Popen(command, stdin=PIPE, stdout=PIPE, stderr=DEVNULL, env=env)` with no shell, starts one reader thread, sends `hello`, returns the result; raises `EngineError` on an error reply, and `EngineError(-32001, ...)` when the engine refuses the version); `call(self, method: str, params: Mapping[str, object], timeout: float = 120.0) -> Mapping[str, object]` (one request, ids `c1`, `c2`, ... counted in order; returns `result`; raises `EngineError(code, context)` on an `error`; raises `EngineError("engine_gone", {})` when the engine has ended; raises `EngineError("timeout", {"method": method})` on a timeout); `events_after(self, after: int, timeout: float) -> tuple[list[Mapping[str, object]], int]` (every event gets a number `seq`, counted from 1 in the order it arrives; the client keeps the last 2,000 events in a buffer; the call waits up to `timeout` for an event with `seq > after`, then returns every buffered event with `seq > after`, each as a copy with the key `seq` added, and the highest `seq` seen; a timeout gives `([], after)`; when `after` is older than the buffer, it returns what the buffer holds), `position(self) -> int` (the highest `seq` so far; `0` at the start); `close(self, grace: float = 10.0) -> int` (closes stdin, waits `grace` seconds, then `terminate()`, then `kill()` after 5 more; returns the exit code); property `alive: bool`. The reader thread reads lines with `readline()` (never `select`; Windows), puts `event` messages in the buffer (a `collections.deque(maxlen=2000)` under a `threading.Condition`), hands `response` and `error` to the waiting call by id, and answers an `ask` by calling `on_ask` on the reader thread and writing `encode_answer`. An engine that ends puts one event `{"event": "engine_gone"}` in the buffer and wakes every waiting call.
  - **Files:** `shell/clause_tracer_shell/client.py`, `shell/clause_tracer_shell/tests/test_client.py`, `shell/clause_tracer_shell/tests/engines.py` (a helper that starts the fake engine: `def fake_engine_command() -> list[str]` returns `[sys.executable, "-m", "clause_tracer_shell.tests.fake_stdio"]`) and `shell/clause_tracer_shell/tests/fake_stdio.py` (a 60-line stand-in engine written for the shell tests: reads lines, answers `hello` with `{"protocol_version":"1.0.0","app_version":"t","store":"ready"}`, `list_reviews` with `{"reviews":[]}`, `get_settings` with `{"settings":{"theme":"system","text_size":"100"}}`, `ping_event` with one `event` line then a response, `ask_me` with an `ask` of `passphrase` and a response that echoes the answer, `die` by `os._exit(3)`, and any other method with an `error` of `-32601`).
  - **Tests first:** `test_start_sends_hello_first`; `test_call_returns_result`; `test_error_raises_engine_error` (unknown method raises with code `-32601`); `test_ids_count_in_order`; `test_events_have_numbers` (`ping_event` twice gives `seq` 1 and 2); `test_events_after_skips_seen` (`events_after(1, 5)` after two events gives only the second, and the highest `seq` 2); `test_events_after_waits_and_returns_all` (`ping_event` then `events_after(0, 5)` gives one event); `test_events_timeout_returns_the_same_position` (`events_after(0, 0.2)` gives `([], 0)`); `test_a_second_reader_sees_the_same_events` (two calls with `after` 0 both get the event: nothing is taken away); `test_old_position_gets_the_buffer` (2,100 events, `after` 0 gives the last 2,000); `test_position_is_zero_at_start`; `test_ask_is_answered` (`ask_me` with `on_ask` returning `{"passphrase":"x"}` echoes `x`); `test_engine_death_wakes_a_call` (`die` raises `EngineError("engine_gone")`); `test_close_ends_the_process` (exit code returned, `alive` false); `test_two_calls_from_two_threads` (ten calls from two threads all get their own result).
  - **Done when:** `.venv/bin/uv run pytest shell/clause_tracer_shell/tests/test_client.py -q` passes, and runs the same on the Windows CI job (no `select`).
  - **Rules:** ADR 0009 (child, stdin end-of-file, terminate after a timeout), system design 6.1, the Windows trap of the 12a plan (reader thread and queue).
  - **Depends on:** S12B-M1-T3

- [ ] **S12B-M1-T5: the allow-list**
  - **Build:** `shell/clause_tracer_shell/allowed.py`. `ALLOWED: Final[Mapping[str, tuple[frozenset[str], frozenset[str]]]]`, each method with its required keys and its optional keys, exactly:

    | Method | Required | Optional |
    | --- | --- | --- |
    | `list_reviews`, `delete_all`, `list_playbooks`, `list_customers`, `get_settings`, `check_key` | none | none |
    | `get_review`, `get_review_view`, `start_review`, `resume_review`, `delete_review` | `review_id` | none |
    | `rerun_review` | `review_id` | `parties` |
    | `restore_text` | `review_id`, `texts` | none |
    | `create_draft` | `review_id`, `path` | `playbook_id`, `parties` |
    | `update_draft` | `review_id` | `playbook_id`, `private_mode`, `parties`, `clause_fixes`, `privacy_changes`, `confirm` |
    | `cancel` | `review_id` | none |
    | `set_label` | `review_id`, `position_id`, `decision` | `your_label` |
    | `undo_label` | `review_id`, `position_id` | none |
    | `set_note` | `review_id`, `position_id`, `note` | none |
    | `mark_read` | `review_id`, `position_id`, `read` | none |
    | `rewrite_clause` | `review_id`, `clause_id` | `instruction` |
    | `discard_suggestion` | `review_id`, `clause_id` | none |
    | `get_message` | `review_id` | `tone` |
    | `edit_message` | `review_id`, `text` | none |
    | `build_message` | `review_id` | `to_name`, `from_name`, `tone`, `ticks` |
    | `rewrite_message` | `review_id` | none |
    | `build_report` | `review_id`, `output`, `format` | `force`, `include_notes` |
    | `get_playbook`, `delete_playbook` | `playbook_id` | none |
    | `save_playbook` | `playbook_id`, `file` | none |
    | `import_playbook` | `path` | none |
    | `export_playbook` | `playbook_id`, `path` | none |
    | `check_playbook` | `file` | none |
    | `save_customer` | `name` | `customer_id` |
    | `delete_customer` | `customer_id` | none |
    | `link_playbook` | `playbook_id`, `customer_id` | none |
    | `set_settings` | none | `theme`, `text_size`, `notify_when_done`, `private_mode_default`, `auto_delete_days`, `data_dir`, `log_level`, `default_model`, `step_models`, `send_why_notes` |
    | `auto_delete_preview` | `days` | none |
    | `set_key` | `key` | none |

    `hello` is not on the list: the client sends it. `def check_call(method: str, params: object) -> None` raises `BridgeRefusal("unknown_method", {"method": method})` when the method is not a key; `BridgeRefusal("bad_params", {"field": name})` when `params` is not a dict, a required key is missing, or a key is neither required nor optional. `class BridgeRefusal(Exception)` has `code: str` and `context: Mapping[str, object]`.
  - **Files:** `shell/clause_tracer_shell/allowed.py`, `shell/clause_tracer_shell/tests/test_allowed.py`.
  - **Tests first:** `test_unknown_method_refused` (`"delete_everything"`); `test_hello_is_not_allowed`; `test_missing_required_key`; `test_extra_key_refused`; `test_params_must_be_a_dict` (a list); `test_every_method_accepts_its_full_key_set` (for each row, `check_call(method, {every required and optional key: 0})` does not raise); `test_allowed_methods_exist_in_the_engine` (a contract test; `test_allowed.py` is in `ALLOWED_TEST_FILES`: every method in `ALLOWED` is a key of `clause_tracer.cli.serve.methods.METHODS`, and every key of `METHODS` except `hello` is in `ALLOWED`).
  - **Done when:** the test file passes. The last test fails if the engine gains a request that the shell does not list.
  - **Rules:** System design 3.2 ("the facade checks its inputs"), D4.
  - **Depends on:** S12B-M1-T3

- [ ] **S12B-M1-T6: the `Api` facade**
  - **Build:** `shell/clause_tracer_shell/api.py`. `class Api` with `__init__(self, client: EngineClient, dialogs: Dialogs, opener: Opener) -> None`, where `Dialogs` is a `Protocol` with `pick_file(self) -> str | None` and `save_file(self, suggested: str) -> str | None`, and `Opener` is a `Protocol` with `open_url(self, url: str) -> None`. Public methods (these are the only ones; every helper starts with `_`):
    - `call(self, method: str, params: dict) -> dict`: runs `check_call`, then `client.call`; returns `{"ok": True, "result": result}`, or `{"ok": False, "error": {"code": code, "context": context}}` for `BridgeRefusal` and for `EngineError`. It never raises to the page and never returns a Python traceback.
    - `next_events(self, after: int) -> dict`: returns `{"events": [...], "last": n}` from `client.events_after(after, 25.0)`; an `after` that is not an integer from 0 to 2,000,000,000 gives `{"events": [], "last": 0}`. `event_position(self) -> int`: `client.position()`.
    - `pick_file(self) -> str | None`: `dialogs.pick_file()`.
    - `save_file(self, suggested: str) -> str | None`: `dialogs.save_file(suggested)`.
    - `open_link(self, url: str) -> dict`: allows only a URL that starts with `https://` or `http://`, has a non-empty host, and holds no space or control character; then `opener.open_url(url)` and returns `{"ok": True}`; otherwise `{"ok": False, "error": {"code": "bad_url", "context": {}}}`. The Spec 4.3 warning is the page's dialog; this call is only made after the user confirms it.
    - `app_info(self) -> dict`: returns `{"app_version": ..., "protocol_version": ...}` (the values the client got from `hello`).
  - **Files:** `shell/clause_tracer_shell/api.py`, `shell/clause_tracer_shell/tests/test_api.py`.
  - **Tests first:** `test_call_forwards_and_wraps` (fake client returns `{"a": 1}` gives `{"ok": True, "result": {"a": 1}}`); `test_call_refuses_unknown_method` (the client is not called); `test_engine_error_is_wrapped` (code `review_running` comes back in `error.code`); `test_engine_gone_is_wrapped`; `test_next_events_returns_events_and_last`; `test_next_events_refuses_a_bad_position` (`-1`, a string); `test_event_position`; `test_open_link_accepts_https`; `test_open_link_refuses_file_url`, `javascript:`, `ftp://`, an empty host, a URL with a space (five cases); `test_dialogs_are_forwarded`; `test_public_methods_are_exactly_these` (the names of the public attributes of `Api` equal `{"call","next_events","event_position","pick_file","save_file","open_link","app_info"}`).
  - **Done when:** `.venv/bin/uv run pytest shell/clause_tracer_shell/tests/test_api.py -q` passes.
  - **Rules:** System design 3.2, Spec 4.3 and 8.4.
  - **Depends on:** S12B-M1-T4, S12B-M1-T5

- [ ] **S12B-M1-T7: the navigation guard**
  - **Build:** `shell/clause_tracer_shell/guard.py`. `def is_own_page(url: str, pages_root: Path) -> bool`: true only when `url` starts with `file://`, has an empty host, and its decoded path is a file inside `pages_root` (after `Path.resolve()`; no `..`; no symbolic link out of the root) with the suffix `.html`, `.js`, `.css`, `.svg`, `.webp` or `.png`. `def allowed_start_url(pages_root: Path, page: str) -> str`: returns `(pages_root / page).as_uri()` and raises `ValueError` if the page is not an own page. The pywebview hook is built in S12B-M8-T1; this task builds only the rule.
  - **Files:** `shell/clause_tracer_shell/guard.py`, `shell/clause_tracer_shell/tests/test_guard.py`.
  - **Tests first:** `test_own_page_is_allowed`; `test_https_is_refused`; `test_http_localhost_is_refused`; `test_file_outside_root_is_refused` (`file:///etc/passwd`); `test_dot_dot_is_refused` (`.../pages/../secret.html`); `test_encoded_dot_dot_is_refused` (`%2e%2e`); `test_symlink_out_is_refused` (a symlink in a temporary root); `test_other_suffix_is_refused` (`.txt`); `test_javascript_url_is_refused`; `test_data_url_is_refused`; `test_start_url_is_a_file_uri`.
  - **Done when:** the test file passes on Linux and Windows CI.
  - **Rules:** Spec 8.4, ADR 0009 (13 Nov 2026 table: "refuse any navigation away from the app's own files").
  - **Depends on:** S12B-M1-T1

- [ ] **S12B-M1-T8: the saved-replies engine command for the shell tests**
  - **Build:** `shell/clause_tracer_shell/tests/real_engine.py`: `def real_engine_command(folder: Path) -> tuple[list[str], dict[str, str]]` returns `[sys.executable, "-m", "tests.protocol.child_engine", str(folder), str(saved_replies_path)]` and the env that `tests/protocol/launchers.py` builds (`_process_env(folder)`), after it writes the settings file and the saved replies the way `ProcessLauncher.start` does with `saved_replies=True`. This file is the second place in `shell/` that imports the engine's test helpers (both files are in `ALLOWED_TEST_FILES`). 
  - **Files:** `shell/clause_tracer_shell/tests/real_engine.py`, `shell/clause_tracer_shell/tests/test_real_engine.py`.
  - **Tests first:** `test_real_engine_says_hello` (start it with `EngineClient`, `start("t")` returns `store` `created` or `ready`); `test_real_engine_runs_a_review_on_saved_replies` (create a draft from `SAMPLE_CONTRACT`, confirm it, `start_review`, wait with `events(60)` until `review_ready`; the same journey as `tests/protocol/test_contract_journey.py`); 
  - **Done when:** `.venv/bin/uv run pytest shell/clause_tracer_shell/tests/test_real_engine.py -q` passes.
  - **Rules:** ADR 0013 (no network), the 12a plan part 10 (M6-T1 deviation).
  - **Depends on:** S12B-M1-T4

### M2: the page runtime and the page test harness

You can see it work in a browser test: a page loads in Chromium and WebKit with a fake `window.pywebview.api`, its text is set by the binding layer, an engine error shows the error page, and text with markup stays inert.

- [ ] **S12B-M2-T1: the shared assets and the sync script**
  - **Build:** `shell/pages/assets/` holds copies of `prototype/styles.css`, `prototype/icons.js`, `prototype/app.js`, `prototype/logo.svg`, `logo-dark.svg`, `symbol.svg`, `symbol-dark.svg` and `hero-butterflies.webp`. `scripts/sync_shell_assets.py` (standard library only; `main() -> int`) copies these files and returns 0; with `--check` it copies nothing and returns 1 and prints the names when any copy differs from its source. The prototype stays the source of the look; the shell never edits these copies.
  - **Files:** `scripts/sync_shell_assets.py`, `shell/pages/assets/*`, `tests/test_sync_shell_assets.py`, `scripts/README.md` (one row), `scripts/check.sh` (a line `run python scripts/sync_shell_assets.py --check` before `ruff check`).
  - **Tests first:** `test_check_passes_when_equal` (after a sync into a temporary root); `test_check_fails_when_a_copy_differs` (change one byte, exit code 1, the file name is printed); `test_sync_copies_every_listed_file`.
  - **Done when:** `.venv/bin/uv run python scripts/sync_shell_assets.py` then `--check` exits 0.
  - **Rules:** Constitution S1 (one source of truth), the prototype README.
  - **Depends on:** S12B-M1-T1

- [ ] **S12B-M2-T2: the page policy and the page shell**
  - **Build:** Every page of `shell/pages/` starts with this exact head: `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Clause Tracer</title><link rel="stylesheet" href="assets/styles.css"></head>`, and ends with the script tags `assets/icons.js`, `assets/app.js`, `js/bridge.js`, `js/live.js`, then `js/PAGE.js` (its own page script). `boot.html` is the first page: a blank paper-coloured body with the logo, and its script `js/boot.js` (built in S12B-M3-T3). Add `tests/test_shell_pages.py` with `test_every_page_has_the_policy` (each `shell/pages/*.html` holds the exact `Content-Security-Policy` string above), `test_no_inline_event_handlers` (no `onclick=` or `on[a-z]+=` attribute), `test_no_remote_urls` (no `http://` or `https://` in any `src` or `href`; the contract links of the prototype are removed), and `test_script_order` (the scripts appear in the order above).
  - **Files:** `shell/pages/boot.html`, `tests/test_shell_pages.py`.
  - **Done when:** the four tests pass.
  - **Rules:** System design 3.2, Spec 8.4.
  - **Depends on:** S12B-M2-T1

- [ ] **S12B-M2-T3: the bridge script**
  - **Build:** `shell/pages/js/bridge.js`, an IIFE that sets `window.CT_BRIDGE` with: `ready(): Promise<void>` (resolves when `window.pywebview.api` exists: it resolves at once if it does, else on the `pywebviewready` event); `call(method, params = {}): Promise<result>` (calls `api.call`; rejects with an `Error` whose `.code` and `.context` come from `error` when `ok` is false); `onEvent(name, fn)` and `startEvents(after)` (a loop that awaits `api.next_events(position)`, starting at `position = after` and moving to `last` after each answer, and passes each event to the handlers registered for `event.event`; `position()` returns the last `last` seen; a page that starts a run saves `position()` before it navigates, in `window.name` under the key `ct-seq`, and the next page starts its loop with that value, and with `await api.event_position()` when the key is absent; the loop and for `"engine_gone"` shows the error page `error.html?code=engine_gone`; the loop stops on the first rejection of `api.next_events` and does not retry in a tight loop: it waits 1,000 ms); `pickFile()`, `saveFile(suggested)`, `openLink(url)`, `appInfo()`.
  - **Files:** `shell/pages/js/bridge.js`, `shell/page_tests/test_bridge.py`, `shell/page_tests/conftest.py`, `shell/page_tests/fake_api.js`.
  - **Tests first:** (Playwright for Python; each runs in Chromium and WebKit through a `browser_name` fixture, and uses the file `shell/page_tests/blank.html`, a page with the policy and the two scripts) `test_ready_waits_for_the_api`; `test_call_resolves_with_result`; `test_call_rejects_with_code`; `test_events_reach_the_handler`; `test_loop_starts_at_the_given_position` (the fake api records the `after` values it gets: first the given one, then each `last`); `test_page_change_loses_no_event` (events 1 to 3 arrive while page A polls; page B starts with the saved position 0 and gets all three); `test_engine_gone_goes_to_the_error_page`; `test_no_tight_retry` (a rejecting `next_events` is called at most 2 times in 1.5 s). `fake_api.js` is an init script that installs `window.pywebview = {api: {...}}` from a Python-supplied table `{method: result or error}` and a queue of events; the fixture `fake(page, table, events)` injects it with `page.add_init_script`.
  - **Done when:** `.venv/bin/uv run pytest shell/page_tests/test_bridge.py -q` shows 12 passed (6 tests, 2 browsers). On a fresh machine run `.venv/bin/uv run playwright install chromium webkit` first.
  - **Rules:** Testing strategy section 9 (pages, fake `window.pywebview.api`, Chromium and WebKit).
  - **Depends on:** S12B-M2-T2

- [ ] **S12B-M2-T4: the binding layer**
  - **Build:** `shell/pages/js/live.js`, an IIFE that sets `window.CT_LIVE`. All text is set with `textContent`; the file never uses `innerHTML`, `outerHTML`, `insertAdjacentHTML` or `document.write` (a test greps for them). The attributes:
    - `data-bind="a.b.c"`: `textContent` of the element is the value at the path in the data object; a missing value gives the empty string.
    - `data-bind-attr="name:a.b"` (several, separated by `;`): sets the attribute `name` to the value. Only these attribute names are allowed: `href` (only a value that starts with an own page name, with no `:`), `value`, `title`, `aria-label`, `data-id`, `aria-pressed`, `aria-valuenow`, `style-width` (sets `style.width` to a percentage `0` to `100`).
    - `data-each="a.list"` on a `<template>`: for each item, the template content is cloned after the template; inside the clone every path is relative to the item; the previous clones are removed first.
    - `data-show="a.b"` and `data-hide="a.b"`: sets `hidden` from the truthiness of the value.
    - `data-act="name"`: a click on the element calls the handler `CT_LIVE.on(name, fn)` registered for that name, with the element and the nearest `data-id`.
    - `render(root, data)`: applies all of the above inside `root`. `setStates(names)`: adds the class `on` to every `[data-state]` element whose token list holds one of `names`, removes it from the others, and sets `hidden` on every `[data-state-hide]` element whose list holds one of them (the prototype's own state mechanism, driven by data).
    - `toast(text)`: `window.CT.toast(text)` if it exists.
  - **Files:** `shell/pages/js/live.js`, `shell/page_tests/test_live.py`.
  - **Tests first:** `test_bind_sets_text`; `test_bind_missing_is_empty`; `test_markup_in_data_stays_text` (data `"<img src=x onerror=window.hit=1>"` renders as text and `window.hit` is undefined); `test_each_makes_one_clone_per_item`; `test_each_rerender_replaces`; `test_show_and_hide`; `test_attr_href_accepts_a_page_name_only` (`home.html` set; `javascript:alert(1)` and `https://x.test` are not set); `test_attr_names_are_limited` (`onclick` is not set); `test_act_calls_handler`; `test_set_states`; `test_source_has_no_html_sinks` (reads the file text and asserts none of the five sink names appears). Each runs in both browsers.
  - **Done when:** the file passes (22 cases).
  - **Rules:** Spec 8.4 ("shown as plain text, never as formatted text or links"), testing strategy section 9 (untrusted text stays inert).
  - **Depends on:** S12B-M2-T3

- [ ] **S12B-M2-T5: the error page and the engine-error rule**
  - **Build:** `shell/pages/error.html` is the prototype's `error.html` with its title and detail line bound: `data-bind="error.title"`, `data-bind="error.body"`, `data-bind="error.details"` (a `<pre>` for "Copy the details"), the button `data-act="copy-details"` that copies `details` through `navigator.clipboard.writeText` and shows the toast, and the link `Back to reviews` to `home.html`. `shell/pages/js/error.js` reads the query `?code=...&step=...` (letters, digits, `_`, `-` only; any other character gives the code `unknown`), builds `details` as the string `Clause Tracer ` + app version + `\nstep: ` + step + `\nerror: ` + code (no contract text, no names, no paths: Spec 8.3), and takes `title` and `body` from the words table `shell/pages/js/words.js` (a file that the owner's table fills: S12B-M3-T2). `CT_BRIDGE` goes to this page on `engine_gone`, and `CT_LIVE` goes to it on any rejection that no page handles (`window.addEventListener("unhandledrejection", ...)` in `live.js` navigates to `error.html?code=` + the error's code).
  - **Files:** `shell/pages/error.html`, `shell/pages/js/error.js`, `shell/pages/js/words.js` (the keys `unknown` and `engine_gone` only, with the words of `docs/ux-copy.md` section 4.17 for "Unexpected error"), `shell/page_tests/test_error_page.py`.
  - **Tests first:** `test_error_page_shows_code`; `test_details_hold_no_contract_text` (a rejected call whose `context` holds `{"text": "Karim"}` gives details without `Karim`); `test_bad_code_becomes_unknown` (`?code=<b>`); `test_unhandled_rejection_goes_to_error_page`.
  - **Done when:** the file passes.
  - **Rules:** Spec 8.3 (error details), ux-copy 4.17.
  - **Depends on:** S12B-M2-T4

- [ ] **S12B-M2-T6: the inert-text test over every page**
  - **Build:** `shell/page_tests/test_inert.py`: a table `HOSTILE` of five strings (`<img src=x onerror=window.hit=1>`, `<script>window.hit=1</script>`, `javascript:window.hit=1`, `{{constructor.constructor('window.hit=1')()}}`, `</title><script>window.hit=1</script>`). `test_every_bound_element_stays_text`: for each page in `shell/pages/*.html`, load it with a fake api whose every answer is a Python function `hostile(value)` (every string in the engine answers is replaced by a hostile string), render it, and assert `window.hit` is undefined, no `<script>` was added to the body, and no element has an attribute that starts with `on`. The test grows with each page task; at this task it covers `boot.html` and `error.html`, and a parameter list `PAGES` in the test holds the names, which each page task extends.
  - **Files:** `shell/page_tests/test_inert.py`.
  - **Done when:** passes in both browsers for `PAGES = ["boot.html", "error.html"]`.
  - **Rules:** Testing strategy section 9, Spec 8.4.
  - **Depends on:** S12B-M2-T5

### M3: start-up, key, home and new review

You can see it work in page tests and in the real engine: the first launch asks for a key, Home lists reviews, and New review reads a file and makes a draft with its warnings.

- [ ] **S12B-M3-T0: `create_draft` takes pasted text (an engine change)**
  - **Build:** In `src/clause_tracer/cli/serve/handlers_draft.py`, `_CREATE_KEYS` gains `"text"`. `create_draft` takes exactly one of `path` and `text`: both or neither raises `Fault(FRAMING_BAD_PARAMS, {"field": "path"})`. With `text` (a string), it builds `data = text.encode("utf-8")`, `name = ""` and `document = ingest.read_pasted_text(text)` through a new private `_read_pasted(env, text) -> tuple[bytes, str, Document]` beside `_read_source`, and goes on as the path does. A text over `MAX_FILE_BYTES` when encoded raises `InputTooLargeError({"size_bytes": n, "limit_bytes": MAX_FILE_BYTES})`; a text over the word limit raises the error `read_pasted_text` already raises. `docs/system-design.md` 6.1 changes the `create_draft` row to `{"review_id", "path" or "text", "playbook_id"?, "parties"?}`; `src/clause_tracer/cli/serve/README.md` and the fake engine `tests/protocol/fake_engine.py` follow. In the shell, `ALLOWED["create_draft"]` becomes required `review_id`, optional `path`, `text`, `playbook_id`, `parties`, and `Api.call` adds one rule: a request whose encoded line would pass `MAX_LINE_BYTES` is not sent and returns `{"ok": False, "error": {"code": "paste_too_large", "context": {}}}` (a non-ASCII character takes up to 6 bytes on the wire). The words for `paste_too_large` are an owner task (S12B-M3-T2). Owner decision, 19 Dec 2026 (question 7).
  - **Files:** `src/clause_tracer/cli/serve/handlers_draft.py`, `src/clause_tracer/cli/serve/tests/test_handlers_draft.py`, `tests/protocol/test_contract_drafts.py`, `tests/protocol/fake_engine.py`, `docs/system-design.md`, `src/clause_tracer/cli/serve/README.md`, `shell/clause_tracer_shell/allowed.py`, `shell/clause_tracer_shell/api.py` and their tests.
  - **Tests first:** `test_create_draft_from_text_makes_a_draft` (the sample text; the result has `clauses` over 0); `test_text_and_path_together_are_refused` and `test_neither_is_refused` (both `-32602`); `test_pasted_text_over_the_word_limit_is_refused` (`input_too_large` with `words`); `test_pasted_text_has_no_name` (the review row name is empty and the review lists); `test_same_review_id_twice_gives_one_draft` (idempotent); the same journey on the fake and the real engine in the contract suite; in the shell, `test_paste_too_large_is_refused_by_the_facade` (1,100,000 characters) and `test_paste_with_non_ascii_counts_wire_bytes` (180,000 times `é` is refused, 100,000 is sent).
  - **Done when:** `.venv/bin/uv run pytest tests/protocol src/clause_tracer/cli/serve shell -q` passes.
  - **Rules:** Spec 4.2 (paste a contract), system design 6.1, Constitution I14 (safe to repeat).
  - **Depends on:** S12B-M1-T6

- [ ] **S12B-M3-T1: record the real review data**
  - **Build:** `scripts/record_shell_fixtures.py` (a lead-agent tool; it imports the engine's test helpers) starts the saved-replies engine of S12B-M1-T8 over `EngineClient`, runs the sample review to `review_ready`, and writes these files under `shell/page_tests/fixtures/` as sorted, indented JSON: `list_reviews.json`, `get_review_draft.json` (after `update_draft` with `confirm`), `get_review_ready.json`, `get_review_done.json` (after every position is set), `list_playbooks.json`, `get_settings.json`. It writes with a fixed `review_id` replacement (`00000000000000000000000000000001`) and fixed times, so a second run gives the same bytes. It is run by the lead agent, and the fixtures are committed as **owner-readable data** and are not edited by hand (Constitution T11: regenerate only with this command).
  - **Files:** `scripts/record_shell_fixtures.py`, `shell/page_tests/fixtures/*.json`, `tests/test_record_shell_fixtures.py` (`test_recording_twice_gives_the_same_bytes`).
  - **Done when:** `.venv/bin/uv run python scripts/record_shell_fixtures.py` writes 6 files; the test passes.
  - **Rules:** Constitution T11 (regenerate only with the named command), testing strategy section 10.
  - **Depends on:** S12B-M1-T8

- [ ] **S12B-M3-T2: the words, part 1 (Owner)**
  - **Build:** Owner only. `docs/ux-copy.md` gets the words for these cases, which the screens below need and the deck lacks: the four protocol-only codes (`review_running`, `bad_fix`, `not_ready_to_check`, `response_too_large`); the refused Word file with imported content (reason `word_alt_chunk`); a paste over the limits; a PDF over 400,000 characters; over 50,000 hidden items; form fields, comments and additions in a PDF; what the first stage of the running screen shows (question 5). The lead agent prepares a draft with sources, has a second model read it, and shows it to the owner (README, "Owner tasks"). The implementer does not write these words. After the owner approves, `shell/pages/js/words.js` is filled from the deck by the owner-approved commit.
  - **Files:** `docs/ux-copy.md`, `shell/pages/js/words.js`, `tests/tables/` where the deck has a table.
  - **Done when:** the owner says so, and `scripts/copy_lint.py` passes.
  - **Rules:** Constitution T11, AGENTS.md ("words on screen: take them from ux-copy").
  - **Depends on:** None

- [ ] **S12B-M3-T3: the boot page and the first-launch screens**
  - **Build:** `shell/pages/boot.html` and `js/boot.js`: wait for `CT_BRIDGE.ready()`; call `get_settings`, set `window.name` through `window.CT.store`-compatible JSON (`{"ct-theme": theme, "ct-text": text_size}`) and call `window.CT.applyTheme` if it exists; call `check_key`; go to `home.html` when `has_key` is true, else to `index.html`. `shell/pages/index.html` is the prototype's first-launch page, bound: the key field posts `set_key {key}`; on an error reply it shows the state `key-error`, on `{"saved": true}` the state `key-ok` and then goes to `home.html`; while the call waits it shows the state `checking`. The key text is never put in the URL, a log or a toast. The engine's passphrase ask (`passphrase`, `new_passphrase`) is answered by `on_ask` in the Python app (S12B-M8-T2); the page has a small dialog `<dialog id="passphrase">` with two password fields for it, opened by the event `ask_passphrase` that the `Api` will queue (built in M8). Until M8, the page tests use the fake api.
  - **Files:** `shell/pages/boot.html`, `shell/pages/js/boot.js`, `shell/pages/index.html`, `shell/pages/js/index.js`, `shell/page_tests/test_first_launch.py`.
  - **Tests first:** `test_boot_goes_home_with_a_key`; `test_boot_goes_to_first_launch_without_a_key`; `test_boot_applies_theme_and_text_size` (settings `dark` and `150` give `html[data-theme=dark]` and `data-text=150`); `test_key_saved_goes_home`; `test_key_rejected_shows_key_error`; `test_key_is_not_in_the_url_or_the_toast`; `test_checking_state_shows_while_waiting`.
  - **Done when:** the file passes in both browsers.
  - **Rules:** Spec 14.2 (first launch states), Spec 8.3 (the key never leaves the field and the store).
  - **Depends on:** S12B-M2-T6, S12B-M3-T1

- [ ] **S12B-M3-T4: Home**
  - **Build:** `shell/pages/home.html` bound to `list_reviews`: the groups of the prototype (`g-draft`, `g-running`, `g-interrupted`, `g-failed`, `g-done`, `g-ready`) are one `data-each` template each, filled by the status of the entry (`draft`, `running`, `interrupted`, `failed`, `done`, `ready_to_check`; these are the values of `ReviewStatus` in `core/enums.py`, checked 19 Dec 2026). A group with no entry is hidden. The empty state `empty` shows with no review. Rename and delete: `delete_review`, with the running review's delete dialog (`delete-running`) when the status is `running`. The state `offline` shows when `navigator.onLine` is false. The auto-delete notice (`auto-delete`) shows for an entry whose `auto_delete_at` is within 3 days (`days <= 3`), with "Keep it" (a link to `settings.html`, as the prototype has it) and "Delete now" (`delete_review`). The event `auto_deleted` makes the page call `list_reviews` again. Rename is not an engine request: the Rename control is hidden in 12b and recorded in part 6 (question 6).
  - **Files:** `shell/pages/home.html`, `shell/pages/js/home.js`, `shell/page_tests/test_home.py`.
  - **Tests first:** (fixtures of S12B-M3-T1) `test_empty_state`; `test_each_status_in_its_group` (five entries, one per status); `test_delete_calls_the_engine`; `test_delete_running_asks_first`; `test_offline_state`; `test_auto_delete_notice_within_three_days`; `test_auto_deleted_event_reloads_the_list`; `test_hostile_names_stay_text` (`PAGES` of the inert test gains `home.html`).
  - **Done when:** the file passes.
  - **Rules:** Spec 14.1 row 2 and 14.2 (Home states), Spec 6.3.
  - **Depends on:** S12B-M3-T3

- [ ] **S12B-M3-T5: New review, the file and the playbook**
  - **Build:** `shell/pages/new-review.html` bound as follows. "Load file": `CT_BRIDGE.pickFile()` returns a path (the facade's dialog; the page never reads the file); the page makes a `review_id` (`crypto.randomUUID().replaceAll("-", "")`), calls `create_draft {review_id, path, playbook_id?, parties?}`, and shows the states of the result. A refused file is an `error` reply of `create_draft` (no draft is made), and the error `code` and `context` choose the state. A made draft holds its warnings in `get_review`, `review.derived.read.warnings` (each `{code, page}`) and `review.derived.read.tracked_changes`. The tables (read from `core/errors.py`, `ingest` and the engine on 19 Dec 2026):

    | Source | Test | State |
    | --- | --- | --- |
    | error `scanned_pdf` | the code | `scanned` |
    | error `input_too_large` | `context` has `size_bytes` or `size_chars` | `too-large` |
    | error `input_too_large` | `context` has `words` | `too-many-words` |
    | error `empty_input` | the code | `empty` |
    | error `not_text` | the code | `not-text` |
    | error `old_word_file` | the code | `old-word` |
    | error `encrypted_pdf` | the code | `locked` |
    | warning `scanned_page` | any such warning | `mixed` |
    | warning `not_english` | the code | `not-english` |
    | `tracked_changes` | the list is not empty | `tracked-changes` |

    Any other error code, and an `input_too_large` with `pages`, `chars` or `hidden_items`, an `unreadable_file`, and a `not_utf8`, goes to `error.html?code=CODE` until the owner's words (S12B-M3-T2) give each its state. Any other warning code (`pdf_copy_off`, `pdf_form_fields`, `pdf_annotations`, `undecodable_page`, `word_notes`, `word_numbering_unknown`, `word_symbol_unread`, `lookalike_letters`, `contrast_not_checked`, `layers_not_checked`) shows no state on this page; `undecodable_page` is shown on Contract check (S12B-M4-T1). `scanned_page` and `not_english` are the two warnings of the states above. The playbook list comes from `list_playbooks`; the state `no-key` shows when `check_key` says `has_key: false`; `playbook-deleted` shows when the draft's `playbook_id` is not in the list; `first-run` and `copied-starter` show when the list holds only the starter. "Continue" is disabled in the states `scanned`, `too-large`, `too-many-words`, `empty`, `not-text`, `old-word`, `locked`, `no-file`, `no-key` and `playbook-deleted`. The paste tab sends `create_draft {review_id, text}` (S12B-M3-T0).
  - **Files:** `shell/pages/new-review.html`, `shell/pages/js/new-review.js`, `shell/page_tests/test_new_review.py`.
  - **Tests first:** `test_no_file_state_blocks_continue`; `test_loaded_file_unblocks_continue`; one test for each row of the table (ten rows); `test_unlisted_error_goes_to_error_page` (`unreadable_file`); `test_other_warnings_show_no_state` (`pdf_copy_off`); `test_no_key_state`; `test_playbook_deleted_state`; `test_first_run_state`; `test_cancelled_dialog_changes_nothing` (`pickFile` gives `null`).
  - **Done when:** the file passes (about 38 cases with two browsers).
  - **Rules:** Spec 14.2 (New review states), Spec 4.2.
  - **Depends on:** S12B-M3-T4, S12B-M3-T2

- [ ] **S12B-M3-T6: New review, the parties and Continue**
  - **Build:** the party step of the page: "Your name", "Their name" with the addresses; "Add a party" opens the dialog `add-title`. "Continue" calls `update_draft {review_id, playbook_id, parties, confirm: false}` and goes to `contract-check.html?review=ID`. The `review` query holds only a 32-character hex id (the page refuses any other value and shows the error page `unknown`). The engine call shape is the one that `tests/protocol/test_contract_drafts.py` uses.
  - **Files:** `shell/pages/js/new-review.js`, `shell/page_tests/test_new_review_parties.py`.
  - **Tests first:** `test_continue_sends_parties_and_playbook`; `test_continue_goes_to_contract_check`; `test_bad_review_id_in_the_query_is_refused`; `test_add_party_adds_a_row`.
  - **Done when:** the file passes.
  - **Rules:** Spec 4.2, system design 6.1 (`update_draft`).
  - **Depends on:** S12B-M3-T5

### M4: contract check, privacy check, and the running screen

You can see it work in the real engine: a draft passes the two checks, `start_review` runs on saved replies, and the running screen follows its events to the review.

- [ ] **S12B-M4-T1: Contract check**
  - **Build:** `shell/pages/contract-check.html` bound to `get_review` (the `derived.read`, `derived.split` fields) and the draft result's `clauses`. States from the engine's data: `tracked-changes` when `derived.read.tracked_changes` is not empty, `unreadable-text` when `derived.read.undecodable` is not empty, `paragraph-split` and the "hidden text" and "cut clause" regions as the prototype shows them. Each clause fix calls `update_draft {review_id, clause_fixes: [...]}` with the shape of `tests/protocol/test_contract_drafts.py`; "Undo" calls it with the previous list.
  - **Files:** `shell/pages/contract-check.html`, `shell/pages/js/contract-check.js`, `shell/page_tests/test_contract_check.py`.
  - **Tests first:** `test_summary_counts`; `test_tracked_changes_state`; `test_unreadable_text_state`; `test_hidden_text_is_marked`; `test_fix_cut_calls_update_draft`; `test_undo_cut_restores`; `test_hostile_clause_text_stays_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 14.1 row 4 and 14.2.
  - **Depends on:** S12B-M3-T6

- [ ] **S12B-M4-T2: Privacy check**
  - **Build:** `shell/pages/privacy-check.html` bound to the draft's `items` (the entities and their placeholders). Controls: untick, merge, split and replace text, each as `update_draft {review_id, privacy_changes: [...]}` with the shape of the tests of the 12a plan (the implementer copies the exact `privacy_changes` objects from `tests/protocol/test_contract_drafts.py`). The Private mode switch calls `update_draft {review_id, private_mode: true|false}`; turning it off asks first (the prototype's `private-off` dialog). The state `name-variants` shows when an item has variants. "Start the review" saves `CT_BRIDGE.position()` (after `await api.event_position()`) in `ct-seq`, calls `update_draft {confirm: true}` and then `start_review`, and goes to `running.html?review=ID`. Real names are put back for display only by `restore_text` (the page calls it for the texts it shows).
  - **Files:** `shell/pages/privacy-check.html`, `shell/pages/js/privacy-check.js`, `shell/page_tests/test_privacy_check.py`.
  - **Tests first:** `test_items_are_listed`; `test_untick_sends_a_change`; `test_private_switch_on_is_one_click`; `test_private_switch_off_asks_first`; `test_name_variants_state`; `test_start_confirms_then_starts`; `test_start_saves_the_event_position_first` (the position is saved before `start_review` is called); `test_start_refused_with_sending_closed_shows_the_words` (the engine answers `sending_closed`; the page shows the owner's words and stays); `test_real_names_come_from_restore_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 5 and 14.1 row 5; Spec 8 (what is sent).
  - **Depends on:** S12B-M4-T1

- [ ] **S12B-M4-T3: Review running**
  - **Build:** `shell/pages/running.html` bound to the events `step_started`, `step_finished`, `review_ready`, `review_interrupted`, `review_failed` of its `review_id` (events of another review are ignored). The stage list, the pie (`index` of `total`) and the log lines come from the events; no money is shown (the events carry none). "Cancel" calls `cancel {review_id}` after the prototype's confirm dialog. On `review_ready` the page goes to `review.html?review=ID`. The failure states (`wrong-key`, `no-credit`, `no-internet`, `no-private-model`, `rate-limit`, `rate-limit-no-wait`) come from the `code` of `review_failed` or `review_interrupted` by a table that the owner's words task (S12B-M3-T2) fixes; a code with no state shows `error.html?code=CODE`. The page starts its event loop at `ct-seq`. When the key is absent (the page is opened for a review that already runs), it asks `get_review` once and listens from `event_position()`. The first stage's label is the owner's (question 5).
  - **Files:** `shell/pages/running.html`, `shell/pages/js/running.js`, `shell/page_tests/test_running.py`.
  - **Tests first:** `test_steps_advance_the_pie`; `test_events_before_the_page_opened_are_not_lost` (events 1 to 3 are buffered, `ct-seq` is 0, the page shows the steps of all three); `test_events_of_other_reviews_are_ignored`; `test_ready_goes_to_the_review`; `test_cancel_asks_then_calls`; `test_failure_code_to_state` (six codes); `test_unknown_failure_goes_to_error_page`; `test_no_money_text_on_the_page` (the page text has no `$` and no `cost`); `test_interrupted_shows_resume` (calls `resume_review`).
  - **Done when:** the file passes.
  - **Rules:** Spec 14.1 row 6, no money figure (memory: no money figures in the app; system design 15.12).
  - **Depends on:** S12B-M4-T2, S12B-M3-T2

- [ ] **S12B-M4-T4: the live journey on the real engine, without the window**
  - **Build:** `shell/page_tests/test_journey_real_engine.py` (marked `pages`): a small Python bridge for Playwright, `shell/page_tests/real_api.py`, serves the page's `window.pywebview.api` by routing `page.expose_function("__call", ...)` to the real `Api` over the saved-replies engine (S12B-M1-T8). Test `test_journey_from_file_to_review_ready`: load `boot.html`, set a key through the fake dialog path, pick the sample contract, continue, confirm the privacy list, start, and wait for `review.html`'s URL. The review page itself is built in M5, so the test stops at the URL change.
  - **Files:** `shell/page_tests/real_api.py`, `shell/page_tests/test_journey_real_engine.py`.
  - **Done when:** the test passes in Chromium and WebKit; `scripts/check.sh` equivalent (ruff, mypy, lint-imports, copy_lint) is clean.
  - **Rules:** Testing strategy section 9 ("Engine protocol", contract suite).
  - **Depends on:** S12B-M4-T3

### M5: the review screen

You can see it work on the real engine: a finished review opens, the contract shows as text sheets with a pin on each clause, the label column groups the positions, a click shows the panel, and the user can set, change, undo and note a label until the review is Done.

**Why M5 starts in the engine.** `get_review` returns the stored steps but not the final labels. The engine makes a label with `label_all` from stored inputs each time it needs one (`cli/review_parts.py`, `cli/labels.py`), and it never stores it. The shell may not import `core`, and the owner's rule is that code picks labels, in one place (Spec 8.4). So the shell cannot make a label. Task S12B-M5-T0 adds one read request, `get_review_view`, that returns every fact the review screen shows, made by the engine's own code. It is an engine and protocol change, so it needs the owner's yes (question 11).

- [ ] **S12B-M5-T0: the engine request `get_review_view`**
  - **Build:** Create `src/clause_tracer/cli/serve/handlers_view.py` with `get_review_view(context, params)`, add `"get_review_view"` to `METHODS` in `methods.py`, and add its row to `docs/system-design.md` 6.1 and to the table of `src/clause_tracer/cli/serve/README.md`. Params: `{"review_id"}`. A review whose status is not `ready_to_check` or `done`, or whose parts are missing, raises `ServeRefusal("not_ready_to_check", {"review_id": ..., "status": ...})` (the same as `_ready_parts` in `handlers_write.py`; reuse it). Otherwise it uses `load_review_parts` (the `labels`, `panels`, `inputs`, `types`, `playbook`, `document`, `clauses`), the stored checks (`store.load_position_checks`), the stored `not_covered_read` and the stored `derived` of the steps `extract` and `links`. The result is `{"view": {...}}`, shaped exactly so (all ids are strings; all text is in placeholder form, as in `get_review`):

    | Key of `view` | Type | Made from |
    | --- | --- | --- |
    | `positions` | list, in playbook order | one entry for each playbook position; keys below |
    | `groups` | `{"walk_away": [ids], "unsure": [ids], "acceptable": [ids], "preferred": [ids]}` | the positions of each level, in playbook order |
    | `counts` | `{"walk_away": n, "unsure": n, "acceptable": n, "preferred": n}` | the length of each group |
    | `checked` | int | `checked_count(positions, checks)` (the function `_result` in `handlers_user.py` uses) |
    | `total` | int | number of positions |
    | `unsure_heavy` | bool | `counts["unsure"] * 2 > total` |
    | `law_line` | `{"text": str, "written_by": "code"}` | `checking.panel.law_line(governing_laws, unconfirmed_law_clauses, templates, clause_numbers, clause_headings)`; `templates` is `load_templates(Path(checking.__file__).parent / "templates" / "panel.toml")`; `governing_laws` and `unconfirmed_law_clauses` are read from the `extract` output (`ExtractionOutcome.governing_laws` and `.unconfirmed_law_clauses`); `clause_numbers` and `clause_headings` map each `Clause.id` to its `number` and `heading` |
    | `not_covered` | list of `{"clause_id", "clause_type", "first_line"}` | `ClauseTypes.items`; `first_line` is the first 80 characters of the clause text (cut at a space, no ellipsis) |
    | `not_covered_read` | bool | the stored `NotCoveredRead` exists |
    | `missing` | list of `{"position_id", "topic", "searches": [str]}` | the positions whose match result is `NothingFound` |
    | `read_first` | `{"hidden_text": bool, "unloaded_documents": [str], "unedited_starter": bool}` | `document.hidden` is not empty; the `document` names of `link_map.outside_documents`; the stored snapshot record's `unedited_starter` (`core/playbook.py`) |
    | `banner` | `null` or `"playbook_changed"` | `"playbook_changed"` when `store.load_playbook(row.playbook_id)` is not equal to the decoded snapshot (compare their canonical JSON bytes); otherwise `null`. The `mixed` banner is not built: the privacy mode of each sent step is kept only in the AI records, which the engine does not send (question 12) |
    | `labels_digest` | str | the digest that `build_message_state` stores in `MessageState.labels_digest` for these items (read `outputs/message.py`; reuse the function, do not copy it) |

    Each entry of `positions` has the keys: `position_id`, `topic`, `type` (the `PositionType` value), `level` (the `Level` value), `reasons` (the `ReasonCode` values as strings), `written_by` (`"code"` or `"ai"`), `pencilled` (true when `written_by` is `"ai"`), `clause_ids` (the clause ids of the position's evidence, sorted by position in the contract, no repeat), `clause_number` (the printed number of the first of those clauses, or `null`), `evidence` (list of `{"clause_id", "start", "end"}` from the `Evidence` quote spans of the label), `panel` (list of `{"part", "text", "written_by"}` from the matching `PositionPanel`, in the stored order), and `check` (`null`, or `{"decision", "your_label", "note"}` from the stored check; `note` is the note text or `null`). No `AiRecord`, no cost and no money key may appear (the same walk as `has_money_key` in the 12a tests).
  - **Files:** `src/clause_tracer/cli/serve/handlers_view.py`, `src/clause_tracer/cli/serve/methods.py`, `src/clause_tracer/cli/serve/tests/test_handlers_view.py`, `src/clause_tracer/cli/serve/README.md`, `docs/system-design.md`, `tests/protocol/fake_engine.py`, `tests/protocol/test_contract_view.py`, `shell/clause_tracer_shell/allowed.py` (a row: `get_review_view`, required `review_id`) and its test.
  - **Tests first:** `test_view_has_every_key`; `test_positions_are_in_playbook_order`; `test_groups_hold_every_position_once`; `test_counts_match_groups`; `test_unsure_heavy_is_more_than_half` (3 of 6 is false, 4 of 6 is true); `test_labels_equal_label_all` (the level of each position equals `label_all` on the same stored inputs); `test_pencilled_only_for_ai_labels`; `test_check_is_null_until_a_label_is_set` and `test_check_holds_the_note`; `test_law_line_is_written_by_code`; `test_law_line_names_two_places` (a review with two governing-law clauses, from the sample); `test_not_covered_first_line_is_cut_at_a_space`; `test_missing_lists_nothing_found_positions`; `test_read_first_hidden_text` (a sample with hidden text); `test_view_of_a_running_review_is_not_ready_to_check`; `test_view_has_no_money_key`; `test_view_is_the_same_twice`; `test_banner_is_playbook_changed_when_the_stored_playbook_differs`; `test_banner_is_null_when_they_match`; and in the contract suite (fake and real): `test_view_after_review_ready`, `test_view_after_set_label_holds_the_check`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli/serve tests/protocol shell -q` passes; `ruff`, `mypy`, `lint-imports` and `copy_lint` are clean.
  - **Rules:** Spec 8.4 and 5 (code picks labels), system design 6.1, Constitution I3 (one bundle), I13.
  - **Depends on:** S12B-M4-T4, and the owner's yes to question 11.

- [ ] **S12B-M5-T1: the sheets of the contract**
  - **Build:** `shell/pages/review.html` (the prototype's `review.html` copied; the named ids stay: `title-pie`, `thumbs`, `pages-toggle`, `page-counter`, `zoom-btn`, `side`, `side-list`, `checked-pie`, `checked-text`, `next-unchecked`, `all-checked`, `review-done`, `tab-labels`, `tab-grey`, `tab-missing`) and `shell/pages/js/review.js`. On load it reads the `review` query (32 hex characters, else `error.html?code=unknown`), calls `get_review` and `get_review_view`, and builds the sheets from `get_review`: for each entry of `review.derived.split` in order, one block `<p class="clause" id="c-ID">` (the id is the clause id with every character outside `A-Za-z0-9.()_-` replaced by `_`; the real id is kept in `data-id`), whose text is `review.derived.read.text` from the clause `span.start` to `span.end` (set with `textContent`); the heading and number come from the entry. Sheets break every 40 clauses, each in a `<section class="page" id="page-N">`. A pin `<button class="pin" data-id="POSITION">` sits in the block of the first clause of each position (`clause_ids[0]`), and a wash class `wash-walk` or `wash-unsure` is set on the blocks of the clauses of the positions of that level. Hidden text spans (`read.hidden[].span`) get the class `hidden-text`. The pages toggle shows or hides `thumbs`; `zoom-btn` cycles 100, 125, 150 percent by a class on the sheets (page only; the text size of Settings is separate). The page keeps no contract text outside the DOM and puts none in a URL.
  - **Files:** `shell/pages/review.html`, `shell/pages/js/review.js`, `shell/page_tests/test_review_sheets.py`, and `PAGES` of the inert test gains `review.html`.
  - **Tests first:** `test_one_block_per_clause`; `test_block_text_is_the_clause_span`; `test_clause_id_with_odd_characters_is_safe` (an id `a b"c` gives a safe element id and the real `data-id`); `test_pin_sits_on_the_first_evidence_clause`; `test_walk_away_and_unsure_have_a_wash`; `test_hidden_text_is_marked`; `test_pages_toggle_shows_thumbs`; `test_bad_review_id_goes_to_the_error_page`; `test_hostile_clause_text_stays_text`.
  - **Done when:** the file passes in both browsers.
  - **Rules:** Spec 14.1 row 7, Spec 8.4.
  - **Depends on:** S12B-M5-T0

- [ ] **S12B-M5-T2: the label column**
  - **Build:** `shell/pages/js/review.js` fills the column from the view: the groups `group-walk`, `group-unsure`, `group-acceptable`, `group-preferred` in that order, each with its count and heading; a row shows the pin, the topic and `clause_number`; a pencilled label has the class `pencilled` (dashed stamp; only these are dashed, ADR 0002); a checked row (`check` has a `decision`) has the class `checked`. The pie `checked-pie` shows `checked` of `total` and `checked-text` reads from the words table (the deck's "N of M positions checked"; the key `review.checked` in `words.js`). `next-unchecked` scrolls to and selects the first unchecked position in the order walk-away, unsure, acceptable, preferred; when none is left, `all-checked` shows and `next-unchecked` is hidden. The tabs: Labels (`tab-labels`), Not covered (`tab-grey`: the `not_covered` list with the clause type and `first_line`, and the tick that calls `mark_read {review_id, read}`), Missing (`tab-missing`: the `missing` list, and a collapsed "Searched, nothing found" list that shows each `searches` entry). The state `unsure-heavy` shows when `unsure_heavy` is true. The law line shows `law_line.text` below the groups. The "Read first" rows show when `read_first.hidden_text`, a non-empty `unloaded_documents` or `unedited_starter` is true (states `warn-hidden`, `doc-missing`, `warn-starter`), each with a "Read" button that sets a local read mark in the page (the engine saves no read state for these; the mark is lost on reload, recorded as question 14).
  - **Files:** `shell/pages/js/review.js`, `shell/page_tests/test_review_column.py`.
  - **Tests first:** `test_groups_are_in_order`; `test_group_counts`; `test_pencilled_label_is_dashed_only_when_ai`; `test_checked_row_is_faint`; `test_pie_and_text`; `test_next_unchecked_picks_walk_away_first`; `test_all_checked_state`; `test_unsure_heavy_note`; `test_law_line_text_is_shown_as_text`; `test_not_covered_tick_calls_mark_read`; `test_missing_tab_lists_searches`; `test_read_first_rows`; `test_no_label_is_made_in_the_page` (the page script has no word `walk_away` assigned to a result: a grep test that `review.js` never assigns `level`).
  - **Done when:** the file passes.
  - **Rules:** Spec 14.1 row 7 and 14.2 (Review states), ADR 0002, ADR 0003.
  - **Depends on:** S12B-M5-T1

- [ ] **S12B-M5-T3: the detail panel, "Change it", notes and Undo**
  - **Build:** A click on a pin or a row opens the panel for that position (the prototype's `detail-*` layout, one template). It shows `panel` parts by `part` (`lead`, `source_line`, `what_to_check` and the others the engine returns; an unknown `part` is shown after the known ones in stored order), all through `restore_text` (one call for all the panel texts of the position, and the note) and `textContent`; a stamp with the level word and icon; for a pencilled label the words "AI judgment". The `source_line` sits under the "More" fold. "Show on the page" scrolls to the first evidence clause and marks the evidence span with a `<mark>` made by DOM ranges (`Range.surroundContents` on text nodes; never HTML). The four decisions are buttons: "Looks right" (`looks_right`), "Ask about it" (`ask_about_it`), "Doesn't matter" (`does_not_matter`) and "Change it", which opens `change` (the dialog) with a choice of the four levels, and "Save" calls `set_label {review_id, position_id, decision: "changed", your_label}`. The note box saves on blur with `set_note {review_id, position_id, note}` (a note over 2,000 characters is cut in the box by `maxlength`; empty gives `null`). "Undo" (`change-undo`) calls `undo_label`. After each call the page reads the answer `{status, checked, total}`, updates the pie and, if `status` changed, the Done state (S12B-M5-T4), and refreshes the row from `get_review_view`.
  - **Files:** `shell/pages/js/review.js`, `shell/page_tests/test_review_panel.py`.
  - **Tests first:** `test_panel_shows_each_part`; `test_panel_text_goes_through_restore_text`; `test_ai_label_says_ai_judgment`; `test_source_line_is_under_more`; `test_show_on_the_page_marks_the_evidence`; `test_looks_right_calls_set_label`; `test_change_it_needs_a_level`; `test_change_it_sends_your_label`; `test_note_saves_on_blur`; `test_note_over_limit_is_cut`; `test_undo_calls_undo_label`; `test_after_a_call_the_pie_updates`; `test_hostile_panel_and_note_stay_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 4.4, 14.1 row 7, Spec 8.4.
  - **Depends on:** S12B-M5-T2

- [ ] **S12B-M5-T4: Done, Re-run and Start over**
  - **Build:** The answer's `status` `done` shows the state `review-done` and the "Output" button (to `output.html?review=ID`); `ready_to_check` removes it. "More actions" holds: Re-run (`rerun`: a dialog, then `rerun_review {review_id}`; a refusal `review_running` shows the owner's words; success goes to `running.html?review=ID` after the page saves `ct-seq`, as in S12B-M4-T2); Start over (`start-over`: a dialog, then `delete_review` of the review and `home.html`); the banner `playbook_changed` shows when `view.banner` says so (the state `playbook-changed`, with its words from the deck); the `mixed` banner is not built (question 12). Other items of the More menu (Search commands, Suggestions, Models) are built in M6 and M7.
  - **Files:** `shell/pages/js/review.js`, `shell/page_tests/test_review_done.py`.
  - **Tests first:** `test_done_status_shows_output_button`; `test_undo_hides_output_button`; `test_rerun_asks_then_calls`; `test_rerun_goes_to_running_with_saved_position`; `test_rerun_refused_while_running_shows_words`; `test_start_over_deletes_and_goes_home`; `test_banner_null_shows_none`; `test_playbook_changed_banner_shows`.
  - **Done when:** the file passes.
  - **Rules:** Spec 6.3, system design 15.12 (close rules).
  - **Depends on:** S12B-M5-T3, S12B-M3-T2

- [ ] **S12B-M5-T5: the review on the real engine**
  - **Build:** `shell/page_tests/test_journey_review.py` (marked `pages`), through `real_api.py`: from `review.html?review=ID` of a review run on saved replies, check that the page shows the 10 positions of the sample in the four groups, set every position (`looks_right`), tick the not-covered part, and see `review-done` and the Output button.
  - **Files:** `shell/page_tests/test_journey_review.py`.
  - **Done when:** the test passes in both browsers.
  - **Rules:** Testing strategy section 9.
  - **Depends on:** S12B-M5-T4

### M6: output, writing and suggestions

You can see it work on the real engine: Output builds the message from the ticks, the tone and the names, the message can be edited and rewritten with the AI (on saved replies), the report PDF is saved to a path the user picks, and a clause can be rewritten into a checked suggestion.

- [ ] **S12B-M6-T0: `get_message` says when it rebuilt the message (an engine change)**
  - **Build:** In `src/clause_tracer/cli/serve/handlers_write.py`, `_state` also returns whether it rebuilt (`stale` was true or the request asked a change): change its return to `tuple[MessageState, bool]` and add the key `"rebuilt": rebuilt` to the result of `get_message`, `edit_message` and `build_message` (`{"message": ..., "rebuilt": bool}`). `rebuilt` is true for `get_message` only when the stored message was stale (the labels changed) and not when it was missing for a first view. Update `docs/system-design.md` 6.1, the serve README and `tests/protocol/fake_engine.py`. Owner decision needed with question 11 (the same kind of change).
  - **Files:** `src/clause_tracer/cli/serve/handlers_write.py`, its tests, `tests/protocol/fake_engine.py`, `docs/system-design.md`, `src/clause_tracer/cli/serve/README.md`.
  - **Tests first:** `test_get_message_first_view_is_not_rebuilt`; `test_get_message_after_a_label_change_is_rebuilt`; `test_get_message_twice_is_not_rebuilt`; `test_build_message_with_a_new_tone_is_rebuilt`; contract (fake and real): `test_rebuilt_after_set_label`.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli/serve tests/protocol -q` passes.
  - **Rules:** Spec 4.7 ("labels changed" notice), system design 6.1.
  - **Depends on:** S12B-M5-T5, and the owner's yes to question 11.

- [ ] **S12B-M6-T1: Output, the message**
  - **Build:** `shell/pages/output.html` and `shell/pages/js/output.js`. On load: `get_review_view` (for `positions`, `groups`, `checked`, `total`) and `get_message`. The tabs `tab-message`, `tab-report`, `tab-both`. Message tab: the fields `to` and `from` (names; saved with `build_message {review_id, to_name, from_name}` on blur), the tone choice (`tone-label`; `build_message {review_id, tone}`), the ask list `ask-list` with one checkbox for each entry of the message `ticks` universe and `view.positions` and the unloaded documents (a tick key is `POSITION_ID`, `POSITION_ID::DOCUMENT` or `CLAUSE_ID::suggestion`; the page asks `build_message {review_id, ticks}` with the full list after each change), and the text box `message-text` (editable; saved on blur with `edit_message {review_id, text}`; the text is shown through `restore_text`, and the typed text goes back to the engine as typed). States: `labels-changed` when `rebuilt` is true (a notice; S12B-M6-T0); `nothing-to-ask` when the ask list is empty; `unchecked` (a warning with the count `total - checked` and "Continue anyway"; the unchecked items are never named in the message text, Spec 4.7). The copy button uses `navigator.clipboard.writeText` and shows the toast. The message has no AI wording unless `rewrite-ai` ran.
  - **Files:** `shell/pages/output.html`, `shell/pages/js/output.js`, `shell/page_tests/test_output_message.py`, `PAGES` gains `output.html`.
  - **Tests first:** `test_message_is_shown_as_text`; `test_names_save_on_blur`; `test_tone_change_rebuilds`; `test_untick_sends_the_new_tick_list`; `test_edit_saves_on_blur`; `test_labels_changed_notice`; `test_nothing_to_ask_state`; `test_unchecked_warning_counts`; `test_copy_uses_the_clipboard`; `test_hostile_message_stays_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 4.7, 14.1 row 8.
  - **Depends on:** S12B-M6-T0

- [ ] **S12B-M6-T2: Output, rewrite the message with the AI**
  - **Build:** The button `rewrite-ai` opens its dialog (`rewrite-ai-t`) and calls `rewrite_message {review_id}`. Results by `result`: `rewritten` shows `before` and `after` side by side as text and "Use it" (`edit_message {review_id, text: after}`); `not_allowed` shows the owner's words for the `reason` (a `reason` with no words goes to `error.html?code=reason`); `failed` shows the failed state; `needs_confirmation` shows the count and a "Yes, continue" that calls `update_draft`-free: it is **not built** here (the count only is shown with the words; question 15). An error `sending_closed` shows the words of S12B-M3-T2. The wait shows the state `checking`.
  - **Files:** `shell/pages/js/output.js`, `shell/page_tests/test_output_rewrite.py`.
  - **Tests first:** `test_rewritten_shows_before_and_after`; `test_use_it_saves_the_after_text`; `test_not_allowed_shows_words`; `test_failed_state`; `test_needs_confirmation_shows_count`; `test_sending_closed_shows_words`.
  - **Done when:** the file passes.
  - **Rules:** Spec 4.6 and 4.7, Spec 6 (the AI writes only listed text).
  - **Depends on:** S12B-M6-T1

- [ ] **S12B-M6-T3: Output, the report**
  - **Build:** Report tab (`panel-report`): the options `include-notes`, `report-notes`, `report-full`; the button `save-pdf` calls `CT_BRIDGE.saveFile(suggested)` (the suggested name is `REVIEWNAME-summary.pdf` or `-full.pdf`, the name cleaned to letters, digits, `-` and `_`), and with a path calls `build_report {review_id, output: path, format: "summary"|"full", include_notes, force: false}`. An error `output_exists` (the engine's own code; read it in `cli/report_command.py`, and write the real code into the page and its test) shows a dialog "Replace it?" and, on yes, calls again with `force: true`. The answer `{path, notices}` shows the toast and one line for each notice (the words by `notice`; an unknown notice shows no line and goes in the details). The `both` tab (`panel-both`) holds the message and the report on one page. The mark "written by" for AI wording is in the PDF's metadata (stage 11); the page shows nothing about it.
  - **Files:** `shell/pages/js/output.js`, `shell/page_tests/test_output_report.py`.
  - **Tests first:** `test_save_asks_for_a_path`; `test_cancelled_dialog_builds_nothing`; `test_summary_sends_format_summary`; `test_full_sends_format_full`; `test_notes_flag`; `test_existing_file_asks_then_forces`; `test_notices_show_lines`; `test_suggested_name_is_clean` (a review name with `/` and `"`).
  - **Done when:** the file passes.
  - **Rules:** Spec 4.7, system design 6.1 (`build_report` needs an absolute path).
  - **Depends on:** S12B-M6-T1

- [ ] **S12B-M6-T4: suggestions and "Rewrite this clause"**
  - **Build:** On the review page: a "Rewrite" button on a clause opens `rewrite` (the dialog): the positions the clause affects (`rw-positions`, from `view.positions` where `clause_ids` holds the clause), the instruction box `rw-instr` (limit set by `maxlength` to the engine's `_MAX_INSTRUCTION`, which the implementer reads and writes into the page and test), "Rewrite" calls `rewrite_clause {review_id, clause_id, instruction}`. Results by `result`: `saved` fills `rw-before` and `rw-after` from the clause text and `suggestion` (after `restore_text`) and shows "Use as suggestion" (already saved: it closes the dialog) with the re-check labels for information only; `not_allowed` shows words; `needs_confirmation` shows the count (question 15). The "Suggestions" item of the More menu opens `suggestions` (`sug-t`): the list from `get_review` `suggestions`, each with "Edit" (`rewrite_clause`-free: it is not built; the text is shown only; question 15) and "Remove" (`discard_suggestion {review_id, clause_id}` after the `remove-sug` dialog). The state `rewrite-failed` shows on `failed`. "Add a clause from a Missing list item" is **hidden** (owner, 19 Dec 2026): the Missing tab has no such button, with a test.
  - **Files:** `shell/pages/js/review.js`, `shell/page_tests/test_review_suggestions.py`.
  - **Tests first:** `test_rewrite_lists_the_affected_positions`; `test_rewrite_sends_instruction`; `test_saved_shows_before_and_after`; `test_not_allowed_shows_words`; `test_failed_shows_the_failed_state`; `test_suggestions_list`; `test_remove_asks_then_discards`; `test_missing_tab_has_no_add_clause_button`; `test_hostile_suggestion_stays_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 4.6, the owner's decision of 19 Dec 2026 (question 9).
  - **Depends on:** S12B-M5-T5

- [ ] **S12B-M6-T5: the output journey on the real engine**
  - **Build:** `shell/page_tests/test_journey_output.py`: from a Done review on saved replies, open Output, tick and untick, edit the message, build the summary PDF to a temporary path through the fake file dialog, and check the file starts with `%PDF`; then rewrite one clause (saved replies) and see the suggestion.
  - **Files:** `shell/page_tests/test_journey_output.py`.
  - **Done when:** the test passes in both browsers.
  - **Rules:** Testing strategy section 9.
  - **Depends on:** S12B-M6-T3, S12B-M6-T4

### M7: playbooks, customers, settings and help

You can see it work on the real engine: the user lists, previews, imports, edits, saves, exports and deletes playbooks, manages customers, and changes every setting the engine has, and Help and the error page show the owner's words.

- [ ] **S12B-M7-T1: the playbook list and the starter preview**
  - **Build:** `shell/pages/playbooks.html`, `starter-preview.html` and `js/playbooks.js`. The list from `list_playbooks` (`id`, `name`, `side`, `starter`, `customer_id`, `positions`), a search box `playbook-search` (page-side filter on the name; the state `no-match`), the customer filter (`customer-btn`, `customer-menu`, from `list_customers`; a filter in the page), a delete dialog for each non-starter playbook (`delete_playbook {playbook_id}`; the starter has no delete button; an engine error `starter_playbook` shows the words), "Use a copy of the starter" (`starter-preview.html`: `get_playbook {playbook_id: STARTER}` shows its positions as text, then `copy-starter` calls `save_playbook {playbook_id: <new id>, file}` with the same file text and a name the engine takes from the file, and goes to `playbook-editor.html?id=NEW`; the new id is `crypto.randomUUID().replaceAll("-", "")`). The starter's id is the `id` of the entry with `starter` true.
  - **Files:** `shell/pages/playbooks.html`, `shell/pages/starter-preview.html`, `shell/pages/js/playbooks.js`, `shell/page_tests/test_playbooks.py`.
  - **Tests first:** `test_list_shows_each_playbook`; `test_search_filters`; `test_no_match_state`; `test_customer_filter`; `test_starter_has_no_delete`; `test_delete_asks_then_calls`; `test_copy_starter_saves_a_new_id_and_opens_the_editor`; `test_hostile_names_stay_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 14.1 rows 9 and 10.
  - **Depends on:** S12B-M5-T5

- [ ] **S12B-M7-T2: import and export**
  - **Build:** `playbooks.html` "Import" calls `CT_BRIDGE.pickFile()` and `import_playbook {path}`; the answer is the entry; the states `imported` and `import-failed` (an error `playbook_format` gives `import-failed` with the owner's words; any other error goes to the error page). `import-preview.html?id=ID` shows the entry's `get_playbook` positions as text, with `import-button` ("Keep it": goes to the list) and the file name from the entry. "Export" (the editor and the list) calls `CT_BRIDGE.saveFile(name + ".json")` then `export_playbook {playbook_id, path}`. An imported playbook is marked as untrusted text: every field is shown as text only (Spec 8.4).
  - **Files:** `shell/pages/import-preview.html`, `shell/pages/js/playbooks.js`, `shell/page_tests/test_playbook_import.py`.
  - **Tests first:** `test_import_calls_the_engine_with_the_path`; `test_import_ok_state`; `test_playbook_format_error_state`; `test_cancelled_dialog_imports_nothing`; `test_export_asks_for_a_path`; `test_hostile_imported_field_stays_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 4.8, Spec 8.4 (imported playbooks are untrusted).
  - **Depends on:** S12B-M7-T1

- [ ] **S12B-M7-T3: the playbook editor**
  - **Build:** `shell/pages/playbook-editor.html` and `js/playbook-editor.js`. It loads `get_playbook {playbook_id}`, parses the file text with `JSON.parse` into the page's model (the format is the one `read_playbook_file` reads; the implementer reads `core/playbook.py` and `adapters` for the file keys and writes a table of the keys into `shell/README.md` in the same commit), and shows the fields `pb-name`, `pb-side`, `pb-customer`, the position list and the position form (`pos-topic`, `pos-unit`, `dir-label`, the levels `n-pref`, `n-accept`, `n-walk`, `n-missing`, the yes-or-no controls `yn-yes`, `yn-no`, `pos-why`). It never validates by itself: every edit calls `check_playbook {file}` (the file text built from the model with `JSON.stringify`, keys in the stored order) and shows each returned `{position_id, code}` problem on the field the code names (a table of codes to fields is written from `core/playbook_checks.py` in the same commit, with the words of the deck). "Save" calls `save_playbook {playbook_id, file}` and is disabled while `problems` is not empty. The leave dialog (`leave-dialog`) asks when the model differs from the saved file. "Delete position" asks (`delete-position`) and removes it from the model only.
  - **Files:** `shell/pages/playbook-editor.html`, `shell/pages/js/playbook-editor.js`, `shell/page_tests/test_playbook_editor.py`.
  - **Tests first:** `test_editor_loads_the_playbook`; `test_edit_calls_check_playbook`; `test_problem_marks_the_field`; `test_save_disabled_with_problems`; `test_save_calls_save_playbook`; `test_leave_asks_when_changed`; `test_leave_does_not_ask_when_unchanged`; `test_add_position_adds_a_row`; `test_delete_position_asks`; `test_starter_copy_state_copied`; `test_hostile_playbook_text_stays_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 4.8, system design 6.1 (`check_playbook`, `save_playbook`).
  - **Depends on:** S12B-M7-T2

- [ ] **S12B-M7-T4: customers**
  - **Build:** `shell/pages/customers.html` and `js/customers.js` from `list_customers` (`id`, `name`, `playbooks`): add (`save_customer {name}`), rename (`save_customer {customer_id, name}`), delete with its dialog (`delete_customer {customer_id}`; the answer `{unlinked}` shows the count of playbooks that lost their link), link and unlink from the editor (`link_playbook`). The state `empty`.
  - **Files:** `shell/pages/customers.html`, `shell/pages/js/customers.js`, `shell/page_tests/test_customers.py`.
  - **Tests first:** `test_list_and_counts`; `test_empty_state`; `test_add_calls_save_customer`; `test_rename_sends_the_id`; `test_delete_asks_and_shows_unlinked`; `test_name_over_the_limit_shows_words` (the engine's refusal code, read from `handlers_data.py`); `test_hostile_name_stays_text`.
  - **Done when:** the file passes.
  - **Rules:** Spec 14.1 row 11.
  - **Depends on:** S12B-M7-T1

- [ ] **S12B-M7-T5: Settings**
  - **Build:** `shell/pages/settings.html` and `js/settings.js` from `get_settings`. Every control saves at once with `set_settings {key: value}` for one key: `theme` and `text_size` (also set `window.name` and call `CT.applyTheme` so the page changes without reload), `notify_when_done`, `private_mode_default`, `auto_delete_days` (a lower value first calls `auto_delete_preview {days}` and the dialog `lower-autodelete` shows `would_delete`; "Yes" calls `set_settings`; the answer `deleted` shows the toast), `default_model`, `step_models` (the details `models-details`: one model, or one for each step), `send_why_notes` (`send-notes`). The answer's `applies_at_restart` list shows a one-line note that names the key. "Change key" calls `set_key {key}` (the key never in a URL, a log or a toast); "Remove key" is not built (the engine has no request; question 16). "Delete all reviews" asks, then `delete_all`, and shows the count. `data_dir` and `log_level` are shown (read only) with no control in 12b. The About block shows `app_info()` and the "Check for updates" link: it opens the release page of the project through `open_link` after the Spec 4.3 dialog; the app never contacts GitHub (Spec 8.1). The page's own error states `model-cant` come from the engine's `config` error with the words of the deck.
  - **Files:** `shell/pages/settings.html`, `shell/pages/js/settings.js`, `shell/page_tests/test_settings.py`.
  - **Tests first:** `test_values_come_from_get_settings`; `test_theme_saves_and_applies`; `test_text_size_saves_and_applies`; `test_each_control_sends_one_key`; `test_lower_autodelete_asks_with_the_count`; `test_raising_autodelete_asks_nothing`; `test_restart_note`; `test_change_key_is_not_in_the_url_or_toast`; `test_delete_all_asks_then_calls`; `test_check_for_updates_opens_the_warning_first`; `test_model_cant_state`.
  - **Done when:** the file passes.
  - **Rules:** Spec 14.1 row 12, Spec 4.3, Spec 8.1, ADR 0009 (Python saves theme and text size).
  - **Depends on:** S12B-M7-T4

- [ ] **S12B-M7-T6: Help, and the contract links**
  - **Build:** `shell/pages/help.html` is the prototype's page with its sections as they are (static text from the deck; the sections `how`, `words`, `key`, `sent`, `protected`, `shortcuts`, `legal`, `all-shortcuts`); the legal links open through `open_link` after the Spec 4.3 dialog; `legal` shows the EU AI Act working position as the deck words it (ADR 0016; never says Article 50 does not apply). The third-party licences page is **not** here (12c). Shortcuts: the page script registers the keys that `prototype/app.js` already has (`data-key`) and no more.
  - **Files:** `shell/pages/help.html`, `shell/page_tests/test_help.py`.
  - **Tests first:** `test_every_help_section_is_present`; `test_links_go_through_the_warning`; `test_no_remote_resource_is_loaded` (a request log of the page shows no request that is not `file:`); `test_no_article_50_denial` (the page text has no "does not apply" within 80 characters of "Article 50").
  - **Done when:** the file passes.
  - **Rules:** Spec 4.3, ADR 0016.
  - **Depends on:** S12B-M7-T5

### M8: the real window and the proof

You can see it work on a screen: `python -m clause_tracer_shell --saved-replies FILE` opens a window, runs a whole review on saved replies, and closing the window ends the engine. Linux only (owner, 19 Dec 2026); Windows is 12c.

- [ ] **S12B-M8-T1: the window port and the pywebview adapter**
  - **Build:** `shell/clause_tracer_shell/window.py`. `class WindowPort(Protocol)` with `load(self, url: str) -> None`, `file_dialog(self, kind: Literal["open", "save"], suggested: str) -> str | None`, `show_when_ready(self, timeout: float) -> bool`, `destroy(self) -> None`, `on_closing(self, handler: Callable[[], bool]) -> None`. `class PywebviewWindow` implements it with `import webview` **inside the methods and `__init__`**, never at module level (so the tests run without it): `webview.settings["ALLOW_FILE_URLS"] = False` (see the check in part 4: if the page does not load, stop and ask), `webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True`, `webview.settings["ALLOW_DOWNLOADS"] = False`, `webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False`; `create_window("Clause Tracer", url, js_api=api, width=1280, height=800, min_size=(1000, 650))`; `window.events.before_load += hook` where `hook(window)` reads `window.get_current_url()` and calls `window.load_url(own start page)` when `guard.is_own_page(url, root)` is false; `show_when_ready` waits on a `threading.Event` that the `shown` and `loaded` handlers both set (the two events; the wait is `timeout` seconds and returns false on a timeout); `file_dialog` calls `window.create_file_dialog(webview.FileDialog.OPEN or SAVE, save_filename=suggested)` and returns the first path or `None`. A `FakeWindow` in `tests/` implements the same port for tests. `Dialogs` and `Opener` of S12B-M1-T6 are built on the port: `PortDialogs(port)` and `BrowserOpener()` (`webbrowser.open(url)`, new tab, no other call).
  - **Files:** `shell/clause_tracer_shell/window.py`, `shell/clause_tracer_shell/tests/fake_window.py`, `shell/clause_tracer_shell/tests/test_window.py`.
  - **Tests first:** `test_fake_window_records_the_loaded_url`; `test_show_when_ready_times_out`; `test_port_dialogs_forward`; `test_opener_calls_webbrowser_once` (patched); `test_module_import_does_not_import_webview` (`import clause_tracer_shell.window` leaves `"webview"` out of `sys.modules`); `test_before_load_hook_sends_a_foreign_url_back` (the hook with a fake window whose URL is `https://x.test` calls `load_url` with the start page); `test_before_load_hook_keeps_an_own_page`.
  - **Done when:** the file passes with no `pywebview` installed (`uv sync` without the `shell` group).
  - **Rules:** ADR 0009 amendments (13 Nov 2026 table), Spec 8.4.
  - **Depends on:** S12B-M1-T7, S12B-M1-T6

- [ ] **S12B-M8-T2: the life cycle, the engine command and the passphrase ask**
  - **Build:** `shell/clause_tracer_shell/lifecycle.py`. `def engine_command(saved_replies: Path | None, data_dir: Path | None) -> list[str]`: `[sys.executable, "-m", "clause_tracer.cli", "serve", "--stdio"]` plus `["--saved-replies", str(path)]` when given; the data folder goes in the environment variable the engine reads (the implementer reads `cli/serve/command.py` and writes the real name in the code and the test). `class Shell` with `__init__(self, port: WindowPort, client: EngineClient, api: Api, pages_root: Path)`, `run(self) -> int`: starts the client (`start(app_version)`), loads `boot.html` through `allowed_start_url`, calls `show_when_ready(90.0)` (false: close the engine, return 2 with the error text printed to stderr), sets `on_closing` to a handler that returns true (the window closes; a run is not asked about in 12b: the owner's rule, "closing the app ends the run", is kept by `close`), and on the end of the window calls `client.close(grace=10.0)` and returns its exit code mapped to 0 when the engine ended cleanly, else 1. The ask path: `EngineClient`'s `on_ask` of this app is `Shell._on_ask(ask_id, body)`, which puts the event `{"event": "ask_passphrase" or "ask_new_passphrase" or "ask_yes_no", "ask_id": ..., "context": ...}` in the client's buffer (`EngineClient.post_local(event)`, a new small method added here with its test) and blocks on a `threading.Event` for up to 300 seconds; `Api.answer_ask(ask_id: str, result: dict) -> dict` (a new public method; `test_public_methods_are_exactly_these` gains it) sets the answer. A timeout answers `{"cancelled": true}`. The page side: `boot.js` and `settings.js` listen for the three events and open `<dialog id="passphrase">` (two fields for `new_passphrase`), and call `answer_ask`. Windows job object: **not built** (12c).
  - **Files:** `shell/clause_tracer_shell/lifecycle.py`, `shell/clause_tracer_shell/client.py` (`post_local`), `shell/clause_tracer_shell/api.py` (`answer_ask`), `shell/pages/js/boot.js`, `shell/pages/index.html`, and tests `test_lifecycle.py`, `test_client.py`, `test_api.py`, `shell/page_tests/test_passphrase_dialog.py`.
  - **Tests first:** `test_command_without_saved_replies`; `test_command_with_saved_replies`; `test_run_starts_loads_and_closes` (fake window, the fake engine of M1); `test_slow_window_returns_2_and_stops_the_engine`; `test_close_returns_0_on_a_clean_exit`; `test_ask_reaches_the_page_and_the_answer_returns` (the fake engine's `ask_me`; a thread plays the page); `test_ask_times_out_as_cancelled` (the wait is set to 0.2 s in the test through a constructor argument `ask_timeout`); `test_post_local_gets_a_seq`; `test_answer_ask_for_an_unknown_id_is_refused`; page tests: `test_passphrase_dialog_opens_on_the_event`, `test_new_passphrase_needs_two_equal_fields`, `test_passphrase_is_not_in_the_url_or_the_toast`.
  - **Done when:** the files pass.
  - **Rules:** ADR 0009 (child, stdin end-of-file), system design 6.1 (asks).
  - **Depends on:** S12B-M8-T1

- [ ] **S12B-M8-T3: the start command and the no-port, no-navigation and kill tests**
  - **Build:** `shell/clause_tracer_shell/__main__.py` and `app.py`: `main(argv: Sequence[str] | None = None) -> int` with the options `--saved-replies FILE` and `--data-dir DIR` (`argparse`; no other option); it builds the real parts (`PywebviewWindow`, `EngineClient`, `Api`) and calls `Shell.run()` inside `webview.start(func, http_server=False, private_mode=True, debug=False)`: `webview.start` runs on the main thread and the shell's `run` is its `func`. Without `--saved-replies` the window runs and sending stays closed. Tests that need only the fake window: `test_main_without_pywebview_prints_how_to_install` (patch the import to fail; exit code 2 and one line on stderr). Process tests (no window): `test_no_listening_socket` (start the engine and the `Api` in a child, list its sockets with `psutil`-free `/proc/net/tcp` and `/proc/net/tcp6` parsing on Linux; the child's inodes hold no `LISTEN` entry; the test is skipped on other systems with the reason printed), `test_killing_the_shell_ends_the_engine` (start `python -m clause_tracer_shell.tests.headless` (a 30-line script that starts the real engine through `EngineClient` and sleeps), `SIGKILL` it, and assert the engine process is gone within 15 seconds: the engine ends when its stdin reaches end-of-file), `test_every_navigation_hook_case` (already in T1).
  - **Files:** `shell/clause_tracer_shell/__main__.py`, `shell/clause_tracer_shell/app.py`, `shell/clause_tracer_shell/tests/headless.py`, `shell/clause_tracer_shell/tests/test_app.py`, `shell/clause_tracer_shell/tests/test_processes.py`.
  - **Done when:** the two process tests pass on Linux and skip with a reason elsewhere.
  - **Rules:** Spec 8.4, ADR 0009 (no port), testing strategy section 9.
  - **Depends on:** S12B-M8-T2

- [ ] **S12B-M8-T4: the real-window smoke test**
  - **Build:** `shell/window_tests/test_real_window.py` (marked `window`, run only with `-m window`, skipped when `DISPLAY` is not set or `import webview` fails): it starts `python -m clause_tracer_shell --saved-replies FILE --data-dir TMP` as a child under the display, with the debug port **off** (pywebview's own setting), and drives the page through the **engine only** (the window cannot be clicked from outside without a debug port): the test also starts a second `EngineClient` on the same data folder? No: the data folder is locked by the first engine, so the test instead asks the shell for a test hook that exists only in this test run: environment variable `CT_SHELL_SELFTEST=1` makes `app.main` run `selftest.run(api)` after the first page loads, a function in `shell/clause_tracer_shell/selftest.py` that, through the same `Api` the page uses, runs the whole journey (the 12a helper steps: `set_key`-free on saved replies, `create_draft`, `update_draft` with `confirm`, `start_review`, `next_events` until `review_ready`, `set_label` for every position, `get_review_view` shows `total == checked`), writes `{"ok": true}` to a result file named by `CT_SHELL_SELFTEST_OUT`, and then closes the window. The test asserts the result file, the child's exit code 0 and that the engine process is gone. The variable is read only when `--saved-replies` is given (so a normal window ignores it), and a test proves it: `test_selftest_is_ignored_without_saved_replies`. A second test, `test_the_first_page_is_the_boot_page`, uses `window.get_current_url()` through the same hook to write the URL into the result file and asserts it ends with `/shell/pages/boot.html` or `/pages/boot.html` and starts with `file://`. Screenshots are **not** taken (owner: how CI drives the window is 12c).
  - **Files:** `shell/window_tests/test_real_window.py`, `shell/clause_tracer_shell/selftest.py`, `shell/clause_tracer_shell/tests/test_selftest.py`.
  - **Tests first:** `test_selftest_runs_the_journey_on_the_fake_engine`; `test_selftest_is_ignored_without_saved_replies`; `test_selftest_writes_the_result_file`.
  - **Done when:** `xvfb-run -a .venv/bin/uv run pytest shell/window_tests -m window -q` passes on a machine with `libwebkit2gtk-4.1-0`, `gir1.2-webkit2-4.1` and `xvfb` installed. **This is a heavy run: the lead agent runs it on CI (the job of T5), never on the owner's computer.**
  - **Rules:** System design 15.12 (done when for 12b), memory rule: heavy runs go to CI.
  - **Depends on:** S12B-M8-T3

- [ ] **S12B-M8-T5: the CI job**
  - **Build:** `.github/workflows/window.yml`: runs on `pull_request` and `push` to `main` for the paths `shell/**`, `src/clause_tracer/cli/serve/**` and `pyproject.toml`, and by hand; one job on `ubuntu-24.04`: `apt-get install -y xvfb libwebkit2gtk-4.1-0 gir1.2-webkit2-4.1 python3-gi gir1.2-gtk-3.0 libgirepository1.0-dev libcairo2-dev pkg-config`, the repo's own Python setup the other workflow uses, `uv sync --group shell`, then `xvfb-run -a .venv/bin/uv run pytest shell/window_tests -m window -q`. The job is **not** in the required checks until the owner says so. The Windows job is 12c.
  - **Files:** `.github/workflows/window.yml`.
  - **Done when:** the job is green on the pull request of this milestone (the lead agent reads it with `gh run`).
  - **Rules:** Constitution (CI runs the checks), memory (heavy runs on CI).
  - **Depends on:** S12B-M8-T4

- [ ] **S12B-M8-T6: the docs and the close**
  - **Build:** Update, in the same change: `shell/README.md` (how to start the window: `.venv/bin/uv run --group shell python -m clause_tracer_shell --saved-replies FILE`), `shell/clause_tracer_shell/README.md` (every file and shape), `docs/system-design.md` 3.2 and 15.12 (12b done; the text-sheets decision), `README.md` and `AGENTS.md` (the status lines), `docs/testing-strategy.md` section 13, `docs/plans/README.md` (this plan's row and the open lists), the memory files `stage12-planning-status.md`, and part 9 and part 10 of this plan. List in part 9 what 12c needs: PyInstaller with `shell/pages` in `_internal/`, the Windows job object, the Windows window driving, the uninstall flow, the licences page, the code signing, the page pictures, "Add a clause from a Missing list item", `rename_review`, the read marks of the Read first rows.
  - **Files:** as listed.
  - **Done when:** `scripts/copy_lint.py` passes and the owner has been told what was built and what 12c needs.
  - **Rules:** [WRITING_DOCS.md](../../WRITING_DOCS.md) section 9.
  - **Depends on:** S12B-M8-T5

## 6. Open questions

| # | Question | Needed by task | Recommendation (if any) | Answer | Decided by |
| --- | --- | --- | --- | --- | --- |
| 1 | Eight milestones, not six, and the tasks of M5 to M8 written later. Is that accepted? And who approves the late tasks? | The plan as a whole | Accept; the lead agent writes and reviews the late tasks and pauses only for owner tables (option b) | Accepted, option b: the lead agent writes and reviews the tasks of each late milestone with the advisor and goes on, and stops only for owner tables, words and paid runs | Owner, 19 Dec 2026 |
| 2 | A new import rule: "the shell never imports the engine" (`pyproject.toml`). AGENTS.md says leave the contracts as they are. May a contract be added for the new folder? | S12B-M1-T2 | No contract (the shell tests must import the engine); an `ast` test keeps the separation | No new contract; the test of S12B-M1-T2 | Owner, 19 Dec 2026 |
| 3 | How events reach the page: polling with `next_events(after)` over numbered events in a buffer (the call waits up to 25 seconds) instead of `evaluate_js`. | S12B-M1-T6, S12B-M2-T3 | Polling: it needs no `eval` from Python, and the fake api of the page tests can supply it | [Part 3](#decisions-used-by-milestone-1) | Planner (goal: testable pages, system design 3.2) |
| 4 | Theme and text size are the engine's settings, and `window.name` carries them from page to page. | S12B-M3-T3 | Yes: one place for settings; `app.js` already uses `window.name` | [Part 3](#decisions-used-by-milestone-1) | Planner (goal: ADR 0009, Python saves the two choices) |
| 5 | What does the first stage of the running screen show? Spec 14.1 says "Reading the pages (step 5)", but step 5 ran before the privacy check. | S12B-M3-T2, S12B-M4-T3 | Show the first stage the engine reports (`step_started` with its name) and nothing about "pages" | | Owner (words, system design section 13) |
| 6 | The Rename control of Home has no engine request. Hide it in 12b, or add `rename_review` to the protocol? | S12B-M3-T4 | Hide it in 12b and list a protocol addition for later | | Owner (spec change) |
| 7 | Paste a contract as text: the prototype has it and Spec 4.2 lists it, but `create_draft` takes only a file path (12a part 9). Add `text` to `create_draft`, or hide the paste tab in 12b? | S12B-M3-T0 | Add it, with a contract test; hiding it breaks the spec | Add it, as S12B-M3-T0. Recorded in system design 6.1 in that task | Owner, 19 Dec 2026 |
| 8 | If the socket guard (`--disable-socket`) stops Playwright, may the page tests use the `enable_socket` mark? | Check 4 of part 4 | Yes, for `shell/page_tests` only | | Planner, if needed |
| 9 | "Add a clause from a Missing list item" (Spec 4.6) is not built in the engine (12a question 8). It stays unbuilt in 12b. | S12B-M6 | Leave it, with a named home | Not built in 12b. Home: a short stage after 12c and before the first public release (named in the plans README and Spec 4.6). The M6 page hides the control | Owner, 19 Dec 2026 |
| 11 | Two engine changes the shell needs: a new request `get_review_view` (the final labels, panel texts, law line, groups and counts; `get_review` does not hold them and the shell may not make a label) and a `rebuilt` flag on `get_message`. May 12b change the engine for them? | S12B-M5-T0, S12B-M6-T0 | Yes: the alternative is a copy of the label rules in the shell, which breaks Spec 8.4 | Yes: S12B-M5-T0 and S12B-M6-T0 change the engine | Owner (engine, protocol) , 19 Dec 2026 |
| 12 | The banners "playbook changed" and "mixed privacy settings" (Spec 14.1 row 7): which rule decides each? The engine has no function for either. | S12B-M5-T4 | `playbook changed` when the stored playbook of the review's `playbook_id` differs from its snapshot; `mixed` when the privacy mode of the review differs from the mode of the sent steps. Until you answer, no banner shows | Accepted for `playbook changed`: built in S12B-M5-T0 as the stored playbook differing from its snapshot. `mixed` is not built in 12b, because the privacy mode of each sent step is not in a record the engine sends; listed for 12c | Owner (spec) , 19 Dec 2026 |
| 13 | The `labels-changed` notice of Output needs `rebuilt` (S12B-M6-T0). | S12B-M6-T0 | Covered by question 11 | Covered by 11 | Owner, 19 Dec 2026 |
| 14 | The "Read" marks of the Read first rows (hidden text, unloaded document, unedited starter) have no engine request, so the mark is lost on reload (Spec 14.1 says the read state is saved per review). Add `mark_warning_read` to the engine, or accept the page-only mark in 12b? | S12B-M5-T2 | Accept the page-only mark in 12b; list the request for 12c | Accepted: page-only mark in 12b; `mark_warning_read` listed for 12c | Owner (spec) , 19 Dec 2026 |
| 15 | Three things that the engine does not offer: confirm a new personal item in a rewrite (`needs_confirmation` gives a count only), edit a saved suggestion, and rename a review. 12b shows the count and the words, shows a suggestion as text only, and hides Rename. | S12B-M6-T2, M6-T4, M3-T4 | Accept for 12b; list them for 12c | Accepted for 12b; the three are listed for 12c | Owner, 19 Dec 2026 |
| 16 | Settings has "Remove key" but the engine has no request for it. Hide it in 12b? | S12B-M7-T5 | Hide it; list it for 12c | Accepted: hidden in 12b; listed for 12c | Owner, 19 Dec 2026 |
| 10 | The words of S12B-M3-T2. | S12B-M3-T2 | The lead agent prepares the draft | | Owner |

## 7. Done when

- [ ] Every task above is ticked.
- [ ] `scripts/check.sh` passes with no errors (CI runs it).
- [ ] Each touched README records its shapes (Constitution S3): `shell/README.md`, `shell/clause_tracer_shell/README.md`, `scripts/README.md`, `prototype/README.md` (one line: the shell copies the assets).
- [ ] Every promise the stage touches has its test (Constitution T13): untrusted text stays inert (S12B-M2-T4, T6), navigation is refused (S12B-M1-T7, M8), no port is opened (M8), no money figure on the running screen (S12B-M4-T3), sending stays closed (M8).
- [ ] The real window runs a review on saved replies on Linux under a virtual display (system design 15.12, "Done when" for 12b).
- [ ] The lines that state the project's status are updated (AGENTS.md, README.md, testing strategy section 13, [the README's lists](README.md#open-questions-gaps-and-known-limits)).
- [ ] The owner has been told what was built, and what 12c should know.
- [ ] Every deviation is recorded in part 10, and part 9 sums them up.

## 8. Change log

| Date | Change | Why |
| --- | --- | --- |
| 19 Dec 2026 | The plan is written as a Draft: milestones 1 to 4 in full, 5 to 8 as outlines. | The late milestones need the real data shapes of M3 and M4 (README, "One milestone at a time") |
| 19 Dec 2026 | Owner answers to questions 11 to 16 recorded (all accepted as recommended). | Owner, 19 Dec 2026 |
| 19 Dec 2026 | Tasks of M5 to M8 written in full (owner request). Found that `get_review` holds no final label: added S12B-M5-T0 (`get_review_view`) and S12B-M6-T0 (`rebuilt`), questions 11 to 16. | The shell may not make a label (Spec 8.4); the late milestones need these engine changes |
| 19 Dec 2026 | Owner answers to questions 1, 2, 7 and 9 recorded. S12B-M1-T2 is now a test, with no new import contract. S12B-M3-T0 added (pasted text). Events are numbered and buffered (`events_after`, `next_events(after)`, `event_position`). The warning and error tables of S12B-M3-T5 are written from the real codes. | Owner answers; two faults found in review (lost events on a page change, and a warning table the implementer would have had to invent) |

## 9. Notes for the next stage

Filled in when the stage is done.

## 10. Deviations from the plan

| Date | Task | What the build does differently | Why | Behaviour changed |
| --- | --- | --- | --- | --- |
| None | | | | |
