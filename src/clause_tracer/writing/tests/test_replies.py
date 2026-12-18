"""The rewrite reply model (S11-M2-T1)."""

import pydantic
import pytest

from clause_tracer.writing.replies import RewriteReply


def test_a_reply_reads_strictly() -> None:
    reply = RewriteReply.model_validate({"edits": [{"old": "a", "new": "b"}]}, strict=True)
    assert reply.edits[0].old == "a"


def test_an_extra_key_is_refused() -> None:
    with pytest.raises(pydantic.ValidationError):
        RewriteReply.model_validate({"edits": [], "extra": 1})
    with pytest.raises(pydantic.ValidationError):
        RewriteReply.model_validate({"edits": [{"old": "a", "new": "b", "extra": 1}]})


def test_a_missing_new_is_refused() -> None:
    with pytest.raises(pydantic.ValidationError):
        RewriteReply.model_validate({"edits": [{"old": "a"}]})


def test_the_schema_is_closed() -> None:
    schema = RewriteReply.model_json_schema()
    assert schema["additionalProperties"] is False
    assert schema["$defs"]["RewriteEdit"]["additionalProperties"] is False
