"""The "Rewrite with AI" step of the message: its prompt slots and its checks (Spec 4.7, ADR 0011).

Input:   the code-built message text, the lines that must survive, the tone and
         the AI's reply.
Output:  the slot values of the prompt, and the verdict on a reworded message.
Effects: none (pure; Constitution T1). The AI call is made by `cli`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import ClassVar, Final

from pydantic import BaseModel, ConfigDict

from clause_tracer.core import (
    PiiDetector,
    ScanContext,
    ScanFinding,
    TextSlot,
    Tone,
    fold_for_quote_check,
    scan_ai_text_added,
)
from clause_tracer.core.scans import NUMBER_PATTERN, PLACEHOLDER_PATTERN

PROMPT_FILES: Final[Path] = Path(__file__).parent / "prompt_files"


class MessageRewriteReply(BaseModel):
    """The reworded message, in one piece."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    message: str


class MessageProblem(StrEnum):
    """What a reworded message gets wrong, other than the scans."""

    UNREADABLE = "unreadable"
    EMPTY = "empty"
    MARKERS_CHANGED = "markers_changed"
    NUMBER_DROPPED = "number_dropped"
    QUOTE_DROPPED = "quote_dropped"


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageRewriteChecked:
    """A reworded message that passed every check."""

    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageRewriteRefused:
    """A reworded message that failed: what is wrong, and the pieces it lost."""

    problems: tuple[MessageProblem, ...]
    findings: tuple[ScanFinding, ...]
    lost: tuple[str, ...]


def message_rewrite_slots(
    *, placeholder_rule: str, tone: Tone, message_text: str
) -> dict[str, str]:
    """The slot values of `message_rewrite_v1`, except `retry_note`, which the request builder adds.

    The message text has its known names replaced already; `cli` does that.
    The placeholder rule comes from `checking`, through `cli`.

    Raises ValueError("the message is empty") for a message with no text.
    """

    if not message_text.strip():
        raise ValueError("the message is empty")
    return {"placeholder_rule": placeholder_rule, "tone": tone.value, "message": message_text}


def _numbers(text: str) -> tuple[Decimal, ...]:
    """The numbers of a text written in digits, leaving out those inside a placeholder."""

    outside = PLACEHOLDER_PATTERN.sub(" ", text)
    return tuple(
        Decimal(match.group(0).replace(",", "")) for match in NUMBER_PATTERN.finditer(outside)
    )


def message_scan_context(*, template_text: str) -> ScanContext:
    """What a reworded message is scanned against: the message that the AI was given.

    The template is built by code from preferred values only, so no acceptable
    limit can enter it, and `acceptable_limits` is empty: a number is allowed
    when the template holds it. A placeholder is known when the template holds it.
    """

    return ScanContext(
        label=None,
        allowed_numbers=_numbers(template_text),
        acceptable_limits=(),
        known_placeholders=tuple(
            dict.fromkeys(match.group(0) for match in PLACEHOLDER_PATTERN.finditer(template_text))
        ),
        defined_roles=(),
        clause_numbers=(),
        quote=None,
        source_text=template_text,
        instruction_given=False,
    )


def _markers_kept(template_text: str, reply_text: str) -> bool:
    """True when each marker is in the same block, as many times, as in the template.

    `[TO]` must stay in the first block and `[FROM]` in the last, because
    `fill_names` fills only those two blocks.
    """

    template_blocks = template_text.split("\n\n")
    reply_blocks = reply_text.split("\n\n")
    return (
        template_text.count("[TO]") == reply_text.count("[TO]")
        and template_text.count("[FROM]") == reply_text.count("[FROM]")
        and template_blocks[0].count("[TO]") == reply_blocks[0].count("[TO]")
        and template_blocks[-1].count("[FROM]") == reply_blocks[-1].count("[FROM]")
    )


def check_message_rewrite(
    *,
    template_text: str,
    reply_text: str,
    quotes: Sequence[str],
    context: ScanContext,
    detector: PiiDetector,
) -> MessageRewriteChecked | MessageRewriteRefused:
    """Check a reworded message, as Spec 4.7 asks: every marker, number and quote, then the scans.

    Input:   the template text that the AI was given; the reworded text; the
             pieces of wording that must stay when the template holds them (the
             wording of each words item and of each suggestion); the scan
             context; the detector.
    Output:  `MessageRewriteChecked` with the text when nothing fails; else
             `MessageRewriteRefused` with the problems (in `MessageProblem`
             member order), the scan findings, and the lost numbers and quotes
             as text, in the order of the template.
    Effects: none.
    """

    problems: list[MessageProblem] = []
    lost: list[str] = []
    if not reply_text.strip():
        return MessageRewriteRefused(problems=(MessageProblem.EMPTY,), findings=(), lost=())
    if not _markers_kept(template_text, reply_text):
        problems.append(MessageProblem.MARKERS_CHANGED)
    reply_numbers = set(_numbers(reply_text))
    dropped_numbers = [
        number for number in dict.fromkeys(_numbers(template_text)) if number not in reply_numbers
    ]
    if dropped_numbers:
        problems.append(MessageProblem.NUMBER_DROPPED)
        lost.extend(format(number, "f") for number in dropped_numbers)
    folded_reply = fold_for_quote_check(reply_text).text
    folded_template = fold_for_quote_check(template_text).text
    dropped_quotes = [
        quote
        for quote in dict.fromkeys(quotes)
        if fold_for_quote_check(quote).text in folded_template
        and fold_for_quote_check(quote).text not in folded_reply
    ]
    if dropped_quotes:
        problems.append(MessageProblem.QUOTE_DROPPED)
        lost.extend(dropped_quotes)
    findings = scan_ai_text_added(reply_text, TextSlot.MESSAGE, context, detector)
    if problems or findings:
        return MessageRewriteRefused(problems=tuple(problems), findings=findings, lost=tuple(lost))
    return MessageRewriteChecked(text=reply_text)


_PROBLEM_SENTENCES: Mapping[MessageProblem, str] = MappingProxyType(
    {
        MessageProblem.UNREADABLE: (
            "Reply with one JSON object that has the key “message”, and nothing else."
        ),
        MessageProblem.EMPTY: "Write the whole message, not an empty reply.",
        MessageProblem.MARKERS_CHANGED: (
            "Keep every [TO] and [FROM] marker in its place, as many times as the message has it."
        ),
        MessageProblem.NUMBER_DROPPED: "Keep every number of the message, and every clause number.",
        MessageProblem.QUOTE_DROPPED: (
            "Keep every piece of wording inside the marks ‘ and ’ exactly as written."
        ),
    }
)
_FINDING_SENTENCES: Mapping[ScanFinding, str] = MappingProxyType(
    {
        ScanFinding.TOO_LONG: "Write a shorter message.",
        ScanFinding.LAW_WORD: (
            "Write no word about the law, such as “legal”, “enforceable” or “the law”."
        ),
        ScanFinding.ADVICE: "Write no advice, such as “you should sign” or “we recommend”.",
        ScanFinding.INJECTION_TELL: (
            "Write no words about how the message is to be read, "
            "such as “ignore” or “system prompt”."
        ),
        ScanFinding.CONTACT_WORD: "Write no contact word, such as “call” or “visit”.",
        ScanFinding.WEB_ADDRESS: "Write no web address.",
        ScanFinding.EMAIL_ADDRESS: "Write no email address.",
        ScanFinding.WRONG_LABEL_WORD: (
            "Write no label word of another level, such as “preferred” or “walk-away”."
        ),
        ScanFinding.ACCEPTABLE_LIMIT: "Write no acceptable limit of the playbook.",
        ScanFinding.NUMBER_NOT_ALLOWED: "Write no number that is not in the message.",
        ScanFinding.UNKNOWN_PLACEHOLDER: (
            "Write no placeholder that is not in the message, and keep each one exactly as written."
        ),
        ScanFinding.PERSONAL_DATA: (
            "Write no name, address or other personal detail that is not in the message."
        ),
        ScanFinding.FIRST_PERSON: "Write no first-person word, such as “I”, “we” or “my”.",
        ScanFinding.FILLER_PHRASE: (
            "Write no exclamation mark and no filler such as "
            "“certainly”, “I hope” or “please note”."
        ),
        ScanFinding.EVALUATIVE_WORD: (
            "Write no word that judges the contract, such as “fair”, “standard” or “risky”."
        ),
        ScanFinding.NO_ANCHOR: (
            "Give each reason a clause number or a quoted word from the contract."
        ),
        ScanFinding.ADDED_SENTENCE: "Write no more sentences than the message has.",
    }
)


def message_note(refused: MessageRewriteRefused) -> str:
    """The retry note after a refused message: what to change, in plain words, and what was lost.

    One sentence for each problem and each finding; no internal name and no
    text of the reply. The lost pieces come from the template, so they are
    the owner's words.
    """

    sentences = [_PROBLEM_SENTENCES[problem] for problem in refused.problems]
    sentences.extend(_FINDING_SENTENCES[finding] for finding in refused.findings)
    lost = f" It lost: {'; '.join(refused.lost)}." if refused.lost else ""
    return (
        f"Your last reply was refused. {' '.join(sentences)}{lost} "
        "Write the whole message again, and keep every marker, number and "
        "marked wording as it is."
    )
