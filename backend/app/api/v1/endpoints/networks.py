from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.endpoints.auth import get_current_user
from app.core import database
from app.core.logging import get_logger
from app.services import network_access
from app.services.llm import mcp_client
from common import models

logger = get_logger(__name__)

router = APIRouter(prefix="/networks", tags=["networks"])


def _require_access(network_id: int, user: models.User, db: Session) -> None:
    if not network_access.verify_network_access(network_id, user.id, db):
        raise HTTPException(status_code=403, detail="Access denied")


async def _run_tool(tool_name: str, arguments: dict) -> dict:
    """An MCP tool's result, with a failed tool reported as 404 or 502.

    A tool that fails raises; the message is the only sign of a missing node.
    """
    try:
        return await mcp_client.execute_tool(tool_name, arguments)
    except RuntimeError as exc:
        if "not found" in str(exc).lower():
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        logger.error(f"{tool_name} failed for {arguments}: {exc}")
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/{network_id}/nodes/top")
async def get_top_nodes(
    network_id: int,
    metric: str,
    k: int = 10,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(database.get_db),
):
    """Get the top K nodes based on a specific centrality metric."""
    _require_access(network_id, current_user, db)
    return await _run_tool(
        "node_get_top_ranked", {"network_id": network_id, "metric": metric, "n": k}
    )


@router.get("/{network_id}/nodes/{node_id}")
async def get_node_details(
    network_id: int,
    node_id: str,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(database.get_db),
):
    """Get details for a specific node, including all attributes."""
    _require_access(network_id, current_user, db)
    return await _run_tool(
        "node_get_details", {"network_id": network_id, "node_id": node_id}
    )
