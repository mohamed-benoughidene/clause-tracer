"""The paid tool: the one way to send a review to the real AI service (S9-M6-T3).

`python -m clause_tracer.cli.paid --run-limit 0.25 send --review <id>` runs a
normal command with the real OpenRouter client behind the spend guard. The
`clause-tracer` command uses the same live client, with the key read from the
password store. With a saved key, its `send`, `resume` and `rerun` make real paid
calls with no spend cap; with no saved key they refuse with `no_key`. This tool
adds the spend guard, and only the owner starts it (owner, 12 Dec 2026).
The run limit is required and is typed by the person who starts the run. The
total of all paid runs is read from a file outside the repo and stops at
$4.75. The tool prints no money figure.
"""

import argparse
import dataclasses
import sys
from collections.abc import Callable, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path

from clause_tracer.cli.__main__ import main as run_command
from clause_tracer.cli._wiring import build_cli_env
from clause_tracer.cli.engine import cancellable_sleep
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.settings_file import config_dir
from clause_tracer.cli.spend_guard import SpendGuard, SpendLedger
from clause_tracer.cli.words import plain_words
from clause_tracer.core import TOTAL_LIMIT_USD, AiClient, SpendLimits

LEDGER_FILE_NAME = "paid-run-total.json"

ClientFactory = Callable[
    [Callable[[], str], Callable[[], None], Callable[[Decimal], None]], AiClient
]
"""Builds the client from the key reader and the guard's hook; tests pass a fake transport."""


def ledger_path() -> Path:
    """The running-total file: in the settings folder, never in the repo."""

    return config_dir() / LEDGER_FILE_NAME


def with_guard(
    env: CliEnv,
    run_limit: Decimal,
    ledger: SpendLedger,
    guards: list[SpendGuard] | None = None,
    client_factory: ClientFactory | None = None,
) -> CliEnv:
    """The env with the real client behind the spend guard."""

    from clause_tracer.adapters.openrouter import OpenRouterClient

    def real_client(
        key: Callable[[], str],
        hook: Callable[[], None],
        on_cost: Callable[[Decimal], None],
    ) -> AiClient:
        return OpenRouterClient(
            key=key, sleep=cancellable_sleep, before_attempt=hook, on_failed_cost=on_cost
        )

    build = client_factory or real_client
    limits = SpendLimits(run_usd=run_limit, total_usd=TOTAL_LIMIT_USD)

    def make(key: Callable[[], str]) -> AiClient:
        guard = SpendGuard(lambda hook, on_cost: build(key, hook, on_cost), ledger, limits)
        if guards is not None:
            guards.append(guard)
        return guard

    return dataclasses.replace(env, make_ai_client=make)


def _limit(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("the run limit is a number") from None
    if not value.is_finite() or value <= 0:
        raise argparse.ArgumentTypeError("the run limit is more than zero")
    return value


def main(
    argv: Sequence[str] | None = None,
    *,
    env: CliEnv | None = None,
    client_factory: ClientFactory | None = None,
    ledger_file: Path | None = None,
) -> int:
    """Run one command behind the guard. The keyword arguments are for tests."""

    parser = argparse.ArgumentParser(prog="python -m clause_tracer.cli.paid", add_help=True)
    parser.add_argument("--run-limit", type=_limit, required=True)
    parser.add_argument("command_args", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    guards: list[SpendGuard] = []
    ledger = SpendLedger(ledger_file or ledger_path())
    guarded = with_guard(
        env or build_cli_env(), args.run_limit, ledger, guards, client_factory=client_factory
    )
    code = run_command(args.command_args, env=guarded)
    misses = sum(guard.cache_misses for guard in guards)
    if misses:
        print(plain_words("cache_missed", None, {"n": misses}), file=guarded.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
