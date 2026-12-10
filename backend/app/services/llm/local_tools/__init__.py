"""Tools handled in the backend process rather than over MCP.

Adding one: declare a `LocalTool` in the `TOOLS` list of the module it belongs
to (or a new module listed below). Nothing else needs to know its name.
"""

from . import discovery, history, interaction, network
from .base import LocalTool, LocalToolContext
from .discovery import skill_load, tool_search

_TOOLS: dict[str, LocalTool] = {
    tool.name: tool
    for module in (network, discovery, interaction, history)
    for tool in module.TOOLS
}

LOCAL_TOOL_NAMES = frozenset(_TOOLS)


def get_local_tools(include_deprecated: bool = False):
    """The definitions of the local tools offered to the model.

    A deprecated tool is left out but still runs if called; pass
    `include_deprecated` to describe the tools of old conversations too.
    """
    return [
        tool.definition()
        for tool in _TOOLS.values()
        if include_deprecated or not tool.deprecated
    ]


def is_local_tool(tool_name: str) -> bool:
    return tool_name in _TOOLS


async def execute_local_tool(
    tool_name: str, arguments: dict, context: LocalToolContext
):
    tool = _TOOLS.get(tool_name)
    if tool is None:
        raise ValueError(f"Unknown local tool: {tool_name}")
    return await tool.handler(arguments, context)


__all__ = [
    "LOCAL_TOOL_NAMES",
    "LocalTool",
    "LocalToolContext",
    "execute_local_tool",
    "get_local_tools",
    "is_local_tool",
    "skill_load",
    "tool_search",
]
