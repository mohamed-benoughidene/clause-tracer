"""A whole review with a note on every position, switch off and on (12d-M3-T4).

The fake client answers from the record of the starter run, by step and call key, so
no new recording is needed. Every request is kept. The starter run is the one that
has no note; the notes playbook is the starter with a marked note on each position.

Obstacle (not solved here): the recorded sample reaches no judged words label, so the
text step never calls `words_text` (cli/pipeline.py `_needs_ai_text`, line 555). With
the switch on, no `words_text_v2` request exists to hold a mark. The rewrite, the new
clause and the message are not in this run either.
"""

import io
import json
import uuid
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from clause_tracer.cli.commands import make_draft, privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.review_parts import load_review_parts
from clause_tracer.cli.serve.channel import Channel
from clause_tracer.cli.serve.methods import METHODS
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.serve.session import Context, Session
from clause_tracer.cli.starter import load_starter
from clause_tracer.cli.tests.env_for_tests import make_env, type_one_party
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT
from clause_tracer.core import (
    AiReply,
    AiRequest,
    Playbook,
    PlaybookId,
    RawKind,
    ReplayAiClient,
    ReviewId,
    Usage,
)

# The replies that every run gets, so that the reference run, the switch-off run and the
# switch-on run ask the same questions. Position 10 (words) is matched to clause 11.2, which
# names no outside document (11.1 does, so its label would be unsure by code); its judge
# reply is acceptable, so a words text is written. Position 8 is missing, so a new clause is
# written for it (its extract reply is empty).
MATCH_WORDS = '{"clause_ids":["11.2"]}'
PAIR_WORDS = '{"answer": true}'
JUDGE_WORDS = (
    '{"items":[{"clause_id":"11.2","sentence_ids":["11.2.s1"],'
    '"quote":"Neither party is liable for loss of profit or any indirect loss",'
    '"level":"acceptable"}]}'
)
WORDS_TEXT = (
    '{"reason":"The clause caps liability at the fees paid under this Agreement.",'
    '"reading_1":"A cap at the fees paid is acceptable for the developer.",'
    '"reading_2":"A cap is narrower than full liability.",'
    '"question":"Is a cap at the fees paid enough for this work?"}'
)
REWRITE = '{"edits":[{"old":"reasonable expenses","new":"costs it approved"}]}'
NEW_CLAUSE = '{"text":"The developer may invoice the costs the client approved in writing."}'
SCRIPTED: dict[tuple[str, str], str] = {
    ("match_position", "10"): MATCH_WORDS,
    ("match_pair", "10__11.1"): PAIR_WORDS,
    ("judge", "10"): JUDGE_WORDS,
    ("words_text", "10"): WORDS_TEXT,
    ("extract", "8"): '{"values": []}',
    ("rewrite", "*"): REWRITE,
    ("new_clause", "*"): NEW_CLAUSE,
}
# The words-position note that the switch-on run sends, and the mark that proves it.
NOTE_OF_10 = "Invented reason for 10. MARK_10_END"
SERVE_STEPS = ("rewrite", "new_clause", "message_rewrite")


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="m1",
        provider_used="scripted",
        usage=Usage(input_tokens=0, cached_input_tokens=0, output_tokens=0, cost_usd=Decimal(0)),
        generation_id="scripted",
    )


def _call_key(request: AiRequest) -> str:
    return str(getattr(request.inputs, "call_key", ""))


class _Answers:
    """Answers by (step, call key): scripted first, then the recording, then the record."""

    def __init__(self, replay: ReplayAiClient | None) -> None:
        self.replay = replay
        self.record: dict[tuple[str, str], AiReply] = {}
        self.scripted: dict[tuple[str, str], str] = dict(SCRIPTED)
        self.requests: list[AiRequest] = []

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        key = (request.step, _call_key(request))
        position = key[1].split("__")[0]
        scripted_key = next(
            (
                candidate
                for candidate in (key, (request.step, f"{position}__*"), (request.step, "*"))
                if candidate in self.scripted
            ),
            None,
        )
        if scripted_key is not None:
            return _reply(self.scripted[scripted_key])
        if self.replay is not None:
            reply = self.replay.complete(request)
            self.record[key] = reply
            return reply
        if key not in self.record:
            raise AssertionError(f"no answer for step {request.step} key {key}")
        return self.record[key]


def _notes_playbook() -> Playbook:
    """The starter, with a marked note on every position (each mark is its own)."""

    starter = load_starter()
    positions = tuple(
        replace(position, why_note=f"Invented reason for {position.id}. MARK_{position.id}_END")
        for position in starter.positions
    )
    return replace(starter, id=PlaybookId("notes-m3-whole-run"), starter=False, positions=positions)


def _run(
    tmp_path: Path, answers: _Answers, *, notes: bool, send_notes: bool
) -> tuple[CliEnv, ReviewId]:
    """One review on the starter, or on the notes playbook, then send and serve actions."""

    env = make_env(tmp_path, ai_client=answers, settings={"send_why_notes": send_notes})
    if not notes:
        assert review(env, input_path=SAMPLE_CONTRACT, playbook_path=None) is ExitCode.OK
        with open_engine(env) as engine:
            review_id = engine.store.list_reviews()[-1]
    else:
        review_id = _review_on_stored(env, _notes_playbook())
    type_one_party(env, review_id)
    assert privacy(env, review_id=review_id, confirm=True) is ExitCode.OK
    assert send(env, review_id=review_id) is ExitCode.OK
    _serve_actions(env, review_id, answers)
    return env, review_id


def _serve_actions(env: CliEnv, review_id: ReviewId, answers: _Answers) -> None:
    """Rewrite clause 5.5, write a new clause for position 8, reword the message (as a user)."""

    with open_engine(env) as engine:
        context = Context(
            engine=engine,
            env=env,
            channel=Channel(io.BytesIO()),
            session=Session(env=env, channel=Channel(io.BytesIO()), methods={}),
        )
        rid = str(review_id)
        rewritten = METHODS["rewrite_clause"](
            context, {"review_id": rid, "clause_id": "5.5", "instruction": "Shorter."}
        )
        assert rewritten["result"] == "rewritten"
        written = METHODS["write_new_clause"](context, {"review_id": rid, "position_id": "8"})
        assert written["result"] == "rewritten"
        # The message reply keeps the message as it is, so its quoted text survives the check.
        message = METHODS["get_message"](context, {"review_id": rid})
        answers.scripted[("message_rewrite", "*")] = json.dumps({"message": _message_text(message)})
        reworded = METHODS["rewrite_message"](context, {"review_id": rid})
        assert reworded["result"] == "rewritten"


def _message_text(response: Mapping[str, object]) -> str:
    """The text of the saved message, as the serve method returns it."""

    state = response["message"]
    assert isinstance(state, dict)
    wording = state["text"]
    assert isinstance(wording, dict)
    text = wording["text"]
    assert isinstance(text, str)
    return text


def _review_on_stored(env: CliEnv, playbook: Playbook) -> ReviewId:
    """Save the playbook under its own id, then make the draft on it (what `review` does)."""

    data = SAMPLE_CONTRACT.read_bytes()
    review_id = ReviewId(uuid.uuid4().hex)
    with open_engine(env) as engine:
        engine.store.save_playbook(playbook)
        make_draft(
            env,
            engine,
            review_id=review_id,
            data=data,
            name=SAMPLE_CONTRACT.name,
            playbook_id=playbook.id,
            document=env.reader(data, name=SAMPLE_CONTRACT.name),
        )
    return review_id


def _labels(env: CliEnv, review_id: ReviewId) -> tuple[tuple[str, str], ...]:
    """The label of each position as the run judged it."""

    with open_engine(env) as engine:
        parts = load_review_parts(engine.store, review_id)
    assert parts is not None
    return tuple((str(label.position_id), label.level.value) for label in parts.labels)


def _shape(requests: list[AiRequest]) -> list[tuple[str, str, object]]:
    return [(request.step, request.prompt_id, request.messages) for request in requests]


def _marked_messages(request: AiRequest) -> list[str]:
    return [message.text for message in request.messages if "MARK" in message.text]


def _note_part(text: str) -> str:
    """The text between the note markers that the words prompt puts around the user's note."""

    return text.split("<<<NOTE", 1)[1].split("NOTE>>>", 1)[0]


def _holds_mark(request: AiRequest) -> bool:
    return bool(_marked_messages(request))


def test_switch_off_sends_the_same_requests_as_a_run_without_notes(tmp_path: Path) -> None:
    answers = _Answers(ReplayAiClient(sample_recordings()))
    starter_env, starter_id = _run(tmp_path / "starter", answers, notes=False, send_notes=False)
    starter_requests = list(answers.requests)
    starter_labels = _labels(starter_env, starter_id)
    answers.replay = None
    answers.requests = []
    off_env, off_id = _run(tmp_path / "off", answers, notes=True, send_notes=False)
    assert not any(_holds_mark(request) for request in answers.requests)
    assert _shape(answers.requests) == _shape(starter_requests)
    assert _labels(off_env, off_id) == starter_labels


def test_switch_on_marks_only_the_words_text_note_and_keeps_the_labels(tmp_path: Path) -> None:
    answers = _Answers(ReplayAiClient(sample_recordings()))
    _run(tmp_path / "starter", answers, notes=False, send_notes=False)
    answers.replay = None
    answers.requests = []
    off_env, off_id = _run(tmp_path / "off", answers, notes=True, send_notes=False)
    off_labels = _labels(off_env, off_id)
    answers.requests = []
    on_env, on_id = _run(tmp_path / "on", answers, notes=True, send_notes=True)
    marked = [request for request in answers.requests if _holds_mark(request)]
    own_note = [
        request
        for request in marked
        if request.prompt_id == "words_text_v2" and _call_key(request) == "10"
    ]
    assert own_note, "the words text of position 10 must hold its own note"
    assert all(request.step == "words_text" for request in marked)
    for request in own_note:
        assert request.messages[0].text.count("MARK") == 0, "the system text holds no note"
        assert [text.count("MARK") for text in _marked_messages(request)] == [1]
        note_part = _note_part(_marked_messages(request)[0])
        assert NOTE_OF_10 in note_part, "the mark is in the note part of the request only"
    serve_requests = [request for request in answers.requests if request.step in SERVE_STEPS]
    assert {request.step for request in serve_requests} == set(SERVE_STEPS)
    assert not any(_holds_mark(request) for request in serve_requests)
    with open_engine(on_env) as engine:
        saved = engine.store.load_raw(on_id, RawKind.WHY_NOTES)
    assert saved
    assert all(b"MARK" in record.payload for record in saved)
    assert _labels(on_env, on_id) == off_labels
