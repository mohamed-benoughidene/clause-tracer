"""Rewrite the message with the AI (S11-M4-T6, Spec 4.7, ADR 0011).

Input:   the checklist items, the saved suggestions, the ticks, the tone and
         the names; the outputs of the review's steps.
Output:  the reworded message as a saved state, with the message that code built
         before it; or the reason nothing was saved.
Effects: at most two AI calls, each saved as a raw record; one store write on success.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from clause_tracer.checking.prompt_rules import PLACEHOLDER_RULE
from clause_tracer.checking.requests import CallSettings as CheckingCallSettings
from clause_tracer.cli.ai_adapter import CallerAiClient
from clause_tracer.cli.message_call import request_message_rewrite
from clause_tracer.cli.message_items import message_items, quotes_to_keep
from clause_tracer.cli.message_state import labels_digest, with_names
from clause_tracer.cli.names import hide_names
from clause_tracer.cli.rewrite_gate import (
    GateNeedsConfirmation,
    gate_text,
    with_items,
    with_placeholders,
)
from clause_tracer.cli.runner import RunDeps, step_ai_caller, step_call_settings
from clause_tracer.core import (
    CancelCheck,
    Clause,
    Document,
    MessageState,
    NewClause,
    Party,
    PiiDetector,
    PlaceholderText,
    ReviewId,
    Suggestion,
    Tone,
    Wording,
    WrittenBy,
)
from clause_tracer.outputs import (
    AskItem,
    Message,
    MessageInput,
    MessageRewriteChecked,
    MessageRewriteRefused,
    MessageTemplates,
    build_message,
    default_ticked,
    item_key,
    message_rewrite_slots,
    message_scan_context,
)
from clause_tracer.privacy import restore_reply

STEP: str = "message_rewrite"


class MessageNotRewritten(StrEnum):
    """Why a message is not sent to the AI."""

    NOTHING_TO_ASK = "nothing_to_ask"


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageRewritten:
    """A reworded message that passed every check, and the state that was saved."""

    before: str
    after: str
    state: MessageState


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageNotAllowed:
    """The message was not sent."""

    reason: MessageNotRewritten


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageRewriteFailed:
    """Two tries failed a check. Nothing was saved, and the message stays as it was."""

    refused: MessageRewriteRefused


def _as_outputs(
    outputs: Mapping[str, object],
) -> tuple[Document, PlaceholderText, Sequence[Clause]]:
    document = outputs["read"]
    placeholder = outputs["anonymise"]
    clauses = outputs["split"]
    if not isinstance(document, Document) or not isinstance(placeholder, PlaceholderText):
        raise TypeError("the read or anonymise output has the wrong shape")
    if not isinstance(clauses, tuple):
        raise TypeError("the split output has the wrong shape")
    return document, placeholder, clauses


def rewrite_message_with_ai(
    *,
    review_id: ReviewId,
    label_items: Sequence[AskItem],
    suggestions: Sequence[Suggestion],
    new_clauses: Sequence[NewClause] = (),
    ticked: frozenset[str] | None,
    tone: Tone,
    to_name: str | None,
    from_name: str | None,
    contract_name: str | None,
    templates: MessageTemplates,
    outputs: Mapping[str, object],
    parties: tuple[Party, ...],
    deps: RunDeps,
    detector: PiiDetector,
    cancel: CancelCheck,
    save: bool = True,
    confirmed: frozenset[str] = frozenset(),
) -> MessageRewritten | MessageNotAllowed | MessageRewriteFailed | GateNeedsConfirmation:
    """Reword the message with the AI, check it, and save it when it passes.

    Steps, in order: build the message by code, with each suggestion in its
    placeholder form; stop with `NOTHING_TO_ASK` when it lists no item; gate
    its text (known names replaced; a new personal item stops the rewrite until
    it is in `confirmed`, as in the rewrite of a clause); ask the AI, twice at
    most; check the reply (T4);
    put the real names into the placeholders and into `[TO]` and `[FROM]`; build
    a state whose text is written by the AI and whose original is the message
    that code built, with the same names. The state is saved only when `save`
    is True; the caller saves it once the user uses the rewritten text.
    """

    document, placeholder, clauses = _as_outputs(outputs)

    def keep(text: str) -> str:
        return text

    def restore(text: str) -> str:
        return restore_reply(placeholder, document, text)

    hidden_items = message_items(
        label_items=label_items,
        suggestions=suggestions,
        clauses=clauses,
        text_of=keep,
        new_clauses=new_clauses,
    )
    real_items = message_items(
        label_items=label_items,
        suggestions=suggestions,
        clauses=clauses,
        text_of=restore,
        new_clauses=new_clauses,
    )
    chosen = (
        default_ticked(hidden_items)
        if ticked is None
        else ticked & {item_key(item) for item in hidden_items}
    )
    template = build_message(
        MessageInput(items=hidden_items, ticked=chosen, tone=tone, contract_name=contract_name),
        templates,
    )
    if not template.lines:
        return MessageNotAllowed(reason=MessageNotRewritten.NOTHING_TO_ASK)
    gated = gate_text(
        text=template.text,
        outputs=outputs,
        parties=parties,
        detector=detector,
        confirmed=confirmed,
    )
    if isinstance(gated, GateNeedsConfirmation):
        return gated
    hide_known = hide_names(outputs)

    def hide(text: str) -> str:
        return with_placeholders(hide_known(text), gated.added)

    quotes = quotes_to_keep(hidden_items, chosen, hide)
    slots = message_rewrite_slots(
        placeholder_rule=PLACEHOLDER_RULE, tone=tone, message_text=gated.text
    )
    own = step_call_settings(deps, review_id, STEP)
    verdict = request_message_rewrite(
        ai=CallerAiClient(
            step_ai_caller(review_id=review_id, step=STEP, deps=deps, cancel=cancel, reuse=False)
        ),
        settings=CheckingCallSettings(model=own.model, privacy_mode=own.privacy_mode),
        call_key=STEP,
        slots=slots,
        template_text=gated.text,
        quotes=quotes,
        context=message_scan_context(template_text=gated.text),
        detector=detector,
    )
    if isinstance(verdict, MessageRewriteRefused):
        return MessageRewriteFailed(refused=verdict)
    assert isinstance(verdict, MessageRewriteChecked)
    real_template = build_message(
        MessageInput(items=real_items, ticked=chosen, tone=tone, contract_name=contract_name),
        templates,
    )
    before = with_names(real_template, to_name=to_name, from_name=from_name, tone=tone)
    restored = Message(
        text=restore(with_items(verdict.text, gated.added)), lines=(), written_by=WrittenBy.AI
    )
    after = with_names(restored, to_name=to_name, from_name=from_name, tone=tone)
    now = deps.clock.now()
    state = MessageState(
        review_id=review_id,
        schema_version=1,
        ticked=tuple(sorted(chosen)),
        tone=tone,
        to_name=to_name,
        from_name=from_name,
        text=Wording(text=after, written_by=WrittenBy.AI),
        original=Wording(text=before, written_by=WrittenBy.CODE),
        labels_digest=labels_digest(hidden_items),  # as the window computes it
        changed_at=now,
    )
    if save:
        deps.store.save_message_state(state)
    return MessageRewritten(before=before, after=after, state=state)
