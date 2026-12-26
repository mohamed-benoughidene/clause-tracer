"""The GitHub Actions are pinned by commit (testing strategy 8, S5-M6-T11)."""

import re
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
PINNED = re.compile(r"(- )?uses: [\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+(\.\d+){0,2}")


def test_every_action_is_pinned_by_commit() -> None:
    lines = [
        line.strip()
        for path in sorted(WORKFLOWS.glob("*.y*ml"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip().startswith(("uses:", "- uses:"))
        # A workflow of this repo comes with the same commit.
        and not line.strip().startswith("uses: ./.github/workflows/")
    ]

    assert lines
    assert [line for line in lines if not PINNED.fullmatch(line)] == []
