"""The `privacy` command (S6-M5-T9)."""

import io
from pathlib import Path
from typing import cast

import pytest

import clause_tracer.ingest
from clause_tracer.adapters.keyring import InMemoryPasswordBackend, PasswordBackend
from clause_tracer.adapters.storage.codec import encode
from clause_tracer.cli._wiring import CancelFlag
from clause_tracer.cli.commands import privacy, privacy_items, review
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.pipeline import Reader, draft_steps
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.steps_for_tests import NOW, never_cancelled
from clause_tracer.core import (
    Document,
    PlaceholderEntity,
    RawKind,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
)
from clause_tracer.ingest import read_file

SAMPLE_CONTRACT = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
SPAN_TEXTS = (
    "Brightline Studio Ltd",
    "09876543",
    "14 Harbour Street, Leeds LS1 4AB",
    "Karim Benali",
    "27 Rue Didouche Mourad, Algiers 16000, Algeria",
    "accounts@brightline.example",
    "Ms Jones",
    "Sarah Jones",
)


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _stderr(env: CliEnv) -> str:
    return cast(io.StringIO, env.stderr).getvalue()


def _reviewed(
    tmp_path: Path,
    *,
    stdout_is_terminal: bool = True,
    reader: Reader | None = None,
    cancel_flag: CancelFlag | None = None,
    backend: PasswordBackend | None = None,
) -> tuple[CliEnv, ReviewId]:
    env = make_env(
        tmp_path,
        stdout_is_terminal=stdout_is_terminal,
        reader=reader,
        cancel_flag=cancel_flag,
        backend=backend,
    )
    review(env, input_path=SAMPLE_CONTRACT, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
    return env, review_id


def _outputs(env: CliEnv, review_id: ReviewId) -> dict[str, object]:
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        return dict(
            run_steps(
                review_id,
                draft_steps(
                    source_name=row.name,
                    reader=env.reader,
                    detector=env.detector,
                ),
                engine.deps,
                never_cancelled,
            )
        )


def test_list_on_a_terminal_shows_names(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    assert privacy(env, review_id=review_id, confirm=False) is ExitCode.OK
    lines = [line for line in _stdout(env).splitlines() if line.startswith("Item ")]
    assert len(lines) == 7
    assert "Item 4: Person 1, shown as Karim Benali, in 2 places" in lines


def test_list_off_a_terminal_hides_names(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, stdout_is_terminal=False)
    assert privacy(env, review_id=review_id, confirm=False) is ExitCode.OK
    text = _stdout(env)
    for span in SPAN_TEXTS:
        assert span not in text
    assert "Item 4: Person 1, in 2 places" in text
    assert "Real names are shown only on the screen, so this list shows placeholders only." in text


def test_names_never_reach_stderr_or_the_log(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=False)
    assert "Karim Benali" not in _stderr(env)
    for path in (tmp_path / "data" / "logs").iterdir():
        assert "Karim Benali" not in path.read_text(encoding="utf-8", errors="replace")


def test_confirm_without_party_details_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=True)
    assert raised.value.key == "need_party"
    with open_engine(env) as engine:
        assert not engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)


def test_the_list_asks_for_party_details_before_confirm(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    assert privacy(env, review_id=review_id, confirm=False) is ExitCode.OK
    text = _stdout(env)
    assert "Next, type the party details" in text
    assert "--confirm." not in text


def test_confirm_saves_the_list_once(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    expected = encode(_outputs(env, review_id)["group"])
    with open_engine(env) as engine:
        saved = engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)
        assert len(saved) == 1
        assert saved[0].payload == expected
        row = engine.store.load_review(review_id)
        assert row is not None
        assert row.last_change == NOW
    assert "The privacy check of review" in _stdout(env)


def test_privacy_finishes_a_stopped_draft(tmp_path: Path) -> None:
    backend = InMemoryPasswordBackend()
    flag = CancelFlag()
    document = read_file(SAMPLE_CONTRACT.read_bytes(), name="developer-agreement.txt")
    calls: list[str] = []

    def reader(data: bytes, *, name: str) -> Document:
        calls.append(name)
        flag.set()
        return document

    first = make_env(tmp_path, reader=reader, cancel_flag=flag, backend=backend)
    from clause_tracer.core import ReviewCancelled

    with pytest.raises(ReviewCancelled):
        review(first, input_path=SAMPLE_CONTRACT, playbook_path=None)
    with open_engine(first) as engine:
        review_id = engine.store.list_reviews()[0]
        assert engine.store.load_raw(review_id, RawKind.SOURCE_FILE)

    second = make_env(tmp_path, reader=reader, backend=backend)
    assert privacy(second, review_id=review_id, confirm=False) is ExitCode.OK
    assert calls == ["developer-agreement.txt", "developer-agreement.txt"]
    lines = [line for line in _stdout(second).splitlines() if line.startswith("Item ")]
    assert len(lines) == 7


def test_privacy_of_a_sent_review_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    with open_engine(env) as engine:
        engine.store.set_status(review_id, ReviewStatus.RUNNING, NOW)
        engine.store.set_status(review_id, ReviewStatus.READY_TO_CHECK, NOW)
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False)
    assert raised.value.key == "not_a_draft"
    assert raised.value.values["status"] == "Ready to check"


def test_unknown_review(tmp_path: Path) -> None:
    env, _ = _reviewed(tmp_path)
    with pytest.raises(ReviewNotFoundError):
        privacy(env, review_id=ReviewId("nope"), confirm=False)


def test_doubt_slot_is_empty(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    outputs = _outputs(env, review_id)
    document = cast(Document, outputs["read"])
    entities = cast(tuple[PlaceholderEntity, ...], outputs["group"])
    items = privacy_items(document, entities)
    assert len(items) == 7
    assert all(item.doubt is None for item in items)


def test_empty_list_shows_the_caution_and_the_next_step(tmp_path: Path) -> None:
    source = tmp_path / "plain.txt"
    source.write_text("Payment is due in 30 days.\n", encoding="utf-8")
    env = make_env(tmp_path, stdout_is_terminal=False)
    review(env, input_path=source, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
    type_one_party(env, review_id)
    privacy(env, review_id=review_id, confirm=False)
    text = _stdout(env)
    assert "Items: 0" in text
    assert "No personal details were found" in text
    assert "The check can miss things." in text
    assert "--confirm." in text
    assert "Real names are shown only on the screen" not in text


def test_control_characters_never_reach_the_screen(tmp_path: Path) -> None:
    source = tmp_path / "contract.txt"
    source.write_text(
        "This agreement is for 14 Harbour\x1bStreet, Leeds LS1 4AB.\n", encoding="utf-8"
    )
    env = make_env(tmp_path)
    review(env, input_path=source, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
    privacy(env, review_id=review_id, confirm=False)
    text = _stdout(env)
    assert "\x1b" not in text
    assert "14 Harbour Street, Leeds LS1 4AB" in text
