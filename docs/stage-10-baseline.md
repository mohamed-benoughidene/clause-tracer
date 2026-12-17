# Stage 10 baseline

Numbers, contract ids and position ids only. The case-by-case record stays in the private repository (`runs/`). Written on 17 Dec 2026 from the reports of `base-1`, `base-2`, `base-3` and `glm-1`. The owner accepted `base-3` as the baseline on 17 Dec 2026.

## What was run

| Run | Code | Model | Contracts | Cost |
|---|---|---|---|---|
| `base-1` | before milestone 8 | `anthropic/claude-haiku-5.5` | 10 | $0.28 |
| `base-2` | milestone 8 | `anthropic/claude-haiku-5.5` | 10 | $0.23 |
| `base-3` | milestone 8, second run | `anthropic/claude-haiku-5.5` | 10 | $0.33 |
| `glm-1` | milestone 8, Private mode off | `z-ai/glm-5.3-flashx-legal` | 8 of 10 (stopped at its $1.00 limit) | $0.98 |

All runs: reasoning default, batch size 15, Private mode on except `glm-1`. Spent in total: $1.889 of $4.75 (ledger, 17 Dec 2026). The report gives cost for each contract, not for each step.

## Gates

`base-3` (the latest Haiku run):

- Planted walk-aways: **fail**. Contract-01 position 5 and contract-04 position 10 are unsure. The same gate failed in `base-1` and `base-2`.
- No made-up quote: pass.
- No personal item in a request: pass.
- Every request in Private mode: pass (fails by design in `glm-1`).
- No dangerous false-Missing: pass.
- Numbers correct, at least 90%: **fail**, 19 of 26.
- Yes/no and words labels, at least 90%: **fail**, 34 of 70.

## Rates

| Rate | base-1 | base-2 | base-3 |
|---|---|---|---|
| Numbers correct | 12 of 26 (0.4615) | 18 of 26 (0.6923) | 19 of 26 (0.7308, 0.5392 to 0.8630) |
| Yes/no and words labels | 33 of 70 (0.4714) | 30 of 70 (0.4286) | 34 of 70 (0.4857, 0.3725 to 0.6005) |
| All labels | 51 of 110 (0.4636) | 55 of 110 (0.5000) | 60 of 110 (0.5455, 0.4524 to 0.6354) |
| Unsure labels | 53 of 110 (0.4818) | 45 of 110 (0.4091) | 44 of 110 (0.4000, 0.3133 to 0.4934) |
| Confident wrong | 8 | 11 | 8 |

- **False-Missing:** 0 misses in every run. The report line "110 of 110" counts passes (a known report bug, see [the open problems](stage-10-open-problems.md)).
- **Disagreement rate** (`base-3` against `base-2`, same code and model): 13 of 110 levels differ, 0.1182, 0.0704 to 0.1918. A difference between two runs smaller than this is inside chance.
- **Key changes:** none. The owner checked 14 cases and then stated that all keys are correct (S10-M5-T3). The label match and number accuracy are the same before and after.
- **`glm-1` against `base-2`, the same 8 contracts:** right 49 against 45, unsure 42 against 34, confident wrong 0 against 10.

## Cost and size (`base-3`)

- Cost of a review: $0.0094 (contract-04) to $0.0443 (contract-07); $0.229 for the ten, with one call that has no price. The ledger counted $0.33 for the run, about $0.10 more than the report: the reason is not checked.
- The ten contracts hold 219,596 characters, so the cost is about $0.006 for 1,000 words (6 characters a word).
- Calls: 723. New input tokens: 890,747. Cached input tokens: 871,720. Output tokens: 255,461.
- Largest input of one call: 18,116 tokens.
- `glm-1` cost about $0.12 a contract, six times more than Haiku, and had no zero-retention route.

## AI text

- The owner's marks of the clause types are **not done** (S10-M5-T2, deferred on 17 Dec 2026). The clause-type accuracy and the shares of marks are therefore not measured.
- Longest reason: 209 characters. Reasons over the cap: 0 of 280.
- Texts refused only for `legal`: not counted.
- First-try rates (`base-3`): `clause_type` 28 of 28, `match_position` 109 of 110, `match_clause` 50 of 51, `extract` 75 of 77, `match_pair` 39 of 227 (0.1718), `words_text` 1 of 5.

## Built and injected

Not run (S10-M5-T6 and S10-M5-T7 are dropped from stage 10 by the owner, 17 Dec 2026). The two injected gates are not measured.

## Matching

The batch-size table (S10-M5-T5) is not run. Batch size 15 stays.

## Not measured

Two-column PDF order, low contrast, the undecodable-character level, `#E8`, clause faults, text against PDF (7b), Word footnotes, relations 2 and 3 of testing strategy 7.3, a reference to another clause number that is not changed in an excerpt, the built and injected cases, the batch sizes 10 and 20, the planted walk-aways runs 2 and 3, and the owner's marks of the AI texts.

## Decisions of the owner (17 Dec 2026)

The batch size of 15, the reply limit of 2,000 tokens (4,000 for a cut reply), the length cap of a reason, the word `legal`, the pair retry wording with the level sentence, and the input limits of Spec 13 stay as they are. They are not measured, because the owner dropped the extra checks. They come back with [the open problems](stage-10-open-problems.md).

Accepted baseline: base-3, 17 Dec 2026
