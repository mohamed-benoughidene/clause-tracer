# Stage 10: the paid test set

13 Dec 2026. The research behind the stage 10 plan: how other projects build a small test set, run paid tests safely and handle weak AI replies. It gives a recommendation for each open question of the planning. A recommendation is not a decision.

**Short version.** Settle the model's hidden reasoning before the first stage 10 run. Keep one way to spend. Find the private test set by a path, not by a git submodule. No published source covers several points, so those are this project's own design choices.

## How far to trust it

Three helpers searched in general terms. Several sources were seen only as a search result snippet or a summary of the page. They are marked "snippet" below. Check a snippet before you build on it.

Checked directly on 13 Dec 2026, in OpenRouter's public model list and endpoint list:

- Claude Haiku 5.5 reasons by default, at effort `medium`. Reasoning is not mandatory, and `none` is a supported effort.
- The Google route lists both `reasoning` and `structured_outputs` as supported parameters.
- Prices on that route are $0.10 and $0.50 per million input and output tokens. Above 100,000 prompt tokens they are five times higher.

## The model's hidden reasoning

The first real run sent no reasoning setting. Its largest reply used 1746 of the 2000 `max_tokens` ([stage 9 plan](../docs/plans/stage-09-openrouter-and-first-run.md), S9-M6-T5). The owner held this decision until the reply sizes were known (question 36 of that plan).

- Reasoning tokens count against `max_tokens` and are billed as output ([OpenRouter, reasoning tokens](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens)). When reasoning uses the whole limit, the reply is empty or cut.
- `reasoning: {"effort": "none"}` turns it off. A model marked as mandatory reasoning rejects it. Haiku 5.5 is not marked so.
- No source says whether "off" works together with a strict reply shape, or how labels change. Only a run can show it.
- In this code, a cut reply fails the reply check and the step asks once more with the same limit. More of the same is unlikely to help.
- The change is small. The adapter adds the setting to the body. The request hash is built from `AiRequest`, not from the body, so saved replay keys do not change. The adapter's body tests change.

**Recommendation:** turn reasoning off, proved first by one run of the public sample, compared with the run of 13 Dec 2026. Pass: the same labels or unsure, no cut reply, no higher cost. Decide before spending step 3, so the baseline and later runs use one setting.
**Alternative:** keep reasoning and raise the limit. More output tokens, and output is more than half of the cost.
**Serves:** the budget, and fewer unsure labels. **Answered** (owner, 13 Dec 2026): try with reasoning off, proved first by the one sample run. That run needs its own yes.

## One bad batch makes every label unsure

On the real run, one unusable reply for one group of 15 clauses made every label unsure, and the command still said "ready to check".

- Common practice is to keep a status for each item, retry only the failed ones with a cap, and say that the result is incomplete (snippets and blogs only).
- A cut reply should not be retried unchanged; a smaller batch or a higher limit is needed ([OpenRouter, errors](https://openrouter.ai/docs/api/reference/errors-and-debugging)).
- No source gives words for an incomplete run.

**Recommendation:** before the paid steps, count the failed groups and record them in the run report, so the baseline's unsure share can be read. Leave the labelling rule as it is: unsure is the safe result. Changing what the user sees is a separate decision.
**Alternative:** also retry in two halves and warn the user now. This changes the retry rule of Spec 6.2 and adds words on screen.
**Serves:** "Never guess", and an honest baseline. Counting in the run report is test tooling: **answered** (planner). A warning at the end of a review: **answered** (owner, 13 Dec 2026), not now. It is a known limit in the `cli` README.

## Batch size 10, 15 and 20

- One preprint found that most models held their accuracy up to batches of 100 ([arXiv 2604.03684](https://arxiv.org/abs/2604.03684), abstract only). No source covers 10 to 20 clauses.
- The measurement planned in step 4 is therefore the only evidence.

**Recommendation:** pass the batch size into the matching step from `cli`, with 15 as the default. The exact signature goes in the plan.
**Alternative:** an environment variable, which hides an input from the request's caller.
**Serves:** Constitution S1. **Answered** (planner).

## The answer keys

- Contract datasets give exact quotes with their place in the text, and a written rule for each question ([CUAD](https://arxiv.org/abs/2103.06268), [ContractNLI](https://arxiv.org/abs/2110.01799); snippets).
- Keys written by one person hide mistakes.

**Recommendation:** code checks that every quote in a key appears in its contract. The owner reads again each row where the app and the key disagree, and changes a key only by hand. The agent writes no expected value.
**Alternative:** a second person labels each row. There is no second person today.
**Serves:** Constitution T11. **Answered** (planner).

## Planted instructions and built absence cases

- Generate each variant by script from a clean document, one change in each, and score it against the clean run ([BIPIA](https://github.com/microsoft/BIPIA), [AgentDojo](https://arxiv.org/abs/2406.13352), [CheckList](https://arxiv.org/abs/2005.04118); snippets).
- Compute the expected answer from the edit, never from a model's reply.
- No source covers the absence cases of contracts.

**Recommendation:** keep the design of testing strategy 7.1 and 7.3. It already follows this pattern. **Answered** (planner).

## Repeats and margins

- For a yes or no share on few cases, the Wilson interval stays between 0 and 1 ([Inspect metrics](https://inspect.aisi.org.uk/metrics.html), read on the page).
- Cases from one document are not independent ([Anthropic, a statistical approach to model evals](https://www.anthropic.com/research/statistical-approach-to-model-evals), read on the page).
- No source defines a "disagreement rate" for this purpose. The plan must: a case disagrees when any two of its runs give different labels.
- The spending table repeats only the planted walk-away cases (step 7). A disagreement rate from those alone does not describe ordinary clauses.

**Recommendation:** report the Wilson interval with each rate, and say that ten contracts are about ten data points.
**Alternative:** an exact (Clopper-Pearson) interval, which is wider.
**Serves:** testing strategy 7.2. **Answered** (planner). **Answered** (owner, 13 Dec 2026): one second run of the ten contracts, from the kept-back money. The three runs of Spec 11 are a release check, not part of this stage.

## Clause-type accuracy

The stage's "Done when" asks for it, but the keys hold labels for positions, not a type for each clause. No source covers this case.

**Recommendation:** the app gives a type only to the clauses that no position covers (ADR 0011). The paid-run report lists each of them with its type, and the owner marks it yes or no, in the read-through column of testing strategy 7.5. Code also counts the share typed "Something else". This checks the headings shown, not whether the list of uncovered clauses is complete.
**Alternative:** drop clause-type accuracy from "Done when" for now.
**Serves:** [ADR 0011](../docs/adr/0011-who-writes-the-words.md) action item 1. **Answered** (owner, 13 Dec 2026): the owner marks each heading right or wrong.

## The paid runner

- A `paid` marker, left out by `-m` in `addopts`, is run by giving `-m paid` on the command line ([pytest markers](https://docs.pytest.org/en/stable/example/markers.html)). This repo already does the same with `real_model`.
- No evaluation tool read here has a spend cap ([Inspect eval sets](https://inspect.aisi.org.uk/eval-sets.html), [promptfoo caching](https://www.promptfoo.dev/docs/configuration/caching)).

**Recommendation:** a `paid` test spends only through the existing `SpendGuard` and the shared `paid-run-total.json`. It never builds its own client. The test set is found by a path argument.
**Alternatives:** an environment variable for the path. A git submodule is ruled out, because it writes the private address into the public repo.
**Serves:** testing strategy 7.5 and privacy. **Answered** (planner).

## Saved replies

- Tools that record replies warn that secrets must be removed before a commit, and that removing request headers alone is not enough ([vcrpy, advanced](https://vcrpy.readthedocs.io/en/latest/advanced.html)).

**Recommendation:** the redaction check of testing strategy 6.5 runs before any reply is saved as a fixture, on the whole body. Replies from the private contracts stay in the private repo, so their replay tests run only on the owner's computer.
**Serves:** testing strategy 6.5. **Answered** (planner).

## The strict reply shape

- A provider's own claim is not proof: check each reply with a validator ([OpenRouter, structured outputs](https://openrouter.ai/docs/guides/features/structured-outputs)).
- No standard test for this exists.

**Recommendation:** a few prompts that ask for a wrong shape, run once through the app's own reply check. This closes action item 2 of [ADR 0010](../docs/adr/0010-starting-models.md).
**Serves:** Spec 6.2. **Needs the owner** (a paid run).

## Still open, not researched

The private repository's creation, the new OpenRouter key and the price and zero-retention check after it, the `cost_usd` lines on standard error, and the other stage 10 rows of [the one list](../docs/plans/README.md#open-questions-gaps-and-known-limits).
