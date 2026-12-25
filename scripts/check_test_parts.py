"""Checks that the test parts ran every collected test exactly once.

The collect step writes the ids of every selected test (COLLECTED). Each part
writes the ids of the tests that finished (RAN). The check fails when a
collected test ran in no part, a test ran that was not collected, or a test
ran more than once, in one part or in two. See conftest.py for the records.
"""

import argparse
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

SHOWN_LIMIT = 20


@dataclass(frozen=True)
class Problem:
    """One way the parts failed, with the node ids it names."""

    message: str
    ids: tuple[str, ...] = ()


def parse_ids(text: str) -> list[str]:
    """The node ids of one record file, one per line; blank lines are left out."""
    return [line for line in text.splitlines() if line.strip()]


def find_problems(collected: Sequence[str], ran_lists: Sequence[Sequence[str]]) -> list[Problem]:
    """Every way the ran lists differ from the collected list. Empty when all is well."""
    if not collected:
        return [Problem("no tests were collected")]
    collected_unique = tuple(dict.fromkeys(collected))
    collected_set = set(collected)
    ran = [test_id for part in ran_lists for test_id in part]
    ran_set = set(ran)
    problems: list[Problem] = []

    not_run = tuple(test_id for test_id in collected_unique if test_id not in ran_set)
    if not_run:
        problems.append(Problem("collected but ran in no part", not_run))

    unknown = tuple(test_id for test_id in dict.fromkeys(ran) if test_id not in collected_set)
    if unknown:
        problems.append(Problem("ran but was not collected", unknown))

    counts = Counter(ran)
    repeated = tuple(test_id for test_id in dict.fromkeys(ran) if counts[test_id] > 1)
    if repeated:
        problems.append(Problem("ran more than once, in one part or in two", repeated))
    return problems


def describe(problem: Problem) -> list[str]:
    """The lines that print one problem: its count and at most SHOWN_LIMIT ids."""
    if not problem.ids:
        return [problem.message]
    lines = [f"{problem.message}: {len(problem.ids)}"]
    lines.extend(f"  {test_id}" for test_id in problem.ids[:SHOWN_LIMIT])
    hidden = len(problem.ids) - SHOWN_LIMIT
    if hidden > 0:
        lines.append(f"  ... and {hidden} more")
    return lines


def main(argv: list[str] | None = None) -> int:
    """Read the record files, print any problem, and return 0 when the parts are complete."""
    parser = argparse.ArgumentParser(
        description="Check that the test parts ran every collected test exactly once."
    )
    parser.add_argument("collected", type=Path, help="the ids the collect step wrote")
    parser.add_argument("ran", type=Path, nargs="+", help="the ids each part wrote")
    args = parser.parse_args(argv)

    missing = [path for path in (args.collected, *args.ran) if not path.is_file()]
    if missing:
        for path in missing:
            print(f"missing file: {path}")
        return 1

    collected = parse_ids(args.collected.read_text(encoding="utf-8"))
    ran_lists = [parse_ids(path.read_text(encoding="utf-8")) for path in args.ran]
    problems = find_problems(collected, ran_lists)
    if problems:
        for problem in problems:
            for line in describe(problem):
                print(line)
        print("test parts: failed")
        return 1
    print(f"test parts: ok ({len(collected)} tests)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
