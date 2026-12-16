"""One rule says a reply was cut off (S10-M6-T1)."""

import json

from clause_tracer.adapters.openrouter.cut_off import reply_is_cut_off
from clause_tracer.core import AiReply, Usage


def _reply(raw_body: bytes) -> AiReply:
    return AiReply(
        raw_body=raw_body,
        text="",
        model_used="m",
        provider_used="p",
        usage=Usage(input_tokens=1, cached_input_tokens=0, output_tokens=1, cost_usd=None),
        generation_id="g",
    )


def _body(*choices: object) -> bytes:
    return json.dumps({"choices": list(choices)}).encode()


def test_length_finish_reason_is_cut_off() -> None:
    reply = _reply(_body({"finish_reason": "length", "message": {"content": "half"}}))
    assert reply_is_cut_off(reply)


def test_empty_content_with_length_is_cut_off() -> None:
    reply = _reply(_body({"finish_reason": "length", "message": {"content": ""}}))
    assert reply_is_cut_off(reply)


def test_stop_is_not_cut_off() -> None:
    assert not reply_is_cut_off(_reply(_body({"finish_reason": "stop"})))


def test_missing_finish_reason_is_not_cut_off() -> None:
    assert not reply_is_cut_off(_reply(_body({"message": {"content": "x"}})))


def test_body_that_is_not_json_is_not_cut_off() -> None:
    assert not reply_is_cut_off(_reply(b"<html>gateway</html>"))


def test_choices_that_is_not_a_list_is_not_cut_off() -> None:
    assert not reply_is_cut_off(_reply(b'{"choices": {"finish_reason": "length"}}'))


def test_empty_choices_is_not_cut_off() -> None:
    assert not reply_is_cut_off(_reply(b'{"choices": []}'))


def test_first_choice_not_a_dict_is_not_cut_off() -> None:
    assert not reply_is_cut_off(_reply(b'{"choices": ["length"]}'))


def test_body_that_is_not_utf8_is_not_cut_off() -> None:
    assert not reply_is_cut_off(_reply(b"\xff\xfe"))


def test_body_nested_too_deep_is_not_cut_off() -> None:
    assert not reply_is_cut_off(_reply(b"[" * 100000))
