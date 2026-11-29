"""The tool packages export exactly the registered tools."""

import asyncio

from app.core.mcp import mcp
from app.mcp import tools

DOMAINS = ("network_", "node_", "subgraph_", "analysis_", "layout_", "visualization_")


def _registered() -> set[str]:
    return {tool.name for tool in asyncio.run(mcp.list_tools())}


def test_every_registered_tool_is_exported():
    assert _registered() <= set(dir(tools))


def test_nothing_else_with_a_tool_name_is_exported():
    # A star import once leaked `visualization_builder`, a logic module, as if
    # it were a tool.
    exported = {name for name in dir(tools) if name.startswith(DOMAINS)}
    assert exported == _registered()
