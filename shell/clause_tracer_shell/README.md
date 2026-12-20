# `clause_tracer_shell`

The Python package of the shell. It starts the engine, bridges the pages to it, guards navigation and opens the window.

## Shapes

| File | Input | Output |
| --- | --- | --- |
| `__init__.py` | none | the package; `__all__` is empty |
| `py.typed` | none | marks the package as typed |
| `wire.py` | a request or an answer; or one line of UTF-8 JSON | `encode_request` and `encode_answer` give one sorted-key ASCII line; `parse_incoming` gives an `Incoming` (`kind`, `body`) or raises `ProtocolFault` with `not_json`, `bad_type` or `bad_version` |
| `api.py` | a page's bridge call; for the window tabs, the tab id (32 lowercase hex), the title and the page name | `Api` returns plain dictionaries; `list_tabs`, `open_tab` and `close_tab` return `{"tabs": [{"id", "title", "page"}]}` in opening order; the tab list lives only in the `Api` object, a bad id or page changes nothing, and a title is cut at 120 characters |
| `client.py` | the command that starts the engine, an optional env and an optional ask handler | `EngineClient` starts one child process, sends requests and reads replies, events and asks; `events_after` gives the numbered events after a position from a buffer of 2,000; `EngineError` carries a code and a context |

The tests in `tests/` are the unit tests of these modules.
