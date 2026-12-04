"""Bounded exploration tools: routes, shared neighbours, node tables, groups."""

import json

import pytest

from app.core import database
from app.mcp import tools
from common import models


@pytest.fixture
def square(db, monkeypatch):
    """a-b-d and a-c-d (two equal routes), plus e hanging off d; groups X/Y."""
    monkeypatch.setattr(db, "close", lambda: None)
    monkeypatch.setattr(database, "SessionLocal", lambda: db)
    net = models.Network(name="square")
    db.add(net)
    db.flush()
    ids = {}
    for name in "abcde":
        node = models.Node(network_id=net.id, node_id=name, label=name.upper())
        db.add(node)
        db.flush()
        ids[name] = node.id
    for i, (s, t) in enumerate(
        [("a", "b"), ("b", "d"), ("a", "c"), ("c", "d"), ("d", "e")]
    ):
        db.add(
            models.Edge(
                network_id=net.id,
                edge_id=f"e{i}",
                source_node_id=ids[s],
                target_node_id=ids[t],
            )
        )
    db.commit()

    from app.logic.attributes import bulk_save_node_attributes

    bulk_save_node_attributes(
        net.id, "group", "string", {ids[n]: g for n, g in zip("abcde", "XXYYY")}, db
    )
    bulk_save_node_attributes(
        net.id, "score", "float", {ids[n]: float(i) for i, n in enumerate("abcde")}, db
    )
    db.commit()
    return net.id


def test_k_shortest_paths_returns_alternatives_shortest_first(square):
    result = tools.analysis_k_shortest_paths(square, "a", "e", k=3)

    assert [p["hops"] for p in result["paths"]] == [3, 3]
    assert {tuple(p["path"]) for p in result["paths"]} == {
        ("a", "b", "d", "e"),
        ("a", "c", "d", "e"),
    }


def test_common_neighbors_and_overlap(square):
    result = tools.node_common_neighbors(square, "b", "c")

    assert result["common_neighbors"] == ["d", "a"]  # best-connected first
    assert result["adjacent"] is False
    assert result["jaccard"] == 1.0


def test_node_compare_builds_one_table(square):
    result = tools.node_compare(square, ["a", "d"], attributes=["score"])

    assert result["nodes"]["d"] == {"label": "D", "degree": 3, "score": 3.0}
    with pytest.raises(RuntimeError, match="Unknown attribute"):
        tools.node_compare(square, ["a"], attributes=["nope"])


def test_neighbors_are_limited_but_degree_is_complete(square):
    result = json.loads(tools.node_get_neighbors(square, "d", limit=1))

    assert result["degree"] == 3
    assert len(result["neighbors"]) == 1 and result["omitted"] == 2


def test_attribute_distribution_numeric_and_grouped(square):
    result = tools.analysis_attribute_distribution(square, "score", group_by="group")

    assert result["kind"] == "numeric"
    assert result["summary"]["max"] == 4.0
    assert sum(b["count"] for b in result["histogram"]) == 5
    assert result["by_group"]["X"]["mean"] == 0.5
    assert result["by_group"]["Y"]["count"] == 3


def test_group_connectivity_counts_within_and_between(square):
    result = tools.analysis_group_connectivity(square, "group")

    assert result["edges_within"] == 3  # a-b, c-d, d-e
    assert result["edges_between"] == 2  # b-d, a-c
    assert result["strongest_links"] == [{"groups": ["X", "Y"], "edges": 2}]


def _star(db, leaves):
    """A hub joined to each of `leaves` (node ids, labels equal to the ids)."""
    net = models.Network(name="star")
    db.add(net)
    db.flush()
    hub = models.Node(network_id=net.id, node_id="hub", label="hub")
    db.add(hub)
    db.flush()
    for i, name in enumerate(leaves):
        leaf = models.Node(network_id=net.id, node_id=name, label=name)
        db.add(leaf)
        db.flush()
        db.add(
            models.Edge(
                network_id=net.id,
                edge_id=f"e{i}",
                source_node_id=hub.id,
                target_node_id=leaf.id,
            )
        )
    db.commit()
    return net.id


def test_neighbors_with_attributes_says_when_it_is_capped(square, db):
    """include_attributes once cut the list to 25 without saying so."""
    from app.logic.exploration import MAX_COMPARED_NODES

    star = _star(db, [f"n{i:02d}" for i in range(MAX_COMPARED_NODES + 5)])
    result = json.loads(
        tools.node_get_neighbors(star, "hub", include_attributes=True, limit=100)
    )

    assert len(result["neighbors"]) == MAX_COMPARED_NODES
    assert result["omitted"] == 5
    assert str(MAX_COMPARED_NODES) in result["note"]
    plain = json.loads(tools.node_get_neighbors(star, "hub", limit=100))
    assert "note" not in plain and plain["omitted"] == 0


def test_node_search_orders_matches_and_reports_omissions(square, db):
    """Search once claimed a ranking it did not have, and said nothing omitted."""
    star = _star(db, ["xcatx", "cat", "category", "a_b", "axb", "100%", "1000"])

    found = json.loads(tools.node_search(star, "cat", limit=2))
    assert [n["id"] for n in found["nodes"]] == ["cat", "category"]
    assert (found["total"], found["omitted"]) == (3, 1)

    # LIKE wildcards in the query match literally.
    assert [n["id"] for n in json.loads(tools.node_search(star, "a_b"))["nodes"]] == [
        "a_b"
    ]
    assert [n["id"] for n in json.loads(tools.node_search(star, "0%"))["nodes"]] == [
        "100%"
    ]


def test_top_ranked_reports_total_and_omitted(square):
    result = json.loads(tools.node_get_top_ranked(square, "score", n=2))

    assert [n["node_id"] for n in result["nodes"]] == ["e", "d"]
    assert (result["total"], result["omitted"]) == (5, 3)
