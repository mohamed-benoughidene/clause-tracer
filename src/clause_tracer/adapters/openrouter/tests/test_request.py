"""Tests of the request builder (S9-M4-T4)."""

from typing import cast

from clause_tracer.adapters.openrouter.request import (
    build_body,
    content_messages,
    encode_body,
    provider_settings,
    strict_schema,
)
from clause_tracer.adapters.openrouter.tests.samples import SCHEMA, sample_request
from clause_tracer.core import PrivacyMode, PromptMessage


def test_private_mode_asks_for_zero_retention() -> None:
    assert provider_settings(PrivacyMode.ON) == {
        "zdr": True,
        "data_collection": "deny",
        "require_parameters": True,
    }


def test_open_mode_asks_only_for_every_parameter_to_be_supported() -> None:
    assert provider_settings(PrivacyMode.OFF) == {"require_parameters": True}


def test_the_schema_loses_max_items_and_big_min_items_only() -> None:
    cleaned = strict_schema(SCHEMA)
    properties = cleaned["properties"]
    assert isinstance(properties, dict)
    assert properties["clause_ids"] == {"type": "array", "items": {"type": "string"}}
    assert properties["note"]["minItems"] == 1
    assert SCHEMA["properties"]["clause_ids"]["minItems"] == 2  # type: ignore[index]


def test_consecutive_same_role_messages_become_one_with_all_but_the_last_marked() -> None:
    result = content_messages(
        [
            PromptMessage(role="system", text="s"),
            PromptMessage(role="user", text="a"),
            PromptMessage(role="user", text="b"),
            PromptMessage(role="user", text="c"),
        ]
    )
    assert result[0] == {"role": "system", "content": "s"}
    blocks = cast(list[dict[str, object]], result[1]["content"])
    assert [("cache_control" in block) for block in blocks] == [True, True, False]


def test_the_body_never_names_a_setting_the_app_does_not_send() -> None:
    body = build_body(sample_request("plain_open"))
    assert set(body) == {
        "model",
        "max_tokens",
        "stream",
        "provider",
        "reasoning",
        "response_format",
        "messages",
    }


def test_body_asks_for_no_reasoning() -> None:
    body = build_body(sample_request("plain_open"))
    assert body["reasoning"] == {"effort": "none"}


def test_the_bytes_are_compact_utf8_and_keep_non_ascii() -> None:
    assert encode_body({"a": "é", "b": [1]}) == '{"a":"é","b":[1]}'.encode()
