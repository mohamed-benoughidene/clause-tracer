"""The allow-list of engine methods that a page may call through the bridge.

Input:   a method name and its params.
Output:  `ALLOWED`, the required and optional keys of each method.
Raises:  `BridgeRefusal` for an unknown method or bad params.
Effects: none.
"""

from collections.abc import Mapping
from typing import Final

_NONE: Final[frozenset[str]] = frozenset()

ALLOWED: Final[Mapping[str, tuple[frozenset[str], frozenset[str]]]] = {
    "list_reviews": (_NONE, _NONE),
    "get_auto_deleted": (_NONE, _NONE),
    "dismiss_auto_deleted": (_NONE, _NONE),
    "delete_all": (_NONE, _NONE),
    "delete_everything": (_NONE, _NONE),
    "list_playbooks": (_NONE, _NONE),
    "list_customers": (_NONE, _NONE),
    "get_settings": (_NONE, _NONE),
    "check_key": (_NONE, _NONE),
    "remove_key": (_NONE, _NONE),
    "get_review": (frozenset({"review_id"}), _NONE),
    "get_review_view": (frozenset({"review_id"}), _NONE),
    "start_review": (frozenset({"review_id"}), _NONE),
    "resume_review": (frozenset({"review_id"}), _NONE),
    "set_private_mode": (frozenset({"review_id", "private_mode"}), _NONE),
    "delete_review": (frozenset({"review_id"}), _NONE),
    "rerun_review": (frozenset({"review_id"}), frozenset({"parties"})),
    "restore_text": (frozenset({"review_id", "texts"}), _NONE),
    "start_over": (frozenset({"review_id", "new_review_id"}), _NONE),
    "create_draft": (
        frozenset({"review_id"}),
        frozenset({"path", "text", "playbook_id", "parties"}),
    ),
    "update_draft": (
        frozenset({"review_id"}),
        frozenset(
            {
                "playbook_id",
                "private_mode",
                "parties",
                "clause_fixes",
                "privacy_changes",
                "confirm",
            }
        ),
    ),
    "cancel": (frozenset({"review_id"}), _NONE),
    "set_label": (
        frozenset({"review_id", "position_id", "decision"}),
        frozenset({"your_label"}),
    ),
    "undo_label": (frozenset({"review_id", "position_id"}), _NONE),
    "set_note": (frozenset({"review_id", "position_id", "note"}), _NONE),
    "mark_read": (frozenset({"review_id", "position_id", "read"}), _NONE),
    "mark_warning_read": (frozenset({"review_id", "warning"}), frozenset({"name"})),
    "open_practice_review": (_NONE, _NONE),
    "keep_review": (frozenset({"review_id"}), _NONE),
    "rename_review": (frozenset({"review_id", "name"}), _NONE),
    "rewrite_clause": (
        frozenset({"review_id", "clause_id"}),
        frozenset({"instruction", "confirmed"}),
    ),
    "edit_suggestion": (frozenset({"review_id", "clause_id", "text"}), frozenset({"confirmed"})),
    "use_suggestion": (frozenset({"review_id", "clause_id"}), _NONE),
    "discard_suggestion": (frozenset({"review_id", "clause_id"}), _NONE),
    "write_new_clause": (
        frozenset({"review_id", "position_id"}),
        frozenset({"instruction", "confirmed"}),
    ),
    "edit_new_clause": (
        frozenset({"review_id", "position_id", "text"}),
        frozenset({"confirmed"}),
    ),
    "use_new_clause": (frozenset({"review_id", "position_id"}), _NONE),
    "discard_new_clause": (frozenset({"review_id", "position_id"}), _NONE),
    "get_message": (frozenset({"review_id"}), frozenset({"tone"})),
    "edit_message": (frozenset({"review_id", "text"}), _NONE),
    "build_message": (
        frozenset({"review_id"}),
        frozenset({"to_name", "from_name", "tone", "ticks"}),
    ),
    "rewrite_message": (frozenset({"review_id"}), frozenset({"confirmed"})),
    "build_report": (
        frozenset({"review_id", "output", "format"}),
        frozenset({"force", "include_notes"}),
    ),
    "get_playbook": (frozenset({"playbook_id"}), _NONE),
    "delete_playbook": (frozenset({"playbook_id"}), _NONE),
    "save_playbook": (frozenset({"playbook_id", "file"}), _NONE),
    "import_playbook": (frozenset({"path"}), _NONE),
    "export_playbook": (frozenset({"playbook_id", "path"}), _NONE),
    "check_playbook": (frozenset({"file"}), _NONE),
    "save_customer": (frozenset({"name"}), frozenset({"customer_id"})),
    "delete_customer": (frozenset({"customer_id"}), _NONE),
    "link_playbook": (frozenset({"playbook_id", "customer_id"}), _NONE),
    "set_settings": (
        _NONE,
        frozenset(
            {
                "theme",
                "text_size",
                "notify_when_done",
                "welcome_done",
                "private_mode_default",
                "auto_delete_days",
                "data_dir",
                "log_level",
                "default_model",
                "step_models",
                "send_why_notes",
            }
        ),
    ),
    "auto_delete_preview": (frozenset({"days"}), _NONE),
    "set_key": (frozenset({"key"}), _NONE),
}


class BridgeRefusal(Exception):
    """A call that the bridge does not pass to the engine."""

    def __init__(self, code: str, context: Mapping[str, object]) -> None:
        super().__init__(code)
        self.code = code
        self.context = dict(context)


def check_call(method: str, params: object) -> None:
    """Refuse a method that is not on the list, or params that do not fit it."""
    allowed = ALLOWED.get(method)
    if allowed is None:
        raise BridgeRefusal("unknown_method", {"method": method})
    if not isinstance(params, dict):
        raise BridgeRefusal("bad_params", {"field": "params"})
    required, optional = allowed
    for name in sorted(required):
        if name not in params:
            raise BridgeRefusal("bad_params", {"field": name})
    for name in params:
        if name not in required and name not in optional:
            raise BridgeRefusal("bad_params", {"field": name})
