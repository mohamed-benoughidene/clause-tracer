"""The request handlers of serve mode, by method name (stage 12a).

Input:   the context of the request and its params.
Output:  one result object for each handler.
Effects: none. Milestones 3 to 5 add the other handlers.
"""

from collections.abc import Mapping

from clause_tracer.cli.serve.handlers_data import (
    auto_delete_preview,
    check_key,
    check_playbook,
    delete_all,
    delete_customer,
    delete_everything,
    delete_playbook,
    delete_review,
    dismiss_auto_deleted,
    export_playbook,
    get_auto_deleted,
    get_playbook,
    get_settings,
    import_playbook,
    link_playbook,
    list_customers,
    list_playbooks,
    remove_key,
    save_customer,
    save_playbook,
    set_key,
    set_settings,
)
from clause_tracer.cli.serve.handlers_draft import create_draft, start_over, update_draft
from clause_tracer.cli.serve.handlers_read import get_review, list_reviews, restore_text
from clause_tracer.cli.serve.handlers_run import (
    rerun_review,
    resume_review,
    set_private_mode,
    start_review,
)
from clause_tracer.cli.serve.handlers_user import (
    keep_review,
    mark_read,
    mark_warning_read,
    open_practice_review,
    rename_review,
    set_label,
    set_note,
    undo_label,
)
from clause_tracer.cli.serve.handlers_view import get_review_view
from clause_tracer.cli.serve.handlers_write import (
    build_message,
    build_report,
    discard_new_clause,
    discard_suggestion,
    edit_message,
    edit_new_clause_request,
    edit_suggestion,
    get_message,
    rewrite_clause,
    rewrite_message,
    use_new_clause,
    use_suggestion,
    write_new_clause_request,
)
from clause_tracer.cli.serve.session import Context, Handler


def _hello(context: Context, params: Mapping[str, object]) -> Mapping[str, object]:
    return {}


METHODS: Mapping[str, Handler] = {
    "hello": _hello,
    "list_reviews": list_reviews,
    "get_review": get_review,
    "get_review_view": get_review_view,
    "restore_text": restore_text,
    "create_draft": create_draft,
    "start_over": start_over,
    "open_practice_review": open_practice_review,
    "update_draft": update_draft,
    "start_review": start_review,
    "resume_review": resume_review,
    "set_private_mode": set_private_mode,
    "rerun_review": rerun_review,
    "set_label": set_label,
    "undo_label": undo_label,
    "set_note": set_note,
    "mark_read": mark_read,
    "mark_warning_read": mark_warning_read,
    "rename_review": rename_review,
    "keep_review": keep_review,
    "rewrite_clause": rewrite_clause,
    "discard_suggestion": discard_suggestion,
    "edit_suggestion": edit_suggestion,
    "use_suggestion": use_suggestion,
    "write_new_clause": write_new_clause_request,
    "edit_new_clause": edit_new_clause_request,
    "use_new_clause": use_new_clause,
    "discard_new_clause": discard_new_clause,
    "get_message": get_message,
    "edit_message": edit_message,
    "build_message": build_message,
    "rewrite_message": rewrite_message,
    "build_report": build_report,
    "delete_review": delete_review,
    "delete_all": delete_all,
    "delete_everything": delete_everything,
    "list_playbooks": list_playbooks,
    "get_playbook": get_playbook,
    "save_playbook": save_playbook,
    "delete_playbook": delete_playbook,
    "import_playbook": import_playbook,
    "export_playbook": export_playbook,
    "check_playbook": check_playbook,
    "list_customers": list_customers,
    "save_customer": save_customer,
    "delete_customer": delete_customer,
    "link_playbook": link_playbook,
    "get_settings": get_settings,
    "set_settings": set_settings,
    "auto_delete_preview": auto_delete_preview,
    "get_auto_deleted": get_auto_deleted,
    "dismiss_auto_deleted": dismiss_auto_deleted,
    "set_key": set_key,
    "check_key": check_key,
    "remove_key": remove_key,
}
