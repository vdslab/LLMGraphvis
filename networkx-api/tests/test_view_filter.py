"""The filter channel shows only elements in range and maps to extraction (ADR 0054)."""

import pytest
from test_layout_parameters import setup_graph

from app.core import database
from app.logic import backbone, visualization_builder
from app.mcp import tools
from common import models


@pytest.fixture
def bound(db, monkeypatch):
    """Route the tools' own sessions to the test session; path n0..n5, weights 1..5."""
    monkeypatch.setattr(db, "close", lambda: None)
    monkeypatch.setattr(database, "SessionLocal", lambda: db)
    setup_graph(
        db,
        weighted=True,
        attrs={
            "score": {f"n{i}": float(i) for i in range(6)},
            "group": {f"n{i}": "a" if i < 3 else "b" for i in range(6)},
        },
    )
    tools.layout_circular(1)
    return db


def full(db, receipt):
    drawn = visualization_builder.build_visualization(db, receipt["network_id"])
    return {**drawn, **receipt}


def by_id(vis):
    return {n["id"]: n for n in vis["nodes"]}


def edges(vis):
    return {(e["source"], e["target"]): e for e in vis["links"]}


def test_node_range_dims_the_rest_and_their_edges(bound):
    vis = full(
        bound, tools.visualization_set_filter(1, node_attribute="score", node_min=2)
    )

    nodes = by_id(vis)
    assert nodes["n0"]["opacity"] < 0.5 and nodes["n1"]["opacity"] < 0.5
    assert all(nodes[f"n{i}"]["opacity"] == 1.0 for i in range(2, 6))
    assert edges(vis)[("n0", "n1")]["opacity"] < 0.5
    assert edges(vis)[("n2", "n3")]["opacity"] == 1.0
    summary = vis["legend"]["filter"]
    assert summary["nodes_passing"] == 4 and summary["nodes_total"] == 6


def test_hide_mode_drops_filtered_elements_from_the_drawing(bound):
    vis = full(
        bound,
        tools.visualization_set_filter(
            1, node_attribute="group", node_categories=["b"], mode="hide"
        ),
    )
    assert set(by_id(vis)) == {"n3", "n4", "n5"}
    assert set(edges(vis)) == {("n3", "n4"), ("n4", "n5")}


def test_edge_threshold_reports_isolated_nodes_and_can_hide_them(bound):
    receipt = tools.visualization_set_filter(
        1, edge_attribute="weight", edge_min=4, mode="hide"
    )
    vis = full(bound, receipt)
    # Weights 1..5 on the path: only n3-n4 (4) and n4-n5 (5) pass.
    assert set(edges(vis)) == {("n3", "n4"), ("n4", "n5")}
    assert vis["legend"]["filter"]["isolated_nodes"] == 3
    assert len(vis["nodes"]) == 6  # isolated nodes are kept by default

    hidden = full(
        bound,
        tools.visualization_set_filter(
            1, edge_attribute="weight", edge_min=4, mode="hide", isolated="hide"
        ),
    )
    assert set(by_id(hidden)) == {"n3", "n4", "n5"}


def test_filter_and_highlight_stack_and_reset_separately(bound):
    tools.visualization_set_filter(1, node_attribute="score", node_min=3, mode="hide")
    vis = full(bound, tools.visualization_highlight(1, ["n4"]))
    assert set(by_id(vis)) == {"n3", "n4", "n5"}
    assert by_id(vis)["n4"].get("highlighted")

    reset = full(bound, tools.visualization_reset_style(1, ["filter"]))
    assert reset["reset"] == ["filter"]
    assert len(reset["nodes"]) == 6
    assert "filter" not in reset["legend"] and "highlight" in reset["legend"]


def test_receipt_lists_extraction_calls_for_the_same_condition(bound):
    receipt = tools.visualization_set_filter(
        1, node_attribute="score", node_min=1, edge_attribute="weight", edge_min=3
    )
    calls = receipt["extract_with"]
    assert [c["tool"] for c in calls] == [
        "subgraph_extract_filter",
        "subgraph_edge_backbone",
    ]
    assert calls[0]["arguments"]["conditions"] == [
        {"attribute_name": "score", "ranges": [{"min": 1, "max": None}]}
    ]
    assert calls[1]["arguments"]["attribute"] == "weight"
    assert calls[1]["arguments"]["min_weight"] == 3


def test_filter_validates_attributes_and_conditions(bound):
    with pytest.raises(RuntimeError, match="not found"):
        tools.visualization_set_filter(1, node_attribute="nope", node_min=1)
    with pytest.raises(RuntimeError, match="not numeric"):
        tools.visualization_set_filter(1, node_attribute="group", node_min=1)
    with pytest.raises(RuntimeError, match="no condition"):
        tools.visualization_set_filter(1, edge_attribute="weight")
    with pytest.raises(RuntimeError, match="reset_style"):
        tools.visualization_set_filter(1)


def test_backbone_threshold_waits_for_the_isolated_choice(bound):
    first = backbone.extract_backbone(1, bound, "threshold", k=None, min_weight=4)
    assert first["created_network_id"] is None
    assert first["needs_choice"] == "isolated"
    assert first["newly_isolated_nodes"] == 3

    kept = backbone.extract_backbone(
        1, bound, "threshold", k=None, min_weight=4, isolated="keep"
    )
    assert kept["nodes"] == 6

    dropped = backbone.extract_backbone(
        1, bound, "threshold", k=None, min_weight=4, isolated="drop"
    )
    child = dropped["created_network_id"]
    assert dropped["nodes"] == 3 and dropped["nodes_dropped"] == 3
    names = {
        row.node_id
        for row in bound.query(models.Node.node_id).filter_by(network_id=child)
    }
    assert names == {"n3", "n4", "n5"}


def test_backbone_threshold_reads_any_numeric_edge_attribute(bound):
    from app.logic.attributes import bulk_save_edge_attributes

    edge_rows = bound.query(models.Edge).filter_by(network_id=1).all()
    bulk_save_edge_attributes(
        1,
        "count",
        "float",
        {edge.id: 10.0 if edge.edge_id == "e0" else 1.0 for edge in edge_rows},
        bound,
    )

    result = backbone.extract_backbone(
        1, bound, "threshold", k=None, min_weight=5, attribute="count", isolated="drop"
    )
    assert result["edges"] == 1 and result["nodes"] == 2
    assert result["strength"] == "count"
