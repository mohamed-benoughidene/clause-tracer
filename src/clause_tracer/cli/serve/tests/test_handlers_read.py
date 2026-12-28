"""Tests for the read handlers (S12A-M3-T4)."""

import dataclasses
import io
import json
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import Any, cast

import pytest

from clause_tracer.adapters.storage.codec import decode
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.events_out import has_money_key
from clause_tracer.cli.serve.handlers_draft import create_draft
from clause_tracer.cli.serve.handlers_read import (
    get_review,
    list_reviews,
    restore_text,
    unreadable_pages,
)
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, MAX_LINE_BYTES, Fault, encode_line
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.cli.tests.steps_for_tests import NOW, make_row
from clause_tracer.core import (
    Document,
    Glyph,
    InputWarning,
    PageBox,
    ReviewNotFoundError,
    ReviewStatus,
    SentTextRecord,
    Span,
    days_in_force,
    due_at,
)
from clause_tracer.ingest import read_pasted_text
from clause_tracer.ingest.limits import MAX_WORDS

SAMPLE_PDF = Path(__file__).resolve().parents[3] / "ingest" / "samples" / "developer-agreement.pdf"


@contextmanager
def _context(env: CliEnv) -> Iterator[Context]:
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session)


def _engine_context(tmp_path: Path) -> AbstractContextManager[Context]:
    return _context(make_env(tmp_path))


def test_list_is_empty_for_a_new_store(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        assert list_reviews(context, {}) == {"reviews": []}


def test_list_is_sorted_newest_change_first(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        older = dataclasses.replace(
            make_row("a" * 32, name="Older"),
            last_change=NOW,
        )
        newer = dataclasses.replace(
            make_row("b" * 32, name="Newer"),
            last_change=NOW.replace(day=NOW.day + 1),
        )
        context.engine.store.create_review(older)
        context.engine.store.create_review(newer)

        reviews = cast("list[dict[str, object]]", list_reviews(context, {})["reviews"])

    assert [entry["name"] for entry in reviews] == ["Newer", "Older"]


def test_list_entry_has_the_auto_delete_date(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        row = make_row("a" * 32)
        context.engine.store.create_review(row)
        now = context.env.clock.now()
        policy = context.engine.store.load_auto_delete_policy()
        assert policy is not None
        expected = due_at(row.last_change, days_in_force(policy, now))
        entries = cast("list[dict[str, object]]", list_reviews(context, {})["reviews"])
        entry = entries[0]

    assert entry["auto_delete_at"] == expected.isoformat()


def test_running_review_has_no_auto_delete_date(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        row = make_row("a" * 32)
        context.engine.store.create_review(row)
        context.engine.store.set_status(
            row.review_id, ReviewStatus.RUNNING, context.env.clock.now()
        )
        entries = cast("list[dict[str, object]]", list_reviews(context, {})["reviews"])
        entry = entries[0]

    assert entry["auto_delete_at"] is None


def _five_letters(undecodable: tuple[Span, ...], *warned: int) -> Document:
    """Two letters on page 1, a line break, and two letters on page 2."""
    boxes = [PageBox(page=page, x0=0.0, top=0.0, x1=1.0, bottom=1.0) for page in (1, 1, 2, 2)]
    return dataclasses.replace(
        read_pasted_text("ab\ncd"),
        char_map=(0, 1, None, 2, 3),
        glyphs=tuple(Glyph(page=box.page, box=box) for box in boxes),
        undecodable=undecodable,
        warnings=tuple(InputWarning(code="undecodable_page", page=page) for page in warned),
    )


@pytest.mark.parametrize(
    ("spans", "warned", "pages"),
    [
        ([], [], ()),
        ([(3, 4)], [], (2,)),
        ([(3, 4)], [2], (2,)),
        ([(0, 1), (4, 5)], [2], (1, 2)),
        ([(2, 3)], [], (1,)),
    ],
)
def test_every_page_with_an_unreadable_letter_is_named(
    spans: list[tuple[int, int]], warned: list[int], pages: tuple[int, ...]
) -> None:
    undecodable = tuple(Span(start=start, end=end) for start, end in spans)
    assert unreadable_pages(_five_letters(undecodable, *warned)) == pages


def test_get_review_names_the_unreadable_pages(tmp_path: Path) -> None:
    document = _five_letters((Span(start=3, end=4),))
    env = dataclasses.replace(make_env(tmp_path), reader=lambda data, *, name: document)
    path = tmp_path / "contract.txt"
    path.write_text("any", encoding="utf-8")
    with _context(env) as context:
        create_draft(context, {"review_id": "a" * 32, "path": str(path)})
        review = cast("dict[str, object]", get_review(context, {"review_id": "a" * 32})["review"])

    assert review["unreadable_pages"] == [2]


def test_get_review_of_a_ready_review_has_every_step(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with _context(env) as context:
        review = get_review(context, {"review_id": str(review_id)})["review"]

    assert set(review["derived"]) == {  # type: ignore[index]
        "read",
        "split",
        "links",
        "find",
        "group",
        "anonymise",
        "sent_text",
        "match",
        "extract",
        "judge",
        "text",
        "types",
    }


def test_get_review_sends_only_what_the_pages_read(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with _context(env) as context:
        store = context.engine.store
        stored = {
            step: json.loads(record.output)
            for step in ("read", "split", "group")
            if (record := store.load_latest_derived(review_id, step)) is not None
        }
        review = cast(
            "dict[str, Any]", get_review(context, {"review_id": str(review_id)})["review"]
        )

    derived = review["derived"]
    for name in ("glyphs", "char_map"):
        assert name in stored["read"], "the stored shape changed"
        del stored["read"][name]
    for clause in stored["split"]:
        del clause["sentences"]
    assert {step: derived[step] for step in stored} == stored
    # A page reads of the other steps only that they are finished.
    assert all(output == {} for step, output in derived.items() if step not in stored)


@pytest.mark.parametrize("kind", ["sample pdf", "near the word limit"])
def test_get_review_of_a_large_file_fits_one_message(tmp_path: Path, kind: str) -> None:
    """ux-copy 4.3: a file of up to 50,000 words is read, so its answer must fit (S12D-M4-T7)."""
    path = SAMPLE_PDF
    if kind == "near the word limit":
        clause = "The parties will keep a “written record” of each meeting about the Services."
        lines = [
            f"{section}.{part} {clause} {clause}"
            for section in range(1, 219)
            for part in range(1, 9)
        ]
        path = tmp_path / "long.txt"
        path.write_text("\n".join(lines), encoding="utf-8")
        assert 45_000 < len(path.read_text(encoding="utf-8").split()) <= MAX_WORDS
    review_id = "a" * 32
    with _engine_context(tmp_path) as context:
        create_draft(context, {"review_id": review_id, "path": str(path)})
        result = get_review(context, {"review_id": review_id})

    line = encode_line({"type": "response", "id": "r1", "result": result})
    assert len(line) < MAX_LINE_BYTES


def test_get_review_has_no_money_key_and_no_record(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with _context(env) as context:
        result = get_review(context, {"review_id": str(review_id)})

    assert not has_money_key(result)
    assert "records" not in result["review"]  # type: ignore[operator]


def test_get_review_missing_is_review_not_found(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context, pytest.raises(ReviewNotFoundError):
        get_review(context, {"review_id": "a" * 32})


def test_restore_text_puts_names_back(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    with _context(env) as context:
        record = context.engine.store.load_latest_derived(review_id, "sent_text")
        assert record is not None
        sent = decode(record.output, SentTextRecord, part="derived")
        restored = restore_text(context, {"review_id": str(review_id), "texts": [sent.text]})

    assert "Karim Benali" in restored["texts"][0]  # type: ignore[index]


def test_restore_text_without_a_confirmed_list_returns_the_texts(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        context.engine.store.create_review(make_row("a" * 32))
        result = restore_text(context, {"review_id": "a" * 32, "texts": ["Person 1"]})

    assert result == {"texts": ["Person 1"]}


def test_restore_text_too_many_texts(tmp_path: Path) -> None:
    with _engine_context(tmp_path) as context:
        context.engine.store.create_review(make_row("a" * 32))
        with pytest.raises(Fault) as raised:
            restore_text(context, {"review_id": "a" * 32, "texts": ["x"] * 201})

    assert raised.value.code == FRAMING_BAD_PARAMS
