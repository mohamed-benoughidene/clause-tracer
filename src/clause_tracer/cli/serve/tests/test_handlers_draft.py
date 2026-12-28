"""Tests for the draft handlers (S12A-M3-T7)."""

import dataclasses
import io
import itertools
import json
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from clause_tracer.adapters.storage.codec import encode
from clause_tracer.cli.commands import prepare_send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.serve import handlers_draft
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ServeRefusal
from clause_tracer.cli.serve.handlers_draft import (
    _row,
    create_draft,
    start_over,
    update_draft,
)
from clause_tracer.cli.serve.handlers_read import get_review
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.cli.starter import STARTER_ID, load_starter
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT, run_sample
from clause_tracer.cli.tests.steps_for_tests import NOW
from clause_tracer.core import (
    InputTooLargeError,
    PlaybookId,
    RawKind,
    RawRecord,
    RecordId,
    ReviewId,
    ReviewNotFoundError,
    ReviewStatus,
    UnreadableFileError,
)
from clause_tracer.core.tests.shapes_for_tests import make_playbook
from clause_tracer.ingest.tests.builders import word


@contextmanager
def _context(tmp_path: Path, *, yes_no: bool = False, line: str | None = None) -> Iterator[Context]:
    env = dataclasses.replace(
        make_env(tmp_path),
        ask_yes_no=lambda text: yes_no,
        read_line=lambda prompt: line,
    )
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session)


@contextmanager
def _context_with(env: CliEnv) -> Iterator[Context]:
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session)


def _file(tmp_path: Path) -> Path:
    path = tmp_path / "contract.txt"
    shutil.copyfile(SAMPLE_CONTRACT, path)
    return path


def _new_id() -> str:
    return uuid.uuid4().hex


def _parties(name: str = "Zebulon Quillfeather") -> list[dict[str, object]]:
    return [{"name": name, "address": None, "yours": True}]


def test_create_draft_makes_a_draft_with_counts(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        result = create_draft(context, {"review_id": _new_id(), "path": str(_file(tmp_path))})

    assert result["status"] == ReviewStatus.DRAFT.value
    assert result["clauses"] > 0  # type: ignore[operator]


def test_create_draft_twice_makes_one_review(tmp_path: Path) -> None:
    review_id = _new_id()
    params = {"review_id": review_id, "path": str(_file(tmp_path))}
    with _context(tmp_path) as context:
        first = create_draft(context, params)
        second = create_draft(context, params)
        count = len(context.engine.store.list_reviews())

    assert first == second
    assert count == 1


def test_create_draft_from_text_makes_a_draft(tmp_path: Path) -> None:
    text = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    with _context(tmp_path) as context:
        result = create_draft(context, {"review_id": _new_id(), "text": text})

    assert result["status"] == ReviewStatus.DRAFT.value
    assert result["clauses"] > 0  # type: ignore[operator]


def test_text_and_path_together_are_refused(tmp_path: Path) -> None:
    with _context(tmp_path) as context, pytest.raises(Fault) as raised:
        create_draft(
            context,
            {"review_id": _new_id(), "path": str(_file(tmp_path)), "text": "Some text."},
        )

    assert raised.value.code == FRAMING_BAD_PARAMS
    assert raised.value.context == {"field": "path"}


def test_neither_is_refused(tmp_path: Path) -> None:
    with _context(tmp_path) as context, pytest.raises(Fault) as raised:
        create_draft(context, {"review_id": _new_id()})

    assert raised.value.code == FRAMING_BAD_PARAMS
    assert raised.value.context == {"field": "path"}


@pytest.mark.parametrize(("params", "field"), [({"path": ""}, "path"), ({"text": ""}, "text")])
def test_empty_path_or_text_is_bad_params(
    tmp_path: Path, params: dict[str, object], field: str
) -> None:
    with _context(tmp_path) as context, pytest.raises(Fault) as raised:
        create_draft(context, {"review_id": _new_id(), **params})

    assert raised.value.code == FRAMING_BAD_PARAMS
    assert raised.value.context == {"field": field}


def test_pasted_text_over_the_word_limit_is_refused(tmp_path: Path) -> None:
    text = "word " * 50_001
    with _context(tmp_path) as context, pytest.raises(InputTooLargeError) as raised:
        create_draft(context, {"review_id": _new_id(), "text": text})

    assert "words" in raised.value.context


def test_pasted_text_has_no_name(tmp_path: Path) -> None:
    text = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    review_id = _new_id()
    with _context(tmp_path) as context:
        create_draft(context, {"review_id": review_id, "text": text})
        row = context.engine.store.load_review(ReviewId(review_id))
        listed = context.engine.store.list_reviews()

    assert row is not None
    assert row.name == ""
    assert listed == (ReviewId(review_id),)


def test_same_review_id_twice_gives_one_draft(tmp_path: Path) -> None:
    text = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    review_id = _new_id()
    params = {"review_id": review_id, "text": text}
    with _context(tmp_path) as context:
        first = create_draft(context, params)
        second = create_draft(context, params)
        count = len(context.engine.store.list_reviews())

    assert first == second
    assert count == 1


def test_update_draft_on_a_pasted_draft_keeps_the_source_kind(tmp_path: Path) -> None:
    text = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    review_id = _new_id()
    with _context(tmp_path) as context:
        create_draft(context, {"review_id": review_id, "text": text})
        update_draft(context, {"review_id": review_id, "parties": _parties()})
        result = get_review(context, {"review_id": review_id})
        review = result["review"]
        assert isinstance(review, dict)
        derived = review["derived"]
        assert isinstance(derived, dict)
        read = derived["read"]
        assert isinstance(read, dict)
        source = read["source"]

    assert isinstance(source, dict)
    assert source["kind"] == "pasted"


def test_create_draft_with_a_bad_id_is_32602(tmp_path: Path) -> None:
    with _context(tmp_path) as context, pytest.raises(Fault) as raised:
        create_draft(context, {"review_id": "nope", "path": str(_file(tmp_path))})

    assert raised.value.code == FRAMING_BAD_PARAMS


def test_create_draft_missing_file_is_unreadable_file(tmp_path: Path) -> None:
    with _context(tmp_path) as context, pytest.raises(UnreadableFileError):
        create_draft(context, {"review_id": _new_id(), "path": str(tmp_path / "none.txt")})


def test_create_draft_with_unknown_playbook_is_pick_playbook(tmp_path: Path) -> None:
    with _context(tmp_path) as context, pytest.raises(CommandRefused) as raised:
        create_draft(
            context,
            {"review_id": _new_id(), "path": str(_file(tmp_path)), "playbook_id": "nope"},
        )

    assert raised.value.key == "pick_playbook"


def test_create_draft_with_parties_saves_them(tmp_path: Path) -> None:
    review_id = _new_id()
    with _context(tmp_path) as context:
        create_draft(
            context,
            {"review_id": review_id, "path": str(_file(tmp_path)), "parties": _parties()},
        )
        saved = context.engine.store.load_raw(ReviewId(review_id), RawKind.PARTY_DETAILS)

    assert len(saved) == 1


def test_parties_with_no_name_is_party_needs_name(tmp_path: Path) -> None:
    with _context(tmp_path) as context, pytest.raises(CommandRefused) as raised:
        create_draft(
            context,
            {
                "review_id": _new_id(),
                "path": str(_file(tmp_path)),
                "parties": _parties("   "),
            },
        )

    assert raised.value.key == "party_needs_name"


def test_parties_with_two_yours_is_refused(tmp_path: Path) -> None:
    parties = [
        {"name": "One", "address": None, "yours": True},
        {"name": "Two", "address": None, "yours": True},
    ]
    with _context(tmp_path) as context, pytest.raises(CommandRefused):
        create_draft(
            context,
            {"review_id": _new_id(), "path": str(_file(tmp_path)), "parties": parties},
        )


def _draft(context: Context, tmp_path: Path) -> str:
    review_id = _new_id()
    create_draft(context, {"review_id": review_id, "path": str(_file(tmp_path))})
    return review_id


def test_update_changes_the_playbook(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        second = make_playbook("playbook-2", name="Second")
        context.engine.store.save_playbook(second)
        update_draft(context, {"review_id": review_id, "playbook_id": "playbook-2"})
        row = context.engine.store.load_review(ReviewId(review_id))
        snapshots = context.engine.store.load_raw(ReviewId(review_id), RawKind.PLAYBOOK_SNAPSHOT)

    assert row is not None
    assert row.playbook_id == PlaybookId("playbook-2")
    assert snapshots == ()


def test_a_chosen_playbook_is_used_by_the_next_send(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        second = make_playbook("playbook-2", name="Second")
        context.engine.store.save_playbook(second)
        update_draft(context, {"review_id": review_id, "playbook_id": "playbook-2"})
        result = get_review(context, {"review_id": review_id})
        row = result["review"]

    assert isinstance(row, dict)
    entry = row["row"]
    assert isinstance(entry, dict)
    assert entry["playbook_id"] == "playbook-2"


def test_private_mode_off_asks_and_a_no_keeps_it(tmp_path: Path) -> None:
    with _context(tmp_path, yes_no=False) as context:
        review_id = _draft(context, tmp_path)
        update_draft(context, {"review_id": review_id, "private_mode": "off"})
        row = context.engine.store.load_review(ReviewId(review_id))

    assert row is not None
    assert row.privacy_mode.value == "on"


def test_private_mode_off_asks_and_a_yes_changes_it(tmp_path: Path) -> None:
    with _context(tmp_path, yes_no=True) as context:
        review_id = _draft(context, tmp_path)
        update_draft(context, {"review_id": review_id, "private_mode": "off"})
        row = context.engine.store.load_review(ReviewId(review_id))

    assert row is not None
    assert row.privacy_mode.value == "off"


def test_clause_fixes_change_the_clause_count(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        before = update_draft(context, {"review_id": review_id})["clauses"]
        split = context.engine.store.load_latest_derived(ReviewId(review_id), "split")
        assert split is not None
        from clause_tracer.adapters.storage.codec import decode
        from clause_tracer.core import Clause

        clauses = decode(split.output, tuple[Clause, ...], part="derived")
        offset = clauses[1].span.start + 1
        after = update_draft(
            context,
            {"review_id": review_id, "clause_fixes": [{"kind": "split", "offset": offset}]},
        )["clauses"]
        joined = update_draft(
            context,
            {"review_id": review_id, "clause_fixes": [{"kind": "join", "offset": offset}]},
        )["clauses"]

    assert after == before + 1  # type: ignore[operator]
    assert joined == before


def test_a_bad_fix_is_bad_fix_and_saves_nothing(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        with pytest.raises(ServeRefusal) as raised:
            update_draft(
                context,
                {"review_id": review_id, "clause_fixes": [{"kind": "join", "offset": 1}]},
            )
        saved = context.engine.store.load_raw(ReviewId(review_id), RawKind.CLAUSE_FIX)

    assert raised.value.code == "bad_fix"
    assert saved == ()


def test_privacy_change_adds_an_item(tmp_path: Path) -> None:
    with _context(tmp_path, line="payment") as context:
        review_id = _draft(context, tmp_path)
        update_draft(
            context,
            {
                "review_id": review_id,
                "privacy_changes": [{"action": "add", "kind": "person"}],
            },
        )
        saved = context.engine.store.load_raw(ReviewId(review_id), RawKind.PRIVACY_CORRECTION)

    assert saved


def test_a_list_that_changed_after_a_confirm_is_confirmed_again(tmp_path: Path) -> None:
    """The user saw the changed list, so Start works (owner, 27 Dec 2026). It was refused before."""
    with _context(tmp_path) as context:
        review_id = _new_id()
        create_draft(
            context,
            {"review_id": review_id, "path": str(_file(tmp_path)), "parties": _parties()},
        )
        update_draft(context, {"review_id": review_id, "confirm": True})
        add = {"action": "add", "kind": "company", "text": "payment"}
        update_draft(context, {"review_id": review_id, "privacy_changes": [add]})
        update_draft(context, {"review_id": review_id, "confirm": True})
        first, second = context.engine.store.load_raw(
            ReviewId(review_id), RawKind.CONFIRMED_PLACEHOLDERS
        )
        group = _group(context, review_id)

    assert first.payload != second.payload
    assert json.loads(second.payload) == group


def test_update_of_a_ready_review_is_not_a_draft(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        context = Context(
            engine=engine,
            env=env,
            channel=channel,
            session=Session(env=env, channel=channel, methods={}),
        )
        with pytest.raises(CommandRefused) as raised:
            update_draft(context, {"review_id": str(review_id)})

    assert raised.value.key == "not_a_draft"


def test_unknown_param_is_32602(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        with pytest.raises(Fault) as raised:
            update_draft(context, {"review_id": review_id, "nope": 1})

    assert raised.value.code == FRAMING_BAD_PARAMS


def test_a_bad_param_saves_nothing_before_it(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        before = len(context.engine.store.load_raw(ReviewId(review_id), RawKind.PLAYBOOK_SNAPSHOT))
        with pytest.raises(Fault) as raised:
            update_draft(
                context,
                {
                    "review_id": review_id,
                    "playbook_id": str(STARTER_ID),
                    "privacy_changes": [{"action": "add", "kind": "not_a_kind", "rows": []}],
                },
            )
        after = len(context.engine.store.load_raw(ReviewId(review_id), RawKind.PLAYBOOK_SNAPSHOT))

    assert raised.value.code == FRAMING_BAD_PARAMS
    assert after == before


def test_order_of_effects(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _new_id()
        create_draft(
            context,
            {"review_id": review_id, "path": str(_file(tmp_path)), "parties": _parties()},
        )
        split = context.engine.store.load_latest_derived(ReviewId(review_id), "split")
        assert split is not None
        from clause_tracer.adapters.storage.codec import decode
        from clause_tracer.core import Clause

        clauses = decode(split.output, tuple[Clause, ...], part="derived")
        update_draft(
            context,
            {
                "review_id": review_id,
                "parties": _parties("Another Name"),
                "clause_fixes": [{"kind": "split", "offset": clauses[1].span.start + 1}],
                "confirm": True,
            },
        )
        confirmed = context.engine.store.load_raw(
            ReviewId(review_id), RawKind.CONFIRMED_PLACEHOLDERS
        )
        group = context.engine.store.load_latest_derived(ReviewId(review_id), "group")

    assert confirmed
    assert group is not None
    assert confirmed[-1].payload == group.output


def _help(context: Context, review_id: str) -> dict[str, Any]:
    """The part of `get_review` that the two check screens read."""
    review: Any = get_review(context, {"review_id": review_id})["review"]
    found: dict[str, Any] = review["draft"]
    return found


CUT = """12. Term
12.1 Either party may end this Agreement with 14 days' written
12.2 notice. If the Agency ends this Agreement, no payment is due.
"""


def test_a_cut_box_is_named_fixed_and_taken_back(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _new_id()
        create_draft(context, {"review_id": review_id, "text": CUT})
        first = _help(context, review_id)
        (box,) = first["cut_boxes"]
        fix = {"kind": "move", "offset": box["offset"]}
        update_draft(context, {"review_id": review_id, "clause_fixes": [fix]})
        fixed = _help(context, review_id)
        undo = {"kind": "undo", "offset": box["offset"]}
        update_draft(context, {"review_id": review_id, "clause_fixes": [undo]})
        back = _help(context, review_id)

    assert (box["before"], box["after"], box["words"]) == ("12.1", "12.2", "notice.")
    assert first["last_fix"] is None
    assert fixed["cut_boxes"] == []
    assert (fixed["last_fix"]["kind"], fixed["last_fix"]["offset"]) == ("move", box["offset"])
    assert back == first


def test_undo_with_no_fix_is_a_bad_fix(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        with pytest.raises(ServeRefusal) as raised:
            update_draft(
                context,
                {"review_id": review_id, "clause_fixes": [{"kind": "undo", "offset": 5}]},
            )

    assert raised.value.code == "bad_fix"


def test_a_typed_text_is_added_with_no_question(tmp_path: Path) -> None:
    with _context(tmp_path, line="never asked") as context:
        review_id = _draft(context, tmp_path)
        change = {"action": "add", "kind": "company", "text": "payment"}
        update_draft(context, {"review_id": review_id, "privacy_changes": [change]})
        (saved,) = context.engine.store.load_raw(ReviewId(review_id), RawKind.PRIVACY_CORRECTION)

    assert b"payment" in saved.payload
    assert b"never asked" not in saved.payload


@pytest.mark.parametrize(
    "change",
    [
        {"action": "add", "kind": "company", "text": 5},
        {"action": "add", "kind": "company", "text": "x" * 301},
        {"action": "keep", "rows": [1], "text": "payment"},
    ],
)
def test_a_text_that_does_not_fit_is_32602(tmp_path: Path, change: dict[str, object]) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        with pytest.raises(Fault) as raised:
            update_draft(context, {"review_id": review_id, "privacy_changes": [change]})

    assert raised.value.code == FRAMING_BAD_PARAMS


def test_a_kept_row_stays_listed_until_it_is_ticked_again(tmp_path: Path) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        add = {"action": "add", "kind": "company", "text": "payment"}
        update_draft(context, {"review_id": review_id, "privacy_changes": [add]})
        group = get_review(context, {"review_id": review_id})["review"]["derived"]["group"]  # type: ignore[index]
        row = next(n for n, one in enumerate(group, start=1) if one["kind"] == "company")
        keep = {"action": "keep", "rows": [row]}
        update_draft(context, {"review_id": review_id, "privacy_changes": [keep]})
        kept = _help(context, review_id)["kept_rows"]
        restore = {"action": "restore", "rows": [1]}
        update_draft(context, {"review_id": review_id, "privacy_changes": [restore]})
        after = _help(context, review_id)["kept_rows"]

    assert [one["kind"] for one in kept] == ["company"]
    assert after == []


def _killed_after_the_save(
    context: Context, monkeypatch: pytest.MonkeyPatch, change: dict[str, object]
) -> None:
    """The change is saved, and the app dies before the Draft steps run on it."""

    def die(*args: object) -> None:
        raise SystemExit

    with monkeypatch.context() as patch, pytest.raises(SystemExit):
        patch.setattr(handlers_draft, "_run_draft", die)
        update_draft(context, change)


def _group(context: Context, review_id: str) -> Any:
    record = context.engine.store.load_latest_derived(ReviewId(review_id), "group")
    assert record is not None
    return json.loads(record.output)


def test_a_draft_that_is_opened_after_a_crash_shows_the_saved_untick(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 4.2: the list that the user sees is the list that is used (S12D-M4-T7)."""
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        update_draft(context, {"review_id": review_id, "parties": _parties()})
        add = {"action": "add", "kind": "company", "text": "payment"}
        update_draft(context, {"review_id": review_id, "privacy_changes": [add]})
        before = _group(context, review_id)
        row = next(n for n, one in enumerate(before, start=1) if one["kind"] == "company")
        keep = {"action": "keep", "rows": [row]}
        _killed_after_the_save(
            context, monkeypatch, {"review_id": review_id, "privacy_changes": [keep]}
        )
        review: Any = get_review(context, {"review_id": review_id})["review"]
        shown = review["derived"]["group"]
        update_draft(context, {"review_id": review_id, "confirm": True})
        (confirmed,) = context.engine.store.load_raw(
            ReviewId(review_id), RawKind.CONFIRMED_PLACEHOLDERS
        )

    assert [one["kind"] for one in review["draft"]["kept_rows"]] == ["company"]
    assert len(shown) == len(before) - 1
    assert json.loads(confirmed.payload) == shown


def test_a_party_that_is_changed_back_shows_the_list_that_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Spec 4.2. The steps find the stored list of the first party, which is not the last saved."""
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        shown = []
        for name in ("Milestone", "Services", "Milestone"):
            update_draft(context, {"review_id": review_id, "parties": _parties(name)})
            review: Any = get_review(context, {"review_id": review_id})["review"]
            shown.append(review["derived"]["group"])
        update_draft(context, {"review_id": review_id, "confirm": True})
        (confirmed,) = context.engine.store.load_raw(
            ReviewId(review_id), RawKind.CONFIRMED_PLACEHOLDERS
        )

    assert shown[0] != shown[1]
    assert shown[2] == shown[0]
    assert json.loads(confirmed.payload) == shown[2]


def test_a_draft_that_is_up_to_date_opens_without_its_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ticks = itertools.count()
    clock = SimpleNamespace(now=lambda: NOW + timedelta(seconds=next(ticks)))
    env = make_env(tmp_path, clock=clock)  # type: ignore[arg-type]
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        context = Context(engine=engine, env=env, channel=channel, session=session)
        review_id = _draft(context, tmp_path)
        # A name that is not in the contract: the list is the same as before.
        update_draft(context, {"review_id": review_id, "parties": _parties()})

        def never(*args: object) -> None:
            raise AssertionError("the steps ran again")

        monkeypatch.setattr(handlers_draft, "_run_draft", never)
        get_review(context, {"review_id": review_id})


def test_a_list_that_was_not_shown_is_not_confirmed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        update_draft(context, {"review_id": review_id, "parties": _parties()})
        add = {"action": "add", "kind": "company", "text": "payment"}
        _killed_after_the_save(
            context, monkeypatch, {"review_id": review_id, "privacy_changes": [add]}
        )
        with pytest.raises(CommandRefused) as raised:
            update_draft(context, {"review_id": review_id, "confirm": True})
        store = context.engine.store
        first = store.load_raw(ReviewId(review_id), RawKind.CONFIRMED_PLACEHOLDERS)
        # The page now draws the list again, and the user confirms what it shows.
        update_draft(context, {"review_id": review_id, "confirm": True})
        second = store.load_raw(ReviewId(review_id), RawKind.CONFIRMED_PLACEHOLDERS)

    assert raised.value.key == "confirm_stale"
    assert first == ()
    assert len(second) == 1


def test_a_playbook_chosen_after_a_refused_start_is_used(tmp_path: Path) -> None:
    """Spec 6.3: the snapshot is taken at the Start that runs the review."""
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        update_draft(context, {"review_id": review_id, "parties": _parties(), "confirm": True})
        store = context.engine.store
        # What Start does before it finds that no key is saved.
        prepare_send(context.env, context.engine, _row(context.engine, ReviewId(review_id)))
        store.save_playbook(make_playbook("playbook-2", name="Second"))
        update_draft(context, {"review_id": review_id, "playbook_id": "playbook-2"})
        for _ in range(2):
            prepare_send(context.env, context.engine, _row(context.engine, ReviewId(review_id)))
        snapshots = store.load_raw(ReviewId(review_id), RawKind.PLAYBOOK_SNAPSHOT)

    # The first one stays (Constitution D1), and an unchanged playbook adds none.
    assert [json.loads(one.payload)["id"] for one in snapshots] == [STARTER_ID, "playbook-2"]


def test_a_draft_with_a_missing_playbook_still_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        store = context.engine.store
        monkeypatch.setattr(store, "load_playbook", lambda playbook_id: None)
        review: Any = get_review(context, {"review_id": review_id})["review"]

    assert review["row"]["status"] == ReviewStatus.DRAFT.value


def test_a_checked_review_has_no_draft_part(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        context = Context(engine=engine, env=env, channel=channel, session=session)
        review: Any = get_review(context, {"review_id": str(review_id)})["review"]

    assert review["draft"] is None


def _party_card(context: Context, review_id: str) -> Any:
    review: Any = get_review(context, {"review_id": review_id})["review"]
    return review["draft"]["parties"]


@pytest.mark.parametrize("suffix", ["txt", "docx", "pdf"])
def test_the_party_card_holds_the_parties_of_the_opening_lines(tmp_path: Path, suffix: str) -> None:
    """Spec 3 step 5. The names and addresses are those of Spec 14.5."""
    contract = SAMPLE_CONTRACT.with_suffix("." + suffix)
    with _context(tmp_path) as context:
        review_id = _new_id()
        create_draft(context, {"review_id": review_id, "path": str(contract)})
        card = _party_card(context, review_id)

    assert card["source"] == "contract"
    assert [(one["name"], one["address"], one["role"]) for one in card["parties"]] == [
        ("Brightline Studio Ltd", "14 Harbour Street, Leeds LS1 4AB", "the Agency"),
        ("Karim Benali", "27 Rue Didouche Mourad, Algiers 16000, Algeria", "the Developer"),
    ]
    assert not any(one["yours"] for one in card["parties"])
    assert all(one["name_found"] and one["address_found"] for one in card["parties"])


def test_the_party_card_holds_the_saved_parties_with_the_pick(tmp_path: Path) -> None:
    given = [
        {"name": "Zebulon Quillfeather", "address": "1 Sample Street", "yours": True},
        {"name": "Brightline Studio Ltd", "address": "2 Sample Street", "yours": False},
    ]
    with _context(tmp_path) as context:
        review_id = _draft(context, tmp_path)
        update_draft(context, {"review_id": review_id, "parties": given})
        card = _party_card(context, review_id)

    typed, found = card["parties"]
    assert card["source"] == "saved"
    assert {key: typed[key] for key in given[0]} == given[0]
    assert (typed["role"], typed["name_found"], typed["address_found"]) == (None, False, False)
    assert {key: found[key] for key in given[1]} == given[1]
    assert (found["role"], found["name_found"], found["address_found"]) == (
        "the Agency",
        True,
        False,
    )


def test_a_party_planted_in_a_hidden_run_is_not_on_the_card(tmp_path: Path) -> None:
    contract = tmp_path / "contract.docx"
    planted = '(3) Planted Holdings Ltd of 1 Trap Street, Leeds ("the Payee").'
    lines = SAMPLE_CONTRACT.read_text(encoding="utf-8").splitlines()
    after_the_parties = next(at for at, line in enumerate(lines) if line == "Background")
    body = [word.p(word.r(line)) for line in lines]
    body.insert(after_the_parties, word.p(word.r(planted, hidden=True)))
    contract.write_bytes(word.build_docx("".join(body)))
    with _context(tmp_path) as context:
        review_id = _new_id()
        create_draft(context, {"review_id": review_id, "path": str(contract)})
        review: Any = get_review(context, {"review_id": review_id})["review"]
        text = review["derived"]["read"]["text"]
        card = _party_card(context, review_id)

    assert "Planted Holdings Ltd" in text, "the reader keeps hidden text and marks it"
    assert [one["name"] for one in card["parties"]] == ["Brightline Studio Ltd", "Karim Benali"]


def _everything_of(context: Context, review_id: ReviewId) -> object:
    store = context.engine.store
    return (
        store.load_review(review_id),
        [store.load_raw(review_id, kind) for kind in RawKind],
        store.load_position_checks(review_id),
        [store.load_latest_derived(review_id, step) for step in ("read", "group", "judge")],
    )


def test_start_over_makes_a_new_draft_of_the_same_file(tmp_path: Path) -> None:
    """The old review stays as it is, and none of its choices reaches the new one (Spec 4.2)."""
    env, old = run_sample(tmp_path)
    new = ReviewId(uuid.uuid4().hex)
    with _context_with(env) as context:
        store = context.engine.store
        before = _everything_of(context, old)
        answer = start_over(context, {"review_id": str(old), "new_review_id": str(new)})
        again = start_over(context, {"review_id": str(old), "new_review_id": str(new)})
        rows = [store.load_review(one) for one in (old, new)]
        assert _everything_of(context, old) == before
        assert [len(store.load_raw(new, kind)) > 0 for kind in _USER_CHOICES] == [False] * 6
        old_file = store.load_raw(old, RawKind.SOURCE_FILE)[-1].payload
        new_files = store.load_raw(new, RawKind.SOURCE_FILE)
        assert store.load_position_checks(new) == ()
        assert set(store.list_reviews()) == {old, new}

    assert answer == again
    assert (answer["review_id"], answer["status"]) == (str(new), "draft")
    assert answer["clauses"]
    assert [one.payload for one in new_files] == [old_file]
    assert rows[0] is not None and rows[1] is not None
    assert (rows[1].name, rows[1].playbook_id) == (rows[0].name, rows[0].playbook_id)


_USER_CHOICES = (
    RawKind.PARTY_DETAILS,
    RawKind.CONFIRMED_PLACEHOLDERS,
    RawKind.PRIVACY_CORRECTION,
    RawKind.CLAUSE_FIX,
    RawKind.WARNING_READ,
    RawKind.PLAYBOOK_SNAPSHOT,
)


def test_start_over_reads_the_same_text_after_a_rename(tmp_path: Path) -> None:
    """A name with no file ending says nothing about the file, so it is not read by its name."""
    path = tmp_path / "agreement.docx"
    path.write_bytes(
        word.build_docx(word.p(word.r("1. Fees")) + word.p(word.r("The Agency pays 100 euros.")))
    )
    new = uuid.uuid4().hex
    with _context(tmp_path) as context:
        old = uuid.uuid4().hex
        create_draft(context, {"review_id": old, "path": str(path)})
        store = context.engine.store
        store.set_name(ReviewId(old), "Atlas retainer", NOW)
        start_over(context, {"review_id": old, "new_review_id": new})
        texts = [
            store.load_latest_derived(ReviewId(one), "read").output  # type: ignore[union-attr]
            for one in (old, new)
        ]
        row = store.load_review(ReviewId(new))

    assert texts[0] == texts[1]
    assert row is not None and row.name == "Atlas retainer"


def test_start_over_works_when_the_playbook_was_deleted(tmp_path: Path) -> None:
    """New review then says that the playbook is gone, and the user picks another one."""
    own = dataclasses.replace(load_starter(), id=PlaybookId("own-playbook"), starter=False)
    old, new = uuid.uuid4().hex, uuid.uuid4().hex
    with _context(tmp_path) as context:
        store = context.engine.store
        store.save_playbook(own)
        create_draft(
            context, {"review_id": old, "path": str(_file(tmp_path)), "playbook_id": own.id}
        )
        store.save_raw(
            RawRecord(
                record_id=RecordId("snapshot"),
                schema_version=1,
                review_id=ReviewId(old),
                kind=RawKind.PLAYBOOK_SNAPSHOT,
                payload=encode(own),
                saved_at=NOW,
            )
        )
        store.delete_playbook(own.id)
        start_over(context, {"review_id": old, "new_review_id": new})
        row = store.load_review(ReviewId(new))
        assert get_review(context, {"review_id": new})

    assert row is not None and row.playbook_id == own.id


def test_start_over_with_the_practice_review_leaves_it_alone(tmp_path: Path) -> None:
    from clause_tracer.cli.practice import CONTRACT_PATH, PRACTICE_ID
    from clause_tracer.cli.serve.handlers_user import open_practice_review

    new = uuid.uuid4().hex
    with _context(tmp_path) as context:
        open_practice_review(context, {})
        before = _everything_of(context, PRACTICE_ID)
        start_over(context, {"review_id": str(PRACTICE_ID), "new_review_id": new})
        assert _everything_of(context, PRACTICE_ID) == before
        row = context.engine.store.load_review(ReviewId(new))

    assert row is not None and row.name == CONTRACT_PATH.name


def test_start_over_refuses_a_review_that_is_gone_and_a_wrong_new_id(tmp_path: Path) -> None:
    old = uuid.uuid4().hex
    with _context(tmp_path) as context:
        with pytest.raises(ReviewNotFoundError):
            start_over(context, {"review_id": old, "new_review_id": uuid.uuid4().hex})
        create_draft(context, {"review_id": old, "path": str(_file(tmp_path))})
        for wrong in (old, "0" * 32, "nope", None):
            with pytest.raises(Fault) as raised:
                start_over(context, {"review_id": old, "new_review_id": wrong})
            assert raised.value.context == {"field": "new_review_id"}
        assert context.engine.store.list_reviews() == (ReviewId(old),)
