"""AI wording for a panel, with the scans and one regeneration (S8-M6-T5).

The AI writes only the reason, the two readings and the question beside a
label it judged, or the readings and question beside a vague value. Every
piece goes through `core.scan_ai_text` with its `TextSlot`; a failing piece
is asked once more with a note that names the findings, never the text. If
it fails again, the caller uses the code template (Spec 6.2, D28).
"""

import hashlib
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final, Literal

from pydantic import BaseModel

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE, SIX_SIGNS_RULES
from clause_tracer.checking.prompts import Prompt, load_prompt
from clause_tracer.checking.replies import VagueTextReply, WordsTextReply
from clause_tracer.checking.reply_parser import ReplyParsed, parse_reply
from clause_tracer.checking.requests import CallSettings, build_request
from clause_tracer.core import (
    AiClient,
    AiRequest,
    CallInputs,
    Level,
    ModelReplyInvalidError,
    PanelPart,
    PiiDetector,
    Position,
    ScanContext,
    ScanFinding,
    TextSlot,
    scan_ai_text,
)

MAX_TOKENS: Final[int] = 2000  # [Assumption]: a structured reply is short

TEXT_PROMPTS: Final[tuple[Prompt, ...]] = (
    load_prompt("words_text", 1),
    load_prompt("vague_text", 1),
)
TEXT_PROMPT_HASH: Final[str] = hashlib.sha256(
    "".join(prompt.sha256 for prompt in TEXT_PROMPTS).encode("ascii")
).hexdigest()

# The words prompt with the user's note, used only when a note is really sent (12d-M3-T1).
WORDS_NOTE_PROMPT: Final[Prompt] = load_prompt("words_text", 2)

_PROMPT_FOR: Mapping[str, Prompt] = MappingProxyType(
    {"words": TEXT_PROMPTS[0], "vague": TEXT_PROMPTS[1]}
)
_MODEL_FOR: Mapping[str, type[BaseModel]] = MappingProxyType(
    {"words": WordsTextReply, "vague": VagueTextReply}
)
_PART_SLOTS: Mapping[PanelPart, TextSlot] = MappingProxyType(
    {
        PanelPart.REASON: TextSlot.REASON,
        PanelPart.READING_1: TextSlot.READING,
        PanelPart.READING_2: TextSlot.READING,
        PanelPart.QUESTION: TextSlot.QUESTION,
    }
)
_SAMPLE_TITLES: Mapping[str, str] = MappingProxyType(
    {
        "reason": "Reason",
        "reading_1": "Reading 1",
        "reading_2": "Reading 2",
        "question": "Question",
    }
)
SAMPLE_LINES_PATH: Final[Path] = Path(__file__).parent / "prompt_files" / "sample_lines.toml"
_SAMPLES: Final[Mapping[str, str]] = MappingProxyType(
    {
        name: entry["text"]
        for name, entry in tomllib.loads(SAMPLE_LINES_PATH.read_text(encoding="utf-8")).items()
    }
)
_BROKEN_NOTE: Final[str] = "The reply was not readable JSON. Write it again."


def _sample_lines(kind: str) -> str:
    """The owner's approved sample lines, for the parts this kind writes."""

    names: tuple[str, ...] = ("reason", "reading_1", "reading_2", "question")
    if kind == "vague":
        names = ("reading_1", "reading_2", "question")
    return "\n".join(f"{_SAMPLE_TITLES[name]}: {_SAMPLES[name]}" for name in names)


def _pieces(kind: str, reply: BaseModel) -> dict[PanelPart, str]:
    """The AI-written parts of one reply, by part."""

    if isinstance(reply, WordsTextReply):
        return {
            PanelPart.REASON: reply.reason,
            PanelPart.READING_1: reply.reading_1,
            PanelPart.READING_2: reply.reading_2,
            PanelPart.QUESTION: reply.question,
        }
    if isinstance(reply, VagueTextReply):
        return {
            PanelPart.READING_1: reply.reading_1,
            PanelPart.READING_2: reply.reading_2,
            PanelPart.QUESTION: reply.question,
        }
    raise TypeError(f"a {kind} reply has another model")


def _failed(
    pieces: Mapping[PanelPart, str], context: ScanContext, detector: PiiDetector
) -> dict[PanelPart, tuple[ScanFinding, ...]]:
    """The parts that failed a scan, with their findings."""

    found: dict[PanelPart, tuple[ScanFinding, ...]] = {}
    for part, text in pieces.items():
        findings = scan_ai_text(text, _PART_SLOTS[part], context, detector)
        if findings:
            found[part] = findings
    return found


def _retry_note(failed: Mapping[PanelPart, tuple[ScanFinding, ...]]) -> str:
    """A note that names the failed scans only, never the failed text."""

    codes = sorted({finding.value for findings in failed.values() for finding in findings})
    return (
        "Your last reply failed these scans: "
        + ", ".join(codes)
        + ". Write the sentences again, with no word or number that the scans refuse."
    )


def _call[M: BaseModel](
    *,
    ai: AiClient,
    model: type[M],
    build: Callable[[str | None], AiRequest],
    note: str | None,
) -> M | None:
    """Send one request and parse it; None for a model error or a broken reply."""

    try:
        reply = ai.complete(build(note))
    except ModelReplyInvalidError:
        return None
    parsed = parse_reply(model, reply.text)
    return parsed.value if isinstance(parsed, ReplyParsed) else None


def write_ai_text(
    *,
    kind: Literal["words", "vague"],
    position: Position,
    label_level: Level | None,
    evidence_quote: str,
    clause_number: str | None,
    context: ScanContext,
    detector: PiiDetector,
    ai: AiClient,
    settings: CallSettings,
    hide_names: Callable[[str], str],
    why_note: str | None = None,
) -> Mapping[PanelPart, str] | None:
    """Write the AI parts of one panel, or None when the scans refuse twice.

    Input:   the kind of text (`words` for a judged words label, `vague` for a
             vague value); the position; the code's level, or None for a vague
             value; the quote that decides the label; the printed clause
             number; the scan context; the personal-data detector; the AI
             client; the call settings; the known-name callable; the user's
             note, already through the gate, or None when no note is sent.
             A note is used only for a words label, and it shapes the reason.
    Output:  the AI-written parts by `PanelPart`, or None when the second reply
             fails a scan or the call fails twice.
    Raises:  a ModelServiceError other than ModelReplyInvalidError, which stops
             the review.
    Effects: AI calls through `ai` (T2).
    """

    use_note = kind == "words" and why_note is not None
    prompt = WORDS_NOTE_PROMPT if use_note else _PROMPT_FOR[kind]
    model = _MODEL_FOR[kind]
    slots = {
        "placeholder_rule": PLACEHOLDER_RULE,
        "six_signs_rules": SIX_SIGNS_RULES,
        "sample_lines": _sample_lines(kind),
        "topic": hide_names(position.topic),
        "clause": clause_number or "",
        "quote": evidence_quote,
    }
    if kind == "words":
        level = label_level if label_level is not None else Level.UNSURE
        slots["level"] = level.value
    if use_note:
        slots["why_note"] = why_note or ""

    def build(note: str | None) -> AiRequest:
        return build_request(
            prompt=prompt,
            slots=slots,
            inputs=CallInputs(call_key=str(position.id)),
            model=model,
            settings=settings,
            max_tokens=MAX_TOKENS,
            retry_note=note,
        )

    reply = _call(ai=ai, model=model, build=build, note=None)
    if reply is None:
        reply = _call(ai=ai, model=model, build=build, note=_BROKEN_NOTE)
        if reply is None:
            return None
    pieces = _pieces(kind, reply)
    failed = _failed(pieces, context, detector)
    if not failed:
        return pieces
    reply = _call(ai=ai, model=model, build=build, note=_retry_note(failed))
    if reply is None:
        return None
    pieces = _pieces(kind, reply)
    if _failed(pieces, context, detector):
        return None
    return pieces
