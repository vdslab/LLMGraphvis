"""Saving a computation's per-node or per-edge result as a derived attribute.

Analyses that used to return values only as text save them here (ADR 0052),
so they can be mapped to colour, size or width like any centrality. Each save
replaces the attribute's values and stamps provenance with
`update_attribute_cache_metadata`; without that the values would list as
imported data (AGENTS.md).
"""

from typing import Any, Dict, Hashable, Mapping, Optional, Tuple

from sqlalchemy.orm import Session

from common import models

from .attributes import (
    bulk_save_edge_attributes,
    bulk_save_node_attributes,
    update_attribute_cache_metadata,
)
from .utils.cache import compute_graph_state_hash
from .utils.node_ids import db_ids_by_node_id, node_ids_by_db_id


def _attr_type(values: Mapping[Any, Any]) -> str:
    return "string" if any(isinstance(v, str) for v in values.values()) else "float"


def save_node_values(
    network_id: int,
    attr_name: str,
    values: Mapping[str, Any],
    db: Session,
    *,
    derived_from: str,
    params: Optional[Dict[str, Any]] = None,
    measurement: Optional[str] = None,
    weight: Optional[str] = None,
) -> str:
    """Save `{node_id: value}` as node attribute `attr_name`; return the name.

    Nodes missing from `values` get no value (for example nodes a distance
    query cannot reach). `measurement` overrides what the provenance implies,
    for values such as true/false flags. `weight` names the edge attribute the
    computation read, so the cache hash covers it.
    """
    node_map = db_ids_by_node_id(db, network_id)
    data_map = {
        node_map[node]: value
        for node, value in values.items()
        if node in node_map and value is not None
    }
    bulk_save_node_attributes(
        network_id, attr_name, _attr_type(values), data_map, db, commit=False
    )
    _stamp(
        network_id,
        attr_name,
        models.NodeAttribute,
        db,
        derived_from,
        params,
        measurement,
        weight,
    )
    return attr_name


def save_edge_values(
    network_id: int,
    attr_name: str,
    values: Mapping[Tuple[Hashable, Hashable], Any],
    db: Session,
    *,
    directed: bool,
    derived_from: str,
    params: Optional[Dict[str, Any]] = None,
    measurement: Optional[str] = None,
    weight: Optional[str] = None,
) -> str:
    """Save `{(source, target): value}` as edge attribute `attr_name`.

    Keys are node IDs as networkx returns them. For an undirected network a key
    matches the stored edge in either orientation.
    """
    node_ids = node_ids_by_db_id(db, network_id)
    data_map = {}
    for edge_id, source, target in db.query(
        models.Edge.id, models.Edge.source_node_id, models.Edge.target_node_id
    ).filter(models.Edge.network_id == network_id):
        u, v = node_ids.get(source), node_ids.get(target)
        value = values.get((u, v))
        if value is None and not directed:
            value = values.get((v, u))
        if value is not None:
            data_map[edge_id] = value
    bulk_save_edge_attributes(
        network_id, attr_name, _attr_type(values), data_map, db, commit=False
    )
    _stamp(
        network_id,
        attr_name,
        models.EdgeAttribute,
        db,
        derived_from,
        params,
        measurement,
        weight,
    )
    return attr_name


def _stamp(network_id, attr_name, model, db, derived_from, params, measurement, weight):
    dependencies = (("Edge", weight),) if weight else ()
    update_attribute_cache_metadata(
        network_id,
        attr_name,
        model,
        db,
        graph_state_hash=compute_graph_state_hash(network_id, db, dependencies),
        computation_params=params or {},
        is_derived=True,
        derived_from=derived_from,
        measurement=measurement,
    )


def flag(value: bool) -> str:
    """How a yes/no result is stored: text, so it is coloured as a category."""
    return "true" if value else "false"
