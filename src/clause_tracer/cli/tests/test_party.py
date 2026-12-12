"""The party details of the privacy check (S9-M1-T6)."""

import io
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from clause_tracer.adapters.keyring import PasswordBackend
from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.commands import privacy, review
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.steps_for_tests import NOW
from clause_tracer.core import (
    Document,
    PiiDetector,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    RawKind,
    ReviewId,
    ReviewStatus,
)
from clause_tracer.privacy import anonymise

CONTRACT_TEXT = """Quillfeather contract.

Zebulon Quillfeather signs for Quillfeather Widgets Sarl.
Zebulon Quillfeather lives at Marigold Works, Brindlewick.
Quillfeather Widgets Sarl pays Zebulon Quillfeather.
"""
NAME = "Zebulon Quillfeather"
ADDRESS = "Marigold Works, Brindlewick"
COMPANY = "Quillfeather Widgets Sarl"


class CountingDetector:
    """A detector that finds nothing and counts its calls."""

    def __init__(self) -> None:
        self.calls = 0

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        self.calls += 1
        return ()


def _lines(*lines: str) -> Callable[[str], str | None]:
    queue = iter(lines)
    return lambda prompt: next(queue, None)


def _reviewed(
    tmp_path: Path,
    *,
    lines: tuple[str, ...] = (),
    detector: PiiDetector | None = None,
    stdout_is_terminal: bool = True,
    backend: PasswordBackend | None = None,
) -> tuple[CliEnv, ReviewId]:
    source = tmp_path / "contract.txt"
    source.write_text(CONTRACT_TEXT, encoding="utf-8")
    env = make_env(
        tmp_path,
        read_line=_lines(*lines),
        detector=detector,
        stdout_is_terminal=stdout_is_terminal,
        backend=backend,
    )
    review(env, input_path=source, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
    return env, review_id


def _placeholder_text(
    env: CliEnv, review_id: ReviewId
) -> tuple[str, tuple[PlaceholderEntity, ...]]:
    with open_engine(env) as engine:
        read_record = engine.store.load_latest_derived(review_id, "read")
        group_record = engine.store.load_latest_derived(review_id, "group")
        assert read_record is not None
        assert group_record is not None
        document = decode(read_record.output, Document, part="derived")
        entities = decode(group_record.output, tuple[PlaceholderEntity, ...], part="derived")
    return anonymise(document, entities).text, entities


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _stderr(env: CliEnv) -> str:
    return cast(io.StringIO, env.stderr).getvalue()


def test_every_copy_of_a_typed_name_and_address_is_replaced(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, lines=(NAME, ADDRESS, ""))
    privacy(env, review_id=review_id, confirm=False, party=True)
    text, _ = _placeholder_text(env, review_id)
    assert NAME not in text
    assert ADDRESS not in text
    assert "Party details saved." in _stdout(env)


def test_a_company_name_gets_a_company_placeholder(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, lines=(COMPANY, "", ""))
    privacy(env, review_id=review_id, confirm=False, party=True)
    text, entities = _placeholder_text(env, review_id)
    assert COMPANY not in text
    assert any(entity.kind is PlaceholderKind.COMPANY for entity in entities)
    assert "Company 1" in text


def test_an_empty_first_name_saves_nothing(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, lines=("",))
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, party=True)
    assert raised.value.key == "party_needs_name"
    assert set(raised.value.values) == {"id"}
    with open_engine(env) as engine:
        assert not engine.store.load_raw(review_id, RawKind.PARTY_DETAILS)


def test_the_same_details_twice_save_one_record(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, lines=(NAME, ADDRESS, ""))
    privacy(env, review_id=review_id, confirm=False, party=True)
    second = make_env(
        tmp_path,
        read_line=_lines(NAME, ADDRESS, ""),
        backend=env.password_backend,
    )
    privacy(second, review_id=review_id, confirm=False, party=True)
    with open_engine(env) as engine:
        assert len(engine.store.load_raw(review_id, RawKind.PARTY_DETAILS)) == 1


def test_the_detector_runs_once_across_two_lists(tmp_path: Path) -> None:
    detector = CountingDetector()
    env, review_id = _reviewed(tmp_path, detector=detector)
    privacy(env, review_id=review_id, confirm=False)
    privacy(env, review_id=review_id, confirm=False)
    assert detector.calls == 1


def test_no_typed_name_or_address_reaches_the_log_or_a_refusal(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path, lines=(NAME, ADDRESS, ""))
    privacy(env, review_id=review_id, confirm=False, party=True)
    assert NAME not in _stderr(env)
    assert ADDRESS not in _stderr(env)
    for path in (tmp_path / "data" / "logs").iterdir():
        text = path.read_text(encoding="utf-8", errors="replace")
        assert NAME not in text
        assert ADDRESS not in text
    empty_dir = tmp_path / "second"
    empty_dir.mkdir()
    empty, empty_id = _reviewed(empty_dir, lines=("",), backend=env.password_backend)
    with pytest.raises(CommandRefused) as raised:
        privacy(empty, review_id=empty_id, confirm=False, party=True)
    assert NAME not in repr(raised.value.values)
    assert ADDRESS not in repr(raised.value.values)


def test_party_on_a_sent_review_is_refused(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    with open_engine(env) as engine:
        engine.store.set_status(review_id, ReviewStatus.RUNNING, NOW)
        engine.store.set_status(review_id, ReviewStatus.READY_TO_CHECK, NOW)
    with pytest.raises(CommandRefused) as raised:
        privacy(env, review_id=review_id, confirm=False, party=True)
    assert raised.value.key == "not_a_draft"
