"""Write the message to the other side and build the PDF report.

Implements Spec section 6.1 steps 13-14.
"""

from clause_tracer.core import Tone
from clause_tracer.outputs.message import (
    AskItem,
    AskKind,
    Message,
    MessageInput,
    MessageTemplates,
    build_message,
    default_ticked,
    fill_names,
    item_key,
    line_entry_key,
    listed_items,
    load_message_templates,
)
from clause_tracer.outputs.message_rewrite import (
    PROMPT_FILES,
    MessageProblem,
    MessageRewriteChecked,
    MessageRewriteRefused,
    MessageRewriteReply,
    check_message_rewrite,
    message_note,
    message_rewrite_slots,
    message_scan_context,
)

__all__: list[str] = [
    "AskItem",
    "AskKind",
    "Message",
    "MessageInput",
    "MessageProblem",
    "MessageRewriteChecked",
    "MessageRewriteRefused",
    "MessageRewriteReply",
    "MessageTemplates",
    "PROMPT_FILES",
    "Tone",
    "build_message",
    "check_message_rewrite",
    "default_ticked",
    "fill_names",
    "item_key",
    "line_entry_key",
    "listed_items",
    "load_message_templates",
    "message_note",
    "message_rewrite_slots",
    "message_scan_context",
]
