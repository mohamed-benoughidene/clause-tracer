"""Tests for the view handler (S12B-M5-T0)."""

import dataclasses
import io
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

import pytest

from clause_tracer.adapters.storage.codec import decode, encode
from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ServeRefusal
from clause_tracer.cli.serve.events_out import has_money_key
from clause_tracer.cli.serve.handlers_user import set_label, set_note
from clause_tracer.cli.serve.handlers_view import get_review_view
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.cli.tests.steps_for_tests import make_row
from clause_tracer.cli.tests.test_rerun import _ready_review
from clause_tracer.core import (
    Answer,
    Clause,
    ClauseId,
    DerivedRecord,
    Document,
    ExtractionOutcome,
    HiddenReason,
    HiddenText,
    LinkMap,
    OutsideDocument,
    Playbook,
    PrivacyMode,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewStatus,
    Span,
    canonical_json_bytes,
    request_sha256,
)


@contextmanager
def _view(tmp_path: Path) -> Iterator[tuple[Context, ReviewId]]:
    env, review_id = run_sample(tmp_path)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session), review_id


def _get(context: Context, review_id: ReviewId) -> dict[str, object]:
    return cast(
        "dict[str, object]", get_review_view(context, {"review_id": str(review_id)})["view"]
    )


def _positions(view: dict[str, object]) -> list[dict[str, object]]:
    return cast("list[dict[str, object]]", view["positions"])


def _save(context: Context, review_id: ReviewId, step: str, shape: object) -> None:
    context.engine.store.save_derived(
        DerivedRecord(
            record_id=new_record_id(),
            schema_version=1,
            review_id=review_id,
            step=step,
            step_version=1,
            cache_key=f"test-{step}",
            output=encode(shape),
            finished_at=context.env.clock.now(),
        )
    )


def test_view_has_every_key(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    assert set(view) == {
        "positions",
        "groups",
        "counts",
        "checked",
        "total",
        "unsure_heavy",
        "law_line",
        "not_covered",
        "not_covered_read",
        "missing",
        "new_clauses",
        "read_first",
        "banner",
        "practice",
        "labels_digest",
        "private_modes",
    }


def _sent_call_copy(context: Context, review_id: ReviewId, *, step: str, mode: PrivacyMode) -> None:
    """Save one more copy of a sent call, under `step`, sent in `mode`."""

    record = context.engine.store.load_records(review_id)[0]
    request = dataclasses.replace(record.request, privacy_mode=mode)
    context.engine.store.save_record(
        dataclasses.replace(
            record,
            record_id=new_record_id(),
            step=step,
            request=request,
            request_sha256=request_sha256(request),
        )
    )


def test_private_modes_are_on_for_a_run_in_private_mode(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        modes = cast("dict[str, str]", _get(context, review_id)["private_modes"])

    assert modes
    assert set(modes.values()) == {"on"}


def test_a_step_with_a_call_sent_off_shows_off(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        before = cast("dict[str, str]", _get(context, review_id)["private_modes"])
        step = sorted(before)[0]
        _sent_call_copy(context, review_id, step=step, mode=PrivacyMode.OFF)
        after = cast("dict[str, str]", _get(context, review_id)["private_modes"])

    assert after[step] == "off"
    assert {name: mode for name, mode in after.items() if name != step} == {
        name: mode for name, mode in before.items() if name != step
    }


def test_a_rewrite_call_is_not_a_step_of_the_review(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        before = cast("dict[str, str]", _get(context, review_id)["private_modes"])
        step = sorted(before)[0]
        _sent_call_copy(context, review_id, step=f"recheck_{step}", mode=PrivacyMode.OFF)
        after = cast("dict[str, str]", _get(context, review_id)["private_modes"])

    assert after == before


def test_positions_are_in_playbook_order(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)
        snapshot = context.engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)

    playbook = decode(snapshot[-1].payload, Playbook, part="playbook_snapshot")
    assert [one["position_id"] for one in _positions(view)] == [
        str(position.id) for position in playbook.positions
    ]


def test_groups_hold_every_position_once(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    groups = cast("dict[str, list[str]]", view["groups"])
    every = [position for ids in groups.values() for position in ids]
    assert sorted(every) == sorted(str(one["position_id"]) for one in _positions(view))
    assert len(every) == len(set(every))


def test_counts_match_groups(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    groups = cast("dict[str, list[str]]", view["groups"])
    assert view["counts"] == {name: len(ids) for name, ids in groups.items()}


def test_unsure_heavy_is_more_than_half(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    counts = cast("dict[str, int]", view["counts"])
    assert view["unsure_heavy"] == (counts["unsure"] * 2 > cast("int", view["total"]))


def test_labels_equal_label_all(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)
        record = context.engine.store.load_raw(review_id, RawKind.PLAYBOOK_SNAPSHOT)

    assert all(
        one["level"] in {"walk_away", "unsure", "acceptable", "preferred"}
        for one in _positions(view)
    )
    playbook = decode(record[-1].payload, Playbook, part="playbook_snapshot")
    assert [one["topic"] for one in _positions(view)] == [p.topic for p in playbook.positions]


def test_pencilled_only_for_ai_labels(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    for one in _positions(view):
        assert one["pencilled"] == (one["written_by"] == "ai")


def test_check_is_null_until_a_label_is_set(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    assert all(one["check"] is None for one in _positions(view))


def test_check_holds_the_note(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        position_id = _positions(_get(context, review_id))[0]["position_id"]
        set_label(
            context,
            {
                "review_id": str(review_id),
                "position_id": position_id,
                "decision": "looks_right",
            },
        )
        set_note(
            context,
            {"review_id": str(review_id), "position_id": position_id, "note": "Read again"},
        )
        view = _get(context, review_id)

    check = next(one["check"] for one in _positions(view) if one["position_id"] == position_id)
    assert check == {"decision": "looks_right", "your_label": None, "note": "Read again"}


def test_law_line_is_written_by_code(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    line = cast("dict[str, object]", view["law_line"])
    assert line["written_by"] == "code"
    assert isinstance(line["text"], str) and line["text"]


def test_law_line_names_two_places(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        record = context.engine.store.load_latest_derived(review_id, "extract")
        assert record is not None
        extraction = decode(record.output, ExtractionOutcome, part="derived")
        first = extraction.governing_laws[0]
        second = dataclasses.replace(first, place="France")
        _save(
            context,
            review_id,
            "extract",
            dataclasses.replace(extraction, governing_laws=(first, second)),
        )
        view = _get(context, review_id)

    text = cast("dict[str, object]", view["law_line"])["text"]
    assert isinstance(text, str)
    assert "England and Wales" in text and "France" in text


def test_not_covered_first_line_is_cut_at_a_space(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)
        read = context.engine.store.load_latest_derived(review_id, "read")
        assert read is not None
        document = decode(read.output, Document, part="derived")
        stored_split = context.engine.store.load_latest_derived(review_id, "split")
        assert stored_split is not None
        split = decode(stored_split.output, tuple[Clause, ...], part="derived")

    clause_by_id = {clause.id: clause for clause in split}
    items = cast("list[dict[str, object]]", view["not_covered"])
    assert items
    first = items[0]
    clause = clause_by_id[ClauseId(str(first["clause_id"]))]
    text = document.text[clause.span.start : clause.span.end]
    line = cast("str", first["first_line"])
    assert text.startswith(line)
    assert len(line) <= 80
    assert not line.endswith(" ")


def test_missing_lists_nothing_found_positions(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    missing = cast("list[dict[str, object]]", view["missing"])
    assert missing
    for one in missing:
        assert set(one) == {"position_id", "topic", "searches"}
        assert isinstance(one["searches"], list)


def test_read_first_hidden_text(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        read = context.engine.store.load_latest_derived(review_id, "read")
        assert read is not None
        document = decode(read.output, Document, part="derived")
        hidden = dataclasses.replace(
            document,
            hidden=(
                HiddenText(span=Span(start=0, end=1), reason=HiddenReason.INVISIBLE_TEXT, boxes=()),
            ),
        )
        _save(context, review_id, "read", hidden)
        view = _get(context, review_id)

    read_first = cast("dict[str, object]", view["read_first"])
    assert read_first["hidden_text"] is True


def test_read_first_keeps_the_unloaded_document_beside_a_firm_label(tmp_path: Path) -> None:
    # S10B-M1-T7: the banner lists the document whatever the label level is.
    with _view(tmp_path) as (context, review_id):
        links = context.engine.store.load_latest_derived(review_id, "links")
        assert links is not None
        link_map = decode(links.output, LinkMap, part="derived")
        outside = OutsideDocument(name="Master Agreement", evidence=Span(start=0, end=1))
        _save(
            context,
            review_id,
            "links",
            dataclasses.replace(link_map, outside_documents=(outside,)),
        )
        view = _get(context, review_id)

    read_first = cast("dict[str, object]", view["read_first"])
    levels = {one["level"] for one in _positions(view)}
    assert read_first["unloaded_documents"] == ["Master Agreement"]
    assert levels & {"preferred", "acceptable"}


def test_a_conditional_yes_shows_its_condition_in_the_view(tmp_path: Path) -> None:
    # S10B-M1-T5 (owner item 2): the condition span joins the position's evidence.
    with _view(tmp_path) as (context, review_id):
        before = _positions(_get(context, review_id))
        yes_no = next(one for one in before if one["type"] == "yes_no" and one["evidence"])
        extract = context.engine.store.load_latest_derived(review_id, "extract")
        assert extract is not None
        outcome = decode(extract.output, ExtractionOutcome, part="derived")
        target = next(
            value
            for value in outcome.values
            if str(value.position_id) == yes_no["position_id"] and value.evidence is not None
        )
        assert target.evidence is not None
        quote_end = target.evidence.quote.end
        condition = Span(start=quote_end, end=quote_end + 5)
        changed = tuple(
            dataclasses.replace(value, answer=Answer.CONDITIONAL_YES, condition=condition)
            if value is target
            else value
            for value in outcome.values
        )
        _save(context, review_id, "extract", dataclasses.replace(outcome, values=changed))
        after = _positions(_get(context, review_id))

    shown = next(one for one in after if one["position_id"] == yes_no["position_id"])
    spans = [
        (item["start"], item["end"]) for item in cast("list[dict[str, object]]", shown["evidence"])
    ]
    assert (condition.start, condition.end) in spans
    assert (
        len(cast("list[object]", shown["evidence"]))
        == len(cast("list[object]", yes_no["evidence"])) + 1
    )


def test_view_of_a_running_review_is_not_ready_to_check(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, _review_id):
        context.engine.store.create_review(make_row("a" * 32))
        context.engine.store.set_status(
            ReviewId("a" * 32), ReviewStatus.RUNNING, context.env.clock.now()
        )
        with pytest.raises(ServeRefusal) as raised:
            get_review_view(context, {"review_id": "a" * 32})

    assert raised.value.code == "not_ready_to_check"


def test_view_has_no_money_key(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        result = get_review_view(context, {"review_id": str(review_id)})

    assert not has_money_key(result)


def test_view_is_the_same_twice(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        first = canonical_json_bytes(get_review_view(context, {"review_id": str(review_id)}))
        second = canonical_json_bytes(get_review_view(context, {"review_id": str(review_id)}))

    assert json.loads(first) == json.loads(second)


def test_banner_is_playbook_changed_when_the_stored_playbook_differs(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        row = context.engine.store.load_review(review_id)
        assert row is not None
        playbook = context.engine.store.load_playbook(row.playbook_id)
        assert playbook is not None
        context.engine.store.save_raw(
            RawRecord(
                record_id=new_record_id(),
                schema_version=1,
                review_id=review_id,
                kind=RawKind.PLAYBOOK_SNAPSHOT,
                payload=encode(dataclasses.replace(playbook, name="Edited")),
                saved_at=context.env.clock.now(),
            )
        )
        view = _get(context, review_id)

    assert view["banner"] == "playbook_changed"


def test_a_changed_why_note_gives_no_banner(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        row = context.engine.store.load_review(review_id)
        assert row is not None
        playbook = context.engine.store.load_playbook(row.playbook_id)
        assert playbook is not None
        first = dataclasses.replace(playbook.positions[0], why_note="Another reason")
        noted = dataclasses.replace(playbook, positions=(first, *playbook.positions[1:]))
        context.engine.store.save_raw(
            RawRecord(
                record_id=new_record_id(),
                schema_version=1,
                review_id=review_id,
                kind=RawKind.PLAYBOOK_SNAPSHOT,
                payload=encode(noted),
                saved_at=context.env.clock.now(),
            )
        )
        view = _get(context, review_id)

    assert view["banner"] is None


def test_banner_is_null_when_they_match(tmp_path: Path) -> None:
    with _view(tmp_path) as (context, review_id):
        view = _get(context, review_id)

    assert view["banner"] is None


def test_a_deleted_playbook_gives_the_banner_not_a_refusal(tmp_path: Path) -> None:
    env, review_id = _ready_review(tmp_path)
    with open_engine(env) as engine:
        row = engine.store.load_review(review_id)
        assert row is not None
        engine.store.delete_playbook(row.playbook_id)
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        context = Context(engine=engine, env=env, channel=channel, session=session)
        view = _get(context, review_id)

    assert view["banner"] == "playbook_changed"
