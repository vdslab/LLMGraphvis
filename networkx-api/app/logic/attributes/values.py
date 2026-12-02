"""Attribute values: bulk save, load, delete."""

from typing import Any, Dict, List, Type

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from common import models

from ..utils.node_ids import node_ids_by_db_id
from .definitions import get_cached_attribute, get_or_create_attribute
from .tables import (
    EDGE_TABLES,
    NODE_TABLES,
    child_fk,
    entity_column,
    is_node_value,
    value_join,
)

logger = get_logger(__name__)

# How each storable data type is converted and which child table holds it.
_VALUE_COLUMNS = {
    "float": (models.NodeFloatAttributeValue, "float_value", float),
    "string": (models.NodeTextAttributeValue, "text_value", str),
}


def clear_network_data(network_id: int, db: Session) -> None:
    """Clears all graph data (nodes, edges, attribute values) for a network.

    Does NOT delete the Network record itself or Attribute Definitions (to preserve
    schema if reused).

    Args:
        network_id: The ID of the network to clear.
        db: Database session.
    """
    logger.info(f"Clearing network data for network_id={network_id}")

    for tables, entity in ((EDGE_TABLES, models.Edge), (NODE_TABLES, models.Node)):
        value_ids = [
            row[0]
            for row in db.query(tables.value.id)
            .join(entity)
            .filter(entity.network_id == network_id)
            .all()
        ]
        if value_ids:
            _delete_typed_values(db, tables.value, value_ids)
            db.query(tables.value).filter(tables.value.id.in_(value_ids)).delete(
                synchronize_session=False
            )

    # Edges first: they reference nodes.
    for entity in (models.Edge, models.Node):
        db.query(entity).filter(entity.network_id == network_id).delete(
            synchronize_session=False
        )
    db.commit()


def delete_attribute_values(
    network_id: int,
    attribute_id: int,
    model_val_class: Type[models.Base],
    db: Session,
    commit: bool = True,
) -> None:
    """Delete all attribute values for a specific attribute in a network.

    Args:
        network_id: The ID of the network. Unused: an attribute id already
            belongs to one network.
        attribute_id: The ID of the attribute definition.
        model_val_class: The model class for values (NodeAttributeValue or
            EdgeAttributeValue).
        db: Database session.
        commit: Whether to commit the transaction (default: True).
    """
    value_ids = db.query(model_val_class.id).filter(
        model_val_class.attribute_id == attribute_id
    )
    _delete_typed_values(db, model_val_class, value_ids)
    db.query(model_val_class).filter(
        model_val_class.attribute_id == attribute_id
    ).delete(synchronize_session=False)
    if commit:
        db.commit()


def _delete_typed_values(db: Session, model_val: Type[models.Base], value_ids) -> None:
    """Delete the float and text children of value rows (a list or a subquery)."""
    tables = NODE_TABLES if is_node_value(model_val) else EDGE_TABLES
    for child in (tables.float_value, tables.text_value):
        db.query(child).filter(child_fk(model_val, child).in_(value_ids)).delete(
            synchronize_session=False
        )


def bulk_save_node_attributes(
    network_id: int,
    attr_name: str,
    attr_type: str,
    data_map: Dict[int, Any],  # db_node_id -> value
    db: Session,
    commit: bool = True,
):
    """Replace every value of one node attribute.

    Handles attribute creation, clearing old values, and bulk insertion.

    Args:
        network_id: The ID of the network.
        attr_name: Name of the attribute to save (e.g., "degree_centrality").
        attr_type: "float" or "string".
        data_map: Dictionary mapping internal DB node ID to the value.
        db: Database session.
        commit: Commit when done. False only flushes, for a caller that
            commits its whole operation once.

    Raises:
        ValueError: `attr_type` is neither "float" nor "string".
    """
    if attr_type not in _VALUE_COLUMNS:
        raise ValueError(
            f"Unsupported attribute type {attr_type!r}; use 'float' or 'string'."
        )
    child_model, column, convert = _VALUE_COLUMNS[attr_type]

    finish = db.commit if commit else db.flush
    attr = get_or_create_attribute(
        network_id,
        attr_name,
        models.NodeAttribute,
        db,
        data_type=attr_type,
        commit=commit,
    )
    delete_attribute_values(
        network_id, attr.id, models.NodeAttributeValue, db, commit=False
    )
    if not data_map:
        finish()
        return

    # RETURNING gives the generated ids without a second SELECT.
    stmt = (
        insert(models.NodeAttributeValue)
        .values([{"node_id": node_id, "attribute_id": attr.id} for node_id in data_map])
        .returning(models.NodeAttributeValue.id, models.NodeAttributeValue.node_id)
    )
    value_id_by_node = {row.node_id: row.id for row in db.execute(stmt)}

    rows = [
        {"node_attribute_value_id": value_id_by_node[node_id], column: convert(value)}
        for node_id, value in data_map.items()
        if node_id in value_id_by_node
    ]
    if rows:
        db.bulk_insert_mappings(child_model, rows)
    finish()


def fetch_attribute_values(
    db: Session,
    model_val: Type[models.Base],
    model_float: Type[models.Base],
    model_text: Type[models.Base],
    attr_ids: List[int],
) -> Dict[int, Dict[int, Any]]:
    """Fetch values for specified attributes.

    Args:
        db: Database session.
        model_val: The attribute value model (NodeAttributeValue or EdgeAttributeValue).
        model_float: The float value model (NodeFloatAttributeValue or
            EdgeFloatAttributeValue).
        model_text: The text value model (NodeTextAttributeValue or
            EdgeTextAttributeValue).
        attr_ids: List of attribute IDs to fetch values for.

    Returns:
        A dictionary mapping entity_id (node_id or edge_id) to a dictionary of
        {attribute_id: value}.
        Example: {1: {10: 0.5, 11: "label"}}
    """
    if not attr_ids:
        return {}

    entity_id_col = entity_column(model_val)
    result: Dict[int, Dict[int, Any]] = {}
    for child, column in (
        (model_float, model_float.float_value),
        (model_text, model_text.text_value),
    ):
        rows = (
            db.query(entity_id_col, model_val.attribute_id, column)
            .join(child, value_join(model_val, child))
            .filter(model_val.attribute_id.in_(attr_ids))
            .all()
        )
        for entity_id, attr_id, val in rows:
            result.setdefault(entity_id, {})[attr_id] = val
    return result


def load_node_attribute_values(
    network_id: int, attr_name: str, db: Session
) -> Dict[str, Any]:
    """Load a NodeAttribute's stored values as a {node_id_str: value} dict.

    The shape matches what calculate_centrality returns, so a cache-hit path
    can return identically-shaped data to a cache-miss (freshly computed) path.
    """
    attr = get_cached_attribute(network_id, attr_name, models.NodeAttribute, db)
    if attr is None:
        return {}

    node_ids = node_ids_by_db_id(db, network_id)
    values = fetch_attribute_values(
        db,
        models.NodeAttributeValue,
        models.NodeFloatAttributeValue,
        models.NodeTextAttributeValue,
        [attr.id],
    )
    return {
        node_ids[node_pk]: by_attr[attr.id]
        for node_pk, by_attr in values.items()
        if node_pk in node_ids
    }
