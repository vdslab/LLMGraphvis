"""Create an induced subgraph without context switching or rendering.

The child inherits the parent's coordinates and styles, so showing it with
`visualization_switch_network` draws it where it sat in the parent (ADR 0053).
"""

from sqlalchemy.orm import Session

from common import models

from .subgraph import create_subgraph_from_nodes


def extract_nodes(
    network_id: int, node_ids: list[str], db: Session, description: str = "Subgraph"
) -> dict:
    selected = set(node_ids)
    if not selected:
        raise ValueError("Select at least one node before extracting a subgraph.")
    available = {
        row.node_id
        for row in db.query(models.Node.node_id).filter_by(network_id=network_id)
    }
    missing = selected - available
    if missing:
        raise ValueError(f"Unknown node IDs: {sorted(missing)}")
    result = create_subgraph_from_nodes(
        network_id,
        sorted(selected),
        db,
        description=description,
        preserve_layout=True,
        initialize_layout=False,
        reuse_existing=False,
    )
    # Never `new_network_id`: that would make the backend switch the view.
    return {
        "created_network_id": result["new_network_id"],
        "source_network_id": network_id,
        "node_count": len(selected),
        "content": (
            "Extracted with the parent's positions and styles; the view is "
            "unchanged. To show it, call visualization_switch_network with "
            "created_network_id."
        ),
    }
