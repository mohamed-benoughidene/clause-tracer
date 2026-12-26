"""The refusals that are not `core` errors (S6-M5-T4; open question 10)."""

from collections.abc import Mapping
from types import MappingProxyType

from clause_tracer.cli.exit_codes import ExitCode

REFUSAL_EXIT: Mapping[str, ExitCode] = MappingProxyType(
    {
        "not_a_draft": ExitCode.USAGE,
        "not_confirmed": ExitCode.USAGE,
        "pick_playbook": ExitCode.USAGE,
        "not_interrupted": ExitCode.USAGE,
        "not_ready_to_rerun": ExitCode.USAGE,
        "playbook_deleted": ExitCode.USAGE,
        "passphrase_mismatch": ExitCode.LOCAL,
        "passphrase_empty": ExitCode.LOCAL,
        "passphrase_unreadable": ExitCode.LOCAL,
        "no_terminal": ExitCode.LOCAL,
        "stopped_by_user": ExitCode.INTERRUPTED,
        "key_empty": ExitCode.LOCAL,
        "key_rejected": ExitCode.MODEL_SERVICE,
        "key_not_checked": ExitCode.MODEL_SERVICE,
        "no_key": ExitCode.USAGE,
        "sending_closed": ExitCode.USAGE,
        "review_outdated": ExitCode.USAGE,
        "practice_no_ai": ExitCode.USAGE,
        "party_needs_name": ExitCode.USAGE,
        "bad_party_number": ExitCode.USAGE,
        "need_party": ExitCode.USAGE,
        "add_not_found": ExitCode.USAGE,
        "add_already": ExitCode.USAGE,
        "add_empty": ExitCode.USAGE,
        "bad_row": ExitCode.USAGE,
        "bad_kept_row": ExitCode.USAGE,
        "bad_variant": ExitCode.USAGE,
        "split_one": ExitCode.USAGE,
        "same_row": ExitCode.USAGE,
        "same_kind": ExitCode.USAGE,
        "keep_party": ExitCode.USAGE,
        "confirm_stale": ExitCode.USAGE,
        "report_not_ready": ExitCode.USAGE,
        "report_exists": ExitCode.USAGE,
        "report_folder_missing": ExitCode.USAGE,
    }
)


class CommandRefused(Exception):
    """A command stops with words of its own and a fixed exit code."""

    def __init__(self, key: str, values: Mapping[str, str | int]) -> None:
        super().__init__(key)
        self.key = key
        self.values = dict(values)
        self.exit_code = REFUSAL_EXIT[key]
