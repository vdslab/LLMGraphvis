"""Creating a subgraph and showing it are separate tools (ADR 0053)."""

from unittest.mock import MagicMock, patch

import pytest

from app.logic import layout
from app.logic.attributes import load_node_attribute_values
from app.logic.network_metadata import get_network_metadata
from app.mcp.tools.analysis.centrality import analysis_degree_centrality
from app.mcp.tools.node.operations import node_filter
from app.mcp.tools.subgraph.atomic import (
    subgraph_extract_ego,
    subgraph_extract_filter,
    subgraph_extract_nodes,
)
from app.mcp.tools.visualization.view import visualization_highlight
from app.schemas.filter import AttributeCondition
from common import models


@pytest.fixture
def graph(db):
    """Star around 'hub' (a, b, c) plus a pair d-e; 'group' splits them."""
    network = models.Network(name="star and pair")
    db.add(network)
    db.flush()
    nodes = {}
    for name in ("hub", "a", "b", "c", "d", "e"):
        node = models.Node(network_id=network.id, node_id=name, label=name.upper())
        db.add(node)
        db.flush()
        nodes[name] = node.id
    for source, target in [
        ("hub", "a"),
        ("hub", "b"),
        ("hub", "c"),
        ("a", "d"),
        ("d", "e"),
    ]:
        db.add(
            models.Edge(
                network_id=network.id,
                edge_id=source + target,
                source_node_id=nodes[source],
                target_node_id=nodes[target],
            )
        )
    db.commit()
    layout.calculate_initial_layout(network.id, db)
    session = MagicMock(wraps=db)
    session.close.return_value = None
    with patch("app.core.database.SessionLocal", return_value=session):
        yield network


def _members(db, network_id):
    return sorted(
        row.node_id
        for row in db.query(models.Node.node_id).filter(
            models.Node.network_id == network_id
        )
    )


def test_extract_ego_creates_without_switching(db, graph):
    result = subgraph_extract_ego(graph.id, "hub", radius=1)

    assert "new_network_id" not in result  # that key makes the backend switch
    child = result["created_network_id"]
    assert _members(db, child) == ["a", "b", "c", "hub"]
    assert "visualization_switch_network" in result["content"]


def test_extracted_subgraphs_keep_the_parent_positions(db, graph):
    parent = db.get(models.Network, graph.id)
    name = parent.last_layout_name
    child = subgraph_extract_nodes(graph.id, ["a", "d", "e"])["created_network_id"]

    assert db.get(models.Network, child).last_layout_name == name
    parent_x = load_node_attribute_values(graph.id, f"{name}_x", db)
    child_x = load_node_attribute_values(child, f"{name}_x", db)
    assert child_x == {node: parent_x[node] for node in ("a", "d", "e")}


def test_highlight_by_subgraph_marks_its_nodes_on_the_parent(db, graph):
    child = subgraph_extract_ego(graph.id, "hub")["created_network_id"]
    grandchild = subgraph_extract_nodes(child, ["hub", "a"])["created_network_id"]

    drawing = visualization_highlight(graph.id, subgraph_id=grandchild)

    assert drawing["legend"]["highlight"]["node_count"] == 2
    config = db.get(models.Network, graph.id).last_highlight_config
    assert sorted(config["node_ids"]) == ["a", "hub"]


def test_highlight_by_subgraph_rejects_an_unrelated_network(db, graph):
    child = subgraph_extract_nodes(graph.id, ["d", "e"])["created_network_id"]
    with pytest.raises(RuntimeError, match="was not extracted from"):
        visualization_highlight(child, subgraph_id=graph.id)
    with pytest.raises(RuntimeError, match="exactly one of node_ids or subgraph_id"):
        visualization_highlight(graph.id)
    with pytest.raises(RuntimeError, match="exactly one of node_ids or subgraph_id"):
        visualization_highlight(graph.id, node_ids=["a"], subgraph_id=child)


def test_metadata_names_the_parent_and_the_main_network(db, graph):
    child = subgraph_extract_ego(graph.id, "hub")["created_network_id"]
    grandchild = subgraph_extract_nodes(child, ["hub", "a"])["created_network_id"]

    meta = get_network_metadata(db, grandchild)
    assert meta["parent_network_id"] == child
    assert meta["main_network_id"] == graph.id
    main = get_network_metadata(db, graph.id)
    assert main["parent_network_id"] is None
    assert main["main_network_id"] == graph.id


def test_node_filter_ranks_within_conditions_like_extract_filter(db, graph):
    analysis_degree_centrality(graph.id, normalized=False)
    star = [AttributeCondition(attribute_name="degree_centrality", ranges=[{"min": 1}])]

    listed = node_filter(graph.id, rank_by="degree_centrality", limit=2)
    filtered = node_filter(
        graph.id, conditions=star, rank_by="degree_centrality", order="asc"
    )
    extracted = subgraph_extract_filter(graph.id, rank_by="degree_centrality", top_n=2)

    assert [n["id"] for n in listed["nodes"]] == ["hub", "a"]
    assert listed["nodes"][0] == {"id": "hub", "label": "HUB", "value": 3}
    assert listed["omitted"] == 4
    assert filtered["nodes"][0]["value"] == 1
    # The same arguments extract what was listed.
    assert _members(db, extracted["created_network_id"]) == ["a", "hub"]
