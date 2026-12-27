"""The engine in a child process with scripted AI answers, for the journey tests (Part C).

Input:   a temporary folder, and a JSON file of scripted answers: {step: [reply text, ...]}.
Output:  the exit code of the session.
Effects: runs the real `serve` over the standard streams. Every AI request is appended to
         `ai-requests.jsonl` in the folder before it is answered.

This is a test helper. Nothing in the app imports it, and the app gains no way to script
or to send. A step with a scripted list gets its next answer; every other step gets the
saved reply with the same request hash, as with `--saved-replies`.
"""

import dataclasses
import json
import sys
import threading
from pathlib import Path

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


class ScriptingClient:
    """An AI client: scripted steps get their next answer, the rest replay the saved replies."""

    def __init__(self, script: dict[str, list[str]], log: Path) -> None:
        self._scripted_steps = frozenset(script)
        self._scripted = ScriptedAi(script)
        self._replay = ReplayAiClient(sample_recordings())
        self._log = log
        self._lock = threading.Lock()

    def complete(self, request: AiRequest) -> AiReply:
        with self._lock:
            self._record(request)
            if request.step in self._scripted_steps:
                return self._scripted.complete(request)
            try:
                return self._replay.complete(request)
            except UnrecordedRequest:
                raise NetworkUnavailableError({"step": request.step}) from None

    def _record(self, request: AiRequest) -> None:
        line = {
            "step": request.step,
            "scripted": request.step in self._scripted_steps,
            "request": json.loads(canonical_json_bytes(request)),
        }
        with self._log.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0])
    script = json.loads(Path(args[1]).read_text(encoding="utf-8"))
    client = ScriptingClient(script, folder / REQUEST_LOG)
    planted = folder / PLANTED_NAMES
    names = json.loads(planted.read_text(encoding="utf-8")) if planted.exists() else []
    detector = NamesDetector(names) if names else NoDetector()
    env = make_env(folder, ai_client=client, detector=detector)
    env = dataclasses.replace(env, settings_path=settings_path())
    return serve(env)


if __name__ == "__main__":
    raise SystemExit(main())
