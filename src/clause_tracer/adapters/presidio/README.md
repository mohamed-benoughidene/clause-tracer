# adapters/presidio

## Purpose
Fit personal-data detection (Presidio, on the user's computer) to a port defined in `core`.

## Spec
`docs/spec.md` sections 8 and 9.

## Input shape (planned)
Calls shaped by the port in `core`.

## Output shape (planned)
Results shaped by the port in `core`.

## Depends on
core only.

## Run alone
`.venv/bin/uv run python -m clause_tracer.adapters.presidio` prints that it is not built yet. When it is built, it runs alone against a sample, with no real key and no real contract (Constitution S1).
