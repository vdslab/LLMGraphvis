"""Read the attribute values a drawing needs from the database.

A table is returned as ``(attr_map, values)``: ``attr_map`` maps an attribute
name to its id, ``values`` maps an entity's database id to ``{attr_id: value}``.
`StyleService` reads that shape.
"""

from typing import Any, Dict, Iterable, Tuple

from sqlalchemy.orm import Session

from app.logic.attributes import fetch_attribute_values
from common import models

AttrMap = Dict[str, int]
Values = Dict[int, Dict[int, Any]]

# Columns of `nodes`/`edges` that styles can name like attributes. Their ids are
# negative so they never collide with an attribute row.
_EDGE_WEIGHT_ID = -1
_NODE_LABEL_ID = -2


def fetch_node_data(
    db: Session, network_id: int, attrs: Iterable[str]
) -> Tuple[AttrMap, Values]:
    """Node attribute values, plus the `label` column when `attrs` names it."""
    attrs = set(attrs)
    attr_map, values = _fetch_attribute_table(
        db,
        network_id,
        attrs,
        models.NodeAttribute,
        models.NodeAttributeValue,
        models.NodeFloatAttributeValue,
        models.NodeTextAttributeValue,
    )
    if "label" in attrs:
        attr_map["label"] = _NODE_LABEL_ID
        rows = (
            db.query(models.Node.id, models.Node.label)
            .filter(models.Node.network_id == network_id)
            .all()
        )
        for node_db_id, label in rows:
            values.setdefault(node_db_id, {})[_NODE_LABEL_ID] = label
    return attr_map, values


def fetch_edge_data(
    db: Session, network_id: int, attrs: Iterable[str]
) -> Tuple[AttrMap, Values]:
    """Edge attribute values, plus the `weight` column when `attrs` names it."""
    attrs = set(attrs)
    attr_map, values = _fetch_attribute_table(
        db,
        network_id,
        attrs,
        models.EdgeAttribute,
        models.EdgeAttributeValue,
        models.EdgeFloatAttributeValue,
        models.EdgeTextAttributeValue,
    )
    if "weight" in attrs:
        attr_map["weight"] = _EDGE_WEIGHT_ID
        rows = (
            db.query(models.Edge.id, models.Edge.weight)
            .filter(models.Edge.network_id == network_id)
            .all()
        )
        for edge_db_id, weight in rows:
            values.setdefault(edge_db_id, {})[_EDGE_WEIGHT_ID] = weight
    return attr_map, values


def _fetch_attribute_table(
    db: Session,
    network_id: int,
    attrs: set,
    attribute_model,
    value_model,
    float_value_model,
    text_value_model,
) -> Tuple[AttrMap, Values]:
    if not attrs:
        return {}, {}
    definitions = (
        db.query(attribute_model.attribute_name, attribute_model.id)
        .filter(
            attribute_model.network_id == network_id,
            attribute_model.attribute_name.in_(list(attrs)),
        )
        .all()
    )
    attr_map = {name: attr_id for name, attr_id in definitions}
    values = fetch_attribute_values(
        db, value_model, float_value_model, text_value_model, list(attr_map.values())
    )
    return attr_map, values


def node_ids_by_db_id(db: Session, network_id: int) -> Dict[int, str]:
    """``{node db id: node_id}`` for every node of the network."""
    return dict(
        db.query(models.Node.id, models.Node.node_id)
        .filter(models.Node.network_id == network_id)
        .all()
    )
