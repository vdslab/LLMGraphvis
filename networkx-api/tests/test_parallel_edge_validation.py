import networkx as nx
import pytest
from test_layout_parameters import setup_graph

from app.logic.importer import parse_and_save_graphml
from app.logic.utils.graph_builder import build_graph_from_db
from common import models


def test_parallel_import_rejected_before_any_write(db):
    graph = nx.MultiGraph()
    graph.add_edge("a", "b", weight=1)
    graph.add_edge("a", "b", weight=2)
    with pytest.raises(ValueError, match="Parallel edges"):
        parse_and_save_graphml(1, "\n".join(nx.generate_graphml(graph)), db)
    assert db.query(models.Network).count() == 0


def test_hyphenated_node_ids_do_not_collide_on_edge_id(db):
    """Edges "a-b"->"c" and "a"->"b-c" both spelled edge id "a-b-c".

    The second insert then broke the per-network uniqueness of edge ids, and
    the in-memory map keyed by that string sent both edges' attributes to one.
    """
    graph = nx.DiGraph()
    graph.add_edge("a-b", "c", strength=1.0)
    graph.add_edge("a", "b-c", strength=2.0)
    network_id = parse_and_save_graphml(1, "\n".join(nx.generate_graphml(graph)), db)

    edges = db.query(models.Edge).filter_by(network_id=network_id).all()
    assert len({e.edge_id for e in edges}) == 2
    G = build_graph_from_db(network_id, db, weight_attribute="strength")
    assert G.edges["a-b", "c"]["strength"] == 1.0
    assert G.edges["a", "b-c"]["strength"] == 2.0


def test_old_parallel_data_is_not_silently_collapsed(db):
    setup_graph(db)
    edge = db.query(models.Edge).first()
    db.add(
        models.Edge(
            network_id=1,
            edge_id="duplicate",
            source_node_id=edge.source_node_id,
            target_node_id=edge.target_node_id,
            weight=2,
        )
    )
    db.commit()
    with pytest.raises(ValueError, match="Parallel edges"):
        build_graph_from_db(1, db)
