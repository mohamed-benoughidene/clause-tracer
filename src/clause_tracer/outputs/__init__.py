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

__all__: list[str] = [
    "AskItem",
    "AskKind",
    "Message",
    "MessageInput",
    "MessageTemplates",
    "Tone",
    "build_message",
    "default_ticked",
    "fill_names",
    "item_key",
    "line_entry_key",
    "listed_items",
    "load_message_templates",
]
