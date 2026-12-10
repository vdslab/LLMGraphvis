from typing import Any, Dict

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.logging import get_logger
from common import models

router = APIRouter()
logger = get_logger(__name__)


@router.get("/{network_id}/visualization")
def build_visualization(
    network_id: int, quality: bool = True, db: Session = Depends(get_db)
):
    """The network as drawn, built exactly as the `visualization_*` tools build it.

    The only route that carries node and link rows to the backend: the upload
    pipeline (ADR 0035) and every drawing the agent makes (ADR 0045) read it.
    `quality=false` skips `layout_quality` for a caller that already holds it
    from a tool's receipt.
    """
    from app.logic import visualization_builder

    if db.get(models.Network, network_id) is None:
        raise HTTPException(status_code=404, detail=f"Network {network_id} not found")
    try:
        vis_data = visualization_builder.build_visualization(
            db, network_id, with_quality=quality
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    vis_data["network_id"] = network_id
    return vis_data


@router.get("/{network_id}/layout-preview")
def layout_preview(network_id: int, layout: str, db: Session = Depends(get_db)):
    """Thumbnail positions of one layout, saved nowhere (ADR 0055).

    The chat panel draws these beside a layout choice; choosing one runs the
    real `layout_*` tool.
    """
    from app.logic.layout_preview import preview_layout

    if db.get(models.Network, network_id) is None:
        raise HTTPException(status_code=404, detail=f"Network {network_id} not found")
    try:
        return preview_layout(network_id, layout, db)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/{network_id}/view-snapshot")
def view_snapshot(network_id: int, db: Session = Depends(get_db)):
    """The network's display state: styles, layout and coordinates (ADR 0028)."""
    from app.logic.view_snapshot import capture

    try:
        return capture(network_id, db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{network_id}/view-snapshot")
def restore_view_snapshot(
    network_id: int, snapshot: Dict[str, Any] = Body(...), db: Session = Depends(get_db)
):
    """Put a recorded display state back. Nothing is drawn (ADR 0028)."""
    from app.logic.view_snapshot import restore

    try:
        return restore(network_id, snapshot, db)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
