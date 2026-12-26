"""Command-line entry point: clause-tracer."""

import argparse
import contextlib
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

from clause_tracer import __version__
from clause_tracer.cli._wiring import build_cli_env
from clause_tracer.cli.commands import (
    ListChange,
    check_saved_key,
    list_reviews,
    privacy,
    resume,
    review,
    send,
    set_key,
)
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.logs import is_closed_output, report_error
from clause_tracer.cli.refusals import CommandRefused
from clause_tracer.cli.report_command import report
from clause_tracer.cli.rerun import rerun
from clause_tracer.cli.serve.command import serve
from clause_tracer.cli.words import message_line
from clause_tracer.core import (
    ClauseTracerError,
    CorrectionAction,
    PlaceholderKind,
    PrivacyMode,
    ReviewCancelled,
    ReviewId,
)


def main(argv: Sequence[str] | None = None, *, env: CliEnv | None = None) -> int:
    given = list(sys.argv[1:] if argv is None else argv)
    if given and given[0] == "--read-child":
        from clause_tracer.cli._child import main as child_main

        return child_main(given[1:])
    parser = _parser()
    args = parser.parse_args(given)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "serve":
        return serve(env, saved_replies=args.saved_replies, separate_keys=args.separate_keys)
    chosen = env or build_cli_env()
    review_id = ReviewId(getattr(args, "review", None) or "")
    try:
        if args.command == "review":
            code = review(chosen, input_path=args.input, playbook_path=args.playbook)
        elif args.command == "privacy":
            change = None
            if args.add is not None:
                change = ListChange(
                    action=CorrectionAction.ADD,
                    kind=PlaceholderKind(args.add),
                    rows=(),
                    name=None,
                )
            elif args.untick is not None:
                change = ListChange(
                    action=CorrectionAction.KEEP,
                    kind=None,
                    rows=(args.untick,),
                    name=None,
                )
            elif args.tick is not None:
                change = ListChange(
                    action=CorrectionAction.RESTORE,
                    kind=None,
                    rows=(args.tick,),
                    name=None,
                )
            elif args.same is not None:
                change = ListChange(
                    action=CorrectionAction.MERGE,
                    kind=None,
                    rows=tuple(args.same),
                    name=None,
                )
            elif args.split is not None:
                change = ListChange(
                    action=CorrectionAction.SPLIT,
                    kind=None,
                    rows=(args.split[0],),
                    name=args.split[1],
                )
            code = privacy(
                chosen,
                review_id=review_id,
                confirm=args.confirm,
                party=args.party,
                change=change,
                private_mode=PrivacyMode(args.private_mode) if args.private_mode else None,
            )
        elif args.command == "key":
            code = set_key(chosen) if args.action == "set" else check_saved_key(chosen)
        elif args.command == "send":
            code = send(chosen, review_id=review_id)
        elif args.command == "resume":
            code = resume(chosen, review_id=review_id)
        elif args.command == "report":
            code = report(
                chosen,
                review_id=review_id,
                output=args.output,
                force=args.force,
                include_notes=args.include_notes,
                full=args.format == "full",
            )
        elif args.command == "rerun":
            code = rerun(chosen, review_id=review_id)
        else:
            code = list_reviews(chosen)
        return int(code)
    except CommandRefused as refusal:
        _line(chosen, message_line(refusal.key, None, refusal.values))
        return int(refusal.exit_code)
    except KeyboardInterrupt:
        _line(chosen, message_line("stopped_by_user", None, {}))
        return int(ExitCode.INTERRUPTED)
    except ReviewCancelled as error:
        draft_id = error.context.get("review_id", "")
        code = report_error(
            error,
            stream=chosen.stderr,
            logger=None,
            version=__version__,
            values={"id": draft_id},
            draft=True,
        )
        return int(code)
    except Exception as error:
        if is_closed_output(error):
            _silence(chosen.stdout)
            _silence(chosen.stderr)
            return int(ExitCode.LOCAL)
        code = report_error(
            error,
            stream=chosen.stderr,
            logger=None,
            version=__version__,
            values=error_values(error, env=chosen, review_id=str(review_id)),
        )
        return int(code)


def error_values(error: Exception, *, env: CliEnv, review_id: str) -> dict[str, str | int]:
    """The words' values for one fault; reads no file and raises nothing."""

    values: dict[str, str | int] = {
        "id": review_id,
        "file": str(env.settings_path),
        "status": "",
        "code": "",
        "n": 0,
        "setting": "",
        "folder": "",
    }
    context = error.context if isinstance(error, ClauseTracerError) else {}
    values["n"] = context.get("page", 0)
    values["setting"] = context.get("setting", "")
    values["folder"] = context.get("folder", "")
    return values


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clause-tracer", description="Local-first contract review."
    )
    parser.add_argument("--version", action="version", version=f"clause-tracer {__version__}")
    commands = parser.add_subparsers(dest="command")
    review_command = commands.add_parser("review")
    review_command.add_argument("--input", required=True, type=Path)
    review_command.add_argument("--playbook", type=Path, default=None)
    privacy_command = commands.add_parser("privacy")
    privacy_command.add_argument("--review", required=True)
    privacy_choice = privacy_command.add_mutually_exclusive_group()
    privacy_choice.add_argument("--confirm", action="store_true")
    privacy_choice.add_argument("--party", action="store_true")
    privacy_choice.add_argument("--add", choices=[kind.value for kind in PlaceholderKind])
    privacy_choice.add_argument("--untick", type=int, metavar="ITEM")
    privacy_choice.add_argument("--tick", type=int, metavar="LINE")
    privacy_choice.add_argument("--same", nargs=2, type=int, metavar=("ROW", "ROW"))
    privacy_choice.add_argument("--split", nargs=2, type=int, metavar=("ROW", "NAME"))
    privacy_choice.add_argument("--private-mode", choices=("on", "off"), default=None)
    key_command = commands.add_parser("key")
    key_command.add_argument("action", choices=("set", "check"))
    send_command = commands.add_parser("send")
    send_command.add_argument("--review", required=True)
    resume_command = commands.add_parser("resume")
    resume_command.add_argument("--review", required=True)
    rerun_command = commands.add_parser("rerun")
    rerun_command.add_argument("--review", required=True)
    report_command = commands.add_parser("report")
    report_command.add_argument("--review", required=True)
    report_command.add_argument("--output", required=True, type=Path)
    report_command.add_argument("--force", action="store_true")
    report_command.add_argument("--include-notes", action="store_true")
    report_command.add_argument("--format", choices=("summary", "full"), default="summary")
    commands.add_parser("list")
    serve_command = commands.add_parser("serve")
    serve_command.add_argument("--stdio", action="store_true", required=True)
    serve_command.add_argument("--saved-replies", type=Path, default=None)
    serve_command.add_argument("--separate-keys", action="store_true")
    return parser


def _line(env: CliEnv, text: str) -> None:
    env.stderr.write(text + "\n")
    env.stderr.flush()


def _silence(stream: TextIO) -> None:
    """Send what is left for a closed output to nowhere, so the exit stays quiet."""

    with contextlib.suppress(OSError, ValueError):
        number = stream.fileno()
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, number)


if __name__ == "__main__":
    raise SystemExit(main())
