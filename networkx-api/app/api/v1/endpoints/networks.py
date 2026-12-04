from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import get_db
from app.core.logging import get_logger
from app.logic import attributes, exporter, importer
from app.schemas.network import NetworkMetadataResponse
from common import models

router = APIRouter()
logger = get_logger(__name__)


MAX_GRAPHML_SIZE = 50 * 1024 * 1024  # 50MB, matches the backend upload cap


@router.post("/{network_id}/import")
async def import_graphml(
    network_id: int, request: Request, db: Session = Depends(get_db)
):
    """Parse a GraphML document sent as the raw request body and save it.

    The upload pipeline's import step (ADR 0035). The body is the XML itself,
    not JSON, so a large file is neither escaped nor held twice. Returns the
    network id the data was saved under, which differs from `network_id` when
    that one already holds data.
    """
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_GRAPHML_SIZE:
        raise HTTPException(status_code=413, detail="GraphML data too large.")
    body = await request.body()
    if len(body) > MAX_GRAPHML_SIZE:
        raise HTTPException(status_code=413, detail="GraphML data too large.")
    try:
        graphml = body.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="GraphML must be UTF-8 text.")
    try:
        # The route is async only to read the raw body; parsing and saving are
        # blocking and would stall every other request, MCP included.
        final_network_id = await run_in_threadpool(
            importer.parse_and_save_graphml, network_id, graphml, db
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to import network {network_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
    logger.info(f"Imported GraphML into network_id={final_network_id}")
    return {"network_id": final_network_id}


@router.get("/{network_id}/export")
def export_network(network_id: int, db: Session = Depends(get_db)):
    """Exports the network to GraphML."""
    if db.get(models.Network, network_id) is None:
        raise HTTPException(status_code=404, detail=f"Network {network_id} not found")
    try:
        logger.info(f"Exporting network_id={network_id}")
        data = exporter.export_network_to_graphml(network_id, db)
        return {"graphml": data}
    except Exception as e:
        logger.error(f"Failed to export network: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{network_id}/attributes/nodes")
def list_node_attributes(network_id: int, db: Session = Depends(get_db)):
    """Lists available node attributes."""
    try:
        return attributes.get_attribute_stats(
            network_id,
            models.NodeAttribute,
            models.NodeAttributeValue,
            models.NodeFloatAttributeValue,
            models.NodeTextAttributeValue,
            db,
        )
    except Exception as e:
        logger.error(f"Error listing node attributes: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{network_id}/attributes/edges")
def list_edge_attributes(network_id: int, db: Session = Depends(get_db)):
    """Lists available edge attributes."""
    try:
        return attributes.get_attribute_stats(
            network_id,
            models.EdgeAttribute,
            models.EdgeAttributeValue,
            models.EdgeFloatAttributeValue,
            models.EdgeTextAttributeValue,
            db,
        )
    except Exception as e:
        logger.error(f"Error listing edge attributes: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{network_id}/metadata", response_model=NetworkMetadataResponse)
def get_network_metadata(network_id: int, db: Session = Depends(get_db)):
    """Get network metadata."""
    network = db.query(models.Network).filter(models.Network.id == network_id).first()
    if not network:
        raise HTTPException(status_code=404, detail="Network not found")

    return NetworkMetadataResponse(
        id=network.id,
        name=network.name,
        description=network.description,
        created_at=network.created_at,
        updated_at=network.updated_at,
        is_subgraph=network.parent_network_id is not None,
        parent_network_id=network.parent_network_id,
        last_layout_name=network.last_layout_name,
        last_node_size_config=network.last_node_size_config,
        last_node_color_config=network.last_node_color_config,
    )
