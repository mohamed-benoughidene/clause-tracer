"""A whole review with a note on every position, switch off and on (12d-M3-T4).

The fake client answers from the record of the starter run, by step and call key, so
no new recording is needed. Every request is kept. The starter run is the one that
has no note; the notes playbook is the starter with a marked note on each position.

Obstacle (not solved here): the recorded sample reaches no judged words label, so the
text step never calls `words_text` (cli/pipeline.py `_needs_ai_text`, line 555). With
the switch on, no `words_text_v2` request exists to hold a mark. The rewrite, the new
clause and the message are not in this run either.
"""

import uuid
from dataclasses import replace
from pathlib import Path

from clause_tracer.cli.commands import make_draft, privacy, review, send
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.review_parts import load_review_parts
from clause_tracer.cli.serve.sample_replies import sample_recordings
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
)


def _call_key(request: AiRequest) -> str:
    return str(getattr(request.inputs, "call_key", ""))


class _Answers:
    """Answers by (step, call key): the first run records, later runs replay the record."""

    def __init__(self, replay: ReplayAiClient | None) -> None:
        self.replay = replay
        self.record: dict[tuple[str, str], AiReply] = {}
        self.requests: list[AiRequest] = []

    def complete(self, request: AiRequest) -> AiReply:
        self.requests.append(request)
        key = (request.step, _call_key(request))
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
        replace(position, why_note=f"Invented reason {number} marked MARK{number}Z.")
        for number, position in enumerate(starter.positions, start=1)
    )
    return replace(starter, id=PlaybookId("notes-m3-whole-run"), starter=False, positions=positions)


def _run(
    tmp_path: Path, answers: _Answers, *, notes: bool, send_notes: bool
) -> tuple[CliEnv, ReviewId]:
    """One review on the starter, or on the notes playbook saved in the store, then send."""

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
    return env, review_id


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


def _holds_mark(request: AiRequest) -> bool:
    return any("MARK" in message.text for message in request.messages)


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


def test_switch_on_marks_only_words_requests_and_keeps_the_labels(tmp_path: Path) -> None:
    answers = _Answers(ReplayAiClient(sample_recordings()))
    _run(tmp_path / "starter", answers, notes=False, send_notes=False)
    answers.replay = None
    answers.requests = []
    off_env, off_id = _run(tmp_path / "off", answers, notes=True, send_notes=False)
    off_labels = _labels(off_env, off_id)
    answers.requests = []
    on_env, on_id = _run(tmp_path / "on", answers, notes=True, send_notes=True)
    marked = [request for request in answers.requests if _holds_mark(request)]
    assert all(request.step == "words_text" for request in marked)
    with open_engine(on_env) as engine:
        saved = engine.store.load_raw(on_id, RawKind.WHY_NOTES)
    assert saved
    assert all(b"MARK" in record.payload for record in saved)
    assert _labels(on_env, on_id) == off_labels
