"""Encryption at rest and deletion (S6-M3-T8)."""

import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from clause_tracer.adapters.storage import (
    SqlCipherReviewStore,
    SqlCipherSecretStore,
    open_database,
    read_key_source,
)
from clause_tracer.adapters.storage.crypto import (
    associated_data,
    open_sealed,
    unwrap_review_key,
)
from clause_tracer.adapters.storage.migrations import MIGRATIONS
from clause_tracer.adapters.tests.at_rest_child import (
    CANARY,
    KEY_SOURCE,
    MASTER_KEY,
    NOW,
    fill_store,
)
from clause_tracer.core import PlaybookId, RawKind, ReviewId, StorageCorruptError
from clause_tracer.core.tests.shapes_for_tests import EchoInputs, make_review_row


def canary_forms(text: str) -> tuple[bytes, ...]:
    return (
        text.encode("utf-8"),
        text.encode("utf-16-le"),
        text.encode("utf-16-be"),
        text.casefold().encode("utf-8"),
    )


def files_holding(folder: Path, text: str) -> list[str]:
    forms = canary_forms(text)
    held: list[str] = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        lowered = data.lower()
        if any(form in data or form in lowered for form in forms):
            held.append(str(path.relative_to(folder)))
    return held


@pytest.fixture
def side_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    data = tmp_path / "data"
    temp = tmp_path / "temp"
    data.mkdir()
    temp.mkdir()
    for name in ("TMPDIR", "TEMP", "TMP", "SQLITE_TMPDIR"):
        monkeypatch.setenv(name, str(temp))
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    return data, temp


def test_scan_finds_every_form_in_plain_sqlite(tmp_path: Path) -> None:
    control = tmp_path / "control"
    control.mkdir()
    forms = canary_forms(CANARY)
    for index, form in enumerate(forms):
        connection = sqlite3.connect(control / f"control-{index}.db")
        try:
            connection.executescript(MIGRATIONS[0])
            connection.execute(
                "INSERT INTO playbooks (playbook_id, json) VALUES (?, ?)",
                ("pb-1", form),
            )
            connection.commit()
        finally:
            connection.close()
    assert files_holding(control, CANARY) == [f"control-{index}.db" for index in range(4)]


def test_no_canary_after_a_clean_close(side_folders: tuple[Path, Path]) -> None:
    data, temp = side_folders
    database = fill_store(data)
    database.close()
    assert read_key_source(data) == KEY_SOURCE
    assert files_holding(data, CANARY) == []
    assert files_holding(temp, CANARY) == []

    reopened = open_database(data, MASTER_KEY)
    try:
        store = SqlCipherReviewStore(reopened, input_classes={"echo": EchoInputs})
        row = store.load_review(ReviewId("review-1"))
        assert row is not None and row.name == CANARY
        raw = store.load_raw(ReviewId("review-1"), RawKind.SOURCE_FILE)
        assert raw[0].payload == CANARY.encode()
        derived = store.load_derived(ReviewId("review-1"), "key-1")
        assert derived is not None and derived.output == CANARY.encode()
        records = store.load_records(ReviewId("review-1"))
        assert records[0].request.messages[0].text == CANARY
        assert records[0].reply is not None
        assert records[0].reply.raw_body == CANARY.encode()
        assert records[0].reply.text == CANARY
        checks = store.load_position_checks(ReviewId("review-1"))
        assert checks[0].note is not None and checks[0].note.text == CANARY
        suggestions = store.load_suggestions(ReviewId("review-1"))
        assert suggestions[0].instruction is not None
        assert suggestions[0].instruction.text == CANARY
        assert suggestions[0].after.text == CANARY
        message = store.load_message_state(ReviewId("review-1"))
        assert message is not None
        assert message.text.text == CANARY
        assert message.to_name == CANARY
        playbook = store.load_playbook(PlaybookId("pb-1"))
        assert playbook is not None
        assert playbook.name == CANARY
        assert playbook.positions[0].topic == CANARY
        assert SqlCipherSecretStore(reopened).get_secret("openrouter") == CANARY
        customers = store.list_customers()
        assert len(customers) == 1
        assert customers[0].name == CANARY
    finally:
        reopened.close()


def test_no_canary_after_a_crash(side_folders: tuple[Path, Path]) -> None:
    data, temp = side_folders
    env = dict(os.environ)
    for name in ("TMPDIR", "TEMP", "TMP", "SQLITE_TMPDIR"):
        env[name] = str(temp)
    result = subprocess.run(
        [sys.executable, "-m", "clause_tracer.adapters.tests.at_rest_child", str(data)],
        env=env,
        check=False,
        capture_output=True,
    )
    assert result.returncode == 0
    assert files_holding(data, CANARY) == []
    assert files_holding(temp, CANARY) == []

    opened = open_database(data, MASTER_KEY)
    try:
        store = SqlCipherReviewStore(opened, input_classes={"echo": EchoInputs})
        assert store.load_review(ReviewId("review-1")) is not None
    finally:
        opened.close()


def test_deleted_review_cannot_be_read(side_folders: tuple[Path, Path]) -> None:
    data, _temp = side_folders
    database = fill_store(data)
    try:
        store = SqlCipherReviewStore(database, input_classes={"echo": EchoInputs})
        store.create_review(make_review_row("review-2", NOW))
        wrapped = database.execute(
            "SELECT wrapped_key FROM review_keys WHERE review_id = ?", ("review-1",)
        )[0][0]
        blob = database.execute("SELECT blob FROM records WHERE record_id = ?", ("raw-1",))[0][0]
        review_key = unwrap_review_key(database.wrap_key, bytes(wrapped))
        aad = associated_data("records", ReviewId("review-1"), "raw-1", 1)
        assert open_sealed(review_key, aad, bytes(blob))

        store.delete_review(ReviewId("review-1"))
        assert not database.execute("SELECT 1 FROM review_keys WHERE review_id = ?", ("review-1",))
        remaining = database.execute("SELECT wrapped_key FROM review_keys")
        assert len(remaining) == 1
        other_key = unwrap_review_key(database.wrap_key, bytes(remaining[0][0]))
        with pytest.raises(StorageCorruptError):
            open_sealed(other_key, aad, bytes(blob))
    finally:
        database.close()
