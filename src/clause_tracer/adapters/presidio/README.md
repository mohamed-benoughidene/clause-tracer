# adapters/presidio

## Purpose
Find people and companies in a contract with Presidio, on the user's computer, and return spans only. Implements the `PiiDetector` port of `core`.

## Spec
`docs/spec.md` sections 4.2, 8 and 9. [ADR 0008](../../../../docs/adr/0008-personal-data-detection-bundle.md).

## Input shape
`PresidioDetector.find(text: str) -> tuple[PiiSuggestion, ...]`. The text is the whole contract, in code points.

## Output shape
`PiiSuggestion` holds `span`, `kind` and the source `PiiSource.NER`, never text. The model label `PERSON` becomes `PlaceholderKind.PERSON`; the label `ORGANIZATION` becomes `PlaceholderKind.COMPANY`. Every other model label is named in `LABELS_TO_IGNORE` and is not returned.

It raises `DetectorError` with one of these reasons: `model_missing`, `model_wrong`, `engine_failed`, `not_covered` or `bad_result`. The context holds a reason, a class name and a count, never contract text.

The pinned identity is `presidio-analyzer 2.2.366; spacy 3.8.18; en_core_web_md 3.8.0; config 1`.

## Depends on
core only.

## Run alone
`.venv/bin/uv run python -m clause_tracer.adapters.presidio` prints the pinned engine, model, recogniser list, window and identity.

With `--sample` it does the same, runs the detector on `samples/sample.txt`, and prints `suggestions: N` and one line `kind start end` for each suggestion. It never prints the sample's words. It runs with no network, no key and no real contract (Constitution S1).

## Measured
The model wheel `en_core_web_md` 3.8.0 is 33,480,380 bytes (31.9 MB).

Speed, 7 Dec 2026: `load_and_first_find_seconds=5.643 second_find_seconds=1.811 characters=60000 windows=4`. The first call loads the model; the second call does not. Measured on a CI runner (`ubuntu-latest`), not on a laptop, on the sample text repeated to 60,000 characters, not on a real contract. Windows is not measured. A first number from a user's laptop can replace it later.

## Known limits
- The engine loads on the first call that has text, in the main process. An empty text returns nothing and loads nothing.
- The model must be installed and must be version 3.8.0. A missing or other version stops the detector with `DetectorError`. The adapter never lets Presidio download a model.
- A long text runs in windows of 20,000 characters with an overlap of 1,000. A window breaks after a blank line, a line break, a sentence end or white space, else at the window size.
- Only `SpacyRecognizer` is registered, and a suffix-list fetch is blocked before the first Presidio import.
- The model reads English only.
- The model wheel comes from a web address that only `uv` reads (`[tool.uv.sources]`), so `pip install` of the built package cannot find it on PyPI. Stage 12 decides how the installer carries the model.
