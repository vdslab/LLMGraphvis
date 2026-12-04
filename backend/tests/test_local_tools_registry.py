import asyncio
from unittest.mock import MagicMock

import pytest

from app.services.llm import local_tools
from app.services.llm.local_tools import LocalToolContext

# Still run when called, for old conversations, but not offered (ADR 0053).
DEPRECATED_LOCAL = {"switch_to_main_network", "switch_to_parent_network"}


def test_every_offered_name_has_a_definition_of_that_name():
    names = [tool.name for tool in local_tools.get_local_tools()]

    assert sorted(names) == sorted(local_tools.LOCAL_TOOL_NAMES - DEPRECATED_LOCAL)
    assert len(names) == len(set(names))


def test_deprecated_local_tools_are_registered_but_not_offered():
    offered = {tool.name for tool in local_tools.get_local_tools()}

    assert DEPRECATED_LOCAL <= local_tools.LOCAL_TOOL_NAMES
    assert not DEPRECATED_LOCAL & offered
    assert all(local_tools.is_local_tool(name) for name in DEPRECATED_LOCAL)


def test_unknown_tool_raises():
    ctx = LocalToolContext(chat_id=1, db=MagicMock(), turn_state={})

    with pytest.raises(ValueError, match="Unknown local tool"):
        asyncio.run(local_tools.execute_local_tool("no_such_tool", {}, ctx))


@pytest.mark.parametrize("name", ["switch_to_main_network", "switch_to_parent_network"])
def test_missing_chat_is_reported_as_an_error(name):
    # A failure must read as one: the engine marks a result without `error` as
    # completed, so a "Chat not found" content message looked like success.
    db = MagicMock()
    db.get.return_value = None
    ctx = LocalToolContext(chat_id=1, db=db, turn_state={})

    result = asyncio.run(local_tools.execute_local_tool(name, {}, ctx))

    assert "error" in result
    db.commit.assert_not_called()
