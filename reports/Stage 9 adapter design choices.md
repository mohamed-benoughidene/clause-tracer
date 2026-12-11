# The built position prompt cannot be cached, and a failed AI call does not stop a review

11 Dec 2026. Research for the plan of build stage 9 ([system design 15.9](../docs/system-design.md#159-stage-9-the-openrouter-adapter-and-the-first-real-run)).

Two things in the built code must be settled before the first paid run. The position prompt puts the changing text before the contract, so the AI service cannot reuse the contract from its cache. Every step treats every AI error as "unsure", so a wrong key or an empty account does not stop the review.

An error can also arrive with HTTP status 200, and a status 402 can mean "wait". The test method and the key storage are already decided in the repo.

Each question has a recommendation, the main alternative, the goal it serves and a mark: **answered** (the planner decides, or the docs already do) or **needs the owner** ([who answers a question](../docs/plans/README.md#who-answers-a-question)). Recommendations are not decisions.

## 1. Findings that change the stage

### F1. The contract cannot be cached in the position calls

[System design section 7](../docs/system-design.md#7-caching-resume-and-cost) says: system text first, the contract block next, the per-position task last. The built prompt `match_position_v1.txt` puts the position's topic and its level sentences before the clause list, and sends all of it as one user message. A cache reuses only an identical start, so each position call pays the full price for the contract.

The paid probe (tag `spike-local-archive`, `spikes/paid-probe/`) put the contract block first with a cache marker. A later call then read 23,807 of 23,845 input tokens from the cache. On Sonnet 5.5, the first call cost $0.060 and the next cost $0.0033, with a different task and reply length. The testing strategy says to stop and re-plan if caching misses ([7.5](../docs/testing-strategy.md#75-budget)).

An Anthropic model needs the marker to cache ([OpenRouter, prompt caching](https://openrouter.ai/docs/guides/best-practices/prompt-caching)), and Haiku 5.5 and Sonnet 5.5 cache nothing shorter than 512 tokens. The sample contract (about 1,000 words) is above the 512-token minimum, so the first run can show whether caching works. The first call of a review writes the cache, so it is not a miss. F1 costs little on the sample and much on a long contract.

Only the position calls send the whole contract. Extraction and judging send the matched clauses, and the other matching calls send batches. The estimate in system design section 7 assumes that every call sends the whole contract, so both of its ends need a second look.

### F2. Every AI error becomes "unsure"

`matching.py`, `extraction.py`, `judging.py`, `clause_types.py` and `ai_text.py` catch every `ModelServiceError`. That covers a bad key, no credit, no private model and a rate limit. [System design 8.2](../docs/system-design.md#82-retries) and Spec 6.2 say the review becomes Interrupted. With a real client, a bad key would give a finished report of unsure labels.

### F3. Errors that a status check misses

From OpenRouter's [errors](https://openrouter.ai/docs/api_reference/errors-and-debugging), [limits](https://openrouter.ai/docs/api_reference/limits), [overview](https://openrouter.ai/docs/api_reference/overview) and [capping keys](https://openrouter.ai/docs/guides/best-practices/capping-shared-agent-keys) pages:

- A `200` reply can hold only an `error` object, or a choice with `finish_reason: "error"` and part of the text.
- `finish_reason` is one of `stop`, `length`, `content_filter`, `error` and `tool_calls`.
- A `402` carries `error.metadata.limit_source`. `openrouter_in_flight_budget` means "wait for `Retry-After` and retry". `openrouter_key_limit` and `openrouter_credits` mean no money.
- A `403` can be a key limit ("Key limit exceeded"), a content policy block (`error_type` `content_policy_violation` or `refusal`), a guardrail block (`metadata.patterns`) or a permission fault.

### F4. Reasoning cannot be turned off

On Haiku 5.5 and Sonnet 5.5, reasoning tokens count against `max_tokens`, and a request to turn reasoning off is refused ([OpenRouter, Claude 5.5 migration](https://openrouter.ai/docs/cookbook/evaluate-and-optimize/model-migrations/claude-5-5)). The probe sent no reasoning setting with `max_tokens` 300, and its eight replies each used 0 reasoning tokens. Those were extraction tasks. A judge call may reason more, so this is a thing to watch, not a fault. The zero-retention endpoints at Google Vertex list the `reasoning` parameter for both models.

## 2. Technical questions

| Question | Recommendation | Main alternative | Goal | Mark |
| --- | --- | --- | --- | --- |
| How is the API key given? | A command that reads it from a hidden prompt, with a standard-input option for scripts. Never a command argument. An empty stored value means "no key". It is stored through the existing `secret_store_for` | An environment variable | Spec 8.3 | answered (command words: owner) |
| How do the four privacy fixes work on the command line? | Options on the `privacy` command that act on the saved, encrypted list | An editable list in a text file, as `git rebase` does. Rejected: it writes real names to disk without encryption | Spec 8.3, privacy | answered (words: owner) |
| How are errors retried and named? | The table in section 2.1 | Retry every 5xx | Spec 6.2, ADR 0005 | answered |
| How is the adapter tested? | `httpx2.MockTransport` with a handler that refuses an unrecorded request and reports an unused reply. Redact named fields in recorded replies, and extend `tests/test_leaks.py` | A library such as `pytest-httpx` or VCR.py. Rejected: ADR 0005 and testing strategy 6.4 already decide this | Testing strategy 6.4 and 8 | answered |
| What happens to a cut or filtered reply? | The adapter raises an existing error, so `core` does not change. The step asks once more, then the item is unsure | A `finish_reason` field in `AiReply` | Spec 6.2 | answered |
| Which models run? | Sonnet 5.5 as the default setting, Haiku 5.5 for the first run | None | ADR 0010, testing strategy 7.5 | answered |
| Where do prices come from? | `/api/v1/models` | A price file in the repo. Rejected: prices change weekly | Spec 9 | answered |
| What does Re-run ask? | The same typed party details question as the first review | None | Spec 6.3 | answered (words: owner) |
| Which words win for known names in typed text? | A one-word name matches in any case. Stage 8 built this (decision D19) | None | privacy | answered |
| `law.two.any`, `[TO]` inside a topic, `rerun.py` imports | Fix all three (owner, 11 Dec 2026). Today only the first governing-law clause is read, so a contract with two laws shows one. The two-law sentence also needs a `subject` slot that nothing fills | None | Never guess | answered |

### 2.1 Error mapping

The adapter tries 3 times only where the second column says so, and waits as long as `Retry-After` asks (seconds or a date). The error names are the classes in `core/errors.py`.

| What arrives | 3 tries | Error |
| --- | --- | --- |
| No connection | yes | `NetworkUnavailableError` |
| Timeout, or `408` | yes | `ModelTimeoutError` |
| `429` | yes | `RateLimitedError` with the wait |
| `402`, in-flight budget | yes | `RateLimitedError` with the wait |
| `402`, any other source | no | `NoCreditError` |
| `403` "Key limit exceeded" | no | `NoCreditError` |
| `403` content policy or guardrail block | no | `ModelReplyInvalidError` |
| `403`, any other | no | `InvalidApiKeyError` |
| `401` | no | `InvalidApiKeyError` |
| `404` or `503` in private mode | no | `NoPrivateModelError` |
| `404` outside private mode | no | As any other `4xx` |
| `502`, or `503` outside private mode | yes | `NetworkUnavailableError` |
| Any other `4xx` (a wrong model id, a refused parameter) | no | Stops the review. No class fits, so it needs a new code and words (Q2) |
| Any other `5xx` | yes | `NetworkUnavailableError` |
| `200` with `error` | as for `error.code` | as for `error.code` |
| `finish_reason` `length` or `content_filter`, or an unreadable body | no | `ModelReplyInvalidError` |

## 3. Questions that need the owner

| Id | Question | Recommendation | Main alternative | Goal |
| --- | --- | --- | --- | --- |
| Q26 | The position prompt breaks the cache (F1) | A new prompt version with the contract part before the task part. The adapter sends consecutive parts of one role as one message and marks every part except the last, which is the shape the probe tested. No `core` shape changes. The saved test replies of the sample need an update, because the request changes | A marker field on `PromptMessage` | Budget, Spec 9 |
| Q2 | Which failed calls stop the review? (F2) | Each step handles only a broken reply (one retry, then unsure). Every other failure goes up to the runner, which already marks the review Interrupted and resends the call on resume. That includes a network failure, as Spec 6.2 says, and a refused request, with new words | A network failure stays "unsure", and Spec 6.2 changes | Never guess |
| Q3 | A known name written with a look-alike letter is not hidden | Match names on a form where look-alike letters count as Latin letters. Not yet tried | Keep it as a known limit, with the upload warning only | Privacy |
| Q9 | Where does the spend cap live? | Only in the runner for paid tests, as testing strategy 7.5 says. Each run gets its own cap ($0.25 for step 1), inside $4.75 in total (owner, 11 Dec 2026). The total is saved outside the repo folder | A cap in the app for all users (changes Spec 9) | Budget |
| Q20 | A call with no reported cost, or a model with no known price | In the paid runner, count it at the highest possible price, and refuse a model with no price. The app's estimate keeps counting unpriced calls | Count it as zero and show the number of such calls | Budget |
| Q23 | Who runs paid calls, and is there a second limit? | The owner runs them on the owner's own computer and types the key. The owner also sets a $1 credit limit on that key at OpenRouter | Run them in CI with a stored secret | Money, privacy |
| Q18 | What does the first paid run include? | Only step 1 of testing strategy 7.5: the sample contract on Haiku 5.5, under $0.25. Each gated check needs its own yes later | Add the gated checks to the first run | Budget |
| Q1 | Does the app check the provider against the zero-retention list? | Not in the app in this stage. The app records the provider of each call, and the paid runner compares it with the list | The app checks every call (a new request in Spec 8.1) | Spec 8.2 |
| Q4 | The values stage 8 guessed: batch size 15, reply limit 2000, wording, two pair calls | Keep them for the first run. Send no reasoning setting (F4). Watch reply sizes and cut replies, then change | Set a low reasoning effort now | Budget |
| Q11 | When is a name marked as doubtful? | The five rules of the [privacy finder report](Privacy%20finder%20design%20choices.md), which never change what is hidden. Without the fifth rule's extra hiding | Fewer rules | Privacy |
| Q13 | Can private mode be turned off on the command line? | An option for one review, which asks once | Only the setting | Spec 8.2 |
| Q17 | The other stage 8 leftovers | Fix all three: a dropped panel sentence, a dropped clause type, owner files outside the cache key. Fix the dropped sentence before the two-law work, so a missing slot fails loudly | Fix only the cache key | Never guess |
| L1-L4 | The four [company-name gaps](../docs/plans/README.md) | Fix them before any real contract is sent. The sample run uses invented names that none of the four touches | Fix them before the sample run | Privacy |
| Q27 | A name that the user adds, and the party details, are real names | Decided (owner, 11 Dec 2026): the app asks for them at a prompt or reads standard input, and never takes them as a command argument | None | Privacy |
| Q24 | ADR 0010 names the wrong tag for the paid probe | Correct it to `spike-local-archive` | None | Docs |
| Q25 | Words for the new commands and errors | The planner drafts, the owner approves | None | ux-copy |

Q16 (more than six milestones) waits for the milestone list. Q22 (account credit) is answered: the app does not show it (owner, 11 Dec 2026).

## 4. Examples from other projects

### The spend ledger

[LiteLLM](https://docs.litellm.ai/docs/proxy/budget_reservation) holds an estimated cost before a call and replaces it with the real cost after. Its page says the budget is not a hard limit by default, and that a request it cannot price takes no hold. [SQLite](https://www.sqlite.org/lang_transaction.html) `BEGIN IMMEDIATE` takes the write lock at once, so the check and the write are one step. An [IronClaw proposal](https://github.com/nearai/ironclaw/issues/2843), not shipped code, checks every budget scope for each call. No source says where to keep the file, or what a failed call costs.

### Secrets on the command line

[Smallstep](https://smallstep.com/blog/command-line-secrets/) shows that an argument can be read by other users and kept in shell history, and prefers standard input. The [Postman CLI](https://learning.postman.com/docs/postman-cli/postman-cli-secrets) offers a hidden prompt or standard input. [gh](https://cli.github.com/manual/gh_auth_login) stores the token in the system store, and falls back to a plain file. [keyring](https://pypi.org/project/keyring/) can return an empty value on some systems.

### Correcting a found list

[`git rebase`](https://git-scm.com/docs/git-rebase) edits a list in a file, and [`git add -p`](https://git-scm.com/docs/git-add) asks about one item at a time. [Presidio's FAQ](https://presidio.dataprivacystack.org/faq/) says its finder can miss items.

### Marking a name that the finder missed

[Acrobat](https://helpx.adobe.com/acrobat/desktop/protect-documents/redact-pdfs/redact-text.html) searches for a term. The user ticks places one by one or takes all of them, chooses whole or partial words, marks them and then applies. [Everlaw](https://support.everlaw.com/hc/en-us/articles/32352533592987-Batch-Redaction) shows sample hits and a count for each term before it applies, and a batch deletion can be undone. [scrubadub](https://scrubadub.readthedocs.io/en/stable/usage.html) takes a list of known names, and its [detector](https://scrubadub.readthedocs.io/en/stable/_modules/scrubadub/detectors/user_supplied.html) can ignore case and skip matches inside a longer word ("Eve" in "Evening"). [Presidio](https://presidio.dataprivacystack.org/analyzer/adding_recognizers/) takes a deny list of words with a request.

For the plan: match whole words by default, and show the number of places for each added name. The privacy list already shows a count of places for each item. No source covers this flow in a command-line anonymiser.

An added name is not a command argument (Q27, owner, 11 Dec 2026), for the reason in "Secrets on the command line": it would stay in shell history in plain text, outside the encrypted store. A prompt or standard input avoids this. The same applies to typed party details.

### The "check this" marks

The [Cour de cassation engine](https://github.com/Cour-de-cassation/moteurNER) lists its doubts for a human checker. It reports a surname of one or two letters, and for two close first names ("Thibaut", "Thibault") it asks whether they are one person. The checker can add, remove or change an item. This supports two of the app's five codes (`SHORT_NAME`, `NEAR_DUPLICATE`), and the screen words "Same person" and "Different person". [Google Sensitive Data Protection](https://docs.cloud.google.com/sensitive-data-protection/docs/likelihood) instead gives each finding one of five likelihood levels, and by default drops the two lowest without showing them. In the app, a mark never changes what is replaced (owner, 11 Dec 2026).

### Words for the new commands

The [Command Line Interface Guidelines](https://clig.dev/) say: never require a prompt, prompt only when input comes from a terminal, confirm before a dangerous action, say what changed, suggest the next command, and use common flag names. The app's `privacy` command already says what changed and suggests the next command. The privacy screen already names the actions (replace, same person, different person, tick), so the commands can use the same words. The final words are an owner task.

### Cache markers

[LiteLLM](https://docs.litellm.ai/docs/completion/prompt_caching.md) and [LangChain](https://docs.langchain.com/oss/python/integrations/chat/anthropic) put `cache_control` on a content block. [Pydantic AI](https://pydantic.dev/docs/ai/capabilities/caching/) uses a separate marker item, and the [Vercel AI SDK](https://ai-sdk.dev/providers/ai-sdk-providers/anthropic) a per-provider options bag. A neutral flag on the message part keeps provider names out of `core` (ADR 0015).

### Retries

The [OpenAI](https://github.com/openai/openai-python/blob/main/src/openai/_base_client.py) and [Anthropic](https://github.com/anthropics/anthropic-sdk-python/blob/main/src/anthropic/_base_client.py) clients read `Retry-After` as seconds or a date. [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html) defines both forms. [AWS](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter) says to limit retries and to retry in one layer only. The OpenAI client ignores a wait above its own cap. Spec 6.2 says to wait as long as the service asks, so the app does not copy that.

### Saved replies in tests

[VCR.py](https://vcrpy.readthedocs.io/en/latest/advanced.html) removes secrets at save time. [pytest-httpx](https://github.com/Colin-b/pytest_httpx) and [RESPX](https://lundberg.github.io/respx/guide/) fail on an unmatched request and on an unused reply. One [report](https://imoskvin.com/blog/redacting-vcrpy-cassettes/) found a general-purpose scrubber redacted too much, and chose named fields.

## 5. Not checked

- No new call was made to the AI service. The probe replies are the only measured data.
- Whether a cache marker on a separate message works was not tried. Whether `httpx2` works with the test libraries was not checked. The recommendation does not use them.
- Q3's name matching was not tried.
- Only the written description of the Cour de cassation engine was read. Its checking screen was not seen.
- No annotation tool that sorts findings by confidence was read.
- The Acrobat and Everlaw pages refuse a plain automated check (code 403). Both were read through a scraper on 11 Dec 2026.
