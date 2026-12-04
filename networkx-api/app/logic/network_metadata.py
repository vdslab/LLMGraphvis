from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.logic import attributes, reduction
from app.logic.utils.graph_builder import summarize_edge_weights
from common import models


def update_network_metadata(
    db: Session, network_id: int, description: str = None, name: str = None
) -> str:
    """Updates the network's name or description."""
    network = db.query(models.Network).filter(models.Network.id == network_id).first()
    if not network:
        raise ValueError(f"Network {network_id} not found.")

    if description is not None:
        network.description = description
    if name is not None:
        network.name = name

    db.commit()
    return f"Network {network_id} metadata updated."


def get_network_metadata(db: Session, network_id: int) -> Dict[str, Any]:
    """Returns network metadata as a dictionary.

    `parent_network_id` is the network this one was extracted from (None for
    an uploaded network) and `main_network_id` the uploaded network at the
    root of its extraction tree.
    """
    network = db.query(models.Network).filter(models.Network.id == network_id).first()
    if not network:
        raise ValueError(f"Network {network_id} not found")

    # The root of the extraction tree: the network the user uploaded.
    main = network
    while main.parent_network_id is not None:
        parent = db.get(models.Network, main.parent_network_id)
        if parent is None:
            break
        main = parent
    return {
        "id": network.id,
        "name": network.name,
        "description": network.description,
        "is_directed": network.is_directed,
        "parent_network_id": network.parent_network_id,
        "main_network_id": main.id,
        "created_at": str(network.created_at),
        "visual_state": {
            "last_layout_name": network.last_layout_name,
            "last_node_size_config": network.last_node_size_config,
            "last_node_color_config": network.last_node_color_config,
            "last_edge_width_config": network.last_edge_width_config,
            "last_edge_color_config": network.last_edge_color_config,
            "last_node_label_config": network.last_node_label_config,
        },
    }


def get_network_structure(db: Session, network_id: int) -> Dict[str, Any]:
    """Returns basic structural statistics of the network."""
    network = db.get(models.Network, network_id)
    if network is None:
        raise ValueError(f"Network {network_id} not found")
    node_count = (
        db.query(models.Node).filter(models.Node.network_id == network_id).count()
    )
    edge_count = (
        db.query(models.Edge).filter(models.Edge.network_id == network_id).count()
    )

    # Directed graphs have twice as many possible non-loop edges.
    density = 0
    if node_count > 1:
        possible_edges = node_count * (node_count - 1)
        if not network.is_directed:
            possible_edges /= 2
        density = edge_count / possible_edges if possible_edges > 0 else 0

    # Edge weights live on the edges table, not in the edge-attribute listing
    # (see graph_builder.WEIGHT_COLUMN), so this is the only place a reader —
    # including the agent's system-prompt context — can learn that the network
    # is weighted at all.
    return {
        "node_count": node_count,
        "edge_count": edge_count,
        "density": density,
        "is_directed": network.is_directed,
        "edge_weights": summarize_edge_weights(db=db, network_id=network_id),
        # The backend reads these rather than keeping its own threshold, so
        # "large" means one thing everywhere (ADR 0034).
        "large": reduction.is_large(node_count),
        "large_threshold_nodes": reduction.large_threshold_nodes(),
    }


def get_subgraphs(db: Session, network_id: int) -> List[Dict[str, Any]]:
    """List all subgraphs created from the given parent network."""
    subgraphs = (
        db.query(models.Network)
        .filter(models.Network.parent_network_id == network_id)
        .all()
    )
    return [
        {"id": s.id, "name": s.name, "created_at": str(s.created_at)} for s in subgraphs
    ]


def get_visualization_state(db: Session, network_id: int) -> Dict[str, Any]:
    """Returns the current visualization state including color maps.

    This is crucial for understanding what the user sees (e.g. "Community 0 is Blue").
    """
    network = db.query(models.Network).filter(models.Network.id == network_id).first()
    if not network:
        raise ValueError(f"Network {network_id} not found")

    # Extract relevant configs
    node_color_config = network.last_node_color_config
    node_size_config = network.last_node_size_config

    return {
        "network_id": network.id,
        "current_layout": network.last_layout_name,
        "node_color": {
            "config": node_color_config,
            # If there's a pre-calculated map (from Categorical/Ranking), return it
            "color_map": node_color_config.get("color_map")
            if node_color_config
            else None,
            "attribute": node_color_config.get("attribute")
            if node_color_config
            else None,
            "scale_type": node_color_config.get("scale_type")
            if node_color_config
            else None,
        },
        "node_size": {
            "config": node_size_config,
            "attribute": node_size_config.get("attribute")
            if node_size_config
            else None,
        },
    }


# Listing budget (ADR 0024): a free-text attribute such as a biography would
# otherwise contribute ten paragraphs to every listing.
LISTED_VALUE_CHARS = 40
LISTED_TOP_VALUES = 5


def _compact_listing(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Drop an empty description and clip example values; counts stay exact.

    Provenance (`is_derived`, `derived_from`) is kept even when false/null:
    it is how a reader tells a computed metric from imported data.
    """
    compact = []
    for entry in entries:
        item = dict(entry)
        if item.get("description") is None:
            item.pop("description", None)
        stats = dict(item.get("stats") or {})
        values = stats.get("top_values")
        if isinstance(values, list):
            stats["top_values"] = [
                v
                if not isinstance(v, str) or len(v) <= LISTED_VALUE_CHARS
                else v[:LISTED_VALUE_CHARS] + "…"
                for v in values[:LISTED_TOP_VALUES]
            ]
        if stats:
            item["stats"] = stats
        compact.append(item)
    return compact


def list_node_attributes(db: Session, network_id: int) -> List[Dict[str, Any]]:
    """Lists available node attributes."""
    stats = attributes.get_attribute_stats(
        network_id,
        models.NodeAttribute,
        models.NodeAttributeValue,
        models.NodeFloatAttributeValue,
        models.NodeTextAttributeValue,
        db,
    )
    return _compact_listing(stats)


def list_edge_attributes(db: Session, network_id: int) -> List[Dict[str, Any]]:
    """Lists available edge attributes."""
    stats = attributes.get_attribute_stats(
        network_id,
        models.EdgeAttribute,
        models.EdgeAttributeValue,
        models.EdgeFloatAttributeValue,
        models.EdgeTextAttributeValue,
        db,
    )
    return _compact_listing(stats)
