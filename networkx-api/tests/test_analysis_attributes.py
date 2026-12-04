"""Analyses that save their per-node or per-edge result as attributes (ADR 0052)."""

from unittest.mock import MagicMock, patch

import pytest

from app.logic.attribute_semantics import CATEGORICAL, QUANTITATIVE, ROLE_COMMUNITY
from app.logic.attributes import fetch_attribute_values, load_node_attribute_values
from app.mcp.tools.analysis.centrality import (
    analysis_harmonic_centrality,
    analysis_hits,
    analysis_structural_holes,
)
from app.mcp.tools.analysis.connectivity import (
    analysis_articulation_points,
    analysis_bridges,
    analysis_connected_components,
)
from app.mcp.tools.analysis.path import analysis_single_source_distances
from app.mcp.tools.analysis.structure import (
    analysis_assortativity,
    analysis_core_number,
    analysis_edge_betweenness,
    analysis_triangles,
)
from app.mcp.tools.subgraph.atomic import subgraph_extract_filter
from app.schemas.filter import AttributeCondition, Range
from common import models


@pytest.fixture
def graph(db):
    """Triangle a-b-c with tail c-d, a pair f-g, and isolated e.

    Components by size: {a,b,c,d}, {f,g}, {e}.
    """
    network = models.Network(name="three components")
    db.add(network)
    db.flush()
    nodes = {}
    for name in "abcdefg":
        node = models.Node(network_id=network.id, node_id=name)
        db.add(node)
        db.flush()
        nodes[name] = node.id
    for source, target in [("a", "b"), ("b", "c"), ("c", "a"), ("c", "d"), ("f", "g")]:
        db.add(
            models.Edge(
                network_id=network.id,
                edge_id=source + target,
                source_node_id=nodes[source],
                target_node_id=nodes[target],
            )
        )
    db.commit()
    # The tools open their own session; hand them the test's transaction.
    session = MagicMock(wraps=db)
    session.close.return_value = None
    with patch("app.core.database.SessionLocal", return_value=session):
        yield network


def _attribute(db, model, network_id, name):
    return (
        db.query(model)
        .filter(model.network_id == network_id, model.attribute_name == name)
        .one()
    )


def _edge_values(db, network_id, name):
    attr = _attribute(db, models.EdgeAttribute, network_id, name)
    values = fetch_attribute_values(
        db,
        models.EdgeAttributeValue,
        models.EdgeFloatAttributeValue,
        models.EdgeTextAttributeValue,
        [attr.id],
    )
    edge_ids = dict(
        db.query(models.Edge.id, models.Edge.edge_id).filter(
            models.Edge.network_id == network_id
        )
    )
    return {edge_ids[edge]: by_attr[attr.id] for edge, by_attr in values.items()}


def test_component_ids_are_numbered_by_size_and_categorical(db, graph):
    result = analysis_connected_components(graph.id)

    assert result["saved_attribute"] == "connected_component"
    ids = load_node_attribute_values(graph.id, "connected_component", db)
    assert ids == {
        "a": "0",
        "b": "0",
        "c": "0",
        "d": "0",
        "f": "1",
        "g": "1",
        "e": "2",
    }
    attr = _attribute(db, models.NodeAttribute, graph.id, "connected_component")
    assert attr.is_derived
    assert attr.derived_from == "component:connected"
    assert attr.role == ROLE_COMMUNITY
    assert attr.measurement == CATEGORICAL
    assert "0 is the largest" in attr.description


def test_flags_are_text_and_categorical_on_every_node_and_edge(db, graph):
    analysis_bridges(graph.id)
    analysis_articulation_points(graph.id)

    assert _edge_values(db, graph.id, "is_bridge") == {
        "ab": "false",
        "bc": "false",
        "ca": "false",
        "cd": "true",
        "fg": "true",
    }
    flags = load_node_attribute_values(graph.id, "is_articulation_point", db)
    assert flags["c"] == "true"
    assert set(flags.values()) == {"true", "false"}
    assert len(flags) == 7
    for model, name in (
        (models.EdgeAttribute, "is_bridge"),
        (models.NodeAttribute, "is_articulation_point"),
    ):
        assert _attribute(db, model, graph.id, name).measurement == CATEGORICAL


def test_edge_betweenness_is_saved_on_edges_as_a_metric(db, graph):
    result = analysis_edge_betweenness(graph.id, normalized=False)

    assert result["saved_attribute"] == "edge_betweenness"
    values = _edge_values(db, graph.id, "edge_betweenness")
    assert set(values) == {"ab", "bc", "ca", "cd", "fg"}
    # c-d carries every path into d: from a, b and c.
    assert values["cd"] == pytest.approx(3.0)
    attr = _attribute(db, models.EdgeAttribute, graph.id, "edge_betweenness")
    assert attr.measurement == QUANTITATIVE
    assert attr.computation_params["normalized"] is False
    assert "not normalized" in attr.description


def test_core_number_and_triangles_are_saved(db, graph):
    core = analysis_core_number(graph.id)
    triangles = analysis_triangles(graph.id)

    assert core["saved_attribute"] == "core_number"
    assert load_node_attribute_values(graph.id, "core_number", db)["a"] == 2
    assert triangles["saved_attribute"] == "triangles"
    assert load_node_attribute_values(graph.id, "triangles", db)["d"] == 0


def test_a_triangle_subset_saves_nothing(db, graph):
    result = analysis_triangles(graph.id, nodes=["a"])

    assert "saved_attribute" not in result
    assert db.query(models.NodeAttribute).count() == 0


def test_distances_are_saved_per_source_and_unreachable_nodes_get_none(db, graph):
    result = analysis_single_source_distances(graph.id, "a", limit=1)

    assert result["saved_attribute"] == "distance_from_a"
    # Saved for every reachable node, not only the one listed.
    assert load_node_attribute_values(graph.id, "distance_from_a", db) == {
        "a": 0,
        "b": 1,
        "c": 1,
        "d": 2,
    }
    attr = _attribute(db, models.NodeAttribute, graph.id, "distance_from_a")
    assert "node 'a'" in attr.description


def _nx_graph():
    import networkx as nx

    graph = nx.Graph()
    graph.add_nodes_from("abcdefg")
    graph.add_edges_from([("a", "b"), ("b", "c"), ("c", "a"), ("c", "d"), ("f", "g")])
    return graph


def test_harmonic_centrality_matches_networkx(db, graph):
    import networkx as nx

    analysis_harmonic_centrality(graph.id)

    saved = load_node_attribute_values(graph.id, "harmonic_centrality", db)
    expected = nx.harmonic_centrality(_nx_graph())
    assert saved == pytest.approx(expected)
    attr = _attribute(db, models.NodeAttribute, graph.id, "harmonic_centrality")
    assert attr.derived_from == "centrality:harmonic"
    assert "disconnected" in attr.description


def test_hits_saves_hub_and_authority(db, graph):
    result = analysis_hits(graph.id)

    assert result["saved_attributes"] == ["hits_hub", "hits_authority"]
    hubs = load_node_attribute_values(graph.id, "hits_hub", db)
    assert sum(hubs.values()) == pytest.approx(1.0)
    assert result["note"]  # undirected: hub == authority


def test_structural_holes_rank_the_broker_and_skip_isolates(db, graph):
    result = analysis_structural_holes(graph.id)

    constraint = load_node_attribute_values(graph.id, "constraint", db)
    assert "e" not in constraint  # isolated
    # c links the triangle to d, so it is the least constrained of a, b, c, d.
    assert min(("a", "b", "c", "d"), key=constraint.get) == "c"
    assert result["nodes_without_value"] == 1
    assert next(iter(result["constraint"]["lowest"])) in {"c", "f", "g"}
    effective = load_node_attribute_values(graph.id, "effective_size", db)
    assert effective["c"] > effective["a"]


def test_assortativity_by_degree_and_by_attribute(db, graph):
    import networkx as nx

    analysis_connected_components(graph.id)
    result = analysis_assortativity(graph.id, attribute="connected_component")

    assert result["degree_assortativity"] == pytest.approx(
        nx.degree_assortativity_coefficient(_nx_graph())
    )
    assert result["attribute_kind"] == "categorical"
    # Every edge stays inside its component.
    assert result["attribute_assortativity"] == pytest.approx(1.0)
    assert db.query(models.NodeAttribute).count() == 1  # nothing new saved


def test_assortativity_rejects_an_attribute_missing_on_some_nodes(db, graph):
    analysis_single_source_distances(graph.id, "a")
    with pytest.raises(RuntimeError, match="no value for 3 of 7 nodes"):
        analysis_assortativity(graph.id, attribute="distance_from_a")


def _members_of(db, network_id):
    return sorted(
        row.node_id
        for row in db.query(models.Node.node_id).filter(
            models.Node.network_id == network_id
        )
    )


def test_saved_attributes_turn_extractions_into_filters(db, graph):
    analysis_core_number(graph.id)
    analysis_connected_components(graph.id)

    k_core = subgraph_extract_filter(
        graph.id,
        [AttributeCondition(attribute_name="core_number", ranges=[Range(min=2)])],
    )
    largest = subgraph_extract_filter(
        graph.id,
        [AttributeCondition(attribute_name="connected_component", categories=["0"])],
    )

    assert _members_of(db, k_core["created_network_id"]) == ["a", "b", "c"]
    assert _members_of(db, largest["created_network_id"]) == ["a", "b", "c", "d"]


def test_top_n_keeps_the_highest_ranked_with_ties_by_node_id(db, graph):
    analysis_core_number(graph.id)
    analysis_connected_components(graph.id)

    top = subgraph_extract_filter(graph.id, rank_by="core_number", top_n=2)
    within = subgraph_extract_filter(
        graph.id,
        [AttributeCondition(attribute_name="connected_component", categories=["1"])],
        rank_by="core_number",
        top_n=1,
    )

    # a, b, c tie at core number 2.
    assert _members_of(db, top["created_network_id"]) == ["a", "b"]
    assert _members_of(db, within["created_network_id"]) == ["f"]


def test_top_n_needs_rank_by_and_a_numeric_attribute(db, graph):
    analysis_connected_components(graph.id)
    with pytest.raises(RuntimeError, match="go together"):
        subgraph_extract_filter(graph.id, top_n=2)
    with pytest.raises(RuntimeError, match="at least one condition"):
        subgraph_extract_filter(graph.id)
    with pytest.raises(RuntimeError, match="not numeric"):
        subgraph_extract_filter(graph.id, rank_by="connected_component", top_n=2)
