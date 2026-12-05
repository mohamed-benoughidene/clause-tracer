"""The commands of the command line (S6-M5-T8 and later).

Each command checks what it can before the engine opens, then works inside
`open_engine`, and returns an `ExitCode`. No contract text and no real
name is printed.
"""

import dataclasses
import unicodedata
import uuid
from pathlib import Path
from typing import TextIO

from clause_tracer.cli._wiring import new_record_id
from clause_tracer.cli.engine import ctrl_c_cancels, open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.exit_codes import ExitCode
from clause_tracer.cli.pipeline import draft_steps
from clause_tracer.cli.playbook_file import read_playbook_file
from clause_tracer.cli.runner import run_steps
from clause_tracer.cli.starter import STARTER_ID
from clause_tracer.cli.words import message_line, plain_words
from clause_tracer.core import (
    Playbook,
    PlaybookFormatError,
    PlaybookId,
    PrivacyMode,
    RawKind,
    RawRecord,
    ReviewId,
    ReviewRow,
    ReviewStatus,
    UnreadableFileError,
)

HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp", "Cs"})


def screen_text(text: str) -> str:
    """Text as the screen may show it: a hidden character becomes one space."""

    return "".join(
        " " if unicodedata.category(character) in HIDDEN_CATEGORIES else character
        for character in text
    )


def review(env: CliEnv, *, input_path: Path, playbook_path: Path | None) -> ExitCode:
    """Save a Draft for one contract file, then run its Draft steps."""

    try:
        data = input_path.read_bytes()
    except OSError:
        raise UnreadableFileError({"reason": "cannot_open"}) from None
    name = input_path.name.encode("utf-8", "replace").decode("utf-8")
    document = env.reader(data, name=name)

    imported: Playbook | None = None
    if playbook_path is not None:
        try:
            playbook_data = playbook_path.read_bytes()
        except OSError:
            raise PlaybookFormatError({"reason": "unreadable"}) from None
        imported = read_playbook_file(playbook_data, playbook_id=PlaybookId(uuid.uuid4().hex))
        _line(
            env.stdout,
            plain_words(
                "playbook_imported",
                None,
                {
                    "name": screen_text(imported.name),
                    "side": screen_text(imported.side),
                    "positions": len(imported.positions),
                },
            ),
        )

    with open_engine(env) as engine:
        playbook_id = STARTER_ID
        if imported is not None:
            playbook_id = imported.id
            for playbook in engine.store.list_playbooks():
                same = dataclasses.replace(playbook, id=imported.id) == imported
                if not playbook.starter and same:
                    playbook_id = playbook.id
                    break
            else:
                engine.store.save_playbook(imported)
        review_id = ReviewId(uuid.uuid4().hex)
        now = env.clock.now()
        engine.store.create_review(
            ReviewRow(
                review_id=review_id,
                schema_version=1,
                name=name,
                status=ReviewStatus.DRAFT,
                playbook_id=playbook_id,
                privacy_mode=(
                    PrivacyMode.ON if engine.settings.private_mode_default else PrivacyMode.OFF
                ),
                created_at=now,
                last_change=now,
            )
        )
        engine.store.save_raw(
            RawRecord(
                record_id=new_record_id(),
                schema_version=1,
                review_id=review_id,
                kind=RawKind.SOURCE_FILE,
                payload=data,
                saved_at=now,
            )
        )
        for warning in document.warnings:
            values = {"n": warning.page} if warning.page is not None else {}
            _line(env.stderr, message_line(warning.code, None, values))

        flag = env.new_cancel_flag()
        with ctrl_c_cancels(flag, enabled=env.catch_ctrl_c):
            outputs = run_steps(
                review_id,
                draft_steps(
                    source_name=name,
                    reader=env.reader,
                    detector=env.detector,
                    already_read=document,
                ),
                engine.deps,
                flag,
            )

    _line(
        env.stdout,
        plain_words(
            "draft_saved",
            None,
            {
                "id": review_id,
                "clauses": len(outputs["split"]),  # type: ignore[arg-type]
                "items": len(outputs["group"]),  # type: ignore[arg-type]
                "warnings": len(document.warnings),
            },
        ),
    )
    _line(env.stdout, plain_words("next_privacy", None, {"id": review_id}))
    return ExitCode.OK


def _line(stream: TextIO, text: str) -> None:
    stream.write(text + "\n")
    stream.flush()
