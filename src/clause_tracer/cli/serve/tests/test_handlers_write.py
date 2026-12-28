"""Tests for the writing handlers: clause rewrite and suggestion discard (S12A-M4-T3)."""

import contextlib
import dataclasses
import io
import json
import threading
import time
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.commands import save_parties
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.rewrite import NotAllowed, NotRewritable
from clause_tracer.cli.serve import handlers_write
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ReviewRunning, ServeRefusal
from clause_tracer.cli.serve.handlers_read import restore_text
from clause_tracer.cli.serve.handlers_write import (
    build_message,
    build_report,
    discard_suggestion,
    edit_message,
    edit_suggestion,
    get_message,
    rewrite_clause,
    rewrite_message,
    use_suggestion,
)
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.serve.wire import FRAMING_BAD_PARAMS, Fault
from clause_tracer.cli.tests.sample_review_for_tests import run_sample
from clause_tracer.core import (
    AiReply,
    AiRequest,
    FakePiiDetector,
    ModelServiceError,
    NetworkUnavailableError,
    Party,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    PrivacyMode,
    RateLimitedError,
    ReviewCancelled,
    ReviewId,
    ReviewRow,
    ReviewStatus,
    Span,
    Suggestion,
    Usage,
    Wording,
    WrittenBy,
)

REPLY = '{"edits":[{"old":"reasonable expenses","new":"costs it approved"}]}'
CLAUSE = "5.5"
PARTY = "Zebulon Quillfeather"
KNOWN_NAME = "Karim Benali"


@contextmanager
def _ready(
    tmp_path: Path, *, replies: dict[str, list[str]] | None = None
) -> Iterator[tuple[Context, ReviewId, ScriptedAi]]:
    env, review_id = run_sample(tmp_path)
    ai = ScriptedAi(replies or {"rewrite": [REPLY]})
    env = dataclasses.replace(env, ai_client=ai)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session), review_id, ai


def test_rewrite_without_a_client_is_no_key(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    env = dataclasses.replace(env, ai_client=None)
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

    assert raised.value.key == "no_key"


def _clause(review_id: ReviewId, **more: object) -> dict[str, object]:
    return {"review_id": str(review_id), "clause_id": CLAUSE, **more}


def _saved(context: Context, review_id: ReviewId) -> tuple[Suggestion, ...]:
    return context.engine.store.load_suggestions(review_id)


def _with_name(context: Context, text: str, name: str) -> Context:
    """The context with a detector that finds `name` in `text`, and nothing else."""

    start = text.index(name)
    planted = PiiSuggestion(
        span=Span(start=start, end=start + len(name)),
        kind=PlaceholderKind.PERSON,
        source=PiiSource.NER,
    )
    detector = FakePiiDetector({text: (planted,)})
    return dataclasses.replace(context, env=dataclasses.replace(context.env, detector=detector))


def test_a_rewrite_is_saved_only_once_it_is_used(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        result = rewrite_clause(context, _clause(review_id, instruction="Make it shorter."))
        before = _saved(context, review_id)
        used = use_suggestion(context, _clause(review_id))
        after = _saved(context, review_id)
        with pytest.raises(ServeRefusal) as raised:
            use_suggestion(context, _clause(review_id))

    assert result["result"] == "rewritten"
    assert before == ()
    assert len(after) == 1
    assert used["suggestion"]["after"] == result["suggestion"]["after"]  # type: ignore[index]
    assert raised.value.code == "suggestion_gone"


def test_a_second_rewrite_leaves_the_saved_suggestion_as_it_was(tmp_path: Path) -> None:
    with _ready(tmp_path, replies={"rewrite": [REPLY, REPLY]}) as (context, review_id, _ai):
        edit_suggestion(context, _clause(review_id, text="No costs are due."))
        use_suggestion(context, _clause(review_id))
        before = _saved(context, review_id)
        rewrite_clause(context, _clause(review_id, instruction="Make it shorter."))
        after = _saved(context, review_id)

    assert before == after


def test_a_typed_wording_is_the_users_and_holds_placeholders(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        text = f"{KNOWN_NAME} pays no costs."
        result: Any = edit_suggestion(context, _clause(review_id, text=text))

    assert result["suggestion"]["after"]["written_by"] == "user"
    assert KNOWN_NAME not in result["suggestion"]["after"]["text"]
    assert result["new_items"] == []


def test_a_typed_wording_gets_the_number_of_its_clause_back(tmp_path: Path) -> None:
    text = "The Agency repays costs it approved."
    with _ready(tmp_path) as (context, review_id, _ai):
        bare: Any = edit_suggestion(context, _clause(review_id, text=text))
        numbered: Any = edit_suggestion(context, _clause(review_id, text=f"5.5 {text}"))

    assert bare["suggestion"]["after"]["text"] == f"5.5 {text}\n"
    assert numbered["suggestion"]["after"] == bare["suggestion"]["after"]
    assert bare["suggestion"]["flags"] == []


def test_a_failed_call_keeps_the_typed_wording(tmp_path: Path) -> None:
    class _Down:
        def complete(self, request: AiRequest) -> AiReply:
            raise NetworkUnavailableError({})

    text = "Invoices will be paid within 15 days of the invoice date."
    with _ready(tmp_path) as (context, review_id, _ai):
        deps = dataclasses.replace(context.engine.deps, ai_client=_Down())
        down = dataclasses.replace(context, engine=dataclasses.replace(context.engine, deps=deps))
        result: Any = edit_suggestion(
            down, {"review_id": str(review_id), "clause_id": "5.4", "text": text}
        )

    assert result["suggestion"]["state"] == "not_rechecked"
    assert text in result["suggestion"]["after"]["text"]


def test_the_ais_wording_stays_the_ais_when_the_user_leaves_it(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        first: Any = rewrite_clause(context, _clause(review_id, instruction="Make it shorter."))
        texts = [first["suggestion"]["after"]["text"]]
        shown: Any = restore_text(context, {"review_id": str(review_id), "texts": texts})
        result: Any = edit_suggestion(context, _clause(review_id, text=shown["texts"][0]))

    assert result["suggestion"]["after"] == first["suggestion"]["after"]


def test_a_typed_wording_without_the_ai_is_not_rechecked(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, ai):
        closed = dataclasses.replace(
            context,
            engine=dataclasses.replace(
                context.engine, deps=dataclasses.replace(context.engine.deps, ai_client=None)
            ),
        )
        result: Any = edit_suggestion(closed, _clause(review_id, text="No costs are due."))

    assert result["suggestion"]["state"] == "not_rechecked"
    assert ai.requests == []


@pytest.mark.parametrize("text", ["  ", "x" * 20_001])
def test_a_blank_or_too_long_wording_is_refused(tmp_path: Path, text: str) -> None:
    with _ready(tmp_path) as (context, review_id, _ai), pytest.raises(Fault):
        edit_suggestion(context, _clause(review_id, text=text))


def test_a_confirmed_item_goes_out_as_a_placeholder_and_comes_back(tmp_path: Path) -> None:
    instruction = "Say that Zorblax approves the costs."
    reply = json.dumps(
        {
            "edits": [
                {"old": "reasonable expenses", "new": "costs that \u27e6Person 3\u27e7 approved"}
            ]
        }
    )
    with _ready(tmp_path, replies={"rewrite": [reply]}) as (context, review_id, ai):
        planted = _with_name(context, instruction, "Zorblax")
        asked: Any = rewrite_clause(planted, _clause(review_id, instruction=instruction))
        result: Any = rewrite_clause(
            planted, _clause(review_id, instruction=instruction, confirmed=["Zorblax"])
        )
        sent = [message.text for request in ai.requests for message in request.messages]

    assert asked["result"] == "needs_confirmation"
    assert result["result"] == "rewritten"
    assert "costs that Zorblax approved" in result["suggestion"]["after"]["text"]
    assert sent
    assert not any("Zorblax" in text for text in sent)
    assert any("Person 3" in text for text in sent)


def test_a_new_item_in_a_typed_wording_waits_for_the_user(tmp_path: Path) -> None:
    text = "Zorblax pays no costs."
    with _ready(tmp_path) as (context, review_id, ai):
        planted = _with_name(context, f"5.5 {text}\n", "Zorblax")
        waiting: Any = edit_suggestion(planted, _clause(review_id, text=text))
        asked_before = len(ai.requests)
        checked: Any = edit_suggestion(
            planted, _clause(review_id, text=text, confirmed=["Zorblax"])
        )
        sent = [message.text for request in ai.requests for message in request.messages]

    assert waiting["suggestion"]["state"] == "not_rechecked"
    assert waiting["new_items"] == [{"text": "Zorblax", "kind": "person"}]
    assert asked_before == 0
    assert checked["new_items"] == []
    assert "Zorblax" in checked["suggestion"]["after"]["text"]
    assert not any("Zorblax" in text for text in sent)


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

    assert result == {
        "result": "needs_confirmation",
        "new_items": [{"text": "Zorblax", "kind": "person"}],
    }
    assert saved == ()


def test_discard_removes_the_suggestion(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        rewrite_clause(
            context,
            {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Make it shorter."},
        )
        use_suggestion(context, _clause(review_id))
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
    env = dataclasses.replace(env, ai_client=client)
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


def test_get_message_builds_from_the_labels(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        result = get_message(context, {"review_id": str(review_id)})
        message = result["message"]

    assert isinstance(message, dict)
    assert message["text"]
    assert message["tone"]
    assert message["ticks"]


def test_edit_message_keeps_the_text_and_marks_it_edited(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        get_message(context, {"review_id": str(review_id)})
        edit_message(context, {"review_id": str(review_id), "text": "My own words."})
        state = context.engine.store.load_message_state(review_id)

    assert state is not None
    assert state.text.text == "My own words."
    assert state.text.written_by is WrittenBy.USER


def test_get_message_keeps_the_text_the_user_edited(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        get_message(context, {"review_id": str(review_id)})
        edit_message(context, {"review_id": str(review_id), "text": "My own words."})
        result = get_message(context, {"review_id": str(review_id)})
        message = result["message"]

    assert isinstance(message, dict)
    assert message["text"] == {"text": "My own words.", "written_by": "user"} or (
        "My own words." in str(message["text"])
    )


def test_build_message_without_names_keeps_the_names_it_has(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        build_message(
            context,
            {"review_id": str(review_id), "to_name": "Dana Smith", "from_name": "Alex Jones"},
        )
        build_message(context, {"review_id": str(review_id), "tone": "formal"})
        state = context.engine.store.load_message_state(review_id)

    assert state is not None
    assert state.to_name == "Dana Smith"
    assert state.from_name == "Alex Jones"


def test_rewrite_of_a_review_that_is_not_ready_makes_no_ai_call(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, ai):
        now = context.env.clock.now()
        context.engine.store.set_status(review_id, ReviewStatus.RUNNING, now)
        context.engine.store.set_status(review_id, ReviewStatus.FAILED, now)
        calls_before = len(ai.requests)
        with pytest.raises(ServeRefusal) as raised:
            rewrite_clause(
                context,
                {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Go."},
            )
        calls_after = len(ai.requests)

    assert raised.value.code == "not_ready_to_check"
    assert calls_after == calls_before


def test_rewrite_message_while_a_run_goes_on_is_review_running(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        context.engine.store.set_status(review_id, ReviewStatus.RUNNING, context.env.clock.now())
        with pytest.raises(ReviewRunning):
            rewrite_message(context, {"review_id": str(review_id)})


def test_build_message_is_not_gated(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    env = dataclasses.replace(env, ai_client=None)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        context = Context(
            engine=engine,
            env=env,
            channel=channel,
            session=Session(env=env, channel=channel, methods={}),
        )
        result = build_message(
            context,
            {
                "review_id": str(review_id),
                "to_name": "Dana Smith",
                "from_name": "Alex Jones",
                "tone": "formal",
                "ticks": [],
            },
        )

    message = result["message"]
    assert isinstance(message, dict)
    assert message["text"]


def test_build_message_holds_no_ai_wording(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        result = build_message(
            context,
            {
                "review_id": str(review_id),
                "to_name": None,
                "from_name": None,
                "tone": "friendly",
                "ticks": [],
            },
        )
        state = context.engine.store.load_message_state(review_id)

    assert state is not None
    assert state.text.written_by is WrittenBy.CODE
    assert state.original is None
    message = result["message"]
    assert isinstance(message, dict)
    assert message["text"]


def test_rewrite_message_without_a_client_is_no_key(tmp_path: Path) -> None:
    env, review_id = run_sample(tmp_path)
    env = dataclasses.replace(env, ai_client=None)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        context = Context(
            engine=engine,
            env=env,
            channel=channel,
            session=Session(env=env, channel=channel, methods={}),
        )
        with pytest.raises(CommandRefused) as raised:
            rewrite_message(context, {"review_id": str(review_id)})

    assert raised.value.key == "no_key"


def test_rewrite_message_that_fails_a_check_changes_nothing(tmp_path: Path) -> None:
    with _ready(tmp_path, replies={"message_rewrite": ["nope", "nope"]}) as (
        context,
        review_id,
        _ai,
    ):
        get_message(context, {"review_id": str(review_id)})
        before = context.engine.store.load_message_state(review_id)
        result = rewrite_message(context, {"review_id": str(review_id)})
        after = context.engine.store.load_message_state(review_id)

    assert result == {"result": "failed"}
    assert after == before


def test_message_of_a_running_review_is_not_ready_to_check(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        context.engine.store.set_status(review_id, ReviewStatus.RUNNING, context.env.clock.now())
        with pytest.raises(ServeRefusal):
            get_message(context, {"review_id": str(review_id)})


def test_get_message_first_view_is_not_rebuilt(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        result = get_message(context, {"review_id": str(review_id)})

    assert result["rebuilt"] is False


def test_get_message_after_a_label_change_is_rebuilt(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        get_message(context, {"review_id": str(review_id)})
        stored = context.engine.store.load_message_state(review_id)
        assert stored is not None
        # The labels changed since the message was built: its saved digest is old.
        context.engine.store.save_message_state(dataclasses.replace(stored, labels_digest="0" * 64))
        result = get_message(context, {"review_id": str(review_id)})

    assert result["rebuilt"] is True


def test_get_message_twice_is_not_rebuilt(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        get_message(context, {"review_id": str(review_id)})
        result = get_message(context, {"review_id": str(review_id)})

    assert result["rebuilt"] is False


def test_build_message_with_a_new_tone_is_rebuilt(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        get_message(context, {"review_id": str(review_id)})
        result = build_message(context, {"review_id": str(review_id), "tone": "formal"})

    assert result["rebuilt"] is True


KEPT_TEXT = "The wording the user kept."


def _text_of(result: Any) -> str:
    return str(result["message"]["text"]["text"])


def _stale_message(context: Context, review_id: ReviewId) -> None:
    """Save a message whose labels changed since it was built, with its own wording."""

    get_message(context, {"review_id": str(review_id)})
    stored = context.engine.store.load_message_state(review_id)
    assert stored is not None
    stale = dataclasses.replace(
        stored,
        text=Wording(text=KEPT_TEXT, written_by=WrittenBy.CODE),
        labels_digest="0" * 64,
    )
    context.engine.store.save_message_state(stale)


def test_stale_message_keeps_the_old_text_on_each_view(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        _stale_message(context, review_id)
        first = get_message(context, {"review_id": str(review_id)})
        second = get_message(context, {"review_id": str(review_id)})
        stored = context.engine.store.load_message_state(review_id)

    assert first["rebuilt"] is True
    assert second["rebuilt"] is True
    assert _text_of(first) == KEPT_TEXT
    assert _text_of(second) == KEPT_TEXT
    assert stored is not None
    assert stored.labels_digest == "0" * 64


def test_stale_message_edit_is_still_rebuilt(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        _stale_message(context, review_id)
        result = edit_message(context, {"review_id": str(review_id), "text": "My own words."})

    assert result["rebuilt"] is True
    assert _text_of(result) == "My own words."


def test_stale_message_with_a_tone_is_rebuilt(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        _stale_message(context, review_id)
        result = build_message(context, {"review_id": str(review_id), "tone": "formal"})

    assert result["rebuilt"] is True
    assert _text_of(result) != KEPT_TEXT


def test_build_message_gives_the_same_text_twice(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        params = {
            "review_id": str(review_id),
            "to_name": "Dana Smith",
            "from_name": "Alex Jones",
            "tone": "formal",
            "ticks": [],
        }
        first = build_message(context, params)
        second = build_message(context, params)

    assert first == second


def test_build_report_writes_a_file_and_returns_its_path(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        output = tmp_path / "report.pdf"
        result = build_report(
            context,
            {
                "review_id": str(review_id),
                "output": str(output),
                "force": False,
                "include_notes": False,
                "format": "summary",
            },
        )

    assert result["path"] == str(output)
    assert output.exists()


def test_build_report_full_format(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        output = tmp_path / "full.pdf"
        build_report(
            context,
            {
                "review_id": str(review_id),
                "output": str(output),
                "force": False,
                "include_notes": False,
                "format": "full",
            },
        )

    assert output.exists()


def test_build_report_that_exists_is_report_exists(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        output = tmp_path / "report.pdf"
        output.write_bytes(b"already here")
        with pytest.raises(CommandRefused) as raised:
            build_report(
                context,
                {
                    "review_id": str(review_id),
                    "output": str(output),
                    "force": False,
                    "include_notes": False,
                    "format": "summary",
                },
            )

    assert raised.value.key == "report_exists"


def test_build_report_with_force_overwrites(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        output = tmp_path / "report.pdf"
        output.write_bytes(b"already here")
        build_report(
            context,
            {
                "review_id": str(review_id),
                "output": str(output),
                "force": True,
                "include_notes": False,
                "format": "summary",
            },
        )

    assert output.read_bytes() != b"already here"


def test_build_report_to_a_missing_folder_is_report_folder_missing(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai), pytest.raises(CommandRefused) as raised:
        build_report(
            context,
            {
                "review_id": str(review_id),
                "output": str(tmp_path / "missing" / "report.pdf"),
                "force": False,
                "include_notes": False,
                "format": "summary",
            },
        )

    assert raised.value.key == "report_folder_missing"


def test_build_report_of_a_review_that_has_not_run_is_report_not_ready(tmp_path: Path) -> None:
    draft_id = ReviewId(uuid.uuid4().hex)
    with _ready(tmp_path) as (context, _review_id, _ai):
        context.engine.store.create_review(
            ReviewRow(
                review_id=draft_id,
                schema_version=1,
                name="Draft",
                status=ReviewStatus.DRAFT,
                playbook_id=context.engine.store.list_playbooks()[0].id,
                privacy_mode=PrivacyMode.ON,
                created_at=context.env.clock.now(),
                last_change=context.env.clock.now(),
            )
        )
        with pytest.raises(CommandRefused) as raised:
            build_report(
                context,
                {
                    "review_id": str(draft_id),
                    "output": str(tmp_path / "report.pdf"),
                    "force": False,
                    "include_notes": False,
                    "format": "summary",
                },
            )

    assert raised.value.key == "report_not_ready"


def test_build_report_with_a_relative_path_is_32602(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai), pytest.raises(Fault) as raised:
        build_report(
            context,
            {
                "review_id": str(review_id),
                "output": "report.pdf",
                "force": False,
                "include_notes": False,
                "format": "summary",
            },
        )

    assert raised.value.code == FRAMING_BAD_PARAMS
    assert raised.value.context == {"field": "output"}


def test_report_notices_are_keys_not_words(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        result = build_report(
            context,
            {
                "review_id": str(review_id),
                "output": str(tmp_path / "report.pdf"),
                "force": False,
                "include_notes": False,
                "format": "summary",
            },
        )

    notices = result["notices"]
    assert isinstance(notices, list)
    assert "report_notice" in notices
    assert all(" " not in notice for notice in notices)


def _message_text(tmp_path: Path) -> str:
    """The code-built message of the sample review, read from a separate store."""

    tmp_path.mkdir()
    with _ready(tmp_path) as (context, review_id, _ai):
        result = get_message(context, {"review_id": str(review_id)})
    message = result["message"]
    assert isinstance(message, dict)
    text = message["text"]
    assert isinstance(text, dict)
    return str(text["text"])


def _rewritten_reply(text: str) -> str:
    return json.dumps({"message": text.replace("Hi [TO],", "Good morning [TO],", 1)})


def test_rewrite_message_saves_nothing(tmp_path: Path) -> None:
    text = _message_text(tmp_path / "probe")
    with _ready(tmp_path, replies={"message_rewrite": [_rewritten_reply(text)]}) as (
        context,
        review_id,
        _ai,
    ):
        get_message(context, {"review_id": str(review_id)})
        before = context.engine.store.load_message_state(review_id)
        result = rewrite_message(context, {"review_id": str(review_id)})
        after = context.engine.store.load_message_state(review_id)

    assert result["result"] == "rewritten"
    assert after == before


def test_edit_with_the_rewritten_text_saves_the_ai_wording(tmp_path: Path) -> None:
    text = _message_text(tmp_path / "probe")
    with _ready(tmp_path, replies={"message_rewrite": [_rewritten_reply(text)]}) as (
        context,
        review_id,
        _ai,
    ):
        get_message(context, {"review_id": str(review_id)})
        rewritten = rewrite_message(context, {"review_id": str(review_id)})
        assert isinstance(rewritten["after"], str)
        edit_message(context, {"review_id": str(review_id), "text": rewritten["after"]})
        state = context.engine.store.load_message_state(review_id)

    assert state is not None
    assert state.text.text == rewritten["after"]
    assert state.text.written_by is WrittenBy.AI
    assert state.original is not None
    assert state.original.written_by is WrittenBy.CODE
    assert state.original.text == text


def test_edit_with_other_text_after_a_rewrite_saves_the_users_text(tmp_path: Path) -> None:
    text = _message_text(tmp_path / "probe")
    with _ready(tmp_path, replies={"message_rewrite": [_rewritten_reply(text)]}) as (
        context,
        review_id,
        _ai,
    ):
        get_message(context, {"review_id": str(review_id)})
        rewrite_message(context, {"review_id": str(review_id)})
        edit_message(context, {"review_id": str(review_id), "text": "My own words."})
        state = context.engine.store.load_message_state(review_id)

    assert state is not None
    assert state.text.text == "My own words."
    assert state.text.written_by is WrittenBy.USER


def test_build_message_after_a_rewrite_drops_the_rewritten_text(tmp_path: Path) -> None:
    text = _message_text(tmp_path / "probe")
    with _ready(tmp_path, replies={"message_rewrite": [_rewritten_reply(text)]}) as (
        context,
        review_id,
        _ai,
    ):
        get_message(context, {"review_id": str(review_id)})
        rewritten = rewrite_message(context, {"review_id": str(review_id)})
        build_message(context, {"review_id": str(review_id)})
        edit_message(context, {"review_id": str(review_id), "text": rewritten["after"]})
        state = context.engine.store.load_message_state(review_id)

    assert state is not None
    assert state.text.written_by is WrittenBy.USER


class _FlagProbe:
    """A client that records which review holds the cancel flag at its call, then fails the call."""

    def __init__(self) -> None:
        self.session: Session | None = None
        self.seen: list[ReviewId | None] = []

    def complete(self, request: AiRequest) -> AiReply:
        assert self.session is not None
        self.seen.append(self.session.request_review)
        raise ModelServiceError({"step": request.step})


class _RateLimited:
    """A client whose call fails with the service asking to wait."""

    def complete(self, request: AiRequest) -> AiReply:
        raise RateLimitedError({"step": request.step})


@pytest.mark.parametrize("name", ["rewrite_clause", "rewrite_message"])
def test_a_service_error_leaves_the_rewrite_with_its_code(tmp_path: Path, name: str) -> None:
    """The service error is not turned into a `failed` result: the window reads its code."""

    env, review_id = run_sample(tmp_path)
    env = dataclasses.replace(env, ai_client=_RateLimited())
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        context = Context(engine=engine, env=env, channel=channel, session=session)
        params: dict[str, object] = {"review_id": str(review_id)}
        if name == "rewrite_clause":
            params.update({"clause_id": CLAUSE, "instruction": "Go."})
        with pytest.raises(RateLimitedError) as raised:
            METHODS[name](context, params)

    assert raised.value.code == "rate_limited"


@pytest.mark.parametrize("name", ["rewrite_clause", "rewrite_message"])
def test_a_rewrite_holds_the_cancel_flag_while_it_calls(tmp_path: Path, name: str) -> None:
    env, review_id = run_sample(tmp_path)
    probe = _FlagProbe()
    env = dataclasses.replace(env, ai_client=probe)
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        probe.session = session
        context = Context(engine=engine, env=env, channel=channel, session=session)
        params: dict[str, object] = {"review_id": str(review_id)}
        if name == "rewrite_clause":
            params.update({"clause_id": CLAUSE, "instruction": "Go."})
        # The failed call still ends the rewrite; the test checks only the flag.
        with contextlib.suppress(ModelServiceError):
            METHODS[name](context, params)
    assert probe.seen == [review_id]


def test_the_production_mapping_reads_back_the_writing_records(tmp_path: Path) -> None:
    """Both writing steps save records; the store reads them with the production mapping."""
    from clause_tracer.cli._wiring import build_cli_env

    env, review_id = run_sample(tmp_path)
    text = _message_text(tmp_path / "probe")
    ai = ScriptedAi({"rewrite": [REPLY], "message_rewrite": [_rewritten_reply(text)]})
    production = dataclasses.replace(env, ai_client=ai, input_classes=build_cli_env().input_classes)
    with open_engine(production) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=production, channel=channel, methods={})
        context = Context(engine=engine, env=production, channel=channel, session=session)
        clause: Any = rewrite_clause(
            context, {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Go."}
        )
        message: Any = rewrite_message(context, {"review_id": str(review_id)})
        records = engine.store.load_records(review_id)

    saved = {record.request.step for record in records if record.reply is not None}
    assert {"rewrite", "message_rewrite"} <= saved
    assert clause["suggestion"]["state"] in {"checked", "not_rechecked"}
    assert message["result"] in {"rewritten", "failed", "not_allowed", "needs_confirmation"}


# The names of the message, filled in from the contract (S12D-M4-T7; Spec 4.7 and 5).

AGENCY = "Brightline Studio Ltd"
DEVELOPER = "Karim Benali"


def _pick(context: Context, review_id: ReviewId, yours: str, *names: str) -> None:
    parties = tuple(Party(name=name, address=None, yours=name == yours) for name in names)
    save_parties(context.env, context.engine, review_id, parties)


def _names(result: Mapping[str, object]) -> tuple[object, object]:
    message = result["message"]
    assert isinstance(message, dict)
    return message["to_name"], message["from_name"]


def test_the_first_message_has_the_names_of_the_contract(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        _pick(context, review_id, DEVELOPER, AGENCY, DEVELOPER)
        friendly = get_message(context, {"review_id": str(review_id)})
        formal = build_message(context, {"review_id": str(review_id), "tone": "formal"})

    assert _names(friendly) == ("Sarah Jones, Brightline Studio Ltd", "Karim Benali")
    assert _text_of(friendly).startswith("Hi Sarah,")
    assert _text_of(friendly).endswith("Thanks,\nKarim")
    assert _names(formal) == _names(friendly)
    assert _text_of(formal).startswith("Dear Sarah Jones,")
    assert _text_of(formal).endswith("Kind regards,\nKarim Benali")


def test_the_names_follow_the_picked_party(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        _pick(context, review_id, AGENCY, AGENCY, DEVELOPER)
        result = get_message(context, {"review_id": str(review_id)})

    assert _names(result) == ("Karim Benali", "Sarah Jones, Brightline Studio Ltd")
    assert _text_of(result).startswith("Hi Karim,")


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        ((DEVELOPER, "Northgate Media Ltd"), (None, DEVELOPER)),
        ((DEVELOPER, AGENCY, "Northgate Media Ltd"), (None, DEVELOPER)),
        ((DEVELOPER,), (None, DEVELOPER)),
    ],
    ids=["no line for the other party", "three parties", "one party"],
)
def test_a_name_that_is_not_sure_stays_empty(
    tmp_path: Path, names: tuple[str, ...], expected: tuple[str | None, str | None]
) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        _pick(context, review_id, DEVELOPER, *names)
        result = get_message(context, {"review_id": str(review_id)})

    assert _names(result) == expected


def test_a_typed_or_a_cleared_name_is_kept(tmp_path: Path) -> None:
    with _ready(tmp_path) as (context, review_id, _ai):
        _pick(context, review_id, DEVELOPER, AGENCY, DEVELOPER)
        get_message(context, {"review_id": str(review_id)})
        build_message(
            context, {"review_id": str(review_id), "to_name": "Dana Smith", "from_name": None}
        )
        result = get_message(context, {"review_id": str(review_id)})
        after_a_choice = build_message(context, {"review_id": str(review_id), "tone": "formal"})

    assert _names(result) == ("Dana Smith", None)
    assert _names(after_a_choice) == ("Dana Smith", None)


def test_the_names_never_reach_the_ai(tmp_path: Path) -> None:
    # Spec 8.1: the message is reworded with placeholders, also when the app filled in the names.
    with _ready(tmp_path, replies={"message_rewrite": ["{}", "{}"]}) as (context, review_id, ai):
        _pick(context, review_id, DEVELOPER, AGENCY, DEVELOPER)
        filled = get_message(context, {"review_id": str(review_id)})
        rewrite_message(context, {"review_id": str(review_id)})
        sent = [message.text for request in ai.requests for message in request.messages]

    assert _names(filled) == ("Sarah Jones, Brightline Studio Ltd", "Karim Benali")
    assert sent
    for word in ("Sarah", "Jones", "Brightline", "Karim", "Benali"):
        assert not any(word in text for text in sent), word
