# tests

Integration and end-to-end tests only, plus the tests of the repo's own tooling.
Unit tests live beside each module, in `src/clause_tracer/<module>/tests/`.

| File | What it tests |
| --- | --- |
| `contracts/` | One behaviour suite per port, run against each fake now and each real adapter from stage 6 |
| `test_cli_end_to_end.py` | The command-line tool, run as a subprocess (the smoke test) |
| `test_architecture.py` | Importing `cli` loads no Presidio or spaCy; every module and adapter folder has its files (testing strategy 12) |
| `test_host_strings.py` | The package's code names only the two allowed hosts (testing strategy 8) |
| `test_copy_lint.py` | The copy lint in `scripts/copy_lint.py`, with small inline strings. A tooling test, not an app test |
| `test_golden_helper.py` | The golden-file helper in the root `conftest.py`, including the missing-file message and line endings |
| `test_check_owner_tables.py` | The owner-table guard in `scripts/check_owner_tables.py`, including its git behaviour |
| `test_workflow_pins.py` | Every GitHub Action in `.github/workflows/` is pinned by commit. A tooling test, not an app test |
| `test_links_sample.py` | The `links` clause fixture against `ingest`, and the sample from text to link map |
| `test_privacy_sample.py` | The `privacy` fixture against `ingest` and `links`, and the sample from text to placeholder text |
| `test_check_licences.py` | The licence check in `scripts/check_licences.py`. A tooling test, not an app test |
| `test_child_clean.py` | A clean text file read through a real child process |
| `test_child_hostile.py` | Hostile files end as named input errors in a real child process |
| `test_child_runner.py` | The runner when a name, a child or a read is unusual |
| `test_limits_real.py` | The real memory limit of the child process |
| `test_file_mutation.py` | A changed Word or PDF file ends as a document or a named input error |
| `test_gitattributes.py` | The line-ending rules of the repo |
| `test_hypothesis_profile.py` | The Hypothesis profiles of the repo, among them `nightly` |
| `test_leaks.py` | No contract or playbook text reaches the logs or the error details (testing strategy 8) |
| `test_stage6_end_to_end.py` | The stage 6 commands on the sample, from Draft to Ready to check, and auto-delete on schedule |
| `test_real_keyring.py` | This computer's real password store; marked `real_keyring` and run in its own CI step |
| `test_socket_block.py` | The default suite blocks every socket, Unix sockets too |
| `planted.py` | Builds the planted personal-data cases and the control set. `uv run python tests/planted.py --write` saves `fixtures/planted_cases.json` and `fixtures/planted_manifest.json` |
| `fixtures/` | Sample contracts and saved AI replies for the tests above. Empty so far; see its README |
