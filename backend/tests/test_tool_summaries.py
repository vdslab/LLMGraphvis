"""GET /chat/tools: the tool summaries shown on hover in the chat panel (ADR 0060)."""

import pytest

from app.services.llm import local_tools, mcp_client, tool_summaries
from app.services.llm.providers.types import ToolDefinition
from app.services.llm.tool_summaries import SUMMARY_MAX_CHARS, summarize_description


def test_summary_is_the_first_paragraph_on_one_line():
    description = "Detect communities\nin the network.\n\nArgs:\n    seed: ..."
    assert summarize_description(description) == "Detect communities in the network."


def test_summary_of_a_missing_description_is_empty():
    assert summarize_description(None) == ""
    assert summarize_description("   \n") == ""


def test_long_summary_is_cut_at_a_word():
    summary = summarize_description("word " * 200)
    assert len(summary) <= SUMMARY_MAX_CHARS
    assert summary.endswith("word…")


@pytest.mark.asyncio
async def test_lists_mcp_and_local_tools(monkeypatch):
    async def get_tools():
        return [ToolDefinition("analysis_x", "Compute x.\n\nMore.", {})]

    monkeypatch.setattr(mcp_client, "get_tools", get_tools)
    summaries = {
        item["name"]: item["summary"] for item in await tool_summaries.tool_summaries()
    }

    assert summaries["analysis_x"] == "Compute x."
    for name in ("skill_load", "tool_search", "ask_user"):
        assert summaries[name]
    deprecated = {
        tool.name for tool in local_tools.get_local_tools(include_deprecated=True)
    } - {tool.name for tool in local_tools.get_local_tools()}
    assert deprecated <= summaries.keys()


@pytest.mark.asyncio
async def test_unreachable_mcp_server_leaves_the_local_tools(monkeypatch):
    async def get_tools():
        raise ConnectionError("down")

    monkeypatch.setattr(mcp_client, "get_tools", get_tools)
    names = {item["name"] for item in await tool_summaries.tool_summaries()}

    assert "skill_load" in names
    assert not any(name.startswith("analysis_") for name in names)
