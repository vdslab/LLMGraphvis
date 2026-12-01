"""The two ids of a node: its database id and its `node_id` from the file.

Values are stored by database id; graphs and the canvas use `node_id`.
"""

from typing import Dict

from sqlalchemy.orm import Session

from common import models


def node_ids_by_db_id(db: Session, network_id: int) -> Dict[int, str]:
    """``{db id: node_id}`` for every node of the network, in query order."""
    return dict(
        db.query(models.Node.id, models.Node.node_id)
        .filter(models.Node.network_id == network_id)
        .all()
    )


def db_ids_by_node_id(db: Session, network_id: int) -> Dict[str, int]:
    """``{node_id: db id}`` for every node of the network."""
    return {
        node_id: db_id for db_id, node_id in node_ids_by_db_id(db, network_id).items()
    }
