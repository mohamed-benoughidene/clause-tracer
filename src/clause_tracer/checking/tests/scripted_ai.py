"""A scripted AI client for unit tests (S8-M2-T5).

The app never imports this file. A test scripts a reply for each step, in
order, and can script an error class instead. Every request is kept, so a
test can check what the step sent.
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal

from clause_tracer.core import AiReply, AiRequest, ModelServiceError, Usage

ScriptedReply = str | type[ModelServiceError]


class ScriptedAi:
    """An AiClient that returns the scripted replies of each step, in order."""

    def __init__(self, replies: Mapping[str, Sequence[ScriptedReply]]) -> None:
        self._queues: dict[str, list[ScriptedReply]] = {
            step: list(items) for step, items in replies.items()
        }
        self.requests: list[AiRequest] = []

    def complete(self, request: AiRequest) -> AiReply:
        """Pop the next reply for this step, or raise the scripted error."""

        self.requests.append(request)
        queue = self._queues.get(request.step, [])
        if not queue:
            raise AssertionError(f"no scripted reply for step {request.step}")
        item = queue.pop(0)
        if isinstance(item, str):
            return AiReply(
                raw_body=item.encode(),
                text=item,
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
        raise item({"step": request.step})

    def unused(self) -> dict[str, int]:
        """The number of replies never popped, for each step that has some."""

        return {step: len(queue) for step, queue in self._queues.items() if queue}
