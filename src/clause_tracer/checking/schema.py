"""The provider-neutral schema builder (S8-M2-T3; ADR 0015).

The schema of a reply is built from its Pydantic model and then cut down to
a closed allow-list of JSON-schema keywords. What a provider adds or drops
is the adapter's job (stage 9); this module decides nothing about a
provider.
"""

import re
from collections.abc import Mapping
from typing import cast

from pydantic import BaseModel

ALLOWED_KEYWORDS: frozenset[str] = frozenset(
    {
        "type",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "enum",
        "anyOf",
        "description",
        "minItems",
        "maxItems",
    }
)


class SchemaKeywordError(ValueError):
    """A schema keyword outside the allow-list, with where it was found."""

    def __init__(self, path: str, keyword: str) -> None:
        super().__init__(f"{keyword} at {path}")
        self.path = path
        self.keyword = keyword


def build_schema(model: type[BaseModel]) -> dict[str, object]:
    """The provider-neutral schema of one reply model."""

    raw = model.model_json_schema()
    defs = raw.pop("$defs", None) or {}
    inlined = _inline_references(raw, defs)
    cleaned = cast(dict[str, object], _clean(inlined))
    check_schema_keywords(cleaned)
    return cleaned


def check_schema_keywords(schema: Mapping[str, object]) -> None:
    """Raise SchemaKeywordError for the first keyword outside the allow-list."""

    _check_keywords(schema, "")


def schema_id(model: type[BaseModel]) -> str:
    """The model's name in snake case, its version, e.g. `extract_reply_v1`."""

    name = re.sub(r"(?<!^)(?=[A-Z])", "_", model.__name__).lower()
    version = model.SCHEMA_VERSION  # type: ignore[attr-defined]
    return f"{name}_v{version}"


def _inline_references(node: object, defs: Mapping[str, object]) -> object:
    if isinstance(node, dict):
        reference = node.get("$ref")
        if isinstance(reference, str) and reference.startswith("#/$defs/"):
            name = reference.removeprefix("#/$defs/")
            target = defs[name]
            if not isinstance(target, dict):
                raise TypeError(f"definition {name} is not an object")
            siblings = {key: value for key, value in node.items() if key != "$ref"}
            return _inline_references({**target, **siblings}, defs)
        return {key: _inline_references(value, defs) for key, value in node.items()}
    if isinstance(node, list):
        return [_inline_references(item, defs) for item in node]
    return node


def _clean(node: object) -> object:
    if isinstance(node, list):
        return [_clean(item) for item in node]
    if not isinstance(node, dict):
        return node
    result: dict[str, object] = {}
    for key, value in node.items():
        if key == "properties" and isinstance(value, dict):
            result["properties"] = {name: _clean(sub) for name, sub in value.items()}
            continue
        if key in ("title", "default"):
            continue
        new_key = "anyOf" if key == "oneOf" else key
        result[new_key] = _clean(value)
    properties = result.get("properties")
    if result.get("type") == "object":
        result["additionalProperties"] = False
        if isinstance(properties, dict):
            result["required"] = list(properties)
    return result


def _check_keywords(node: object, path: str) -> None:
    if isinstance(node, list):
        for index, item in enumerate(node):
            _check_keywords(item, f"{path}[{index}]")
        return
    if not isinstance(node, dict):
        return
    for key, value in node.items():
        child_path = f"{path}.{key}" if path else key
        if key == "properties" and isinstance(value, dict):
            for name, sub in value.items():
                _check_keywords(sub, f"{child_path}.{name}")
            continue
        if key not in ALLOWED_KEYWORDS:
            raise SchemaKeywordError(path or "<root>", key)
        _check_keywords(value, child_path)
