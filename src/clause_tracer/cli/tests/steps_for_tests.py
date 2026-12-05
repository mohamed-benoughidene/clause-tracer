"""Test-only steps and deps for the runner tests (S6-M4-T11 to T13)."""

from datetime import UTC, datetime

from clause_tracer.cli.events import Event, EventSink
from clause_tracer.cli.runner import RunDeps
from clause_tracer.cli.settings_file import fixed_settings
from clause_tracer.cli.steps import StepCall, StepSpec
from clause_tracer.core import (
    AiClient,
    Clock,
    FixedClock,
    PlaybookId,
    PrivacyMode,
    RawKind,
    RecordId,
    ReviewId,
    ReviewRow,
    ReviewStatus,
    ReviewStore,
    Settings,
    Wording,
    WrittenBy,
)

NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)
TEXT = b"Payment is due in 30 days."


def make_row(
    review_id: str,
    *,
    name: str = "Sample review",
    status: ReviewStatus = ReviewStatus.DRAFT,
    privacy_mode: PrivacyMode = PrivacyMode.ON,
) -> ReviewRow:
    """One review row, as the milestone 1 builder makes it."""

    return ReviewRow(
        review_id=ReviewId(review_id),
        schema_version=1,
        name=name,
        status=status,
        playbook_id=PlaybookId("playbook-1"),
        privacy_mode=privacy_mode,
        created_at=NOW,
        last_change=NOW,
    )


class RecordingSink:
    """An EventSink that keeps every event in a list."""

    def __init__(self) -> None:
        self.events: list[Event] = []

    def __call__(self, event: Event) -> None:
        self.events.append(event)


def make_deps(
    store: ReviewStore,
    *,
    ai_client: AiClient | None = None,
    settings: Settings | None = None,
    events: EventSink | None = None,
    clock: Clock | None = None,
) -> RunDeps:
    """The runner's dependencies, with fakes and new record ids from a counter."""

    counter = iter(range(1, 1_000_000))

    def next_record_id() -> RecordId:
        return RecordId(f"rec-{next(counter)}")

    chosen = settings or Settings(
        default_model="m1",
        step_models=(),
        private_mode_default=True,
        send_why_notes=False,
        auto_delete_days=30,
        data_dir="unused",
        log_level="info",
    )
    return RunDeps(
        store=store,
        clock=clock or FixedClock(NOW),
        events=events or RecordingSink(),
        get_settings=fixed_settings(chosen),
        ai_client=ai_client,
        new_record_id=next_record_id,
    )


def count_step(*, version: int = 1, runs: list[str] | None = None) -> StepSpec:
    """A code step that counts the bytes of every pasted text and keeps the count."""

    def run(call: StepCall) -> Wording:
        if runs is not None:
            runs.append("count")
        total = sum(len(payload) for payload in call.raw[RawKind.PASTED_TEXT])
        return Wording(text=str(total), written_by=WrittenBy.CODE)

    return StepSpec(
        name="count",
        version=version,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(RawKind.PASTED_TEXT,),
        step_inputs=(),
        run=run,
    )


def upper_step(*, runs: list[str] | None = None) -> StepSpec:
    """A code step that reads the count step and adds an exclamation mark."""

    def run(call: StepCall) -> Wording:
        if runs is not None:
            runs.append("upper")
        count = call.outputs["count"]
        if not isinstance(count, Wording):
            raise TypeError("the count step did not return a wording")
        return Wording(text=count.text + "!", written_by=WrittenBy.CODE)

    return StepSpec(
        name="upper",
        version=1,
        output_shape=Wording,
        output_many=False,
        prompt_hash=None,
        raw_inputs=(),
        step_inputs=("count",),
        run=run,
    )


def never_cancelled() -> bool:
    """A cancel check that stays false."""

    return False
