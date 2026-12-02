from typing import Any, Dict, List, Optional

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from common import models

logger = get_logger(__name__)

# Type aliases for better readability
NodeSearchResult = Dict[str, Any]
NodeDetails = Dict[str, Any]


def search_nodes(
    network_id: int,
    query: str,
    attribute_name: Optional[str] = None,
    limit: int = 10,
    db: Session = None,
) -> List[NodeSearchResult]:
    """Search for nodes in a network.

    Args:
        network_id: The ID of the network to search in.
        query: The search string.
        attribute_name: Optional. If provided, search only within this attribute's
            values.
                        If None, search against node_id and label.
        limit: Max number of results to return.
        db: Database session.

    Returns:
        List of dicts containing node info (id, node_id, label, and matched attribute if
        applicable).
    """
    logger.info(
        f"Searching nodes in network {network_id} (query='{query}', "
        f"attr='{attribute_name}', limit={limit})"
    )

    results = []

    if attribute_name:
        results = _search_by_attribute(db, network_id, query, attribute_name, limit)
    else:
        results = _search_default(db, network_id, query, limit)

    logger.info(f"Found {len(results)} matches")
    return results


def _search_by_attribute(
    db: Session, network_id: int, query: str, attribute_name: str, limit: int
) -> List[NodeSearchResult]:
    """Find matches in Text Attributes with the given name.

    Args:
        db: Database session.
        network_id: The ID of the network.
        query: The search string.
        attribute_name: The name of the attribute to search in.
        limit: Max number of results.

    Returns:
        List of matching nodes.
    """
    # Join: Node -> NodeAttributeValue -> NodeAttribute (filter name) ->
    # NodeTextAttributeValue (filter value)
    query_results = (
        db.query(models.Node, models.NodeTextAttributeValue.text_value)
        .join(
            models.NodeAttributeValue,
            models.Node.id == models.NodeAttributeValue.node_id,
        )
        .join(
            models.NodeAttribute,
            models.NodeAttributeValue.attribute_id == models.NodeAttribute.id,
        )
        .join(
            models.NodeTextAttributeValue,
            models.NodeAttributeValue.id
            == models.NodeTextAttributeValue.node_attribute_value_id,
        )
        .filter(
            models.Node.network_id == network_id,
            models.NodeAttribute.attribute_name == attribute_name,
            models.NodeTextAttributeValue.text_value.ilike(
                _contains(query), escape=_LIKE_ESCAPE
            ),
        )
        .order_by(models.Node.node_id)
        .limit(limit)
        .all()
    )

    results = []
    for node, match_value in query_results:
        results.append(
            {
                "id": node.node_id,  # Return the string ID used in GraphML
                "label": node.label,
                "match": match_value,
            }
        )
    return results


_LIKE_ESCAPE = "\\"


def _escape_like(text: str) -> str:
    """Make `%`, `_` and the escape character match themselves in LIKE."""
    for char in (_LIKE_ESCAPE, "%", "_"):
        text = text.replace(char, _LIKE_ESCAPE + char)
    return text


def _contains(query: str) -> str:
    return f"%{_escape_like(query)}%"


def find_nodes(network_id: int, query: str, limit: int, db: Session) -> Dict[str, Any]:
    """Nodes whose ID or label contains `query`, best match first.

    Order: an exact ID or label match (case-insensitive), then a prefix match,
    then any other match; ties by node ID.

    Returns:
        {"nodes": [...], "total": all matches, "omitted": matches not listed}.
    """
    pattern = _contains(query)
    prefix = f"{_escape_like(query)}%"
    lowered = query.lower()
    node_id, label = models.Node.node_id, models.Node.label
    matches = db.query(models.Node).filter(
        models.Node.network_id == network_id,
        or_(
            node_id.ilike(pattern, escape=_LIKE_ESCAPE),
            label.ilike(pattern, escape=_LIKE_ESCAPE),
        ),
    )
    total = matches.count()
    rank = case(
        (or_(func.lower(node_id) == lowered, func.lower(label) == lowered), 0),
        (
            or_(
                node_id.ilike(prefix, escape=_LIKE_ESCAPE),
                label.ilike(prefix, escape=_LIKE_ESCAPE),
            ),
            1,
        ),
        else_=2,
    )
    rows = matches.order_by(rank, node_id).limit(limit).all()
    nodes = [
        {
            "id": node.node_id,
            "label": node.label,
            # What matched: the label when it contains the query, else the ID.
            "match": (
                node.label
                if node.label and lowered in node.label.lower()
                else node.node_id
            ),
        }
        for node in rows
    ]
    return {"nodes": nodes, "total": total, "omitted": total - len(nodes)}


def _search_default(
    db: Session, network_id: int, query: str, limit: int
) -> List[NodeSearchResult]:
    """`find_nodes` without the counts."""
    return find_nodes(network_id, query, limit, db)["nodes"]


def get_node_details(
    network_id: int, node_id: str, db: Session
) -> Optional[NodeDetails]:
    """Returns full details for a specific node, including all attributes.

    Args:
        network_id: The ID of the network.
        node_id: The string ID of the node.
        db: Database session.

    Returns:
        A dictionary with node details or None if not found.
    """
    node = (
        db.query(models.Node)
        .filter(models.Node.network_id == network_id, models.Node.node_id == node_id)
        .first()
    )

    if not node:
        return None

    details = {
        "id": node.node_id,
        "label": node.label,
        "description": None,
        "attributes": {},
    }

    # 1. Fetch all possible attributes for this network to ensure we show the full
    # schema
    all_attrs = (
        db.query(models.NodeAttribute)
        .filter(models.NodeAttribute.network_id == network_id)
        .all()
    )

    # Initialize all attributes to None
    for attr in all_attrs:
        details["attributes"][attr.attribute_name] = None

    # 2. Fetch Float Values
    float_attrs = (
        db.query(
            models.NodeAttribute.attribute_name,
            models.NodeFloatAttributeValue.float_value,
        )
        .join(
            models.NodeAttributeValue,
            models.NodeAttribute.id == models.NodeAttributeValue.attribute_id,
        )
        .join(
            models.NodeFloatAttributeValue,
            models.NodeAttributeValue.id
            == models.NodeFloatAttributeValue.node_attribute_value_id,
        )
        .filter(models.NodeAttributeValue.node_id == node.id)
        .all()
    )

    for name, val in float_attrs:
        details["attributes"][name] = val

    # 3. Fetch Text Values
    text_attrs = (
        db.query(
            models.NodeAttribute.attribute_name,
            models.NodeTextAttributeValue.text_value,
        )
        .join(
            models.NodeAttributeValue,
            models.NodeAttribute.id == models.NodeAttributeValue.attribute_id,
        )
        .join(
            models.NodeTextAttributeValue,
            models.NodeAttributeValue.id
            == models.NodeTextAttributeValue.node_attribute_value_id,
        )
        .filter(models.NodeAttributeValue.node_id == node.id)
        .all()
    )

    for name, val in text_attrs:
        details["attributes"][name] = val
        if name == "description":
            details["description"] = val

    return details
