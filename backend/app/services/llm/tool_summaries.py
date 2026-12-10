"""What the chat panel shows of a tool when the user hovers its name (ADR 0060).

The description is the model's prompt surface and is never rewritten for
display: the panel borrows its first paragraph, which by docstring convention is
the summary.
"""

import re
from typing import Iterable

from app.core.logging import get_logger

from . import local_tools, mcp_client
from .providers.types import ToolDefinition

logger = get_logger(__name__)

SUMMARY_MAX_CHARS = 280


def summarize_description(description: str | None) -> str:
    """The first paragraph of a tool description, on one line and bounded."""
    text = (description or "").strip()
    if not text:
        return ""
    first = re.split(r"\n\s*\n", text, maxsplit=1)[0]
    summary = " ".join(first.split())
    if len(summary) <= SUMMARY_MAX_CHARS:
        return summary
    cut = summary[: SUMMARY_MAX_CHARS - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:") + "…"


def _summaries(tools: Iterable[ToolDefinition]) -> list[dict[str, str]]:
    by_name: dict[str, str] = {}
    for tool in tools:
        summary = summarize_description(tool.description)
        if summary and tool.name not in by_name:
            by_name[tool.name] = summary
    return [{"name": name, "summary": by_name[name]} for name in sorted(by_name)]


async def tool_summaries() -> list[dict[str, str]]:
    """Every tool the agent can call, deprecated ones included, with its summary.

    Deprecated tools still appear in old conversations, so they keep a summary.
    When the MCP server cannot be reached, only the local tools are returned.
    """
    tools: list[ToolDefinition] = list(
        local_tools.get_local_tools(include_deprecated=True)
    )
    try:
        tools.extend(await mcp_client.get_tools())
    except Exception as exc:  # The panel falls back to the bare name.
        logger.warning(f"Tool summaries without MCP tools: {exc}")
    return _summaries(tools)
