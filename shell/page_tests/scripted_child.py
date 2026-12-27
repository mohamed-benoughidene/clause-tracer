"""The engine in a child process with scripted AI answers, for the journey tests (S12D-M4-T7).

Input:   a temporary folder, and a JSON file of scripted answers: {step: [reply text, ...]}.
Output:  the exit code of the session.
Effects: runs the real `serve` over the standard streams. Every AI request is appended to
         `ai-requests.jsonl` in the folder before it is answered.

This is a test helper. Nothing in the app imports it, and the app gains no way to script
or to send. A saved reply with the same request hash comes first. Only when there is none,
a scripted step gets its next answer; when none is left, the call fails with the step name.
"""

import dataclasses
import json
import re
import sys
import threading
import time
from pathlib import Path

from keyring.errors import PasswordDeleteError

from clause_tracer.checking.tests.scripted_ai import ScriptedAi
from clause_tracer.cli.pipeline import NoDetector
from clause_tracer.cli.serve.command import serve
from clause_tracer.cli.serve.sample_replies import sample_recordings
from clause_tracer.cli.settings_file import settings_path
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import (
    AiReply,
    AiRequest,
    NetworkUnavailableError,
    PiiSource,
    PiiSuggestion,
    PlaceholderKind,
    ReplayAiClient,
    Span,
    UnrecordedRequest,
    canonical_json_bytes,
)

REQUEST_LOG = "ai-requests.jsonl"
PLANTED_NAMES = "planted.json"
PASSWORDS = "passwords.json"


class NamesDetector:
    """A detector that finds the planted names in a text, as a person (the detector port)."""

    def __init__(self, names: list[str]) -> None:
        self._names = names

    def find(self, text: str) -> tuple[PiiSuggestion, ...]:
        found: list[PiiSuggestion] = []
        for name in self._names:
            start = text.find(name)
            while start != -1:
                found.append(
                    PiiSuggestion(
                        span=Span(start=start, end=start + len(name)),
                        kind=PlaceholderKind.PERSON,
                        source=PiiSource.NER,
                    )
                )
                start = text.find(name, start + len(name))
        return tuple(found)


INSTRUCTION_PLACEHOLDER = "{{instruction_placeholder}}"
# A script may hold this key: [milliseconds]. Every AI call then waits that long (a slow answer).
DELAY_KEY = "__delay_ms"
PLACEHOLDER_IN_TEXT = re.compile(r"\u27e6[^\u27e7]*\u27e7")


REWORDED_MESSAGE = "{{reworded_message}}"


def _reworded_message(request: AiRequest) -> str:
    """The message of the request, reworded in one place and with every line kept.

    The message is the text between `<<<MESSAGE` and `MESSAGE>>>` in the user's note. The
    reply changes one sentence and keeps each line, each placeholder and each marker.
    """

    body = json.loads(canonical_json_bytes(request))
    text = "\n".join(message["text"] for message in body["messages"])
    message = text.split("<<<MESSAGE\n", 1)[1].split("\nMESSAGE>>>", 1)[0]
    reworded = message.replace("Before I sign,", "Before I sign the contract,")
    return json.dumps({"message": reworded}, ensure_ascii=False)


def _with_placeholder(reply: AiReply, request: AiRequest) -> AiReply:
    """Put the placeholder of the user's instruction where a scripted reply names it.

    A scripted reply may hold `{{instruction_placeholder}}`. It is replaced by the first
    placeholder of the instruction line of this request, so the reply copies what the
    request holds, and never a name.
    """

    if reply.text == REWORDED_MESSAGE:
        text = _reworded_message(request)
        return dataclasses.replace(reply, text=text, raw_body=text.encode("utf-8"))
    if INSTRUCTION_PLACEHOLDER not in reply.text:
        return reply
    body = json.loads(canonical_json_bytes(request))
    texts = [message["text"] for message in body["messages"]]
    instruction = "\n".join(texts).split("Instruction from the user: ", 1)[-1]
    found = PLACEHOLDER_IN_TEXT.search(instruction)
    if found is None:
        raise AssertionError("the instruction holds no placeholder to copy")
    text = reply.text.replace(INSTRUCTION_PLACEHOLDER, found.group(0))
    return dataclasses.replace(reply, text=text, raw_body=text.encode("utf-8"))


class ScriptingClient:
    """An AI client: scripted steps get their next answer, the rest replay the saved replies."""

    def __init__(self, script: dict[str, list[str]], log: Path) -> None:
        self._delay_s = int(script.get(DELAY_KEY, [0])[0]) / 1000
        script = {step: items for step, items in script.items() if step != DELAY_KEY}
        self._scripted_steps = frozenset(script)
        self._scripted = ScriptedAi(script)
        self._replay = ReplayAiClient(sample_recordings())
        self._log = log
        self._lock = threading.Lock()

    def complete(self, request: AiRequest) -> AiReply:
        with self._lock:
            self._record(request)
            if self._delay_s > 0:
                time.sleep(self._delay_s)
            return self._answer(request)

    def _answer(self, request: AiRequest) -> AiReply:
        # A saved reply with the same request hash comes first. Only when there is none,
        # a scripted step gets its next scripted answer. Otherwise the request fails.
        try:
            return self._replay.complete(request)
        except UnrecordedRequest:
            if request.step in self._scripted_steps:
                return _with_placeholder(self._scripted.complete(request), request)
            raise NetworkUnavailableError({"step": request.step}) from None

    def _record(self, request: AiRequest) -> None:
        line = {
            "step": request.step,
            "scripted": request.step in self._scripted_steps,
            "request": json.loads(canonical_json_bytes(request)),
        }
        with self._log.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")


class FilePasswords:
    """A password backend that keeps its passwords in a file of the test folder.

    The in-memory backend of the tests is lost when the engine ends, so a new engine on the
    same folder could not read its key. This file keeps them for the next engine (test only).
    """

    def __init__(self, path: Path) -> None:
        self._path = path

    def _load(self) -> dict[str, str]:
        return json.loads(self._path.read_text(encoding="utf-8")) if self._path.exists() else {}

    def _save(self, data: dict[str, str]) -> None:
        self._path.write_text(json.dumps(data), encoding="utf-8")

    def get_password(self, service: str, username: str) -> str | None:
        return self._load().get(f"{service}\n{username}")

    def set_password(self, service: str, username: str, password: str) -> None:
        data = self._load()
        data[f"{service}\n{username}"] = password
        self._save(data)

    def delete_password(self, service: str, username: str) -> None:
        data = self._load()
        if data.pop(f"{service}\n{username}", None) is None:
            raise PasswordDeleteError("No such password!")
        self._save(data)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0])
    script = json.loads(Path(args[1]).read_text(encoding="utf-8"))
    client = ScriptingClient(script, folder / REQUEST_LOG)
    planted = folder / PLANTED_NAMES
    names = json.loads(planted.read_text(encoding="utf-8")) if planted.exists() else []
    detector = NamesDetector(names) if names else NoDetector()
    env = make_env(
        folder,
        ai_client=client,
        detector=detector,
        backend=FilePasswords(folder / PASSWORDS),
    )
    env = dataclasses.replace(env, settings_path=settings_path())
    return serve(env)


if __name__ == "__main__":
    raise SystemExit(main())
