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
from clause_tracer.outputs.report_full import FULL_REQUIRED_ENTRIES, build_full_report
from clause_tracer.outputs.report_layout import (
    REPORT_TEMPLATES_PATH,
    Block,
    BlockKind,
    ReportDocument,
    ReportTemplates,
    Run,
    build_report,
    contains_ai_text,
    cut_quote,
    load_report_templates,
    report_text,
    shown_level,
)
from clause_tracer.outputs.report_mark import COMPOSITE_SYNTHETIC, add_written_by_mark
from clause_tracer.outputs.report_pdf import RenderedReport, render_pdf

__all__: list[str] = [
    "AskItem",
    "AskKind",
    "Block",
    "BlockKind",
    "COMPOSITE_SYNTHETIC",
    "FULL_REQUIRED_ENTRIES",
    "Message",
    "MessageInput",
    "MessageProblem",
    "MessageRewriteChecked",
    "MessageRewriteRefused",
    "MessageRewriteReply",
    "MessageTemplates",
    "PROMPT_FILES",
    "REPORT_TEMPLATES_PATH",
    "ReportDocument",
    "ReportTemplates",
    "RenderedReport",
    "Run",
    "Tone",
    "add_written_by_mark",
    "build_full_report",
    "build_message",
    "build_report",
    "check_message_rewrite",
    "contains_ai_text",
    "cut_quote",
    "default_ticked",
    "fill_names",
    "item_key",
    "line_entry_key",
    "listed_items",
    "load_message_templates",
    "load_report_templates",
    "message_note",
    "message_rewrite_slots",
    "message_scan_context",
    "render_pdf",
    "report_text",
    "shown_level",
]
