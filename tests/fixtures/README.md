# fixtures

Sample contracts and saved AI replies for the integration and end-to-end tests go here. Samples that one module needs go in that module's `samples/` folder instead.

**Real contracts, real personal data and live API keys never do.**

## The stage 8 replay

`stage8/` holds the saved AI replies of the stage 8 end-to-end replay:

- `stage8/bodies/`: one hand-written reply body for each AI call of the sample run, named `<step>__<key>__<attempt>.json`. The key is the position id, `batch<n>`, `<position_id>__<clause_id>` or `law`; the attempt is 1 for the first request and 2 for a retry.
- `stage8/replay.json`: the request hash to reply text map that the replay fake reads.

Regenerate `replay.json` only with the named command, `.venv/bin/uv run python scripts/record_stage8_fixtures.py`, and read the diff. The bodies do not change when a prompt changes; only the hashes do.

`packaged/` holds the replay of the installed app, which runs the real detector (Presidio). That detector hides a few more words than the fake one of stage 8, so two replies quote other text:

- `packaged/bodies/`: those two replies. Every other reply comes from `stage8/bodies/`.
- `packaged/replay.json`: written only by `.venv/bin/uv run python scripts/record_packaged_replies.py`.

`practice/bodies/` holds the two replies of the practice review about position 10. One of them is wrong on purpose. Every other reply comes from the two folders above. `.venv/bin/uv run python scripts/record_practice_review.py` writes `src/clause_tracer/cli/practice_review/results.json` from them.
