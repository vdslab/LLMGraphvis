from typing import Tuple

from pydantic import BaseModel, Field

from app.services.llm.tool_schema import model_tool_schema, provider_safe_schema


class _Inner(BaseModel):
    value: int = Field(gt=0)


class _Args(BaseModel):
    title: str
    inner: _Inner
    pair: Tuple[int, int]


def test_refs_are_inlined_and_rejected_keywords_removed():
    schema = model_tool_schema(_Args)

    assert "$defs" not in schema
    assert "title" not in schema
    inner = schema["properties"]["inner"]
    assert inner["properties"]["value"]["type"] == "integer"
    assert "exclusiveMinimum" not in inner["properties"]["value"]
    assert schema["properties"]["pair"]["items"] == {"type": "integer"}
    assert "prefixItems" not in schema["properties"]["pair"]


def test_a_parameter_named_title_survives():
    # `title` is a schema keyword, but under `properties` it is a parameter name.
    schema = model_tool_schema(_Args)

    assert "title" in schema["properties"]
    assert "title" in schema["required"]


def test_empty_schema_passes_through():
    assert provider_safe_schema(None) is None
    assert provider_safe_schema({}) == {}
