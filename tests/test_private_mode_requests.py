"""What goes to the AI service, and what never does (S9-M4-T6).

Spec 8.1 and 8.2: private mode asks for zero-retention endpoints only, and the
body holds only placeholder text and position text. Every request of the Spec
14.5 replay goes through the real body builder, and a canary key and canary
contract text go through the real client with its logs and errors watched.
"""

import dataclasses
import json
import logging
from typing import Any

import httpx2
import pytest

from clause_tracer.adapters.openrouter import OpenRouterClient
from clause_tracer.adapters.openrouter.request import build_body
from clause_tracer.adapters.openrouter.tests.samples import sample_request
from clause_tracer.core import (
    AiRecord,
    AiRequest,
    InvalidApiKeyError,
    ModelServiceError,
    PrivacyMode,
    PromptMessage,
)
from tests.test_stage8_end_to_end import SampleRun, sample_run  # noqa: F401

FORBIDDEN_KEYS = ("temperature", "reasoning", "plugins", "tools", "usage", "transforms")
CANARY_KEY = "sk-or-v1-canary-key-never-logged"
CANARY_TEXT = "Brightline Studio Ltd canary clause"


def _all_keys(node: object) -> set[str]:
    if isinstance(node, dict):
        return set(node) | {key for value in node.values() for key in _all_keys(value)}
    if isinstance(node, list):
        return {key for value in node for key in _all_keys(value)}
    return set()


def _object_nodes(node: object) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, dict):
        if node.get("type") == "object":
            found.append(node)
        for value in node.values():
            found.extend(_object_nodes(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_object_nodes(value))
    return found


def _bodies(sample_run: SampleRun) -> list[tuple[AiRecord, dict[str, object]]]:  # noqa: F811
    return [(record, build_body(record.request)) for record in sample_run.records]


def test_every_replayed_request_asks_for_zero_retention_in_private_mode(
    sample_run: SampleRun,  # noqa: F811
) -> None:
    pairs = _bodies(sample_run)
    assert pairs
    for record, body in pairs:
        assert record.request.privacy_mode is PrivacyMode.ON
        assert body["provider"] == {
            "zdr": True,
            "data_collection": "deny",
            "require_parameters": True,
        }
        assert body["stream"] is False


def test_no_request_holds_a_setting_the_app_never_sends(
    sample_run: SampleRun,  # noqa: F811
) -> None:
    for record, body in _bodies(sample_run):
        keys = _all_keys(body)
        for forbidden in FORBIDDEN_KEYS:
            assert forbidden not in keys, f"{record.step} sends {forbidden}"


def test_every_schema_sent_is_strict_and_closed(sample_run: SampleRun) -> None:  # noqa: F811
    for record, body in _bodies(sample_run):
        fmt: Any = body["response_format"]
        assert fmt["type"] == "json_schema"
        assert fmt["json_schema"]["strict"] is True
        assert "maxItems" not in _all_keys(fmt), record.step
        for node in _object_nodes(fmt["json_schema"]["schema"]):
            assert node.get("additionalProperties") is False, record.step
            assert set(node.get("required", [])) == set(node.get("properties", {})), record.step


def test_the_two_first_messages_of_a_position_call_are_one_cached_block(
    sample_run: SampleRun,  # noqa: F811
) -> None:
    for record, body in _bodies(sample_run):
        if record.step != "match_position":
            continue
        messages: Any = body["messages"]
        assert [m["role"] for m in messages] == ["system", "user"]
        blocks = messages[1]["content"]
        assert "cache_control" in blocks[0]
        assert "cache_control" not in blocks[-1]


def _answer_ok(request: httpx2.Request) -> httpx2.Response:
    body = {
        "id": "gen-1",
        "model": "m",
        "provider": "P",
        "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }
    return httpx2.Response(200, content=json.dumps(body).encode())


def _answer_401(request: httpx2.Request) -> httpx2.Response:
    echo = {"error": {"code": 401, "message": f"bad key {CANARY_KEY} for {CANARY_TEXT}"}}
    return httpx2.Response(401, content=json.dumps(echo).encode())


def _canary_request() -> AiRequest:
    base = sample_request("cached_private")
    return dataclasses.replace(base, messages=(PromptMessage(role="user", text=CANARY_TEXT),))


def test_the_key_and_the_contract_never_reach_a_log_or_an_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    ok = OpenRouterClient(key=lambda: CANARY_KEY, transport=httpx2.MockTransport(_answer_ok))
    ok.complete(_canary_request())
    ok.close()
    bad = OpenRouterClient(key=lambda: CANARY_KEY, transport=httpx2.MockTransport(_answer_401))
    with pytest.raises(ModelServiceError) as caught:
        bad.complete(_canary_request())
    bad.close()
    error = caught.value
    seen = [caplog.text, str(error), repr(error), repr(ok), repr(bad), repr(error.__cause__)]
    assert error.__cause__ is None
    assert error.__suppress_context__ or error.__context__ is None
    for text in seen:
        assert CANARY_KEY not in text
        assert CANARY_TEXT not in text


def test_the_transport_loggers_stay_quiet() -> None:
    logging.getLogger("httpx2").setLevel(logging.DEBUG)
    OpenRouterClient(key=lambda: "k", transport=httpx2.MockTransport(_answer_ok)).close()
    assert logging.getLogger("httpx2").level == logging.WARNING
    assert logging.getLogger("httpcore2").level == logging.WARNING


@pytest.mark.parametrize("raised", [httpx2.ConnectError, httpx2.ReadTimeout, httpx2.DecodingError])
def test_a_transport_error_that_holds_the_key_never_reaches_the_user(
    raised: type[httpx2.RequestError], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    def broken(request: httpx2.Request) -> httpx2.Response:
        raise raised(f"failed with {CANARY_KEY} and {CANARY_TEXT}", request=request)

    sleeps: list[float] = []
    client = OpenRouterClient(
        key=lambda: CANARY_KEY, transport=httpx2.MockTransport(broken), sleep=sleeps.append
    )
    with pytest.raises(ModelServiceError) as caught:
        client.complete(_canary_request())
    client.close()
    error = caught.value
    assert error.__cause__ is None
    assert error.__context__ is None
    for text in (caplog.text, str(error), repr(error), repr(error.args), repr(error.__dict__)):
        assert CANARY_KEY not in text
        assert CANARY_TEXT not in text


@pytest.mark.parametrize("key", [f"{CANARY_KEY}\u200b", f"{CANARY_KEY}\u00e9"])
def test_a_key_that_cannot_be_sent_is_refused_and_stays_out_of_the_error(key: str) -> None:
    sent: list[httpx2.Request] = []

    def count(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        return _answer_ok(request)

    client = OpenRouterClient(key=lambda: key, transport=httpx2.MockTransport(count))
    with pytest.raises(InvalidApiKeyError) as caught:
        client.complete(_canary_request())
    client.close()
    error = caught.value
    assert not sent
    assert error.__cause__ is None
    assert error.__context__ is None
    for text in (str(error), repr(error), repr(error.args), repr(error.__dict__)):
        assert CANARY_KEY not in text
