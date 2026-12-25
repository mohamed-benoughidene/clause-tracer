"""The saved replies of the packaged-app tests fit the real detector (S12C-M1-T2)."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
PACKAGED = ROOT / "tests" / "fixtures" / "packaged"
STAGE8_BODIES = ROOT / "tests" / "fixtures" / "stage8" / "bodies"


def _recorder(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    path = SCRIPTS / "record_packaged_replies.py"
    spec = importlib.util.spec_from_file_location("record_packaged_replies", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def test_only_two_replies_differ_and_only_in_the_placeholder() -> None:
    names = sorted(path.name for path in (PACKAGED / "bodies").glob("*.json"))

    assert names == ["extract__7a__1.json", "extract__9__1.json"]
    for name in names:
        packaged = (PACKAGED / "bodies" / name).read_text(encoding="utf-8")
        assert packaged.count("⟦Company 1⟧") == 1
        original = (STAGE8_BODIES / name).read_text(encoding="utf-8")
        assert packaged.replace("⟦Company 1⟧", "Agreement") == original


@pytest.mark.real_model
def test_the_committed_file_is_what_the_recorder_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "replay.json"

    _recorder(monkeypatch).record_packaged(output)

    committed = json.loads((PACKAGED / "replay.json").read_text(encoding="utf-8"))
    assert json.loads(output.read_text(encoding="utf-8")) == committed
