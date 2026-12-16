"""The AI client that a step sends through (S8-M4-T6).

A step never holds the raw client. It wraps the runner's caller in
CallerAiClient, so every request is saved under its hash by the caller, and
the step keeps only the AiClient shape that `checking` takes.
"""

from clause_tracer.cli.steps import AiCaller
from clause_tracer.core import AiReply, AiRequest


class CallerAiClient:
    """An AiClient that sends each request through the step's AI caller.

    The attempt is the 1-based count of the calls made through this adapter.
    It is only a label on the saved record and on CallFinished; the caller
    finds a saved reply by the hash of the request. Both tries of a cut call
    share one attempt.
    """

    def __init__(self, caller: AiCaller | None) -> None:
        if caller is None:
            raise ValueError("an AI step needs an AI caller")
        self._caller = caller
        self._calls = 0

    def complete(self, request: AiRequest) -> AiReply:
        """Send one request through the caller, and return its reply."""

        self._calls += 1
        return self._caller.call(lambda _settings: request, attempt=self._calls)
