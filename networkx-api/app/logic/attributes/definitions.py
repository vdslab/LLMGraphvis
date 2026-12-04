"""Attribute definition rows: find, create, ensure."""

from typing import Dict, Optional, Type

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from common import models


def ensure_attributes(
    network_id: int,
    attr_types: Dict[str, str],
    model_class: Type[models.Base],
    db: Session,
    commit: bool = True,
    descriptions: Optional[Dict[str, str]] = None,
    measurements: Optional[Dict[str, Optional[str]]] = None,
) -> Dict[str, int]:
    """Ensure attributes exist for the given keys and return a map of {name: id}.

    Args:
        network_id: The ID of the network.
        attr_types: Dict mapping attribute name to data_type ("float", "string", etc.).
        model_class: The SQLAlchemy model class for the attribute (NodeAttribute or
            EdgeAttribute).
        db: Database session.
        commit: Whether to commit the transaction.
        descriptions: Optional Dict mapping attribute name to description text.
        measurements: Optional Dict mapping attribute name to its inferred
            measurement (see attribute_semantics).

    Returns:
        A dictionary mapping attribute names to their database IDs.
    """
    keys = set(attr_types.keys())
    if not keys:
        return {}

    values = [
        {
            "network_id": network_id,
            "attribute_name": key,
            "data_type": attr_types.get(key, "string"),
            "description": descriptions.get(key) if descriptions else None,
            "measurement": measurements.get(key) if measurements else None,
        }
        for key in keys
    ]
    stmt = insert(model_class).values(values)

    # On conflict, keep the existing row but take any description or
    # measurement the caller supplied.
    update_dict = {}
    if descriptions:
        update_dict["description"] = stmt.excluded.description
    if measurements:
        update_dict["measurement"] = stmt.excluded.measurement
    if update_dict:
        stmt = stmt.on_conflict_do_update(
            index_elements=["network_id", "attribute_name"], set_=update_dict
        )
    else:
        stmt = stmt.on_conflict_do_nothing(
            index_elements=["network_id", "attribute_name"]
        )
    db.execute(stmt)

    # Avoid extra commits when the caller wraps operations in a transaction
    if commit:
        db.commit()
    else:
        db.flush()

    rows = (
        db.query(model_class.attribute_name, model_class.id)
        .filter(
            model_class.network_id == network_id, model_class.attribute_name.in_(keys)
        )
        .all()
    )
    return {name: attr_id for name, attr_id in rows}


def get_cached_attribute(
    network_id: int, attr_name: str, model_class: Type[models.Base], db: Session
) -> Optional[models.Base]:
    """Returns the NodeAttribute/EdgeAttribute row if it exists, else None.

    Used to check cache validity before an expensive computation.
    """
    return (
        db.query(model_class)
        .filter(
            model_class.network_id == network_id,
            model_class.attribute_name == attr_name,
        )
        .first()
    )


def get_or_create_attribute(
    network_id: int,
    name: str,
    model_class: Type[models.Base],
    db: Session,
    data_type: str = "string",
    is_derived: Optional[bool] = None,
    derived_from: Optional[str] = None,
    commit: bool = True,
) -> models.Base:
    """Get an existing attribute or create a new one if it doesn't exist.

    Args:
        network_id: The ID of the network.
        name: The name of the attribute.
        model_class: The model class (NodeAttribute or EdgeAttribute).
        db: Database session.
        data_type: The data type of the attribute.
        is_derived: If provided, tags the attribute as derived/not-derived at creation
            time (only applied when the attribute is newly created; existing attributes
            are left untouched here — use `update_attribute_cache_metadata` to update
            provenance on an existing attribute).
        derived_from: Optional provenance string (e.g. "layout:forceatlas2") to store
            when the attribute is newly created.
        commit: Commit a newly created row. False only flushes it, for a
            caller that commits its whole operation once.

    Returns:
        The attribute object.
    """
    attr = get_cached_attribute(network_id, name, model_class, db)
    if not attr:
        kwargs = dict(network_id=network_id, attribute_name=name, data_type=data_type)
        if is_derived is not None:
            kwargs["is_derived"] = is_derived
        if derived_from is not None:
            kwargs["derived_from"] = derived_from
        attr = model_class(**kwargs)
        db.add(attr)
        if commit:
            db.commit()
            db.refresh(attr)
        else:
            db.flush()
    return attr
