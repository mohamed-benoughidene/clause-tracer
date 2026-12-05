"""The `review` command (S6-M5-T8)."""

import dataclasses
import io
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.storage import SqlCipherReviewStore
from clause_tracer.cli.__main__ import main
from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.commands import review, screen_text
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.playbook_file import MAX_PLAYBOOK_BYTES, read_playbook_file
from clause_tracer.cli.starter import STARTER_ID
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import (
    Document,
    InputTooLargeError,
    InputWarning,
    Playbook,
    PlaybookFormatError,
    PlaybookId,
    PrivacyMode,
    RawKind,
    ReviewCancelled,
    ReviewStatus,
    ScannedPdfError,
    UnreadableFileError,
)
from clause_tracer.ingest import read_file
from clause_tracer.ingest.limits import MAX_FILE_BYTES

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
SAMPLE_PLAYBOOK = Path(__file__).parents[1] / "samples" / "one-position.ctplaybook"


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _stderr(env: CliEnv) -> str:
    return cast(io.StringIO, env.stderr).getvalue()


def _reader_with(document: Document) -> Callable[..., Document]:
    def reader(data: bytes, *, name: str) -> Document:
        return document

    return reader


def test_review_saves_a_draft(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    code = review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    assert code is ExitCode.OK
    with open_engine(env) as engine:
        ids = engine.store.list_reviews()
        assert len(ids) == 1
        row = engine.store.load_review(ids[0])
        assert row is not None
        assert row.name == "developer-agreement.txt"
        assert row.status is ReviewStatus.DRAFT
        assert row.playbook_id == STARTER_ID
        assert row.privacy_mode is PrivacyMode.ON
        raw = engine.store.load_raw(ids[0], RawKind.SOURCE_FILE)
        assert len(raw) == 1
        assert raw[0].payload == SAMPLE_CONTRACT.read_bytes()
    text = _stdout(env)
    assert "Clauses: " in text
    assert "Next, check the personal details: run clause-tracer privacy --review" in text
    assert "Karim Benali" not in text


def test_unreadable_file_leaves_no_review(tmp_path: Path) -> None:
    def reader(data: bytes, *, name: str) -> Document:
        raise ScannedPdfError()

    env = make_env(tmp_path, reader=reader)
    with pytest.raises(ScannedPdfError):
        review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    assert not (tmp_path / "data").exists()


def test_missing_file(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with pytest.raises(UnreadableFileError) as raised:
        review(env, input_path=tmp_path / "missing.txt", playbook_path=None)
    assert raised.value.context == {"reason": "cannot_open"}
    assert not (tmp_path / "data").exists()


def test_imported_playbook_is_used(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    code = review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    assert code is ExitCode.OK
    assert "Playbook “Sample”" in _stdout(env)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.playbook_id != STARTER_ID


def test_same_import_twice_is_saved_once(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    with open_engine(env) as engine:
        imported = [playbook for playbook in engine.store.list_playbooks() if not playbook.starter]
        assert len(imported) == 1


def test_bad_playbook_stops_before_the_store(tmp_path: Path) -> None:
    bad = tmp_path / "bad.ctplaybook"
    bad.write_text("not a playbook", encoding="utf-8")
    env = make_env(tmp_path)
    with pytest.raises(PlaybookFormatError):
        review(env, input_path=SAMPLE_CONTRACT, playbook_path=bad)
    assert not (tmp_path / "data").exists()


def test_playbook_line_comes_before_the_contract_is_read(tmp_path: Path) -> None:
    seen: list[str] = []

    def reader(data: bytes, *, name: str) -> Document:
        seen.append(_stdout(env))
        return read_file(data, name=name)

    env = make_env(tmp_path, reader=reader)
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=SAMPLE_PLAYBOOK)
    assert "Playbook “Sample”" in seen[0]


def test_bad_playbook_stops_before_the_contract_is_read(tmp_path: Path) -> None:
    bad = tmp_path / "bad.ctplaybook"
    bad.write_text("not a playbook", encoding="utf-8")
    names: list[str] = []

    def reader(data: bytes, *, name: str) -> Document:
        names.append(name)
        return read_file(data, name=name)

    env = make_env(tmp_path, reader=reader)
    with pytest.raises(PlaybookFormatError):
        review(env, input_path=SAMPLE_CONTRACT, playbook_path=bad)
    assert names == []


def test_large_contract_is_read_only_to_the_limit(tmp_path: Path) -> None:
    big = tmp_path / "big.txt"
    with big.open("wb") as handle:
        handle.truncate(MAX_FILE_BYTES + 10)
    names: list[str] = []

    def reader(data: bytes, *, name: str) -> Document:
        names.append(name)
        return read_file(data, name=name)

    env = make_env(tmp_path, reader=reader)
    with pytest.raises(InputTooLargeError) as raised:
        review(env, input_path=big, playbook_path=None)
    assert raised.value.context["size_bytes"] == MAX_FILE_BYTES + 1
    assert names == []
    assert not (tmp_path / "data").exists()


def test_large_playbook_is_read_only_to_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    big = tmp_path / "big.ctplaybook"
    with big.open("wb") as handle:
        handle.truncate(MAX_PLAYBOOK_BYTES + 10)
    sizes: list[int] = []

    def recording(data: bytes, *, playbook_id: PlaybookId) -> Playbook:
        sizes.append(len(data))
        return read_playbook_file(data, playbook_id=playbook_id)

    monkeypatch.setattr("clause_tracer.cli.commands.read_playbook_file", recording)
    env = make_env(tmp_path)
    with pytest.raises(PlaybookFormatError) as raised:
        review(env, input_path=SAMPLE_CONTRACT, playbook_path=big)
    assert raised.value.context["reason"] == "too_large"
    assert sizes == [MAX_PLAYBOOK_BYTES + 1]


def test_ctrl_c_while_saving_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_env(tmp_path)

    def stop(self: object, record: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(SqlCipherReviewStore, "save_raw", stop)
    assert main(["review", "--input", str(SAMPLE_CONTRACT)], env=env) == 6
    monkeypatch.undo()
    with open_engine(env) as engine:
        assert not engine.store.list_reviews()
    for path in (tmp_path / "data" / "logs").iterdir():
        assert "error code=" not in path.read_text(encoding="utf-8", errors="replace")


def test_failed_save_leaves_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = make_env(tmp_path)

    def stop(self: object, record: object) -> None:
        raise OSError("no space")

    monkeypatch.setattr(SqlCipherReviewStore, "save_raw", stop)
    with pytest.raises(OSError):
        review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    monkeypatch.undo()
    with open_engine(env) as engine:
        assert not engine.store.list_reviews()


def test_private_mode_follows_the_setting(tmp_path: Path) -> None:
    env = make_env(tmp_path, settings={"private_mode_default": False})
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    with open_engine(env) as engine:
        row = engine.store.load_review(engine.store.list_reviews()[0])
        assert row is not None
        assert row.privacy_mode is PrivacyMode.OFF


def test_warnings_are_printed(tmp_path: Path) -> None:
    document = dataclasses.replace(
        read_file(SAMPLE_CONTRACT.read_bytes(), name="developer-agreement.txt"),
        warnings=(InputWarning(code="not_english", page=None),),
    )
    env = make_env(tmp_path, reader=_reader_with(document))
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    assert "Code: not_english" in _stderr(env)


def test_warnings_survive_a_stop(tmp_path: Path) -> None:
    flag = CancelFlag()
    read = read_file(SAMPLE_CONTRACT.read_bytes(), name="developer-agreement.txt")
    document = dataclasses.replace(read, warnings=(InputWarning(code="not_english", page=None),))

    def reader(data: bytes, *, name: str) -> Document:
        flag.set()
        return document

    env = make_env(tmp_path, reader=reader, cancel_flag=flag)
    with pytest.raises(ReviewCancelled):
        review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    assert "Code: not_english" in _stderr(env)


def test_screen_text() -> None:
    assert screen_text("a\x1b\n\u202e\u200bb\udcff") == "a    b "
    assert screen_text("Zoë Ltd") == "Zoë Ltd"


@pytest.mark.skipif(
    sys.platform == "win32", reason="a file name that is not valid text is a Unix case"
)
def test_odd_file_name_is_saved(tmp_path: Path) -> None:
    odd = tmp_path / os.fsdecode(b"a\xff.txt")
    odd.write_bytes(SAMPLE_CONTRACT.read_bytes())
    env = make_env(tmp_path)
    code = review(env, input_path=odd, playbook_path=None)
    assert code is ExitCode.OK
    with open_engine(env) as engine:
        row = engine.store.load_review(engine.store.list_reviews()[0])
        assert row is not None
        assert row.name == "a?.txt"
