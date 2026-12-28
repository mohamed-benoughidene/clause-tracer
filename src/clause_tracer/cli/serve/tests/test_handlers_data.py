"""Tests for the data handlers (S12A-M5-T1)."""

import dataclasses
import io
import shutil
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime
from pathlib import Path

import pytest

from clause_tracer.cli.engine import AutoDeleted, Engine, open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.logs import LOG_DIR_NAME, LOG_FILE_NAME
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ReviewRunning
from clause_tracer.cli.serve.handlers_data import delete_all, delete_review
from clause_tracer.cli.serve.handlers_draft import create_draft
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT, run_sample
from clause_tracer.cli.tests.steps_for_tests import NOW
from clause_tracer.core import PlaybookFormatError, PlaybookId, ReviewId, ReviewStatus


@contextmanager
def _context_of(
    env: CliEnv, out: io.BytesIO, *, auto_delete_seconds: float = 3600
) -> Iterator[Context]:
    with open_engine(env) as engine:
        channel = Channel(out)
        session = Session(
            env=env, channel=channel, methods={}, auto_delete_seconds=auto_delete_seconds
        )
        session.engine = engine
        yield Context(engine=engine, env=env, channel=channel, session=session)


@contextmanager
def _context(tmp_path: Path) -> Iterator[Context]:
    with _context_of(make_env(tmp_path), io.BytesIO()) as context:
        yield context


def _file(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    shutil.copyfile(SAMPLE_CONTRACT, path)
    return path


def _draft(context: Context, tmp_path: Path) -> ReviewId:
    review_id = uuid.uuid4().hex
    create_draft(context, {"review_id": review_id, "path": str(_file(tmp_path))})
    return ReviewId(review_id)


def _wait_for_the_run(session: Session) -> None:
    for _ in range(2000):
        if session.run_thread is None:
            return
        time.sleep(0.005)
    raise AssertionError("the run did not finish")


def _waiting_work(stop: threading.Event) -> Callable[[Engine, Callable[[], bool]], ReviewStatus]:
    """A run that ends when its cancel flag is set, or when the test opens `stop`."""

    def work(engine: Engine, flag: Callable[[], bool]) -> ReviewStatus:
        while not flag() and not stop.is_set():
            time.sleep(0.005)
        return ReviewStatus.INTERRUPTED

    return work


def test_delete_review_removes_it(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        assert delete_review(context, {"review_id": review_id}) == {"deleted": 1}
        assert context.engine.store.load_review(review_id) is None


def test_delete_review_twice_succeeds(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        assert delete_review(context, {"review_id": review_id}) == {"deleted": 1}
        assert delete_review(context, {"review_id": review_id}) == {"deleted": 0}


def test_delete_review_of_the_running_review_stops_it_first(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        context.session.start_run(review_id, _waiting_work(threading.Event()))
        assert delete_review(context, {"review_id": review_id}) == {"deleted": 1}
        _wait_for_the_run(context.session)
        assert context.engine.store.load_review(review_id) is None


def test_delete_review_of_another_review_leaves_the_run_alone(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        running_id = _draft(context, tmp_path)
        other_id = _draft(context, tmp_path)
        stop = threading.Event()
        context.session.start_run(running_id, _waiting_work(stop))
        assert delete_review(context, {"review_id": other_id}) == {"deleted": 1}
        assert context.session.run_thread is not None
        assert context.session.run_thread.is_alive()
        stop.set()
        _wait_for_the_run(context.session)


def test_delete_all_removes_every_review_and_keeps_playbooks_and_customers(
    tmp_path: Path,
) -> None:
    from clause_tracer.core.tests.shapes_for_tests import make_customer

    with _context(tmp_path) as context:
        _draft(context, tmp_path)
        _draft(context, tmp_path)
        context.engine.store.save_customer(make_customer("c1"))
        playbooks_before = context.engine.store.list_playbooks()
        assert delete_all(context, {}) == {"deleted": 2}
        assert context.engine.store.list_reviews() == ()
        assert context.engine.store.list_playbooks() == playbooks_before
        assert len(context.engine.store.list_customers()) == 1


def test_delete_all_removes_the_log_files_and_the_engine_still_logs_after(
    tmp_path: Path,
) -> None:
    with _context(tmp_path) as context:
        _draft(context, tmp_path)
        delete_all(context, {})
        log_dir = context.engine.data_dir / LOG_DIR_NAME
        assert list(log_dir.iterdir()) == []
        logger = context.engine.logger
        logger.info("still logging")
        for handler in logger.handlers:
            handler.flush()
        log_file = log_dir / LOG_FILE_NAME
        assert "still logging" in log_file.read_text(encoding="utf-8")


def test_delete_all_with_a_run_that_does_not_stop_is_review_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from clause_tracer.cli.serve import handlers_data

    monkeypatch.setattr(handlers_data, "RUN_JOIN_SECONDS", 0.05)
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        release = threading.Event()

        def work(engine: Engine, flag: Callable[[], bool]) -> ReviewStatus:
            release.wait(10)
            return ReviewStatus.INTERRUPTED

        context.session.start_run(review_id, work)
        with pytest.raises(ReviewRunning):
            delete_all(context, {})
        release.set()
        _wait_for_the_run(context.session)
        assert context.engine.store.load_review(review_id) is not None


def test_delete_all_counts(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        for _ in range(3):
            _draft(context, tmp_path)
        assert delete_all(context, {}) == {"deleted": 3}
        assert delete_all(context, {}) == {"deleted": 0}


# Milestone 5, task 2: playbooks.


def _starter_file_text() -> str:
    from clause_tracer.cli.playbook_file import playbook_file_bytes
    from clause_tracer.cli.starter import load_starter

    return playbook_file_bytes(load_starter()).decode("utf-8")


def _save(context: Context, playbook_id: str, text: str) -> dict[str, object]:
    from clause_tracer.cli.serve.handlers_data import save_playbook

    return dict(save_playbook(context, {"playbook_id": playbook_id, "file": text}))


def test_list_playbooks_has_the_starter(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import list_playbooks
    from clause_tracer.cli.starter import STARTER_ID

    with _context(tmp_path) as context:
        entries = list_playbooks(context, {})["playbooks"]
        assert isinstance(entries, list)
        starter = [entry for entry in entries if entry["id"] == str(STARTER_ID)]
        assert len(starter) == 1
        assert starter[0]["starter"] is True
        assert starter[0]["positions"] > 0


def test_save_then_get_round_trips(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import get_playbook

    with _context(tmp_path) as context:
        text = _starter_file_text()
        _save(context, "pb-1", text)
        assert get_playbook(context, {"playbook_id": "pb-1"}) == {"file": text}


def _with_note(text: str) -> str:
    return text.replace(
        '"missing_level"', '"why_note": "Rent is due monthly.",\n      "missing_level"', 1
    )


def test_a_why_note_is_saved_and_never_exported(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import (
        check_playbook,
        export_playbook,
        get_playbook,
        import_playbook,
    )

    out = tmp_path / "exported.ctplaybook"
    with _context(tmp_path) as context:
        text = _with_note(_starter_file_text())
        assert check_playbook(context, {"file": text}) == {"problems": []}
        _save(context, "pb-1", text)
        shown = str(get_playbook(context, {"playbook_id": "pb-1"})["file"])
        export_playbook(context, {"playbook_id": "pb-1", "path": str(out)})
        summary = import_playbook(context, {"path": str(out)})

    assert "Rent is due monthly." in shown
    assert b"why_note" not in out.read_bytes()
    assert summary["id"] == "pb-1"


def test_an_import_with_a_why_note_is_refused(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import import_playbook

    path = tmp_path / "noted.ctplaybook"
    path.write_text(_with_note(_starter_file_text()), encoding="utf-8")
    with _context(tmp_path) as context, pytest.raises(PlaybookFormatError) as raised:
        import_playbook(context, {"path": str(path)})

    assert raised.value.context["reason"] == "why_notes"


def test_saving_a_bad_playbook_is_playbook_format_error_with_its_reason(
    tmp_path: Path,
) -> None:
    from clause_tracer.core import PlaybookFormatError

    with _context(tmp_path) as context:
        with pytest.raises(PlaybookFormatError) as raised:
            _save(context, "pb-1", "{not json")
        assert raised.value.context["reason"] == "not_json"


def test_saving_the_starter_is_refused(tmp_path: Path) -> None:
    from clause_tracer.cli.starter import STARTER_ID
    from clause_tracer.core import PlaybookFormatError

    with _context(tmp_path) as context:
        with pytest.raises(PlaybookFormatError) as raised:
            _save(context, str(STARTER_ID), _starter_file_text())
        assert raised.value.context == {"reason": "starter"}


def test_delete_playbook(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import delete_playbook
    from clause_tracer.core import PlaybookId

    with _context(tmp_path) as context:
        _save(context, "pb-1", _starter_file_text())
        delete_playbook(context, {"playbook_id": "pb-1"})
        assert context.engine.store.load_playbook(PlaybookId("pb-1")) is None


def test_delete_the_starter_is_refused(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import delete_playbook
    from clause_tracer.cli.starter import STARTER_ID
    from clause_tracer.core import StarterPlaybookError

    with _context(tmp_path) as context, pytest.raises(StarterPlaybookError):
        delete_playbook(context, {"playbook_id": str(STARTER_ID)})


def test_delete_twice_succeeds(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import delete_playbook

    with _context(tmp_path) as context:
        _save(context, "pb-1", _starter_file_text())
        delete_playbook(context, {"playbook_id": "pb-1"})
        delete_playbook(context, {"playbook_id": "pb-1"})


def test_import_playbook_reads_a_file(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import import_playbook

    path = tmp_path / "one.ctplaybook"
    path.write_bytes(_starter_file_text().encode("utf-8"))
    with _context(tmp_path) as context:
        summary = import_playbook(context, {"path": str(path)})
        assert summary["starter"] is False
        assert summary["positions"] > 0  # type: ignore[operator]
        assert context.engine.store.load_playbook(PlaybookId(str(summary["id"]))) is not None


def test_import_of_a_missing_file_is_playbook_format_error_unreadable(
    tmp_path: Path,
) -> None:
    from clause_tracer.cli.serve.handlers_data import import_playbook
    from clause_tracer.core import PlaybookFormatError

    with _context(tmp_path) as context:
        with pytest.raises(PlaybookFormatError) as raised:
            import_playbook(context, {"path": str(tmp_path / "missing.ctplaybook")})
        assert raised.value.context["reason"] == "unreadable"


def test_export_writes_a_file_the_import_reads_back_equal(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import export_playbook, import_playbook

    out = tmp_path / "exported.ctplaybook"
    with _context(tmp_path) as context:
        text = _starter_file_text()
        _save(context, "pb-1", text)
        export_playbook(context, {"playbook_id": "pb-1", "path": str(out)})
        assert out.read_text(encoding="utf-8") == text
        summary = import_playbook(context, {"path": str(out)})
        imported = context.engine.store.load_playbook(PlaybookId(str(summary["id"])))
        assert imported is not None
        original = context.engine.store.load_playbook(PlaybookId("pb-1"))
        assert original is not None
        assert imported.name == original.name


def test_export_over_an_existing_file_is_refused(tmp_path: Path) -> None:
    from clause_tracer.cli.refusals import CommandRefused
    from clause_tracer.cli.serve.handlers_data import export_playbook

    out = tmp_path / "there.ctplaybook"
    out.write_text("old", encoding="utf-8")
    with _context(tmp_path) as context:
        _save(context, "pb-1", _starter_file_text())
        with pytest.raises(CommandRefused) as raised:
            export_playbook(context, {"playbook_id": "pb-1", "path": str(out)})
        assert raised.value.key == "report_exists"
        assert out.read_text(encoding="utf-8") == "old"


def test_check_playbook_lists_problems_and_saves_nothing(tmp_path: Path) -> None:
    import json

    from clause_tracer.cli.serve.handlers_data import check_playbook
    from clause_tracer.core import PlaybookId

    plain = json.loads(_starter_file_text())
    for position in plain["positions"]:
        if position["type"] == "yes_no":
            position["yes_level"] = "walk_away"
            position["no_level"] = "acceptable"
            break
    with _context(tmp_path) as context:
        before = context.engine.store.list_playbooks()
        problems = check_playbook(context, {"file": json.dumps(plain)})["problems"]
        assert isinstance(problems, list) and problems
        assert context.engine.store.list_playbooks() == before
        assert context.engine.store.load_playbook(PlaybookId("pb-1")) is None


def test_a_review_keeps_its_snapshot_when_the_playbook_changes(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import save_playbook
    from clause_tracer.core import RawKind

    env, review_id = run_sample(tmp_path)
    with _context_of(env, io.BytesIO()) as context:
        before = context.engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
        assert before
        saved = save_playbook(context, {"playbook_id": "pb-9", "file": _starter_file_text()})
        assert saved["positions"] > 0  # type: ignore[operator]
        after = context.engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)
        assert [record.payload for record in after] == [record.payload for record in before]


# Milestone 5, task 3: customers.


def test_new_customer_has_zero_playbooks(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import list_customers, save_customer

    with _context(tmp_path) as context:
        made = save_customer(context, {"name": "Atlas Media"})
        assert made["name"] == "Atlas Media"
        assert made["playbooks"] == 0
        listed = list_customers(context, {})["customers"]
        assert listed == [made]


def test_rename_keeps_the_links(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import (
        link_playbook,
        list_customers,
        save_customer,
    )

    with _context(tmp_path) as context:
        made = save_customer(context, {"name": "Atlas Media"})
        _save(context, "pb-1", _starter_file_text())
        link_playbook(context, {"playbook_id": "pb-1", "customer_id": made["id"]})
        renamed = save_customer(context, {"name": "Atlas Media Ltd", "customer_id": made["id"]})
        assert renamed["id"] == made["id"]
        assert renamed["playbooks"] == 1
        assert list_customers(context, {})["customers"] == [renamed]


def test_saving_a_playbook_keeps_its_customer_link(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import (
        get_playbook,
        link_playbook,
        list_customers,
        save_customer,
    )

    with _context(tmp_path) as context:
        made = save_customer(context, {"name": "Atlas Media"})
        _save(context, "pb-1", _starter_file_text())
        link_playbook(context, {"playbook_id": "pb-1", "customer_id": made["id"]})
        _save(context, "pb-1", _starter_file_text())
        listed = list_customers(context, {})["customers"]
        assert isinstance(listed, list)
        assert listed[0]["playbooks"] == 1
        assert get_playbook(context, {"playbook_id": "pb-1"}) == {"file": _starter_file_text()}
        from clause_tracer.core import PlaybookId

        stored = context.engine.store.load_playbook(PlaybookId("pb-1"))
        assert stored is not None
        assert stored.customer_id is not None
        assert str(stored.customer_id) == made["id"]


def test_blank_name_is_32602(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import save_customer
    from clause_tracer.cli.serve.wire import Fault

    with _context(tmp_path) as context:
        with pytest.raises(Fault) as raised:
            save_customer(context, {"name": "   "})
        assert raised.value.context == {"field": "name"}


def test_link_counts_one(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import link_playbook, save_customer

    with _context(tmp_path) as context:
        made = save_customer(context, {"name": "Atlas Media"})
        _save(context, "pb-1", _starter_file_text())
        link_playbook(context, {"playbook_id": "pb-1", "customer_id": made["id"]})
        assert context.engine.store.list_customers()[0].id == made["id"]
        linked = context.engine.store.load_playbook(PlaybookId("pb-1"))
        assert linked is not None
        assert linked.customer_id == made["id"]


def test_unlink_with_null(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import link_playbook, save_customer

    with _context(tmp_path) as context:
        made = save_customer(context, {"name": "Atlas Media"})
        _save(context, "pb-1", _starter_file_text())
        link_playbook(context, {"playbook_id": "pb-1", "customer_id": made["id"]})
        link_playbook(context, {"playbook_id": "pb-1", "customer_id": None})
        linked = context.engine.store.load_playbook(PlaybookId("pb-1"))
        assert linked is not None
        assert linked.customer_id is None


def test_link_to_a_missing_customer_is_32602(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import link_playbook
    from clause_tracer.cli.serve.wire import Fault

    with _context(tmp_path) as context:
        _save(context, "pb-1", _starter_file_text())
        with pytest.raises(Fault) as raised:
            link_playbook(context, {"playbook_id": "pb-1", "customer_id": "nope"})
        assert raised.value.context == {"field": "customer_id"}


def test_delete_customer_unlinks_and_keeps_the_playbooks_and_reports_the_count(
    tmp_path: Path,
) -> None:
    from clause_tracer.cli.serve.handlers_data import delete_customer, link_playbook, save_customer

    with _context(tmp_path) as context:
        made = save_customer(context, {"name": "Atlas Media"})
        _save(context, "pb-1", _starter_file_text())
        _save(context, "pb-2", _starter_file_text())
        link_playbook(context, {"playbook_id": "pb-1", "customer_id": made["id"]})
        link_playbook(context, {"playbook_id": "pb-2", "customer_id": made["id"]})
        assert delete_customer(context, {"customer_id": made["id"]}) == {"unlinked": 2}
        assert context.engine.store.list_customers() == ()
        kept = context.engine.store.load_playbook(PlaybookId("pb-1"))
        assert kept is not None
        assert kept.customer_id is None


def test_delete_customer_twice_succeeds(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import delete_customer, save_customer

    with _context(tmp_path) as context:
        made = save_customer(context, {"name": "Atlas Media"})
        assert delete_customer(context, {"customer_id": made["id"]}) == {"unlinked": 0}
        assert delete_customer(context, {"customer_id": made["id"]}) == {"unlinked": 0}


def test_a_customer_name_is_not_in_the_log(tmp_path: Path) -> None:
    from clause_tracer.cli.logs import LOG_DIR_NAME
    from clause_tracer.cli.serve.handlers_data import save_customer

    canary = "Heron9CanaryCustomer"
    with _context(tmp_path) as context:
        save_customer(context, {"name": canary})
        log_dir = context.engine.data_dir / LOG_DIR_NAME
        for path in log_dir.iterdir():
            if path.is_file():
                assert canary not in path.read_text(encoding="utf-8", errors="replace")


# Milestone 5, task 4: settings.


def test_get_settings_has_every_field(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import get_settings
    from clause_tracer.core import Settings

    with _context(tmp_path) as context:
        values = get_settings(context, {})["settings"]
        assert isinstance(values, dict)
        assert set(values) == {field for field in Settings.__slots__}


def test_set_settings_saves_and_lists_what_applies_when(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import get_settings, set_settings

    with _context(tmp_path) as context:
        result = set_settings(context, {"theme": "dark", "log_level": "debug"})
        assert result["settings"]["theme"] == "dark"  # type: ignore[index]
        assert result["applies_now"] == ["theme"]
        assert result["applies_at_restart"] == ["log_level"]
        saved = get_settings(context, {})["settings"]
        assert saved["theme"] == "dark"  # type: ignore[index]
        assert saved["log_level"] == "debug"  # type: ignore[index]


def test_the_welcome_mark_is_kept_at_once(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import get_settings, set_settings

    with _context(tmp_path) as context:
        assert get_settings(context, {})["settings"]["welcome_done"] is False  # type: ignore[index]
        result = set_settings(context, {"welcome_done": True})
        assert result["applies_now"] == ["welcome_done"]
        assert get_settings(context, {})["settings"]["welcome_done"] is True  # type: ignore[index]


def test_a_setting_that_applies_now_reaches_the_next_request(tmp_path: Path) -> None:
    """A new review takes the saved Private mode, and Home the saved days, with no restart."""
    from clause_tracer.cli.serve.handlers_data import set_settings
    from clause_tracer.core import PrivacyMode

    env = make_env(tmp_path, settings={"private_mode_default": False, "auto_delete_days": 7})
    with _context_of(env, io.BytesIO()) as context:
        models = context.engine.settings.default_model
        changes = {"private_mode_default": True, "auto_delete_days": 90}
        set_settings(context, {**changes, "default_model": "invented/model"})
        engine = context.session.engine
        assert engine is not None
        next_context = dataclasses.replace(context, engine=engine)
        review_id = _draft(next_context, tmp_path)
        row = engine.store.load_review(review_id)

    assert row is not None
    assert row.privacy_mode is PrivacyMode.ON
    assert engine.settings.auto_delete_days == 90
    assert engine.settings.default_model == models


def test_set_settings_with_an_unknown_key_is_32602(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import set_settings
    from clause_tracer.cli.serve.wire import Fault

    with _context(tmp_path) as context:
        with pytest.raises(Fault) as raised:
            set_settings(context, {"colour": "red"})
        assert raised.value.context == {"field": "colour"}


def test_set_settings_with_a_bad_value_is_config_error_with_the_setting_name(
    tmp_path: Path,
) -> None:
    from clause_tracer.cli.serve.handlers_data import set_settings
    from clause_tracer.core import ConfigError

    with _context(tmp_path) as context:
        with pytest.raises(ConfigError) as raised:
            set_settings(context, {"theme": "blue"})
        assert raised.value.context == {"setting": "theme"}


# Milestone 5, task 5: auto-delete.


def _at(context: Context, now: datetime) -> Context:
    from clause_tracer.core import FixedClock

    env = dataclasses.replace(context.env, clock=FixedClock(now))
    context.session.env = env
    return dataclasses.replace(context, env=env)


def _auto_deleted_events(out: io.BytesIO) -> list[dict[str, object]]:
    import json

    events = []
    for line in out.getvalue().splitlines():
        if line:
            message = json.loads(line)
            if message.get("event") == "auto_deleted":
                events.append(message)
    return events


def test_preview_counts_with_the_grace_after_a_lowering(tmp_path: Path) -> None:
    from datetime import timedelta

    from clause_tracer.cli.serve.handlers_data import auto_delete_preview

    with _context(tmp_path) as context:
        _draft(context, tmp_path)
        later = _at(context, NOW + timedelta(days=20))
        assert auto_delete_preview(later, {"days": 7}) == {"days": 7, "would_delete": 0}


def test_preview_of_a_higher_value_is_zero(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import auto_delete_preview

    with _context(tmp_path) as context:
        _draft(context, tmp_path)
        assert auto_delete_preview(context, {"days": 90}) == {"days": 90, "would_delete": 0}


def test_set_auto_delete_days_deletes_what_is_due_and_reports_the_count(
    tmp_path: Path,
) -> None:
    from datetime import timedelta

    from clause_tracer.cli.serve.handlers_data import set_settings

    with _context(tmp_path) as context:
        _draft(context, tmp_path)
        _draft(context, tmp_path)
        later = _at(context, NOW + timedelta(days=100))
        result = set_settings(later, {"auto_delete_days": 7})
        assert result["deleted"] == 2
        assert later.engine.store.list_reviews() == ()


def _run_the_request_loop(context: Context, seconds: float) -> None:
    """Run the request loop here for a while; the store belongs to this thread."""

    timer = threading.Timer(seconds, lambda: context.session._queue.put(None))
    timer.start()
    context.session._serve_requests()
    timer.cancel()


def test_timer_deletes_a_due_review_and_sends_auto_deleted(tmp_path: Path) -> None:
    from datetime import timedelta

    out = io.BytesIO()
    with _context_of(make_env(tmp_path), out, auto_delete_seconds=0.05) as context:
        _draft(context, tmp_path)
        _at(context, NOW + timedelta(days=100))
        _run_the_request_loop(context, 0.3)
        assert _auto_deleted_events(out)
        assert context.engine.store.list_reviews() == ()


def test_home_can_ask_what_auto_delete_removed_until_it_is_dismissed(tmp_path: Path) -> None:
    from datetime import timedelta

    from clause_tracer.cli.serve.handlers_data import dismiss_auto_deleted, get_auto_deleted

    with _context_of(make_env(tmp_path), io.BytesIO(), auto_delete_seconds=0.05) as context:
        assert get_auto_deleted(context, {}) == {"count": 0, "days": None}
        for _ in range(2):
            _draft(context, tmp_path)
        _at(context, NOW + timedelta(days=100))
        _run_the_request_loop(context, 0.3)
        assert get_auto_deleted(context, {}) == {"count": 2, "days": 30}
        assert get_auto_deleted(context, {}) == {"count": 2, "days": 30}
        assert dismiss_auto_deleted(context, {}) == {}
        assert get_auto_deleted(context, {}) == {"count": 0, "days": None}


def test_a_review_that_fell_due_while_the_app_was_closed_is_counted(tmp_path: Path) -> None:
    from datetime import timedelta

    from clause_tracer.core import FixedClock

    env = make_env(tmp_path, settings={"auto_delete_days": 7})
    with _context_of(env, io.BytesIO()) as context:
        _draft(context, tmp_path)
    later = dataclasses.replace(env, clock=FixedClock(NOW + timedelta(days=8)))
    with open_engine(later) as engine:
        assert engine.deleted_at_start == AutoDeleted(count=1, days=7)


def test_timer_uses_the_auto_delete_days_the_user_just_saved(tmp_path: Path) -> None:
    from datetime import timedelta

    from clause_tracer.cli.serve.handlers_data import set_settings

    out = io.BytesIO()
    with _context_of(make_env(tmp_path), out, auto_delete_seconds=0.05) as context:
        review_id = _draft(context, tmp_path)
        later = _at(context, NOW + timedelta(days=50))
        set_settings(later, {"auto_delete_days": 90})
        _run_the_request_loop(context, 0.3)
        assert context.engine.store.load_review(review_id) is not None
        policy = context.engine.store.load_auto_delete_policy()
        assert policy is not None
        assert policy.days == 90
        assert _auto_deleted_events(out) == []


def test_timer_never_deletes_a_running_review(tmp_path: Path) -> None:
    from datetime import timedelta

    out = io.BytesIO()
    with _context_of(make_env(tmp_path), out, auto_delete_seconds=0.05) as context:
        review_id = _draft(context, tmp_path)
        context.engine.store.set_status(review_id, ReviewStatus.RUNNING, NOW)
        _at(context, NOW + timedelta(days=100))
        _run_the_request_loop(context, 0.3)
        assert context.engine.store.load_review(review_id) is not None
        assert _auto_deleted_events(out) == []


def test_timer_sends_nothing_when_nothing_is_deleted(tmp_path: Path) -> None:
    out = io.BytesIO()
    with _context_of(make_env(tmp_path), out, auto_delete_seconds=0.05) as context:
        _run_the_request_loop(context, 0.2)
    assert _auto_deleted_events(out) == []


# Milestone 5, task 6: the key.

CANARY_KEY = "sk-or-v1-canary-2222222222222222"


def _key_context(
    tmp_path: Path, check: Callable[[str], bool] | None = None
) -> AbstractContextManager[Context]:
    env = dataclasses.replace(make_env(tmp_path), check_key=check)
    return _context_of(env, io.BytesIO())


def test_set_key_saves_a_key_the_check_accepts(tmp_path: Path) -> None:
    from clause_tracer.cli.engine import stored_key
    from clause_tracer.cli.serve.handlers_data import set_key

    seen: list[str] = []

    def check(key: str) -> bool:
        seen.append(key)
        return True

    with _key_context(tmp_path, check) as context:
        assert set_key(context, {"key": CANARY_KEY}) == {"saved": True}
        assert seen == [CANARY_KEY]
        assert stored_key(context.engine.opened) == CANARY_KEY


def test_set_key_refuses_a_rejected_key_and_saves_nothing(tmp_path: Path) -> None:
    from clause_tracer.cli.engine import stored_key
    from clause_tracer.cli.refusals import CommandRefused
    from clause_tracer.cli.serve.handlers_data import set_key

    with _key_context(tmp_path, lambda key: False) as context:
        with pytest.raises(CommandRefused) as raised:
            set_key(context, {"key": CANARY_KEY})
        assert raised.value.key == "key_rejected"
        assert stored_key(context.engine.opened) is None


def test_set_key_refuses_an_empty_key(tmp_path: Path) -> None:
    from clause_tracer.cli.refusals import CommandRefused
    from clause_tracer.cli.serve.handlers_data import set_key

    with _key_context(tmp_path) as context:
        with pytest.raises(CommandRefused) as raised:
            set_key(context, {"key": "   "})
        assert raised.value.key == "key_empty"


def test_check_key_with_no_key(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import check_key

    with _key_context(tmp_path, lambda key: True) as context:
        assert check_key(context, {}) == {"has_key": False, "accepted": None}


def test_check_key_accepted(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import check_key, set_key

    with _key_context(tmp_path, lambda key: True) as context:
        set_key(context, {"key": CANARY_KEY})
        assert check_key(context, {}) == {"has_key": True, "accepted": True}


def test_the_key_is_in_no_log_no_error_and_no_event(tmp_path: Path) -> None:
    from clause_tracer.cli.logs import LOG_DIR_NAME
    from clause_tracer.cli.serve.errors import error_body
    from clause_tracer.cli.serve.handlers_data import check_key, set_key

    out = io.BytesIO()
    env = dataclasses.replace(make_env(tmp_path), check_key=lambda key: True)
    with _context_of(env, out) as context:
        set_key(context, {"key": CANARY_KEY})
        check_key(context, {})
        body = error_body(RuntimeError(CANARY_KEY))
    assert CANARY_KEY not in out.getvalue().decode("utf-8")
    assert CANARY_KEY not in str(body)
    log_dir = tmp_path / "data" / LOG_DIR_NAME
    for path in log_dir.iterdir():
        if path.is_file():
            assert CANARY_KEY not in path.read_text(encoding="utf-8", errors="replace")


def test_key_check_with_no_network_check_function_is_null(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import check_key, set_key

    with _key_context(tmp_path) as context:
        set_key(context, {"key": CANARY_KEY})
        assert check_key(context, {}) == {"has_key": True, "accepted": None}


def test_check_key_without_a_connection_still_says_there_is_a_key(tmp_path: Path) -> None:
    from clause_tracer.cli.commands import save_key
    from clause_tracer.cli.serve.handlers_data import check_key
    from clause_tracer.core import NetworkUnavailableError

    def offline(key: str) -> bool:
        raise NetworkUnavailableError({"step": "key_check"})

    with _key_context(tmp_path, offline) as context:
        save_key(context.env, context.engine, CANARY_KEY)
        assert check_key(context, {}) == {"has_key": True, "accepted": None}


def test_a_removed_key_is_gone_and_a_second_remove_does_nothing(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import get_settings, remove_key

    with _context(tmp_path) as context:
        context.engine.opened.secrets.put_secret("openrouter", "sk-test")
        assert get_settings(context, {})["has_key"] is True

        assert remove_key(context, {}) == {"removed": True}
        assert remove_key(context, {}) == {"removed": True}

        assert context.engine.opened.secrets.get_secret("openrouter") is None
        assert get_settings(context, {})["has_key"] is False


def test_settings_are_given_while_the_password_store_is_locked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from clause_tracer.cli.serve import handlers_data
    from clause_tracer.core import SecretStoreUnavailableError

    def locked(opened: object) -> None:
        raise SecretStoreUnavailableError({"provider_id": "openrouter", "reason": "locked"})

    with _context(tmp_path) as context:
        monkeypatch.setattr(handlers_data, "stored_key", locked)
        answer = handlers_data.get_settings(context, {})

    assert answer["has_key"] is None
    assert answer["settings"]


def test_delete_everything_leaves_nothing_and_ends_the_session(tmp_path: Path) -> None:
    from clause_tracer.cli.serve.handlers_data import delete_everything

    folder = tmp_path / "app"
    folder.mkdir()
    env = make_env(folder)
    with _context_of(env, io.BytesIO()) as context:
        _draft(context, tmp_path)
        context.engine.opened.secrets.put_secret("openrouter", "sk-test")

        assert delete_everything(context, {}) == {"deleted": True}

        assert context.session.erased
        assert [path.name for path in (folder / "data").iterdir()] == ["engine.lock"]


def test_delete_everything_refuses_while_the_password_store_is_locked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from clause_tracer.adapters.keyring import KeyringSecretStore
    from clause_tracer.cli.serve.handlers_data import delete_everything
    from clause_tracer.core import KeyStoreState, SecretStoreUnavailableError

    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        monkeypatch.setattr(KeyringSecretStore, "state", lambda self: KeyStoreState.LOCKED)

        with pytest.raises(SecretStoreUnavailableError):
            delete_everything(context, {})

        assert not context.session.erased
        assert context.engine.store.load_review(review_id) is not None
