"""The public extracts of the commands (S12A-M3-T3)."""

from clause_tracer.cli.commands import (
    apply_list_change,
    confirm_draft,
    make_draft,
    prepare_send,
    save_parties,
    set_private_mode,
)
from clause_tracer.cli.rerun import rerun_in


def test_new_functions_are_public() -> None:
    for function in (
        make_draft,
        apply_list_change,
        confirm_draft,
        save_parties,
        set_private_mode,
        prepare_send,
        rerun_in,
    ):
        assert callable(function)
