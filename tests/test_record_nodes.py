"""The options of conftest.py: --record-ran and --record-collected (the test-parts check),
and --reason-at-once."""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SAMPLE = "tests/test_hypothesis_profile.py"


def _run_pytest(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )


def _ids(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def test_both_records_hold_the_same_ids(tmp_path: Path) -> None:
    collected = tmp_path / "collected.txt"
    ran = tmp_path / "ran.txt"
    done = _run_pytest(
        ["-q", SAMPLE, "--record-collected", str(collected), "--record-ran", str(ran)]
    )
    assert done.returncode == 0, done.stdout + done.stderr
    collected_ids = _ids(collected)
    assert collected_ids
    assert all(test_id.startswith(f"{SAMPLE}::") for test_id in collected_ids)
    assert sorted(_ids(ran)) == sorted(collected_ids)


def test_no_option_writes_no_record(tmp_path: Path) -> None:
    done = _run_pytest(["-q", SAMPLE])
    assert done.returncode == 0, done.stdout + done.stderr
    assert list(tmp_path.iterdir()) == []


def test_skipped_tests_ran_and_deselected_tests_did_not(tmp_path: Path) -> None:
    # The sample file sits outside the repo, so the repo's conftest is loaded as a plugin.
    sample = tmp_path / "test_sample_nodes.py"
    sample.write_text(
        "import pytest\n"
        "\n"
        "def test_passes() -> None:\n"
        "    assert True\n"
        "\n"
        "@pytest.mark.skip(reason='kept for the record')\n"
        "def test_skipped() -> None:\n"
        "    assert True\n"
        "\n"
        "def test_deselected() -> None:\n"
        "    assert True\n",
        encoding="utf-8",
    )
    collected = tmp_path / "collected.txt"
    ran = tmp_path / "ran.txt"
    done = _run_pytest(
        [
            "-q",
            "-p",
            "conftest",
            str(sample),
            "-k",
            "not deselected",
            "--record-collected",
            str(collected),
            "--record-ran",
            str(ran),
        ]
    )
    assert done.returncode == 0, done.stdout + done.stderr
    names = [test_id.split("::")[-1] for test_id in _ids(collected)]
    assert names == ["test_passes", "test_skipped"]
    assert sorted(_ids(ran)) == sorted(_ids(collected))


def test_the_reason_of_a_failure_comes_before_the_next_test(tmp_path: Path) -> None:
    """A cancelled job never gets to its summary, so the log must hold the reason before that."""
    sample = tmp_path / "test_sample_reason.py"
    sample.write_text(
        "def test_fails() -> None:\n"
        "    print('said by the test')\n"
        "    assert 'left' == 'right'\n"
        "\n"
        "def test_after() -> None:\n"
        "    assert True\n",
        encoding="utf-8",
    )
    done = _run_pytest(["-vv", "-p", "conftest", "--reason-at-once", str(sample)])
    assert done.returncode == 1, done.stdout + done.stderr
    before = done.stdout[: done.stdout.index("test_after PASSED")]
    assert "test_fails failed (call)" in before
    assert "assert 'left' == 'right'" in before
    assert "said by the test" in before
