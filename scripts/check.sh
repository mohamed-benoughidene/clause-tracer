#!/usr/bin/env bash
# The one command agents run before finishing: lint, format, types, import rules, copy and look, tests.
# Stops at the first failure. Uses the repo's own uv (.venv/bin/uv) first, then a uv on PATH (CI).
#
# With no argument it runs everything, as developers do. CI splits the work:
#   static          the checks before the tests
#   collect         list every collected test id into test-parts/collected.txt
#   tests PART      run one part (cli, shell or rest) and record the ids it ran
#   parts           check that the parts ran every collected test exactly once
#   floors          combine the part coverage data and check the coverage floors
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -x .venv/bin/uv ]; then
  run() { .venv/bin/uv run "$@"; }
elif command -v uv >/dev/null 2>&1; then
  run() { uv run "$@"; }
else
  echo "No uv found. Set up first: python3 -m venv .venv && .venv/bin/pip install --no-cache-dir uv && .venv/bin/uv sync" >&2
  exit 1
fi

usage() {
  echo "usage: scripts/check.sh [static | collect | tests cli|shell|rest | parts | floors]" >&2
}

static_checks() {
  run python scripts/check_owner_tables.py
  run python scripts/check_licences.py
  run python scripts/sync_shell_assets.py --check
  run ruff check
  run ruff format --check
  run mypy
  run lint-imports
  run python scripts/copy_lint.py
}

coverage_floors() {
  run coverage report --include='src/clause_tracer/core/*' --fail-under=95
  run coverage report --include='src/clause_tracer/ingest/*' --fail-under=85
  run coverage report --include='src/clause_tracer/links/*' --fail-under=85
  run coverage report --include='src/clause_tracer/privacy/*' --fail-under=85
  run coverage report --include='src/clause_tracer/adapters/*' --fail-under=70
  run coverage report --include='src/clause_tracer/cli/*' --fail-under=60
  run coverage report --include='shell/clause_tracer_shell/*' --fail-under=70
}

# Removes the old record files of one part, so a failed run never leaves a stale file behind.
clear_part_records() {
  mkdir -p test-parts
  rm -f "test-parts/$1.ran" "test-parts/$1.coverage"
}

run_part() {
  local part="${1:-}"
  local -a selection
  case "$part" in
    # Each part names its own folder. The rest part names no path: pytest then uses testpaths
    # (src, tests, shell), so a new test folder runs in this part without a change to this script.
    # It drops shell by node id: pytest does not apply --ignore to a folder that testpaths names.
    cli) selection=(src/clause_tracer/cli) ;;
    shell) selection=(shell) ;;
    rest) selection=(--ignore=src/clause_tracer/cli --deselect=shell/) ;;
    *)
      usage
      exit 2
      ;;
  esac
  clear_part_records "$part"
  if [ "${CLAUSE_TRACER_COVERAGE:-1}" = 0 ]; then
    run pytest -q --reason-at-once --record-ran "test-parts/$part.ran" "${selection[@]}"
  else
    export COVERAGE_FILE="test-parts/$part.coverage"
    run coverage run -m pytest -q --reason-at-once --record-ran "test-parts/$part.ran" "${selection[@]}"
  fi
}

collect_ids() {
  mkdir -p test-parts
  rm -f test-parts/collected.txt
  run pytest --collect-only -qq --record-collected test-parts/collected.txt >/dev/null
}

check_parts() {
  run python scripts/check_test_parts.py test-parts/collected.txt \
    test-parts/cli.ran test-parts/shell.ran test-parts/rest.ran
}

combine_floors() {
  run coverage combine --keep test-parts/cli.coverage test-parts/shell.coverage test-parts/rest.coverage
  coverage_floors
}

mode="${1:-all}"
if [ "$#" -gt 2 ] || { [ "$#" -eq 2 ] && [ "$1" != tests ]; }; then
  usage
  exit 2
fi

case "$mode" in
  all)
    static_checks
    run coverage run -m pytest -q
    coverage_floors
    ;;
  static) static_checks ;;
  tests) run_part "${2:-}" ;;
  collect) collect_ids ;;
  parts) check_parts ;;
  floors) combine_floors ;;
  *)
    usage
    exit 2
    ;;
esac
