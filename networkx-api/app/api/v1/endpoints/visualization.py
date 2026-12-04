from fastapi import APIRouter, Depends, HTTPException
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
