"""The stage 8 reply bodies and the replay recorder (S8-M7-T6)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BODIES = ROOT / "tests" / "fixtures" / "stage8" / "bodies"
REPLAY = ROOT / "tests" / "fixtures" / "stage8" / "replay.json"

_spec = importlib.util.spec_from_file_location(
    "record_stage8_fixtures", ROOT / "scripts" / "record_stage8_fixtures.py"
)
assert _spec is not None and _spec.loader is not None
recorder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(recorder)

# The names of the Spec 14.5 sample file, which never belong in a body: the
# sent text holds placeholders instead, so a reply quotes a placeholder.
_REAL_NAMES = (
    "Brightline",
    "Karim",
    "Benali",
    "Sarah Jones",
    "Leeds",
    "Algiers",
    "Harbour Street",
    "Didouche",
    "accounts@brightline",
)


def test_every_body_is_used_by_the_recorder(tmp_path: Path) -> None:
    used = recorder.record(BODIES, tmp_path / "replay.json")
    assert used == frozenset(path.stem for path in BODIES.glob("*.json"))


def test_replay_json_is_what_the_recorder_writes(tmp_path: Path) -> None:
    written = tmp_path / "replay.json"
    recorder.record(BODIES, written)
    assert written.read_bytes() == REPLAY.read_bytes()


def test_no_body_holds_a_real_name() -> None:
    for path in sorted(BODIES.glob("*.json")):
        text = path.read_text(encoding="utf-8").casefold()
        for name in _REAL_NAMES:
            assert name.casefold() not in text, f"{path.name} holds {name}"
