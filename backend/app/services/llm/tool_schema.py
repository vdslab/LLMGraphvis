"""Turn a JSON Schema into one every provider accepts as a tool's parameters.

Both MCP tools (rendered by FastMCP from Pydantic) and local tools (rendered
from their own Pydantic models) go through `provider_safe_schema`, so a schema
feature one provider rejects is removed in one place for all of them.
"""

from typing import Any

from pydantic import BaseModel

# Keys Gemini's `Schema` type rejects with `extra_forbidden`. The server still
# validates the arguments against the full schema, so dropping them from the
# advertised schema loses nothing.
_UNSUPPORTED_KEYS = (
    "title",
    "$defs",
    "definitions",
    "exclusiveMinimum",
    "exclusiveMaximum",
)

# Keys whose value maps names (of properties) to schemas. A name there is data,
# not a schema keyword: a parameter called `title` must survive.
_NAME_MAPS = ("properties", "patternProperties")


def provider_safe_schema(schema: dict | None) -> dict | None:
    """Inline local `$ref`s, then strip the keywords providers reject."""
    if not schema:
        return schema
    return _sanitize(_resolve_refs(schema, schema))


def model_tool_schema(model: type[BaseModel]) -> dict:
    """The provider-safe parameter schema of a Pydantic model."""
    return provider_safe_schema(model.model_json_schema())


def _resolve_refs(schema: Any, root: dict) -> Any:
    """Replace each local `$ref` (`#/$defs/Name`) with the definition it names."""
    if isinstance(schema, list):
        return [_resolve_refs(item, root) for item in schema]
    if not isinstance(schema, dict):
        return schema

    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/"):
        definition: Any = root
        for part in ref[2:].split("/"):
            definition = definition.get(part) if isinstance(definition, dict) else None
        if definition:
            return _resolve_refs(definition, root)
        return schema

    return {
        key: _resolve_refs(value, root)
        for key, value in schema.items()
        if key not in ("$defs", "definitions")
    }


def _sanitize(schema: Any) -> Any:
    if isinstance(schema, list):
        return [_sanitize(item) for item in schema]
    if not isinstance(schema, dict):
        return schema

    cleaned = {
        key: value for key, value in schema.items() if key not in _UNSUPPORTED_KEYS
    }

    # Pydantic renders Tuple[...] as a draft 2020-12 `prefixItems` tuple, which
    # Gemini rejects. Downgrade it to a homogeneous `items` schema; minItems and
    # maxItems still carry the length.
    prefix_items = cleaned.pop("prefixItems", None)
    if prefix_items and "items" not in cleaned:
        cleaned["items"] = prefix_items[0]

    for key, value in cleaned.items():
        if key in _NAME_MAPS and isinstance(value, dict):
            cleaned[key] = {name: _sanitize(sub) for name, sub in value.items()}
        else:
            cleaned[key] = _sanitize(value)
    return cleaned
