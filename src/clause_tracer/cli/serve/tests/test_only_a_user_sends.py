"""Only a user's action may send (S12D-M2-T1, Constitution T13, Spec 8.1).

Every method of `methods.py` is classified here once: a sending method, a
silent method that runs on a review, or a deleting method that runs on a review
of its own. A silent method runs on a review whose saved steps are stale (the
model in the settings changed), and the counting client must see no call. The
probe proves that the check catches a method that does send.
"""

import dataclasses
import hashlib
import io
import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

import clause_tracer.cli
from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli import commands
from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.commands import sent_steps_for
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.keys import OPENROUTER_KEY_ID
from clause_tracer.cli.pipeline import sent_steps as real_sent_steps
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.review_parts import load_review_parts
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.errors import ServeRefusal
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.session import Context, Handler, Session
from clause_tracer.cli.starter import STARTER_ID
from clause_tracer.cli.steps import StepSpec
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT, run_sample
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    PositionId,
    ReplayAiClient,
    ReviewId,
)

CLAUSE = "5.5"
# A position that is not in the review: a stale review is refused before the position is read.
POSITION = "stale-position"
STALE_MODEL = "m2"
REPLY = '{"edits":[{"old":"reasonable expenses","new":"costs it approved"}]}'

SENDERS = frozenset(
    {
        "start_review",
        "resume_review",
        "rerun_review",
        "rewrite_clause",
        "edit_suggestion",
        "rewrite_message",
        "write_new_clause",
        "edit_new_clause",
    }
)

# The deleting methods. Each one runs on a review of its own, in its own folder, so that
# the other checks keep their review.
DELETERS = frozenset({"delete_review", "delete_all", "delete_everything"})


def _accepting_key(key: str) -> bool:
    """A fake key check, so no test reaches the network."""

    return True


PLAYBOOK_PATH = Path(clause_tracer.cli.__file__).parent / "samples" / "one-position.ctplaybook"

# A silent call that the review state refuses: the one refusal the test expects.
EXPECTED_REFUSALS: Mapping[str, str] = {
    "set_private_mode": "not_a_draft",
    "use_suggestion": "suggestion_gone",
    "use_new_clause": "new_clause_gone",
}


class _Counting:
    """An AI client that records each call, then answers with the inner client."""

    def __init__(self, calls: list[str], inner: AiClient) -> None:
        self._calls = calls
        self._inner = inner

    def complete(self, request: AiRequest) -> AiReply:
        self._calls.append(request.step)
        return self._inner.complete(request)


def _set_model(env: CliEnv, model: str) -> None:
    data = json.loads(env.settings_path.read_text(encoding="utf-8"))
    data["default_model"] = model
    env.settings_path.write_text(json.dumps(data), encoding="utf-8")


def _changed_versions(env: CliEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every saved step of the review stale, as a new version of the app does.

    A new prompt hash changes the step's own keys, and a new model changes every
    request, so no saved output or reply matches and each step needs a call.
    The real new version also changes the prompt text; the test stands in for
    that with the model.
    """

    def changed(*args: Any, **kwargs: Any) -> tuple[StepSpec, ...]:
        new_hash = hashlib.sha256(b"a changed step version").hexdigest()
        steps = real_sent_steps(*args, **kwargs)
        return tuple(
            dataclasses.replace(step, prompt_hash=new_hash) if step.prompt_hash else step
            for step in steps
        )

    monkeypatch.setattr(commands, "sent_steps", changed)
    _set_model(env, STALE_MODEL)


def _live(
    tmp_path: Path,
    *,
    inner: AiClient,
    monkeypatch: pytest.MonkeyPatch | None = None,
) -> tuple[CliEnv, ReviewId, list[str]]:
    """A finished sample review, and an env whose live client counts its calls.

    With `monkeypatch`, the saved steps are stale: their version changed. The key check is
    a fake, so no test reaches the network.
    """

    env, review_id = run_sample(tmp_path)
    if monkeypatch is not None:
        _changed_versions(env, monkeypatch)
    calls: list[str] = []
    live = dataclasses.replace(
        env,
        ai_client=None,
        make_ai_client=lambda key: _Counting(calls, inner),
        check_key=_accepting_key,
    )

    with open_engine(live) as engine:
        engine.opened.secrets.put_secret(OPENROUTER_KEY_ID, "sk-or-test-invented")
    return live, review_id, calls


@contextmanager
def _context(env: CliEnv) -> Iterator[Context]:
    with open_engine(env) as engine:
        channel = Channel(io.BytesIO())
        session = Session(env=env, channel=channel, methods={})
        yield Context(engine=engine, env=env, channel=channel, session=session)


def _first_position(context: Context, review_id: ReviewId) -> PositionId:
    parts = load_review_parts(context.engine.store, review_id)
    assert parts is not None
    return parts.labels[0].position_id


def _silent_params(
    review_id: ReviewId,
    position_id: PositionId,
    out: Path,
    *,
    customer_id: str,
    draft_id: str,
) -> dict[str, dict[str, object]]:
    rid = str(review_id)
    pid = str(position_id)
    playbook = str(STARTER_ID)
    invented = "invented-playbook"
    playbook_text = PLAYBOOK_PATH.read_text(encoding="utf-8")
    return {
        "hello": {},
        "list_reviews": {},
        "get_review": {"review_id": rid},
        "get_review_view": {"review_id": rid},
        "restore_text": {"review_id": rid, "texts": ["Zebulon Quillfeather"]},
        "set_label": {"review_id": rid, "position_id": pid, "decision": "looks_right"},
        "undo_label": {"review_id": rid, "position_id": pid},
        "set_note": {"review_id": rid, "position_id": pid, "note": "A note."},
        "mark_read": {"review_id": rid, "read": True},
        "mark_warning_read": {"review_id": rid, "warning": "hidden_text"},
        "rename_review": {"review_id": rid, "name": "Renamed sample"},
        "keep_review": {"review_id": rid},
        "set_private_mode": {"review_id": rid, "private_mode": "off"},
        "discard_suggestion": {"review_id": rid, "clause_id": CLAUSE},
        "use_new_clause": {"review_id": rid, "position_id": pid},
        "discard_new_clause": {"review_id": rid, "position_id": pid},
        "use_suggestion": {"review_id": rid, "clause_id": CLAUSE},
        "get_message": {"review_id": rid},
        "edit_message": {"review_id": rid, "text": "Hello."},
        "build_message": {"review_id": rid},
        "build_report": {"review_id": rid, "output": str(out / "r.pdf"), "format": "summary"},
        "start_over": {"review_id": rid, "new_review_id": "f" * 32},
        "create_draft": {"review_id": draft_id, "text": SAMPLE_CONTRACT.read_text("utf-8")},
        "update_draft": {"review_id": draft_id, "private_mode": "on"},
        "open_practice_review": {},
        "list_playbooks": {},
        "get_playbook": {"playbook_id": playbook},
        "save_playbook": {"playbook_id": invented, "file": playbook_text},
        "check_playbook": {"file": playbook_text},
        "import_playbook": {"path": str(PLAYBOOK_PATH)},
        "export_playbook": {"playbook_id": playbook, "path": str(out / "exported.ctplaybook")},
        "list_customers": {},
        "save_customer": {"name": "Invented Customer"},
        "link_playbook": {"playbook_id": invented, "customer_id": customer_id},
        "delete_customer": {"customer_id": customer_id},
        "delete_playbook": {"playbook_id": invented},
        "get_settings": {},
        "set_settings": {"auto_delete_days": 30},
        "auto_delete_preview": {"days": 30},
        "get_auto_deleted": {},
        "dismiss_auto_deleted": {},
        "set_key": {"key": "sk-or-test-invented"},
        "check_key": {},
        "remove_key": {},
    }


def _run_each(
    context: Context,
    calls: list[str],
    handlers: Mapping[str, Handler],
    params_of: Mapping[str, Mapping[str, object]],
) -> tuple[set[str], dict[str, str]]:
    """Run each method. Return the names that reached the client, and the unexpected failures.

    A refusal is expected only when it is the one of `EXPECTED_REFUSALS`.
    """

    reached: set[str] = set()
    failed: dict[str, str] = {}
    for name, params in params_of.items():
        before = len(calls)
        try:
            handlers[name](context, params)
        except (CommandRefused, ServeRefusal) as refused:
            code = refused.key if isinstance(refused, CommandRefused) else refused.code
            if EXPECTED_REFUSALS.get(name) != code:
                failed[name] = f"refused with {code}"
        except Exception as error:  # noqa: BLE001 - reported with the method name below
            failed[name] = repr(error)
        if len(calls) > before:
            reached.add(name)
    return reached, failed


def test_each_method_is_classified_once() -> None:
    silent = set(
        _silent_params(ReviewId("x"), PositionId("y"), Path("out"), customer_id="c", draft_id="d")
    )
    classified = SENDERS | silent | DELETERS
    assert set(METHODS) == classified
    assert len(SENDERS) + len(silent) + len(DELETERS) == len(METHODS)


def test_silent_methods_make_no_call_on_a_stale_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inner = ReplayAiClient(sample_recordings())
    env, review_id, calls = _live(tmp_path, inner=inner, monkeypatch=monkeypatch)
    with _context(env) as context:
        position_id = _first_position(context, review_id)
        customer = METHODS["save_customer"](context, {"name": "Invented Customer"})
        params = _silent_params(
            review_id,
            position_id,
            tmp_path,
            customer_id=str(customer["id"]),
            draft_id=str(new_record_id()),
        )
        reached, failed = _run_each(context, calls, METHODS, params)
    assert reached == set()
    assert failed == {}
    assert calls == []


def test_stale_rewrites_are_refused_before_any_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inner = ReplayAiClient(sample_recordings())
    env, review_id, calls = _live(tmp_path, inner=inner, monkeypatch=monkeypatch)
    rid = str(review_id)
    cases: dict[str, dict[str, object]] = {
        "rewrite_clause": {"review_id": rid, "clause_id": CLAUSE, "instruction": "Go."},
        "edit_suggestion": {"review_id": rid, "clause_id": CLAUSE, "text": "Typed wording."},
        "rewrite_message": {"review_id": rid},
        "write_new_clause": {"review_id": rid, "position_id": POSITION},
        "edit_new_clause": {"review_id": rid, "position_id": POSITION, "text": "Typed."},
    }
    with _context(env) as context:
        for name, params in cases.items():
            with pytest.raises(CommandRefused) as raised:
                METHODS[name](context, params)
            assert raised.value.key == "review_outdated", name
    assert calls == []


def test_a_user_rewrite_reaches_the_client(tmp_path: Path) -> None:
    scripted = ScriptedAi({"rewrite": [REPLY]})
    env, review_id, calls = _live(tmp_path, inner=scripted)
    params = {"review_id": str(review_id), "clause_id": CLAUSE, "instruction": "Shorter."}
    with _context(env) as context:
        result = METHODS["rewrite_clause"](context, params)
    assert calls == ["rewrite"]
    assert result["result"] == "rewritten"


def test_a_probe_that_sends_is_caught(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    inner = ReplayAiClient(sample_recordings())
    env, review_id, calls = _live(tmp_path, inner=inner, monkeypatch=monkeypatch)

    def probe(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
        row = context.engine.store.load_review(review_id)
        assert row is not None
        steps = sent_steps_for(context.env, context.engine, row)
        run_steps(review_id, steps, context.engine.deps, context.env.new_cancel_flag())
        return {}

    handlers = {**METHODS, "probe": probe}
    with _context(env) as context:
        reached, _failed = _run_each(context, calls, handlers, {"probe": {}})
    assert reached == {"probe"}


@pytest.mark.parametrize("name", sorted(DELETERS))
def test_a_deleting_method_makes_no_call_on_its_own_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    folder = tmp_path / name
    folder.mkdir()
    inner = ReplayAiClient(sample_recordings())
    env, review_id, calls = _live(folder, inner=inner, monkeypatch=monkeypatch)
    params: dict[str, object] = {} if name != "delete_review" else {"review_id": str(review_id)}
    with _context(env) as context:
        result = METHODS[name](context, params)
    assert calls == []
    assert result
