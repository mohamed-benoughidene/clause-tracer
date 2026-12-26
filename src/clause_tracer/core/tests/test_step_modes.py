"""step_modes: which run steps ran in private mode (S12D-M1-T4)."""

import dataclasses
from datetime import UTC, datetime

from clause_tracer.core import PrivacyMode
from clause_tracer.core.ai import AiRecord, step_modes
from clause_tracer.core.ids import RecordId
from clause_tracer.core.tests.shapes_for_tests import make_record, make_request

NOW = datetime(2026, 12, 26, 9, 0, 0, tzinfo=UTC)
STEPS = frozenset({"extract", "judge"})


def _record(step: str, mode: PrivacyMode, *, record_id: str = "r") -> AiRecord:
    base = make_record(record_id, "review-1", NOW)
    request = make_request(step=step, privacy_mode=mode)
    return dataclasses.replace(base, step=step, request=request, record_id=RecordId(record_id))


def test_all_on_gives_on_for_every_step() -> None:
    records = [_record("extract", PrivacyMode.ON), _record("judge", PrivacyMode.ON, record_id="s")]
    assert step_modes(records, steps=STEPS) == {"extract": PrivacyMode.ON, "judge": PrivacyMode.ON}


def test_all_off_gives_off_for_every_step() -> None:
    records = [
        _record("extract", PrivacyMode.OFF),
        _record("judge", PrivacyMode.OFF, record_id="s"),
    ]
    assert step_modes(records, steps=STEPS) == {
        "extract": PrivacyMode.OFF,
        "judge": PrivacyMode.OFF,
    }


def test_mixed_steps_keep_their_own_mode() -> None:
    records = [_record("extract", PrivacyMode.ON), _record("judge", PrivacyMode.OFF, record_id="s")]
    assert step_modes(records, steps=STEPS) == {
        "extract": PrivacyMode.ON,
        "judge": PrivacyMode.OFF,
    }


def test_one_step_with_calls_in_both_modes_is_off() -> None:
    records = [
        _record("extract", PrivacyMode.ON, record_id="a"),
        _record("extract", PrivacyMode.OFF, record_id="b"),
    ]
    assert step_modes(records, steps=STEPS) == {"extract": PrivacyMode.OFF}


def test_a_step_with_no_call_is_left_out() -> None:
    assert step_modes([_record("extract", PrivacyMode.ON)], steps=STEPS) == {
        "extract": PrivacyMode.ON
    }


def test_no_records_gives_nothing() -> None:
    assert step_modes([], steps=STEPS) == {}


def test_a_record_of_another_step_is_left_out() -> None:
    records = [_record("recheck_extract", PrivacyMode.OFF)]
    assert step_modes(records, steps=STEPS) == {}


def test_a_failed_call_counts_for_its_mode() -> None:
    base = _record("judge", PrivacyMode.OFF)
    failed = dataclasses.replace(base, reply=None, error_code="no_private_model")
    assert step_modes([failed], steps=STEPS) == {"judge": PrivacyMode.OFF}


def test_report_mode_words_exist() -> None:
    from clause_tracer.core.report import ReportPrivateMode

    assert {mode.value for mode in ReportPrivateMode} == {"on", "off", "mixed"}
