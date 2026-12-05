"""The composition root: the one place that builds adapters (S6-M4-T15).

ADR 0005 keeps adapters out of the rules. `cli` builds them here and
passes them in.
"""

import threading
import uuid
from datetime import UTC, datetime

from clause_tracer.cli.events import EventSink
from clause_tracer.cli.runner import RunDeps
from clause_tracer.cli.settings_file import fixed_settings
from clause_tracer.core import AiClient, Clock, RecordId, ReviewStore, Settings


class SystemClock:
    """The real clock: the current time, timezone-aware and in UTC."""

    def now(self) -> datetime:
        """Return the current time."""

        return datetime.now(UTC)


class CancelFlag:
    """One run's cancel switch; a cancel names one review (N16)."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def set(self) -> None:
        """Ask the run to stop."""

        self._event.set()

    def __call__(self) -> bool:
        """Report whether the run was asked to stop."""

        return self._event.is_set()


def new_record_id() -> RecordId:
    """A new record id, unique across every review."""

    return RecordId(uuid.uuid4().hex)


def build_run_deps(
    *,
    store: ReviewStore,
    settings: Settings,
    events: EventSink,
    ai_client: AiClient | None,
    clock: Clock | None = None,
) -> RunDeps:
    """The runner's dependencies, with the real clock and new ids unless given."""

    return RunDeps(
        store=store,
        clock=clock or SystemClock(),
        events=events,
        get_settings=fixed_settings(settings),
        ai_client=ai_client,
        new_record_id=new_record_id,
    )
