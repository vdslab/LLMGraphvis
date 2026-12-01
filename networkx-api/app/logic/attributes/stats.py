"""What an attribute means and how its values are spread, for listings.

Measurement and description are filled in on first read for rows that predate
them (ADR 0030, 0036). A query that fails here propagates: a listing without
the stats it should carry would read as an attribute that has none.
"""

from typing import Any, Dict, List, Optional, Type

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from common import models

from ..attribute_semantics import (
    IDENTIFIER,
    QUANTITATIVE,
    ROLE_DATA,
    describe_derived,
    infer_measurement,
    measurement_for_role,
    summarize_parameters,
)
from .definitions import get_cached_attribute
from .tables import EDGE_TABLES, NODE_TABLES, value_join

logger = get_logger(__name__)

# Most frequent text values listed per attribute.
_TOP_VALUES_IN_LISTING = 10
_TOP_VALUES_FOR_ONE = 20


def _stored_measurement(
    attr: models.Base,
    model_val: Type[models.Base],
    model_float: Type[models.Base],
    model_text: Type[models.Base],
    db: Session,
) -> Optional[str]:
    """The attribute's measurement, inferring and saving it on first read.

    Rows imported before measurements existed have none. Inferring once and
    storing the answer keeps every later listing a plain column read. Saving is
    best effort: the inferred value is returned even if the commit fails.
    """
    if attr.measurement:
        return attr.measurement
    values = [
        row[0]
        for child, column in (
            (model_float, model_float.float_value),
            (model_text, model_text.text_value),
        )
        for row in db.query(column)
        .join(model_val, value_join(model_val, child))
        .filter(model_val.attribute_id == attr.id)
    ]
    measurement = measurement_for_role(attr.role) or infer_measurement(values)
    if measurement:
        attr.measurement = measurement
        _commit_backfill(db, f"measurement of {attr.attribute_name}")
    return measurement


def _stored_description(attr: models.Base, db: Session) -> Optional[str]:
    """The attribute's description, writing one for a computed row without it.

    Rows computed before descriptions existed (ADR 0036) get theirs on first
    read, the way measurements were filled in.
    """
    if attr.description or not attr.is_derived:
        return attr.description
    description = describe_derived(attr.derived_from, attr.computation_params)
    if description:
        attr.description = description
        _commit_backfill(db, f"description of {attr.attribute_name}")
    return description


def _commit_backfill(db: Session, what: str) -> None:
    """Commit a value filled in on read; a failed save only costs a re-inference."""
    try:
        db.commit()
    except SQLAlchemyError as e:
        db.rollback()
        logger.error(f"Could not save the {what}: {e}")


def _describe_attribute(
    attr: models.Base,
    model_val: Type[models.Base],
    model_float: Type[models.Base],
    model_text: Type[models.Base],
    db: Session,
) -> Dict[str, Any]:
    """Name, storage type, meaning and provenance of one attribute row."""
    data = {
        "name": attr.attribute_name,
        "data_type": attr.data_type,
        "description": _stored_description(attr, db),
        "role": attr.role or ROLE_DATA,
        "measurement": _stored_measurement(
            attr, model_val, model_float, model_text, db
        ),
        # Whether a value came with the file or was computed in the
        # conversation cannot be recovered from its name, and a reader that
        # cannot tell them apart will report a computed score as recorded
        # data. Provenance travels with every listing for that reason.
        "is_derived": bool(attr.is_derived),
        "derived_from": attr.derived_from,
    }
    if attr.is_derived:
        parameters = summarize_parameters(attr.computation_params)
        if parameters:
            data["parameters"] = parameters
    return data


def _value_stats(
    attr: models.Base,
    model_val: Type[models.Base],
    model_float: Type[models.Base],
    model_text: Type[models.Base],
    db: Session,
    top_n: int,
) -> Optional[Dict[str, Any]]:
    """Range of a float attribute, or distinct count and top values of a text one."""
    if attr.data_type == "float":
        lo, hi = (
            db.query(
                func.min(model_float.float_value), func.max(model_float.float_value)
            )
            .join(model_val, value_join(model_val, model_float))
            .filter(model_val.attribute_id == attr.id)
            .one()
        )
        if lo is None:
            return None
        return {"min": float(lo), "max": float(hi)}
    if attr.data_type == "string":
        join = value_join(model_val, model_text)
        unique_count = (
            db.query(func.count(func.distinct(model_text.text_value)))
            .join(model_val, join)
            .filter(model_val.attribute_id == attr.id)
            .scalar()
        )
        top_values = (
            db.query(model_text.text_value)
            .join(model_val, join)
            .filter(model_val.attribute_id == attr.id)
            .group_by(model_text.text_value)
            .order_by(func.count(model_text.text_value).desc())
            .limit(top_n)
            .all()
        )
        return {"unique_count": unique_count, "top_values": [v[0] for v in top_values]}
    return None


def get_measurement(
    network_id: int, attribute_name: str, scope: str, db: Session
) -> Optional[str]:
    """Measurement of one node ("node") or edge ("edge") attribute, or None."""
    if scope == "edge":
        if attribute_name == "weight":
            return QUANTITATIVE
        tables = EDGE_TABLES
    else:
        if attribute_name == "label":
            return IDENTIFIER
        tables = NODE_TABLES
    attr = get_cached_attribute(network_id, attribute_name, tables.attribute, db)
    if attr is None:
        return None
    return _stored_measurement(attr, *tables[1:], db)


def get_attribute_stats(
    network_id: int,
    model_attr: Type[models.Base],
    model_val: Type[models.Base],
    model_float: Type[models.Base],
    model_text: Type[models.Base],
    db: Session,
) -> List[Dict[str, Any]]:
    """Fetch attributes with statistics to help LLM decide visualization types.

    Args:
        network_id: The ID of the network.
        model_attr: Attribute definition model (NodeAttribute/EdgeAttribute).
        model_val: Attribute value linking model
            (NodeAttributeValue/EdgeAttributeValue).
        model_float: Float value model.
        model_text: Text value model.
        db: Database session.

    Returns:
        List of dictionaries containing attribute metadata and statistics.
    """
    result = []
    for attr in db.query(model_attr).filter(model_attr.network_id == network_id):
        attr_data = _describe_attribute(attr, model_val, model_float, model_text, db)
        stats = _value_stats(
            attr, model_val, model_float, model_text, db, _TOP_VALUES_IN_LISTING
        )
        if stats is not None:
            attr_data["stats"] = stats
        result.append(attr_data)

    # Core attributes live as columns of `edges`/`nodes`, not attribute rows.
    if model_attr is models.EdgeAttribute:
        weight = _edge_weight_entry(network_id, db)
        if weight is not None:
            result.append(weight)
    elif model_attr is models.NodeAttribute:
        result.append(_node_label_entry(network_id, db))
    return result


def _edge_weight_entry(network_id: int, db: Session) -> Optional[Dict[str, Any]]:
    lo, hi = (
        db.query(func.min(models.Edge.weight), func.max(models.Edge.weight))
        .filter(models.Edge.network_id == network_id)
        .one()
    )
    if lo is None:
        return None
    return {
        "name": "weight",
        "data_type": "float",
        "description": "Edge weight (core attribute)",
        "role": ROLE_DATA,
        "measurement": QUANTITATIVE,
        "is_derived": False,
        "stats": {"min": float(lo), "max": float(hi)},
    }


def _node_label_entry(network_id: int, db: Session) -> Dict[str, Any]:
    unique_count = (
        db.query(func.count(func.distinct(models.Node.label)))
        .filter(models.Node.network_id == network_id)
        .scalar()
    )
    top_values = (
        db.query(models.Node.label)
        .filter(models.Node.network_id == network_id)
        .group_by(models.Node.label)
        .order_by(func.count(models.Node.label).desc())
        .limit(_TOP_VALUES_IN_LISTING)
        .all()
    )
    return {
        "name": "label",
        "data_type": "string",
        "description": "Node label (core attribute)",
        "role": ROLE_DATA,
        "measurement": IDENTIFIER,
        "is_derived": False,
        "stats": {
            "unique_count": unique_count,
            "top_values": [v[0] for v in top_values],
        },
    }


def get_specific_attribute_stats(
    network_id: int,
    attribute_name: str,
    model_attr: Type[models.Base],
    model_val: Type[models.Base],
    model_float: Type[models.Base],
    model_text: Type[models.Base],
    db: Session,
) -> Optional[Dict[str, Any]]:
    """Fetch statistics for a SINGLE specific attribute."""
    attr = get_cached_attribute(network_id, attribute_name, model_attr, db)
    if not attr:
        return None
    attr_data = _describe_attribute(attr, model_val, model_float, model_text, db)
    stats = _value_stats(
        attr, model_val, model_float, model_text, db, _TOP_VALUES_FOR_ONE
    )
    if stats is not None:
        attr_data["stats"] = stats
    return attr_data
