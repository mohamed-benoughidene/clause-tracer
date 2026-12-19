"""Tests for the writing handlers: clause rewrite and suggestion discard (S12A-M4-T3)."""

import dataclasses
import io
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import pytest

from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.rewrite import NotAllowed, NotRewritable
from clause_tracer.cli.serve import handlers_write
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ReviewRunning
from clause_tracer.cli.serve.handlers_write import discard_suggestion, rewrite_clause
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.core import (
    AiReply,
    CallInputs,
    FakePiiDetector,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    ReviewCancelled,
    ReviewId,
    ReviewStatus,
    Span,
    Usage,
)

REPLY = '{"edits":[{"old":"reasonable expenses","new":"costs it approved"}]}'
CLAUSE = "5.5"
PARTY = "Zebulon Quillfeather"


def _with_writing_inputs(env: CliEnv) -> CliEnv:
    return dataclasses.replace(
        env,
        input_classes={
            **env.input_classes,
            "rewrite": CallInputs,
            "message_rewrite": CallInputs,
        },
    )


@contextmanager
def _ready(
    tmp_path: Path, *, replies: dict[str, list[str]] | None = None
) -> Iterator[tuple[Context, ReviewId, ScriptedAi]]:
    env, review_id = run_sample(tmp_path)
    ai = ScriptedAi(replies or {"rewrite": [REPLY]})
    env = _with_writing_inputs(dataclasses.replace(env, ai_client=ai))
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session), review_id, ai


def test_rewrite_without_a_client_is_sending_closed(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    env = _with_writing_inputs(dataclasses.replace(env, ai_client=None))
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        context = Context(
            engine=engine,
            env=env,
            channel=channel,
            session=Session(env=env, channel=channel, methods={}),
        )
        with pytest.raises(CommandRefused) as raised:
            rewrite_clause(
                context, {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Go."}
            )

    assert raised.value.key == "sending_closed"


def test_rewrite_saves_a_suggestion(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        result = rewrite_clause(
            context,
            {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Make it shorter."},
        )
        saved = context.engine.store.load_suggestions(review_id)

    assert result["result"] == "saved"
    assert len(saved) == 1


def test_rewrite_of_a_hidden_text_clause_is_not_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        handlers_write,
        "rewrite_with_ai",
        lambda **_kwargs: NotAllowed(reason=NotRewritable.HIDDEN_TEXT),
    )
    with _ready(tmp_path) as (context, review_id, _ai):
        result = rewrite_clause(
            context,
            {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Make it shorter."},
        )

    assert result == {"result": "not_allowed", "reason": "hidden_text"}


def test_rewrite_of_an_unknown_clause_is_not_allowed(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        result = rewrite_clause(
            context,
            {"review_id": str(review_id), "clause_id": "no-such-clause", "instruction": "Go."},
        )

    assert result == {"result": "not_allowed", "reason": "clause_not_found"}


def test_rewrite_while_a_run_goes_on_is_review_running(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        context.engine.store.set_status(review_id, ReviewStatus.RUNNING, context.env.clock.now())
        with pytest.raises(ReviewRunning):
            rewrite_clause(
                context,
                {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Go."},
            )


def test_new_item_gives_needs_confirmation_and_saves_nothing(tmp_path: Path) -> None:
    instruction = "Ask Zorblax."
    start = instruction.index("Zorblax")
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len("Zorblax")),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    with _ready(tmp_path) as (context, review_id, _ai):
        context = dataclasses.replace(
            context,
            env=dataclasses.replace(
                context.env, detector=FakePiiDetector({instruction: (planted,)})
            ),
        )
        result = rewrite_clause(
            context,
            {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": instruction},
        )
        saved = context.engine.store.load_suggestions(review_id)

    assert result == {"result": "needs_confirmation", "count": 1}
    assert saved == ()


def test_discard_removes_the_suggestion(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        rewrite_clause(
            context,
            {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Make it shorter."},
        )
        discard_suggestion(context, {"review_id": str(review_id), "clause_id": CLAUSE})
        saved = context.engine.store.load_suggestions(review_id)

    assert saved == ()


def test_discard_twice_succeeds(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        discard_suggestion(context, {"review_id": str(review_id), "clause_id": CLAUSE})
        discard_suggestion(context, {"review_id": str(review_id), "clause_id": CLAUSE})


def test_rewrite_request_holds_no_real_name(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, ai):
        rewrite_clause(
            context,
            {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Make it shorter."},
        )

    texts = [message.text for request in ai.requests for message in request.messages]
    assert ai.requests
    assert all(PARTY not in text for text in texts)


class _WaitingClient:
    """A client that waits until the request's cancel flag is set, then gives no edit."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self.called = threading.Event()

    def complete(self, request: object) -> AiReply:
        self.called.set()
        while self._session.request_flag is None or not self._session.request_flag():
            time.sleep(0.01)
        return AiReply(
            raw_body=b'{"edits":[{"old":"not in the text at all","new":"x"}]}',
            text='{"edits":[{"old":"not in the text at all","new":"x"}]}',
            model_used="scripted",
            provider_used="scripted",
            usage=Usage(
                input_tokens=0,
                cached_input_tokens=0,
                output_tokens=0,
                cost_usd=Decimal(0),
            ),
            generation_id="scripted",
        )


def test_cancel_during_a_rewrite_stops_it(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    channel = Channel(io.BytesIO())
    session = Session(env=env, channel=channel, methods={})
    client = _WaitingClient(session)
    env = _with_writing_inputs(dataclasses.replace(env, ai_client=client))
    session.env = env
    with open_engine(env) as engine:
        context = Context(engine=engine, env=env, channel=channel, session=session)

        def cancel_it() -> None:
            assert client.called.wait(10)
            session.cancel({"review_id": str(review_id)})

        canceller = threading.Thread(target=cancel_it)
        canceller.start()
        with pytest.raises(ReviewCancelled):
            rewrite_clause(
                context,
                {
                    "review_id": str(review_id),
                    "clause_id": CLAUSE,
                    "instruction": "Make it shorter.",
                },
            )
        canceller.join(10)
        saved = engine.store.load_suggestions(review_id)

    assert saved == ()
