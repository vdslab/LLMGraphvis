"""Moving the chat between a network and the networks it was extracted from.

Deprecated (ADR 0053): the context names the parent and main network, and
`visualization_switch_network` moves to either. Kept so old conversations run.
"""

from sqlalchemy.orm import Session

from common import models

from .base import LocalTool, LocalToolContext


def _chat_and_network(chat_id: int, db: Session):
    """The chat and its active network, or an error result naming what is missing."""
    chat = db.get(models.Chat, chat_id)
    if chat is None:
        return None, None, {"error": "Chat not found."}
    network = db.get(models.Network, chat.network_id)
    if network is None:
        return chat, None, {"error": "The chat's current network was not found."}
    return chat, network, None


async def switch_to_main_network(_args: dict, ctx: LocalToolContext) -> dict:
    chat, network, error = _chat_and_network(ctx.chat_id, ctx.db)
    if error:
        return error

    root = network
    while root.parent_network_id is not None:
        parent = ctx.db.get(models.Network, root.parent_network_id)
        if parent is None:
            break
        root = parent

    chat.network_id = root.id
    ctx.db.commit()
    return {"content": f"Context switched to Main Network (ID: {root.id})."}


async def switch_to_parent_network(_args: dict, ctx: LocalToolContext) -> dict:
    chat, network, error = _chat_and_network(ctx.chat_id, ctx.db)
    if error:
        return error
    if network.parent_network_id is None:
        return {"content": "Already at the top-level network. Cannot switch to parent."}

    chat.network_id = network.parent_network_id
    ctx.db.commit()
    return {
        "content": f"Context switched to Parent Network (ID: {network.parent_network_id})."
    }


TOOLS = [
    LocalTool(
        name="switch_to_main_network",
        description=(
            "Switches the chat context back to the main (root) network. Use this "
            "when the user wants to go back to the original full graph."
        ),
        handler=switch_to_main_network,
        deprecated=True,
    ),
    LocalTool(
        name="switch_to_parent_network",
        description=(
            "Switches the chat context to the parent network of the current "
            "subgraph. Use this when the user wants to go up one level in the "
            "hierarchy."
        ),
        handler=switch_to_parent_network,
        deprecated=True,
    ),
]
