"""The practice review in the engine: its view, and no AI call ever (S12C-M6-T2)."""

import io
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.practice import PRACTICE_ID
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.rerun import rerun
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.handlers_draft import create_draft
from clause_tracer.cli.serve.handlers_read import list_reviews
from clause_tracer.cli.serve.handlers_run import rerun_review
from clause_tracer.cli.serve.handlers_user import open_practice_review, set_label
from clause_tracer.cli.serve.handlers_view import get_review_view
from clause_tracer.cli.serve.handlers_write import (
    build_report,
    edit_suggestion,
    get_message,
    rewrite_clause,
    rewrite_message,
    use_suggestion,
)
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.serve.wire import Fault
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import AiReply, AiRequest

ID = {"review_id": str(PRACTICE_ID)}
WORDING = "The Developer's liability is capped at the fees paid under this Agreement."


class NoCallClient:
    """An AI service that can be used, and that must get no request."""

    def complete(self, request: AiRequest) -> AiReply:
        raise AssertionError("the practice review asked the AI service")


@contextmanager
def _context_of(env: CliEnv) -> Iterator[Context]:
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        session.engine = engine
        yield Context(engine=engine, env=env, channel=channel, session=session)


@pytest.fixture
def context(tmp_path: Path) -> Iterator[Context]:
    with _context_of(make_env(tmp_path, ai_client=NoCallClient())) as context:
        assert open_practice_review(context, {}) == ID
        yield context


def _view(context: Context) -> Mapping[str, Any]:
    view: Any = get_review_view(context, ID)["view"]
    return dict(view)


def test_the_view_names_the_wrong_label_and_shows_one_banner(context: Context) -> None:
    view = _view(context)

    assert view["practice"] == {"position_id": "10", "should_be": "walk_away"}
    assert view["banner"] == "practice"
    assert view["read_first"] == {
        "hidden_text": False,
        "hidden_count": 0,
        "unloaded_documents": [],
        "unedited_starter": False,
        "read": [],
    }
    assert "10" in view["groups"]["preferred"]


def test_it_is_listed_and_opens_again_with_the_users_work(context: Context) -> None:
    params = {**ID, "position_id": "10", "decision": "changed", "your_label": "walk_away"}
    set_label(context, params)
    assert open_practice_review(context, {}) == ID

    reviews: Any = list_reviews(context, {})["reviews"]
    assert [one["name"] for one in reviews] == ["Practice review"]
    assert _view(context)["checked"] == 1


@pytest.mark.parametrize(
    ("handler", "params"),
    [
        (rerun_review, {"parties": [{"name": "Karim Benali", "address": None, "yours": True}]}),
        (rewrite_clause, {"clause_id": "11.1"}),
        (rewrite_message, {}),
    ],
)
def test_no_request_reaches_the_ai(context: Context, handler: Any, params: Any) -> None:
    with pytest.raises(CommandRefused) as raised:
        handler(context, {**ID, **params})

    assert raised.value.key == "practice_no_ai"


def test_the_command_line_refuses_a_rerun(tmp_path: Path) -> None:
    env = make_env(tmp_path, ai_client=NoCallClient())
    with _context_of(env) as context:
        open_practice_review(context, {})

    with pytest.raises(CommandRefused) as raised:
        rerun(env, review_id=PRACTICE_ID)

    assert raised.value.key == "practice_no_ai"


def test_a_typed_wording_is_saved_without_the_ai(context: Context) -> None:
    params = {**ID, "clause_id": "11.1", "text": WORDING}
    answer: Any = edit_suggestion(context, params)
    use_suggestion(context, {**ID, "clause_id": "11.1"})

    assert answer["suggestion"]["state"] == "not_rechecked"
    assert len(context.engine.store.load_suggestions(PRACTICE_ID)) == 1


def test_the_message_and_the_report_are_made(context: Context, tmp_path: Path) -> None:
    output = tmp_path / "practice.pdf"

    message: Any = get_message(context, ID)["message"]
    build_report(context, {**ID, "output": str(output), "format": "full"})

    assert message["text"]
    assert output.read_bytes().startswith(b"%PDF")


def test_a_draft_cannot_take_its_id(context: Context) -> None:
    with pytest.raises(Fault):
        create_draft(context, {**ID, "text": "1. Pay in 30 days."})
