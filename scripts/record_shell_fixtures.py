"""Record the review data that the shell page tests use (S12B-M3-T1).

Input:   an optional output folder (the fixtures folder by default).
Output: six JSON files, with sorted keys, two-space indent and a final newline.
Effects: runs the saved-replies engine in a temporary folder and writes the files.

The fixtures are owner-readable data. Regenerate them only with this command
(Constitution T11); do not edit them by hand.
"""

import json
import re
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "shell"))

from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT  # noqa: E402
from clause_tracer_shell.client import EngineClient  # noqa: E402
from clause_tracer_shell.tests.real_engine import real_engine_command  # noqa: E402

FIXTURES = REPO_ROOT / "shell" / "page_tests" / "fixtures"
REVIEW_ID = "00000000000000000000000000000001"
PARTIES = [{"name": "Zebulon Quillfeather", "address": None, "yours": True}]
JOURNEY_SECONDS = 120.0
_HEX32 = re.compile(r"[0-9a-f]{32}")


def _wait_for_ready(client: EngineClient) -> None:
    after = 0
    deadline = time.monotonic() + JOURNEY_SECONDS
    while True:
        events, after = client.events_after(after, 60)
        if any(event.get("event") == "review_ready" for event in events):
            return
        if time.monotonic() >= deadline:
            raise TimeoutError("no review_ready event")


def _run_the_review(folder: Path) -> dict[str, object]:
    command, env = real_engine_command(folder)
    client = EngineClient(command, env)
    client.start("t")
    try:
        contract = folder / "contract.txt"
        contract.write_bytes(SAMPLE_CONTRACT.read_bytes())
        client.call("create_draft", {"review_id": REVIEW_ID, "path": str(contract)})
        client.call(
            "update_draft",
            {"review_id": REVIEW_ID, "parties": PARTIES, "confirm": True},
        )
        files: dict[str, object] = {
            "get_review_draft.json": client.call("get_review", {"review_id": REVIEW_ID})
        }
        client.call("start_review", {"review_id": REVIEW_ID})
        _wait_for_ready(client)
        ready = client.call("get_review", {"review_id": REVIEW_ID})
        files["get_review_ready.json"] = ready
        review = ready["review"]
        assert isinstance(review, dict)
        snapshot = review["playbook_snapshot"]
        assert isinstance(snapshot, dict)
        positions = snapshot["positions"]
        assert isinstance(positions, list)
        for entry in positions:
            assert isinstance(entry, dict)
            client.call(
                "set_label",
                {
                    "review_id": REVIEW_ID,
                    "position_id": entry["id"],
                    "decision": "looks_right",
                },
            )
        client.call("mark_read", {"review_id": REVIEW_ID, "read": True})
        files["get_review_done.json"] = client.call("get_review", {"review_id": REVIEW_ID})
        files["list_reviews.json"] = client.call("list_reviews", {})
        files["list_playbooks.json"] = client.call("list_playbooks", {})
        files["get_settings.json"] = client.call("get_settings", {})
        return files
    finally:
        client.close()


def _as_text(value: object, folder: Path) -> str:
    text = json.dumps(value, indent=2, sort_keys=True)
    # JSON escapes the backslashes of a Windows path, so look for the escaped form.
    text = text.replace(json.dumps(str(folder / "data"))[1:-1], "DATA")
    text = text.replace(json.dumps(str(folder))[1:-1], "TMP")
    text = _HEX32.sub(lambda one: one.group(0) if one.group(0) == REVIEW_ID else "RECORD", text)
    return text + "\n"


def record(output: Path) -> None:
    """Run the review once and write the six fixtures under `output`."""
    with tempfile.TemporaryDirectory() as raw:
        folder = Path(raw)
        files = _run_the_review(folder)
        output.mkdir(parents=True, exist_ok=True)
        for name, value in files.items():
            (output / name).write_bytes(_as_text(value, folder).encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    record(Path(args[0]) if args else FIXTURES)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
