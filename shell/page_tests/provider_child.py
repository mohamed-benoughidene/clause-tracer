"""The engine in a child process behind a pretend AI provider (S12D-M4-T7, points 3 and 6).

Input:   a temporary folder that holds `provider.json`, the control file of the test.
Output:  the exit code of the session; `provider-requests.jsonl` in the folder.
Effects: runs the real `serve` over the standard streams. No request leaves the computer.

The app's own OpenRouter client is used, with its tries and its errors. Only the wire under it
is replaced: each request ends in `_Provider`, which writes the exact body to the log and then
answers as the control file says. The file is read again for each request, so a test can take
the internet away and give it back while the engine runs. A test helper: the app imports none
of this.

The control file holds:
  delay_ms   the wait before each answer
  answer     how many requests are answered before the fault starts (null: no fault)
  fault      `offline`, or an HTTP status with its body: {"status": 402, "error": {...}}
  good_key   the only key that is accepted, once `answer` requests are answered (null: every key)
  replies    answers that come before the saved ones, by step and call: {"judge__10": "..."}
  hold_step  the step whose requests wait until the test clears this value
  stop       ends the engine at once, as a killed app: {"sql", "holds", "skip", "when"}
"""

import dataclasses
import json
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import httpx2

from clause_tracer.adapters.openrouter import OpenRouterClient, check_key
from clause_tracer.adapters.storage.database import Database
from clause_tracer.cli.pipeline import NoDetector
from clause_tracer.cli.serve.command import serve
from clause_tracer.cli.serve.sample_replies import ROOT
from clause_tracer.cli.settings_file import settings_path
from clause_tracer.cli.tests.env_for_tests import make_env
from clause_tracer.core import AiClient, AiReply, AiRequest, CallInputs

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from scripted_child import PASSWORDS, PLANTED_NAMES, FilePasswords, NamesDetector  # noqa: E402

CONTROL = "provider.json"
PROVIDER_LOG = "provider-requests.jsonl"
BODIES = ROOT / "tests" / "fixtures" / "stage8" / "bodies"
CLAUSE_LINE = re.compile(r"^\[([^\]\n]+)\] ", re.MULTILINE)
OTHER_TYPE = "Other standard terms"
# The exit code of an engine that is stopped by the test.
KILLED = 9


def _control(folder: Path) -> dict[str, Any]:
    for left in reversed(range(20)):
        try:
            return dict(json.loads((folder / CONTROL).read_text(encoding="utf-8")))
        except PermissionError:  # Windows: the test replaces the file at this moment
            if left == 0:
                raise
            time.sleep(0.05)
    raise AssertionError("the loop returns or raises")


class _Bodies:
    """The hand-written replies of the Spec 14.5 sample, found by the step and the call.

    The replies that go by a batch of clauses are joined and then cut to the clauses that the
    request holds, so a longer contract, with other batches, gets the same answers for the
    same clauses. A clause that no reply names concerns no position.
    """

    def __init__(self) -> None:
        self._texts = {
            path.stem: path.read_text(encoding="utf-8") for path in sorted(BODIES.glob("*.json"))
        }
        self._matches = self._joined("match_clause__batch", "clauses")
        self._types = self._joined("clause_type__batch", "items")

    def _joined(self, start: str, field: str) -> dict[str, dict[str, Any]]:
        items: dict[str, dict[str, Any]] = {}
        for name, text in self._texts.items():
            if name.startswith(start):
                items.update({one["clause_id"]: one for one in json.loads(text)[field]})
        return items

    def reply(self, request: AiRequest, first: dict[str, str]) -> str:
        inputs = request.inputs
        assert isinstance(inputs, CallInputs)
        given = first.get(f"{request.step}__{inputs.call_key}")
        if given is not None:
            return given
        listed = CLAUSE_LINE.findall(request.messages[-1].text)
        if request.step == "match_clause":
            clauses = [self._matches[one] for one in listed if one in self._matches]
            return json.dumps({"clauses": clauses})
        if request.step == "clause_type":
            other = {"type": OTHER_TYPE}
            items = [{**self._types.get(one, other), "clause_id": one} for one in listed]
            return json.dumps({"items": items})
        name = f"{request.step}__{inputs.call_key}__1"
        if name not in self._texts:
            raise AssertionError(f"the provider has no reply for {name}")
        return self._texts[name]


class _Provider(httpx2.BaseTransport):
    """The far end of the wire: it logs each request, then answers or fails."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._bodies = _Bodies()
        self._answered = 0
        self.request: AiRequest | None = None

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        control = _control(self._folder)
        time.sleep(int(control.get("delay_ms", 0)) / 1000)
        is_refused = self._refuses(control, request.headers["Authorization"])
        if request.url.path.endswith("/key"):
            if control.get("fault") == "offline" and control.get("answer") == 0:
                raise httpx2.ConnectError("no connection")
            return httpx2.Response(401 if is_refused else 200, json={})
        while self.request is not None and control.get("hold_step") == self.request.step:
            time.sleep(0.02)
            control = _control(self._folder)
        fault = control.get("fault") if self._is_over(control) else None
        answer = self._fault(fault) if fault is not None else None
        if is_refused:
            answer = httpx2.Response(401, json={"error": {"code": 401, "message": "No user"}})
        is_answered = fault is None and answer is None
        self._log(request, is_answered)
        if fault == "offline":
            raise httpx2.ConnectError("no connection")
        if answer is not None:
            return answer
        self._answered += 1
        assert self.request is not None
        return self._reply(self._bodies.reply(self.request, control.get("replies") or {}))

    def _refuses(self, control: dict[str, Any], sent: str) -> bool:
        good_key = control.get("good_key")
        is_from_the_start = control.get("answer") is None
        is_checked = is_from_the_start or self._is_over(control)
        return good_key is not None and is_checked and sent != f"Bearer {good_key}"

    def _is_over(self, control: dict[str, Any]) -> bool:
        limit = control.get("answer")
        return limit is not None and self._answered >= int(limit)

    def _fault(self, fault: Any) -> httpx2.Response | None:
        if fault == "offline":
            return None
        return httpx2.Response(int(fault["status"]), json={"error": fault.get("error", {})})

    def _reply(self, text: str) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={
                "id": f"pretend-{self._answered}",
                "model": "m1",
                "provider": "pretend",
                "choices": [{"finish_reason": "stop", "message": {"content": text}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0},
            },
        )

    def _log(self, request: httpx2.Request, is_answered: bool) -> None:
        line = {
            "step": self.request.step if self.request is not None else "",
            "answered": is_answered,
            "body": request.content.decode("utf-8"),
        }
        with (self._folder / PROVIDER_LOG).open("a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")


class _Client:
    """The app's OpenRouter client, one call at a time, over the pretend provider."""

    def __init__(self, provider: _Provider, key: Callable[[], str]) -> None:
        self._provider = provider
        self._lock = threading.Lock()
        # The waits between two tries are left out: they are tested beside the client.
        self._client = OpenRouterClient(key=key, transport=provider, sleep=lambda _seconds: None)

    def complete(self, request: AiRequest) -> AiReply:
        with self._lock:
            self._provider.request = request
            return self._client.complete(request)


def _end_at_save(folder: Path) -> None:
    """End this process at a write that the control file names, before or after the write.

    `sql` is the start of the statement, `holds` a part of it, and `skip` the number of such
    writes that pass first. Inside a transaction, "after" is before the
    COMMIT: the write is started and not finished.
    """

    execute = Database.execute
    seen = {"count": 0}

    def watched(
        self: Database, sql: str, parameters: Sequence[object] = ()
    ) -> list[tuple[Any, ...]]:
        stop = _control(folder).get("stop") if sql.startswith("INSERT") else None
        if stop is None or not sql.startswith(stop["sql"]) or stop["holds"] not in sql:
            return execute(self, sql, parameters)
        seen["count"] += 1
        if seen["count"] <= int(stop.get("skip", 0)):
            return execute(self, sql, parameters)
        if stop["when"] == "after":
            execute(self, sql, parameters)
        os._exit(KILLED)

    Database.execute = watched  # type: ignore[method-assign]


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = Path(args[0])
    provider = _Provider(folder)
    _end_at_save(folder)
    names = json.loads((folder / PLANTED_NAMES).read_text(encoding="utf-8"))

    def make_client(key: Callable[[], str]) -> AiClient:
        return _Client(provider, key)

    env = make_env(
        folder,
        detector=NamesDetector(names) if names else NoDetector(),
        backend=FilePasswords(folder / PASSWORDS),
    )
    env = dataclasses.replace(
        env,
        settings_path=settings_path(),
        make_ai_client=make_client,
        check_key=lambda key: check_key(key, transport=provider),
    )
    return serve(env)


if __name__ == "__main__":
    raise SystemExit(main())
