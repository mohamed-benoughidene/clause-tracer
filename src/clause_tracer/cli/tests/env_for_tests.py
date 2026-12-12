"""Build a `CliEnv` for the command tests (S6-M5-T12).

The end-to-end test in `tests/` imports it too, so it lives here and not
in a `conftest.py`.
"""

import io
import json
from collections.abc import Callable, Mapping
from pathlib import Path

from clause_tracer.adapters.keyring import InMemoryPasswordBackend, PasswordBackend
from clause_tracer.adapters.storage.codec import encode
from clause_tracer.cli._wiring import CancelFlag, new_record_id
from clause_tracer.cli.engine import open_engine
from clause_tracer.cli.env import CliEnv
from clause_tracer.cli.pipeline import NoDetector, Reader
from clause_tracer.cli.steps import StepSpec
from clause_tracer.cli.tests.steps_for_tests import NOW
from clause_tracer.core import (
    AiClient,
    CallInputs,
    FixedClock,
    Party,
    PiiDetector,
    RawKind,
    RawRecord,
    ReviewId,
)
from clause_tracer.core.tests.shapes_for_tests import EchoInputs
from clause_tracer.ingest import read_file


def make_env(
    tmp_path: Path,
    *,
    settings: Mapping[str, object] | None = None,
    stdout_is_terminal: bool = True,
    reader: Reader | None = None,
    extra_steps: tuple[StepSpec, ...] = (),
    ai_client: AiClient | None = None,
    cancel_flag: CancelFlag | None = None,
    clock: FixedClock | None = None,
    backend: PasswordBackend | None = None,
    detector: PiiDetector | None = None,
    detector_name: str | None = None,
    read_line: Callable[[str], str | None] | None = None,
) -> CliEnv:
    """One command-line environment with a settings file under `tmp_path`."""

    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    data = {
        "default_model": "m1",
        "data_dir": str(tmp_path / "data"),
        **dict(settings or {}),
    }
    (config_dir / "settings.json").write_text(json.dumps(data), encoding="utf-8")

    def refuse(prompt: str) -> str:
        raise AssertionError("this test asks for no passphrase")

    def new_flag() -> CancelFlag:
        return cancel_flag if cancel_flag is not None else CancelFlag()

    return CliEnv(
        settings_path=config_dir / "settings.json",
        clock=clock or FixedClock(NOW),
        password_backend=backend or InMemoryPasswordBackend(),
        ask_passphrase=refuse,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
        stdout_is_terminal=stdout_is_terminal,
        reader=reader or read_file,
        detector=detector or NoDetector(),
        detector_name=detector_name or "none",
        extra_steps=extra_steps,
        ai_client=ai_client,
        input_classes={
            "echo": EchoInputs,
            "match_position": CallInputs,
            "match_clause": CallInputs,
            "match_pair": CallInputs,
            "extract": CallInputs,
            "governing_law": CallInputs,
            "judge": CallInputs,
            "words_text": CallInputs,
            "vague_text": CallInputs,
            "clause_type": CallInputs,
        },
        new_cancel_flag=new_flag,
        catch_ctrl_c=False,
        read_line=read_line or _no_line,
    )


def _no_line(prompt: str) -> str | None:
    """Read no line, for a test that asks nothing."""

    return None


def type_one_party(env: CliEnv, review_id: ReviewId) -> None:
    """Save one party in a review, as `privacy --party` does."""

    now = env.clock.now()
    with open_engine(env) as engine:
        engine.store.save_raw(
            RawRecord(
                record_id=new_record_id(),
                schema_version=1,
                review_id=review_id,
                kind=RawKind.PARTY_DETAILS,
                payload=encode((Party(name="Zebulon Quillfeather", address=None, yours=True),)),
                saved_at=now,
            )
        )
        engine.store.mark_changed(review_id, now)
