"""The auto-delete date rules (Spec 9).

Pure functions over datetimes. None reads a clock: the caller passes now
in, through the Clock port (T2). A review is deleted when now reaches its
due date; the warning window is the last three days before it. A setting
lowered recently holds a three-day grace, so old reviews do not fall due
at once. A clock behind the last change is never due, so a jump backwards
deletes nothing.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta

from clause_tracer.core.enums import ReviewStatus
from clause_tracer.core.ids import ReviewId
from clause_tracer.core.store_records import AutoDeletePolicy, ReviewRow

WARNING_WINDOW = timedelta(days=3)
LOWERING_GRACE = timedelta(days=3)


def _check_datetime(value: datetime) -> None:
    if value.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")


def _check_days(days: int) -> None:
    if days < 1:
        raise ValueError("days must be 1 or more")


def due_at(last_change: datetime, days: int, protected_until: datetime | None = None) -> datetime:
    """When the review falls due: last_change + days, or the grace's end when later."""

    _check_datetime(last_change)
    _check_days(days)
    due = last_change + timedelta(days=days)
    if protected_until is not None:
        _check_datetime(protected_until)
        if protected_until > due:
            return protected_until
    return due


def is_due(
    last_change: datetime, days: int, now: datetime, protected_until: datetime | None = None
) -> bool:
    """True when now has reached the due date; a clock behind last_change is never due."""

    _check_datetime(now)
    return now >= due_at(last_change, days, protected_until)


def in_warning_window(
    last_change: datetime, days: int, now: datetime, protected_until: datetime | None = None
) -> bool:
    """True when now is in the last three days before the due date."""

    _check_datetime(now)
    due = due_at(last_change, days, protected_until)
    return due - WARNING_WINDOW <= now < due


def protected_until_after_lowering(lowered_at: datetime) -> datetime:
    """The end of the grace held after the auto-delete setting was lowered."""

    _check_datetime(lowered_at)
    return lowered_at + LOWERING_GRACE


def apply_auto_delete_setting(
    policy: AutoDeletePolicy | None, setting_days: int, now: datetime
) -> AutoDeletePolicy:
    """The policy after the auto-delete setting is applied at `now` (N7, rule ii).

    The store keeps the last value applied. A lowered value waits three days,
    during which the higher value still applies. Lowering twice within the
    grace keeps the highest value, held for three days from the second change.
    A raised value that is still below the held value keeps the held value.
    A lower value is not applied while the clock is behind the last lowering.
    """

    _check_datetime(now)
    _check_days(setting_days)
    held: int | None = None
    if policy is not None and policy.previous_days is not None and policy.lowered_at is not None:
        grace_is_running = now < policy.lowered_at + LOWERING_GRACE
        if grace_is_running:
            held = policy.previous_days
    if policy is None:
        return AutoDeletePolicy(
            schema_version=1, days=setting_days, previous_days=None, lowered_at=None
        )
    if setting_days == policy.days:
        return policy
    if setting_days < policy.days and policy.previous_days is not None:
        clock_is_behind = policy.lowered_at is not None and now < policy.lowered_at
        if clock_is_behind:
            return policy
    if setting_days > policy.days:
        if held is not None and held > setting_days:
            return AutoDeletePolicy(
                schema_version=1,
                days=setting_days,
                previous_days=held,
                lowered_at=policy.lowered_at,
            )
        return AutoDeletePolicy(
            schema_version=1, days=setting_days, previous_days=None, lowered_at=None
        )
    return AutoDeletePolicy(
        schema_version=1,
        days=setting_days,
        previous_days=max(policy.days, held or 0),
        lowered_at=now,
    )


def days_in_force(policy: AutoDeletePolicy, now: datetime) -> int:
    """The auto-delete value auto-delete uses at `now` (N7, rule ii).

    While a lowered value is inside its three-day grace, the higher value
    still applies. A clock behind `lowered_at` therefore keeps the higher
    value too.
    """

    _check_datetime(now)
    if policy.previous_days is not None and policy.lowered_at is not None:
        grace_is_running = now < policy.lowered_at + LOWERING_GRACE
        if grace_is_running:
            return policy.previous_days
    return policy.days


def would_delete(rows: Sequence[ReviewRow], now: datetime, days: int) -> tuple[ReviewId, ...]:
    """The ids of the reviews that auto-delete would delete at `now`.

    A Running review is never deleted, even when it is due (N6).
    """

    return tuple(
        row.review_id
        for row in rows
        if row.status is not ReviewStatus.RUNNING and is_due(row.last_change, days, now)
    )
