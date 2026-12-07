# Stage 7 plan: `adapters/presidio`

| | |
| --- | --- |
| Stage | 7, `adapters/presidio` (with small changes in `core` and `cli`) |
| Status | Done |
| Branch | One branch for each milestone: `feat/core-m1-detector-error`, `feat/adapters-m2-presidio-parts`, `feat/adapters-m3-presidio-engine`, `feat/cli-m4-detector-record`, `feat/repo-m5-planted-set-and-close`. See [the README](README.md), "Branches and pull requests" |
| Accepted on | 6 Dec 2026 |
| Stage outline | [System design section 15.7](../system-design.md#157-stage-7-the-presidio-adapter) |

## 1. Goal

A real `PiiDetector` exists. It runs Presidio with the pinned `en_core_web_md` model on the user's computer, with no network call. It covers a long contract in overlapping windows, returns spans only, and fails with a named error when it cannot cover the text. The `find` step uses it, stores what it found as a raw record, and never asks it again for the same text. A planted-entity set shows that Presidio plus the code finders catch every planted name, company and address.

## 2. Scope

### Builds

- **`core`:** a named detector error, `DetectorError`, with its words (`cli/words.py` and `docs/ux-copy.md`, in the same commit), and the corrected docstring of `PiiDetector.find` (it now raises). A contract suite for `PiiDetector`, run against the fake and, in milestone 3, against the real adapter. The `DetectorFindings` shape of the stored record.
- **`adapters/presidio`:** the pinned configuration, the window planner and the merge of window results (pure), the engine loader with its guards, `PresidioDetector`, the run-alone command and the sample.
- **A test of the loaded engine, model and recognisers** (ADR 0008 action item 3), a test that no network is used, and the pinned dependencies with their licence check.
- **`cli`:** a recording wrapper that stores the detector's findings as a `DETECTOR_FINDINGS` raw record and reads them back on a repeat, the `find` step raised to version 2, the real detector wired in `build_cli_env` without importing Presidio at the top of a module.
- **The planted-entity set** and its integration test (testing strategy section 1 and 7.1): invented names, companies and addresses made by a seeded generator, with offsets computed by code.
- **Two measurements:** the speed of the detector on a 60,000-character text, on CI (S7-M5-T7), and the size of the model wheel, 33,480,380 bytes, which is already measured (section 4) and goes into the module README (S7-M3-T4).

### Leaves to later stages

- **PyInstaller and the bundle** (ADR 0008 action item 4, ADR 0009): stage 12. The adapter reads the model by its package name, so it does not depend on where the installer puts it.
- **The installer's download size in Spec 9** (ADR 0008 action item 6): stage 12. This stage records the model's own size only.
- **A larger model or GLiNER** (ADR 0008 switch rule): only if the planted set shows a gain whose confidence interval excludes zero. This stage does not compare models.
- **Doubt marks, the four privacy fixes and typed party details on the command line:** stage 9, first milestone ([the one list](README.md#work-moved-from-stage-6-to-a-later-stage)).
- **Checking new personal data in rewritten wording** (Spec 6.1): stage 11. The adapter is the same; the call is not built here.
- **The known-names replacer for free text:** stage 8.

## 3. Read first

- [Spec 4.2](../spec.md#42-privacy-check), [Spec 8.1](../spec.md) (every outbound call), [Spec 11](../spec.md) (planted names, companies and addresses) and [Spec 13](../spec.md#13-open-decisions-before-coding) (Presidio speed and download size).
- [System design 15.7](../system-design.md#157-stage-7-the-presidio-adapter), [3.4](../system-design.md#34-core-shapes-for-stage-1) (ports, errors, `RawKind`), [4.2](../system-design.md#42-the-offset-chain), 5.1, 6.4 and 7.
- [Testing strategy](../testing-strategy.md) sections 1 (planted entities), 3 (contract suite), 4 (`adapters` row), 7.1 (planted personal data), 8 (leaks, no telemetry, dependencies), 10 (expected answers), 12 and 13.
- [ADR 0008](../adr/0008-personal-data-detection-bundle.md) with both amendments, [ADR 0004](../adr/0004-code-layout.md), [ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md), [ADR 0013](../adr/0013-test-layers-and-release-gates.md).
- [Stage 4 plan](stage-04-privacy.md), section 9, "For stage 7"; [stage 6 plan](stage-06-store-secrets-runner.md), section 9, "Stage 7 (Presidio)".
- [Constitution](../../Constitution.md), [AGENTS.md](../../AGENTS.md), [GIT_CONVENTIONS.md](../../GIT_CONVENTIONS.md), [`privacy` README](../../src/clause_tracer/privacy/README.md), [`cli` README](../../src/clause_tracer/cli/README.md), [`adapters` README](../../src/clause_tracer/adapters/README.md).
- [The architecture report](../../reports/Clause%20Tracer%20pipeline%20architecture.md) and [the privacy finder design choices](../../reports/Privacy%20finder%20design%20choices.md), for the research behind the detector's place in the chain.

## 4. Checks before starting

Facts below were confirmed on 6 Dec 2026 from Context7, the package metadata on PyPI, the unpacked `presidio-analyzer` wheel and a `uv pip compile` run. Nothing was installed locally.

- [ ] **Stage 6 is closed and `main` is clean.** `git status` is clean on `main` at or after `bdd3b16`, and `scripts/check.sh` passes.
- [ ] **Resolution works on both systems.** `uv pip compile --python-version 3.12 --python-platform windows --only-binary :all:` and the same for `linux`, with `presidio-analyzer==2.2.366` and `spacy==3.8.18`, both resolve with binary wheels for Python 3.12 and 3.13 (checked 6 Dec 2026). The model resolves as the direct URL `https://github.com/explosion/spacy-models/releases/download/en_core_web_md-3.8.0/en_core_web_md-3.8.0-py3-none-any.whl`, kept in `[tool.uv.sources]` (only uv reads that table; the release build uses uv). `preshed` resolves to `3.0.13`, below the `3.0.14` limit that ADR 0008 names.
- [ ] **The model.** `en_core_web_md` 3.8.0 is on GitHub releases, not on PyPI. The wheel is 33,480,380 bytes (31.9 MB). Its metadata names the MIT licence and needs spaCy `>=3.8.0,<3.9.0`. Its pipeline is `tok2vec, tagger, parser, attribute_ruler, lemmatizer, ner`; its NER labels include `PERSON`, `ORG`, `GPE`, `LOC` and `FAC`; `meta["name"]` is `core_web_md`. Its release page lists these training sources: OntoNotes 5 (LDC2013T19), the ClearNLP conversion, WordNet 3.0 and Explosion vectors from OSCAR, Wikipedia, OpenSubtitles and WMT News Crawl. The earlier words "commercial, licensed by Explosion" for OntoNotes were not verified and are removed. WordNet's licence allows commercial use and requires its notice and disclaimer on all copies (Princeton, read 6 Dec 2026). Open question 13 asks the owner about the notice.
- [ ] **Presidio can download a model by itself.** `SpacyNlpEngine.load()` calls `spacy.cli.download` when the model is not installed (read in the wheel, 6 Dec 2026). That is an outbound call, which Spec 8.1 and ADR 0008 option D forbid. The adapter checks the installed model first and raises `DetectorError` with reason `model_missing`; it never lets Presidio download (S7-M3-T2).
- [ ] **`tldextract`.** `import presidio_analyzer` imports `tldextract` through the predefined `EmailRecognizer`, which calls `tldextract.extract`. `tldextract` can fetch the public suffix list over the network on first use. The adapter registers `SpacyRecognizer` only (question 4), so that recogniser is never created. `pytest-socket` blocks any such call in tests.
- [ ] **Logs.** The log handler sits on the named logger `clause_tracer` with `propagate = False` (`cli/logs.py`, read 6 Dec 2026), so the `presidio-analyzer` and spaCy loggers never reach the log file. S7-M4-T4 tests the error path.
- [ ] **Memory.** The "about 1 GB for each 100,000 characters" figure is the text of spaCy's error E088, a rule of thumb from spaCy 2, and not in the documentation; `nlp.max_length` defaults to 1,000,000. Measured on 6 Dec 2026 with spaCy 3.8.7 and `en_core_web_md` (one run, repeated synthetic text): the model needs about 350 MB, and each 100,000 characters add about 0.35 GB (about 65 MB for a 20,000-character window; 1.37 GB for 400,000 characters in one call). The ingest limit `MAX_PDF_CHARS` is 400,000, so one call over a long contract is still not safe, and windows are needed (question 5).
- [ ] **Licence metadata of the new tree.** PyPI metadata shows these texts that the licence check refuses today: `certifi` (`MPL-2.0`), `tqdm` (`MPL-2.0 AND MIT`), `numpy` (`BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`), `regex` (`Apache-2.0 AND CNRI-Python`), `shellingham` (ISC), `blis` (`BSD`) and `requests-file` (`Apache 2.0`). The installed metadata can differ from PyPI. S7-M2-T1 adds these texts, and S7-M2-T2 runs the real check and stops at any name this list lacks. Open question 2.
- [ ] **Typing.** `presidio-analyzer` ships `py.typed`. S7-M2-T2 adds `ignore_missing_imports` overrides for `spacy` and `presidio_analyzer` anyway, and `mypy` runs on the adapter code at that task.
- [ ] **No heavy run on the owner's computer.** The real-model tests carry the marker `real_model` and are left out of the default run (S7-M2-T2). On this computer, run only the one file named in a task, once. The full real-model run, the planted set and the speed test run on CI.
- [ ] **Owner answers.** Open questions 1 to 14 in section 6 each hold a recommendation. A task that "waits on" a question starts only after the owner answers it (the answer is recorded in the last column). The tasks are written with the recommendations.
- [ ] **The Text Anonymization Benchmark look** (ADR 0008 action item 7) is done before S7-M5-T2 (S7-M5-T1).

## 5. Milestones and tasks

Every task is one commit. The footer of the commit is `Task: S7-M1-T1` with the task's own id. Run `scripts/check.sh` before each commit. The full check can run on GitHub, as it did in stage 6.

### M1: the detector error and the contract suite

You can see: `DetectorError` in the error tree with its words, a `PiiDetector` docstring that says it raises, and one contract suite that the fake passes. Branch `feat/core-m1-detector-error`.

- [x] **S7-M1-T1: Add `DetectorError` and its words** (question 1 answered; question 10 answered)
  - **Build:** In `src/clause_tracer/core/errors.py`, after `WrongPassphraseError`, add `class DetectorError(LocalError)` with `code: ClassVar[str] = "detector_failed"` and this docstring: "The personal-data detector could not cover the text. The context holds `reason` and counts only, never contract text. The reasons are `model_missing`, `model_wrong`, `engine_failed`, `not_covered` and `bad_result`." Import and list it in `src/clause_tracer/core/__init__.py` (`__all__`, after `WrongPassphraseError`). Add the row `| \`DetectorError\` | Local | \`detector_failed\` |` to the error table of `src/clause_tracer/core/README.md`.
    **The words go in the same commit,** because `test_every_stage_6_code_has_words` in `cli/tests/test_words.py` walks every `LocalError` leaf and fails without a row (checked 6 Dec 2026), and `test_words_match_ux_copy` compares `docs/ux-copy.md` with `WORDS`. Do this: In `docs/ux-copy.md` section 4.19, add four rows after `storage_corrupt` and before `schema_too_new`, and the same four texts in `src/clause_tracer/cli/words.py` `_WORDS`, with the same keys:
    - `detector_failed` (Exit 5): "The personal-data check couldn’t finish on this computer, so nothing was sent anywhere. Report the code below on GitHub. Code: [code]"
    - `detector_failed` `model_missing` (Exit 5): "The language model that finds names and addresses isn’t installed with this copy of Clause Tracer, so the personal-data check can’t run. Nothing was sent anywhere. Install Clause Tracer again, then run the command again."
    - `detector_failed` `model_wrong` (Exit 5): "The language model that finds names and addresses isn’t the version this copy of Clause Tracer needs. Nothing was sent anywhere. Install Clause Tracer again, then run the command again."
    - `detector_failed` `engine_failed` (Exit 5): "The personal-data check stopped with a fault. Nothing was sent anywhere. Run the command again. If it stops again, report the code below on GitHub. Code: [code]"
    The reasons `not_covered` and `bad_result` use the general row. Run `scripts/copy_lint.py`.
  - **Files:** `core/errors.py`, `core/__init__.py`, `core/README.md`, `core/tests/test_errors.py`, `docs/ux-copy.md`, `cli/words.py`, `cli/tests/test_words.py`.
  - **Tests first:** in `test_errors.py`, add `DetectorError` to the existing parametrised tables, with code `detector_failed` and parent `LocalError`. New: `test_detector_error_context_is_read_only` (`DetectorError({"reason": "model_missing"}).context["reason"] == "model_missing"`; assigning to `.context["x"]` raises `TypeError`); `test_detector_error_text_is_the_code` (`str(DetectorError({"reason": "engine_failed"})) == "detector_failed"`). In `cli/tests/test_words.py`: `test_detector_failed_has_words_for_every_reason` (for each of `None`, `"model_missing"`, `"model_wrong"`, `"engine_failed"`, `"not_covered"`, `"bad_result"`: `words_for(*words_key(DetectorError({"reason": r} if r else {})), {"code": "detector_failed"})` is non-empty, and holds none of `Karim`); `test_not_covered_uses_the_general_row` (`words_for("detector_failed", "not_covered", {"code": "x"})` equals the general row's text). `test_detector_error_words_key_names_the_reason` (`words_key(DetectorError({"reason": "model_missing"})) == ("detector_failed", "model_missing")`, which proves that `variant_of` reaches the reason rows). The existing `test_words_match_ux_copy` and `test_every_stage_6_code_has_words` must pass as they are.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/core/tests/test_errors.py src/clause_tracer/cli/tests/test_words.py` passes, `.venv/bin/uv run python scripts/copy_lint.py` exits 0 and `scripts/check.sh` exits 0.
  - **Rules:** I5, I6, I7 (errors carry codes and ids, no contract text), S3; [ux-copy 1.1](../ux-copy.md#11-signs-of-machine-made-text); AGENTS.md ("app speaks in the third person"); questions 1 and 10.
  - **Depends on:** None

- [x] **S7-M1-T2: Correct the `PiiDetector` docstring** (waits on question 1)
  - **Build:** In `src/clause_tracer/core/ports.py`, change the `find` docstring of `PiiDetector`. `Raises:` becomes "DetectorError when the detector cannot cover the whole text. It returns nothing then, and the caller does not catch it." Add to `Output:` "Offsets are code points of exactly this text. Spans only, never copied text." Keep the other lines. In `docs/system-design.md` section 3.4, in the `PiiDetector` row of the ports table (line "Behind the code finders (ADR 0008)"), append " It raises `DetectorError` when it cannot cover the text." In section 15.7, replace the sentence "The docstring of `PiiDetector` in `core/ports.py` says \"Raises: None\", which conflicts with failing closed. Stage 7 changes it in a `core` task." with "The docstring of `PiiDetector` names `DetectorError` (stage 7, S7-M1-T2, owner answer to question 1)."
  - **Files:** `core/ports.py`, `docs/system-design.md`, `core/tests/test_ports.py`.
  - **Tests first:** `test_pii_detector_docstring_names_the_error` in `test_ports.py`: `"DetectorError" in PiiDetector.find.__doc__` and `"Raises: None" not in PiiDetector.find.__doc__`. The port's method set stays `{"find"}` (the existing test).
  - **Done when:** the test passes; `scripts/check.sh` exits 0.
  - **Rules:** Constitution S3, D5 (the port is an accepted shape: changed only with the owner's yes, question 1); ADR 0008; stage 4 plan question 8.
  - **Depends on:** S7-M1-T1

- [x] **S7-M1-T3: Add the `DetectorFindings` shape** (waits on question 14)
  - **Build:** In `src/clause_tracer/core/placeholders.py`, after `PiiSuggestion`, add `@dataclass(frozen=True, slots=True, kw_only=True) class DetectorFindings` with exactly four fields: `schema_version: int`, `text_sha256: str`, `detector_name: str`, `suggestions: tuple[PiiSuggestion, ...]`. `__post_init__` raises `ValueError("a findings record has schema version 1")` when `schema_version != 1`, and `ValueError("text_sha256 is 64 lower-case hex digits")` when `text_sha256` does not match `[0-9a-f]{64}`. Export it from `core/__init__.py`. In `core/tests/test_written_by.py`, add `"DetectorFindings.text_sha256"` and `"DetectorFindings.detector_name"` to `PLAIN_TEXT_FIELDS`, in the group "Ids, codes, hashes and names of steps, prompts and schemas" (the owner's allow-list: the two fields hold a hash and a detector's name, not wording; question 14). Add it to the shape tables of `core/README.md` and to `docs/system-design.md` section 3.4 (the shapes table, after `PiiSuggestion`): "`DetectorFindings` | `schema_version: int, text_sha256: str, detector_name: str, suggestions: tuple[PiiSuggestion, ...]` | The raw record of what the detector found in one text (`RawKind.DETECTOR_FINDINGS`)".
  - **Files:** `core/placeholders.py`, `core/__init__.py`, `core/README.md`, `docs/system-design.md`, `core/tests/test_shapes.py`, `core/tests/test_written_by.py`.
  - **Tests first:** in `test_shapes.py`: `test_detector_findings_round_trips` (build one with one suggestion, `to_plain` then the Pydantic rebuild used by `adapters.storage.codec.decode` gives an equal value; use `core.to_plain` and a `TypeAdapter(DetectorFindings)`); `test_detector_findings_refuses_version_2`; `test_detector_findings_refuses_a_short_hash` (`"abc"`); `test_detector_findings_refuses_upper_case_hex`. The existing `test_written_by.py` tests must pass with the two new names in the allow-list (they fail without them).
  - **Done when:** the four tests pass, the written-by tests pass, and `scripts/check.sh` exits 0.
  - **Rules:** Constitution S3, D1 (raw data kept as it came), I8, T11 (the allow-list is the owner's: question 14); system design 5.1.
  - **Depends on:** None

- [x] **S7-M1-T4: Add the `PiiDetector` contract suite**
  - **Build:** Create `tests/contracts/detector_contract.py` with `def check_detector_contract(detector: PiiDetector, text: str) -> None`, which asserts, for any `text`: the result is a `tuple` of `PiiSuggestion`; each `span.start < span.end` and `0 <= span.start` and `span.end <= len(text)`; each `source is PiiSource.NER`; the result is sorted by `(span.start, span.end)`; calling twice gives equal results; `detector.find("")` returns `()`. Create `tests/contracts/test_pii_detector_contract.py` with `test_fake_detector_meets_the_contract`: `text = "Karim Benali signs."`, `FakePiiDetector({text: (PiiSuggestion(span=Span(start=0, end=12), kind=PlaceholderKind.PERSON, source=PiiSource.NER),)})`. Add `test_contract_catches_a_span_past_the_end` (a fake planting `Span(start=0, end=99)` for the text: `check_detector_contract` raises `AssertionError`) and `test_contract_catches_an_unsorted_result` (two suggestions in the wrong order raise `AssertionError`).
  - **Files:** `tests/contracts/detector_contract.py`, `tests/contracts/test_pii_detector_contract.py`.
  - **Tests first:** the three tests above; see the last two fail before `check_detector_contract` exists.
  - **Done when:** `.venv/bin/uv run pytest tests/contracts/test_pii_detector_contract.py` reports 3 passed; `scripts/check.sh` exits 0.
  - **Rules:** Constitution T3 (the same suite for a fake and the real thing), testing strategy section 3; system design 3.4 "Fakes".
  - **Depends on:** None

### M2: the pinned stack and the pure parts

You can see: the three new packages in `uv.lock` with the licence check passing, the pinned configuration constants, and the window planner and merge with their property tests. Branch `feat/adapters-m2-presidio-parts`.

- [x] **S7-M2-T1: Extend the licence check** (question 2 answered)
  - **Build:** In `scripts/check_licences.py`, add to `ALLOWED`: `"BSD"`, `"Apache 2.0"`, `"ISC"`, `"ISC License"`, `"0BSD"`, `"Zlib"`, `"CC0-1.0"`, `"CNRI-Python"`. Add to `NAMED_EXCEPTIONS`: `"certifi": "MPL-2.0"` and `"tqdm": "MPL-2.0 AND MIT"`. Update `docs/testing-strategy.md` section 8 ("Dependencies" row): after the list of named exceptions add `certifi` and `tqdm` (MPL-2.0, allowed by name) and name the added allowed texts.
  - **Files:** `scripts/check_licences.py`, `tests/test_check_licences.py`, `docs/testing-strategy.md`.
  - **Tests first:** in `test_check_licences.py`: `test_new_permissive_texts_are_allowed` (parametrised: `is_allowed("x", text)` is true for each of the eight new `ALLOWED` texts, and for `"BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"` and `"Apache-2.0 AND CNRI-Python"`); `test_certifi_and_tqdm_are_allowed_by_name` (`is_allowed("certifi", "MPL-2.0")` and `is_allowed("tqdm", "MPL-2.0 AND MIT")` are true; `is_allowed("certifi", "MIT")` is false, because a named package must match its stated text; `is_allowed("somepackage", "MPL-2.0")` is false).
  - **Done when:** the new tests pass and `scripts/check.sh` exits 0 (no new package is installed yet).
  - **Rules:** Constitution D4; [ADR 0007](../adr/0007-document-reading-stack.md) and ADR 0016 (licence rules); question 2.
  - **Depends on:** None

- [x] **S7-M2-T2: Add the pinned dependencies and the `real_model` marker**
  - **Build:** In `pyproject.toml`, add to `dependencies`, in alphabetical place: `"en-core-web-md==3.8.0"`, `"presidio-analyzer==2.2.366"` and `"spacy==3.8.18"`. Add the table `[tool.uv.sources]` (after `[tool.uv]`) with the line `en-core-web-md = { url = "https://github.com/explosion/spacy-models/releases/download/en_core_web_md-3.8.0/en_core_web_md-3.8.0-py3-none-any.whl" }`. The model is not on PyPI, and hatchling refuses a direct reference in `project.dependencies` unless `allow-direct-references` is set (Hatch docs, 6 Dec 2026), so the URL stays in the uv-only table. Add `[[tool.mypy.overrides]]` after the `lxml` override with `module = ["presidio_analyzer", "presidio_analyzer.*", "spacy", "spacy.*"]` and `ignore_missing_imports = true`. In `[tool.pytest.ini_options]`, change `addopts` to `["--import-mode=importlib", "-m", "not timing and not real_keyring and not real_model", "--disable-socket"]` and add the marker line `"real_model: loads the spaCy model and runs Presidio; run only with -m real_model (S7-M2-T2)"`. Run `.venv/bin/uv lock` and `.venv/bin/uv sync`. Commit `pyproject.toml` and `uv.lock` together. Run `.venv/bin/uv run python scripts/check_licences.py`. If it prints any package that is not named in S7-M2-T1 or in section 4, stop and ask the owner. Do not add it.
  - **Files:** `pyproject.toml`, `uv.lock`, `tests/test_stage7_dependencies.py`.
  - **Tests first:** in `tests/test_stage7_dependencies.py`: `test_presidio_stack_is_pinned` (read `pyproject.toml` with `tomllib`; `presidio-analyzer==2.2.366`, `spacy==3.8.18` and `en-core-web-md==3.8.0` are in `project.dependencies` as exact strings); `test_model_wheel_comes_from_the_release_url` (`tool.uv.sources["en-core-web-md"]["url"]` starts with `https://github.com/explosion/spacy-models/releases/download/en_core_web_md-3.8.0/` and ends with `en_core_web_md-3.8.0-py3-none-any.whl`); `test_real_model_marker_is_left_out_by_default` (`addopts` holds `not real_model`); `test_uv_lock_names_the_model` (the text of `uv.lock` holds `name = "en-core-web-md"` and `version = "3.8.0"`).
  - **Done when:** the four tests pass, `.venv/bin/uv sync --locked` exits 0, `mypy` reports no new error, and `scripts/check.sh` exits 0.
  - **Rules:** ADR 0008 (pinned stack), ADR 0013, testing strategy section 8 ("Dependencies": the lockfile is installed locked).
  - **Depends on:** S7-M2-T1

- [x] **S7-M2-T3: Write the pinned configuration constants**
  - **Build:** Create `src/clause_tracer/adapters/presidio/config.py`, with `from typing import Final` and these names, exactly (types as shown, mappings as `Mapping`, wrapped in `MappingProxyType` so they are read-only):
    - `ENGINE_NAME: Final[str] = "spacy"`, `LANGUAGE: Final[str] = "en"`, `MODEL_NAME: Final[str] = "en_core_web_md"`, `MODEL_VERSION: Final[str] = "3.8.0"`, `PRESIDIO_VERSION: Final[str] = "2.2.366"`, `SPACY_VERSION: Final[str] = "3.8.18"`, `CONFIG_VERSION: Final[int] = 1`.
    - `MODEL_TO_PRESIDIO: Mapping[str, str]` = `{"PERSON": "PERSON", "ORG": "ORGANIZATION"}` (question 3).
    - `PRESIDIO_ENTITIES: Final[tuple[str, ...]] = ("PERSON", "ORGANIZATION")`.
    - `LABELS_TO_IGNORE: Final[tuple[str, ...]] = ("GPE", "LOC", "FAC", "NORP", "DATE", "TIME", "LAW", "EVENT", "PRODUCT", "WORK_OF_ART", "LANGUAGE", "MONEY", "QUANTITY", "PERCENT", "CARDINAL", "ORDINAL")` (every other label the model emits; change A, question 3).
    - `ENTITY_KINDS: Mapping[str, PlaceholderKind]` = `{"PERSON": PlaceholderKind.PERSON, "ORGANIZATION": PlaceholderKind.COMPANY}`.
    - `RECOGNISERS: Final[tuple[str, ...]] = ("SpacyRecognizer",)` (question 4).
    - `IDENTITY: Final[str] = f"presidio-analyzer {PRESIDIO_VERSION}; spacy {SPACY_VERSION}; {MODEL_NAME} {MODEL_VERSION}; config {CONFIG_VERSION}"`.
    Import `PlaceholderKind` from `clause_tracer.core`. The module imports nothing from Presidio or spaCy.
  - **Files:** `adapters/presidio/config.py`, `adapters/tests/test_presidio_config.py`.
  - **Tests first:** `test_identity_text` (`IDENTITY == "presidio-analyzer 2.2.366; spacy 3.8.18; en_core_web_md 3.8.0; config 1"`); `test_ignored_labels_and_mapped_labels_do_not_overlap` (`set(LABELS_TO_IGNORE).isdisjoint(MODEL_TO_PRESIDIO)`, and `len(set(LABELS_TO_IGNORE)) == 16`); `test_versions_match_pyproject` (the pinned versions equal the exact pins read from `pyproject.toml`); `test_every_mapped_entity_has_a_kind` (`set(MODEL_TO_PRESIDIO.values()) == set(PRESIDIO_ENTITIES) == set(ENTITY_KINDS)`); `test_mappings_are_read_only` (assigning into `MODEL_TO_PRESIDIO["X"]` raises `TypeError`); `test_config_imports_no_presidio_or_spacy` (a child `python -c "import clause_tracer.adapters.presidio.config, sys; print('spacy' in sys.modules or 'presidio_analyzer' in sys.modules)"` prints `False`).
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/adapters/tests/test_presidio_config.py` reports 6 passed; `scripts/check.sh` exits 0.
  - **Rules:** ADR 0008 ("the adapter's own pinned config, never the packaged default"); Constitution T1; S2.
  - **Depends on:** S7-M2-T2

- [x] **S7-M2-T4: Write the window planner and the merge**
  - **Build:** Create `src/clause_tracer/adapters/presidio/windows.py` with exactly this code (the break rule of 6 Dec 2026, question 5, was checked with `ruff`, `ruff format`, `mypy --strict` and the window tests below in a scratch file):

```python
"""Windows over a long text, and the merge of what each window finds (ADR 0008)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

WINDOW_CHARS: Final[int] = 20_000
OVERLAP_CHARS: Final[int] = 1_000


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """A half-open range of the text, counted in code points."""

    start: int
    end: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Hit:
    """One entity that the engine found, as a half-open range with its Presidio name."""

    start: int
    end: int
    entity: str


def _after_blank_line(text: str, index: int) -> bool:
    """True when `text[:index]` ends with a blank line (a line break after a line break)."""

    if text[index - 1] != "\n":
        return False
    before = index - 1
    while before > 0 and text[before - 1] == "\r":
        before -= 1
    return before > 0 and text[before - 1] == "\n"


def _after_line_break(text: str, index: int) -> bool:
    return text[index - 1] == "\n"


def _after_sentence_end(text: str, index: int) -> bool:
    return index >= 2 and text[index - 1].isspace() and text[index - 2] in ".!?"


def _after_white_space(text: str, index: int) -> bool:
    return text[index - 1].isspace()


_BREAK_RULES = (_after_blank_line, _after_line_break, _after_sentence_end, _after_white_space)


def plan_windows(
    text: str, *, size: int = WINDOW_CHARS, overlap: int = OVERLAP_CHARS
) -> tuple[Window, ...]:
    """Cut the text into windows that overlap, and cover every character.

    Every window but the last ends where the first of these rules finds a place in
    the last `overlap` characters, nearest the hard end first: just after a blank
    line, just after a line break, just after a sentence end (`.`, `!` or `?` and
    white space), just after white space. When no rule finds a place, it ends at
    `size`. Each next window starts at the start of a word at or before `overlap`
    characters before the end of the window before it, else exactly there.
    """

    if overlap < 1:
        raise ValueError("the overlap must be 1 or more")
    if size < 2 * overlap:
        raise ValueError("the size must be at least twice the overlap")
    length = len(text)
    windows: list[Window] = []
    start = 0
    while True:
        hard_end = start + size
        if hard_end >= length:
            windows.append(Window(start=start, end=length))
            return tuple(windows)
        end = hard_end
        found = False
        for rule in _BREAK_RULES:
            for index in range(hard_end, hard_end - overlap, -1):
                if rule(text, index):
                    end = index
                    found = True
                    break
            if found:
                break
        next_start = end - overlap
        for index in range(next_start, start, -1):
            if text[index - 1].isspace():
                next_start = index
                break
        windows.append(Window(start=start, end=end))
        start = next_start


def merge_hits(found: Sequence[tuple[Window, Sequence[Hit]]]) -> tuple[Hit, ...]:
    """Shift each window's hits into whole-text offsets and join the ones that overlap.

    Two hits of the same entity that share at least one character become one hit
    that runs from the earlier start to the later end. Hits that only touch stay
    apart. The result is sorted by start, then end, then entity.
    """

    shifted: list[Hit] = []
    for window, hits in found:
        for hit in hits:
            if not 0 <= hit.start < hit.end <= window.end - window.start:
                raise ValueError("a hit lies outside its window")
            shifted.append(
                Hit(start=hit.start + window.start, end=hit.end + window.start, entity=hit.entity)
            )
    shifted.sort(key=lambda hit: (hit.entity, hit.start, hit.end))
    joined: list[Hit] = []
    for hit in shifted:
        last = joined[-1] if joined else None
        if last is not None and last.entity == hit.entity and hit.start < last.end:
            joined[-1] = Hit(start=last.start, end=max(last.end, hit.end), entity=hit.entity)
        else:
            joined.append(hit)
    joined.sort(key=lambda hit: (hit.start, hit.end, hit.entity))
    return tuple(joined)
```

  - **Files:** `adapters/presidio/windows.py`, `adapters/tests/test_presidio_windows.py`.
  - **Tests first:** in `test_presidio_windows.py` (no Presidio import): `test_short_text_is_one_window` (`plan_windows("abc", size=10, overlap=2) == (Window(start=0, end=3),)`); `test_empty_text_is_one_empty_window` (`plan_windows("", size=10, overlap=2) == (Window(start=0, end=0),)`); `test_exact_size_is_one_window` (`"a" * 10`, size 10, overlap 2: `(Window(start=0, end=10),)`); `test_breaks_at_white_space` (text `"aaaa bbbb cccc dddd eeee"`, size 12, overlap 4: the first window is `Window(start=0, end=10)`, `text[9] == " "`, and the second starts at 5); `test_prefers_a_blank_line` (`"aaaaaa\n\nbb. ccc ddddddddddddddd"`, size 14, overlap 7: `text[:first.end]` ends with `"\n\n"`); `test_prefers_a_line_break_to_a_sentence_end` (`"aaaaaaaa\nbb. ccc dddddddddddd"`, size 14, overlap 7: the first window ends at 9); `test_prefers_a_sentence_end_to_a_space` (`"aaaa bbb. cc dd eeeeeeeeeeeeeee"`, size 14, overlap 7: `text[:first.end]` ends with `". "`); `test_blank_line_with_carriage_returns` (`"aaaaaa\r\n\r\nbb ccc ddddddddddddddd"`, size 14, overlap 7: `text[:first.end]` ends with `"\r\n\r\n"`); `test_hard_cut_without_white_space` (`"a" * 30`, size 10, overlap 3: the first window is `Window(start=0, end=10)`, the second starts at 7); `test_bad_arguments` (overlap 0 and size 5 with overlap 3 each raise `ValueError`); `test_defaults_are_20000_and_1000` (`WINDOW_CHARS == 20_000`, `OVERLAP_CHARS == 1_000`); **property** `test_windows_cover_and_overlap` (Hypothesis: text from `st.text(alphabet="ab .\n\r", max_size=400)`, `overlap` from `st.integers(2, 12)`, `extra` from `st.integers(1, 6)`, `size = 2 * overlap + extra`; the first window starts at 0, the last ends at `len(text)`, each next window starts after the one before starts, each pair overlaps by at least `overlap`, no window is longer than `size`); `test_merge_shifts_and_dedupes` (windows `Window(0, 10)` and `Window(6, 16)`; first holds `Hit(6, 10, "PERSON")`; second holds `Hit(0, 4, "PERSON")` and `Hit(5, 9, "ORGANIZATION")`: the result is `(Hit(6, 10, "PERSON"), Hit(11, 15, "ORGANIZATION"))`); `test_merge_joins_a_cut_name` (first holds `Hit(7, 10, "PERSON")`, second holds `Hit(0, 6, "PERSON")`: one hit `Hit(6, 12, "PERSON")`); `test_merge_keeps_touching_hits_apart` (`Hit(0, 3)` and `Hit(3, 6)` of one entity stay two); `test_merge_keeps_different_entities_apart`; `test_merge_rejects_a_bad_hit` (parametrised `(-1, 3)`, `(3, 3)`, `(4, 3)`, `(0, 11)` in a window of length 10: `ValueError`). In the real file, write `Window(start=0, end=10)` and `Hit(start=6, end=10, entity="PERSON")` with the keywords, because the classes are keyword-only.
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/adapters/tests/test_presidio_windows.py` passes; `scripts/check.sh` exits 0.
  - **Rules:** ADR 0008; stage 4 plan questions 7 and 8 (windows overlap and break at white space, duplicates removed, nothing truncated); question 5 (the break order, change C); Constitution T1.
  - **Depends on:** None

- [x] **S7-M2-T5: Turn hits into suggestions**
  - **Build:** Create `src/clause_tracer/adapters/presidio/suggestions.py` and add `def to_suggestions(hits: Sequence[Hit]) -> tuple[PiiSuggestion, ...]`. For each hit it returns `PiiSuggestion(span=Span(start=hit.start, end=hit.end), kind=ENTITY_KINDS[hit.entity], source=PiiSource.NER)`, in the order given. A hit whose `entity` is not a key of `ENTITY_KINDS` raises `DetectorError({"reason": "bad_result"})`. Imports: `Hit` from `.windows`, `ENTITY_KINDS` from `.config`, the rest from `clause_tracer.core`.
  - **Files:** `adapters/presidio/suggestions.py`, `adapters/tests/test_presidio_suggestions.py`.
  - **Tests first:** `test_person_hit_becomes_a_person_suggestion` (`Hit(start=0, end=12, entity="PERSON")` gives `PiiSuggestion(span=Span(start=0, end=12), kind=PlaceholderKind.PERSON, source=PiiSource.NER)`); `test_organization_becomes_company`; `test_unknown_entity_raises_bad_result` (`entity="LOCATION"`: `DetectorError`, `context["reason"] == "bad_result"`); `test_no_hits_give_an_empty_tuple`.
  - **Done when:** the four tests pass; `scripts/check.sh` exits 0.
  - **Rules:** ADR 0008 ("returns spans only"); I7; question 3.
  - **Depends on:** S7-M1-T1, S7-M2-T3, S7-M2-T4

### M3: the engine and the detector

You can see: `python -m clause_tracer.adapters.presidio` prints the pinned identity and `--sample` runs the real model on the sample text; `PresidioDetector` passes the contract suite and the offline test on CI. Branch `feat/adapters-m3-presidio-engine`.

- [x] **S7-M3-T1: Build the engine loader with its guards**
  - **Build:** Create `src/clause_tracer/adapters/presidio/engine.py`. It imports `presidio_analyzer` and `spacy` only inside functions, never at the top (so `import clause_tracer.adapters.presidio` loads neither). Define `WindowAnalyzer = Callable[[str], tuple[Hit, ...]]` (a function from the text of one window to its hits, in offsets of that window). Define:
    - `def check_model() -> None`. It reads `importlib.metadata.version("en_core_web_md")`. On `importlib.metadata.PackageNotFoundError` it raises `DetectorError({"reason": "model_missing"})`. When the version is not `MODEL_VERSION` it raises `DetectorError({"reason": "model_wrong"})`.
    - `def build_analyzer() -> Any`. It calls `check_model()` first (so the stock `SpacyNlpEngine.load` can never reach its download call: the model is installed and the right version before `load` runs). Then it imports the Presidio names inside the function, and builds and returns the analyzer exactly like this: `SpacyNlpEngine(models=[{"lang_code": LANGUAGE, "model_name": MODEL_NAME}], ner_model_configuration=NerModelConfiguration(labels_to_ignore=list(LABELS_TO_IGNORE), model_to_presidio_entity_mapping=dict(MODEL_TO_PRESIDIO), low_score_entity_names=[], low_confidence_score_multiplier=1.0, default_score=0.85))`; a `RecognizerRegistry(supported_languages=[LANGUAGE])` with one added recogniser, `SpacyRecognizer(supported_language=LANGUAGE, supported_entities=list(PRESIDIO_ENTITIES))`, added **before** the engine is built (an empty registry would make `AnalyzerEngine` load every predefined recogniser, including the email one that uses `tldextract`; read in the 2.2.366 wheel, 6 Dec 2026); then `nlp_engine.load()`; and `AnalyzerEngine(registry=registry, nlp_engine=nlp_engine, supported_languages=[LANGUAGE], default_score_threshold=0.0)`. The full spaCy pipeline loads: change B (an NER-only load) was declined on 6 Dec 2026 after the CUAD run. Before the first import of `presidio_analyzer`, `build_analyzer` sets `os.environ.setdefault("TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS", "")` (a second guard against a suffix-list fetch; the name was read in `tldextract` 5.4.0, and the task confirms it in the version `uv.lock` pins: read the pinned `tldextract` source for the name `TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS`; if the name is not there, stop and ask the owner). Imports: `from presidio_analyzer import AnalyzerEngine, RecognizerRegistry`, `from presidio_analyzer.nlp_engine import NerModelConfiguration, SpacyNlpEngine`, `from presidio_analyzer.predefined_recognizers import SpacyRecognizer` (the names are exported there, read in the 2.2.366 wheel on 6 Dec 2026).
    - `def load_engine() -> WindowAnalyzer`. It calls `build_analyzer()` once and returns a function `analyze(window_text: str) -> tuple[Hit, ...]` that calls `analyzer.analyze(text=window_text, language=LANGUAGE, entities=list(PRESIDIO_ENTITIES), score_threshold=0.0)` and returns `Hit(start=result.start, end=result.end, entity=result.entity_type)` for each result, in the order given.
  - **Files:** `adapters/presidio/engine.py`, `adapters/tests/test_presidio_engine.py`.
  - **Tests first** (no real model; the tests patch `engine.importlib.metadata.version` and `engine.build_analyzer`): `test_missing_model_raises_model_missing` (the patched `version` raises `PackageNotFoundError`: `check_model()` raises `DetectorError` with `context["reason"] == "model_missing"`); `test_wrong_model_version_raises_model_wrong` (returns `"3.7.1"`: reason `model_wrong`); `test_right_model_version_passes` (returns `"3.8.0"`: `check_model()` returns `None`); `test_build_analyzer_checks_the_model_before_importing_presidio` (patch `check_model` to raise `DetectorError`; patch `builtins.__import__` to raise `AssertionError` for any name starting with `presidio_analyzer`; `build_analyzer()` raises `DetectorError`, not `AssertionError`); `test_the_registry_is_filled_before_the_engine_is_built` (patch `AnalyzerEngine` with a recorder: its `registry.recognizers` has exactly one item, a `SpacyRecognizer`, when `AnalyzerEngine(...)` is called; mark it `real_model`); `test_load_engine_returns_hits` (patch `build_analyzer` to return a stub whose `analyze(...)` returns two objects with `start`, `end`, `entity_type`, and record its keyword arguments: the stub saw `language="en"`, `entities=["PERSON", "ORGANIZATION"]`, `score_threshold=0.0`; the result is the two `Hit` values in order).
  - **Done when:** the five tests without the marker pass; the sixth is collected (`.venv/bin/uv run pytest --collect-only -m real_model src/clause_tracer/adapters/tests/test_presidio_engine.py` lists it) and runs green on CI once S7-M3-T5 is merged; `scripts/check.sh` exits 0, with no new `mypy` error.
  - **Rules:** ADR 0008 (pinned config, never the packaged default; no download); Spec 8.1; question 4.
  - **Depends on:** S7-M2-T3, S7-M2-T4

- [x] **S7-M3-T2: Build `PresidioDetector`**
  - **Build:** Create `src/clause_tracer/adapters/presidio/detector.py` with `class PresidioDetector`. Attribute `identity: str = IDENTITY` (a class attribute). `def __init__(self, *, analyze: WindowAnalyzer | None = None) -> None` stores `analyze` (`None` means "load on first use"). `def find(self, text: str) -> tuple[PiiSuggestion, ...]`, in this order:
    1. If `text == ""`, return `()` with no load.
    2. If the stored analyzer is `None`, set it to `load_engine()` (called at most once for the object).
    3. `windows = plan_windows(text)`. Check coverage: the first window starts at 0, the last ends at `len(text)`, and each next window starts at or before the end of the one before it. If any of these fails, raise `DetectorError({"reason": "not_covered", "windows": len(windows)})`.
    4. For each window, `hits = analyze(text[window.start:window.end])`. The whole loop sits in `try`; `except DetectorError: raise`; `except Exception as error: raise DetectorError({"reason": "engine_failed", "error": type(error).__name__}) from None`.
    5. `merged = merge_hits([(window, hits), ...])`. A `ValueError` from `merge_hits` becomes `DetectorError({"reason": "bad_result"})` with `from None`.
    6. Return `to_suggestions(merged)`.
    The error context holds the reason, a class name and a count, never text. Export `PresidioDetector` and `IDENTITY` from `adapters/presidio/__init__.py` (`__all__ = ["IDENTITY", "PresidioDetector"]`). The package `__init__` imports `detector`, `config`, `windows`, `suggestions` and `engine`, and none of them imports Presidio or spaCy at module level.
  - **Files:** `adapters/presidio/detector.py`, `adapters/presidio/__init__.py`, `adapters/tests/test_presidio_detector.py`.
  - **Tests first** (a fake analyzer; no real model): `test_empty_text_returns_nothing_and_loads_nothing` (patch `detector.load_engine` to raise `AssertionError`); `test_engine_loads_once_and_only_on_first_use` (a counter in a patched `load_engine`: 0 after `PresidioDetector()`, 1 after two `find` calls); `test_one_window_gives_suggestions` (the fake finds `"Karim Benali"` in `"Karim Benali signs."` and returns `Hit(start=0, end=12, entity="PERSON")`: the result is one person suggestion, `Span(start=0, end=12)`); `test_a_name_cut_by_a_hard_window_end_is_found_whole` (text `"a" * 19_990 + "KarimBenali" + "a" * 20_000`, which has no white space, so the first window is `Window(start=0, end=20_000)` and cuts the name; the test asserts that first. The fake analyzer returns a `Hit` for each match of the regex `Karim[A-Za-z]{0,6}` in the window text. The first window gives the hit `(19_990, 20_000)` (`KarimBenal`), the second window gives `(19_990, 20_001)` after the shift, and the merge joins them: one suggestion, `Span(start=19_990, end=20_001)`); `test_hits_in_two_windows_are_not_doubled` (a name inside the overlap is found by both windows: one suggestion); `test_engine_error_becomes_detector_error_with_no_text` (the fake raises `RuntimeError("Karim Benali is secret")`: `DetectorError`, `context == {"reason": "engine_failed", "error": "RuntimeError"}`, `"Karim" not in repr(error.context)`, `error.__cause__ is None`, `error.__suppress_context__ is True`); `test_a_detector_error_from_the_engine_passes_through` (the fake raises `DetectorError({"reason": "model_missing"})`: the same reason comes out); `test_a_hit_outside_its_window_is_bad_result` (a fake returns `Hit(start=0, end=999, entity="PERSON")` for a text of 10 characters: reason `bad_result`); `test_a_gap_between_windows_is_not_covered` (patch `detector.plan_windows` to return `(Window(start=0, end=5), Window(start=7, end=10))` for a 10-character text: reason `not_covered`); `test_unknown_entity_is_bad_result` (fake returns entity `"LOCATION"`); `test_identity_is_the_pinned_text` (`PresidioDetector.identity == IDENTITY`); `test_no_engine_call_gets_more_than_one_window` (a fake analyzer records `len(window_text)` for every call; on a 100,000-character text, no recorded length is above 20,000; question 6), `test_suggestions_hold_no_text` (every item is a `PiiSuggestion`; none holds a `str` field other than enums).
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/adapters/tests/test_presidio_detector.py` passes; `scripts/check.sh` exits 0.
  - **Rules:** stage 4 plan questions 7 and 8 and system design 15.7 (the adapter contract); ADR 0008; I5, I7; Constitution T1 (a fake analyzer is passed in).
  - **Depends on:** S7-M1-T1, S7-M2-T5, S7-M3-T1

- [x] **S7-M3-T3: Test the real model**
  - **Build:** Create `src/clause_tracer/adapters/presidio/samples/sample.txt`: these six lines, with a final newline, invented (names from Spec 14.5): `Development Services Agreement`, `This Agreement is dated 5 November 2026.`, `Brightline Studio Ltd, a company registered in England and Wales, whose registered office is at 14 Harbour Street, Leeds LS1 4AB, engages Karim Benali of 27 Rue Didouche Mourad, Algiers 16000, Algeria.`, `Karim Benali will report to Sarah Jones at Brightline Studio Ltd.`, `Payment is due 30 days after the invoice date.`, `Either party may end this Agreement on 30 days notice.`
    Then create `src/clause_tracer/adapters/tests/test_presidio_real.py`. Every test has `@pytest.mark.real_model`. A module-scoped fixture `analyzer` returns `build_analyzer()`, and a module-scoped fixture `detector` returns `PresidioDetector()`. `SAMPLE_TEXT` is defined once, in `src/clause_tracer/adapters/tests/test_presidio_real.py`, as `Path(clause_tracer.adapters.presidio.__file__).parent.joinpath("samples", "sample.txt").read_text(encoding="utf-8")`, and `tests/contracts/test_pii_detector_contract.py` reads the same file with the same expression. Nothing under `src/clause_tracer/adapters/presidio/` defines it.
  - **Files:** `adapters/presidio/samples/sample.txt`, `adapters/tests/test_presidio_real.py`, `tests/contracts/test_pii_detector_contract.py` (one test added).
  - **Tests first:** `test_pinned_engine_model_and_recognisers` (ADR 0008 action item 3: `type(analyzer.nlp_engine).__name__ == "SpacyNlpEngine"`; `analyzer.nlp_engine.engine_name == "spacy"`; `analyzer.nlp_engine.models == [{"lang_code": "en", "model_name": "en_core_web_md"}]`; `analyzer.nlp_engine.get_nlp("en").meta["name"] == "core_web_md"`; `analyzer.nlp_engine.get_nlp("en").meta["version"] == "3.8.0"`; `[recogniser.name for recogniser in analyzer.registry.get_recognizers(language="en", all_fields=True)] == ["SpacyRecognizer"]`); `test_the_ner_ignores_every_label_it_does_not_map` (`analyzer.nlp_engine.ner_model_configuration.labels_to_ignore == list(LABELS_TO_IGNORE)` and `.model_to_presidio_entity_mapping == dict(MODEL_TO_PRESIDIO)`); `test_the_tldextract_guard_is_set` (after the `analyzer` fixture has built the engine, `os.environ["TLDEXTRACT_PUBLIC_SUFFIX_LIST_URLS"] == ""`; a direct check, because the library may fall back to a saved list when a fetch fails, so `test_no_network_use` alone could pass while a fetch was tried); `test_no_network_use` (runs `detector.find` on a short text; the default `--disable-socket` makes any socket call raise, so the test passes only when none is made); `test_find_returns_spans_only_inside_the_text` (a 300-character invented text: each suggestion has `0 <= start < end <= len(text)`); `test_a_long_text_is_covered` (the sample text repeated until it has at least 45,000 characters, which is 3 windows: `find` returns without error and every span is inside the text); `test_the_contract_suite_passes_on_the_real_detector` (in `tests/contracts/test_pii_detector_contract.py`, `real_model`: `check_detector_contract(PresidioDetector(), SAMPLE_TEXT)`).
    The sample text is read from `adapters/presidio/samples/sample.txt`.
  - **Done when:** the seven new `real_model` tests are collected (`.venv/bin/uv run pytest --collect-only -m real_model` lists the six in `test_presidio_real.py` and the contract test) and run green on CI once S7-M3-T5 is merged (the owner's computer runs them only if the owner agrees, once).  `scripts/check.sh` exits 0 (it leaves these tests out).
  - **Rules:** ADR 0008 action item 3; testing strategy sections 3 and 8 ("No telemetry"); Constitution T3.
  - **Depends on:** S7-M3-T2, S7-M1-T4

- [x] **S7-M3-T4: Add the run-alone command, the sample and the README**
  - **Build:** Make the sample file in `adapters/presidio/samples/sample.txt` in S7-M3-T3. Replace `src/clause_tracer/adapters/presidio/__main__.py` with `def main(argv: Sequence[str] | None = None) -> int`. `argv=None` means no arguments: `main` never reads `sys.argv`. With no argument it calls `check_model()` and prints exactly these five lines, then returns 0: `engine: spacy`, `model: en_core_web_md 3.8.0`, `recognisers: SpacyRecognizer`, `window: 20000 characters, overlap 1000`, `identity: ` followed by `IDENTITY`. A `DetectorError` from `check_model()` prints `detector_failed: ` and the reason, and returns 1. With the argument `--sample` it does the same, then reads the sample, runs `PresidioDetector().find`, and prints `suggestions: N`, then one line `kind start end` for each suggestion (the kind's value, then two integers), and returns 0. It never prints the sample's words. Any other argument prints `usage: python -m clause_tracer.adapters.presidio [--sample]` and returns 2. Rewrite `src/clause_tracer/adapters/presidio/README.md` to the module README form (Purpose, Spec, Input shape, Output shape, Depends on, Run alone, Measured, Known limits); the part "Measured" holds the model wheel's size, 33,480,380 bytes (31.9 MB, section 4), and later the speed line of S7-M5-T7: the input is a `str`; the output is a `tuple[PiiSuggestion, ...]`; it raises `DetectorError` with the reasons of S7-M1-T1; it depends on `core` only; it states the pinned identity, the windows, the mapping, the lazy load and the no-download rule. In `adapters/tests/test_smoke.py`, `test_presidio_main_returns_zero` stays as it is (it passes `None`).
  - **Files:** `adapters/presidio/__main__.py`, `adapters/presidio/README.md`, `adapters/tests/test_presidio_main.py`, `adapters/README.md` (the Presidio line).
  - **Tests first:** `test_main_prints_the_identity` (`capsys`: the five lines above, in order; returns 0); `test_main_reports_a_missing_model` (patch `__main__.check_model` to raise `DetectorError({"reason": "model_missing"})`: prints `detector_failed: model_missing`, returns 1); `test_main_refuses_an_unknown_argument` (returns 2, prints the usage line); `test_sample_run_prints_counts_and_no_words` (`real_model`: `main(["--sample"])` returns 0; the first line after the identity lines starts with `suggestions: `; the output holds none of `Karim`, `Brightline`, `Leeds`); `test_sample_file_has_six_lines` (the file ends with a newline and has 6 lines).
  - **Done when:** `.venv/bin/uv run python -m clause_tracer.adapters.presidio` prints the five lines and exits 0; `scripts/check.sh` exits 0.
  - **Rules:** Constitution S1 (runs alone against a sample), S3 (README), I7; AGENTS.md "Keep the repo free of real data".
  - **Depends on:** S7-M3-T3

- [x] **S7-M3-T5: Run the real-model tests on CI**
  - **Build:** In `.github/workflows/check.yml`, in the `check` job after the `scripts/check.sh` step, add `- run: uv run pytest -m "real_model and not timing" -rP -p no:cacheprovider`. (The `-m` on the command line replaces the `-m` of `addopts`, so a bare `-m real_model` would also select the speed test of S7-M5-T7, which carries both markers.) In the `windows` job after its `scripts/check.sh` step, add the same step with `shell: bash`. Add no new action and change no pin.
  - **Files:** `.github/workflows/check.yml`, `tests/test_stage7_dependencies.py` (one test added: `test_ci_runs_the_real_model_tests`).
  - **Tests first:** `test_ci_runs_the_real_model_tests` (the text of `check.yml` holds `uv run pytest -m "real_model and not timing" -rP`: exactly twice).
  - **Done when:** the test passes; the first pull request of the milestone shows both new steps green on Linux and on Windows. If one is red, stop and read the log; do not skip the step.
  - **Rules:** testing strategy section 12 (every pull request); the owner's rule that heavy runs go to CI; ADR 0013.
  - **Depends on:** S7-M3-T3

### M4: the stored findings and the wiring in `cli`

You can see: a review that stores what the detector found once, and never asks again; a detector error that ends a command with exit 5 (its words come from milestone 1); the real detector built in `build_cli_env` with no import of Presidio at start-up. Branch `feat/cli-m4-detector-record`.

- [x] **S7-M4-T1: Build `RecordedDetector`**
  - **Build:** Create `src/clause_tracer/cli/recorded_detector.py` with `class RecordedDetector`. `def __init__(self, *, inner: PiiDetector, name: str, store: ReviewStore, review_id: ReviewId, clock: Clock, new_record_id: Callable[[], RecordId]) -> None`. `def find(self, text: str) -> tuple[PiiSuggestion, ...]`:
    1. `digest = hashlib.sha256(text.encode("utf-8")).hexdigest()`.
    2. For each raw record of `reversed(store.load_raw(review_id, RawKind.DETECTOR_FINDINGS))` (`load_raw` returns the records in the order saved, oldest first, so `reversed` gives newest first): `found = decode(record.payload, DetectorFindings, part="detector_findings")`; when `found.text_sha256 == digest`, return `found.suggestions` and call nothing else.
    3. Otherwise `suggestions = inner.find(text)`. A `DetectorError` passes up and nothing is saved.
    4. Save `RawRecord(record_id=new_record_id(), schema_version=1, review_id=review_id, kind=RawKind.DETECTOR_FINDINGS, payload=encode(DetectorFindings(schema_version=1, text_sha256=digest, detector_name=name, suggestions=suggestions)), saved_at=clock.now())` with `store.save_raw`, then return `suggestions`.
    `encode` and `decode` come from `clause_tracer.adapters.storage.codec`. The record holds the hash, the detector's name and spans, never the text. **Why a record and not a call each time (a privacy promise):** a newer model can find different things. Asking again on a resume would change the list that the user confirmed. The first answer is raw data and is kept as it came (D1, I8).
  - **Files:** `cli/recorded_detector.py`, `cli/tests/test_recorded_detector.py`, `cli/tests/detectors_for_tests.py`, `cli/README.md`.
  - **Tests first:** `detectors_for_tests.py` holds `class CountingDetector` (`__init__(self, suggestions_for: Callable[[str], tuple[PiiSuggestion, ...]])`, a list `digests: list[str]` that gets the SHA-256 of each text asked and never the text, and `find`) and `class FailingDetector` (`find` raises `DetectorError({"reason": "engine_failed", "error": "RuntimeError"})`). Tests, with `InMemoryReviewStore`, a Draft row, `FixedClock`: `test_first_call_asks_the_detector_and_saves_one_record`; `test_same_text_again_asks_nothing` (one call in total, one record, equal result); `test_other_text_asks_again_and_saves_a_second_record`; `test_record_holds_hash_name_and_spans_only` (decode gives `text_sha256 == sha256(text)`, `detector_name == "presidio-test"`; the payload bytes do not contain `"Karim"`, planted in the text); `test_error_saves_nothing_and_passes_up` (`FailingDetector`: `DetectorError`; `load_raw` gives `()`); `test_a_second_detector_gets_zero_calls_after_a_record` (a `CountingDetector` fills the record; a second wrapper over a `FailingDetector` for the same review returns the first result and does not raise); `test_damaged_record_raises_storage_corrupt` (a `DETECTOR_FINDINGS` raw record with payload `b"{}"`: `StorageCorruptError`).
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli/tests/test_recorded_detector.py` reports 7 passed; `scripts/check.sh` exits 0.
  - **Rules:** Constitution D1, I8, S3; system design 15.7 and 5.1; stage 6 plan section 9 (Stage 7); question 9.
  - **Depends on:** S7-M1-T3

- [x] **S7-M4-T2: Wire the wrapper into the three commands**
  - **Build:** In `src/clause_tracer/cli/env.py`, add the last field `detector_name: str = "none"` to `CliEnv`. In `src/clause_tracer/cli/commands.py`, add `def _detector_for(env: CliEnv, engine: Engine, review_id: ReviewId) -> PiiDetector`. When `isinstance(env.detector, NoDetector)` it returns `env.detector`. Otherwise it returns `RecordedDetector(inner=env.detector, name=env.detector_name, store=engine.store, review_id=review_id, clock=env.clock, new_record_id=engine.deps.new_record_id)`. Replace `detector=env.detector` with `detector=_detector_for(env, engine, review_id)` at the three places that build steps: in `review` (the call of `draft_steps`), in `privacy`, and in `_run_sent` (use `row.review_id`). In `cli/tests/env_for_tests.py`, `make_env` gains `detector: PiiDetector | None = None` and `detector_name: str | None = None`, passed as `detector or NoDetector()` and `detector_name or "none"`. Update the `cli` README (the pipeline and commands parts).
  - **Files:** `cli/env.py`, `cli/commands.py`, `cli/tests/env_for_tests.py`, `cli/tests/test_detector_wiring.py`, `cli/README.md`.
  - **Tests first:** `test_no_detector_saves_no_findings_record` (default env: after `review`, `load_raw(DETECTOR_FINDINGS)` is `()`; this keeps every stage 6 test as it was); `test_review_saves_the_findings_once` (a `CountingDetector` that plants one person span at `Span(start=0, end=5)` for any text; sample contract; after `review`, one `DETECTOR_FINDINGS` record and one call); `test_privacy_and_send_add_no_call` (after `review`, `privacy --confirm` and `send` with the echo step and the stand-in client of stage 6: still one call and one record); `test_privacy_finishes_a_draft_whose_detector_failed` (a `FailingDetector` env: `review` returns 5; the review is a Draft; then a working `CountingDetector` env on the same folder: `privacy --review ID` returns 0 and one call is made).
  - **Done when:** `.venv/bin/uv run pytest src/clause_tracer/cli/tests/test_detector_wiring.py` reports 4 passed, and the existing `cli` tests still pass; `scripts/check.sh` exits 0.
  - **Rules:** Constitution D5 (a field with a default, no break), T3; stage 6 plan S6-M5-T6, T7; O-94.
  - **Depends on:** S7-M4-T1

- [x] **S7-M4-T3: Raise `find` to version 2**
  - **Build:** In `src/clause_tracer/cli/pipeline.py`, set `version=2` in `find_step`. Change the module docstring line "Every step is code-only and version 1." to "Every step is code-only. The `find` step is version 2 (stage 7: its input now includes what the detector found). The other steps are version 1." Update the step table in the `cli` README, and add to its "Known limits" the line: "A Draft made before stage 7 has a `find` record of version 1, made with no detector. When it is sent, `find` runs again as version 2 and the detector's findings are saved, but the user is not shown them, because the confirmed list is a separate record (stage 7 question 8)."
  - **Files:** `cli/pipeline.py`, `cli/README.md`, `cli/tests/test_pipeline.py`.
  - **Tests first:** `test_find_step_is_version_2`; `test_other_steps_stay_version_1` (read, split, links, group, anonymise).
  - **Done when:** both tests pass and every other `cli` test still passes (a test that reads the stored `find` version is changed to 2 in this commit; expected values of owner tables are not touched); `scripts/check.sh` exits 0.
  - **Rules:** stage 6 plan section 9 (Stage 7); Constitution T11 (no owner table changes).
  - **Depends on:** S7-M4-T2

- [x] **S7-M4-T4: Check the exit code and the leaks**
  - **Build:** Add tests only. No new code unless a test fails for a real reason; then stop and report.
  - **Files:** `cli/tests/test_exit_codes.py`, `tests/test_leaks.py`.
  - **Tests first:** in `test_exit_codes.py`: `test_detector_error_exits_5` (`exit_code_for(DetectorError({"reason": "engine_failed"})) is ExitCode.LOCAL`). In `tests/test_leaks.py` (**promise test**, testing strategy section 8, "Leaks in requests and logs"): `test_detector_failure_leaks_no_contract_text` (a `FailingDetector` whose error context is only the reason and a class name; a contract text with `CONTRACT_CANARY`; run `review` with a log folder; join stdout, stderr and every log file; after `casefold()` and again with white space removed, the canary is absent; **positive control:** the saved `SOURCE_FILE` record holds the canary, and the joined text holds `detector_failed`).
  - **Done when:** both tests pass; `scripts/check.sh` exits 0.
  - **Rules:** testing strategy section 8; Constitution T13 (a promise gets its test); I7.
  - **Depends on:** S7-M4-T2, S7-M1-T1

- [x] **S7-M4-T5: Wire the real detector without loading it at start-up**
  - **Build:** In `src/clause_tracer/cli/_wiring.py`, inside `build_cli_env` only (never at the top of the module), add `from clause_tracer.adapters.presidio import IDENTITY, PresidioDetector`. Pass `detector=PresidioDetector()` and `detector_name=IDENTITY` to `CliEnv` in place of `NoDetector()`. `NoDetector` stays in `pipeline.py` for the tests.
  - **Files:** `cli/_wiring.py`, `tests/test_architecture.py`, `cli/README.md`.
  - **Tests first:** in `tests/test_architecture.py`: `test_build_cli_env_loads_no_presidio_or_spacy` (a child process runs `from clause_tracer.cli._wiring import build_cli_env; build_cli_env(); import sys; print(sorted(n for n in sys.modules if n.split('.')[0] in ('spacy', 'presidio_analyzer')))` and prints `[]`); the existing `test_importing_cli_loads_no_presidio_or_spacy` stays green. In `cli/tests/test_wiring.py`: `test_build_cli_env_holds_the_presidio_detector` (`type(env.detector).__name__ == "PresidioDetector"` and `env.detector_name == IDENTITY`).
  - **Done when:** the two new tests and the existing architecture test pass; `scripts/check.sh` exits 0.
  - **Rules:** Constitution A-rules on import walls (adapters are passed in; only `cli` wires); stage 6 plan section 9 (Stage 7); system design 15.7 ("loaded only in the step that needs it").
  - **Depends on:** S7-M3-T2, S7-M4-T2

- [x] **S7-M4-T6: Prove the confirmed list never drifts**
  - **Build:** Add the end-to-end promise test. No new code unless a test fails for a real reason; then stop and report.
  - **Files:** `tests/test_stage7_end_to_end.py`.
  - **Tests first:** `test_swapped_detector_changes_nothing_after_confirm` (**promise test**, system design 15.7 and testing strategy section 1, "No confirmed item … in any AI request"): with `make_env(..., detector=CountingDetector(plants Karim Benali), detector_name="a")` run `review`, `privacy --confirm`; then build a second env on the same folder with `detector=FailingDetector()` and `detector_name="b"`; run `send` with the echo step and the stand-in client. Assert: the run reaches Ready to check (exit 0); the `FailingDetector` was never called (it would have raised); the stored `anonymise` output holds `Person 1` and not `Karim Benali`; and the first detector's call count is 1. **Positive control:** the confirmed raw record holds an entity whose first span covers `Karim Benali` in the source text. `test_resume_asks_no_detector` (the same, but `resume` after an interrupted send: zero detector calls).
  - **Done when:** both tests pass; `scripts/check.sh` exits 0.
  - **Rules:** Constitution T13; ADR 0008 amendment of 13 Nov 2026; question 9.
  - **Depends on:** S7-M4-T2, S7-M4-T3

### M5: the planted-entity set, the measurements and the close

You can see: two planted sets of 300 cases each with computed offsets (a regression set on seed 7 and a promise set made after the finders are frozen), a control set of contract wording that must stay readable; a test that Presidio plus the code finders leave no token of any cued planted name, company or address readable (200 cued cases in each set, a stated bound on the miss rate), and a report of the uncued cases; the speed of the detector on 60,000 characters; the status lines updated. Branch `feat/repo-m5-planted-set-and-close`.

- [x] **S7-M5-T1: Look at the Text Anonymization Benchmark** (ADR 0008 action item 7)
  - **Build:** Read the benchmark's paper ([Pilán et al., Computational Linguistics, 2022](https://aclanthology.org/2022.cl-4.19/)) and its repository page. Write in `research_notes/Stage 7 planning/tab-look.md` (git-ignored) the answers to these six questions, each with its source and the date: (1) the licence of the data; (2) the number of documents and what they are (the search of 6 Dec 2026 gave 1,268 English court cases); (3) the entity types it labels; (4) whether it labels company names and addresses; (5) whether the text holds real people; (6) whether it may be used to test this app. Copy a summary of five lines into section 9 of this plan, under "The Text Anonymization Benchmark". Download nothing into the repo. A download, if the owner wants one, goes into `research_notes/datasets/`, which is git-ignored.
  - **Files:** `research_notes/Stage 7 planning/tab-look.md` (not committed), `docs/plans/stage-07-presidio-adapter.md` (section 9 only).
  - **Tests first:** None. A research task has no code.
  - **Done when:** the six answers exist with sources and dates, and section 9 holds the summary. The owner reads it before T3 (it may change the planted set).
  - **Rules:** ADR 0008 action item 7; AGENTS.md "Keep the repo free of real data"; the rule "Keep test data locally".
  - **Depends on:** None

- [x] **S7-M5-T2: Add Faker as a test-only tool** (waits on question 7)
  - **Build:** Run `.venv/bin/uv add --group dev faker==40.69.0` (the exact patch version: Faker's own docs say a seed gives the same data only with the same version). In `src/clause_tracer/ingest/tests/test_architecture.py`, change `DEV_TOOLS = ("reportlab", "PIL", "pdfplumber")` to `DEV_TOOLS = ("reportlab", "PIL", "pdfplumber", "faker")`. In `docs/testing-strategy.md` section 8, "Test-only tools" row, add: "`faker` builds the planted names, companies and addresses (added in stage 7)". Faker is MIT; the licence check reads the runtime group only.
  - **Files:** `pyproject.toml`, `uv.lock`, `ingest/tests/test_architecture.py`, `ingest/tests/test_dev_tools.py`, `docs/testing-strategy.md`.
  - **Tests first:** in `src/clause_tracer/ingest/tests/test_dev_tools.py`: `test_dev_tools_names_faker` (`DEV_TOOLS == ("reportlab", "PIL", "pdfplumber", "faker")`, imported from `test_architecture`). The existing tests of both files must pass with the longer tuple.
  - **Done when:** `.venv/bin/uv sync --locked` exits 0 and `scripts/check.sh` exits 0.
  - **Rules:** testing strategy section 8 ("Test-only tools"); question 7.
  - **Depends on:** None

- [x] **S7-M5-T3: Build the planted-case generator** (waits on question 7)
  - **Build:** Create `tests/planted.py` (pure; imports `faker`, never Presidio). It defines `@dataclass(frozen=True, slots=True, kw_only=True) class PlantedCase` with `case_id: str` (`f"{kind.value}-{template}-{index:02d}"`), `text: str`, `kind: PlaceholderKind`, `entity: str` (the planted words), `start: int`, `end: int` (`text[start:end] == entity`), `template: str` (`"T1"` to `"T8"`), `typed: bool` (the entity is passed as a typed party) and `cued: bool` (a code finder is expected to catch it without Presidio; see the table below). It defines `REGRESSION_SEED: Final[int] = 7`, `PROMISE_SEED: Final[int] = 11`, `REGRESSION_TEMPLATES: Final = ("T1", "T2", "T3", "T4")`, `PROMISE_TEMPLATES: Final = ("T5", "T6", "T7", "T8")`, `def build_planted_cases(seed: int, templates: tuple[str, ...]) -> tuple[PlantedCase, ...]`, and the two wrappers `build_regression_set()` and `build_promise_set()`. **Seed 7 is development data** (question 7, change D): the finders were already run against it on 6 Dec 2026, so a green result on the regression set is a regression check and not the promise. The promise set uses new seed 11 and new templates T5 to T8, written below before any run, and its first run is the promise run: do not run any finder or detector on it before S7-M5-T4 and do not change a template after that run. The build:
    - `fake = Faker("en_GB")` and `fake.seed_instance(seed)`.
    - For each kind in the order `PERSON`, `COMPANY`, `ADDRESS`, for each template in `templates`, for `index` 0 to 24 (so 300 cases for four templates): make the entity, then the text.
    - **Entities.** Person: `f"{fake.first_name()} {fake.last_name()}"`. Company: `f"{fake.last_name()} {noun} {suffix}"` with `noun = fake.random_element(("Studio", "Systems", "Partners", "Works", "Labs"))` and `suffix = fake.random_element(("Ltd", "Limited", "Inc", "LLC", "LLP"))`; for templates `T3` and `T7` the company has no suffix. Address: `f"{fake.building_number()} {fake.street_name()}, {fake.city()} {fake.postcode()}"`; for templates `T3` and `T7` it is `f"{fake.building_number()} {fake.street_name()}"`. A generated word that holds `'`, `-` or a letter outside Latin-1 is drawn again (known limits of `privacy`: names with an apostrophe or hyphen, capitals outside Latin-1).
    - **Templates** (`{E}` is the entity): PERSON `T1` `"(2) {E} of the address stated above (\"the Developer\")."` (typed); `T2` `"Signed by {E}, Director."`; `T3` `"The work was reviewed by {E} last week."`; `T4` `"{E}'s team will deliver the Services."`; held-out set: `T5` `"(2) {E} (\"the Consultant\"), of the address stated above."` (typed); `T6` `"Executed by {E}, Managing Director, for the Consultant."`; `T7` `"Please send the draft to {E} before Friday."`; `T8` `"{E} will attend the kick-off meeting."`. COMPANY `T1` `"(1) {E} (\"the Agency\") engages the Developer."` (typed); `T2` `"This Agreement is made with {E} on the date above."`; `T3` `"Invoices are issued by {E} each month."`; `T4` `"{E}'s liability is limited."`; held-out set: `T5` `"(1) {E} (\"the Client\") engages the Consultant."` (typed); `T6` `"Signed for and on behalf of {E}."`; `T7` `"Support is provided by {E} on request."`; `T8` `"{E}'s obligations survive termination."`. ADDRESS `T1` `"The Developer's address is {E}."` (typed, as the address of a typed party named `"Karim Benali"`); `T2` `"Notices go to {E}."`; `T3` `"The site is at {E}."`; `T4` `"The Agency has moved to {E} from the old office."`; held-out set: `T5` `"The Consultant's address is {E}."` (typed, as the address of a typed party named `"Karim Benali"`); `T6` `"Please send notices to {E}."`; `T7` `"The warehouse is at {E}."`; `T8` `"The Client has moved to {E} from the old office."`.
    - `typed` is true for `T1` and `T5` only. `cued` is true for PERSON `T1`, `T2`, `T5` and `T6`, COMPANY `T1`, `T2`, `T4`, `T5`, `T6` and `T8`, and ADDRESS `T1`, `T2`, `T4`, `T5`, `T6` and `T8`; it is false for PERSON `T3`, `T4`, `T7` and `T8`, COMPANY `T3` and `T7`, and ADDRESS `T3` and `T7`. So in each set 200 cases are cued and 100 are not. **Checked on 6 Dec 2026** with Faker 40.69.0 and the finders of `privacy` as they stand, in a scratch script and with no detector: all 200 cued cases were fully hidden, and 98 of the 100 uncued cases left a word readable. The cued groups of the regression set therefore do not fail by construction. The promise set has not been run.
    - The result is a tuple in generation order. Calling it twice with the same seed gives equal tuples.
    - **The control set.** `CONTROL_CASES: tuple[ControlCase, ...]` (`ControlCase`: `text: str`, `watch: str`, `start: int`, `end: int`, computed by `text.index(watch)`), eight fixed invented sentences, each with the words that must stay readable: `"This Agreement is governed by the laws of England and Wales."` (watch `"England and Wales"`); `"The Supplier shall comply with the Companies Act 2006."` (`"Companies Act 2006"`); `"Personal data must meet the Data Protection Act 2018."` (`"Data Protection Act 2018"`); `"Any dispute goes to the High Court of Justice in London."` (`"High Court of Justice"`); `"Notices to the Company shall be sent in writing."` (`"Company"`); `"Personal data will be stored in Ireland."` (`"Ireland"`); `"The Information Commissioner's Office may be told."` (`"Information Commissioner's Office"`); `"This Agreement is made between Alder Holdings Limited (the \"Supplier\") and Brook Foods PLC (the \"Customer\"). The Customer shall pay the Supplier within 30 days."` (watch `"Customer shall pay the Supplier"`). The control set has no pass mark: it measures the share of watch words that a detector hides by mistake (the cost of mapping `ORG`, question 3).
    - **Saved cases.** `.venv/bin/uv run python tests/planted.py --write` writes `tests/fixtures/planted_cases.json` (both sets, every field of every case) and `tests/fixtures/planted_manifest.json` (seeds, Faker version, template ids, and the SHA-256 of the cases file). Only this command regenerates them (Constitution T11).
  - **Files:** `tests/planted.py`, `tests/test_planted_generator.py`, `tests/fixtures/planted_cases.json`, `tests/fixtures/planted_manifest.json`, `tests/README.md` (one line naming `planted.py` and the write command).
  - **Tests first:** in `test_planted_generator.py`: `test_each_set_has_300_cases_and_100_of_each_kind`; `test_the_saved_cases_match_the_generator` (regenerating both sets equals `planted_cases.json`, and the file's SHA-256 equals the manifest's; with Faker pinned this holds, and a failure names the Faker version); `test_the_two_sets_share_no_template_or_seed`; `test_control_offsets_point_at_the_watch_words`; `test_offsets_point_at_the_entity` (for every case `text[start:end] == entity` and `0 <= start < end <= len(text)`); `test_case_ids_are_unique`; `test_same_seed_gives_the_same_cases` and `test_other_seed_gives_other_cases`; `test_no_entity_holds_a_known_limit_character` (no `'`, no `-`, every character `<= "ÿ"`); `test_typed_and_cued_flags` (typed only for `T1` and `T5`; cued exactly as in the rule above: 200 cued, 100 not, in each set); `test_company_t3_t7_have_no_suffix` (no entity of `COMPANY` `T3` or `T7` ends in a word of `("Ltd", "Limited", "Inc", "LLC", "LLP")`); `test_generator_makes_no_network_call` (runs under the default `--disable-socket`).
  - **Done when:** `.venv/bin/uv run pytest tests/test_planted_generator.py` reports 12 passed; `scripts/check.sh` exits 0.
  - **Rules:** testing strategy sections 1 and 7.1 (planted personal data: generated, offsets computed by code, never typed); AGENTS.md "Keep the repo free of real data"; question 7.
  - **Depends on:** S7-M5-T2, S7-M5-T1

- [x] **S7-M5-T4: Check the code finders alone against the cued cases**
  - **Build:** Create `tests/planted_check.py` with `def survivors(case: PlantedCase, detector: PiiDetector) -> tuple[str, ...]`. It builds `document = read_pasted_text(case.text)`, `clauses = split_clauses(document)` and `links = map_links(document, clauses)` (all three from `clause_tracer.ingest` and `clause_tracer.links`, as the `read`, `split` and `links` steps of `cli/pipeline.py` do), then `PrivacyInput(document=..., clauses=..., parties=parties, terms=links.terms)`, where `parties` is `(Party(name=case.entity, address=None, yours=False),)` for a typed `PERSON` or `COMPANY` case, `(Party(name="Karim Benali", address=case.entity, yours=False),)` for a typed `ADDRESS` case, and `()` otherwise. It runs `find_personal_data`, `group_entities` and `anonymise`, and returns the tuple of tokens of the entity that remain readable in the sent text outside placeholders. A token is a run of `\w` characters of 3 or more characters, and the words `Ltd`, `Limited`, `Inc`, `LLC` and `LLP` do not count. The readable text is `"\n".join(planted_text.text[segment.sent.start:segment.sent.end] for segment in planted_text.segments if segment.entity_id is None)`, where `planted_text` is the `PlaceholderText` that `anonymise` returns. The tokens are `re.findall(r"\w+", case.entity)`, kept when `len(token) >= 3` and the token is not exactly (case-sensitive) one of `Ltd`, `Limited`, `Inc`, `LLC`, `LLP`. A token remains when `re.search(rf"\b{re.escape(token)}\b", readable)` finds it (case-sensitive, whole word). The function returns the remaining tokens in the order of the entity. This is the check run in a scratch file on 6 Dec 2026, which searched the whole placeholder text; it is made exact here by reading only the segments with no entity. **Before the first run of the promise test,** write the commit hash of `main` and the SHA-256 of `tests/fixtures/planted_cases.json` into section 9 under "The promise run" in the same commit as `tests/planted_check.py`.
  - **Files:** `tests/planted_check.py`, `tests/test_planted_code_finders.py`.
  - **Tests first:** `test_survivors_finds_a_name_that_is_not_hidden` (a case with `NoDetector` and no typed party for `PERSON` `T3`: `survivors` is not empty; this proves the check can fail); `test_regression_cued_cases_are_hidden_by_code_alone` (regression check on the seed 7 set: for every case with `cued` true, `survivors(case, NoDetector()) == ()`, the failing case ids printed); `test_promise_cued_cases_are_hidden_by_code_alone` (**promise test**, Spec 11 and ADR 0008, on the promise set of seed 11 and templates T5 to T8: the same rule; the first run of this test is the promise run, so no finder may change between the freeze and this run, and the commit hash of the finders and the SHA-256 of the cases file are written into section 9 before it runs); `test_control_words_stay_readable_by_code_alone` (prints the share of control watch words that code alone hides; asserts only that it is a number from 0 to 1); `test_report_of_uncued_cases_by_code_alone` (prints the share of uncued cases with survivors for each kind, asserts nothing but that the share is a number from 0 to 1).
  - **Done when:** `.venv/bin/uv run pytest tests/test_planted_code_finders.py` passes in under 2 minutes on this computer; `scripts/check.sh` exits 0. If `test_promise_cued_cases_are_hidden_by_code_alone` fails for a real case, stop: it is a fault in a `privacy` finder or a template, and the owner decides (question 12). Do not change a template or a finder to make it pass. After a fix, the old promise set becomes development data and a new unseen set carries the pass (question 12).
  - **Rules:** Constitution T13; system design 15.4 ("every Spec 14.5 name and address is replaced by code alone"); ADR 0008 action item 2 (score "any token survives" per type).
  - **Depends on:** S7-M5-T3

- [x] **S7-M5-T5: Check Presidio plus the code finders on the planted set**
  - **Build:** In `tests/test_planted_entities.py`, every test is marked `real_model`. A module-scoped fixture gives `PresidioDetector()`.
  - **Files:** `tests/test_planted_entities.py`.
  - **Tests first:** `test_every_cued_case_is_hidden_with_presidio` (**promise test**, Spec 11 and system design 15.7 "Done when", on both sets: for every case with `cued` true, `survivors(case, detector) == ()`; the failing ids printed; the seed 7 result is a regression check and the seed 11 result carries the promise); `test_control_words_with_presidio` (prints, for each control case, whether the watch words are still readable with `PresidioDetector()`, and the share hidden by mistake; no pass mark; this is the measured cost of mapping `ORG`, question 3); `test_report_of_uncued_cases_with_presidio` (for each set, kind and template that holds uncued cases, prints one line `kind template survivors/total`, then one line `kind uncued share`; asserts only that the numbers are consistent: survivors do not exceed totals); `test_presidio_adds_to_the_code_finders` (the number of uncued cases with survivors under `PresidioDetector()` is less than or equal to the number under `NoDetector()` for each kind; a larger number is a fault, because the detector only adds spans).
  - **Done when:** `.venv/bin/uv run pytest -m real_model tests/test_planted_entities.py -rP` passes on CI (Linux and Windows), and the printed report is attached to the pull request. On this computer, run it once only if the owner agrees; the planner's estimate is 300 short texts through the model. If `test_every_cued_case_is_hidden_with_presidio` fails, stop. Question 12 says what happens next: the stage stops for the owner, nothing in the set or the finders is loosened, and a change of model follows ADR 0008's switch rule only.
  - **Rules:** Constitution T13, T11; ADR 0008 (switch rule, planted-entity set); testing strategy section 1.
  - **Depends on:** S7-M5-T4, S7-M3-T5

- [x] **S7-M5-T6: Read the planted report and say whether the done-when holds (Owner)**
  - **Build:** Owner only. The owner reads the report of S7-M5-T5 (the uncued shares for each kind and the control set) and says whether the claim holds, under question 12. The claim is stated with its bound, not as "every": "On the planted promise set (invented data, 200 cued cases), Presidio plus the code finders left no token of any cued entity readable: 0 misses in 200, with a one-sided 95 percent upper bound on the miss rate of 1.5 percent. Uncued cases are measured, not passed. This does not show that real contracts are protected." If a cued case missed, the numbers replace "0" and the stage stops for the owner. The agent ticks it after the owner says so, and writes the owner's words into section 9.
  - **Files:** `docs/plans/stage-07-presidio-adapter.md` (section 9).
  - **Tests first:** None. The owner's reading is the check.
  - **Done when:** the owner has said so.
  - **Rules:** Constitution T11; question 12.
  - **Depends on:** S7-M5-T5

- [x] **S7-M5-T7: Measure the speed on 60,000 characters**
  - **Build:** In `src/clause_tracer/adapters/tests/test_presidio_speed.py`, add `test_speed_on_60000_characters`, marked `timing` and `real_model`. It builds the text with a helper `def speed_text() -> str` in the same file: it repeats the text of `adapters/presidio/samples/sample.txt` until it has at least 60,000 characters and cuts it to exactly 60,000. The test times `PresidioDetector().find` in two parts with `time.perf_counter()`: the first call (which loads the model), then a second call on the same text. It prints one line `load_and_first_find_seconds=<float> second_find_seconds=<float> characters=60000 windows=<int>` and asserts only that both calls return a tuple. In `.github/workflows/nightly.yml`, add a step to the `ubuntu-latest` job: `- run: uv run pytest -m "timing and real_model" -rP -p no:cacheprovider`. Do not add a Windows job.
  - **Files:** `adapters/tests/test_presidio_speed.py`, `.github/workflows/nightly.yml`.
  - **Tests first:** `test_speed_text_is_exactly_60000_characters` (an ordinary test, no marker: `speed_text()` returns exactly 60,000 characters and starts with the first line of the sample; `test_speed_test_carries_both_markers` (read `test_presidio_speed.py` with `ast`: `test_speed_on_60000_characters` is decorated with `pytest.mark.timing` and `pytest.mark.real_model`, so the pull request step of S7-M3-T5 leaves it out)).
  - **Done when:** the two ordinary tests pass; the workflow has the step; the first nightly run (or `workflow_dispatch`) prints the line. Copy the line into section 9 and into the "Measured" part of the `adapters/presidio/README.md`. Question 11 says the CI number stands in for "an ordinary laptop".
  - **Rules:** ADR 0008 action item 1; Spec 13; the owner's rule that heavy runs go to CI; stage 5 (the `timing` marker is a measurement, not a check).
  - **Depends on:** S7-M3-T5

- [x] **S7-M5-T8: Close the stage**
  - **Build:** Update these lines in one commit, in British English, short sentences ([WRITING_DOCS.md](../../WRITING_DOCS.md) section 9 is the checklist):
    - `AGENTS.md`, "Where the project stands": add "Build stage 7 is done: `adapters/presidio` holds the pinned Presidio detector (windows, no download, `DetectorError`), and `cli` stores the detector's findings as a raw record. Stage 8, `checking`, is next." and change the sentence that says the `presidio` adapter is not built.
    - `README.md`: the status line.
    - `docs/spec.md` section 13: tick "Presidio's speed on a 60,000-character text…" with the measured line; leave the download size to stage 12.
    - `docs/testing-strategy.md` section 13: the "No planted-entity set" row becomes "closed in stage 7" with the date.
    - `docs/system-design.md` 15.7: add "**Built (date).**" with what was built and the two measurements.
    - `docs/plans/README.md`: check the stage 7 row (added with this plan), and in the one list: remove or mark closed the rows "The detector port says it raises nothing…", "Speed of Presidio on a 60,000-character contract, and its download size (stage 7)" (rewrite it to "Download size of the installer with the model (stage 12)", because only the speed closes here; `docs/spec.md` section 13 keeps the size item open), "The set of planted personal data is not built (stage 7)", "The pinned Presidio settings and their test, and a look at the Text Anonymization Benchmark (stage 7)", and the "Work moved" row "The detector's findings as a raw record". Add the new known limits of section 9 under "Known limits by module", as `adapters/presidio`.
    - `docs/adr/0008-personal-data-detection-bundle.md`: do not tick anything. In the final report to the owner, list which action items are now done (1, 2, 3 and 7) for the owner to tick.
    - Section 9 of this plan, and the status of this plan to Done only after the owner confirms.
  - **Files:** `AGENTS.md`, `README.md`, `docs/spec.md`, `docs/testing-strategy.md`, `docs/system-design.md`, `docs/plans/README.md`, `docs/plans/stage-07-presidio-adapter.md`.
  - **Tests first:** None (a docs change). The checks are `scripts/copy_lint.py` and the read in "Done when".
  - **Done when:** `scripts/check.sh` exits 0, every link in the changed files resolves (`grep` for `](` targets of the new rows by hand), and no line says that the Presidio adapter is not built.
  - **Rules:** [plans README](README.md) "When the stage is done"; Constitution S3.
  - **Depends on:** S7-M5-T6, S7-M5-T7

## 6. Open questions

Each question holds a recommendation, and the tasks are written with it. The owner decides. When the owner answers, record the decision in its home (named in the "Needed by" row or in the recommendation) in the same change, and put the link in the last column.

| # | Question | Needed by task | Recommendation | Owner's answer |
| --- | --- | --- | --- | --- |
| 1 | May `core` get a named `DetectorError` (code `detector_failed`, reasons `model_missing`, `model_wrong`, `engine_failed`, `not_covered`, `bad_result`, exit 5), and may the `PiiDetector.find` docstring change from "Raises: None" to name it? The port is an accepted shape (system design 3.4), so the owner must agree. Today an unnamed detector error would end as `internal`, exit 1 (stage 6 O-94) | S7-M1-T1, S7-M1-T2 | Yes. Failing closed is already decided (stage 4 questions 7 and 8). A named error gives the user words and exit 5, and a test can name it. | *Research check 6 Dec 2026: keep; the port is an accepted shape, so the owner must agree; see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 1. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, add `DetectorError`.** |
| 2 | May the licence check allow `BSD`, `Apache 2.0`, `ISC`, `ISC License`, `0BSD`, `Zlib`, `CC0-1.0` and `CNRI-Python` as texts, and `certifi` and `tqdm` (MPL-2.0, like `pikepdf`) by name? `spaCy` and `Presidio` pull in packages with these licences. The rule today is MIT, MIT-0, BSD and Apache, with a short list of named exceptions (testing strategy section 8, ADR 0016) | S7-M2-T2 | Yes. All eight texts are permissive. MPL-2.0 is already allowed for `pikepdf`, so the same weak copyleft in two small libraries is the same position. The owner records it in testing strategy section 8. | *Research check 6 Dec 2026: keep (testing strategy section 8); see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 2. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, allow the 8 texts and `certifi` and `tqdm`.** |
| 3 | Which spaCy labels become which placeholder kind? `en_core_web_md` has no address label. Its `GPE`, `LOC` and `FAC` labels mark places, such as a country, a city or a building. Spec 4.2 lists the replaced kinds (people, companies, addresses, emails, phones, IDs, banks) and asks Presidio to find "company names and full addresses" | S7-M2-T3 | `PERSON` to person and `ORG` to company only. The code finders own addresses (stage 4: street patterns and postcode chains), and the model cannot find a full address. If `GPE`, `LOC` and `FAC` were mapped to address, every country and city in the contract would be hidden, including "registered in England and Wales" in the parties clause, and the AI could not read wording about where data is kept. The alternative is to map them, at that cost; the mapping is one constant (`MODEL_TO_PRESIDIO` and `ENTITY_KINDS`), so a change is one line and one test. The owner records the answer in Spec 4.2, which now says Presidio finds addresses. | Approved 6 Dec 2026 (change A in [the answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md)): `PERSON` to person and `ORG` to company, every other label named in `LABELS_TO_IGNORE`, no ORG filter yet, the control set measures the cost. Change B (NER-only load) was declined on 6 Dec 2026 after the CUAD run. Spec 4.2 updated 6 Dec 2026. |
| 4 | Which Presidio recognisers load? | S7-M3-T1 | Only `SpacyRecognizer` (the NER net). The code finders already own email, phone, ID and bank patterns with their checks (stage 4), so the predefined pattern recognisers would add overlapping, lower-quality spans, and the email one calls `tldextract`, which can fetch a list from the network. | *Research check 6 Dec 2026: keep; build order added to S7-M3-T1; see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 4. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, only `SpacyRecognizer`.** |
| 5 | Window size, overlap and break rule | S7-M2-T4 | 20,000 characters with an overlap of 1,000, and a break in the last 1,000 characters of a window at the first of these places: just after a blank line, a line break, a sentence end, or white space; else a hard cut. Measured on 6 Dec 2026, a window adds about 65 MB (200 MB is a safe upper bound), and a 400,000-character PDF text is 20 windows. The "1 GB" figure is spaCy's old error text, not its documentation. A name longer than 1,000 characters cannot exist. | Approved 6 Dec 2026 (change C in [the answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md)): 20,000 and 1,000; break order blank line, line break, sentence end, white space, hard cut; the memory sentence is corrected in section 4. |
| 6 | Does the detector run in the main process or in a child process with a memory limit, as the file reader does? | S7-M3-T2 | In the main process. The memory is bounded by the window (about 200 MB, plus the model). The text is already read and limited, so it is not a hostile file. A child process would cost start-up time and code for no gain. A later stage can move it. | *Research check 6 Dec 2026: keep the main process; one test added to S7-M3-T2 (no call over 20,000 characters); see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 6. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, the main process.** |
| 7 | How is the planted set made? ADR 0008 action item 2 says "Faker with real dictionaries", and AGENTS.md says "keep the repo free of real data". | S7-M5-T2, S7-M5-T3 | Faker only (`en_GB`, pinned to 40.69.0), no real dictionary and no real person's name. Two sets of 300 cases (100 each of person, company and address): a regression set (seed 7, templates T1 to T4) and a promise set (seed 11, templates T5 to T8, run once after the finders are frozen), plus a small control set. Saved as JSON with a manifest. Faker is a test-only tool. Names with an apostrophe, a hyphen or a letter outside Latin-1 are left out, because they are known limits of `privacy`. | Approved 6 Dec 2026 (change D in [the answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md)): Faker pinned to 40.69.0, seed 7 is the regression set, the promise set is seed 11 with templates T5 to T8, saved as JSON with a manifest, ADR 0008, amendment of 6 Dec 2026. |
| 8 | What happens to a Draft that was made before stage 7 (its `find` record is version 1, made with no detector) and is sent after the change? The `find` step is now version 2, so its key changes and it runs again, now with Presidio. The confirmed list is a separate raw record, and `anonymise` reads only that list, so what is sent does not change. | S7-M4-T3 | Nothing is built. Only the developer has such Drafts; no release exists. The new findings are not shown to the user for that Draft. Write it as a known limit in the `cli` README and in section 9. | *Research check 6 Dec 2026: keep (no outside research); see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 8. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, a known limit; build nothing.** |
| 9 | May the detector's findings be reused forever for the same text in one review (a lookup by the SHA-256 of the text)? The record holds spans, the hash and the detector's name, no text. | S7-M4-T1 | Yes. This is the privacy promise: a resume never asks a newer model, so the list the user confirmed cannot drift. The first answer is raw data (D1). | *Research check 6 Dec 2026: keep (no outside research); see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 9. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, reuse for the same text in one review.** |
| 10 | The words of `detector_failed` for the user | S7-M1-T1 | The four texts in S7-M1-T1 (the general row and the reasons `model_missing`, `model_wrong` and `engine_failed`). They say that nothing was sent anywhere and what to do next. They are the planner's draft; the owner may reword them (the rows in `ux-copy.md` section 4.19 are the home). | *Research check 6 Dec 2026: keep (no outside research); the owner may reword; see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 10. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, accept the four texts.** |
| 11 | Spec 13 asks for the speed "on an ordinary laptop". The owner's computer is weak, and heavy runs go to CI. Is a measurement on the Linux CI runner enough to tick it? | S7-M5-T7 | Yes, with the runner's name and the line in the README, and the words "measured on a CI runner, not on a laptop, on the sample text repeated to 60,000 characters, not on a real contract" (ADR 0008 action item 1 names a real one). Windows is not measured. The first real number from a user's laptop can replace it later. | *Research check 6 Dec 2026: keep; wording added in S7-M5-T7; see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 11. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, a CI runner, with the plain label.** |
| 12 | What does "Presidio plus the code finders catch every planted name, company and address" (Spec 11, system design 15.7) mean for a name with no cue? spaCy `md` cannot be expected to find a bare invented name in every sentence. And what happens if the test fails? | S7-M5-T4, S7-M5-T5, S7-M5-T6 | Two groups. **Cued cases** (a typed party, an honorific, a signature phrase, a company ending, a postcode: 200 of the 300 cases, flagged `cued` in S7-M5-T3) must be hidden in 100% of the cases, by code alone and again with Presidio; a failure stops the stage for the owner. **Uncued cases** (100 of the 300) are measured and reported by kind, with no pass mark, and Presidio must never make them worse. If a cued case fails, nothing in the set or the finders is loosened to pass; the owner decides, and a model change follows ADR 0008's switch rule only. | Approved 6 Dec 2026 (change E in [the answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md)): the claim is "no miss seen, with a bound", not "every"; recorded in Spec 11, system design 15.7 and the ADR 0008 amendment on 6 Dec 2026. |
| 13 | `en_core_web_md` is MIT-licensed, but its metadata lists training sources: OntoNotes 5 (commercial, licensed by Explosion) and WordNet 3.0. Does the app need a notice? | None in this stage (stage 12, the third-party licences page, [Spec 13](../spec.md#13-open-decisions-before-coding)) | Record the sources on the licences page at stage 12, and do nothing now. The legal position is the owner's ([ADR 0016](../adr/0016-legal-positions-without-a-lawyer.md)). | *Research check 6 Dec 2026 (second check done): keep. The notice duty most likely comes from the MIT and WordNet licences, because the release copy carries the model. The OntoNotes position rests on Explosion's 2019 statement. The owner's legal view (ADR 0016); see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 13. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes. Keep `en_core_web_md`. No alternative found. Stage 12 lists the MIT notice, the WordNet notice and all four training sources.** |
| 14 | The written-by test (stage 6, S6-M1-T16) keeps an allow-list that the owner owns. May `DetectorFindings.text_sha256` and `DetectorFindings.detector_name` be added to it? The first is a hash and the second the name of the detector, such as `presidio-analyzer 2.2.366; spacy 3.8.18; en_core_web_md 3.8.0; config 1`; neither is wording. | S7-M1-T3 | Yes, in the group of ids, codes, hashes and names. | *Research check 6 Dec 2026: keep (no outside research); the owner owns the list; see the [answers report](../../reports/Stage%207%20Presidio%20open%20question%20answers.md), question 14. This is not the owner's answer.* **Owner answer, 6 Dec 2026: Yes, add both fields.** |

## 7. Done when

- [x] Every task above is ticked.
- [x] `scripts/check.sh` passes with no errors.
- [x] Each touched module's README records its shapes (Constitution S3): `core`, `adapters/presidio`, `adapters`, `cli`.
- [x] Every promise the stage touches has its test (Constitution T13): no confirmed list drift (S7-M4-T6), no contract text in a detector error (S7-M4-T4), no network use (S7-M3-T3), the cued planted cases (S7-M5-T4 and T5).
- [x] The lines that state the project's status are updated (S7-M5-T8).
- [x] The owner has been told what was built, and what the next stage should know.
- [x] Every deviation is recorded in section 10, and "Notes for the next stage" sums them up.
- [x] Presidio plus the code finders catch every cued planted name, company and address, and the owner has read the report of the rest (S7-M5-T5, S7-M5-T6).
- [x] The speed on a 60,000-character text is measured and written down (S7-M5-T7).
- [x] The loaded engine, model and recogniser list are asserted by a test (S7-M3-T3).
- [x] The `real_model` tests run green on Linux and Windows CI (S7-M3-T5).

## 8. Change log

| Date | Change | Why |
| --- | --- | --- |
| 6 Dec 2026 | Plan written as Draft by the planner. It rests on the owner's goal of 6 Dec 2026 to plan stage 7 without questions; every owner choice is in section 6 with a recommendation. | A strong model plans, a cheaper model builds (README, "Who writes and who implements") |
| 6 Dec 2026 | Owner approved changes A to E of the answers report (chat, 6 Dec 2026): every label named, new break order and corrected memory text, seed 7 as regression set with a held-out promise set and control set, and the claim stated with its bound. Rows 3, 5, 7 and 12 hold the answer. Section 4 memory and model facts corrected. Status stays Draft: the owner has not accepted the plan or answered the other questions. | Report "Stage 7 Presidio open question answers" |
| 6 Dec 2026 | Owner declined change B (NER-only load) after the CUAD run: `config 1`, the stock `SpacyNlpEngine`, no NER-only tests. | At 32,000 characters a second the full pipeline needs about 2 s for 60,000 characters, so there is no speed problem. B saved under a second, overrode a Presidio loader, left the empty-lemma path untested, and gave different spans from Presidio's own pipeline in 239 of 510 contracts (it lost 12 spans and added 153). |
| 6 Dec 2026 | Hand-over check run (README, "Before you hand it over"): every 15.7 "Builds" and "Done when" item maps to a task (config and lazy load M3-T1 and T2, engine test M3-T3, raw record M4-T1 to T3, planted set and its check M5-T3 to T6, speed M5-T7); testing strategy sections 1, 3, 4, 7.1 and 8 map to M5, M1-T4 and M3, M4-T5, M3-T3; 15.7 has no "Not yet decided" point, and Spec 13 speed and size are question 11 and a stated leftover; there is no expected-answer table (offsets are computed by code), and the one owner task is M5-T6; 29 task ids are unique; every link and anchor resolves (the `%20` report paths exist); the one-list rows are closed in M5-T8. | The README requires the check before the owner sees the plan |
| 6 Dec 2026 | Owner answered all 14 questions (chat, 6 Dec 2026): yes to the recommended answer on rows 1, 2, 4, 6, 8, 9, 10, 11 and 14; row 13 after a search for another model found none as good and as safe, so `en_core_web_md` stays. Owner accepted the plan, then withdrew the acceptance the same day. Status is Draft. Nothing committed. | Report "Stage 7 Presidio open question answers"; research notes `ontonotes_licence.md` |
| 6 Dec 2026 | Plan review fixes (owner asked for a review of order, gaps and misses). (1) The words of `detector_failed` moved from S7-M4-T4 into S7-M1-T1, because `test_every_stage_6_code_has_words` walks every `LocalError` leaf and would fail from the first commit; M4 tasks T5 to T7 became T4 to T6. (2) The CI step is `-m "real_model and not timing"`, so the speed test stays in the nightly run. (3) S7-M3-T1 and T3 "Done when" no longer need the CI step of T5 to be ticked. (4) Wording: four tests in S7-M2-T5, the meaning of `argv=None`, `reversed(load_raw(...))`, the exact `survivors` function, the promise-run hash step, `speed_text()`, `SAMPLE_TEXT`, the `tldextract` stop rule, the model size in the README, and the question 8 known limit in S7-M4-T3. (5) Answers recorded in their homes: Spec 4.2 (question 3), Spec 11, Spec 13 and system design 15.7 (questions 11 and 12), an amendment of ADR 0008 (questions 3, 7, 11, 12 and 13), the plans README one list (question 13). The Spec 13 speed row closes in S7-M5-T8 and the size row stays open. Checked by grep or read: the ingest, links and privacy calls, `PrivacyInput`, `Party`, `Segment`, `FakePiiDetector`, `LinkMap.terms`, `encode` and `decode`, `ExitCode.LOCAL`, `exit_code_for`, `draft_steps`, `_run_sent`, `NoDetector`, `CONTRACT_CANARY`, `InMemoryReviewStore`, `FixedClock`, `test_importing_cli_loads_no_presidio_or_spacy`, and `variant_of` (it reads `reason`). `cli` already imports `adapters.storage.codec`; the closed-pipe test in `test_main.py` uses `make_env` and `list`, so no default test loads the real model. | A review of the Draft before acceptance |
| 6 Dec 2026 | Owner accepted the plan in chat, after the review fixes of the same day. Status set to Accepted. Nothing committed yet. | Plans README: only the owner accepts a plan |
| 6 Dec 2026 | Code review fixes in S7-M1-T3 and S7-M1-T4 (owner told the agent to fix the findings). (1) `DetectorFindings.__post_init__` also refuses a `schema_version` that is not a real `int` (a bool) with the same message, and an empty `detector_name` with `ValueError("detector_name is not empty")`; two tests added to `core/tests/test_shapes.py`. (2) `check_detector_contract` also asserts that each `kind` is `PlaceholderKind.PERSON` or `PlaceholderKind.COMPANY` (the enum has no `ORGANIZATION`), and each per-suggestion assert carries a message with the index and the span, never the text; test `test_contract_catches_a_wrong_kind` added. Two review findings stay open by the owner's choice: no check of the suggestions inside `DetectorFindings`, and no `{code}` in the `model_missing` and `model_wrong` texts. Commit `2241673`. | These change what the code does, so they are plan changes, not deviations (README, "Avoid deviations") |
| 6 Dec 2026 | M2 review follow-up (owner asked to fix 4 small items). Added to section 9 the known limit of the model wheel (`pip install` cannot find it; stage 12 decides). Tests and one named condition changed in code only: exact windows in the break-rule tests, a lock test that reads the `en-core-web-md` entry, and `shares_a_character` in `merge_hits`. No behaviour change. | The M2 code review |

## 9. Notes for the next stage

Filled in by stage 7 on 7 Dec 2026.

**The Text Anonymization Benchmark.** Read 6 Dec 2026 ([paper](https://aclanthology.org/2022.cl-4.19/), [repository](https://github.com/NorskRegnesentral/text-anonymization-benchmark)); the full answers are in `research_notes/Stage 7 planning/tab-look.md`.
1. Licence: MIT (Norsk Regnesentral, 2021-2026); the paper is CC BY 4.0.
2. Size: 1,268 English ECHR judgments, the Introduction and Statement of Facts, with one person to protect in each; splits 1,014 / 127 / 127.
3. Labels: PERSON, CODE, LOC, ORG, DEM, DATETIME, QUANTITY and MISC, plus a masking decision (DIRECT, QUASI, NO_MASK) and a confidential status.
4. Companies and addresses: yes; companies are ORG, addresses are LOC.
5. Real people: yes, so the corpus stays out of the repo; the MIT licence allows a local test, but this stage does not use it and a later external check may.

**The promise run.** The finders are the code at `main` commit `3ebca47decaf307c691d9955bf437ed4ed60e42f`; no finder changed in M5. `tests/fixtures/planted_cases.json` is SHA-256 `a7ecc500746a6c90a8f62bc6ff1945b27c43c267a4ff3f69d1686d5a73180344`. Written 6 Dec 2026, before the first run of the seed 11 promise set.

**The planted claim.** On the planted promise set (invented data, 200 cued cases), Presidio plus the code finders left no token of any cued entity readable: 0 misses in 200, with a one-sided 95 percent upper bound on the miss rate of 1.5 percent. The regression set (seed 7) also had 0 misses in 200. Uncued cases are measured, not passed. This does not show that real contracts are protected. Owner answer, 7 Dec 2026: "Yes, it holds." The CI report (Linux, `real_model` step of pull request 276) gave these numbers:
- Uncued cases with a readable token, both sets together, code alone then Presidio plus code: person 100 of 100 then 2 of 100; company 50 of 50 then 1 of 50; address 48 of 50 then 26 of 50. By set, the address share with Presidio is 0.560 (regression) and 0.480 (promise).
- Control set: Presidio hid 3 of 8 watch phrases by mistake (`Data Protection Act 2018`, `High Court of Justice`, `Company`), a share of 0.375. This is the measured cost of mapping `ORG` to company (question 3).

**The speed.** 7 Dec 2026, nightly workflow started with `workflow_dispatch` on the M5 branch, `ubuntu-latest`: `load_and_first_find_seconds=5.643 second_find_seconds=1.811 characters=60000 windows=4`. Measured on a CI runner, not on a laptop, on the sample text repeated to 60,000 characters, not on a real contract. Windows is not measured (question 11).

**Known limits of this stage (planned).** The model wheel `en-core-web-md` comes from a web address that only `uv` reads (`[tool.uv.sources]`), so `pip install` of the built package cannot find it on PyPI. Stage 12 decides how the installer carries the model. The window rule keeps a name whole only when it is shorter than the overlap of 1,000 characters. A Draft made before stage 7 does not show Presidio's findings (question 8). Presidio's model reads English only; Lingua already warns when a contract does not look English. The speed is measured on a CI runner (question 11). Mapping `ORG` to company can hide statute titles, courts and undefined role words; the control set measures how many (question 3). The claim on the planted set is a bound, not a proof for real contracts (question 12). No source measured `en_core_web_md` on contract text at scale; the CUAD look of 6 Dec 2026 is the only larger check: on 510 real contracts, ORG hits were 173,209, of which 11.7 percent were bare role words and 2.1 percent law-like names; the model overlapped 86.3 percent of company-ending party names and 57.8 percent of other party names; the full pipeline ran at about 32,000 characters a second on a CI runner; and the NER-only load gave different spans in 239 of 510 contracts (12 spans of 192,402 lost). See the answers report. Change B was declined for this reason.

## 10. Deviations from the plan

| Date | Task | What the build does differently | Why | Behaviour changed |
| --- | --- | --- | --- | --- |
| 6 Dec 2026 | S7-M1-T1 | `DetectorError` is imported and listed in alphabetical order in `core/__init__.py`, not after `WrongPassphraseError`. The `detector_failed` row of the owner table `cli/tests/tables/exit_codes.toml` is typed in a commit of its own. | Ruff's import sort needs the alphabetical place, and Constitution T11 keeps code and an owner table apart. The owner approved the row and exit 5. | No |
| 6 Dec 2026 | S7-M1-T3 | `DetectorFindings` is also added to `EXPECTED_FIELDS` in `core/tests/test_shapes.py`. | The parametrised field-order test then covers the new shape too. | No |
| 6 Dec 2026 | S7-M3 review | Owner review follow-up, two error gaps the plan did not cover: (1) a fault while loading the engine now becomes `engine_failed`, as a fault in a window does (S7-M3-T2); (2) `--sample` prints `detector_failed: <reason>` and returns 1 on a `DetectorError` (S7-M3-T4). | The owner asked for both. A raw traceback on load or sample failure broke the error contract. | Yes |
| 7 Dec 2026 | Stage 7 closed | Owner confirmed stage 7 is done; status set to Done and the Done-when list ticked. The owner dropped the lawyer check of question 13 (no lawyer is available); the legal position stays the owner's (ADR 0016). | The owner's answer in chat |
