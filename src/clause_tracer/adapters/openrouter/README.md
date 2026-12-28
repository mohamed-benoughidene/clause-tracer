# adapters/openrouter

## Purpose
Fit the AI provider (OpenRouter) to the `AiClient` port in `core`. It builds one request body, sends it, tries again when a new try can help, and returns the exact reply or raises one model-service error. It reads no contract and writes no file.

## Spec
`docs/spec.md` sections 6.2, 8.1 and 8.2. `docs/system-design.md` sections 8.2 and 15.9.

## Input shape
`OpenRouterClient(key, transport=None, sleep, jitter, now, base_url, before_attempt=None, on_failed_cost=None)`:

- `key`: a function that returns the key. It is called on every call, so a changed key applies from the next call. The key is used for one header and kept nowhere else.
- `transport`, `sleep`, `jitter`, `now`: for tests. The defaults are the real network, `time.sleep`, `random.random` and the clock.
- `before_attempt`: a function with no arguments, called before each request, retries included. An error it raises stops the call. The spend guard of the paid tool uses it (S9-M6-T2).
- `on_failed_cost`: a function that takes a `Decimal`, called after a try that failed when the body of the answer names a cost. The spend guard uses it to count the real cost of a reply that the app cannot use.

`complete(request: AiRequest) -> AiReply` takes the `AiRequest` of `core`.

The body holds `model`, `max_tokens`, `stream: false`, `provider` and a strict `response_format` (`json_schema`). Private mode on sends `provider: {zdr: true, data_collection: "deny", require_parameters: true}`. Private mode off sends `provider: {require_parameters: true}`. The body never holds `temperature`, `reasoning`, `plugins`, `tools` or `usage`. The app sets two headers: `Authorization` and `Content-Type`. The HTTP library adds its own standard ones (`User-Agent`, `Accept`, `Accept-Encoding`, `Host`, `Connection`, `Content-Length`); none holds contract text.

Consecutive messages of one role become one message of text blocks. Every block except the last carries `cache_control: {"type": "ephemeral"}`. The schema loses `maxItems` and any `minItems` other than 0 or 1; the step still checks the real limits.

### Why the body has no `reasoning` key

The body does not hold `reasoning`, so the model reasons as its endpoint's default. On 16 Dec 2026 the owner tried `reasoning: {effort: "none"}` on one run of the public sample (review `6e3143a7`, `anthropic/claude-haiku-5.5`, Private mode, cost $0.0109) and compared it with the clean run of 13 Dec (review `0b7c5868`). Output tokens fell from 20496 to 6343, but position 3 went from acceptable to unsure and position 6 got a wrong walk-away label. The run failed the pass rule that the owner had set (positions 1, 3, 4 and 7a keep their level), and the owner reverted the setting. One run on each side cannot show that the setting caused the change. Before anyone tries it again, read [testing strategy 7.5](../../../../docs/testing-strategy.md#75-budget) and the outcome note of milestone 3 in the [stage 10 plan](../../../../docs/plans/stage-10-test-set.md). There is no terminal or app setting for it.

## Output shape
An `AiReply`: the raw body bytes (D8), the text of the first choice, the model and provider used (`"unknown"` when none is named), the generation id and the usage with the cost as a `Decimal` (`None` when absent). A missing or null `cached_tokens` counts as 0. A reply with `finish_reason` `length`, `content_filter` or `error` is returned as it is. A reply with `finish_reason` `length` and a null content has the empty text; any other null content is refused.

`reply_is_cut_off(reply: AiReply) -> bool` reads the raw body and says whether the first choice stopped at the token limit. It returns true only when `choices[0]["finish_reason"]` is `"length"`. A body that is not JSON, has no `choices`, or names another value gives false. It never raises. The runner asks such a reply again once with a larger limit (S10-M6).

Errors, all `ModelServiceError`, with codes and numbers only in their context (never the service's message text, which can echo the request):

| Answer | Error | New try |
|---|---|---|
| no connection, a body that cannot be decoded | `network_unavailable` | yes |
| `5xx`, except the `503` of private mode below | `service_failed` | yes |
| no reply in time, `408` | `model_timeout` | yes |
| `429`, `402` with `limit_source` `openrouter_in_flight_budget` | `rate_limited` (with the wait) | yes |
| `401`, other `403`, a key that is not printable ASCII (nothing is sent) | `invalid_api_key` | no |
| other `402`, `403` "key limit exceeded" | `no_credit` | no |
| `404` or `503` without `Retry-After`, private mode on | `no_private_model` | no |
| `403` policy block | `request_refused` | no |
| a body that is not a reply | `model_reply_invalid` | no |
| any other `4xx` | `request_refused` | no |

A call is at most four requests: the first and three tries more (Spec 6.2). The pause follows `Retry-After` (seconds or a date), or doubles from one second with jitter. A wait longer than 60 seconds is not slept: the error is raised at once. For `429` and a busy `402` it is `rate_limited` with the wait; for `408` and `5xx` it is that answer's own error, without the wait.

## Key check

`check_key(key, *, transport=None, base_url=BASE_URL) -> bool` sends one GET to OpenRouter's key page and reads the HTTP status only. The body holds the account's limit and usage, and it is never read, kept or logged.

| Outcome | When |
| --- | --- |
| Accepted: `True` | The status is 200 |
| Rejected: `False` | The status is 401, or the key is not printable ASCII, and then nothing is sent |
| Not checked: an error | `NetworkUnavailableError` with no connection or a reply that cannot be read, `ModelTimeoutError` on a timeout, and the error of `failure_for_status` for any other status |

## Depends on
core only. `httpx2` (pinned) is the HTTP library.

## Run alone
`.venv/bin/uv run python -m clause_tracer.adapters.openrouter` sends one invented request to a fake service that returns one saved body, and prints the body sent and the reply. No network, no real key.

## Tests
`tests/contract/cases.json` holds the contract suite: each case lists the answers of the service in order and what the client must return or raise. A case's `source` is `recorded` (a real body) or `built` (made by hand in the real shape). `tests/contract/requests/` holds the golden request bodies. `load_cases` also reads `tests/contract/real_cases.json` when the file exists, after `cases.json`: it holds the real replies that `cli.set_fixtures` saved (S10-M3-T1). `tests/contract_run.py` takes the transport as a parameter. A live service cannot be made to give every saved error, so the paid run can play only the success cases live (with a real transport the handler counts nothing, so only the reply fields are compared).
