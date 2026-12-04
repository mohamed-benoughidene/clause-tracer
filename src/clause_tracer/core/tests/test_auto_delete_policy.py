"""The auto-delete policy rules (S6-M1-T8, Spec 9, N7)."""

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from clause_tracer.core import (
    AutoDeletePolicy,
    apply_auto_delete_setting,
    days_in_force,
)
from clause_tracer.core.auto_delete import LOWERING_GRACE
from clause_tracer.core.tests.owner_tables import (
    TABLES_DIR,
    as_datetime,
    as_int,
    load_table,
)

NOW = datetime(2026, 11, 16, 9, 0, 0, tzinfo=UTC)

TABLE = TABLES_DIR / "auto_delete_policy.toml"
CASE_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "before_days",
        "before_previous_days",
        "before_lowered_at",
        "setting",
        "now",
        "after_days",
        "after_previous_days",
        "after_lowered_at",
        "in_force",
        "later",
        "in_force_later",
    }
)
REQUIRED: frozenset[str] = frozenset(
    {"id", "setting", "now", "after_days", "in_force", "later", "in_force_later"}
)

_TABLE = load_table(TABLE, case_keys=CASE_KEYS, required=REQUIRED)
_ROWS: list[dict[str, object]] = [dict(row) for row in _TABLE.cases]
_IDS = [str(row["id"]) for row in _ROWS]


def _before_policy(row: dict[str, object]) -> AutoDeletePolicy | None:
    if "before_days" not in row:
        return None
    where = f"case {row['id']}"
    previous_days: int | None = None
    if "before_previous_days" in row:
        previous_days = as_int(row["before_previous_days"], f"{where} before_previous_days")
    lowered_at: datetime | None = None
    if "before_lowered_at" in row:
        lowered_at = as_datetime(row["before_lowered_at"], f"{where} before_lowered_at")
    return AutoDeletePolicy(
        schema_version=1,
        days=as_int(row["before_days"], f"{where} before_days"),
        previous_days=previous_days,
        lowered_at=lowered_at,
    )


@pytest.mark.parametrize("row", _ROWS, ids=_IDS)
def test_auto_delete_policy_table(row: dict[str, object]) -> None:
    where = f"case {row['id']}"
    before = _before_policy(row)
    setting = as_int(row["setting"], f"{where} setting")
    now = as_datetime(row["now"], f"{where} now")
    later = as_datetime(row["later"], f"{where} later")

    after = apply_auto_delete_setting(before, setting, now)

    assert after.days == as_int(row["after_days"], f"{where} after_days")
    expected_previous = None
    if "after_previous_days" in row:
        expected_previous = as_int(row["after_previous_days"], f"{where} after_previous_days")
    assert after.previous_days == expected_previous
    expected_lowered = None
    if "after_lowered_at" in row:
        expected_lowered = as_datetime(row["after_lowered_at"], f"{where} after_lowered_at")
    assert after.lowered_at == expected_lowered
    assert days_in_force(after, now) == as_int(row["in_force"], f"{where} in_force")
    assert days_in_force(after, later) == as_int(row["in_force_later"], f"{where} in_force_later")


def test_auto_delete_policy_table_has_rows() -> None:
    assert len(_ROWS) > 0


@given(
    old=st.sampled_from([7, 30, 90]),
    new=st.sampled_from([7, 30, 90]),
    now=st.datetimes(
        min_value=datetime(2000, 1, 1),
        max_value=datetime(2100, 1, 1),
        timezones=st.just(UTC),
    ),
    offset=st.timedeltas(min_value=timedelta(0), max_value=timedelta(days=4)),
)
def test_lowering_holds_the_old_value_for_three_days(
    old: int, new: int, now: datetime, offset: timedelta
) -> None:
    # Promise test: auto-delete runs on schedule (Spec 9).
    assume(new < old)
    before = AutoDeletePolicy(schema_version=1, days=old, previous_days=None, lowered_at=None)
    after = apply_auto_delete_setting(before, new, now)
    expected = old if offset < LOWERING_GRACE else new
    assert days_in_force(after, now + offset) == expected


def test_setting_below_one_raises() -> None:
    with pytest.raises(ValueError, match="days must be 1 or more"):
        apply_auto_delete_setting(None, 0, NOW)


def test_naive_now_raises() -> None:
    policy = AutoDeletePolicy(schema_version=1, days=7, previous_days=None, lowered_at=None)
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        apply_auto_delete_setting(policy, 30, NOW.replace(tzinfo=None))
    with pytest.raises(ValueError, match="datetime must be timezone-aware"):
        days_in_force(policy, NOW.replace(tzinfo=None))
