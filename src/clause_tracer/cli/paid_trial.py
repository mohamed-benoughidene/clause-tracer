"""The one command of the second paid test of stage 12d (S12D-M4-T2). Only the owner starts it.

`python -m clause_tracer.cli.paid_trial --data-dir DIR --run-limit 0.15`

Input:   the data folder of the trial, and the limit of this run.
Output:  one line for each check, YES or NO, on standard output and in `DIR/result.txt`.
         The exit code is 0 only when every check is YES.
Raises:  nothing to the caller: a refusal or a stop is one plain sentence and an exit code.
Effects: real, paid AI calls behind the one spend guard, one review in DIR, and the running
         total of the paid runs. Every refusal comes before the first call.

It runs from source, because the installed engine has no spend guard. Every step is a request
of the engine protocol, the same as from the window. The output holds no money figure, no
contract text, no name and no key.
"""

import argparse
import contextlib
import dataclasses
import json
import sys
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, TextIO

import clause_tracer
import clause_tracer.ingest
from clause_tracer.adapters.keyring import SEPARATE_SERVICE_PREFIX
from clause_tracer.adapters.storage import DATABASE_FILE
from clause_tracer.adapters.storage.codec import decode
from clause_tracer.checking.trail import build_trail
from clause_tracer.cli._wiring import build_tool_env
from clause_tracer.cli.engine import Engine, keyring_store_of, open_engine, stored_key
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.keys import OPENROUTER_KEY_ID
from clause_tracer.cli.paid import ClientFactory, _limit, ledger_path
from clause_tracer.cli.paid_trial_checks import (
    Call,
    Check,
    HiddenNames,
    hidden_check,
    hidden_names,
    label_check,
    note_checks,
    private_check,
    resume_check,
    writing_check,
)
from clause_tracer.cli.paid_trial_link import GONE, EngineLink, EngineRefused
from clause_tracer.cli.practice import is_practice
from clause_tracer.cli.set_run import run_env
from clause_tracer.cli.settings_file import SETTINGS_FILE_NAME, load_settings
from clause_tracer.cli.spend_guard import SpendLedger
from clause_tracer.cli.starter import STARTER_FILE, STARTER_ID
from clause_tracer.core import (
    AiClient,
    AiReply,
    AiRequest,
    ClauseId,
    ClauseTracerError,
    Document,
    EngineBusyError,
    Evidence,
    KeyStoreState,
    ModelServiceError,
    Party,
    PlaceholderEntity,
    PositionId,
    RawKind,
    ReviewId,
    SentTextRecord,
    SpendLedgerError,
)
from clause_tracer.ingest import read_file, split_clauses
from clause_tracer.links import map_links

RUN_LIMIT: Final = Decimal("0.15")
"""The highest limit of this run that the owner agreed to."""
LEAST_TOTAL: Final = Decimal("1.923923970")
"""The running total after the first paid test. A ledger below it is not the real one."""
CANCEL_AFTER_CALLS: Final = 10
"""Cancel comes in the first AI step, so finished calls and open calls are on both sides."""
NOTE: Final = "A claim with no limit could cost me more than I earn in ten years."
"""The invented note of position 10. It holds no personal item, so the app may send it."""

SAMPLE: Final = Path(clause_tracer.ingest.__file__).parent / "samples" / "developer-agreement.txt"
OLD_CLAUSE: Final = (
    "11.1 The Developer's total liability is capped at the fees paid under this Agreement, "
    "except as set out in the Master Agreement.\n"
)
NEW_CLAUSE: Final = (
    "11.1 There is no limit on the Developer's total liability to the Agency under or in "
    "connection with this Agreement.\n"
)
REMOVED_CLAUSE: Final = "11.2 Neither party is liable for loss of profit or any indirect loss.\n"
CONTRACT_FILE: Final = "paid-trial-contract.txt"
RESULT_FILE: Final = "result.txt"
STOPPED_BY_USER: Final = "You stopped the run."
YOUR_ROLE: Final = "the Developer"

_STOPPED: Final[Mapping[str, str]] = {
    "spend_limit_reached": "The spend limit stopped the run.",
    "spend_ledger_unreadable": "The file with the total of the paid runs stopped the run.",
    "no_cost_reported": "The AI service sent a reply with no cost, so the run stopped.",
    "invalid_api_key": "The AI service refused the key.",
    "no_credit": "The key has no credit left.",
    "network_unavailable": "There is no internet connection.",
    "engine_busy": "The app opened the folder, so the run stopped.",
}


class TrialRefused(Exception):
    """The run does not start. The message is one plain sentence."""


class _TrialStopped(Exception):
    """The run stopped in the middle. The message is one plain sentence."""

    def __init__(self, sentence: str, exit_code: ExitCode) -> None:
        super().__init__(sentence)
        self.exit_code = exit_code


@dataclass(frozen=True, slots=True, kw_only=True)
class TrialPlaces:
    """The places of one data folder, the same as with `--data-dir` of the app."""

    settings_path: Path
    data_dir: Path
    default_data_dir: Path


def trial_places(folder: Path) -> TrialPlaces:
    """Where the app keeps the settings and the data of a folder (shell, `lifecycle.py`).

    `src` never imports the shell, so the places stand here again. A test of the shell
    compares both.
    """

    app_name = "Clause Tracer" if sys.platform == "win32" else "clause-tracer"
    return TrialPlaces(
        settings_path=folder / "config" / app_name / SETTINGS_FILE_NAME,
        data_dir=folder / "data",
        default_data_dir=folder / app_name,
    )


def trial_contract(sample: str) -> str:
    """The Spec 14.5 sample with a clear walk-away in clause 11.1, and no clause 11.2."""

    for line in (OLD_CLAUSE, REMOVED_CLAUSE):
        if sample.count(line) != 1:
            raise TrialRefused("The sample contract does not hold the clause to change just once.")
    return sample.replace(OLD_CLAUSE, NEW_CLAUSE).replace(REMOVED_CLAUSE, "")


def names_an_outside_document(contract: str) -> bool:
    """True when code would make a label on clause 11.1 unsure for a document that is not here."""

    document = read_file(contract.encode("utf-8"), name=CONTRACT_FILE)
    clauses = split_clauses(document)
    clause = next(one for one in clauses if one.id == "11.1")
    trail = build_trail(
        evidence=Evidence(
            clause_id=ClauseId("11.1"), sentence_ids=(), quote=clause.span, placed=True
        ),
        link_map=map_links(document, clauses),
        clauses=clauses,
        subject_of={},
        position_id=PositionId("10"),
    )
    return bool(trail.outside_documents)


# --- the refusals: all of them before the first call


def _check_ledger(path: Path) -> None:
    """The real ledger is there and holds what the earlier paid runs spent."""

    refused = TrialRefused(
        "The file with the total of the paid runs is missing or not the real one."
    )
    if not path.is_file():
        raise refused
    try:
        total = SpendLedger(path).total()
    except SpendLedgerError:
        raise refused from None
    if total < LEAST_TOTAL:
        raise refused


def _no_key(folder: Path) -> TrialRefused:
    return TrialRefused(
        f"There is no key for this folder. Open the app once with --data-dir {folder}, "
        "add the key in Settings and close the app."
    )


def _write_settings(places: TrialPlaces) -> None:
    """Write the settings file as the app does: what is saved already stays."""

    path = places.settings_path
    kept = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"data_dir": str(places.data_dir), **kept}), encoding="utf-8")


def _check_folder(env: CliEnv, folder: Path, places: TrialPlaces) -> None:
    """Refuse a folder with no key, with a review, or in use. It makes no call."""

    has_store = (places.data_dir / DATABASE_FILE).exists()
    if not has_store:
        keys = keyring_store_of(env)
        has_key = (
            keys.state() is KeyStoreState.READY and keys.get_secret(OPENROUTER_KEY_ID) is not None
        )
        if not has_key:
            raise _no_key(folder)
    _write_settings(places)
    if Path(load_settings(places.settings_path).data_dir) != places.data_dir:
        raise TrialRefused("The settings of this folder name another data folder.")
    try:
        with open_engine(env) as engine:
            reviews = [one for one in engine.store.list_reviews() if not is_practice(one)]
            if reviews:
                raise TrialRefused("This folder already holds a review. Use a new folder.")
            if stored_key(engine.opened) is None:
                raise _no_key(folder)
    except EngineBusyError:
        raise TrialRefused("This folder is open in the app. Close the app first.") from None


# --- the calls that the tool keeps


@dataclass(slots=True)
class _CallLog:
    """Every request of the run, in order, with the part of the run that made it."""

    calls: list[Call] = field(default_factory=list)
    part: str = "review"
    on_finished: Callable[[int], None] = lambda count: None

    def of(self, part: str) -> list[Call]:
        return [call for call in self.calls if call.part == part]


class _KeptCalls:
    """An `AiClient` that keeps each request, outside the spend guard."""

    def __init__(self, inner: AiClient, log: _CallLog) -> None:
        self._inner = inner
        self._log = log

    def complete(self, request: AiRequest) -> AiReply:
        call = Call(request=request, part=self._log.part)
        self._log.calls.append(call)
        reply = self._inner.complete(request)
        call.finished = True
        self._log.on_finished(sum(1 for one in self._log.of(call.part) if one.finished))
        return reply


def _with_log(env: CliEnv, log: _CallLog) -> CliEnv:
    guarded = env.make_ai_client
    if guarded is None:
        raise ValueError("the env has no spend guard")

    def make(key: Callable[[], str]) -> AiClient:
        return _KeptCalls(guarded(key), log)

    return dataclasses.replace(env, make_ai_client=make)


# --- the run


@dataclass(slots=True)
class _Trial:
    """One run: what it opened, what it finished, and what the checks need."""

    env: CliEnv
    folder: Path
    passphrase: Callable[[str], str]
    log: _CallLog
    review_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    link: EngineLink | None = None
    finished: list[str] = field(default_factory=list)
    notes: dict[str, str] = field(default_factory=dict)
    parties: list[dict[str, Any]] = field(default_factory=list)

    def open(self) -> None:
        self.link = EngineLink(self.env, self.passphrase)
        self.ask("hello")

    def close(self) -> None:
        link, self.link = self.link, None
        if link is not None and not link.close():
            raise EngineRefused(GONE)

    def ask(self, method: str, **params: object) -> dict[str, Any]:
        if self.link is None:
            raise EngineRefused(GONE)
        return self.link.request(method, params)

    def wait_for_the_run(self) -> str:
        """The end of the run on the engine: ready, or the code that stopped it."""

        if self.link is None:
            raise EngineRefused(GONE)
        event = self.link.next_event({"review_ready", "review_interrupted", "review_failed"})
        return "ready" if event["event"] == "review_ready" else str(event["code"])

    def run(self, contract: Path) -> list[Check]:
        self._switch_the_notes_on()
        self._make_the_draft(contract)
        finished = self._start_and_cancel()
        self._resume()
        view = self.ask("get_review_view", review_id=self.review_id)["view"]
        clause, position, message = self._write(view)
        self.close()
        level = next(str(one["level"]) for one in view["positions"] if one["position_id"] == "10")
        calls = self.log.calls
        return [
            Check(name="Review ready to check", passed=True),
            resume_check(finished, self.log.of("resume")),
            label_check(level),
            *note_checks(calls, self.notes, level),
            writing_check("Clause rewrite", clause),
            writing_check("New clause", position),
            writing_check("Message rewrite", message),
            private_check(calls),
            hidden_check(calls, self._hidden_names()),
        ]

    def _switch_the_notes_on(self) -> None:
        """Turn the switch on, start the engine again, and read it back."""

        self.open()
        self.ask("set_settings", send_why_notes=True)
        self.close()
        self.open()
        if self.ask("get_settings")["settings"]["send_why_notes"] is not True:
            raise _TrialStopped("The switch for the notes did not stay on.", ExitCode.BUG)

    def _save_the_playbook(self) -> str:
        """A copy of the starter, with the invented note on position 10."""

        file = json.loads(self.ask("get_playbook", playbook_id=str(STARTER_ID))["file"])
        file["name"] = "Paid test"
        for position in file["positions"]:
            if position["id"] == "10":
                position["why_note"] = NOTE
        self.notes = {one["id"]: one["why_note"] for one in file["positions"] if one["why_note"]}
        playbook_id = uuid.uuid4().hex
        self.ask("save_playbook", playbook_id=playbook_id, file=json.dumps(file))
        return playbook_id

    def _make_the_draft(self, contract: Path) -> None:
        """The draft, the parties of the contract, then both checks accepted."""

        playbook_id = self._save_the_playbook()
        self.ask(
            "create_draft",
            review_id=self.review_id,
            path=str(contract),
            playbook_id=playbook_id,
        )
        draft = self.ask("get_review", review_id=self.review_id)["review"]["draft"]
        self.parties = [
            {
                "name": one["name"],
                "address": one["address"],
                "yours": one["role"] == YOUR_ROLE,
            }
            for one in draft["parties"]["parties"]
        ]
        self.ask("update_draft", review_id=self.review_id, parties=self.parties)
        self.ask("update_draft", review_id=self.review_id, private_mode="on", confirm=True)
        self.finished.append("the draft")

    def _start_and_cancel(self) -> frozenset[str]:
        """Start the review and cancel it by the count of calls. Gives the finished calls."""

        def cancel_at_the_count(count: int) -> None:
            # This runs in the thread of the review, right after a call came back. So no other
            # call can start before the engine has the cancel.
            if count == CANCEL_AFTER_CALLS:
                self.ask("cancel", review_id=self.review_id)

        self.log.on_finished = cancel_at_the_count
        self.ask("start_review", review_id=self.review_id)
        end = self.wait_for_the_run()
        self.log.on_finished = lambda count: None
        if end == "ready":
            raise _TrialStopped(
                "The review ended before Cancel, so the Resume cannot be tested.", ExitCode.BUG
            )
        if end != "review_cancelled":
            raise EngineRefused(end)
        self.finished.append("Cancel")
        self.close()
        return frozenset(call.sha256 for call in self.log.calls if call.finished)

    def _resume(self) -> None:
        self.open()
        self.log.part = "resume"
        self.ask("resume_review", review_id=self.review_id)
        end = self.wait_for_the_run()
        if end != "ready":
            raise EngineRefused(end)
        self.finished.append("the review")

    def _write(
        self, view: Mapping[str, Any]
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any]]:
        """One clause rewrite, one new clause and one message rewrite, each asked for once."""

        self.log.part = "writing"
        clause_id = _clause_to_rewrite(view)
        clause = position = None
        if clause_id is not None:
            clause = self.ask("rewrite_clause", review_id=self.review_id, clause_id=clause_id)
            self.finished.append("the clause rewrite")
        if view["missing"]:
            position = self.ask(
                "write_new_clause",
                review_id=self.review_id,
                position_id=view["missing"][0]["position_id"],
            )
            self.finished.append("the new clause")
        message = self.ask("rewrite_message", review_id=self.review_id)
        self.finished.append("the message rewrite")
        return clause, position, message

    def _hidden_names(self) -> HiddenNames:
        """The items that the user's list hides, read from the store after the run."""

        with open_engine(dataclasses.replace(self.env, make_ai_client=None)) as engine:
            entities, document, sent = _stored(engine, ReviewId(self.review_id))
        given = [Party(**one) for one in self.parties]
        party_items = {text for one in given for text in (one.name, one.address) if text}
        return hidden_names(entities, document.text, sent.text, _app_words(), party_items)


def _stored(
    engine: Engine, review_id: ReviewId
) -> tuple[tuple[PlaceholderEntity, ...], Document, SentTextRecord]:
    confirmed = engine.store.load_raw(review_id, RawKind.CONFIRMED_PLACEHOLDERS)[-1]
    read = engine.store.load_latest_derived(review_id, "read")
    sent = engine.store.load_latest_derived(review_id, "sent_text")
    if read is None or sent is None:
        raise ValueError("a finished review has its text")
    return (
        decode(confirmed.payload, tuple[PlaceholderEntity, ...], part="confirmed_placeholders"),
        decode(read.output, Document, part="read"),
        decode(sent.output, SentTextRecord, part="sent_text"),
    )


def _app_words() -> str:
    """Everything the app itself can write in a request: the prompts and the starter files."""

    package = Path(clause_tracer.__file__).parent
    files = [*package.glob("*/prompt_files/*.*"), *STARTER_FILE.parent.iterdir()]
    return "\n".join(path.read_text(encoding="utf-8") for path in files if path.is_file())


def _clause_to_rewrite(view: Mapping[str, Any]) -> str | None:
    """The clause of position 10, else the first clause of a walk-away or unsure label."""

    positions = sorted(view["positions"], key=lambda one: one["position_id"] != "10")
    for one in positions:
        if one["level"] in ("walk_away", "unsure") and one["clause_ids"]:
            return str(one["clause_ids"][0])
    return None


# --- the command


def _remembered(ask: Callable[[str], str]) -> Callable[[str], str]:
    """Ask for the passphrase of a store once, because the run opens the store four times."""

    typed: list[str] = []

    def answer(prompt: str) -> str:
        if not typed:
            typed.append(ask(prompt))
        return typed[0]

    return answer


def _show(lines: Sequence[str], stream: TextIO, folder: Path) -> None:
    text = "".join(line + "\n" for line in lines)
    stream.write(text)
    stream.flush()
    (folder / RESULT_FILE).write_text(text, encoding="utf-8")


def _stop_for(code: str) -> _TrialStopped:
    sentence = _STOPPED.get(code, f"The run stopped. Code: {code}.")
    is_service = code in {error.code for error in ModelServiceError.__subclasses__()}
    return _TrialStopped(sentence, ExitCode.MODEL_SERVICE if is_service else ExitCode.LOCAL)


def _run_trial(trial: _Trial, contract: Path) -> list[Check]:
    """Run once. Every end that is not the last step becomes one `_TrialStopped`."""

    try:
        return trial.run(contract)
    except KeyboardInterrupt:
        # The engine gets the cancel first, so that the step in progress starts no other call.
        with contextlib.suppress(EngineRefused):
            trial.ask("cancel", review_id=trial.review_id)
        raise _TrialStopped(STOPPED_BY_USER, ExitCode.INTERRUPTED) from None
    except EngineRefused as refused:
        raise _stop_for(refused.code) from None
    except ClauseTracerError as error:
        raise _stop_for(error.code) from None
    except _TrialStopped:
        raise
    except Exception as error:
        # The money is spent already, so the owner still learns how far the run came.
        sentence = f"A fault in the tool stopped the run ({type(error).__name__})."
        raise _TrialStopped(sentence, ExitCode.BUG) from None
    finally:
        link = trial.link
        if link is not None:
            link.close()


def main(
    argv: Sequence[str] | None = None,
    *,
    env: CliEnv | None = None,
    client_factory: ClientFactory | None = None,
    ledger_file: Path | None = None,
) -> int:
    """Run the second paid test once. The keyword arguments are for tests."""

    parser = argparse.ArgumentParser(prog="python -m clause_tracer.cli.paid_trial")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--run-limit", type=_limit, required=True)
    args = parser.parse_args(argv)
    # The owner's real ledger, named before anything else. No setting of DIR can move it.
    ledger = ledger_file or ledger_path()
    chosen = env or build_tool_env()
    folder = args.data_dir.absolute()
    places = trial_places(folder)
    passphrase = _remembered(chosen.ask_passphrase)
    safe = dataclasses.replace(
        chosen,
        settings_path=places.settings_path,
        default_data_dir=places.default_data_dir,
        password_prefix=SEPARATE_SERVICE_PREFIX,
        ask_passphrase=passphrase,
        ai_client=None,
        make_ai_client=None,
        check_key=None,
        # The engine does not run in the main thread here, so Ctrl+C is handled by this tool.
        catch_ctrl_c=False,
    )
    try:
        if args.run_limit > RUN_LIMIT:
            raise TrialRefused("The run limit is higher than the one agreed for this test.")
        _check_ledger(ledger)
        text = trial_contract(SAMPLE.read_text(encoding="utf-8"))
        if names_an_outside_document(text):
            raise TrialRefused("Clause 11.1 names a document that is not here.")
        _check_folder(safe, folder, places)
    except TrialRefused as refused:
        chosen.stderr.write(f"{refused}\n")
        return int(ExitCode.USAGE)
    except ClauseTracerError as error:
        chosen.stderr.write(f"The folder cannot be used. Code: {error.code}.\n")
        return int(ExitCode.LOCAL)
    except KeyboardInterrupt:
        chosen.stderr.write(f"{STOPPED_BY_USER} Nothing was sent.\n")
        return int(ExitCode.INTERRUPTED)
    contract = folder / CONTRACT_FILE
    # As bytes, so that Windows does not change the line ends of the sample.
    contract.write_bytes(text.encode("utf-8"))
    log = _CallLog()
    # One guard for the whole run: each new engine session goes on with the same run limit.
    guarded = run_env(safe, args.run_limit, SpendLedger(ledger), client_factory)
    trial = _Trial(_with_log(guarded, log), folder, passphrase, log)
    try:
        checks = _run_trial(trial, contract)
    except _TrialStopped as stopped:
        done = ", ".join(trial.finished) or "nothing"
        lines = [f"{stopped} Nothing was started again.", f"Finished: {done}."]
        _show(lines, chosen.stderr, folder)
        return int(stopped.exit_code)
    _show([check.line() for check in checks], chosen.stdout, folder)
    return int(ExitCode.OK if all(check.passed for check in checks) else ExitCode.BUG)


if __name__ == "__main__":
    sys.exit(main())
