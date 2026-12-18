"""The AI call of one clause rewrite, with its retry (S11-M3-T2)."""

from collections.abc import Mapping
from dataclasses import dataclass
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
    SuggestionFlag,
)
from clause_tracer.writing import (
    PROMPT_FILES,
    EditsRefused,
    RewriteDone,
    RewriteReply,
    refusal_note,
    rewrite_clause,
    scan_note,
)

MAX_TOKENS: Final[int] = 2000  # [Assumption]: a list of edits is short
BROKEN_NOTE: Final[str] = "The reply was not readable JSON. Write it again."
MAX_CALLS: Final[int] = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class RewriteWritten:
    """A rewrite that passed every check."""

    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class RewriteUnsure:
    """A rewrite that failed twice: the flag, and the text to save with it.

    For `EDIT_NOT_APPLIED` the text is the clause as it was. For
    `SCAN_FAILED` it is the last text that the edits gave.
    """

    flag: SuggestionFlag
    text: str


def request_rewrite(
    *,
    ai: AiClient,
    settings: CallSettings,
    call_key: str,
    slots: Mapping[str, str],
    clause_text: str,
    context: ScanContext,
    detector: PiiDetector,
) -> RewriteWritten | RewriteUnsure:
    """Ask the AI for the edits of one clause, and ask once more when the first try fails.

    Input:   the AI client; the call settings; the call key; the slots from
             `writing.rewrite_slots`; the clause text that fills the `clause`
             slot (the same string); the scan context; the detector.
    Output:  `RewriteWritten` for the first try that passes. After a second
             failed try, `RewriteUnsure` with `EDIT_NOT_APPLIED` when the last
             reply was not readable or an edit was refused, or with
             `SCAN_FAILED` when the last text failed a scan.
    Raises:  a model-service error other than `ModelReplyInvalidError`.
    Effects: at most `MAX_CALLS` AI calls through `ai`, with the same call key.
    """

    prompt = load_prompt("rewrite", 1, folder=PROMPT_FILES)
    note: str | None = None
    last = RewriteUnsure(flag=SuggestionFlag.EDIT_NOT_APPLIED, text=clause_text)
    for _ in range(MAX_CALLS):
        request = build_request(
            prompt=prompt,
            slots=slots,
            inputs=CallInputs(call_key=call_key),
            model=RewriteReply,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )
        try:
            reply = ai.complete(request)
        except ModelReplyInvalidError:
            note = BROKEN_NOTE
            last = RewriteUnsure(flag=SuggestionFlag.EDIT_NOT_APPLIED, text=clause_text)
            continue
        parsed = parse_reply(RewriteReply, reply.text)
        if not isinstance(parsed, ReplyParsed):
            note = BROKEN_NOTE
            last = RewriteUnsure(flag=SuggestionFlag.EDIT_NOT_APPLIED, text=clause_text)
            continue
        outcome = rewrite_clause(
            clause_text=clause_text, reply=parsed.value, context=context, detector=detector
        )
        if isinstance(outcome, EditsRefused):
            note = f"An edit was refused ({refusal_note(outcome)}). Write the edits again."
            last = RewriteUnsure(flag=SuggestionFlag.EDIT_NOT_APPLIED, text=clause_text)
            continue
        if isinstance(outcome, RewriteDone) and outcome.findings:
            note = scan_note(outcome.findings)
            last = RewriteUnsure(flag=SuggestionFlag.SCAN_FAILED, text=outcome.text)
            continue
        return RewriteWritten(text=outcome.text)
    return last
