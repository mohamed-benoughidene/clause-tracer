# adapters

## Purpose
Fit real outside tools (OpenRouter, Presidio, storage, keyring) to the ports defined in core. `keyring` and `storage` are built in stage 6, `presidio` in stage 7; `openrouter` comes later.

## Spec
`docs/spec.md` sections 8 and 9.

## Shapes
Each adapter folder's README gives its shapes: [storage](storage/README.md), [keyring](keyring/README.md), [presidio](presidio/README.md). `openrouter` is not built yet.

## Depends on
core only.

## Run alone
`.venv/bin/uv run python -m clause_tracer.adapters`
