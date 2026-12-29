"""The AI call of the message rewrite, with its retry (S11-M4-T6)."""

from collections.abc import Mapping, Sequence
from typing import Final

from clause_tracer.checking.prompts import load_prompt
from clause_tracer.checking.reply_parser import ReplyParsed, parse_reply
from clause_tracer.checking.requests import CallSettings, build_request
from clause_tracer.core import (
    AiClient,
    CallInputs,
    ModelReplyInvalidError,
    PiiDetector,
    ScanContext,
)
from clause_tracer.outputs import (
    PROMPT_FILES,
    MessageProblem,
    MessageRewriteChecked,
    MessageRewriteRefused,
    MessageRewriteReply,
    check_message_rewrite,
    message_note,
)

MAX_TOKENS: Final[int] = 2000  # [Assumption]: the message cap is 3000 characters
BROKEN_NOTE: Final[str] = "The reply was not readable JSON. Write it again."
MAX_CALLS: Final[int] = 2
PROMPT_VERSION: Final[int] = 3  # version 3 adds the rules the checks enforce (S12D-M4-T2)
LINES_NOTE: Final[str] = (
    "Your last reply joined the lines of the message. "
    "Keep every line of the message on its own line."
)


def _keeps_lines(template_text: str, reply_text: str) -> bool:
    """True when the reply has at least half of the non-empty lines of the message sent."""

    sent = sum(1 for line in template_text.splitlines() if line.strip())
    kept = sum(1 for line in reply_text.splitlines() if line.strip())
    return 2 * kept >= sent


def request_message_rewrite(
    *,
    ai: AiClient,
    settings: CallSettings,
    call_key: str,
    slots: Mapping[str, str],
    template_text: str,
    quotes: Sequence[str],
    context: ScanContext,
    detector: PiiDetector,
) -> MessageRewriteChecked | MessageRewriteRefused:
    """Ask the AI to reword the message, and ask once more when the first try fails.

    Input:   the AI client; the call settings; the call key; the slots from
             `message_rewrite_slots`; the template text that fills the `message` slot
             (the same string); the quotes to keep; the scan context; the detector.
    Output:  `MessageRewriteChecked` for the first try that passes every check;
             after a second failed try, the `MessageRewriteRefused` of the last try
             (problem `UNREADABLE` for a reply that is not readable JSON).
    Raises:  a model-service error other than `ModelReplyInvalidError`.
    Effects: at most `MAX_CALLS` AI calls through `ai`, with the same call key.
    """

    prompt = load_prompt("message_rewrite", PROMPT_VERSION, folder=PROMPT_FILES)
    note: str | None = None
    unreadable = MessageRewriteRefused(problems=(MessageProblem.UNREADABLE,), findings=(), lost=())
    last = unreadable
    # A reply that passed every check but joined the lines is asked again once. When that
    # second try fails, the first passing reply is the result (S12D-M4-T5).
    passed: MessageRewriteChecked | None = None
    for attempt in range(MAX_CALLS):
        request = build_request(
            prompt=prompt,
            slots=slots,
            inputs=CallInputs(call_key=call_key),
            model=MessageRewriteReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )
        try:
            reply = ai.complete(request)
        except ModelReplyInvalidError:
            note = BROKEN_NOTE
            last = MessageRewriteRefused(
                problems=(MessageProblem.UNREADABLE,), findings=(), lost=()
            )
            continue
        parsed = parse_reply(MessageRewriteReply, reply.text)
        if not isinstance(parsed, ReplyParsed):
            note = BROKEN_NOTE
            last = MessageRewriteRefused(
                problems=(MessageProblem.UNREADABLE,), findings=(), lost=()
            )
            continue
        verdict = check_message_rewrite(
            template_text=template_text,
            reply_text=parsed.value.message,
            quotes=quotes,
            context=context,
            detector=detector,
        )
        if isinstance(verdict, MessageRewriteChecked):
            is_last_try = attempt == MAX_CALLS - 1
            if _keeps_lines(template_text, parsed.value.message) or is_last_try:
                return verdict
            passed = verdict
            note = LINES_NOTE
            continue
        note = message_note(verdict)
        last = verdict
    return passed if passed is not None else last
