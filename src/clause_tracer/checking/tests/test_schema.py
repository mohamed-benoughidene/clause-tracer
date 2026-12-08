"""Tests of the provider-neutral schema builder (S8-M2-T3)."""

import json
from collections.abc import Iterator
from typing import ClassVar, cast

import pytest
from pydantic import BaseModel, ConfigDict, Field

from clause_tracer.checking.replies import REPLY_MODELS
from clause_tracer.checking.schema import (
    SchemaKeywordError,
    build_schema,
    check_schema_keywords,
    schema_id,
)


def _objects(node: object) -> Iterator[dict[str, object]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _objects(value)
    elif isinstance(node, list):
        for item in node:
            yield from _objects(item)


def test_every_field_is_required() -> None:
    class WithDefault(BaseModel):
        name: str = "x"

    schema = build_schema(WithDefault)
    assert schema["required"] == ["name"]


def test_optional_field_is_any_of_with_null() -> None:
    class OptionalNote(BaseModel):
        note: str | None = None

    schema = build_schema(OptionalNote)
    properties = cast(dict[str, object], schema["properties"])
    note = cast(dict[str, object], properties["note"])
    branches = cast(list[dict[str, object]], note["anyOf"])
    assert {"type": "null"} in branches


def test_no_title_or_default_survives() -> None:
    class Inner(BaseModel):
        x: str

    class Outer(BaseModel):
        inner: Inner
        count: int = 3

    schema = build_schema(Outer)
    for node in _objects(schema):
        assert "title" not in node
        assert "default" not in node


def test_a_field_named_title_or_default_is_kept() -> None:
    class Sample(BaseModel):
        model_config = ConfigDict(extra="forbid")
        SCHEMA_VERSION: ClassVar[int] = 1

        title: str
        default: str
        other: str

    schema = build_schema(Sample)
    properties = cast(dict[str, object], schema["properties"])
    assert set(properties) == {"title", "default", "other"}
    assert schema["required"] == ["title", "default", "other"]
    for name in ("title", "default", "other"):
        field = cast(dict[str, object], properties[name])
        assert "title" not in field


def test_nested_model_is_inlined() -> None:
    class Inner(BaseModel):
        x: str

    class Outer(BaseModel):
        inner: Inner = Field(description="the inner part")

    schema = build_schema(Outer)
    assert "$defs" not in schema
    for node in _objects(schema):
        assert "$ref" not in node
    properties = cast(dict[str, object], schema["properties"])
    inner = cast(dict[str, object], properties["inner"])
    inner_properties = cast(dict[str, object], inner["properties"])
    assert inner_properties["x"] == {"type": "string"}
    assert inner["description"] == "the inner part"


def test_additional_properties_false_on_every_object() -> None:
    class Inner(BaseModel):
        x: str

    class Outer(BaseModel):
        inner: Inner
        data: dict[str, str]

    schema = build_schema(Outer)
    for node in _objects(schema):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False


def test_a_length_bound_is_refused() -> None:
    class Bounded(BaseModel):
        name: str = Field(max_length=5)

    with pytest.raises(SchemaKeywordError) as info:
        build_schema(Bounded)
    assert info.value.keyword == "maxLength"


def test_an_unknown_keyword_names_its_path() -> None:
    schema = {"type": "object", "properties": {"a": {"type": "string", "pattern": "x"}}}
    with pytest.raises(SchemaKeywordError) as info:
        check_schema_keywords(schema)
    assert info.value.keyword == "pattern"
    assert info.value.path == "properties.a"


def test_schema_id_includes_the_version() -> None:
    class Sample(BaseModel):
        SCHEMA_VERSION: ClassVar[int] = 3

        name: str

    assert schema_id(Sample) == "sample_v3"


def test_a_400_clause_id_enum_stays_under_the_character_limit() -> None:
    ids = [f"c{number}" for number in range(1, 401)]

    class ManyIds(BaseModel):
        clause_id: str = Field(json_schema_extra={"enum": ids})  # type: ignore[dict-item]

    schema = build_schema(ManyIds)
    assert len(json.dumps(schema)) < 5000


def test_every_reply_model_builds() -> None:
    for model in REPLY_MODELS:
        assert build_schema(model)
