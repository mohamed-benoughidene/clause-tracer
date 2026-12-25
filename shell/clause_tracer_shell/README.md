# `clause_tracer_shell`

The Python package of the shell. It starts the engine, bridges the pages to it, guards navigation and opens the window.

## Shapes

| File | Input | Output |
| --- | --- | --- |
| `__init__.py` | none | the package; `__all__` is empty |
| `__main__.py` | the command line | runs `app.main()` (`python -m clause_tracer_shell`) |
| `py.typed` | none | marks the package as typed |
| `wire.py` | a request or an answer; or one line of UTF-8 JSON | `encode_request` and `encode_answer` give one sorted-key ASCII line; `parse_incoming` gives an `Incoming` (`kind`, `body`) or raises `ProtocolFault` with `not_json`, `bad_type` or `bad_version` |
| `allowed.py` | a method name and its params | `ALLOWED`, the required and optional keys of each engine method a page may call; `check_call` raises `BridgeRefusal` for an unknown method or bad params |
| `guard.py` | a URL and the root of the pages folder | `is_own_page` is true only for a `file://` address with an empty host that is one of the shell's own files (`.html`, `.js`, `.css`, `.svg`, `.webp`, `.png`) inside the root; `allowed_start_url` gives the `file://` address of a page, or raises `ValueError` when it is not an own page |
| `api.py` | a page's bridge call; for the window tabs, the tab id (32 lowercase hex), the title and the page name; for an ask, the ask id and the page's answer | `Api` returns plain dictionaries and never raises to the page. `call` forwards an allowed request to the engine. `next_events` and `event_position` read the events. `pick_file`, `save_file` and `open_link` use the dialogs and the browser. `list_tabs`, `open_tab` and `close_tab` return `{"tabs": [{"id", "title", "page"}]}` in opening order; the tab list lives only in the `Api` object, a bad id or page changes nothing, and a title is cut at 120 characters. `answer_ask` gives the page's answer to the ask that waits for it, or `bad_params` for an unknown ask id `start_state` gives how the start of the engine went (`starting`, `ready` or `failed`, with the code and its reason) |
| `client.py` | the command that starts the engine, an optional env and an optional ask handler | `EngineClient` starts one child process (`start` does `start_begin`, which sends `hello` and does not wait, and `start_finish`, which waits for the answer; the engine can ask for a passphrase before it answers), sends requests and reads replies, events and asks; `events_after` gives the numbered events after a position from a buffer of 2,000; `post_local` puts a shell-made event in the buffer and gives its number; `close` ends the child; `EngineError` carries a code and a context |
| `lifecycle.py` | the saved-replies file or none, and the data folder or none | `engine_command` gives the command that starts `serve --stdio` and, when a data folder is given, the environment of the child (the settings file is written first: `data_dir`, and `default_model` `m1` with saved replies). `Shell` starts the engine and sends `hello`, loads `boot.html` at once (the passphrase dialog is on that page), waits for the answer to `hello` in the background, then waits for the window and closes the engine when the window closes; an engine ask becomes an event (`ask_passphrase`, `ask_new_passphrase`, `ask_yes_no`) and waits for `answer_ask`, or times out as cancelled. Exit code 0 on a clean close, 1 when the engine fails, 2 when the window does not open in 90 seconds In the installed app the engine is the same program (`sys.frozen`). When the start fails, the window stays open and `start_state` gives the reason |
| `window.py` | the pages folder and the bridge facade | `WindowPort` is the shape of a window. `PywebviewWindow` is the real window: it imports `webview` only inside its methods, sets the pywebview settings (`ALLOW_FILE_URLS` off, external links in the browser, no downloads, no debug tools), and a hook on the `loaded` event sends a page that is not the shell's own back to the start page (`loaded_hook`; `before_load` cannot read the page address). `show_when_ready` waits for the `shown` and `loaded` events. `PortDialogs` shows the file dialogs through a port (`PortDialogs(port)` or `use(port)`). `BrowserOpener` opens a link in the system browser |
| `app.py` | the command line: `--saved-replies FILE` and `--data-dir DIR` | `main` returns the exit code: 2 with a one-line message, which holds the reason, when pywebview does not load, else the exit code of `Shell.run`. It builds the real parts and runs them inside `webview.start` (private mode, no debug tools, no HTTP server). `CT_SHELL_SELFTEST` is read by `selftest.enabled`, not by `app.py` itself |
| `selftest.py` | the bridge facade; the environment `CT_SHELL_SELFTEST` (only `1` counts), `CT_SHELL_SELFTEST_OUT` (the result file) and `CT_SHELL_SELFTEST_CONTRACT` (the contract to read) | `enabled` is true only with saved replies and `CT_SHELL_SELFTEST=1`. `answer_asks` answers each passphrase ask of the engine with an invented test passphrase, as the person at the dialog would. `run` makes a draft, confirms it, runs the whole review, makes both PDF reports beside the result file, writes `{"ok": true, "counts": {...}, "url": ...}` or `{"ok": false, "error": ...}`, and closes the window |

The tests in `tests/` are the unit tests of these modules. Its helpers, which the tests and the process tests use, are:

| Helper | What it does |
| --- | --- |
| `engines.py` | `fake_engine_command` gives the command of the fake engine |
| `fake_stdio.py` | a stand-in engine that reads requests and writes replies, events and asks |
| `fake_window.py` | `FakeWindow`, a window that records its calls and answers from its fields |
| `headless.py` | a child that starts the real engine through `EngineClient` and sleeps, for the kill test |
| `real_engine.py` | the command of the real engine on saved replies; it imports the settings helpers from `lifecycle.py` |
