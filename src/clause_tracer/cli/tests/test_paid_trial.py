"""The one command of the second paid test, on fakes only (S12D-M4-T2).

The fake client answers by (step, call key): scripted first, then the record of the
Spec 14.5 sample. There is no network, no real key and no real ledger here.
"""

import _thread
import io
import json
import re
import socket
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path

import pytest

from clause_tracer.adapters.keyring import (
    SEPARATE_SERVICE_PREFIX,
    InMemoryPasswordBackend,
    KeyringSecretStore,
)
from clause_tracer.cli import paid_trial, runner
from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.paid_trial_checks import hidden_names
from clause_tracer.cli.paid_trial_link import EngineLink
from clause_tracer.cli.practice import open_practice
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.settings_file import load_settings
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.cli.tests.sample_review_for_tests import SAMPLE_CONTRACT, run_sample
from clause_tracer.core import (
    AiReply,
    AiRequest,
    InvalidApiKeyError,
    NetworkUnavailableError,
    PiiSource,
    PiiSuggestion,
    PlaceholderEntity,
    PlaceholderKind,
    ReplayAiClient,
    Span,
    Usage,
)

KEY = "sk-or-v1-invented-key-of-the-test"
START = Decimal("1.923923970")
COST = Decimal("0.0001")
NAMES = ("Karim Benali", "Brightline", "Didouche", "Harbour Street", "accounts@")
CLEAR = "There is no limit on the Developer's total liability to the Agency"
WALK_AWAY = json.dumps(
    {
        "items": [
            {
                "clause_id": "11.1",
                "sentence_ids": ["11.1.s1"],
                "quote": CLEAR,
                "level": "walk_away",
            }
        ]
    }
)
# A quote that the contract does not hold: code makes the label unsure (Spec 5).
UNSURE = WALK_AWAY.replace("There is no limit", "There is never any limit")
WORDS_TEXT = json.dumps(
    {
        "reason": "The clause puts no limit on what the developer can owe.",
        "reading_1": "The developer owes every loss of the agency.",
        "reading_2": "The developer owes the losses that the law allows.",
        "question": "Can the liability stop at the fees paid?",
    }
)
NEW_CLAUSE = json.dumps({"text": "The developer may show the finished work in a portfolio."})
SCRIPTED: Mapping[tuple[str, str], str] = {
    ("match_position", "10"): '{"clause_ids":["11.1"]}',
    ("match_pair", "10"): '{"answer": true}',
    ("judge", "10"): WALK_AWAY,
    ("words_text", "10"): WORDS_TEXT,
    ("rewrite", "*"): '{"edits":[{"old":"There is no limit","new":"There is a limit"}]}',
    ("new_clause", "*"): NEW_CLAUSE,
}
CHECKS = (
    "Review ready to check",
    "No finished call was sent again",
    "Position 10 label",
    "A note was sent",
    "No other request holds a note",
    "Clause rewrite",
    "New clause",
    "Message rewrite",
    "Private mode in every call",
    "No hidden name in any request",
)


def _call_key(request: AiRequest) -> str:
    return str(getattr(request.inputs, "call_key", ""))


def _reply(text: str) -> AiReply:
    return AiReply(
        raw_body=text.encode(),
        text=text,
        model_used="m1",
        provider_used="scripted",
        usage=Usage(input_tokens=1, cached_input_tokens=1, output_tokens=1, cost_usd=COST),
        generation_id="scripted",
    )


class _Recorder:
    """The replies of the sample review, kept by step and call key."""

    def __init__(self) -> None:
        self.replay = ReplayAiClient(sample_recordings())
        self.record: dict[tuple[str, str], str] = {}

    def complete(self, request: AiRequest) -> AiReply:
        reply = self.replay.complete(request)
        self.record[(request.step, _call_key(request))] = reply.text
        return reply


@pytest.fixture(scope="module")
def recorded(tmp_path_factory: pytest.TempPathFactory) -> dict[tuple[str, str], str]:
    recorder = _Recorder()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            "clause_tracer.cli.tests.sample_review_for_tests._replay_client", lambda: recorder
        )
        run_sample(tmp_path_factory.mktemp("sample"))
    return recorder.record


def _message_of(request: AiRequest) -> str:
    text = "\n".join(message.text for message in request.messages)
    return text.split("<<<MESSAGE\n", 1)[1].split("\nMESSAGE>>>", 1)[0]


@dataclass
class _Fake:
    """The AI service of one test: it answers by step, and a test can make a call fail."""

    record: Mapping[tuple[str, str], str]
    scripted: dict[tuple[str, str], str] = field(default_factory=lambda: dict(SCRIPTED))
    before: Callable[[AiRequest], None] = lambda request: None
    requests: list[AiRequest] = field(default_factory=list)

    def factory(
        self,
        key: Callable[[], str],
        hook: Callable[[], None],
        on_cost: Callable[[Decimal], None],
    ) -> "_FakeClient":
        return _FakeClient(self, key, hook)

    def answer(self, request: AiRequest) -> str:
        if request.step == "message_rewrite":
            return json.dumps({"message": _message_of(request)})
        call = _call_key(request)
        for key in ((request.step, call.split("__")[0]), (request.step, "*")):
            if key in self.scripted:
                return self.scripted[key]
        if request.step == "extract" and (request.step, call) not in self.record:
            return '{"values": []}'  # the check of a new clause for a missing position
        found = self.record.get((request.step, call))
        if found is None:
            raise AssertionError(f"no answer for step {request.step} key {call}")
        return found


class _FakeClient:
    def __init__(self, fake: _Fake, key: Callable[[], str], hook: Callable[[], None]) -> None:
        self._fake = fake
        self._key = key
        self._hook = hook

    def complete(self, request: AiRequest) -> AiReply:
        assert self._key() == KEY
        self._hook()
        self._fake.requests.append(request)
        self._fake.before(request)
        return _reply(self._fake.answer(request))


@dataclass
class _Trial:
    """One start of the command, with everything it could touch in a test folder."""

    env: CliEnv
    folder: Path
    ledger: Path
    fake: _Fake

    def run(self, limit: str = "0.15") -> int:
        return paid_trial.main(
            ["--data-dir", str(self.folder), "--run-limit", limit],
            env=self.env,
            client_factory=self.fake.factory,
            ledger_file=self.ledger,
        )

    @property
    def out(self) -> str:
        assert isinstance(self.env.stdout, io.StringIO)
        return self.env.stdout.getvalue()

    @property
    def err(self) -> str:
        assert isinstance(self.env.stderr, io.StringIO)
        return self.env.stderr.getvalue()

    def line(self, check: str) -> str:
        """What the output says for one check: `YES...` or `NO...`."""
        found = [one for one in self.out.splitlines() if one.startswith(check + ": ")]
        assert len(found) == 1, f"no single line for {check}: {self.out}{self.err}"
        return found[0].removeprefix(check + ": ")

    def total(self) -> Decimal:
        return Decimal(json.loads(self.ledger.read_text(encoding="utf-8"))["total_usd"])


@pytest.fixture
def trial(
    tmp_path: Path, recorded: dict[tuple[str, str], str], monkeypatch: pytest.MonkeyPatch
) -> _Trial:
    def no_socket(*args: object, **kwargs: object) -> None:
        raise AssertionError("a test opened a socket")

    monkeypatch.setattr(socket, "socket", no_socket)
    backend = InMemoryPasswordBackend()
    KeyringSecretStore(service_prefix=SEPARATE_SERVICE_PREFIX, backend=backend).put_secret(
        "openrouter", KEY
    )
    # The normal places of the person. The command must leave them as they are.
    env = make_env(tmp_path / "normal", backend=backend)
    ledger = tmp_path / "ledger" / "paid-run-total.json"
    ledger.parent.mkdir()
    ledger.write_text(json.dumps({"total_usd": str(START)}), encoding="utf-8")
    return _Trial(env=env, folder=tmp_path / "trial", ledger=ledger, fake=_Fake(recorded))


def _assert_refused(trial: _Trial, code: int, words: str) -> None:
    assert code != 0
    assert trial.fake.requests == []
    assert words in trial.err
    assert trial.err.count("\n") == 1, "a refusal is one line"
    assert trial.out == ""


def _texts(request: AiRequest) -> str:
    return "\n".join(message.text for message in request.messages)


# --- the whole run


def test_the_whole_run_says_yes_to_every_check(trial: _Trial) -> None:
    code = trial.run()
    assert [trial.line(check)[:3] for check in CHECKS] == ["YES"] * len(CHECKS), trial.out
    assert (code, trial.err) == (0, "")
    assert trial.line("Position 10 label") == "YES, walk_away"
    assert (trial.folder / "result.txt").read_text(encoding="utf-8") == trial.out
    steps = [request.step for request in trial.fake.requests]
    assert [steps.count(one) for one in ("rewrite", "new_clause", "message_rewrite")] == [1, 1, 1]
    notes = [one for one in trial.fake.requests if paid_trial.NOTE in _texts(one)]
    assert {(one.prompt_id, _call_key(one)) for one in notes} == {("words_text_v2", "10")}


def test_the_output_holds_no_money_no_key_and_no_hidden_name(trial: _Trial) -> None:
    trial.run()
    shown = trial.out + trial.err
    assert not re.search(r"[$£€]|\d\.\d|usd", shown.replace("11.1", ""), re.IGNORECASE)
    assert KEY not in shown
    assert not [name for name in NAMES if name in shown]


def test_the_run_uses_only_the_given_folder_and_ledger(trial: _Trial, tmp_path: Path) -> None:
    before = trial.env.settings_path.read_bytes()
    trial.run()
    assert trial.total() == START + COST * len(trial.fake.requests)
    assert list(tmp_path.rglob("paid-run-total.json")) == [trial.ledger]
    assert trial.env.settings_path.read_bytes() == before
    assert not (tmp_path / "normal" / "data").exists()
    settings = load_settings(paid_trial.trial_places(trial.folder).settings_path)
    assert settings.data_dir == str(trial.folder / "data")
    assert settings.send_why_notes is True


def test_the_contract_keeps_the_line_ends_of_the_sample(
    trial: _Trial, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Windows writes a text file with other line ends, and the app then finds no party in it.
    def as_windows_does(path: Path, text: str, encoding: str) -> int:
        return path.write_bytes(text.replace("\n", "\r\n").encode(encoding))

    monkeypatch.setattr(Path, "write_text", as_windows_does)

    assert trial.run() == 0, trial.out + trial.err


def test_a_folder_that_the_app_opened_before_keeps_its_settings(trial: _Trial) -> None:
    places = paid_trial.trial_places(trial.folder)
    places.settings_path.parent.mkdir(parents=True)
    saved = {"data_dir": str(places.data_dir), "theme": "dark", "welcome_done": True}
    places.settings_path.write_text(json.dumps(saved), encoding="utf-8")
    app = replace(
        trial.env, settings_path=places.settings_path, password_prefix=SEPARATE_SERVICE_PREFIX
    )
    with open_engine(app) as engine:
        # The practice review sends nothing, so it is no first run.
        open_practice(engine.store, app.clock.now(), new_record_id)
    assert trial.run() == 0, trial.out + trial.err
    settings = load_settings(places.settings_path)
    assert (settings.theme, settings.welcome_done) == ("dark", True)


# --- the refusals, each with no call


def test_a_second_start_is_refused(trial: _Trial) -> None:
    assert trial.run() == 0
    trial.fake.requests.clear()
    assert isinstance(trial.env.stdout, io.StringIO)
    trial.env.stdout.truncate(0)
    trial.env.stdout.seek(0)
    _assert_refused(trial, trial.run(), "already holds a review")


def test_no_saved_key_is_refused(trial: _Trial) -> None:
    trial.env = replace(trial.env, password_backend=InMemoryPasswordBackend())
    _assert_refused(trial, trial.run(), f"--data-dir {trial.folder}")
    assert not trial.folder.exists()


def test_the_normal_key_of_the_person_does_not_count(trial: _Trial) -> None:
    backend = InMemoryPasswordBackend()
    KeyringSecretStore(backend=backend).put_secret("openrouter", KEY)
    trial.env = replace(trial.env, password_backend=backend)
    _assert_refused(trial, trial.run(), "no key")


def test_a_folder_that_the_app_uses_is_refused(trial: _Trial) -> None:
    places = paid_trial.trial_places(trial.folder)
    places.settings_path.parent.mkdir(parents=True)
    places.settings_path.write_text(json.dumps({"data_dir": str(places.data_dir)}), "utf-8")
    app = replace(
        trial.env, settings_path=places.settings_path, password_prefix=SEPARATE_SERVICE_PREFIX
    )
    with open_engine(app):
        _assert_refused(trial, trial.run(), "is open in the app")


def test_a_folder_whose_settings_name_another_store_is_refused(
    trial: _Trial, tmp_path: Path
) -> None:
    places = paid_trial.trial_places(trial.folder)
    places.settings_path.parent.mkdir(parents=True)
    places.settings_path.write_text(json.dumps({"data_dir": str(tmp_path / "other")}), "utf-8")
    _assert_refused(trial, trial.run(), "another data folder")
    assert not (tmp_path / "other").exists()


def test_a_run_limit_above_the_agreed_one_is_refused(trial: _Trial) -> None:
    _assert_refused(trial, trial.run("0.1501"), "run limit")


@pytest.mark.parametrize("content", [None, "not json", '{"total_usd": "1.923923969"}'])
def test_a_missing_or_wrong_ledger_is_refused(trial: _Trial, content: str | None) -> None:
    if content is None:
        trial.ledger.unlink()
    else:
        trial.ledger.write_text(content, encoding="utf-8")
    _assert_refused(trial, trial.run(), "total of the paid runs")
    assert trial.ledger.exists() is (content is not None)


# --- position 10, the note and the Resume


def test_an_unsure_position_10_still_prints_every_check(trial: _Trial) -> None:
    trial.fake.scripted[("judge", "10")] = UNSURE
    assert trial.run() != 0
    assert trial.line("Position 10 label") == "NO: unsure"
    assert trial.line("A note was sent") == "NO: position 10 is unsure"
    others = [one for one in CHECKS if one not in ("Position 10 label", "A note was sent")]
    assert [trial.line(one)[:3] for one in others] == ["YES"] * len(others), trial.out


def test_a_finished_call_that_goes_out_again_gives_no(
    trial: _Trial, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The engine forgets its finished calls, so the Resume sends them a second time.
    monkeypatch.setattr(runner, "_same_call_hashes", lambda request: frozenset())
    assert trial.run() != 0
    assert trial.line("No finished call was sent again").startswith("NO")


def test_a_note_in_another_request_gives_no(trial: _Trial, monkeypatch: pytest.MonkeyPatch) -> None:
    real = runner._StepAiCaller._call_once

    def with_note(self: runner._StepAiCaller, request: AiRequest, *, attempt: int) -> AiReply:
        if request.step == "clause_type":
            last = request.messages[-1]
            leaked = replace(last, text=last.text + "\n" + paid_trial.NOTE)
            request = replace(request, messages=(*request.messages[:-1], leaked))
        return real(self, request, attempt=attempt)

    monkeypatch.setattr(runner._StepAiCaller, "_call_once", with_note)
    assert trial.run() != 0
    assert trial.line("No other request holds a note").startswith("NO")
    assert trial.line("A note was sent") == "YES"


def test_a_hidden_name_in_a_request_gives_no(
    trial: _Trial, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = runner._StepAiCaller._call_once

    def with_name(self: runner._StepAiCaller, request: AiRequest, *, attempt: int) -> AiReply:
        if request.step == "clause_type":
            last = request.messages[-1]
            leaked = replace(last, text=last.text + "\nKarim Benali")
            request = replace(request, messages=(*request.messages[:-1], leaked))
        return real(self, request, attempt=attempt)

    monkeypatch.setattr(runner._StepAiCaller, "_call_once", with_name)
    assert trial.run() != 0
    assert trial.line("No hidden name in any request").startswith("NO")
    assert "Karim" not in trial.out


class _MarksCommonWords:
    """A detector that also marks common words once, as the real one does on the sample."""

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        words = (("Schedule", PlaceholderKind.PERSON), ("VAT", PlaceholderKind.COMPANY))
        found = [(text.find(word), word, kind) for word, kind in words]
        return tuple(
            PiiSuggestion(span=Span(start=at, end=at + len(word)), kind=kind, source=PiiSource.NER)
            for at, word, kind in found
            if at != -1
        )


def test_a_common_word_that_the_detector_marked_is_no_leak(trial: _Trial) -> None:
    trial.env = replace(trial.env, detector=_MarksCommonWords(), detector_name="marks")
    trial.run()
    line = trial.line("No hidden name in any request")
    assert line.startswith("YES"), line
    assert line.endswith(", 2 common words left out")


def test_a_party_is_looked_for_even_when_the_contract_still_sends_it() -> None:
    text = "Karim signs. Schedule 1."
    entities = (
        PlaceholderEntity(
            id="p1", kind=PlaceholderKind.PERSON, number=1, spans=(Span(start=0, end=5),)
        ),
        PlaceholderEntity(
            id="p2", kind=PlaceholderKind.PERSON, number=2, spans=(Span(start=13, end=21),)
        ),
    )
    found = hidden_names(entities, text, "Karim signs Schedule 2", "", {"Karim"})
    assert (found.items, found.left_out) == (("Karim",), 1)


def test_a_writing_step_with_no_wording_and_no_reason_gives_no(trial: _Trial) -> None:
    trial.fake.answer = (  # type: ignore[method-assign]
        lambda request, real=trial.fake.answer: (  # type: ignore[misc]
            '{"message": ""}' if request.step == "message_rewrite" else real(request)
        )
    )
    assert trial.run() != 0
    assert trial.line("Message rewrite").startswith("NO")


# --- a stop in the middle


def test_the_run_limit_stops_the_review(trial: _Trial) -> None:
    code = trial.run(str(COST * 20))
    assert code != 0
    assert len(trial.fake.requests) == 20
    assert "The spend limit stopped the run. Nothing was started again." in trial.err
    assert "Finished: the draft, Cancel." in trial.err


def test_the_run_limit_stops_a_writing_step(trial: _Trial) -> None:
    def dear_rewrite(request: AiRequest) -> None:
        # The first writing call is the last one that the limit lets through.
        if request.step == "rewrite":
            trial.fake.scripted[("rewrite", "*")] = SCRIPTED[("rewrite", "*")]

    trial.fake.before = dear_rewrite
    assert trial.run() == 0
    writing = [one.step for one in trial.fake.requests].index("rewrite")
    again = _Trial(
        env=replace(trial.env, stdout=io.StringIO(), stderr=io.StringIO()),
        folder=trial.folder.with_name("trial-2"),
        ledger=trial.ledger,
        fake=_Fake(trial.fake.record),
    )
    assert again.run(str(COST * writing)) != 0
    assert "rewrite" not in [one.step for one in again.fake.requests]
    assert "The spend limit stopped the run." in again.err
    assert "Finished: the draft, Cancel, the review." in again.err


@pytest.mark.parametrize(
    ("error", "words"),
    [
        (InvalidApiKeyError({"step": "judge"}), "The AI service refused the key."),
        (NetworkUnavailableError({"step": "judge"}), "There is no internet connection."),
    ],
)
def test_a_failed_call_ends_the_run(trial: _Trial, error: Exception, words: str) -> None:
    def fail(request: AiRequest) -> None:
        if request.step == "judge":
            raise error

    trial.fake.before = fail
    assert trial.run() != 0
    assert words in trial.err
    assert [one.step for one in trial.fake.requests].count("judge") == 1
    assert (trial.folder / "result.txt").read_text(encoding="utf-8") == trial.err


@pytest.mark.parametrize("step", ["judge", "rewrite"])
def test_ctrl_c_ends_the_run(trial: _Trial, step: str) -> None:
    def ctrl_c(request: AiRequest) -> None:
        if request.step == step:
            _thread.interrupt_main()
            time.sleep(1)  # the answer of the call comes after the cancel

    trial.fake.before = ctrl_c
    assert trial.run() == 6
    assert "You stopped the run. Nothing was started again." in trial.err
    assert trial.fake.requests[-1].step == step, "another call started after Ctrl+C"


def test_a_fault_of_the_tool_still_says_what_is_finished(
    trial: _Trial, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> None:
        raise ValueError("Karim Benali")

    monkeypatch.setattr(paid_trial, "hidden_check", broken)
    assert trial.run() == 1
    assert "A fault in the tool stopped the run (ValueError)." in trial.err
    assert "the message rewrite." in trial.err
    assert "Karim" not in trial.err


def test_too_few_calls_for_a_cancel_ends_the_run(
    trial: _Trial, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(paid_trial, "CANCEL_AFTER_CALLS", 1000)
    assert trial.run() != 0
    assert "Cancel" in trial.err
    assert "rewrite" not in [one.step for one in trial.fake.requests]


# --- the contract


def test_the_contract_changes_only_clauses_11_1_and_11_2() -> None:
    old = SAMPLE_CONTRACT.read_text(encoding="utf-8").splitlines()
    new = paid_trial.trial_contract(SAMPLE_CONTRACT.read_text(encoding="utf-8")).splitlines()
    at = next(index for index, line in enumerate(old) if line.startswith("11.1 "))
    assert new[at] == f"11.1 {CLEAR} under or in connection with this Agreement."
    assert new == [*old[:at], new[at], *old[at + 2 :]]


@pytest.mark.parametrize("times", [0, 2])
def test_a_sample_with_other_words_is_refused(times: int) -> None:
    text = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    line = next(one for one in text.splitlines() if one.startswith("11.1 "))
    with pytest.raises(paid_trial.TrialRefused):
        paid_trial.trial_contract(text.replace(line, "\n".join([line] * times)))


def test_a_clause_that_names_an_outside_document_is_found() -> None:
    text = SAMPLE_CONTRACT.read_text(encoding="utf-8")
    assert paid_trial.names_an_outside_document(text)
    assert not paid_trial.names_an_outside_document(paid_trial.trial_contract(text))


# --- the link


def test_a_request_to_a_closed_engine_does_not_hang(trial: _Trial) -> None:
    link = EngineLink(trial.env, lambda prompt: "")
    link.request("hello", {"app_version": "t"})
    link.close()
    with pytest.raises(Exception, match="engine_gone"):
        link.request("get_settings", {})
