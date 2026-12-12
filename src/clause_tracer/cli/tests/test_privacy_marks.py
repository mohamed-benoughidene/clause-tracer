"""The unticked rows and the doubts of the privacy list (S9-M1-T11)."""

import io
from pathlib import Path
from typing import cast

import pytest

from clause_tracer.cli.commands import (
    ListChange,
    _doubt_lines,
    privacy,
    privacy_items,
    review,
)
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import (
    Clause,
    ClauseId,
    CorrectionAction,
    Doubt,
    DoubtCode,
    PlaceholderEntity,
    PlaceholderKind,
    ReviewId,
    Span,
)
from clause_tracer.ingest import read_file

CONTRACT = "Acme Ltd and Beta Corp signed.\nThe fee is due in 30 days.\n"


def _stdout(env: CliEnv) -> str:
    return cast(io.StringIO, env.stdout).getvalue()


def _reviewed(tmp_path: Path) -> tuple[CliEnv, ReviewId]:
    source = tmp_path / "case.txt"
    source.write_text(CONTRACT, encoding="utf-8")
    env = make_env(tmp_path)
    review(env, input_path=source, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
    return env, review_id


def _untick(row: int) -> ListChange:
    return ListChange(action=CorrectionAction.KEEP, kind=None, rows=(row,), name=None)


def _clause(text: str) -> Clause:
    return Clause(
        id=ClauseId("c1"),
        number=None,
        heading=None,
        level=1,
        parent_id=None,
        span=Span(start=0, end=len(text)),
        numbering_source="none",
        sentences=(),
    )


def _entity(*spans: Span) -> PlaceholderEntity:
    return PlaceholderEntity(
        id="company-1",
        kind=PlaceholderKind.COMPANY,
        number=1,
        spans=spans or (Span(start=0, end=8),),
    )


def test_a_kept_row_is_listed_and_numbered(tmp_path: Path) -> None:
    env, review_id = _reviewed(tmp_path)
    privacy(env, review_id=review_id, confirm=False, change=_untick(1))
    privacy(env, review_id=review_id, confirm=False, change=_untick(1))
    text = _stdout(env)
    assert "Unticked by you, so not replaced:" in text
    assert "Unticked 1: Acme Ltd" in text
    assert "Unticked 2: Beta Corp" in text


ROW_CASES = (
    (DoubtCode.SHORT_NAME, "ends in a word of one or two letters"),
    (DoubtCode.NEAR_DUPLICATE, "spelled almost the same"),
    (DoubtCode.TWO_KINDS, "listed as another kind"),
)
PLACE_CASES = (
    (DoubtCode.SKIPPED_COMMON, "is also an ordinary word"),
    (DoubtCode.NO_CUE_RUN, "may be a name"),
)


@pytest.mark.parametrize(("code", "fragment"), ROW_CASES)
def test_each_row_code_prints_its_line(code: DoubtCode, fragment: str) -> None:
    text = "Acme Ltd paid."
    doubt = Doubt(span=Span(start=0, end=8), code=code)
    lines = _doubt_lines(True, text, (_entity(),), (doubt,), ())
    assert len(lines) == 1
    assert lines[0].startswith("Item 1:")
    assert fragment in lines[0]


@pytest.mark.parametrize(("code", "fragment"), PLACE_CASES)
def test_each_place_code_prints_its_line(code: DoubtCode, fragment: str) -> None:
    text = "Zebulon Quillfeather paid."
    doubt = Doubt(span=Span(start=0, end=20), code=code)
    lines = _doubt_lines(True, text, (), (doubt,), (_clause(text),))
    assert len(lines) == 1
    assert lines[0].startswith("Clause c1:")
    assert "Zebulon Quillfeather" in lines[0]
    assert fragment in lines[0]


def test_one_line_for_each_row_and_code() -> None:
    text = "Acme Ltd paid."
    doubts = (
        Doubt(span=Span(start=0, end=4), code=DoubtCode.SHORT_NAME),
        Doubt(span=Span(start=5, end=8), code=DoubtCode.SHORT_NAME),
    )
    assert (
        len(
            _doubt_lines(
                True,
                text,
                (_entity(Span(start=0, end=4), Span(start=5, end=8)),),
                doubts,
                (),
            )
        )
        == 1
    )


def test_no_name_is_printed_off_a_terminal() -> None:
    text = "Zebulon Quillfeather paid."
    doubt = Doubt(span=Span(start=0, end=20), code=DoubtCode.NO_CUE_RUN)
    lines = _doubt_lines(False, text, (), (doubt,), (_clause(text),))
    assert len(lines) == 1
    assert "Zebulon Quillfeather" not in lines[0]
    assert "Clause c1:" in lines[0]
    assert "shown only on the screen" in lines[0]


def test_a_doubt_outside_every_clause_uses_the_top_line() -> None:
    text = "Zebulon Quillfeather paid."
    doubt = Doubt(span=Span(start=0, end=20), code=DoubtCode.NO_CUE_RUN)
    lines = _doubt_lines(True, text, (), (doubt,), ())
    assert lines[0].startswith("Outside the clauses:")
    hidden = _doubt_lines(False, text, (), (doubt,), ())
    assert hidden[0].startswith("Outside the clauses:")
    assert "Zebulon Quillfeather" not in hidden[0]


def test_item_holds_the_first_doubt_on_its_spans() -> None:
    document = read_file(b"Signed by Sarah Ng.\n", name="case.txt")
    entity = PlaceholderEntity(
        id="person-1",
        kind=PlaceholderKind.PERSON,
        number=1,
        spans=(Span(start=10, end=18),),
    )
    first = Doubt(span=Span(start=10, end=15), code=DoubtCode.SHORT_NAME)
    second = Doubt(span=Span(start=15, end=18), code=DoubtCode.NEAR_DUPLICATE)
    items = privacy_items(document, (entity,), (first, second))
    assert items[0].doubt == first


def test_a_list_with_no_kept_row_and_no_doubt_prints_as_before(tmp_path: Path) -> None:
    source = tmp_path / "plain.txt"
    source.write_text("Signed by Sarah Jones.\n", encoding="utf-8")
    env = make_env(tmp_path)
    review(env, input_path=source, playbook_path=None)
    with open_engine(env) as engine:
        review_id = engine.store.list_reviews()[0]
    assert privacy(env, review_id=review_id, confirm=False) is ExitCode.OK
    text = _stdout(env)
    assert "Unticked by you" not in text
    assert "Check these." not in text
