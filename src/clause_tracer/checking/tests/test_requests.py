"""Tests of the request builder (S8-M2-T6)."""

from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel

from clause_tracer.checking.prompts import load_prompt
from clause_tracer.checking.requests import CallSettings, build_request
from clause_tracer.checking.schema import build_schema
from clause_tracer.core import AiRequest, PrivacyMode, StepInputs, request_sha256

TEST_PROMPTS = Path(__file__).parent / "prompts_for_test"


class Sample(BaseModel):
    SCHEMA_VERSION: ClassVar[int] = 1

    name: str


def _request(
    *, retry_note: str | None = None, privacy_mode: PrivacyMode = PrivacyMode.ON
) -> AiRequest:
    return build_request(
        prompt=load_prompt("demo", 1, folder=TEST_PROMPTS),
        slots={"clause": "5.4"},
        inputs=StepInputs(),
        model=Sample,
        settings=CallSettings(model="test-model", privacy_mode=privacy_mode),
        max_tokens=200,
        retry_note=retry_note,
    )


def test_same_inputs_give_the_same_request_hash() -> None:
    assert request_sha256(_request()) == request_sha256(_request())


def test_a_retry_note_changes_the_hash() -> None:
    assert request_sha256(_request()) != request_sha256(_request(retry_note="wrong_shape"))


def test_the_schema_is_in_the_request() -> None:
    assert _request().json_schema == build_schema(Sample)


def test_the_step_and_prompt_id_are_set() -> None:
    request = _request()
    assert request.step == "demo"
    assert request.prompt_id == "demo_v1"
    assert request.prompt_version == 1


def test_a_privacy_mode_change_changes_the_hash() -> None:
    assert request_sha256(_request()) != request_sha256(_request(privacy_mode=PrivacyMode.OFF))
