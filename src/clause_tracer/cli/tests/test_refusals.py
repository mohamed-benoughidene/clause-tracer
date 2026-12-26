"""The refusals that are not `core` errors (S6-M5-T4)."""

from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.refusals import REFUSAL_EXIT, CommandRefused
from clause_tracer.cli.words import WORDS


def test_every_refusal_has_words_and_a_code() -> None:
    for key in REFUSAL_EXIT:
        assert (key, None) in WORDS


def test_refusal_exit_codes() -> None:
    expected = {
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
    assert dict(REFUSAL_EXIT) == expected


def test_refusal_message_is_the_key() -> None:
    assert str(CommandRefused("not_a_draft", {"id": "review-1"})) == "not_a_draft"
