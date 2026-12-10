"""A network's display state as one value, to record and to put back (ADR 0028).

The display is the saved style of every channel, the layout the next drawing
reads, and that layout's coordinates. Coordinates matter because recomputing a
layout overwrites them: a view drawn before can only come back from a copy.
The viewport is not part of it (ADR 0023).
"""

from typing import Any, Dict

from sqlalchemy.orm import Session

from common import models

from .attributes import (
    bulk_save_node_attributes,
    get_cached_attribute,
    update_attribute_cache_metadata,
)
from .layout import load_layout_positions
from .utils.node_ids import db_ids_by_node_id
from .visualization_builder.state import STYLE_COLUMNS, get_network


def _cache_stamp(db: Session, network_id: int, name: str) -> Dict[str, Any] | None:
    attr = get_cached_attribute(network_id, name, models.NodeAttribute, db)
    if attr is None:
        return None
    return {
        "graph_state_hash": attr.graph_state_hash,
        "computation_params": attr.computation_params,
        "derived_from": attr.derived_from,
    }


def capture(network_id: int, db: Session) -> Dict[str, Any]:
    """The network's display state, plain JSON."""
    network = get_network(db, network_id)
    layout = network.last_layout_name
    positions = (
        {
            node_id: [round(x, 4), round(y, 4)]
            for node_id, (x, y) in load_layout_positions(network_id, layout, db).items()
        }
        if layout
        else {}
    )
    return {
        "network_id": network_id,
        "layout_name": layout,
        "styles": {
            channel: getattr(network, column)
            for channel, column in STYLE_COLUMNS.items()
        },
        "positions": positions,
        "layout_cache": _cache_stamp(db, network_id, f"{layout}_x") if layout else None,
    }


def restore(network_id: int, snapshot: Dict[str, Any], db: Session) -> Dict[str, Any]:
    """Put a captured display state back; the caller draws it.

    Styles are written as captured (a channel unset then is cleared now). The
    coordinates go back under the layout's own attributes with their cache
    stamp, so a later call of that layout with the same parameters is still a
    cache hit. Nodes the network no longer has are skipped.
    """
    network = get_network(db, network_id)
    styles = snapshot.get("styles") or {}
    for channel, column in STYLE_COLUMNS.items():
        setattr(network, column, styles.get(channel))

    layout = snapshot.get("layout_name")
    restored_nodes = 0
    positions = snapshot.get("positions") or {}
    if layout and positions:
        ids = db_ids_by_node_id(db, network_id)
        xs, ys = {}, {}
        for node_id, point in positions.items():
            db_id = ids.get(node_id)
            if db_id is None or not isinstance(point, (list, tuple)) or len(point) != 2:
                continue
            xs[db_id], ys[db_id] = float(point[0]), float(point[1])
        restored_nodes = len(xs)
        stamp = snapshot.get("layout_cache") or {}
        for axis, values in (("x", xs), ("y", ys)):
            name = f"{layout}_{axis}"
            bulk_save_node_attributes(
                network_id, name, "float", values, db, commit=False
            )
            update_attribute_cache_metadata(
                network_id,
                name,
                models.NodeAttribute,
                db,
                graph_state_hash=stamp.get("graph_state_hash") or "",
                computation_params=stamp.get("computation_params"),
                is_derived=True,
                derived_from=stamp.get("derived_from") or f"layout:{layout}",
                commit=False,
            )
    network.last_layout_name = layout
    db.commit()
    return {"network_id": network_id, "layout_name": layout, "nodes": restored_nodes}
